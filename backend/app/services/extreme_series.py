"""One bounded SQLite snapshot of daily archive rows. No live fallback or resampling."""

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from functools import lru_cache
from sqlite3 import Row
from threading import Event
from time import monotonic

from app.db.engine import ensure_db, get_engine
from app.imgw.station_mapping import SynopStationMapping
from app.services.extreme_models import (
    DAY,
    METRICS,
    Definition,
    ExtremeDay,
    ExtremeQuery,
    ExtremeSource,
    Window,
)
from app.services.extreme_statistics import season_bounds

# Up to 30 season years plus the following year and two independent 366-day windows.
ROW_LIMIT = 13_000
SOURCE_LIMIT = 512
DAILY_SQL = """
    SELECT observed_at, value, missing, missing_reason, raw_field, quality_status,
           unit, archive_kind, temporal_resolution, source_key, station_type,
           source_station_id, station_name, import_run_id, import_source_url,
           retrieved_at, station_mapping_version, source_file_sha256, source_file_last_modified,
           station_mapping_status, station_mapping_source_url, station_mapping_retrieved_at
    FROM observation_history INDEXED BY idx_obs_archive_station_metric_time
    WHERE origin = 'archive_import' AND station_id = ? AND metric = ?
      AND observed_at >= ? AND observed_at < ?
    ORDER BY observed_at LIMIT ?
"""


class AnalysisLimit(Exception):
    """Fail closed instead of returning partial statistics."""


def season_windows(query: ExtremeQuery, start: date, end: date) -> list[Window]:
    return [
        window
        for year in range(query.reference_start, query.reference_end + 1)
        if (window := season_bounds(start, end, year))
    ]


def _merged_windows(query: ExtremeQuery) -> list[Window]:
    periods = query.windows()
    windows = periods + [w for p in periods for w in season_windows(query, *p)]
    merged: list[Window] = []
    for first, last in sorted(windows):
        if merged and first <= merged[-1][1] + DAY:
            merged[-1] = merged[-1][0], max(last, merged[-1][1])
        else:
            merged.append((first, last))
    return merged


@lru_cache(maxsize=1)
def _mapping() -> SynopStationMapping:
    return SynopStationMapping.load()


def _matches(station_id: str, code: str) -> bool:
    if station_id.startswith("synop:"):
        return _mapping().resolve(code).station_id == station_id
    return station_id.split(":")[1] == code


def _reason(row: Row, definition: Definition) -> str | None:
    # Vetted daily families use the archive field, never an hourly alias.
    kind, raw, unit = definition
    if row["archive_kind"] != kind or row["temporal_resolution"] != "1d":
        return "incompatible_resolution_or_family"
    family = kind.removesuffix("_daily")
    if row["station_type"] != family or row["source_key"] != family:
        return "incompatible_source"
    if row["unit"] != unit:
        return "incompatible_unit"
    label, _, status = row["raw_field"].partition(":")
    if family == "synop":
        if label != f"{raw}/W{raw}":
            return "incompatible_field"
        if row["quality_status"] == "invalid_source_value":
            return "invalid_value"
        # Only this exact daily precipitation encoding means no precipitation.
        # Preserve the stored null and expose the interpretation separately.
        if (
            raw == "SMDB"
            and status == "9"
            and row["value"] is None
            and not row["missing"]
            and not row["missing_reason"]
        ):
            return None
        if status != "blank":
            return {"8": "source_missing", "9": "no_phenomenon"}.get(status, "unknown_status")
    elif label != raw or row["quality_status"] not in (None, "not_provided_by_source"):
        return "incompatible_field_or_quality"
    value = row["value"]
    if row["missing"] or row["missing_reason"] or value is None:
        return row["missing_reason"] or "source_missing"
    if not isinstance(value, (float, int)) or not abs(value) <= 1e12:
        return "invalid_value"
    if raw == "SMDB" and value < 0:
        return "negative_precipitation"
    if {"COSTAN": 9999, "COPRZP": 99999.999, "COPTMP": 99.9}.get(raw) == value:
        return "source_sentinel"
    return None


