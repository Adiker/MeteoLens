"""Station report from a bounded read of local raw history or the current snapshot."""

import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime, time
from typing import Literal
from urllib.parse import urlsplit

from pydantic import AwareDatetime, BaseModel, ConfigDict

from app.core.config import Settings
from app.db.engine import database_path_from_url
from app.db.repository import ObservationRepository
from app.imgw.cache import CacheStatus, SourceCache
from app.normalization.models import Station
from app.reports.models import (
    MAX_ROWS,
    Block,
    Chart,
    Report,
    ReportError,
    Table,
    Text,
    delay,
    stamp,
)
from app.reports.queries import StationQuery
from app.reports.sources import metric_label, read_snapshot
from app.services.observation_history import snapshot_observations

type Origin = Literal["live_refresh", "archive_import"]


class Point(BaseModel):
    model_config = ConfigDict(frozen=True, allow_inf_nan=False)
    metric: str
    value: float | None
    unit: str | None
    observed_at: AwareDatetime | None
    retrieved_at: AwareDatetime
    origin: Origin
    missing: bool
    missing_reason: str | None = None
    quality_status: str | None = None
    temporal_resolution: str | None = None
    archive_kind: str | None = None
    import_source_url: str | None = None
    source_file_sha256: str | None = None
    source_file_last_modified: str | None = None
    source_station_id: str | None = None
    station_mapping_status: str | None = None
    station_mapping_version: str | None = None

    @property
    def daily(self) -> bool:
        # Both currently supported archive families are daily, including
        # legacy rows persisted before temporal_resolution was added.
        return self.temporal_resolution == "1d" or self.origin == "archive_import"

    @property
    def data_delay_seconds(self) -> int | None:
        if self.daily or not self.observed_at or self.observed_at > self.retrieved_at:
            return None
        return round((self.retrieved_at - self.observed_at).total_seconds())

    @property
    def when(self) -> str:
        if self.daily and self.observed_at:
            return self.observed_at.astimezone(UTC).date().isoformat()
        return stamp(self.observed_at)


@dataclass(frozen=True)
class StationSeries:
    station_name: str
    source_key: str
    cache: CacheStatus
    series_kind: Literal["history", "snapshot"]
    points: list[Point]
    excluded: list[Point]
    missing_fields: list[str]
    coordinates: str
    credit: str | None

    @property
    def origin_counts(self) -> Counter[Origin]:
        return Counter(point.origin for point in self.points)

    @property
    def series_origin(self) -> Literal["live_refresh", "archive_import", "mixed"] | None:
        counts = self.origin_counts
        if len(counts) > 1:
            return "mixed"
        if self.series_kind == "snapshot":
            return "live_refresh"
        return next(iter(counts), None)


def _history(settings: Settings, query: StationQuery) -> tuple[list[Point], str | None]:
    path = database_path_from_url(settings.database_url)
    if not path.is_file():
        raise ReportError("history_unavailable", 503)
    try:
        # No implicit migration, WAL mode change or creation of an empty DB.
        with closing(
            sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)
        ) as db:
            db.row_factory = sqlite3.Row
            rows = ObservationRepository().query_observations(
                connection=db,
                station_id=query.station_id,
                metric=query.metric,
                observed_from=datetime.combine(query.start, time.min, UTC),
                observed_to=datetime.combine(query.to, time.max, UTC),
                limit=MAX_ROWS + 1,
            )
            if len(rows) > MAX_ROWS:
                raise ReportError("report_limit")
            if rows:
                return [Point.model_validate(row) for row in rows], rows[-1]["station_name"]
            # Identify archive-only stations without an unbounded COUNT/GROUP BY.
            name = db.execute(
                "SELECT station_name FROM observation_history WHERE station_id=? "
                "ORDER BY observed_at DESC LIMIT 1",
                (query.station_id,),
            ).fetchone()
            return [], name[0] if name else None
    except sqlite3.Error as exc:
        raise ReportError("history_unavailable", 503) from exc


