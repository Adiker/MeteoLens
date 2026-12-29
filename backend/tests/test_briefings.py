"""Offline products, warning coverage and map filters. No real geometry or network."""

import json
import shutil
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.core.config import Settings
from app.imgw.cache import SourceCache
from app.imgw.parsers import parse_source
from app.main import create_app
from app.normalization.models import SourceMetadata
from app.products.detail_cache import ProductDetailCache
from app.reports.briefings import build_briefing
from app.reports.models import MapGraphic, Report, ReportError, Table
from app.reports.queries import FreshnessQuery, LocationQuery, MapQuery, WarningQuery
from app.services.freshness import ALERTING_DISCLAIMER
from tests.settings_helpers import apply_test_settings
from tests.test_parsers import FIXTURES, load_fixture

NOW = datetime(2026, 6, 30, 14, tzinfo=UTC)
MAP = MapQuery(
    layers="synop_stations,hydro_stations,meteo_stations,warnings_meteo,warnings_hydro",
    bbox="13,48,25,55",
    product_id="COMPO_SRI.comp.sri",
    frame_time=NOW,
)
WARNING = WarningQuery(warning_id="warningsmeteo:Sk20260630043222424")
LOCATION = LocationQuery(lat=50.5, lon=19.1, radius_km=400)
QUERIES = [LOCATION, WARNING, MAP, FreshnessQuery()]


def _write(settings: Settings, key: str, raw: list[dict], age: int = 60) -> None:
    meta = SourceMetadata(
        source_key=key,
        url=f"https://example.invalid/{key}",
        retrieved_at=NOW - timedelta(seconds=age),
    )
    parsed = parse_source(key, raw, meta)
    SourceCache(settings.cache_dir).write_success(
        source_key=key,
        url=meta.url,
        retrieved_at=meta.retrieved_at,
        raw_payload=raw,
        normalized_payload=[r.model_dump(mode="json") for r in parsed.records],
        parser_warnings=parsed.warnings,
    )


def _seed(path: Path) -> Settings:
    settings = Settings(
        _env_file=None,
        cache_dir=path / "cache",
        geometry_dir=path / "geometry",
        database_url=f"sqlite:///{path}/test.sqlite3",
        refresh_enabled=False,
        sync_on_startup=False,
    )
    # Distinct credits ensure that unrelated providers cannot leak into a report.
    shutil.copytree(FIXTURES / "geometry", settings.geometry_dir, dirs_exist_ok=True)
    manifest_path = settings.geometry_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    for item in manifest["datasets"]:
        label = {
            "hydro_basins": "PGW Wody Polskie (CC BY 4.0)",
            "synop_stations": "WMO OSCAR/Surface",
        }.get(item["key"], "PRG / GUGiK")
        item["attribution"] = f"Przykład atrybucji {label} · geometria syntetyczna"
    manifest_path.write_text(json.dumps(manifest))
    for key in ["synop", "hydro", "meteo", "warningshydro", "warningsmeteo"]:
        rows = load_fixture(key)
        if key == "warningsmeteo":
            rows[0].update(nazwa_zdarzenia="Burze (przykład testowy)", teryt=["1205", "1299"])
        if key == "warningshydro":
            rows[0].update(zdarzenie="Próbne ostrzeżenie hydrologiczne")
        _write(settings, key, rows, age=900 if key == "hydro" else 60)
    return settings


def sample_reports(path: Path) -> list[Report]:
    """Render these models with render_pdf for manual A4 inspection."""
    settings = _seed(path)
    return [build_briefing(settings, query, NOW) for query in QUERIES]


@pytest.fixture
def settings(tmp_path) -> Settings:
    return _seed(tmp_path)


def _graphic(report: Report) -> MapGraphic:
    return next(block for block in report.blocks if isinstance(block, MapGraphic))


def _rows(report: Report, column: str) -> list[list[str]]:
    return next(b.rows for b in report.blocks if isinstance(b, Table) and b.headers[0] == column)


def test_location_distinguishes_unresolved_fallback_from_polygon_match(settings):
    hydro = load_fixture("warningshydro")
    hydro[0]["obszary"][0]["kod_zlewni"] = ["unknown"]
    _write(settings, "warningshydro", hydro)
    report = build_briefing(settings, LOCATION, NOW)
    assert _graphic(report).focus == (19.1, 50.5)
    assert len(_graphic(report).markers) == 2
    storm, drought = _rows(report, "Zjawisko")
    assert "Burze" in storm[0] and "Punkt w obszarze" in storm[1]
    assert "Susza" in drought[0] and "Brak dopasowania punktu" in drought[1]
    assert "null" in str(report) and "0,0 mm" in str(report)
    assert "lokalnych reguł" in str(report)
    assert "PGW" not in str(report.credits)


