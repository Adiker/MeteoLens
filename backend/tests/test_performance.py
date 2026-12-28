"""Offline regression checks for the single-process performance limits."""

import asyncio
from datetime import UTC, datetime, timedelta

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.observability import metrics_response
from app.db.engine import ensure_db, get_engine
from app.db.repository import ObservationRepository
from app.imgw import cache as cache_module
from app.imgw.cache import SourceCache
from app.imgw.client import ImgwClient
from app.imgw.refresh import refresh_source
from app.imgw.sources import SOURCE_BY_KEY
from app.main import create_app
from app.products import grib1, rendering
from tests.grib_fixtures import encode_grib1_message
from tests.settings_helpers import apply_test_settings
from tests.test_frontend_api import _seed_cache, _settings


def test_snapshot_bound_invalidation_and_ttl(monkeypatch, tmp_path):
    monkeypatch.setattr(cache_module, "_snapshots", cache_module.OrderedDict())
    cache = SourceCache(tmp_path)
    for i in range(10):
        cache.write_error(source_key=str(i), error="down")
        assert cache.status(str(i), ttl_seconds=1).status == "error"
    assert len(cache_module._snapshots) == 8
    assert tmp_path / "0.json" not in cache_module._snapshots
    cache.write_success(
        source_key="hydro",
        retrieved_at=datetime.now(UTC) - timedelta(seconds=30),
        raw_payload=[{"value": None}],
        normalized_payload=[],
        parser_warnings=[],
        url="https://example.test",
    )
    first = cache.snapshot("hydro")
    assert cache.status("hydro", ttl_seconds=60).status == "fresh"
    assert cache.status("hydro", ttl_seconds=10).status == "stale"
    assert cache.snapshot("hydro") is first
    cache.read("hydro").raw_payload.clear()
    assert first.raw_payload == [{"value": None}]
    cache.write_error(source_key="hydro", error="timeout")
    assert cache.snapshot("hydro") is not first
    assert cache.status("hydro", ttl_seconds=60).status == "stale"
    monkeypatch.setattr(cache_module, "_MAX_FILE_BYTES", 1)
    assert cache.snapshot("hydro") is not cache.snapshot("hydro")
    (tmp_path / "hydro.json").unlink()
    assert cache.status("hydro", ttl_seconds=60).status == "empty"


def test_invalid_source_does_not_hide_healthy_map_or_stale_detail(monkeypatch, tmp_path):
    apply_test_settings(monkeypatch, _settings(tmp_path))
    cache = _seed_cache(tmp_path, ("hydro", "meteo"))
    cache.write_error(source_key="hydro", error="timeout")
    (tmp_path / "meteo.json").write_text("broken")
    client = TestClient(create_app())
    data = client.get("/api/v1/map/layers?layers=hydro_stations,meteo_stations").json()
    statuses = {item["source_key"]: item["status"] for item in data["cache"]}
    assert statuses["hydro"]["status"] == "stale" and statuses["hydro"]["error"] == "timeout"
    assert statuses["meteo"]["status"] == "invalid"
    props = data["layers"][0]["geojson"]["features"][0]["properties"]
    assert props["source"]["processed_notice"] and props["source"]["attribution"]
    assert any(o["value"] is None and o["missing"] for o in props["observations"])
    assert client.get("/api/v1/map/layers?layers=meteo_stations").status_code == 503
    for path in (
        "stations/hydro:151140030",
        "export/station/hydro:151140030.csv",
        "stations/hydro:151140030/observations",
    ):
        response = client.get("/api/v1/" + path)
        assert response.status_code == 200
        assert response.headers["X-MeteoLens-Cache-Status"] == "stale"
        assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.asyncio
async def test_slow_source_times_out_independently(monkeypatch, tmp_path):
    apply_test_settings(monkeypatch, _settings(tmp_path))
    cache = _seed_cache(tmp_path, ("hydro",))
    active = peak = 0

    async def handler(request):
        nonlocal active, peak
        active += 1
        peak = max(active, peak)
        try:
            if request.url.path.endswith("/hydro"):
                await asyncio.sleep(10)
            await asyncio.sleep(0.001)
            return httpx.Response(200, json=[])
        finally:
            active -= 1

    client = ImgwClient(
        base_url="https://example.test",
        max_retries=0,
        timeout_seconds=0.1,
        transport=httpx.MockTransport(handler),
    )
    failed, *healthy = await asyncio.gather(
        *(
            refresh_source(client=client, source=SOURCE_BY_KEY[key], cache=cache)
            for key in ("hydro", "meteo", "synop", "product")
        )
    )
    assert failed.status == "error" and "timed out" in failed.error
    assert peak == 3 and active == 0
    assert all(result.status == "success" for result in healthy)
    assert cache.status("hydro", ttl_seconds=999999999).status == "stale"


