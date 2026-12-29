"""Read-only, point-in-time briefings over the same snapshots as the map."""

from datetime import datetime
from math import cos, radians

from app.core.config import Settings
from app.geometry.loader import GeometryStore, apply_reviewed_station_coordinates
from app.geometry.spatial import distance_km
from app.imgw.cache import SourceCache
from app.imgw.sources import SOURCE_BY_KEY
from app.normalization.models import Station, Warning
from app.reports.maps import WarningAreaMap, area_bounds, map_blocks
from app.reports.models import Block, Report, ReportError, Table, Text, delay, stamp
from app.reports.queries import FreshnessQuery, LocationQuery, MapQuery, WarningQuery
from app.reports.sources import Snapshot, metric_label, read_snapshot

_LAYER_SOURCES = {
    "synop_stations": "synop",
    "hydro_stations": "hydro",
    "meteo_stations": "meteo",
    "warnings_meteo": "warningsmeteo",
    "warnings_hydro": "warningshydro",
}
_STATUS = {
    "fresh": "aktualne",
    "stale": "nieaktualne",
    "empty": "brak danych",
    "invalid": "uszkodzone",
    "error": "błąd",
}
_MAX_WARNINGS = 25


def _source_table(snapshots: list[Snapshot]) -> Table:
    rows = []
    for source in snapshots:
        status = source.status
        ttl = SOURCE_BY_KEY[source.key].default_ttl_seconds
        notes = []
        if status.error:
            notes.append("Błąd pobrania")
        if status.parser_warnings:
            notes.append(f"Uwagi parsera ({len(status.parser_warnings)})")
        rows.append(
            [
                source.key,
                _STATUS[status.status],
                stamp(status.last_success_at),
                f"{delay(status.age_seconds) if status.last_success_at else 'brak'} / {ttl} s",
                str(status.record_count) if status.last_success_at else "brak",
                " · ".join(notes) or "—",
            ]
        )
    return Table(
        ["Źródło", "Stan", "Pobrano UTC", "Wiek / TTL", "Rekordy", "Uwagi"],
        rows,
        [19, 16, 22, 15, 11, 17],
    )


def _lag(source: datetime | None, retrieved: datetime) -> int | None:
    if source is None or source > retrieved:
        return None
    return round((retrieved - source).total_seconds())


def _latest(station: Station) -> datetime | None:
    return max((o.observed_at for o in station.observations if o.observed_at), default=None)


def _data_summary(source: Snapshot) -> list[str]:
    observations = [obs for station in source.stations for obs in station.observations]
    times = []
    missing = 0
    if source.warnings:
        times = [w.published_at for w in source.warnings if w.published_at]
        missing = sum(len(w.missing_fields) for w in source.warnings)
    elif observations:
        times = [obs.observed_at for obs in observations if obs.observed_at]
        missing = sum(obs.value is None or obs.missing for obs in observations)
    last = max(times, default=None)
    retrieved = source.status.last_success_at
    return [
        source.key,
        stamp(last),
        delay(_lag(last, retrieved) if retrieved else None),
        str(missing) if observations or source.warnings else "brak danych",
    ]


def _freshness(snapshots: list[Snapshot], now: datetime) -> Report:
    fresh = sum(item.status.status == "fresh" for item in snapshots)
    return Report(
        "freshness",
        now,
        "Aktualność źródeł",
        f"Aktualne źródła IMGW-PIB · {fresh} z {len(snapshots)}",
        [
            _source_table(snapshots),
            Text(
                "Wiek to czas od ostatniego udanego pobrania. Po przekroczeniu TTL lub "
                "błędzie odświeżenia zapis może być nieaktualny. Brak danych nie wyklucza "
                "ostrzeżeń."
            ),
            Text("Pomiary i publikacje ostrzeżeń", "heading"),
            Table(
                ["Źródło", "Najnowszy czas UTC", "Opóźnienie", "Braki"],
                [_data_summary(item) for item in snapshots if item.key != "product"],
                [24, 34, 20, 22],
            ),
            Text(
                "Opóźnienie liczono od najnowszego znacznika pomiaru lub publikacji do "
                "pobrania. Braki obejmują puste wartości pomiarów albo brakujące pola "
                "ostrzeżeń. Stan katalogu produktów nie określa dostępności klatek."
            ),
        ],
    )


