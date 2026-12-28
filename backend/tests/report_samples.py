"""Create only synthetic examples, using the same report builders as the HTTP worker."""

import hashlib
import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from io import BytesIO
from math import sin
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

import pytest

from app.core.config import Settings
from app.db.engine import init_db, reset_engine_cache
from app.db.repository import ObservationRepository
from app.imgw.archive import parse_hydro_daily_zip
from app.imgw.cache import SourceCache
from app.normalization.models import Observation, SourceMetadata, Station
from app.reports.pdf import render_pdf
from app.reports.queries import StationQuery
from app.reports.station import build_station
from tests.settings_helpers import apply_test_settings
from tests.test_archive_backfill import _hydro_line
from tests.test_briefings import sample_reports

NOW = datetime(2023, 11, 8, 9, 15, tzinfo=UTC)
STATION_ID = "hydro:149180020"
WEEK = StationQuery.model_validate(
    {"station_id": STATION_ID, "from": "2023-11-01", "to": "2023-11-07", "metric": "water_level"}
)
OUTSIDE = StationQuery.model_validate(
    {"station_id": STATION_ID, "from": "2023-10-01", "to": "2023-10-07"}
)
SOURCE = "https://danepubliczne.imgw.pl/fixture/codz_2024.zip"


def seed_station(root: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    settings = Settings(
        _env_file=None,
        cache_dir=root / "cache",
        geometry_dir=root / "geometry",
        database_url=f"sqlite:///{root}/sample.db",
    )
    apply_test_settings(monkeypatch, settings)
    init_db()
    source = SourceMetadata(
        source_key="hydro",
        url="https://example.invalid/hydro",
        retrieved_at=NOW - timedelta(hours=10),
    )
    station = Station(
        id=STATION_ID,
        source_id="149180020",
        name="Łęgi Żółte",
        station_type="hydro",
        source_key="hydro",
        source=source,
        raw={},
        lat=49.6,
        lon=18.3,
        missing_fields=["temperatura_wody"],
        observations=[
            Observation(
                metric="water_level",
                observed_at=source.retrieved_at - timedelta(minutes=15),
                value=117,
                unit="cm",
                raw_field="stan_wody",
            )
        ],
    )
    SourceCache(settings.cache_dir).write_success(
        source_key="hydro",
        url=source.url,
        retrieved_at=source.retrieved_at,
        raw_payload=[{}],
        normalized_payload=[station.model_dump(mode="json")],
        parser_warnings=[],
    )
    return settings


def archive() -> None:
    rows = [
        _hydro_line(day=f"{i:02}", water_level=v)
        for i, v in enumerate(["111", "9999", "120"], start=1)
    ]
    stream = BytesIO()
    with ZipFile(stream, "w") as zipped:
        zipped.writestr(ZipInfo("codz_2024.csv"), ("\r\n".join(rows) + "\r\n").encode("cp1250"))
    content = stream.getvalue()
    observations, errors, _ = parse_hydro_daily_zip(
        content,
        source_url=SOURCE,
        import_run_id="fixture",
        imported_at=NOW,
        observed_from=WEEK.start,
        observed_to=WEEK.to,
        source_file_sha256=hashlib.sha256(content).hexdigest(),
        source_file_last_modified="Tue, 07 Nov 2023 08:30:00 GMT",
    )
    assert not errors
    ObservationRepository().persist_archive_observations(observations)


def live(settings: Settings, count: int) -> None:
    station = SourceCache(settings.cache_dir).snapshot("hydro").records[0]
    start = datetime(2023, 11, 4, 8, tzinfo=UTC)
    points = []
    for i in range(count):
        at = start + timedelta(minutes=10 * i)
        value = None if i % 40 == 4 else 0 if i == 1 else round(110 + 8 * sin(i / 5), 1)
        reading = station.observations[0].model_copy(
            update={
                "observed_at": at,
                "missing": value is None,
                "value": value,
            }
        )
        source = station.source.model_copy(update={"retrieved_at": at + timedelta(minutes=8)})
        points.append(station.model_copy(update={"observations": [reading], "source": source}))
    ObservationRepository().persist_stations(points)


def write_samples(destination: Path) -> None:
    destination.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory() as tmp, pytest.MonkeyPatch.context() as patch:
        root = Path(tmp)
        reset_engine_cache()
        try:
            settings = seed_station(root, patch)
            reports = {
                "station-snapshot": build_station(settings, WEEK, NOW),
                "station-outside": build_station(settings, OUTSIDE, NOW),
            }
            archive()
            live(settings, 10)
            reports["station-mixed"] = build_station(settings, WEEK, NOW)
            live(settings, 497)
            reports["station-long"] = build_station(settings, WEEK, NOW)
            for model in sample_reports(root / "other"):
                reports[model.kind] = model
            for name, report in reports.items():
                example = replace(report, title="Przykład testowy · " + report.title)
                (destination / f"{name}.pdf").write_bytes(render_pdf(example))
        finally:
            reset_engine_cache()


if __name__ == "__main__":
    write_samples(Path(sys.argv[1]))
