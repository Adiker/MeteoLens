"""Single-generation reads for all report types."""

from dataclasses import dataclass, field
from datetime import datetime
from math import isfinite

from app.imgw.cache import CacheStatus, SourceCache
from app.imgw.sources import SOURCE_BY_KEY
from app.normalization.models import Station, Warning
from app.reports.models import ReportError

_MAX_AREAS = 1000


# Same Polish captions as the station panel. Keep unfamiliar archive keys visible.
_METRICS = {
    "temperature": "Temperatura",
    "air_temperature": "Temperatura powietrza",
    "ground_temperature": "Temperatura przy gruncie",
    "temperature_ground": "Temperatura przy gruncie",
    "water_temperature": "Temperatura wody",
    "wind_speed": "Prędkość wiatru",
    "wind_average_speed": "Średnia prędkość wiatru",
    "wind_max_speed": "Maksymalna prędkość wiatru",
    "wind_direction": "Kierunek wiatru",
    "wind_gust": "Porywy wiatru",
    "wind_gust_10min": "Poryw wiatru (10 min)",
    "relative_humidity": "Wilgotność względna",
    "humidity": "Wilgotność",
    "pressure": "Ciśnienie",
    "precipitation_sum": "Suma opadu",
    "precipitation": "Opad",
    "precipitation_10min": "Opad (10 min)",
    "water_level": "Stan wody",
    "flow": "Przepływ",
    "ice_phenomenon": "Zjawisko lodowe",
    "vegetation_phenomenon": "Zjawisko zarastania",
    "snow_depth": "Pokrywa śnieżna",
}


def metric_label(metric: str) -> str:
    return _METRICS.get(metric, metric)


@dataclass(frozen=True)
class Snapshot:
    key: str
    status: CacheStatus
    stations: list[Station] = field(default_factory=list)
    warnings: list[Warning] = field(default_factory=list)


def read_snapshot(cache: SourceCache, key: str, now: datetime) -> Snapshot:
    """Read the status and records from a single generation, never raw errors."""
    try:
        source = SOURCE_BY_KEY[key]
        payload = cache.snapshot(source.key)
        status = cache.snapshot_status(payload, ttl_seconds=source.default_ttl_seconds, now=now)
        if not payload:
            return Snapshot(key, status)
        if len(payload.normalized_payload) > 5000:
            raise ReportError("report_limit")
        if payload.source_key != key or any(
            row.source_key != key
            or row.source.source_key != key
            or row.source.retrieved_at.tzinfo is None
            for row in payload.records
        ):
            raise ValueError("Wrong source")
        stations = [
            row.model_copy() if key == "synop" else row
            for row in payload.records
            if isinstance(row, Station)
        ]
        warnings = [row for row in payload.records if isinstance(row, Warning)]
        if sum(len(w.areas) for w in warnings) > _MAX_AREAS or any(
            len(s.observations) > 32 for s in stations
        ):
            raise ReportError("report_limit")
        for station in stations:
            if (
                station.station_type != key
                or (station.lat is not None and not -90 <= station.lat <= 90)
                or (station.lon is not None and not -180 <= station.lon <= 180)
                or any(
                    (o.observed_at and o.observed_at.tzinfo is None)
                    or (o.value is not None and not isfinite(o.value))
                    for o in station.observations
                )
            ):
                raise ValueError("Invalid station")
        for warning in warnings:
            if key != "warnings" + warning.warning_type or any(
                t and t.tzinfo is None
                for t in (warning.valid_from, warning.valid_to, warning.published_at)
            ):
                raise ValueError("Invalid warning")
        return Snapshot(key, status, stations, warnings)
    except (ValueError, TypeError, OSError):
        return Snapshot(key, CacheStatus(status="invalid"))