def _active(warning: Warning, now: datetime) -> bool:
    return not (
        (warning.valid_from and warning.valid_from > now)
        or (warning.valid_to and warning.valid_to < now)
    )


def _warning(query: WarningQuery, source: Snapshot, store: GeometryStore, now: datetime) -> Report:
    if source.status.status == "invalid":
        raise ReportError("cache_invalid", 503)
    if not source.status.last_success_at:
        raise ReportError("cache_empty", 503)
    matches = [w for w in source.warnings if w.id == query.warning_id]
    if not matches:
        raise ReportError("not_found", 404)
    if len(matches) > 1:
        # Never silently choose between conflicting versions of the same ID.
        raise ReportError("ambiguous_warning", 409)
    warning = matches[0]
    if len(warning.areas) > 400:
        raise ReportError("report_limit")
    credits: list[str] = []
    located = WarningAreaMap.resolve(warning, store, credits)
    received = warning.source.retrieved_at
    probability = f"{warning.probability}%" if warning.probability is not None else "brak"
    level = str(warning.level) if warning.level is not None else "brak"
    if not _active(warning, now):
        validity = "Poza okresem ważności"
    elif warning.valid_from is None or warning.valid_to is None:
        validity = "Niepełny okres ważności"
    else:
        validity = "W okresie ważności według zapisu"
    status = source.status
    source_label = f"{source.key} · {_STATUS[status.status]} · wiek {delay(status.age_seconds)}"
    if status.error:
        source_label += " · błąd pobrania"
    if status.parser_warnings:
        source_label += f" · uwagi parsera ({len(status.parser_warnings)})"
    blocks: list[Block] = [
        Text(f"{validity} · stopień {level} · prawdopodobieństwo {probability}", "notice"),
        Text(f"{warning.office or 'brak nazwy biura'} · {warning.id}"),
        Table(
            ["Od UTC", "Do UTC", "Publikacja UTC", "Pobrano UTC", "Opóźnienie"],
            [
                [
                    stamp(warning.valid_from),
                    stamp(warning.valid_to),
                    stamp(warning.published_at),
                    stamp(received),
                    delay(_lag(warning.published_at, received)),
                ]
            ],
            [21, 21, 21, 21, 16],
        ),
        Text(source_label, "body" if status.status == "fresh" else "notice"),
        Text("Treść komunikatu IMGW-PIB", "heading"),
        Text(warning.content or "Brak treści komunikatu."),
        Text(f"Komentarz · {warning.comment or 'brak'}"),
        Text("Brakujące pola · " + (", ".join(warning.missing_fields) or "nie zgłoszono")),
    ]
    if located.incomplete:
        blocks.append(Text("Brak geometrii dla części lub wszystkich obszarów.", "notice"))
    bbox = area_bounds(located.areas)
    if bbox:
        blocks.extend(map_blocks(store, credits, bbox, [], [located]))
    if warning.areas:
        rows = []
        for area, feature in zip(warning.areas, located.areas, strict=True):
            rows.append(
                [
                    area.code,
                    (feature.label if feature else None)
                    or (area.label if area.label != area.code else None)
                    or "brak nazwy",
                    (feature.properties.get("mapping_precision") or "dopasowana")
                    if feature
                    else "geometry_not_found",
                ]
            )
        blocks.append(Table(["Kod", "Obszar", "Geometria"], rows, [25, 50, 25], warning.id))
    if warning.warning_type == "hydro" and bbox:
        blocks.append(
            Text("Zlewnie są przybliżeniem obszarów prognoz. Precyzję mapowania podano w tabeli.")
        )
    return Report(
        "warning",
        now,
        "Ostrzeżenie IMGW-PIB",
        warning.event or "Brak nazwy zjawiska",
        blocks,
        credits,
    )


