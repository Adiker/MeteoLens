"""Fixture-only coverage from normalized records and actual CODZ parsing to PDF text."""

from dataclasses import replace
from datetime import timedelta
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.db.engine import database_path_from_url
from app.imgw.cache import SourceCache
from app.main import create_app
from app.reports import pdf
from app.reports.models import MAX_PAGES, MAX_PDF_BYTES, Chart, ReportError, Text
from app.reports.pdf import PROCESSED, SOURCE, render_pdf
from app.reports.queries import StationQuery
from app.reports.station import build_station, read_series
from app.services.freshness import ALERTING_DISCLAIMER
from tests.report_samples import NOW, OUTSIDE, WEEK, archive, live, seed_station
from tests.report_samples import SOURCE as FILE_URL
from tests.test_briefings import _seed

URL = "/api/v1/reports/station.pdf"


@pytest.fixture
def settings(tmp_path, monkeypatch):
    return seed_station(tmp_path, monkeypatch)


def extract(data: bytes) -> str:
    reader = PdfReader(BytesIO(data))
    return " ".join(" ".join(page.extract_text() for page in reader.pages).split())


def test_single_snapshot_is_not_a_week_of_history(settings):
    series = read_series(settings, WEEK, NOW)
    assert (series.series_kind, series.series_origin) == ("snapshot", "live_refresh")
    assert series.origin_counts == {"live_refresh": 1}
    assert series.cache.status == "stale"
    assert series.points[0].data_delay_seconds == 900
    report = build_station(settings, WEEK, NOW)
    assert not any(isinstance(block, Chart) for block in report.blocks)
    text = extract(render_pdf(report))
    assert "Pojedynczy stan stacji" in text and "temperatura_wody" in text
    assert "2023-11-01 – 2023-11-07" in text
    assert "Pokrycie zapisów 2023-11-07 23:00:00 · liczba punktów 1" in text
    assert "nieaktualne (stale)" in text and "900 s" in text

    outside = read_series(settings, OUTSIDE, NOW)
    assert not outside.points and not outside.origin_counts
    assert outside.excluded == series.points
    text = extract(render_pdf(build_station(settings, OUTSIDE, NOW)))
    assert "brak punktów w zakresie" in text and "Poza zakresem" in text


def test_unknown_or_future_measurement_never_implies_zero_delay(settings):
    cache = SourceCache(settings.cache_dir)
    source = cache.read("hydro")
    row = source.normalized_payload[0]
    for at in (None, (NOW + timedelta(minutes=1)).isoformat()):
        row["observations"][0]["observed_at"] = at
        cache.write_success(
            source_key="hydro",
            url=source.url,
            retrieved_at=source.retrieved_at,
            raw_payload=[{}],
            normalized_payload=[row],
            parser_warnings=[],
        )
        series = read_series(settings, WEEK, NOW)
        assert not series.points and series.excluded[0].data_delay_seconds is None
        assert "nieznane" in extract(render_pdf(build_station(settings, WEEK, NOW)))


def test_mixed_daily_history_preserves_null_and_provenance(settings):
    archive()
    live(settings, 10)
    series = read_series(settings, WEEK, NOW)
    assert (series.series_kind, series.series_origin) == ("history", "mixed")
    assert series.origin_counts == {"live_refresh": 10, "archive_import": 3}
    assert series.points[1].value is None and series.points[1].missing_reason == "source_sentinel"
    assert series.points[4].value == 0 and series.points[4].origin == "live_refresh"
    assert series.points[0].data_delay_seconds is None
    assert series.points[3].data_delay_seconds == 480
    assert all(p.temporal_resolution == "1d" and p.daily for p in series.points[:3])
    report = build_station(settings, WEEK, NOW)
    charts = [block for block in report.blocks if isinstance(block, Chart)]
    assert [c.daily for c in charts] == [False, True]
    assert charts[1].points[1][1] is None
    data = render_pdf(report)
    assert data == render_pdf(build_station(settings, WEEK, NOW))
    text = extract(data)
    for phrase in [
        "Łęgi Żółte",
        "series_kind) history",
        "series_origin) mixed",
        "CODZ (1d)",
        "2023-11-02 null",
        "nieznane archive_import [1] source_sentinel",
        "not_provided_by_source",
        "2023-11-08 09:15:00",
        "480 s live_refresh",
        FILE_URL,
        series.points[0].source_file_sha256,
        "Last-Modified Tue, 07 Nov 2023",
        SOURCE,
        PROCESSED,
        ALERTING_DISCLAIMER,
    ]:
        assert phrase in text
    assert "00:00:00" not in text
    reader = PdfReader(BytesIO(data))
    assert reader.root_object["/Lang"] == "pl-PL"
    assert reader.metadata.author == "MeteoLens"
    assert reader.metadata.creation_date == NOW
    assert SOURCE in reader.metadata.subject and PROCESSED in reader.metadata.subject
    assert all("/Annots" not in page for page in reader.pages)


