"""Public boundary and real child-process cleanup, without fetching a source."""

import asyncio
import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.reports import runner
from app.reports.models import MAX_PDF_BYTES, ReportError
from app.reports.queries import FreshnessQuery

BASE = "/api/v1/reports/"
STATION = "station.pdf?station_id=hydro:1&from=2026-01-01&to=2026-01-31"
MAP = "map.pdf?layers=hydro_stations&bbox=14,48,23,55"


@pytest.mark.parametrize(
    "path",
    [
        "station.pdf",
        STATION.replace("01-31", "02-01"),
        STATION.replace("2026-01-31", "2025-12-31"),
        STATION.replace("2026-01-31", "2026-02-31"),
        STATION.replace("2026-01-01", "1767225600"),
        STATION.replace("hydro:1", "hydro:..%2Fetc%2Fpasswd"),
        STATION + "&station_id=meteo:1",
        STATION + "&metric=flow%3Brm%20-x",
        STATION + "&metric=%3Cimg%3E",
        STATION + "&limit=501",
        "warning.pdf?warning_id=warningsmeteo:x%0d%0aHeader",
        "freshness.pdf?url=https://invalid.example/",
        "freshness.pdf?template=file:///etc/passwd",
        "location.pdf?lat=NaN&lon=10",
        "location.pdf?lat=91&lon=10",
        "location.pdf?lat=0&lon=1&radius_km=501",
        MAP + "&product_id=..%2Fsecret",
        MAP + "&frame_time=2026-01-01T10:00:00Z",
        MAP + "&layers=warnings_meteo",
        MAP.replace("hydro_stations", "not_a_layer"),
        MAP.replace("hydro_stations", "hydro_stations," * 5 + "warnings_hydro"),
        MAP.replace("14,48", "24,48"),
        MAP.replace("14,48", "nan,48"),
        MAP + "&token=" + "X" * 2048,
    ],
)
def test_bad_parameters_cannot_start_worker(monkeypatch, path):
    async def unexpected(*args):
        pytest.fail("invalid report reached the renderer")

    monkeypatch.setattr("app.api.reports.run_report", unexpected)
    response = TestClient(create_app()).get(BASE + path)
    assert response.status_code == 422
    assert response.json()["detail"]["error"]["code"] == "invalid_report"
    assert len(response.content) < 150


def test_reports_have_separate_proxy_limits_and_binary_schema():
    deploy = Path(__file__).resolve().parents[2] / "deploy/nginx"
    assert "zone=pdf_report:10m rate=6r/m" in (deploy / "nginx.conf").read_text()
    nginx = (deploy / "frontend.conf").read_text().split("location ^~ /api/v1/reports/ {")[1]
    assert "limit_req zone=pdf_report burst=1 nodelay;" in nginx.split("}")[0]
    paths = create_app().openapi()["paths"]
    for kind in ("station", "freshness", "map", "warning", "location"):
        route = paths[f"{BASE}{kind}.pdf"]
        assert set(route) == {"get"}
        content = route["get"]["responses"]["200"]["content"]
        assert content["application/pdf"]["schema"]["format"] == "binary"


@pytest.fixture
def children(monkeypatch):
    spawned = []
    start = asyncio.create_subprocess_exec

    async def fake_worker(executable, *args, **kwargs):
        assert executable == sys.executable
        assert args == ("-B", "-m", "app.reports.worker")
        assert "METEOLENS_ADMIN_TOKEN" not in kwargs["env"]
        child = await start(executable, "-c", "import time; time.sleep(20)", **kwargs)
        spawned.append(child)
        return child

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_worker)
    return spawned


