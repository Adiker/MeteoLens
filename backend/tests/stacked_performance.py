"""Run from each backend with PYTHONPATH=. and this script's absolute path."""

import argparse
import asyncio
import json
import resource
import time
from collections import Counter
from contextvars import ContextVar
from datetime import UTC, datetime, timedelta
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import fastapi.routing
import httpx
import pytest

import app
import tests
from app.db.engine import get_engine, reset_engine_cache
from app.main import create_app
from app.products.rendering import render_cache_path
from tests.settings_helpers import apply_test_settings
from tests.test_product_rendering import _public_imgw_addrinfo

# Older branches have no standalone seed_history helper. Use this checkout's
# fixture modules for every run, keeping the application under test local.
assert Path.cwd().resolve() == Path(app.__file__).resolve().parents[1]
tests.__path__.insert(0, str(Path(__file__).resolve().parent))
from tests.performance import BUDGETS, READS, N, benchmark_settings  # noqa: E402
from tests.performance_extremes import ANALYSIS, P95_MS  # noqa: E402
from tests.report_performance import FRAME, PDF, PDF_P95_MS, PRODUCT, seed  # noqa: E402

URLS = {
    "history": READS["history"],
    "map": READS["map"],
    "render": f"products/{PRODUCT}/render/{FRAME}?variable=t2m",
    "pdf": PDF,
    "analysis": ANALYSIS,
}
LIMITS = {k: v[0] for k, v in BUDGETS.items()} | {"pdf": PDF_P95_MS, "analysis": P95_MS[ANALYSIS]}


def seed_archive():
    first = datetime(2011, 1, 1, tzinfo=UTC)
    stamp = datetime(2026, 1, 1, tzinfo=UTC)
    with get_engine() as db:
        db.executemany(
            """INSERT INTO observation_history
            (station_id,station_name,station_type,source_key,metric,unit,origin,archive_kind,
             temporal_resolution,quality_status,source_station_id,import_run_id,import_source_url,
             observed_at,retrieved_at,value,raw_field) VALUES
            ('hydro:123456789','Synthetic CODZ','hydro','hydro','flow','m³/s','archive_import',
             'hydro_daily','1d','not_provided_by_source','123456789','synthetic-stage27',
             'https://example.invalid/synthetic.zip',?,?,?,?)""",
            (
                (
                    (first + timedelta(days=i)).isoformat(),
                    stamp.isoformat(),
                    i % 25,
                    f"COPRZP:{i % 25}",
                )
                for i in range(4018)
            ),
        )
        assert db.execute("SELECT count(*) FROM observation_history").fetchone()[0] == 34518


timing = ContextVar("timing", default=None)


def cpu():
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.process_time(), children.ru_utime + children.ru_stime


async def measure(client, case, features, settings):
    normal = ["map", "history", "render"]
    first, second = {
        "history": (["history"], []),
        "normal": (normal, []),
        "render": (["render"], []),
        "reads": (normal[:2], []),
        "pdf": (["pdf"], []),
        "analysis": (["analysis"], []),
        "features-first": (features, normal),
        "reads-first": (normal, features),
    }[case]
    samples = {name: [] for name in first + second}
    png = render_cache_path(settings, PRODUCT, FRAME, "t2m")

    observed = []
    counts = Counter()

    async def request(name):
        record = {"name": name}
        token = timing.set(record)
        start = time.perf_counter()
        try:
            response = await client.get(URLS[name])
        finally:
            timing.reset(token)
        elapsed = 1000 * (time.perf_counter() - start)
        record.update(status=response.status_code, elapsed=elapsed)
        if i:
            observed.append(record)
            counts[response.status_code] += 1
        return name, elapsed, response

    for i in range(N + 1):
        png.unlink(missing_ok=True)
        if i == 1:
            started = time.perf_counter()
            before = cpu()
        tasks = [asyncio.create_task(request(k)) for k in first]
        if second:
            await asyncio.sleep(0.01)
            tasks.extend(asyncio.create_task(request(k)) for k in second)
        for name, elapsed, response in await asyncio.gather(*tasks):
            if not response.is_success:
                if not i:
                    response.raise_for_status()
                continue
            if name == "history":
                assert len(response.json()["observations"]) == 500
            if name == "pdf":
                assert response.content.startswith(b"%PDF-")
            if name == "render":
                assert response.content.startswith(b"\x89PNG")
            if name == "analysis":
                target = response.json()["stations"][0]["target"]
                assert target["observed_days"] == 365 and target["reference"]["valid_years"] == 10
            if i:
                samples[name].append(elapsed)

    duration = time.perf_counter() - started
    costs = [round(1000 * (a - b) / N, 2) for a, b in zip(cpu(), before, strict=True)]

    def quantile(values, q):
        return round(sorted(values)[ceil(q * len(values)) - 1], 3) if values else None

    p95 = {name: quantile(v, 0.95) for name, v in samples.items()}
    diagnostics = {
        name: {
            key: quantile([r.get(key, 0) for r in observed if r["name"] == name], 0.95)
            for key in ["queue", "idle", "serialize", "worker", "worker_cpu"]
        }
        for name in samples
    }
    failed = [name for name, value in p95.items() if value is None or value > LIMITS[name]]
    if counts[200] != N * len(samples):
        failed.append("incomplete")
    who = (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)
    rss = [resource.getrusage(group).ru_maxrss / 1024 for group in who]
    if sum(rss) > 512:
        failed.append("rss")
    print(
        json.dumps(
            dict(
                case=case,
                n=N,
                statuses=dict(counts),
                cpu_ms=costs,
                rate=round(counts[200] / duration, 2),
                timings=diagnostics,
                p50={name: quantile(v, 0.5) for name, v in samples.items()},
                p95={k: None if v is None else round(v, 2) for k, v in p95.items()},
                rss=[round(v, 1) for v in rss],
                failed=failed,
            )
        ),
        flush=True,
    )
    return bool(failed)