def _station(
    settings: Settings, key: str, station_id: str, now: datetime
) -> tuple[Station | None, CacheStatus]:
    snapshot = read_snapshot(SourceCache(settings.cache_dir), key, now)
    station = next((s for s in snapshot.stations if s.id == station_id), None)
    if station and station.station_type == "synop" and station.lat is None:
        from app.geometry.loader import GeometryStore, apply_reviewed_station_coordinates

        store = GeometryStore(settings.geometry_dir)
        if (settings.geometry_dir / "manifest.json").is_file():
            try:
                store.load_all()
                apply_reviewed_station_coordinates([station], store)
            except (OSError, ValueError, TypeError, AttributeError):
                # A damaged geometry catalogue cannot invalidate the measurements.
                station.lat = station.lon = None
    return station, snapshot.status


def read_series(settings: Settings, query: StationQuery, now: datetime) -> StationSeries:
    points, name = _history(settings, query)
    key = query.station_id.split(":")[0].removesuffix("-archive")
    station, status = _station(settings, key, query.station_id, now)
    if not station and not name:
        if status.status in {"invalid", "empty", "error"}:
            raise ReportError("cache_invalid" if status.status == "invalid" else "cache_empty", 503)
        raise ReportError("not_found", 404)

    excluded: list[Point] = []
    snapshot = not points and station is not None
    if snapshot and station:
        for raw in snapshot_observations(station):
            if query.metric and query.metric != raw["metric"]:
                continue
            point = Point(**raw, origin="live_refresh", retrieved_at=station.source.retrieved_at)
            if (
                point.observed_at
                and query.start <= point.observed_at.astimezone(UTC).date() <= query.to
            ):
                points.append(point)
            else:
                excluded.append(point)

    coords = "brak współrzędnych"
    if station and station.lat is not None and station.lon is not None:
        coords = f"{station.lat:.5f}° N, {station.lon:.5f}° E"
    return StationSeries(
        station.name if station else name or query.station_id,
        key,
        status,
        "snapshot" if snapshot else "history",
        points,
        excluded,
        station.missing_fields if station else [],
        coords,
        station.coordinate_source if station else None,
    )


def _archive_note(p: Point) -> str:
    url = p.import_source_url or ""
    if not url.startswith("https://danepubliczne.imgw.pl/"):
        url = "brak zweryfikowanego adresu"
    else:
        url = urlsplit(url)._replace(query="", fragment="").geturl()
    mapping = ""
    if p.station_mapping_status:
        mapping = f" · {p.station_mapping_status} ({p.station_mapping_version or 'brak wersji'})"
    return (
        f"{p.archive_kind or 'archiwum'} · kod stacji {p.source_station_id or 'brak'}{mapping}"
        f" · {url}\nSHA-256 {p.source_file_sha256 or 'brak'}"
        f" · Last-Modified {p.source_file_last_modified or 'brak'}"
    )


def _table(label: str, points: list[Point], sources: dict[str, int]) -> Table:
    rows = []
    for point in points:
        quality = point.quality_status or "nieznana"
        if quality == "not_provided_by_source":
            quality = "nie podano"
        if point.value is None or point.missing:
            quality = point.missing_reason or "brak danych"
            if point.quality_status:
                quality += " · " + point.quality_status
        origin = point.origin
        if point.origin == "archive_import":
            index = sources.setdefault(_archive_note(point), len(sources) + 1)
            origin += f" [{index}]"
        rows.append(
            [
                point.when,
                "null" if point.value is None else str(point.value).replace(".", ","),
                stamp(point.retrieved_at),
                delay(point.data_delay_seconds),
                origin,
                quality,
            ]
        )
    return Table(
        ["Pomiar / dzień", "Wartość", "Pobrano", "Opóźnienie", "Pochodzenie", "Jakość / brak"],
        rows,
        [18, 12, 18, 16, 20, 16],
        continuation=label,
    )


