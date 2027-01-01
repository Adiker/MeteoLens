"""Offline load probe. Run python -m tests.performance in the backend venv."""

import argparse
import asyncio
import gzip
import hashlib
import json
import logging
import resource
import sqlite3
import time
from datetime import UTC, date, datetime, timedelta
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
import pytest

from app.core.config import Settings
from app.db.engine import get_engine, reset_engine_cache
from app.db.repository import ObservationRepository
from app.imgw.archive import parse_hydro_daily_zip
from app.imgw.cache import SourceCache
from app.imgw.client import ImgwClient
from app.imgw.parsers import parse_source
from app.imgw.refresh import refresh_source
from app.imgw.sources import SOURCE_BY_KEY
from app.main import create_app
from app.normalization.models import SourceMetadata
from app.products.rendering import render_frame
from tests.grib_fixtures import encode_grib1_message
from tests.settings_helpers import apply_test_settings
from tests.test_archive_backfill import _hydro_line, _hydro_zip
from tests.test_product_rendering import _full_grid_values, _public_imgw_addrinfo, _seed_binary

N = 20
# p95 milliseconds, CPU ms/op, SQL statements/op including transaction control.
BUDGETS = {
    "sources": (15, 5, 0),
    "map": (150, 40, 0),
    "export": (180, 50, 0),
    "history": (110, 30, 3),
    "aggregate": (200, 80, 3),
    "import": (90, 75, 1520),
    "refresh": (100, 60, 110),
    "render": (200, 200, 0),
    "png_hit": (5, 5, 0),
}


def fingerprint(data):
    # Dynamic timestamps and TTL age are still tested separately.
    stable = {k: v for k, v in data.items() if k not in ("generated_at", "cache", "retrieved_at")}
    if "sources" in stable:
        for item in stable["sources"]:
            item["cache"].pop("age_seconds", None)
    return hashlib.sha256(json.dumps(stable, sort_keys=True).encode()).hexdigest()


