"""Synthetic archive ZIPs, real parsers, temporary SQLite and the public API."""

from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.engine import get_engine
from app.db.repository import ArchiveObservationRow, ObservationRepository
from app.imgw.archive import parse_hydro_daily_zip, parse_synop_daily_zip
from app.main import app
from app.services.extreme_series import DAILY_SQL
from tests.settings_helpers import apply_test_settings
from tests.test_archive_backfill import _hydro_line, _hydro_zip, _synop_zip

URL = "/api/v1/extremes"
SOURCE = "https://example.invalid/synthetic.zip"
RUN = "synthetic-stage27"
IMPORTED = datetime(2025, 1, 15, 11, 45, tzinfo=UTC)
QUERY = {
    "station_ids": "synop:12330",
    "metric": "precipitation_sum",
    "start": "2021-06-20",
    "end": "2021-06-26",
    "reference_start": "2016",
    "reference_end": "2020",
    "threshold": "10",
}


@pytest.fixture
def client(monkeypatch, tmp_path: Path) -> Iterator[TestClient]:
    def offline(*args, **kwargs):
        pytest.fail("Archive analysis must not contact external services")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", offline)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", offline)
    apply_test_settings(
        monkeypatch,
        Settings(
            database_url=f"sqlite:///{tmp_path / 'extremes.sqlite3'}",
            cache_dir=tmp_path / "cache",
            geometry_dir=tmp_path / "geometry",
            sync_on_startup=False,
            refresh_enabled=False,
            product_refresh_enabled=False,
        ),
    )
    with TestClient(app) as test_client:
        yield test_client


def _rain(day: int, value: str, *, year: int = 2021, status: str = "") -> dict[str, str]:
    return {
        "NSP": "352160330",
        "POST": "ŁAWICA – DANE SYNTETYCZNE",
        "ROK": str(year),
        "MC": "06",
        "DZ": str(day),
        "SMDB": value,
        "WSMDB": status,
    }


def _synop(*records: dict[str, str]) -> list[ArchiveObservationRow]:
    rows, _ = parse_synop_daily_zip(
        _synop_zip(list(records)),
        source_url=SOURCE,
        import_run_id=RUN,
        imported_at=IMPORTED,
        observed_from=date(2016, 1, 1),
        observed_to=date(2021, 12, 31),
    )
    return rows


def _get(client: TestClient, **params: str) -> dict:
    response = client.get(URL, params=QUERY | params)
    assert response.status_code == 200, response.text
    return response.json()


def test_daily_synop_preserves_zero_gaps_flags_ties_and_provenance_after_replay(client):
    rows = _synop(
        _rain(20, "0"),
        _rain(21, "98", status="8"),
        _rain(22, "12.3"),
        _rain(23, "12.3"),
        _rain(24, "", status="9"),
        _rain(25, "0", status="9"),
    )
    repo = ObservationRepository()
    assert repo.persist_archive_observations(rows)["inserted"] == len(rows)
    assert repo.persist_archive_observations(rows)["unchanged"] == len(rows)
    result = _get(client)
    assert result["synthetic"] and result["empty_state"] is None
    assert result["query"]["station_ids"] == ["synop:12330"]
    assert result["unit"] == "mm" and result["source_field"] == "SMDB"
    assert result["origin"] == "archive_import"
    assert result["archive_kind"] == "synop_daily" and result["temporal_resolution"] == "1d"
    assert "IMGW-PIB" in result["attribution"] and "MeteoLens" in result["processed_notice"]
    assert result["algorithm"] and "ostrze" in result["disclaimer"]
    station = result["stations"][0]
    assert station["station_id"] == "synop:12330" and station["comparison"] is None
    (source,) = station["sources"]
    assert source["source_station_id"] == "352160330"
    assert source["station_mapping_version"] and source["station_mapping_status"] == "mapped"
    assert source["station_mapping_source_url"] and source["station_mapping_retrieved_at"]
    assert source["import_run_id"] == RUN and source["import_source_url"] == SOURCE
    assert datetime.fromisoformat(source["retrieved_at"]) == IMPORTED
    target = station["target"]
    assert target["expected_days"] == 7 and target["observed_days"] == 4
    assert target["missing_days"] == 3 and target["total"] == 24.6
    assert target["exceedance_days"] == 2 and target["spell_count"] == 1
    assert target["spells"] == [
        {"start": "2021-06-22", "end": "2021-06-23", "days": 2, "peak": 12.3}
    ]
    assert [(r["day"], r["rank"]) for r in target["ranking"]] == [
        ("2021-06-22", 1),
        ("2021-06-23", 1),
        ("2021-06-20", 3),
        ("2021-06-24", 3),
    ]
    days = target["days"]
    assert [d["value"] for d in days] == [0, None, 12.3, 12.3, 0, None, None]
    assert [d["source_index"] for d in days] == [0, 0, 0, 0, 0, 0, None]
    assert days[1]["raw_field"] == "SMDB/WSMDB:8"
    assert [d["missing_reason"] for d in days] == [
        None,
        "source_missing",
        None,
        None,
        None,
        "no_phenomenon",
        "no_daily_row",
    ]