def test_warning_source_and_unknown_fields_are_explicit(settings):
    rows = load_fixture("warningsmeteo")
    rows[0].update(teryt=["1299"], opublikowano=None, prawdopodobienstwo=None)
    _write(settings, "warningsmeteo", rows)
    report = build_briefing(settings, WARNING, NOW)
    assert _rows(report, "Od UTC")[0][-1] == "nieznane"
    assert "prawdopodobienstwo" in str(report) and "opublikowano" in str(report)
    assert _rows(report, "Kod")[0][-1] == "geometry_not_found"
    assert not any(isinstance(b, MapGraphic) for b in report.blocks)
    assert not report.credits
    _write(settings, "warningsmeteo", [rows[0], {**rows[0], "stopien": "1"}])
    with pytest.raises(ReportError, match="ambiguous_warning"):
        build_briefing(settings, WARNING, NOW)


def test_map_applies_station_filters_and_never_mutates_cached_synop(settings):
    full = build_briefing(settings, MAP, NOW)
    assert len(_graphic(full).markers) == 3
    assert len(_graphic(full).warning_paths) == 2
    assert _rows(full, "Warstwa")[0][2] == "1"
    assert "Warstwa niedostępna" in str(full)
    assert all(label in str(full.credits) for label in ["WMO", "GUGiK", "PGW"])
    assert SourceCache(settings.cache_dir).snapshot("synop").records[0].lat is None
    limited = build_briefing(settings, MAP.model_copy(update={"stale_only": True}), NOW)
    assert _graphic(limited).markers == [(14.8217, 51.5253)]
    assert "WMO" not in str(limited.credits)
    assert len(_graphic(limited).warning_paths) == 2
    no_delay = build_briefing(settings, MAP.model_copy(update={"max_delay_minutes": 5}), NOW)
    assert not _graphic(no_delay).markers
    small = MapQuery(layers="warnings_meteo,meteo_stations", bbox="20,52,22,53")
    clipped = build_briefing(settings, small, NOW)
    assert not _graphic(clipped).warning_paths and len(_graphic(clipped).markers) == 1
    assert "Zasięg nieznany" in str(clipped)


def test_absent_geometry_and_invalid_source_are_visible_and_read_only(settings):
    settings.geometry_dir = settings.geometry_dir / "missing"
    (settings.cache_dir / "hydro.json").write_text("private failure")
    report = build_briefing(
        settings, MapQuery(layers="hydro_stations,synop_stations", bbox="10,45,28,59"), NOW
    )
    assert not settings.geometry_dir.exists()
    assert "Brak geometrii" in str(report) and "uszkodzone" in str(report)
    assert _rows(report, "Warstwa")[0][1] == "brak danych"
    assert "private failure" not in str(report)
    assert not report.credits


def test_freshness_uses_controlled_time_and_hides_internal_errors(settings):
    SourceCache(settings.cache_dir).write_error(source_key="meteo", error="/private/path")
    report = build_briefing(settings, FreshnessQuery(), NOW)
    rows = _rows(report, "Źródło")
    assert rows[0][1:4] == ["aktualne", "2026-06-30 13:59:00", "60 s / 600 s"]
    assert rows[1][1] == "nieaktualne" and rows[2][-1] == "Błąd pobrania"
    assert rows[5][4] == "brak"
    assert "/private" not in str(report)
    later = build_briefing(settings, FreshnessQuery(), NOW + timedelta(hours=1))
    assert _rows(later, "Źródło")[0][1] == "nieaktualne"


def test_cosmo_checks_only_local_listing_and_reports_stale_missing_frames(settings):
    product = "COSMO_HVD_00_00"
    query = MAP.model_copy(update={"product_id": product})
    assert "Brak lokalnego wykazu" in str(build_briefing(settings, query, NOW))
    assert not (settings.cache_dir / "product_details").exists()
    ProductDetailCache(settings.cache_dir).write_success(
        product_id=product,
        url="https://example.invalid",
        retrieved_at=NOW - timedelta(days=1),
        files=load_fixture("product_detail/COSMO_HVD_00_00"),
    )
    report = build_briefing(settings, query, NOW)
    assert "Brak wybranej klatki" in str(report) and "Wykaz nieaktualny" in str(report)
    present = query.model_copy(update={"frame_time": NOW.replace(hour=3)})
    assert "Klatka w wykazie" in str(build_briefing(settings, present, NOW))


def test_large_map_caps_markers_preserving_layer_count(settings):
    _write(settings, "hydro", load_fixture("hydro") * 1001)
    report = build_briefing(settings, MapQuery(layers="hydro_stations", bbox=MAP.bbox), NOW)
    assert len(_graphic(report).markers) == 1000
    assert "pierwsze 1000" in str(report)
    assert _rows(report, "Warstwa")[0][1] == "1001"


def test_samples_have_stable_text_and_correct_attribution(tmp_path):
    from app.reports.pdf import render_pdf

    for report in sample_reports(tmp_path):
        pdf = render_pdf(report)
        assert pdf == render_pdf(report)
        reader = PdfReader(BytesIO(pdf))
        text = " ".join(" ".join(page.extract_text() for page in reader.pages).split())
        for phrase in [report.title, "IMGW-PIB", "przetworzone", ALERTING_DISCLAIMER]:
            assert phrase in text
        for credit in report.credits:
            assert credit in text and credit in reader.metadata.subject
        assert all(abs(float(p.mediabox.height) - 841.89) < 0.1 for p in reader.pages)


