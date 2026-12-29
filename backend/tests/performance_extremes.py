"""Offline cross-load probe for Stage 27. Run python -m tests.performance_extremes --check."""

import argparse
import asyncio
import json
import resource
import time
from datetime import UTC, datetime, timedelta
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import pytest

from app.core.config import Settings
from app.db.engine import get_engine, reset_engine_cache
from app.imgw.cache import SourceCache
from app.imgw.parsers import parse_source
from app.main import create_app
from app.normalization.models import SourceMetadata
from tests.performance import BUDGETS, N
from tests.settings_helpers import apply_test_settings

HISTORY = "stations/hydro:1/observations?limit=500"
ANALYSIS = (
    "extremes?station_ids=hydro:123456789&metric=flow&start=2021-01-01&end=2021-12-31"
    "&reference_start=2011&reference_end=2020&threshold=10&direction=gte&percentile=95&limit=10"
)
P95_MS = {HISTORY: BUDGETS["history"][0], ANALYSIS: 1000}


def seed(settings: Settings) -> None:
    # Keep Stage 25's cache and history shapes, even on a checkout without Stage 27.
    stamp = datetime(2026, 1, 1, tzinfo=UTC)
    source = SourceMetadata(
        source_key="hydro", url="https://example.test/hydro", retrieved_at=stamp
    )
    rows = [
        dict(
            id_stacji=str(i),
            stacja=f"S{i}",
            lat=50 + i % 30 / 10,
            lon=16 + i % 70 / 10,
            stan_wody="234",
            stan_wody_data_pomiaru="2026-01-01 00:00:00",
            przeplyw="0.11",
            temperatura_wody=None,
        )
        for i in range(500)
    ]
    parsed = parse_source("hydro", rows, source)
    SourceCache(settings.cache_dir).write_success(
        source_key="hydro",
        url=source.url,
        raw_payload=rows,
        retrieved_at=stamp,
        parser_warnings=parsed.warnings,
        normalized_payload=[r.model_dump(mode="json") for r in parsed.records],
    )
    first = datetime(2011, 1, 1, tzinfo=UTC)
    last = datetime(2022, 1, 1, tzinfo=UTC)
    with get_engine() as db:
        db.executemany(
            """INSERT INTO observation_history
            (station_id,station_name,station_type,source_key,metric,observed_at,
            retrieved_at,value,raw_field) VALUES ('hydro:1','S1','hydro','hydro',?,?,?,?,?)""",
            (
                (
                    metric,
                    (stamp + timedelta(minutes=i)).isoformat(),
                    stamp.isoformat(),
                    i / 10,
                    metric,
                )
                for i in range(10000)
                for metric in ("flow", "water_level", "water_temperature")
            ),
        )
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
                for i in range((last - first).days)
            ),
        )


async def sample(
    client: httpx.AsyncClient, path: str, delay: float
) -> tuple[float, httpx.Response]:
    if delay and path == HISTORY:
        await asyncio.sleep(delay)
    start = time.perf_counter()
    response = await client.get(path)
    elapsed = (time.perf_counter() - start) * 1000
    response.raise_for_status()
    return elapsed, response


async def measure(client: httpx.AsyncClient, concurrent: bool, delay: float) -> list[str]:
    # Each batch starts the optional analysis first. No serial waiting between launches.
    paths = ([ANALYSIS] if concurrent else []) + [HISTORY] * 4
    timings: dict[str, list[float]] = {path: [] for path in paths}
    sizes: dict[str, int] = {}
    for batch in range(N + 1):
        results = await asyncio.gather(*(sample(client, path, delay) for path in paths))
        # Check row counts after timing each concurrent batch.
        for path, (elapsed, response) in zip(paths, results, strict=True):
            data = response.json()
            if path == HISTORY:
                assert len(data["observations"]) == 500
            else:
                target = data["stations"][0]["target"]
                assert target["observed_days"] == 365 and target["reference"]["valid_years"] == 10
            if batch:
                timings[path].append(elapsed)
                sizes[path] = max(sizes.get(path, 0), len(response.content))

    failures = []
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    if peak > 512:
        failures.append("peak RSS")
    for path, samples in timings.items():
        name = "history" if path == HISTORY else "extremes"
        samples.sort()
        p95 = samples[ceil(len(samples) * 0.95) - 1]
        print(
            json.dumps(
                {
                    "case": name,
                    "concurrent_analysis": concurrent,
                    "read_delay_ms": delay * 1000,
                    "n": len(samples),
                    "p50_ms": round(samples[len(samples) // 2 - 1], 2),
                    "p95_ms": round(p95, 2),
                    "max_ms": round(samples[-1], 2),
                    "max_bytes": sizes[path],
                    "peak_mib": round(peak, 1),
                    "p95_limit_ms": P95_MS[path],
                }
            ),
            flush=True,
        )
        if p95 > P95_MS[path]:
            failures.append(name)
    return failures


async def run(root: Path, concurrent: bool, delay: float) -> list[str]:
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{root}/bench.db",
        cache_dir=root / "cache",
        geometry_dir=root / "geometry",
        refresh_enabled=False,
        sync_on_startup=False,
        product_refresh_enabled=False,
        log_level="WARNING",
    )
    with pytest.MonkeyPatch.context() as mp:
        apply_test_settings(mp, settings)
        app = create_app()
        try:
            async with app.router.lifespan_context(app):
                seed(settings)
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://local/api/v1/"
                ) as client:
                    return await measure(client, concurrent, delay)
        finally:
            reset_engine_cache()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--stagger", action="store_true", help="Submit reads 10 ms after analysis")
    mode.add_argument("--reads-only", action="store_true", help="Run on either branch")
    args = parser.parse_args()
    with TemporaryDirectory() as folder:
        failures = asyncio.run(run(Path(folder), not args.reads_only, 0.010 if args.stagger else 0))
    if args.check and failures:
        raise SystemExit(f"Budget exceeded: {failures}")
