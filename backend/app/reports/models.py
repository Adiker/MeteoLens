"""Small print vocabulary shared by the read-only report builders and PDF writer."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

type ReportKind = Literal["station", "location", "map", "freshness", "warning"]
type Position = tuple[float, float]
type Bounds = tuple[float, float, float, float]

MAX_ROWS = 500
MAX_PDF_BYTES = 2 * 1024 * 1024
MAX_PAGES = 40


class ReportError(Exception):
    def __init__(self, code: str, status: int = 422) -> None:
        super().__init__(code)
        self.code = code
        self.status = status


def stamp(value: datetime | None) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S") if value else "brak danych"


def delay(value: int | None) -> str:
    return f"{value} s" if value is not None else "nieznane"


@dataclass(frozen=True)
class Text:
    body: str
    tone: Literal["body", "heading", "notice"] = "body"


@dataclass(frozen=True)
class Table:
    headers: list[str]
    rows: list[list[str]]
    widths: list[int]
    continuation: str = ""


@dataclass(frozen=True)
class MapGraphic:
    bbox: Bounds
    paths: list[list[Position]]
    markers: list[Position]
    caption: str
    focus: Position | None = None
    warning_paths: list[list[Position]] = field(default_factory=list)


@dataclass(frozen=True)
class Chart:
    label: str
    points: list[tuple[datetime, float | None]]
    daily: bool


type Block = Text | Table | MapGraphic | Chart


@dataclass(frozen=True)
class Report:
    kind: ReportKind
    generated_at: datetime
    title: str
    subtitle: str
    blocks: list[Block]
    credits: list[str] = field(default_factory=list)
