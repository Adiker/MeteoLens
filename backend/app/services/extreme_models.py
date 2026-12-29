"""Public contract and calendar bounds for the archive explorer."""

import re
from datetime import date, datetime, timedelta
from typing import Literal, NamedTuple, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.services.extreme_statistics import Direction, Summary
from app.services.freshness import ALERTING_DISCLAIMER

Metric = Literal[
    "max_temperature",
    "min_temperature",
    "temperature",
    "ground_min_temperature",
    "precipitation_sum",
    "water_level",
    "flow",
    "water_temperature",
]
Kind = Literal["synop_daily", "hydro_daily"]
Window = tuple[date, date]
DAY = timedelta(days=1)


class Definition(NamedTuple):
    kind: Kind
    field: str
    unit: str


METRICS: dict[Metric, Definition] = {
    "max_temperature": Definition("synop_daily", "TMAX", "°C"),
    "min_temperature": Definition("synop_daily", "TMIN", "°C"),
    "temperature": Definition("synop_daily", "STD", "°C"),
    "ground_min_temperature": Definition("synop_daily", "TMNG", "°C"),
    "precipitation_sum": Definition("synop_daily", "SMDB", "mm"),
    "water_level": Definition("hydro_daily", "COSTAN", "cm"),
    "flow": Definition("hydro_daily", "COPRZP", "m³/s"),
    "water_temperature": Definition("hydro_daily", "COPTMP", "°C"),
}


class Parameters(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    metric: Metric
    start: date = Field(ge=date(1900, 1, 1), le=date(2100, 12, 31))
    end: date = Field(ge=date(1900, 1, 1), le=date(2100, 12, 31))
    reference_start: int = Field(ge=1900, le=2100)
    reference_end: int = Field(ge=1900, le=2100)
    threshold: float = Field(ge=-1_000_000, le=1_000_000)
    compare_start: date | None = Field(default=None, ge=date(1900, 1, 1), le=date(2100, 12, 31))
    direction: Direction = "gte"
    percentile: float = Field(default=95, ge=0, le=100)
    limit: int = Field(default=10, ge=1, le=30)

    @field_validator("start", "end", "compare_start", mode="before")
    @classmethod
    def calendar_day(cls, value):
        if isinstance(value, str) and not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError("Expected YYYY-MM-DD.")
        return value

    def windows(self) -> list[Window]:
        windows = [(self.start, self.end)]
        if self.compare_start:
            windows.append((self.compare_start, self.compare_start + (self.end - self.start)))
        return windows


class ExtremeParams(Parameters):
    station_ids: str = Field(max_length=100, description="1–4 unique comma-separated station IDs")

    @model_validator(mode="after")
    def check_request(self) -> Self:
        ids = self.station_ids.split(",")
        pattern = (
            r"hydro:[0-9]{9}"
            if METRICS[self.metric].kind == "hydro_daily"
            else r"(?:synop:[0-9]{5}|synop-archive:[0-9]{9})"
        )
        if (
            len(set(ids)) != len(ids)
            or len(ids) > 4
            or any(not re.fullmatch(pattern, station_id) for station_id in ids)
        ):
            raise ValueError("Choose 1–4 distinct IDs compatible with the metric.")
        if self.metric == "precipitation_sum" and self.threshold < 0:
            raise ValueError("Negative precipitation threshold.")
        if not 0 <= self.reference_end - self.reference_start < 30:
            raise ValueError("Choose 1–30 reference years.")
        for start, end in self.windows():
            try:
                anniversary = start.replace(year=start.year + 1)
            except ValueError:  # February 29
                anniversary = date(start.year + 1, 3, 1)
            if not start <= end < anniversary or end.year > 2100:
                raise ValueError("An inclusive period must end before its first anniversary.")
            if self.reference_end + end.year - start.year > 2100:
                raise ValueError("Reference season ends after 2100.")
        return self


class ExtremeQuery(Parameters):
    station_ids: list[str]


class ExtremeDay(BaseModel):
    day: date
    value: float | None = None
    missing_reason: str | None = None
    raw_field: str | None = None
    quality_status: str | None = None
    source_index: int | None = None
    source_value: float | None = None
    source_missing: bool | None = None
    interpretation: Literal["no_precipitation"] | None = None


class ExtremePeriod(Summary):
    start: date
    end: date
    days: list[ExtremeDay]
    dry_days: int | None
    wet_days: int | None
    overlaps_reference: bool


class ExtremeSource(BaseModel):
    model_config = ConfigDict(frozen=True)
    station_name: str
    source_station_id: str
    import_run_id: str
    import_source_url: str
    retrieved_at: datetime
    station_mapping_version: str | None
    source_file_sha256: str | None
    source_file_last_modified: str | None
    station_mapping_status: str | None
    station_mapping_source_url: str | None
    station_mapping_retrieved_at: str | None


class ExtremeStation(BaseModel):
    station_id: str
    station_name: str | None
    target: ExtremePeriod
    comparison: ExtremePeriod | None
    sources: list[ExtremeSource]
    excluded: dict[str, int]


class ExtremeEmpty(BaseModel):
    code: str = "no_daily_archive"
    message: str = "Brak użytecznych obserwacji dobowych w wybranych okresach."
    source_keys: list[str]


class ExtremesResponse(BaseModel):
    generated_at: datetime
    query: ExtremeQuery
    unit: str
    source_field: str
    archive_kind: Kind
    origin: Literal["archive_import"] = "archive_import"
    temporal_resolution: Literal["1d"] = "1d"
    algorithm: str = (
        "MeteoLens daily v1 • źródłowy dzień kalendarzowy, bez interpolacji luk. "
        "Percentyl typu 7, h=(n−1)p/100. Próg włącznie, epizod od 1 dnia. "
        "Rangi 1,1,3, wcześniej przy remisie. Suma tylko dla obserwowanych dni opadu. "
        "Sucha doba: 0 mm, także pusty SMDB ze statusem 9 bez flagi braku. Mokra: >0 mm. "
        "Anomalia średniej dziennej względem średniej z ≥5 sezonów MM-DD o pokryciu "
        "≥90% każdy, ≥90% całej bazy i okresu. To nie jest oficjalna norma."
    )
    attribution: str = (
        "Źródłem danych jest Instytut Meteorologii i Gospodarki Wodnej "
        "- Państwowy Instytut Badawczy (IMGW-PIB)."
    )
    processed_notice: str = (
        "Dane Instytutu Meteorologii i Gospodarki Wodnej - Państwowego Instytutu "
        "Badawczego zostały przetworzone przez MeteoLens."
    )
    disclaimer: str = ALERTING_DISCLAIMER
    synthetic: bool
    stations: list[ExtremeStation]
    empty_state: ExtremeEmpty | None