def _warning_list(
    entries: list[tuple[WarningAreaMap, str]], sources: list[Snapshot]
) -> list[Block]:
    if not sources:
        return []
    blocks: list[Block] = [Text("Ostrzeżenia IMGW-PIB", "heading")]
    if any(source.status.status != "fresh" or source.status.parser_warnings for source in sources):
        blocks.append(Text("Dane o ostrzeżeniach mogą być niepełne lub nieaktualne.", "notice"))
    if not entries:
        blocks.append(Text("Brak pasujących ostrzeżeń w dostępnych zapisach."))
        return blocks
    if len(entries) > _MAX_WARNINGS:
        blocks.append(
            Text(f"Tabela zawiera pierwsze {_MAX_WARNINGS} z {len(entries)} wpisów.", "notice")
        )
    rows = []
    for mapped, match in entries[:_MAX_WARNINGS]:
        w = mapped.warning
        if mapped.incomplete:
            match += " · brak pełnej geometrii"
        rows.append(
            [
                f"{w.event or 'Brak nazwy'} · stopień {w.level if w.level is not None else 'brak'}"
                f"\n{w.source_key}",
                match,
                f"{stamp(w.valid_from)} – {stamp(w.valid_to)}",
                stamp(w.published_at),
                delay(_lag(w.published_at, w.source.retrieved_at)),
                ", ".join(w.missing_fields) or "—",
            ]
        )
    blocks.append(
        Table(
            ["Zjawisko", "Obszar", "Ważność UTC", "Publikacja UTC", "Opóźnienie", "Braki"],
            rows,
            [21, 19, 17, 16, 13, 14],
        )
    )
    blocks.append(
        Text(
            "Zakres ważności może być niepełny. Dopasowania geometrii są orientacyjne. "
            "Raport nie zawiera lokalnych reguł użytkownika."
        )
    )
    return blocks


def _location(
    query: LocationQuery, snapshots: list[Snapshot], store: GeometryStore, now: datetime
) -> Report:
    lat, lon, radius = query.lat, query.lon, query.radius_km
    stations = [station for source in snapshots for station in source.stations]
    by_distance = sorted(
        (
            (distance_km(lat, lon, s.lat, s.lon), s)
            for s in stations
            if s.lat is not None and s.lon is not None
        ),
        key=lambda pair: pair[0],
    )
    nearby = [(km, s) for km, s in by_distance if km <= radius]
    nearest = [s for _, s in nearby[:10]]
    credits = list(dict.fromkeys(s.coordinate_source for s in stations if s.coordinate_source))
    sources = [source for source in snapshots if source.key.startswith("warnings")]
    active = [
        WarningAreaMap.resolve(w, store, credits)
        for source in sources
        for w in source.warnings
        if _active(w, now)
    ]
    # Same fallback as /location/summary. Never present a fallback as a local match.
    matched, fallback = [], []
    for item in active:
        (matched if item.covers((lon, lat)) else fallback).append(item)
    entries = [(item, "Punkt w obszarze") for item in matched]
    entries.extend(
        (item, "Brak dopasowania punktu") for item in fallback if not matched or item.incomplete
    )
    span = max(radius / 100, 0.01)
    width = span / max(cos(radians(lat)), 0.1)
    bbox = max(-180, lon - width), max(-90, lat - span), min(180, lon + width), min(90, lat + span)
    blocks: list[Block] = [
        Text(
            f"Stacje w promieniu {radius:g} km · {len(nearby)}. "
            f"Stacje bez współrzędnych · {len(stations) - len(by_distance)}. "
            f"Dopasowane ostrzeżenia · {len(matched)}. Pojedynczy zapis (snapshot, live_refresh)."
        ),
        *map_blocks(store, credits, bbox, nearest, matched, (lon, lat)),
        _source_table(snapshots),
        *_warning_list(entries, sources),
    ]
    if not nearest:
        blocks.append(Text("Brak pobliskich stacji w dostępnych danych.", "notice"))
    else:
        for km, station in nearby[:10]:
            distance = f"{km:.2f}".replace(".", ",")
            label = f"{station.name} · {station.id} · {distance} km"
            blocks.append(Text(label, "heading"))
            blocks.append(Text(f"Pobrano {stamp(station.source.retrieved_at)} UTC"))
            if station.observations:
                rows = []
                for item in station.observations:
                    value = (
                        "brak (null)" if item.value is None else str(item.value).replace(".", ",")
                    )
                    rows.append(
                        [
                            metric_label(item.metric),
                            f"{value} {item.unit or ''}".strip(),
                            stamp(item.observed_at),
                            delay(_lag(item.observed_at, station.source.retrieved_at)),
                        ]
                    )
                blocks.append(
                    Table(
                        ["Pomiar", "Wartość", "Czas UTC", "Opóźnienie"],
                        rows,
                        [33, 20, 28, 19],
                        label,
                    )
                )
            else:
                blocks.append(Text("Brak obserwacji."))
            if station.missing_fields:
                blocks.append(Text("Brakujące pola · " + ", ".join(station.missing_fields)))
    return Report(
        "location",
        now,
        "Pogoda w okolicy",
        f"Szerokość {lat:.5f}° · długość {lon:.5f}° · do 10 najbliższych stacji".replace(".", ","),
        blocks,
        credits,
    )