@pytest.mark.asyncio
async def test_overload_sheds_queries_but_health_and_recovery_work():
    app = create_app()
    full, release = asyncio.Event(), asyncio.Event()
    entered = 0

    @app.get("/api/v1/probe")
    async def probe():
        nonlocal entered
        entered += 1
        if entered == 4:
            full.set()
        await release.wait()
        return {}

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://local"
    ) as client:
        pending = [asyncio.create_task(client.get("/api/v1/probe")) for _ in range(4)]
        try:
            await asyncio.wait_for(full.wait(), timeout=3)
            assert (await client.get("/health/live")).status_code == 200
            busy = await asyncio.wait_for(client.get("/api/v1/probe"), timeout=3)
            assert busy.status_code == 503 and busy.headers["Retry-After"] == "1"
            assert busy.json()["detail"]["error"]["code"] == "query_busy"
            assert entered == 4
        finally:
            release.set()
            await asyncio.gather(*pending)
        assert (await client.get("/api/v1/probe")).status_code == 200
        assert b'meteolens_query_wait_seconds_count{result="busy"}' in metrics_response()[0]


def test_history_fast_path_and_duplicate_imports(monkeypatch, tmp_path):
    apply_test_settings(monkeypatch, Settings(database_url=f"sqlite:///{tmp_path}/data.db"))
    ensure_db()
    db = get_engine()
    trace = []
    db.set_trace_callback(trace.append)
    repo = ObservationRepository()
    repo.query_observations(station_id="hydro:1")
    assert len(trace) == 1
    plan = db.execute("EXPLAIN QUERY PLAN " + trace[0]).fetchall()
    assert any("idx_obs_station_time" in row["detail"] for row in plan)
    assert not any("TEMP B-TREE" in row["detail"] for row in plan)
    stamp = datetime(2025, 1, 1, tzinfo=UTC)
    row = dict(
        station_id="hydro:1",
        station_name="A",
        source_key="hydro",
        station_type="hydro",
        metric="flow",
        value=None,
        unit="m³/s",
        observed_at=stamp,
        retrieved_at=stamp,
        missing=True,
        raw_field="flow",
        import_run_id="test",
        import_source_url="https://example.test",
        source_station_id="1",
    )
    counts = repo.persist_archive_observations(
        [row] * 201 + [{**row, "missing": False, "value": 0.0}]
    )
    assert counts == dict(inserted=1, updated=1, unchanged=200, deleted=0)
    saved = repo.query_observations(station_id="hydro:1")[0]
    assert saved["value"] == 0 and not saved["missing"]


@pytest.mark.parametrize("width", [8, 13, 16, 24, 32])
def test_packed_decode_preserves_values_across_chunks_and_bitmap(width):
    values = (np.arange(10000).reshape(100, 100) % (2**width)).astype(float)
    mask = values % 7 != 2
    data = encode_grib1_message(values, bitmap=mask, bits_per_value=width)
    result = next(grib1.iter_records(data)).values()
    np.testing.assert_array_equal(result, np.where(mask, values, np.nan))


def test_truncated_grib_download_leaves_no_partial_file(monkeypatch, tmp_path):
    settings = Settings(cache_dir=tmp_path / "cache")

    def fail(*args, stream, **kwargs):
        stream.write(b"GRIB")
        raise rendering.RenderError("download_failed", "interrupted")

    monkeypatch.setattr(rendering, "_download_binary", fail)
    with pytest.raises(rendering.RenderError):
        rendering._read_or_fetch_binary(
            settings, product_id="COSMO_HVD_00_00", filename="frame", url="https://example.test"
        )
    assert not any(path.is_file() for path in tmp_path.rglob("*"))


def test_projection_cache_reuses_only_geometry():
    from app.products.rotated_grid import resample_to_mercator

    spec = rendering.EXPECTED_COSMO_GRID
    data = np.full((spec.nj, spec.ni), 7.25)
    first, bounds = resample_to_mercator(data, spec, width=700)
    data[:] = -3.1
    second, other = resample_to_mercator(data, spec, width=700)
    assert bounds == other
    np.testing.assert_array_equal(np.isnan(first), np.isnan(second))
    assert np.all(first[np.isfinite(first)] == 7.25)
    assert np.all(second[np.isfinite(second)] == -3.1)


def test_grib_bitmap_unpack_is_bounded_by_grid():
    raw = b"\x00" * 6 + b"\xff" * 1024
    np.testing.assert_array_equal(grib1._parse_bms(raw, expected=2), [True, True])
    with pytest.raises(grib1.Grib1Error, match="shorter"):
        grib1._parse_bms(raw[:7], expected=9)