def test_briefing_routes_generate_real_pdf_downloads(settings, monkeypatch):
    apply_test_settings(monkeypatch, settings)
    client = TestClient(create_app())
    for kind, query in zip(["location", "warning", "map", "freshness"], QUERIES, strict=True):
        params = query.model_dump(mode="json", exclude_none=True)
        if kind == "map":
            params["layers"] = ",".join(params["layers"])
            params["bbox"] = ",".join(map(str, params["bbox"]))
        response = client.get(f"/api/v1/reports/{kind}.pdf", params=params)
        assert response.status_code == 200 and response.headers["content-type"] == "application/pdf"
        assert f"meteolens-{kind}.pdf" in response.headers["content-disposition"]
        assert PdfReader(BytesIO(response.content)).pages[0].extract_text()


def test_map_printed_api_paths_replay_same_selection(settings, monkeypatch):
    from app.reports.models import Text

    apply_test_settings(monkeypatch, settings)
    client = TestClient(create_app())
    report = build_briefing(settings, MAP, NOW)
    urls = [b.body for b in report.blocks if isinstance(b, Text) and b.body.startswith("/api/v1/")]
    geojson, state = [client.get(url) for url in urls]
    assert geojson.status_code == state.status_code == 200
    assert geojson.json()["type"] == "FeatureCollection"
    assert state.json()["active_layers"] == MAP.layers
    assert state.json()["view"]["bbox"] == "13.0,48.0,25.0,55.0"


def test_area_credit_is_retained_for_negative_match_and_partial_context(settings):
    report = build_briefing(settings, LOCATION, NOW)
    # The test basin lies outside the selected point and is skipped in the
    # warning list, but the spatial comparison still used that geometry.
    assert len(_rows(report, "Zjawisko")) == 1
    assert "PGW Wody Polskie" in str(report.credits)
    hydro = WarningQuery(warning_id="warningshydro:31:2026-05-17 08:45:07")
    detailed = build_briefing(settings, hydro, NOW)
    assert "PGW Wody Polskie" in str(detailed.credits)
    assert "WMO" not in str(detailed.credits)
    assert "standard" == _rows(detailed, "Kod")[0][-1]
    assert _graphic(detailed).warning_paths


def test_oversized_warning_and_capped_summary(settings):
    records = load_fixture("warningsmeteo")
    _write(settings, "warningsmeteo", [dict(records[0], id=str(i)) for i in range(26)])
    report = build_briefing(settings, MAP, NOW)
    assert len(_rows(report, "Zjawisko")) == 25
    assert "pierwsze 25 z 27 wpisów" in str(report)
    records[0]["teryt"] = ["1205"] * 401
    _write(settings, "warningsmeteo", records)
    with pytest.raises(ReportError, match="report_limit"):
        build_briefing(settings, WARNING, NOW)


def test_expired_warning_and_invalid_cached_time(settings):
    warnings = load_fixture("warningsmeteo")
    warnings[0]["obowiazuje_do"] = "2026-06-30 15:00:00"
    _write(settings, "warningsmeteo", warnings)
    assert "Poza okresem ważności" in str(build_briefing(settings, WARNING, NOW))
    assert "Burze" not in str(build_briefing(settings, MAP, NOW))
    snapshot = settings.cache_dir / "warningsmeteo.json"
    payload = json.loads(snapshot.read_text())
    payload["normalized_payload"][0]["valid_to"] = "2026-06-30T14:00:00"
    snapshot.write_text(json.dumps(payload))
    with pytest.raises(ReportError, match="cache_invalid"):
        build_briefing(settings, WARNING, NOW)
    assert "uszkodzone" in str(build_briefing(settings, MAP, NOW))


def test_map_never_draws_invented_strokes_to_meet_vertex_budget(settings, monkeypatch):
    monkeypatch.setattr("app.reports.maps.MAX_VERTICES", 6)
    report = build_briefing(settings, MAP, NOW)
    graphic = _graphic(report)
    assert "Część konturów pominięto" in str(report)
    assert len(graphic.warning_paths) == 1 and not graphic.paths
    assert graphic.warning_paths[0] == [
        (18.5, 50.0),
        (19.5, 50.0),
        (19.5, 51.0),
        (18.5, 51.0),
        (18.5, 50.0),
    ]


def test_zoom_inside_warning_keeps_summary_even_with_all_edges_offscreen(settings):
    query = MapQuery(layers="warnings_meteo", bbox="18.6,50.1,18.7,50.2")
    report = build_briefing(settings, query, NOW)
    assert "Brak geometrii punktów lub konturów" in str(report)
    assert not any(isinstance(block, MapGraphic) for block in report.blocks)
    assert _rows(report, "Warstwa")[0][1] == "1"
    assert "GUGiK" in str(report.credits)
    crossing = MapQuery(layers="warnings_meteo", bbox="18.4,50.1,18.7,50.2")
    assert _graphic(build_briefing(settings, crossing, NOW)).warning_paths