def test_station_and_period_comparison_uses_separate_coverage_and_reference(client):
    records = [
        _rain(day, str(year - 2015), year=year) for year in range(2016, 2021) for day in (21, 22)
    ]
    records.extend(
        [
            _rain(21, "0"),
            _rain(22, "14"),
            _rain(22, "31") | {"NSP": "349190600", "POST": "DRUGA STACJA TESTOWA"},
        ]
    )
    ObservationRepository().persist_archive_observations(_synop(*records))
    result = _get(
        client,
        station_ids="synop:12330,synop:12600",
        start="2021-06-21",
        end="2021-06-22",
        compare_start="2020-06-21",
        percentile="50",
    )
    first, second = result["stations"]
    target, other = first["target"], first["comparison"]
    assert target["expected_days"] == other["expected_days"] == 2
    assert target["total"] == 14 and other["total"] == 10
    assert other["end"] == "2020-06-22"
    assert not target["overlaps_reference"] and other["overlaps_reference"]
    assert target["percentile_value"] == 7
    assert target["reference"]["valid_years"] == 5
    assert target["reference"]["mean"] == target["reference"]["percentile_value"] == 3
    assert target["reference"]["anomaly"] == 4 and other["reference"]["anomaly"] == 2
    assert second["station_id"] == "synop:12600"
    assert second["target"]["observed_days"] == 1 and second["target"]["total"] == 31
    assert second["target"]["reference"]["anomaly"] is None
    assert second["target"]["reference"]["reason"]
    assert second["comparison"]["observed_days"] == 0


@pytest.mark.parametrize(
    ("metric", "field", "value"),
    [
        ("max_temperature", "TMAX", 18.3),
        ("min_temperature", "TMIN", -2.1),
        ("temperature", "STD", 7.8),
        ("ground_min_temperature", "TMNG", -4.5),
    ],
)
def test_temperature_requires_the_specific_daily_field(client, metric, field, value):
    record = _rain(22, "0") | {"TMAX": "18.3", "TMIN": "-2.1", "STD": "7.8", "TMNG": "-4.5"}
    ObservationRepository().persist_archive_observations(_synop(record))
    result = _get(client, metric=metric, threshold=str(value), direction="lte")
    target = result["stations"][0]["target"]
    assert result["unit"] == "°C" and result["source_field"] == field
    assert target["total"] is None and target["mean"] == value
    assert target["exceedance_days"] == 1
    assert target["ranking"] == [{"day": "2021-06-22", "rank": 1, "value": value}]


@pytest.mark.parametrize(
    ("metric", "field", "unit", "value", "missing"),
    [
        ("water_level", "COSTAN", "cm", 63, "source_sentinel"),
        ("flow", "COPRZP", "m³/s", 7.321, "source_null"),
        ("water_temperature", "COPTMP", "°C", 4.2, "source_sentinel"),
    ],
)
def test_codz_calendar_labels_quality_and_provenance(client, metric, field, unit, value, missing):
    data = _hydro_zip(
        [
            _hydro_line(water_level="63", flow="7.321", water_temperature="4.2"),
            _hydro_line(day="02", water_level="9999", flow="NULL", water_temperature="99.9"),
        ]
    )
    modified = "Tue, 14 Jan 2025 16:00:00 GMT"
    rows, _, _ = parse_hydro_daily_zip(
        data,
        source_url=SOURCE,
        import_run_id=RUN,
        imported_at=IMPORTED,
        observed_from=date(2023, 11, 1),
        observed_to=date(2023, 11, 2),
        source_file_sha256="b" * 64,
        source_file_last_modified=modified,
    )
    ObservationRepository().persist_archive_observations(rows)
    result = _get(
        client, station_ids="hydro:149180020", start="2023-11-01", end="2023-11-02", metric=metric
    )
    assert result["archive_kind"] == "hydro_daily" and result["temporal_resolution"] == "1d"
    assert result["unit"] == unit and result["source_field"] == field
    station = result["stations"][0]
    (source,) = station["sources"]
    assert source["source_station_id"] == "149180020"
    assert source["source_file_sha256"] == "b" * 64
    assert source["source_file_last_modified"] == modified
    target = station["target"]
    assert target["mean"] == value and target["total"] is None
    observed, absent = target["days"]
    assert observed["day"] == "2023-11-01" and observed["value"] == value
    assert observed["quality_status"] == "not_provided_by_source"
    assert absent["value"] is None and absent["missing_reason"] == missing


