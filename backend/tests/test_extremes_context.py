"""Offline geometry, analysis admission and load shedding."""

import asyncio
from pathlib import Path
from threading import Event

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import extremes
from app.core.config import Settings
from app.main import create_app
from tests.settings_helpers import apply_test_settings
from tests.test_extremes_api import QUERY, URL


def test_context_only_uses_reviewed_local_geometry(monkeypatch, tmp_path):
    root = Path(__file__).resolve().parents[2]
    for loaded, directory in ((False, tmp_path), (True, root / "data/geometry")):
        apply_test_settings(monkeypatch, Settings(geometry_dir=directory))
        result = TestClient(create_app()).get(URL + "/context").json()
        if not loaded:
            assert not result["stations"] and not result["boundaries"]["features"]
            assert set(result["missing_fields"]) == {"synop_stations", "teryt_voivodeships"}
            continue
        assert not result["missing_fields"]
        assert len(result["boundaries"]["features"]) == 16
        assert "Państwowy Rejestr Granic" in " ".join(result["attributions"])
        assert "WMO OSCAR" in " ".join(result["attributions"])
        site = next(site for site in result["stations"] if site["id"] == "synop:12330")
        assert "Poznań" in site["properties"]["name"]
        assert site["geometry"]["type"] == "Point"
        assert "observations" not in site["properties"]


@pytest.mark.asyncio
async def test_analysis_has_independent_slot_and_releases_it(monkeypatch, tmp_path):
    apply_test_settings(monkeypatch, Settings(database_url=f"sqlite:///{tmp_path}/analysis.db"))
    entered, finish = Event(), Event()
    analyze = extremes.analyze

    def slow(query, idle):
        entered.set()
        assert finish.wait(5)
        return analyze(query, idle)

    monkeypatch.setattr(extremes, "analyze", slow)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://local"
    ) as client:
        pending = asyncio.create_task(client.get(URL, params=QUERY))
        try:
            assert await asyncio.to_thread(entered.wait, 2)
            busy = await client.get(URL, params=QUERY)
            assert busy.status_code == 503 and busy.headers["Retry-After"] == "1"
            assert busy.json()["detail"]["error"]["code"] == "query_busy"
            assert (await client.get("/api/v1/sources")).status_code == 200
            assert (await client.get("/health/live")).status_code == 200
        finally:
            finish.set()
            response = await pending
        assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
        assert (await client.get(URL, params={"a": "x" * 2049})).status_code == 414
        assert (await client.get(URL, params=QUERY)).status_code == 200


def test_proxy_rate_limits_analysis():
    config = Path(__file__).resolve().parents[2] / "deploy/nginx"
    server = (config / "frontend.conf").read_text()
    assert "location = /api/v1/extremes" in server
    assert "limit_req zone=archive_analysis burst=2 nodelay;" in server
    assert "zone=archive_analysis:10m rate=10r/m;" in (config / "nginx.conf").read_text()
