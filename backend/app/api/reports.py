"""Public read-only PDF attachments."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, Response

from app.core import config
from app.reports.models import ReportError, ReportKind
from app.reports.queries import (
    FreshnessQuery,
    LocationQuery,
    MapQuery,
    ReportQuery,
    StationQuery,
    WarningQuery,
)
from app.reports.runner import run_report


class PDFResponse(Response):
    media_type = "application/pdf"


router = APIRouter(
    prefix="/api/v1/reports",
    tags=["reports"],
    default_response_class=PDFResponse,
    responses={
        200: {"content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}}},
        404: {"description": "Object not found"},
        409: {"description": "Ambiguous warning identifier"},
        422: {"description": "Invalid query or report limit exceeded"},
        503: {"description": "Source or renderer unavailable"},
        504: {"description": "Report deadline exceeded"},
    },
)


async def _download(request: Request, kind: ReportKind, query: ReportQuery) -> Response:
    try:
        pdf = await run_report(request, config.get_settings(), kind, query)
    except ReportError as error:
        raise HTTPException(
            error.status, detail={"error": {"code": error.code, "message": "PDF unavailable."}}
        ) from error
    return PDFResponse(
        pdf,
        headers={
            "Content-Disposition": f'attachment; filename="meteolens-{kind}.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/station.pdf")
async def station_report(request: Request, query: Annotated[StationQuery, Query()]) -> Response:
    return await _download(request, "station", query)


@router.get("/warning.pdf")
async def warning_report(request: Request, query: Annotated[WarningQuery, Query()]) -> Response:
    return await _download(request, "warning", query)


@router.get("/freshness.pdf")
async def freshness_report(request: Request, query: Annotated[FreshnessQuery, Query()]) -> Response:
    return await _download(request, "freshness", query)


@router.get("/location.pdf")
async def location_report(request: Request, query: Annotated[LocationQuery, Query()]) -> Response:
    return await _download(request, "location", query)


@router.get("/map.pdf")
async def map_report(request: Request, query: Annotated[MapQuery, Query()]) -> Response:
    return await _download(request, "map", query)