@dataclass
class Series:
    station_id: str
    values: dict[date, float] = field(default_factory=dict)
    details: dict[date, ExtremeDay] = field(default_factory=dict)
    excluded: Counter[str] = field(default_factory=Counter)
    sources: list[ExtremeSource] = field(default_factory=list)
    _indices: dict[tuple, int] = field(default_factory=dict)

    def _source(self, row: Row) -> int | None:
        metadata = tuple(row)[11:]
        if metadata in self._indices:
            return self._indices[metadata]
        (
            code,
            name,
            run,
            url,
            stamp,
            version,
            digest,
            modified,
            status,
            mapping_url,
            mapping_stamp,
        ) = metadata
        if not (code and name and run and url and _matches(self.station_id, code)):
            return None
        try:
            retrieved = datetime.fromisoformat(stamp)
        except ValueError:
            return None
        if retrieved.tzinfo is None:
            return None
        if len(self.sources) >= SOURCE_LIMIT:
            raise AnalysisLimit
        index = len(self.sources)
        self.sources.append(
            ExtremeSource(
                station_name=name,
                source_station_id=code,
                import_run_id=run,
                import_source_url=url,
                retrieved_at=retrieved,
                station_mapping_version=version,
                source_file_sha256=digest,
                source_file_last_modified=modified,
                station_mapping_status=status,
                station_mapping_source_url=mapping_url,
                station_mapping_retrieved_at=mapping_stamp,
            )
        )
        self._indices[metadata] = index
        return index

    def add(self, row: Row, definition: Definition, periods: list[Window]) -> None:
        if any(isinstance(v, str) and len(v) > 1024 for v in row):
            raise AnalysisLimit
        stamp = row["observed_at"]
        if stamp[10:] not in ("T00:00:00+00:00", "T00:00:00Z"):
            self.excluded["not_day_marker"] += 1
            return
        try:
            day = date.fromisoformat(stamp[:10])
        except ValueError:
            self.excluded["invalid_date"] += 1
            return
        index = self._source(row)
        reason = "invalid_provenance" if index is None else _reason(row, definition)
        no_rain = reason is None and row["raw_field"] == "SMDB/WSMDB:9"
        if reason:
            self.excluded[reason] += 1
        else:
            self.values[day] = 0.0 if no_rain else row["value"]
        if any(start <= day <= end for start, end in periods):
            self.details[day] = ExtremeDay(
                day=day,
                value=self.values.get(day),
                source_value=row["value"] if reason != "invalid_value" else None,
                source_missing=bool(row["missing"]),
                interpretation="no_precipitation" if no_rain else None,
                missing_reason=reason,
                source_index=index,
                raw_field=row["raw_field"],
                quality_status=row["quality_status"],
            )


def read_series(query: ExtremeQuery, idle: Event) -> list[Series]:
    # Pause this worker for other interactive requests, including those
    # arriving after the scan started. Never block the ASGI loop. Any pauses
    # inside the read snapshot share the same bounded budget as admission.
    remaining_wait = 0.25

    def give_priority() -> None:
        nonlocal remaining_wait
        if remaining_wait > 0 and not idle.is_set():
            started = monotonic()
            idle.wait(remaining_wait)
            remaining_wait -= monotonic() - started

    give_priority()
    ensure_db()
    windows = _merged_windows(query)
    periods = query.windows()
    series = [Series(station) for station in query.station_ids]
    with get_engine() as db:
        db.execute("BEGIN")
        for station in series:
            remaining = ROW_LIMIT
            for first, last in windows:
                cursor = db.execute(
                    DAILY_SQL,
                    (
                        station.station_id,
                        query.metric,
                        first.isoformat(),
                        (last + DAY).isoformat(),
                        remaining + 1,
                    ),
                )
                # The DB key handles normal replay. Reject ambiguous alternate UTC
                # encodings of the same day instead of choosing a winner by value.
                previous = None
                for row in cursor:
                    remaining -= 1
                    if remaining < 0:
                        raise AnalysisLimit
                    if previous is not None and row["observed_at"][:10] == previous[:10]:
                        raise AnalysisLimit
                    previous = row["observed_at"]
                    station.add(row, METRICS[query.metric], periods)
                    if remaining % 128 == 0:
                        give_priority()
    return series