def test_live_mixed_and_same_time_readings_never_fill_the_daily_archive(client):
    repo = ObservationRepository()
    repo.persist_archive_observations(_synop(_rain(20, "55"), _rain(21, "66"), _rain(22, "77")))
    with get_engine() as db:
        db.execute(
            """UPDATE observation_history SET origin =
               CASE WHEN date(observed_at) = '2021-06-21' THEN 'mixed' ELSE 'live_refresh' END"""
        )
    empty = _get(client)
    assert empty["empty_state"]["code"] == "no_daily_archive"
    station = empty["stations"][0]
    assert not station["sources"]
    assert station["target"]["total"] is None and station["target"]["missing_days"] == 7
    repo.persist_archive_observations(_synop(_rain(22, "8")))
    target = _get(client)["stations"][0]["target"]
    assert target["total"] == 8 and target["observed_days"] == 1
    assert target["ranking"] == [{"day": "2021-06-22", "value": 8, "rank": 1}]


def test_incompatible_rows_are_counted_and_never_aggregated(client):
    rows = [
        row
        for row in _synop(*[_rain(day, "5") for day in range(20, 27)])
        if row["metric"] == "precipitation_sum"
    ]
    rows[0]["unit"] = "cm"
    rows[1]["temporal_resolution"] = "1h"
    rows[2]["raw_field"] = "TMAX/WTMAX:blank"
    rows[3]["value"] = -3
    rows[4]["source_key"] = "hydro"
    rows[5]["source_station_id"] = "349190600"
    rows[6]["observed_at"] = rows[6]["observed_at"].replace(hour=12)
    ObservationRepository().persist_archive_observations(rows)
    result = _get(client)
    assert result["empty_state"]
    station = result["stations"][0]
    assert station["excluded"] == {
        "incompatible_unit": 1,
        "incompatible_resolution_or_family": 1,
        "incompatible_field": 1,
        "negative_precipitation": 1,
        "incompatible_source": 1,
        "invalid_provenance": 1,
        "not_day_marker": 1,
    }
    assert station["target"]["observed_days"] == 0
    assert all(day["value"] is None for day in station["target"]["days"])


def test_unmapped_station_with_matching_name_stays_separate(client):
    rows = _synop(_rain(22, "9") | {"NSP": "999999999"})
    ObservationRepository().persist_archive_observations(rows)
    result = _get(client, station_ids="synop:12330,synop-archive:999999999")
    current, archive = result["stations"]
    assert current["target"]["observed_days"] == 0
    assert archive["target"]["total"] == 9
    assert archive["sources"][0]["source_station_id"] == "999999999"


def test_ambiguous_second_day_marker_fails_without_choosing_a_winner(client):
    repo = ObservationRepository()
    repo.persist_archive_observations(_synop(_rain(22, "2")))
    with get_engine() as db:
        db.execute(
            """UPDATE observation_history
               SET observed_at = replace(observed_at, '+00:00', 'Z')"""
        )
    repo.persist_archive_observations(_synop(_rain(22, "3")))
    response = client.get(URL, params=QUERY)
    assert response.status_code == 422
    assert response.json()["detail"]["error"]["code"] == "analysis_limit"


def test_demo_and_ordinary_import_labels_cannot_be_combined(client):
    rows = _synop(_rain(22, "1"), _rain(23, "2"))
    for row in rows:
        if row["observed_at"].day == 23:
            row["import_run_id"] = "unlabelled-fixture"
    ObservationRepository().persist_archive_observations(rows)
    assert client.get(URL, params=QUERY).status_code == 422


def test_bad_requests_fail_before_analysis(client, monkeypatch):
    def unexpected_query(*args, **kwargs):
        pytest.fail("Invalid requests must not reach analysis")

    monkeypatch.setattr("app.api.extremes.analyze", unexpected_query)
    for invalid in (
        {"station_ids": ""},
        {"station_ids": "synop:12330,synop:12330"},
        {"station_ids": "synop:12330,hydro:149180020"},
        {"station_ids": "synop:12330,synop:12600,synop:12200,synop:12300,synop:12400"},
        {"station_ids": "synop:12330' OR 1=1"},
        {"station_ids": "../data"},
        {"metric": "humidity"},
        {"metric": "flow"},
        {"unit": "mm"},
        {"url": SOURCE},
        {"start": "2021-02-29"},
        {"start": "2021-06-20T00:00:00Z"},
        {"end": "2021-06-19"},
        {"end": "2022-06-20"},
        {"start": "2020-01-01", "end": "2020-12-31", "compare_start": "2021-01-01"},
        {"compare_start": "2100-12-31"},
        {"reference_start": "1990"},
        {"reference_end": "2015"},
        {"reference_start": "1899"},
        {"direction": "gt"},
        {"threshold": "-1"},
        {"threshold": "nan"},
        {"threshold": "inf"},
        {"percentile": "100.1"},
        {"limit": "0"},
        {"limit": "31"},
    ):
        response = client.get(URL, params=QUERY | invalid)
        assert response.status_code == 422, (invalid, response.text)
    repeated = client.get(URL, params=[*QUERY.items(), ("threshold", "1")])
    assert repeated.status_code == 422
    assert repeated.json()["detail"]["error"]["code"] == "repeated_parameter"