def instrument(application, mp):
    import anyio.to_thread

    from app.main import metrics

    def timed(func, key):
        def wrapped(*args, **kwargs):
            row = timing.get()
            start = time.perf_counter()
            thread = time.thread_time()
            try:
                return func(*args, **kwargs)
            finally:
                if row is not None:
                    row[key] = row.get(key, 0) + 1000 * (time.perf_counter() - start)
                    row[key + "_cpu"] = row.get(key + "_cpu", 0) + 1000 * (
                        time.thread_time() - thread
                    )

        return wrapped

    idle = getattr(application.state, "interactive_idle", None)
    if idle is not None:
        mp.setattr(idle, "wait", timed(idle.wait, "idle"))
    gate = metrics.query_wait.labels(result="ok")
    observe = gate.observe

    def record_queue(seconds):
        row = timing.get()
        if row is not None:
            row["queue"] = seconds * 1000
        observe(seconds)

    mp.setattr(gate, "observe", record_queue)
    original = anyio.to_thread.run_sync

    async def dispatch(func, *args, **kwargs):
        return await original(timed(func, "worker"), *args, **kwargs)

    mp.setattr(anyio.to_thread, "run_sync", dispatch)
    serialize = fastapi.routing.serialize_response

    async def record_encoding(*args, **kwargs):
        start = time.perf_counter()
        response = await serialize(*args, **kwargs)
        row = timing.get()
        if row is not None:
            row["serialize"] = 1000 * (time.perf_counter() - start)
        return response

    mp.setattr(fastapi.routing, "serialize_response", record_encoding)


async def run(root, features, controls):
    settings = benchmark_settings(root)
    with (
        pytest.MonkeyPatch.context() as mp,
        patch("socket.getaddrinfo", _public_imgw_addrinfo),
        patch("app.products.rendering._download_binary", side_effect=AssertionError),
    ):
        apply_test_settings(mp, settings)
        app = create_app()
        instrument(app, mp)
        failed = False
        try:
            async with (
                app.router.lifespan_context(app),
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://local/api/v1/"
                ) as client,
            ):
                seed(settings)
                seed_archive()
                cases = ["history", "normal"]
                if features:
                    cases.extend(["features-first", "reads-first"])
                if controls:
                    cases.extend(["reads", "render", *features])
                for case in cases:
                    failed |= await measure(client, case, features, settings)
        finally:
            reset_engine_cache()
        return failed


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", action="store_true")
    parser.add_argument("--analysis", action="store_true")
    parser.add_argument("--controls", action="store_true")
    args = parser.parse_args()
    controls = vars(args).pop("controls")
    features = [k for k, enabled in vars(args).items() if enabled]
    with TemporaryDirectory() as folder:
        raise SystemExit(int(asyncio.run(run(Path(folder), features, controls))))