def _product(settings: Settings, product_id: str, selected: datetime | None, now: datetime) -> Text:
    # Only the four reviewed COSMO IDs may address a local manifest. Do not call
    # the render pipeline, follow a cached URL or treat a file listing as a PNG.
    from app.products.detail_cache import ProductDetailCache
    from app.products.frames import parse_frame_time
    from app.products.rendering import product_is_renderable

    label = f"{product_id} · klatka {stamp(selected) + ' UTC' if selected else 'niewybrana'}. "
    if not product_is_renderable(product_id):
        return Text(label + "Warstwa niedostępna w PDF.", "notice")
    try:
        if not (settings.cache_dir / "product_details").is_dir():
            return Text(label + "Brak lokalnego wykazu klatek.", "notice")
        manifest = ProductDetailCache(settings.cache_dir).read(product_id)
        if not manifest or manifest.product_id != product_id:
            return Text(label + "Brak lokalnego wykazu klatek.", "notice")
        if not manifest.files:
            return Text(label + "Brak klatek w lokalnym wykazie.", "notice")
        if len(manifest.files) > 500:
            raise ReportError("report_limit")
        age = (now - manifest.retrieved_at).total_seconds()
        label += f"Wykaz pobrano {stamp(manifest.retrieved_at)} UTC. "
        if manifest.error or age > settings.product_detail_cache_seconds:
            label += "Wykaz nieaktualny. "
        if selected:
            found = any(
                parse_frame_time(str(row.get("file", "")), category="grib_model") == selected
                for row in manifest.files
            )
            label += "Klatka w wykazie. " if found else "Brak wybranej klatki w wykazie. "
        return Text(label + "Tylko metadane. PDF nie zawiera rastra.", "notice")
    except (ValueError, TypeError, OSError):
        return Text(label + "Nie można odczytać wykazu klatek.", "notice")