async def run(root, check):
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
    statements = 0
    failures = []

    def trace(sql):
        nonlocal statements
        statements += 1

    connect = sqlite3.connect

    def traced(*args, **kwargs):
        db = connect(*args, **kwargs)
        db.set_trace_callback(trace)
        return db

    async def measure(name, task, concurrency=1):
        await task()
        sql = statements
        cpu = time.process_time()
        samples = []

        async def sample():
            start = time.perf_counter()
            await task()
            samples.append((time.perf_counter() - start) * 1000)

        for _ in range(N // concurrency):
            await asyncio.gather(*(sample() for _ in range(concurrency)))
        cpu = (time.process_time() - cpu) * 1000 / N
        samples.sort()
        p95 = samples[ceil(0.95 * N) - 1]
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
        queries = (statements - sql) / N
        print(
            json.dumps(
                dict(
                    case=name,
                    n=N,
                    concurrency=concurrency,
                    p50=round(samples[N // 2 - 1], 2),
                    p95=round(p95, 2),
                    cpu_ms=round(cpu, 2),
                    peak_mib=round(rss, 1),
                    sql=queries,
                )
            ),
            flush=True,
        )
        ms, cpu_limit, sql_limit = BUDGETS[name]
        if p95 > ms or cpu > cpu_limit or queries > sql_limit or rss > 512:
            failures.append(name)

    with pytest.MonkeyPatch.context() as mp:
        apply_test_settings(mp, settings)
        mp.setattr(sqlite3, "connect", traced)
        start = time.perf_counter()
        app = create_app()
        async with app.router.lifespan_context(app):
            startup = 1000 * (time.perf_counter() - start)
            print("startup_ms", round(startup, 2))
            if startup > 150:
                failures.append("startup")
            logging.disable(logging.INFO)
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
            db = get_engine()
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
            db.commit()
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://local/api/v1/"
            ) as client:
                for name, path in {
                    "map": "map/layers?layers=hydro_stations",
                    "sources": "sources",
                    "history": "stations/hydro:1/observations?limit=500",
                    "aggregate": "stations/hydro:1/observations?metric=flow&interval=1h&limit=500",
                    "export": "export/map.geojson?layers=hydro_stations",
                }.items():

                    async def request(path=path):
                        response = await client.get(path)
                        response.raise_for_status()
                        return response

                    start = time.perf_counter()
                    response = await request()
                    cold_ms = 1000 * (time.perf_counter() - start)
                    if name == "map" and cold_ms > 300:
                        failures.append("cold map")
                    print(
                        name,
                        "first_ms",
                        round(cold_ms, 2),
                        "body_bytes",
                        len(response.content),
                        "gzip1_bytes",
                        len(gzip.compress(response.content, compresslevel=1)),
                        "sha256",
                        fingerprint(response.json()),
                    )
                    data = response.json()
                    if name == "map":
                        features = data["layers"][0]["geojson"]["features"]
                        assert (
                            len(features) == 500 and data["cache"][0]["status"]["status"] == "stale"
                        )
                    if name == "export":
                        assert len(data["features"]) == 500 and data["processed_notice"]
                    if name in ("history", "aggregate"):
                        assert data["observations"]
                    await measure(name, request, 4)

            archive = _hydro_zip([_hydro_line(station=str(100000000 + i)) for i in range(500)])
            repo = ObservationRepository()

            async def ingest():
                items, warnings, duplicates = parse_hydro_daily_zip(
                    archive,
                    source_url="https://example.test/codz_2024.zip",
                    import_run_id="bench",
                    imported_at=stamp,
                    observed_from=date(2023, 11, 1),
                    observed_to=date(2023, 11, 1),
                    source_file_sha256="a" * 64,
                    source_file_last_modified=None,
                    settings=settings,
                )
                assert len(items) == 1500 and not warnings and not duplicates
                counts = repo.sync_archive_observations(
                    items,
                    source_key="hydro",
                    archive_kind="hydro_daily",
                    observed_from=datetime(2023, 11, 1, tzinfo=UTC),
                    observed_to=datetime(2023, 11, 2, tzinfo=UTC),
                )
                assert counts["unchanged"] + counts["inserted"] == 1500

            await measure("import", ingest)
            transport = httpx.MockTransport(lambda req: httpx.Response(200, json=rows[:100]))
            upstream = ImgwClient(base_url="https://example.test", transport=transport)

            async def refresh():
                result = await refresh_source(
                    source=SOURCE_BY_KEY["hydro"],
                    cache=SourceCache(settings.cache_dir),
                    client=upstream,
                )
                assert result.status == "success" and result.record_count == 100

            await measure("refresh", refresh)
            filename = "202607040000_202607040300_lfff00030000"
            product = "COSMO_HVD_00_00"
            _seed_binary(
                settings,
                product,
                filename,
                encode_grib1_message(_full_grid_values() + 250, p1_hours=3, bits_per_value=16),
            )

            async def render(cold=True):
                result = render_frame(
                    settings,
                    product_id=product,
                    filename=filename,
                    url=f"https://danepubliczne.imgw.pl/pl/d/{filename}",
                    variable_key="t2m",
                )
                assert result.metadata["attribution"] and result.from_cache != cold
                if cold:
                    result.png_path.unlink()

            with (
                patch("socket.getaddrinfo", _public_imgw_addrinfo),
                patch("app.products.rendering._download_binary", side_effect=AssertionError),
            ):
                await measure("render", render)
                render_frame(
                    settings,
                    product_id=product,
                    filename=filename,
                    url=f"https://danepubliczne.imgw.pl/pl/d/{filename}",
                    variable_key="t2m",
                )
                await measure("png_hit", lambda: render(False))
        reset_engine_cache()
    if check and failures:
        raise SystemExit(f"Budget exceeded: {failures}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    with TemporaryDirectory() as folder:
        asyncio.run(run(Path(folder), parser.parse_args().check))