def build_station(settings: Settings, query: StationQuery, now: datetime) -> Report:
    series = read_series(settings, query, now)
    points = series.points
    counts = series.origin_counts
    covered = sorted((p for p in points if p.observed_at), key=lambda p: p.observed_at)
    span = "brak punktów w zakresie"
    if covered:
        span = covered[0].when
        if covered[-1].when != span:
            span += " – " + covered[-1].when
    blocks: list[Block] = [
        Text(
            f"Żądany zakres (UTC)  {query.start} – {query.to}  ·  "
            f"{query.metric or 'wszystkie metryki'}"
        ),
        Text(
            f"Pokrycie zapisów  {span}  ·  liczba punktów {len(points)}"
            f"  ·  braki (null) {sum(p.value is None for p in points)}"
        ),
        Text(
            f"Rodzaj serii (series_kind)  {series.series_kind}  ·  "
            f"Pochodzenie (series_origin)  {series.series_origin or 'nieznane'}\n"
            f"Bieżące (live_refresh)  {counts['live_refresh']}  ·  "
            f"Z archiwum (archive_import)  {counts['archive_import']}"
        ),
    ]
    if series.series_kind == "snapshot":
        blocks.append(
            Text(
                "Pojedynczy stan stacji (snapshot). Brak historii dla wybranego zakresu i metryki. "
                "Zapis nie potwierdza ciągłości pomiarów.",
                "notice",
            )
        )
    cache = series.cache
    state = {
        "fresh": "aktualne",
        "stale": "nieaktualne",
        "invalid": "uszkodzone",
        "empty": "brak danych",
        "error": "błąd pobrania",
    }[cache.status]
    blocks.append(
        Text(
            f"Bieżące źródło {series.source_key} · {state} ({cache.status}) · ostatnie pobranie "
            f"{stamp(cache.last_success_at)} · wiek "
            f"{delay(cache.age_seconds if cache.last_success_at else None)}"
            + (" · błąd odświeżenia" if cache.error else "")
            + (f" · uwagi parsera {len(cache.parser_warnings)}" if cache.parser_warnings else ""),
            "body" if cache.status == "fresh" else "notice",
        )
    )
    if series.missing_fields:
        blocks.append(Text("Brakujące pola bieżącego źródła  " + ", ".join(series.missing_fields)))
    if any(p.daily for p in points):
        blocks.append(
            Text(
                (
                    "Archiwum dobowe CODZ (1d). "
                    if series.source_key == "hydro"
                    else "Archiwum dobowe SYNOP (1d). "
                )
                + "Data oznacza dzień, nie godzinę pomiaru. "
                "Opóźnienie względem pomiaru jest nieznane. Pobrano oznacza czas importu.",
                "notice",
            )
        )
    sources: dict[str, int] = {}
    charts = 0
    for group, outside in ((points, False), (series.excluded, True)):
        if outside and group:
            blocks.append(
                Text(
                    "Poza zakresem lub bez czasu pomiaru. Te odczyty nie wchodzą do pokrycia.",
                    "notice",
                )
            )
        metrics = defaultdict(list)
        for point in group:
            metrics[(point.metric, point.unit)].append(point)
        for (metric, unit), records in metrics.items():
            label = f"{metric_label(metric)}  ·  {unit or 'brak jednostki'}"
            for origin in ("live_refresh", "archive_import"):
                samples = [
                    (p.observed_at, p.value)
                    for p in records
                    if p.origin == origin and p.observed_at
                ]
                if not outside and charts < 3 and sum(v is not None for _, v in samples) >= 2:
                    blocks.append(
                        Chart(f"{label}  /  {origin}", samples, origin == "archive_import")
                    )
                    charts += 1
            blocks.append(Text(label, "heading"))
            blocks.append(_table(label, records, sources))
    if sources:
        blocks.append(Text("Pliki archiwalne", "heading"))
        if any(p.quality_status == "not_provided_by_source" for p in points):
            blocks.append(Text("Jakość „nie podano” oznacza not_provided_by_source."))
        blocks.extend(Text(f"[{i}] {note}") for note, i in sources.items())
    return Report(
        "station",
        now,
        series.station_name,
        f"{query.station_id}  /  {series.coordinates}",
        blocks,
        [series.credit] if series.credit else [],
    )
