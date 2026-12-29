"""Small vector maps from reviewed, locally cached geometries only."""

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import pairwise

from app.geometry.loader import GeometryFeature, GeometryStore
from app.geometry.spatial import find_area_geometry, point_in_geometry
from app.normalization.models import Station, Warning
from app.reports.models import Block, Bounds, MapGraphic, Position, Text

MAX_MARKERS = 1000
MAX_VERTICES = 25_000


def _rings(feature: GeometryFeature) -> Iterator[list[Position]]:
    polygons = [feature.coordinates] if feature.geometry_type == "Polygon" else feature.coordinates
    for polygon in polygons:
        for ring in polygon:
            yield [(point[0], point[1]) for point in ring]


def _bounds(feature: GeometryFeature) -> Bounds:
    xs, ys = zip(*(point for ring in _rings(feature) for point in ring), strict=True)
    return min(xs), min(ys), max(xs), max(ys)


def _intersects(feature: GeometryFeature, bbox: Bounds) -> bool:
    # Same conservative bounding-rectangle test as the map API.
    w, s, e, n = bbox
    left, bottom, right, top = _bounds(feature)
    return left <= e and right >= w and bottom <= n and top >= s


def _visible_edge(ring: list[Position], bbox: Bounds) -> bool:
    # Outlines are unfilled. A small viewport may be entirely inside a polygon
    # without one visible edge. Check segments before promising a line in the key.
    w, s, e, n = bbox
    for (x, y), (xx, yy) in pairwise(ring):
        start, end = 0.0, 1.0
        for a, b, low, high in ((x, xx, w, e), (y, yy, s, n)):
            if a == b:
                if not low <= a <= high:
                    break
                continue
            entry, exit_ = sorted(((low - a) / (b - a), (high - a) / (b - a)))
            start, end = max(start, entry), min(end, exit_)
            if start > end:
                break
        else:
            return True
    return False


@dataclass(frozen=True)
class WarningAreaMap:
    warning: Warning
    areas: list[GeometryFeature | None]

    @classmethod
    def resolve(
        cls, warning: Warning, store: GeometryStore, credits: list[str]
    ) -> "WarningAreaMap":
        # Even a negative spatial match depends on the reviewed dataset.
        areas = [find_area_geometry(store, area) for area in warning.areas]
        for feature in areas:
            if feature:
                _credit(store, feature, credits)
        return cls(warning, areas)

    @property
    def incomplete(self) -> bool:
        return not self.areas or None in self.areas

    def covers(self, location: Position) -> bool:
        return any(feature and point_in_geometry(*location, feature) for feature in self.areas)

    def intersects(self, bbox: Bounds) -> bool:
        return any(feature and _intersects(feature, bbox) for feature in self.areas)


def _credit(store: GeometryStore, feature: GeometryFeature, credits: list[str]) -> None:
    dataset = store.get_dataset(feature.dataset_key)
    if dataset and dataset.attribution and dataset.attribution not in credits:
        credits.append(dataset.attribution)


def area_bounds(areas: list[GeometryFeature | None]) -> Bounds | None:
    rectangles = [_bounds(area) for area in areas if area]
    if not rectangles:
        return None
    left, bottom, right, top = zip(*rectangles, strict=True)
    return min(left) - 0.1, min(bottom) - 0.1, max(right) + 0.1, max(top) + 0.1


def map_blocks(
    store: GeometryStore,
    credits: list[str],
    bbox: Bounds,
    stations: list[Station],
    alerts: list[WarningAreaMap],
    focus: Position | None = None,
) -> list[Block]:
    """Draw whole rings only. Spatial tests always use the full reviewed geometry."""
    notes: list[Block] = []
    markers = [(s.lon, s.lat) for s in stations if s.lon is not None and s.lat is not None]
    if len(markers) > MAX_MARKERS:
        notes.append(Text(f"Na szkicu zaznaczono pierwsze {MAX_MARKERS} stacji.", "notice"))

    paths: list[list[Position]] = []
    warning_paths: list[list[Position]] = []
    remaining = MAX_VERTICES
    omitted = False
    seen: set[str] = set()

    def add(feature: GeometryFeature, target: list[list[Position]]) -> None:
        nonlocal remaining, omitted
        if feature.id in seen:
            return
        seen.add(feature.id)
        if not _intersects(feature, bbox):
            return
        for ring in _rings(feature):
            if not _visible_edge(ring, bbox):
                continue
            if len(ring) > remaining:
                omitted = True
                continue
            remaining -= len(ring)
            target.append(ring)
        _credit(store, feature, credits)

    for alert in alerts:
        for area in alert.areas:
            if area:
                add(area, warning_paths)
    for region in store.features_for_dataset("teryt_voivodeships"):
        add(region, paths)
    if omitted:
        notes.append(Text("Limit szczegółów szkicu. Część konturów pominięto.", "notice"))
    if not paths and not markers and not warning_paths:
        return [Text("Brak geometrii punktów lub konturów w tym widoku.", "notice"), *notes]

    legend = []
    if focus:
        legend.append("wybrany punkt")
    if markers:
        legend.append(f"stacje ({min(len(markers), MAX_MARKERS)})")
    if paths:
        legend.append("granice województw")
    if warning_paths:
        legend.append("kontury ostrzeżeń (orientacyjne)")
    return [
        MapGraphic(bbox, paths, markers[:MAX_MARKERS], " · ".join(legend), focus, warning_paths),
        *notes,
    ]
