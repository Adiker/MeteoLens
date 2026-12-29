"""An independent, bounded archive-only analysis route."""

from datetime import UTC, datetime
from sqlite3 import OperationalError
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel

from app.geometry.loader import get_geometry_store
from app.imgw.station_mapping import StationMappingError
from app.normalization.models import PROCESSED_NOTICE
from app.services.extreme_models import ExtremeParams, ExtremeQuery, ExtremesResponse
from app.services.extreme_series import AnalysisLimit
from app.services.extremes import analyze

router = APIRouter(prefix="/api/v1", tags=["v1"])
MAX_BYTES = 2 * 1024 * 1024


@router.get("/extremes", response_model=ExtremesResponse)
def daily_extremes(request: Request, params: Annotated[ExtremeParams, Query()]) -> Response:
    """Compare daily archives, with the same number of days in both selected periods."""
    if len(request.query_params.multi_items()) != len(request.query_params):
        raise HTTPException(
            422,
            detail={
                "error": {
                    "code": "repeated_parameter",
                    "message": "Parametry nie mogą się powtarzać.",
                }
            },
        )
    query = ExtremeQuery(**{**dict(params), "station_ids": params.station_ids.split(",")})
    try:
        # Encode on the worker, inside the analysis gate and outside the event loop.
        analysis = analyze(query, request.app.state.interactive_idle)
        payload = analysis.model_dump_json().encode()
        if len(payload) > MAX_BYTES:
            raise AnalysisLimit
    except AnalysisLimit as exc:
        raise HTTPException(
            422,
            detail={
                "error": {
                    "code": "analysis_limit",
                    "message": "Limit analizy lub niespójne dane. Sprawdź zakres i import.",
                }
            },
        ) from exc
    except (OperationalError, StationMappingError) as exc:
        raise HTTPException(
            503,
            detail={
                "error": {
                    "code": "archive_unavailable",
                    "message": "Archiwum lokalne jest niedostępne.",
                }
            },
        ) from exc
    return Response(payload, media_type="application/json")


class MapPoint(BaseModel):
    type: Literal["Point"] = "Point"
    coordinates: tuple[float, float]


class SiteIdentity(BaseModel):
    id: str
    name: str
    station_type: Literal["synop"] = "synop"


class ArchiveSite(BaseModel):
    type: Literal["Feature"] = "Feature"
    id: str
    geometry: MapPoint
    properties: SiteIdentity


class BoundaryCollection(BaseModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[dict]


class ExtremesContext(BaseModel):
    generated_at: datetime
    stations: list[ArchiveSite]
    boundaries: BoundaryCollection
    missing_fields: list[str]
    attributions: list[str]
    dataset_versions: dict[str, str | None]
    processed_notice: str = PROCESSED_NOTICE


@router.get("/extremes/context")
def extremes_context() -> ExtremesContext:
    """Reviewed station locations and province outlines, independent of live caches."""
    store = get_geometry_store()
    keys = ("teryt_voivodeships", "synop_stations")
    datasets = [item for key in keys if (item := store.get_dataset(key)) and item.loaded]
    versions = {item.key: item.dataset_version for item in datasets}
    stations = []
    for site in store.features_for_dataset("synop_stations"):
        if site.geometry_type == "Point":
            station_id = f"synop:{site.code}"
            stations.append(
                ArchiveSite(
                    id=station_id,
                    geometry=MapPoint(coordinates=site.coordinates[:2]),
                    properties=SiteIdentity(id=station_id, name=site.label or station_id),
                )
            )
    areas = [
        {
            "type": "Feature",
            "properties": {"teryt": area.code, "name": area.label},
            "geometry": {"type": area.geometry_type, "coordinates": area.coordinates},
        }
        for area in store.features_for_dataset("teryt_voivodeships")
        if area.geometry_type in {"Polygon", "MultiPolygon"}
    ]
    return ExtremesContext(
        generated_at=datetime.now(UTC),
        stations=stations,
        boundaries=BoundaryCollection(features=areas),
        missing_fields=[key for key in keys if key not in versions],
        attributions=[item.attribution or item.title for item in datasets],
        dataset_versions=versions,
    )