@pytest.mark.parametrize(
    "limit", ["app.services.extreme_series.ROW_LIMIT", "app.api.extremes.MAX_BYTES"]
)
def test_resource_limits_fail_closed_and_leave_next_request_usable(client, monkeypatch, limit):
    ObservationRepository().persist_archive_observations(_synop(_rain(21, "0"), _rain(22, "9")))
    with monkeypatch.context() as patch:
        patch.setattr(limit, 1)
        response = client.get(URL, params=QUERY)
        assert response.status_code == 422
        assert response.json()["detail"]["error"]["code"] == "analysis_limit"
    assert _get(client)["stations"][0]["target"]["observed_days"] == 2


def test_query_plan_uses_bounded_daily_index_without_sort_or_table_scan(client):
    plan = get_engine().execute(
        "EXPLAIN QUERY PLAN " + DAILY_SQL,
        ("synop:12330", "precipitation_sum", "2021-06-01", "2021-07-01", 31),
    )
    details = " ".join(row["detail"] for row in plan)
    assert "SEARCH observation_history" in details
    assert "idx_obs_archive_station_metric_time" in details
    assert "observed_at>?" in details and "observed_at<?" in details
    assert "SCAN" not in details and "TEMP B-TREE" not in details


def test_full_backfill_counts_only_blank_status_nine_precipitation_as_dry(tmp_path, monkeypatch):
    from app.imgw.archive import SynopDailyArchiveBackfiller
    from tests.test_archive_backfill import _prepare, _row, _transport

    settings = _prepare(tmp_path, monkeypatch)
    fixture = _synop_zip(
        [
            _row("01") | {"SMDB": "12", "WSMDB": ""},
            _row("02") | {"SMDB": "0", "WSMDB": ""},
            _row("03") | {"STD": "", "WSTD": "9"},
            _row("04") | {"WSMDB": "8"},
        ]
    )
    importer = SynopDailyArchiveBackfiller(settings, transport=_transport(fixture))
    imported = importer.run(observed_from=date(2026, 5, 1), observed_to=date(2026, 5, 4))
    assert imported.rows_seen == 4
    params = {
        "station_ids": "synop:12600",
        "start": "2026-05-01",
        "end": "2026-05-04",
        "percentile": "50",
    }
    with TestClient(app) as client:
        period = _get(client, **params)["stations"][0]["target"]
        assert period["observed_days"] == 3 and period["expected_days"] == 4
        assert period["dry_days"] == 2 and period["wet_days"] == 1
        assert period["missing_days"] == 1 and period["total"] == 12
        assert period["percentile_value"] == 0 and period["mean"] == 4
        assert [d["value"] for d in period["days"]] == [12, 0, 0, None]
        dry = period["days"][2]
        assert dry["source_value"] is None and dry["source_missing"] is False
        assert dry["raw_field"] == "SMDB/WSMDB:9" and dry["interpretation"] == "no_precipitation"
        assert period["days"][3]["source_missing"] is True
        temp = _get(client, **params, metric="temperature")["stations"][0]["target"]
        assert temp["days"][2]["value"] is None and temp["dry_days"] is None
        raw = client.get(
            "/api/v1/stations/synop:12600/observations", params={"metric": "precipitation_sum"}
        ).json()["observations"]
        assert raw[2]["raw_field"] == "SMDB/WSMDB:9"
        assert raw[2]["value"] is None and raw[2]["missing"] is False


def test_status_nine_corrupt_nonblank_cells_are_not_observed_dry_days(client):
    rows = _synop(_rain(20, "bad", status="9"), _rain(21, "NaN", status="9"))
    ObservationRepository().persist_archive_observations(rows)
    period = _get(client)["stations"][0]["target"]
    assert period["dry_days"] == period["observed_days"] == 0
    assert period["total"] is None
    assert all(day["quality_status"] == "invalid_source_value" for day in period["days"][:2])