@pytest.mark.asyncio
async def test_busy_timeout_abort_and_recovery(children, monkeypatch):
    app = create_app()
    url = BASE + "freshness.pdf"
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        for cancel in (False, True):
            monkeypatch.setattr(runner, "DEADLINE", 5 if cancel else 0.3)
            active = asyncio.create_task(client.get(url))
            async with asyncio.timeout(2):
                while len(children) < int(cancel) + 1:
                    await asyncio.sleep(0.005)
            assert (await client.get("/health/live")).is_success
            assert (await client.get("/api/v1/sources")).is_success
            busy = await client.get(url)
            assert busy.status_code == 503
            assert busy.json()["detail"]["error"]["code"] == "report_busy"
            assert busy.headers["Retry-After"] == "1"
            if cancel:
                active.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await active
            else:
                assert (await active).status_code == 504
            assert children[-1].returncode is not None


@pytest.mark.asyncio
async def test_socket_disconnect_stops_process(children):
    from app.core.config import Settings

    class Closed:
        async def receive(self):
            return {"type": "http.disconnect"}

    with pytest.raises(ReportError, match="report_cancelled"):
        await runner.run_report(Closed(), Settings(_env_file=None), "freshness", FreshnessQuery())
    assert len(children) == 1 and children[0].returncode is not None


def test_oversize_worker_output_is_never_delivered(monkeypatch):
    start = asyncio.create_subprocess_exec

    async def oversized(executable, *args, **kwargs):
        return await start(executable, "-c", f"print('%PDF-' + 'x'*{MAX_PDF_BYTES})", **kwargs)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", oversized)
    response = TestClient(create_app()).get(BASE + "freshness.pdf")
    assert response.status_code == 422
    assert response.json()["detail"]["error"]["code"] == "report_limit"


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["/api/v1/busy", "/api/v1/test/render/hold"])
async def test_pdf_yields_without_a_worker_and_cancellation_releases_slot(path, monkeypatch):
    app = create_app()
    running, finish, spawned = asyncio.Event(), asyncio.Event(), asyncio.Event()

    @app.get(path)
    async def hold():
        running.set()
        await finish.wait()
        return {}

    async def render(*args):
        spawned.set()
        return b"%PDF-test"

    monkeypatch.setattr("app.api.reports.run_report", render)
    url = BASE + "freshness.pdf"
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client, asyncio.timeout(3):
        foreground = asyncio.create_task(client.get(path))
        await running.wait()
        assert not app.state.interactive_idle.is_set()
        queued = asyncio.create_task(client.get(url))
        await asyncio.sleep(0)
        busy = await client.get(url)
        assert busy.status_code == 503 and busy.headers["Retry-After"] == "1"
        assert not spawned.is_set()
        queued.cancel()
        with pytest.raises(asyncio.CancelledError):
            await queued
        assert not spawned.is_set()
        retry = asyncio.create_task(client.get(url))
        await asyncio.sleep(0)
        assert not spawned.is_set()
        finish.set()
        assert (await foreground).status_code == 200
        assert (await retry).content == b"%PDF-test"
        assert app.state.interactive_idle.is_set()


@pytest.mark.asyncio
async def test_continuous_analysis_cannot_starve_report(monkeypatch):
    from threading import Event

    from tests.test_extremes_api import QUERY, URL

    app = create_app()
    entered, release = Event(), Event()

    def analysis(*args):
        from app.services.extreme_series import AnalysisLimit

        entered.set()
        assert release.wait(3)
        raise AnalysisLimit

    async def render(*args):
        assert not release.is_set()
        return b"%PDF-test"

    monkeypatch.setattr("app.api.extremes.analyze", analysis)
    monkeypatch.setattr("app.api.reports.run_report", render)
    monkeypatch.setattr("app.main.PDF_YIELD_SECONDS", 0.05)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client, asyncio.timeout(2):
        active = asyncio.create_task(client.get(URL, params=QUERY))
        try:
            assert await asyncio.to_thread(entered.wait, 1)
            report = asyncio.create_task(client.get(BASE + "freshness.pdf"))
            await asyncio.sleep(0.01)
            assert not report.done()
            assert (await report).content == b"%PDF-test"
        finally:
            release.set()
            assert (await active).status_code == 422