def _map(
    settings: Settings,
    query: MapQuery,
    snapshots: list[Snapshot],
    store: GeometryStore,
    now: datetime,
) -> Report:
    west, south, east, north = query.bbox
    limit = query.max_delay_minutes
    selected: list[Station] = []
    credits: list[str] = []
    entries: list[tuple[WarningAreaMap, str]] = []
    warning_sources = []
    rows = []
    for layer, source in zip(query.layers, snapshots, strict=True):
        if source.key.startswith("warnings"):
            warning_sources.append(source)
        if source.status.last_success_at is None:
            rows.append([layer, "brak danych", "—", "—", "—", "—", "—"])
            continue
        if source.key.startswith("warnings"):
            in_view = unresolved = 0
            for warning in source.warnings:
                if not _active(warning, now):
                    continue
                item = WarningAreaMap.resolve(warning, store, credits)
                unresolved += item.incomplete
                if item.intersects(query.bbox):
                    in_view += 1
                    entries.append((item, "Prostokąt w widoku"))
                elif item.incomplete:
                    entries.append((item, "Zasięg nieznany"))
            rows.append([layer, str(in_view), str(unresolved), "—", "—", "—", "—"])
            continue

        visible = []
        times = []
        lags = []
        missing = 0
        for station in source.stations:
            if station.lat is None or station.lon is None:
                missing += 1
                continue
            if query.stale_only and source.status.status == "fresh":
                continue
            if station.coordinate_source and station.coordinate_source not in credits:
                credits.append(station.coordinate_source)
            if not (west <= station.lon <= east and south <= station.lat <= north):
                continue
            latest = _latest(station)
            lag = _lag(latest, station.source.retrieved_at)
            if limit is not None and lag is not None and lag > limit * 60:
                continue
            visible.append(station)
            if latest:
                times.append(latest)
            if lag is not None:
                lags.append(lag)
        selected.extend(visible)
        rows.append(
            [
                layer,
                str(len(visible)),
                str(missing),
                stamp(max(times, default=None)),
                delay(max(lags, default=None)),
                str(len(visible) - len(lags)),
                str(sum(o.value is None or o.missing for s in visible for o in s.observations)),
            ]
        )
    filters = "tylko nieaktualne źródła" if query.stale_only else "wszystkie źródła"
    filters += f" · do {limit} min" if limit is not None else " · bez limitu opóźnienia"
    bbox = ",".join(str(number) for number in query.bbox)
    params = f"?layers={','.join(query.layers)}&bbox={bbox}"
    blocks: list[Block] = [
        Text(f"Filtry stacji · {filters}. Nieznane opóźnienia pozostają w wynikach."),
        *map_blocks(store, credits, query.bbox, selected, [m for m, _ in entries]),
        Table(
            [
                "Warstwa",
                "W widoku",
                "Brak geometrii",
                "Najnowszy UTC",
                "Maks. opóźnienie",
                "Nieznane",
                "Braki",
            ],
            rows,
            [21, 10, 13, 19, 15, 12, 10],
        ),
        Text(
            "W widoku zliczono stacje i ostrzeżenia według prostokątów ich obszarów. "
            "Brak geometrii obejmuje całą warstwę i częściowe dopasowania. "
            "Dla ostatnich znaczników pomiaru podano maksymalne opóźnienie i liczbę stacji "
            "z nieznanym opóźnieniem. Braki to puste wartości pomiarów w widoku."
        ),
        _source_table(snapshots),
    ]
    if query.product_id:
        blocks.append(_product(settings, query.product_id, query.frame_time, now))
    blocks.extend(_warning_list(entries, warning_sources))
    blocks.extend(
        [
            Text("Eksporty API · bez filtrów stacji i rastra", "heading"),
            Text("/api/v1/export/map.geojson" + params),
            Text("/api/v1/export/map-state.json" + params),
        ]
    )
    return Report("map", now, "Podsumowanie mapy", f"Zasięg W, S, E, N · {bbox}", blocks, credits)


def build_briefing(
    settings: Settings,
    query: LocationQuery | WarningQuery | FreshnessQuery | MapQuery,
    now: datetime,
) -> Report:
    cache = SourceCache(settings.cache_dir)
    if isinstance(query, FreshnessQuery):
        return _freshness([read_snapshot(cache, key, now) for key in SOURCE_BY_KEY], now)
    store = GeometryStore(settings.geometry_dir)
    if (settings.geometry_dir / "manifest.json").is_file():
        try:
            store.load_all()
        except (OSError, ValueError, TypeError, AttributeError):
            # An unreadable manifest does not authorize any geometry.
            store = GeometryStore(settings.geometry_dir)
    if isinstance(query, WarningQuery):
        key = query.warning_id.partition(":")[0]
        return _warning(query, read_snapshot(cache, key, now), store, now)
    layers = query.layers if isinstance(query, MapQuery) else list(_LAYER_SOURCES)
    snapshots = [read_snapshot(cache, _LAYER_SOURCES[layer], now) for layer in layers]
    for source in snapshots:
        if source.key == "synop":
            apply_reviewed_station_coordinates(source.stations, store)
    if isinstance(query, LocationQuery):
        return _location(query, snapshots, store, now)
    return _map(settings, query, snapshots, store, now)
