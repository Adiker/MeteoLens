"""Invented daily readings for the offline UI only. Never fetch or replay real files."""

import csv
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from io import BytesIO, StringIO
from zipfile import ZipFile, ZipInfo

from app.db.repository import ObservationRepository
from app.imgw.archive import (
    HYDRO_DAILY_COLUMNS,
    SYNOP_DAILY_COLUMNS,
    parse_hydro_daily_zip,
    parse_synop_daily_zip,
)

STATIONS = (
    ("352160330", "12330", "Poznań-Ławica"),
    ("351160418", "12418", "Leszno"),
)
STAMP = datetime(2022, 1, 15, tzinfo=UTC)
FIRST = date(2011, 6, 1)
LAST = date(2021, 12, 31)


def _archive(rows: list[dict], columns) -> bytes:
    csv_text = StringIO()
    csv.DictWriter(csv_text, fieldnames=columns).writerows(rows)
    data = BytesIO()
    with ZipFile(data, "w") as archive:
        archive.writestr(ZipInfo("synthetic.csv"), csv_text.getvalue().encode("cp1250"))
    return data.getvalue()


def _synop(day: date, idx: int) -> dict:
    nsp, _, name = STATIONS[idx]
    t = day.timetuple().tm_yday + day.year + idx
    high = 18 + t % 12
    rain = round((t % 13) * 0.9, 1) if t % 3 else 0
    gap = False
    if day.month == 6 and day.year == 2021:
        if day.day == 1:
            rain = 0
        if 19 <= day.day <= 23:
            high = 31 + day.day % 4
        if day.day in (21, 22, 23):
            rain = (12.2, 42.6, 15.1)[day.day - 21] if not idx else 18.3
        gap = day.day == 8 or (idx and day.day in (2, 3, 4))
    no_rain = day == date(2021, 6, 9)
    return dict(
        NSP=nsp,
        POST=f"{name} (synt.)",
        ROK=day.year,
        MC=day.month,
        DZ=day.day,
        TMAX=high,
        TMIN=high - 11,
        STD=high - 5,
        TMNG=high - 14,
        SMDB="" if gap or no_rain else rain,
        WSMDB="8" if gap else "9" if no_rain else "",
    )


def seed_extremes() -> None:
    synop, hydro = [], []
    for offset in range((LAST - FIRST).days + 1):
        day = FIRST + timedelta(days=offset)
        if day.month == 6 or day.year == 2021:
            synop.extend(_synop(day, idx) for idx in range(len(STATIONS)))
        if day.month == 6:
            for code in ("150200160", "151140030"):
                hydro.append(
                    dict(
                        PSKDSZS=code,
                        PSNZWP="Wodowskaz (synt.)",
                        KDNRZK="Rzeka",
                        COROKH=day.year,
                        COMSCH=8,
                        CODZIEN=day.day,
                        COSTAN=155 + offset % 42,
                        COPRZP=10 + offset % 6,
                        COPTMP=16.5,
                        COMSCK=6,
                    )
                )
    daily, warnings = parse_synop_daily_zip(
        _archive(synop, SYNOP_DAILY_COLUMNS),
        source_url="https://example.invalid/synop.zip",
        import_run_id="synthetic-stage27",
        imported_at=STAMP,
        observed_from=FIRST,
        observed_to=LAST,
    )
    assert not warnings
    repository = ObservationRepository()
    repository.persist_archive_observations(daily)
    data = _archive(hydro, HYDRO_DAILY_COLUMNS)
    codz, warnings, duplicates = parse_hydro_daily_zip(
        data,
        source_url="https://example.invalid/codz.zip",
        import_run_id="synthetic-stage27",
        imported_at=STAMP,
        observed_from=FIRST,
        observed_to=LAST,
        source_file_sha256=sha256(data).hexdigest(),
        source_file_last_modified=None,
    )
    assert not warnings and not duplicates
    repository.persist_archive_observations(codz)