def test_archive_only_current_failure_and_empty_coverage(settings):
    archive()
    (settings.cache_dir / "hydro.json").write_text("private error")
    series = read_series(settings, WEEK, NOW)
    assert series.series_origin == "archive_import" and series.cache.status == "invalid"
    text = extract(render_pdf(build_station(settings, WEEK, NOW)))
    assert "uszkodzone" in text and "private" not in text
    assert not read_series(settings, OUTSIDE, NOW).points


def test_synop_only_gets_wmo_credit_when_reviewed_coordinates_used(settings, tmp_path):
    seeded = _seed(tmp_path / "synop")
    settings.cache_dir = seeded.cache_dir
    settings.geometry_dir = seeded.geometry_dir
    query = StationQuery.model_validate(
        {
            "station_id": "synop:12295",
            "from": "2026-06-30",
            "to": "2026-06-30",
        }
    )
    report = build_station(settings, query, NOW)
    assert "WMO OSCAR/Surface" in extract(render_pdf(report))
    assert "WMO OSCAR/Surface" in PdfReader(BytesIO(render_pdf(report))).metadata.subject
    settings.geometry_dir = tmp_path / "missing"
    fallback = build_station(settings, query, NOW)
    assert not fallback.credits and "brak współrzędnych" in fallback.subtitle


def test_full_download_row_bound_read_only_and_paginated(settings):
    live(settings, 500)
    paths = [database_path_from_url(settings.database_url), settings.cache_dir / "hydro.json"]
    original = [path.read_bytes() for path in paths]
    client = TestClient(create_app())
    params = WEEK.model_dump(mode="json", by_alias=True)
    response = client.get(URL, params=params)
    assert response.status_code == 200
    assert 0 < len(response.content) <= MAX_PDF_BYTES
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == 'attachment; filename="meteolens-station.pdf"'
    assert "no-store" in response.headers["cache-control"]
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert original == [path.read_bytes() for path in paths]
    reader = PdfReader(BytesIO(response.content))
    assert 2 < len(reader.pages) <= MAX_PAGES
    for index, page in enumerate(reader.pages, start=1):
        assert float(page.mediabox.width) == pytest.approx(595.276, abs=0.01)
        assert float(page.mediabox.height) == pytest.approx(841.89, abs=0.01)
        text = " ".join(page.extract_text().split())
        assert f"Strona {index}" in text and "Stan wody · cm" in text
        assert "Pomiar / dzień" in text and SOURCE in text and ALERTING_DISCLAIMER in text
        for ref in page["/Resources"]["/Font"].values():
            font = ref.get_object()
            assert "/ToUnicode" in font and "/FontFile2" in font["/FontDescriptor"]
    assert "2023-11-07 19:10:00" in text
    live(settings, 501)
    overflow = client.get(URL, params=params)
    assert overflow.status_code == 422
    assert overflow.json()["detail"]["error"]["code"] == "report_limit"


def test_inert_text_and_page_limit(settings, monkeypatch):
    report = build_station(settings, WEEK, NOW)
    literal = "<img src='file:///example'> $(echo test)"
    data = render_pdf(replace(report, blocks=[Text(literal)]))
    assert literal in extract(data)
    assert "/Annots" not in PdfReader(BytesIO(data)).pages[0]
    monkeypatch.setattr(pdf, "MAX_PAGES", 1)
    with pytest.raises(ReportError, match="report_limit"):
        render_pdf(replace(report, blocks=[Text("długi akapit " * 900)]))


def test_print_text_has_contrast_on_white_and_shaded_rows():
    def luminance(color: str):
        rgb = bytes.fromhex(color[1:])
        srgb = [v / 255 for v in rgb]
        linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in srgb]
        return sum(v * w for v, w in zip(linear, [0.2126, 0.7152, 0.0722], strict=True))

    for ink in [pdf.INK, pdf.TEAL, pdf.MUTED]:
        for paper in ["#FFFFFF", pdf.PALE, "#FFF2D6"]:
            assert (luminance(paper) + 0.05) / (luminance(ink) + 0.05) >= 4.5
