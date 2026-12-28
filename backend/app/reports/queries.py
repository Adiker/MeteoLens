"""Closed set of report inputs. The client never supplies document content or paths."""

import re
from datetime import date
from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    WithJsonSchema,
    field_validator,
    model_validator,
)

from app.reports.models import Bounds

type Layer = Literal[
    "synop_stations", "meteo_stations", "hydro_stations", "warnings_meteo", "warnings_hydro"
]


class ReportQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class StationQuery(ReportQuery):
    station_id: str = Field(
        max_length=80, pattern=r"^(synop|hydro|meteo|synop-archive):[A-Za-z0-9_-]+$"
    )
    start: date = Field(alias="from")
    to: date
    metric: str | None = Field(default=None, max_length=64, pattern=r"^[a-z][a-z0-9_]*$")

    @field_validator("start", "to", mode="before")
    @classmethod
    def calendar_day(cls, value: str | date) -> str | date:
        if isinstance(value, str) and not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError("Expected YYYY-MM-DD")
        return value

    @model_validator(mode="after")
    def check_range(self) -> Self:
        if not 0 <= (self.to - self.start).days < 31:
            raise ValueError("Choose 1 to 31 consecutive UTC dates")
        return self


class LocationQuery(ReportQuery):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    radius_km: float = Field(default=50, gt=0, le=500)


class FreshnessQuery(ReportQuery):
    pass


class WarningQuery(ReportQuery):
    warning_id: str = Field(
        max_length=160, pattern=r"^warnings(meteo|hydro):[a-zA-Z0-9_:-][a-zA-Z0-9_: -]*$"
    )


class MapQuery(ReportQuery):
    layers: Annotated[
        list[Layer],
        Field(min_length=1, max_length=5),
        WithJsonSchema(
            {"type": "string", "description": "1–5 unique map layer keys, comma-separated"}
        ),
    ]
    bbox: Annotated[
        Bounds, WithJsonSchema({"type": "string", "description": "WGS84 west,south,east,north"})
    ]
    max_delay_minutes: int | None = Field(default=None, ge=0, le=525600)
    stale_only: bool = False
    product_id: str | None = Field(
        default=None, max_length=80, pattern=r"^[A-Za-z0-9_]+([.-][A-Za-z0-9_]+)*$"
    )
    frame_time: AwareDatetime | None = None

    @field_validator("layers", "bbox", mode="before", json_schema_input_type=str)
    @classmethod
    def split_csv(cls, value: object) -> object:
        # FastAPI reads array-shaped fields as getlist(), even for one CSV parameter.
        if isinstance(value, list) and len(value) == 1 and isinstance(value[0], str):
            value = value[0]
        return value.split(",") if isinstance(value, str) else value

    @model_validator(mode="after")
    def check_view(self) -> Self:
        w, s, e, n = self.bbox
        if not (-180 <= w < e <= 180 and -90 <= s < n <= 90) or min(e - w, n - s) < 1e-5:
            raise ValueError("Invalid map bounds")
        if len(set(self.layers)) != len(self.layers):
            raise ValueError("Duplicate map layer")
        if self.frame_time and not self.product_id:
            raise ValueError("Missing product")
        return self
