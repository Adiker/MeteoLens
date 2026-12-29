"""Run from each backend with PYTHONPATH=. and this script's absolute path."""

import argparse
import asyncio
import json
import resource
import time
from datetime import UTC, datetime, timedelta
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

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


async def measure(client, case, features, settings):
    normal = ["map", "history", "render"]
    first, second = {
        "history": (["history"], []),
        "normal": (normal, []),
        "features-first": (features, normal),
        "reads-first": (normal, features),
    }[case]
    samples = {name: [] for name in first + second}
    png = render_cache_path(settings, PRODUCT, FRAME, "t2m")

    async def request(name):
        start = time.perf_counter()
        response = await client.get(URLS[name])
        elapsed = 1000 * (time.perf_counter() - start)
        response.raise_for_status()
        return name, elapsed, response

    for i in range(N + 1):
        png.unlink(missing_ok=True)
        tasks = [asyncio.create_task(request(k)) for k in first]
        if second:
            await asyncio.sleep(0.01)
            tasks.extend(asyncio.create_task(request(k)) for k in second)
        for name, elapsed, response in await asyncio.gather(*tasks):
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

    p95 = {name: sorted(values)[ceil(0.95 * N) - 1] for name, values in samples.items()}
    failed = [name for name, value in p95.items() if value > LIMITS[name]]
    who = (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)
    rss = [resource.getrusage(group).ru_maxrss / 1024 for group in who]
    if sum(rss) > 512:
        failed.append("rss")
    print(
        json.dumps(
            dict(
                case=case,
                n=N,
                p95={k: round(v, 2) for k, v in p95.items()},
                rss=[round(v, 1) for v in rss],
                failed=failed,
            )
        ),
        flush=True,
    )
    return bool(failed)


async def run(root, features):
    settings = benchmark_settings(root)
    with (
        pytest.MonkeyPatch.context() as mp,
        patch("socket.getaddrinfo", _public_imgw_addrinfo),
        patch("app.products.rendering._download_binary", side_effect=AssertionError),
    ):
        apply_test_settings(mp, settings)
        app = create_app()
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
                for case in cases:
                    failed |= await measure(client, case, features, settings)
        finally:
            reset_engine_cache()
        return failed


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", action="store_true")
    parser.add_argument("--analysis", action="store_true")
    args = parser.parse_args()
    features = [k for k, enabled in vars(args).items() if enabled]
    with TemporaryDirectory() as folder:
        raise SystemExit(int(asyncio.run(run(Path(folder), features))))
