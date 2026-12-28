"""Deterministic A4 typesetting. Only text and vector primitives, no markup or URL loaders."""

from datetime import UTC
from io import BytesIO
from math import cos, radians
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase.pdfmetrics import getRegisteredFontNames, registerFont, stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from app.reports.models import (
    MAX_PAGES,
    MAX_PDF_BYTES,
    Chart,
    MapGraphic,
    Position,
    Report,
    ReportError,
    Table,
    Text,
    stamp,
)
from app.services.freshness import ALERTING_DISCLAIMER

SOURCE = (
    "Źródłem danych jest Instytut Meteorologii i Gospodarki Wodnej - Państwowy "
    "Instytut Badawczy (IMGW-PIB)."
)
PROCESSED = (
    "Dane Instytutu Meteorologii i Gospodarki Wodnej - Państwowego Instytutu "
    "Badawczego zostały przetworzone przez MeteoLens."
)
TITLES = {
    "station": "Stacja",
    "warning": "Ostrzeżenie",
    "map": "Widok mapy",
    "location": "Lokalizacja",
    "freshness": "Źródła",
}
INK, TEAL, MUTED = "#122C3C", "#00635D", "#405666"
PALE, RULE, RED = "#F0F6F7", "#B6CACC", "#AD3027"
REGULAR, BOLD = "DejaVuSans", "DejaVuSans-Bold"
WIDTH, HEIGHT = A4
LEFT, FLOOR = 36, 104
AREA = WIDTH - 2 * LEFT
RIGHT = LEFT + AREA


def _lines(text: str, width: float, size: float, font: str = REGULAR) -> list[str]:
    """Wrap by measured width, splitting even an unbroken URL or digest."""
    if len(text) > 16000:
        raise ReportError("report_limit")
    lines = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split():
            word = "".join(c for c in word if c.isprintable())
            if line and stringWidth(line + " " + word, font, size) > width:
                lines.append(line)
                line = ""
            if stringWidth(word, font, size) > width:
                for char in word:
                    if stringWidth(line + char, font, size) > width:
                        lines.append(line)
                        line = ""
                    line += char
            else:
                line = f"{line} {word}" if line else word
        lines.append(line)
    return lines


class Layout:
    def __init__(self, pdf: Canvas, report: Report) -> None:
        self.pdf = pdf
        self.report = report
        self.page = 0
        self.y = 0.0
        self.new_page()

    def label(self, x, y, text, size=10, color=INK, font=REGULAR, *, right=False):
        self.pdf.setFont(font, size)
        self.pdf.setFillColor(HexColor(color))
        draw = self.pdf.drawRightString if right else self.pdf.drawString
        draw(x, y, text)

    def rect(self, x, y, w, h, color):
        self.pdf.setFillColor(HexColor(color))
        self.pdf.rect(x, y, w, h, fill=1, stroke=0)

    def new_page(self):
        if self.page:
            self.footer()
            self.pdf.showPage()
        self.page += 1
        if self.page > MAX_PAGES:
            raise ReportError("report_limit")
        top = HEIGHT - 40
        self.rect(LEFT, top - 3, 5, 15, TEAL)
        self.label(LEFT + 12, top, "MeteoLens", 14, TEAL, BOLD)
        self.label(LEFT + 110, top, TITLES[self.report.kind].upper() + "   /   ALPHA", 9, INK, BOLD)
        self.label(
            RIGHT,
            top,
            "Utworzono " + stamp(self.report.generated_at) + " UTC",
            9,
            MUTED,
            right=True,
        )
        self.rect(LEFT, top - 13, AREA, 1, RULE)
        self.y = top - 24
        if self.page == 1:
            self.paragraph(self.report.title, 21, BOLD, INK)
            self.paragraph(self.report.subtitle, 11, BOLD, TEAL)
            self.y -= 5
        else:
            title = _lines(self.report.title, AREA - 100, 10, BOLD)
            self.label(LEFT, self.y - 10, title[0] + ("…" if len(title) > 1 else ""), 10, INK, BOLD)
            self.label(RIGHT, self.y - 10, "Ciąg dalszy", 9, MUTED, right=True)
            self.y -= 24

    def footer(self):
        self.rect(LEFT, FLOOR - 7, AREA, 1, RULE)
        y = FLOOR - 20
        for note in (SOURCE, PROCESSED, ALERTING_DISCLAIMER):
            for line in _lines(note, AREA, 8.3):
                self.label(LEFT, y, line, 8.3, MUTED)
                y -= 10.5
        self.label(LEFT, 21, "MeteoLens   /   Dane przetworzone   /   Czas UTC", 8.5, TEAL, BOLD)
        self.label(RIGHT, 21, f"Strona {self.page}", 9, INK, BOLD, right=True)

    def reserve(self, height):
        if self.y - height < FLOOR:
            self.new_page()
        if self.y - height < FLOOR:
            raise ReportError("report_limit")

    def paragraph(self, body, size=10, font=REGULAR, color=INK, notice=False, keep=0):
        pad = 9 if notice else 0
        lines = _lines(body, AREA - 2 * pad, size, font)
        step = size * 1.34
        while lines:
            self.reserve(min(len(lines), 3) * step + 2 * pad + keep)
            count = int((self.y - FLOOR - 2 * pad) / step)
            height = min(len(lines), count) * step + 2 * pad
            if notice:
                self.rect(LEFT, self.y - height, AREA, height, "#FFF2D6")
                self.rect(LEFT, self.y - height, 3, height, "#995008")
            self.y -= pad
            for line in lines[:count]:
                self.label(LEFT + pad, self.y - size, line, size, color, font)
                self.y -= step
            lines = lines[count:]
            self.y -= pad + 6

    def table(self, table: Table):
        widths = [AREA * w / sum(table.widths) for w in table.widths]

        def wrap(row, font):
            cells = [_lines(t, w - 10, 9, font) for t, w in zip(row, widths, strict=True)]
            return cells, max(map(len, cells)) * 11.6 + 8

        def draw(cells, height, bg, font, fg):
            self.rect(LEFT, self.y - height, AREA, height, bg)
            x = LEFT + 5
            for lines, width in zip(cells, widths, strict=True):
                for i, line in enumerate(lines):
                    self.label(x, self.y - 13 - i * 11.6, line, 9, fg, font)
                x += width
            self.y -= height

        headers, header_height = wrap(table.headers, BOLD)
        for i, row in enumerate(table.rows):
            cells, height = wrap(row, REGULAR)
            if not i or self.y - height < FLOOR:
                self.reserve(height + header_height + (24 if i and table.continuation else 0))
                if i and table.continuation:
                    self.paragraph(table.continuation, 11, BOLD, TEAL)
                    self.reserve(height + header_height)
                draw(headers, header_height, INK, BOLD, "#FFFFFF")
            draw(cells, height, PALE if i % 2 == 0 else "#FFFFFF", REGULAR, INK)
        self.rect(LEFT, self.y, AREA, 0.6, RULE)
        self.y -= 10

    def chart(self, chart: Chart):
        # Independent points avoid implying readings between samples or across gaps.
        self.reserve(153)
        values = [v for _, v in chart.points if v is not None]
        lo, hi = min(values), max(values)
        start, end = chart.points[0][0], chart.points[-1][0]
        self.rect(LEFT, self.y - 143, AREA, 143, PALE)
        label = _lines(chart.label, AREA - 195, 10, BOLD)
        self.label(
            LEFT + 10, self.y - 16, label[0] + ("…" if len(label) > 1 else ""), 10, TEAL, BOLD
        )
        self.label(
            RIGHT - 10,
            self.y - 16,
            f"Pomiary {len(values)}   /   Braki {len(chart.points) - len(values)}",
            9,
            MUTED,
            right=True,
        )
        bottom = self.y - 112
        left = LEFT + 72
        width = AREA - 88
        for v in sorted({lo, hi}):
            y = bottom + (76 * (v - lo) / (hi - lo) if hi > lo else 38)
            self.label(left - 9, y - 3, f"{v:.5g}".replace(".", ","), 9, MUTED, right=True)
            self.rect(left, y, width, 0.5, RULE)
        for at, value in chart.points:
            if value is None:
                continue
            x = left + width * ((at - start) / (end - start) if end > start else 0.5)
            y = bottom + (76 * (value - lo) / (hi - lo) if hi > lo else 38)
            if chart.daily:
                self.rect(x - 2, y - 2, 4, 4, INK)
            else:
                self.pdf.setFillColor(HexColor(TEAL))
                self.pdf.circle(x, y, 1.9, stroke=0, fill=1)
        size = 10 if chart.daily else 19
        self.label(left, bottom - 20, stamp(start)[:size], 9, MUTED)
        self.label(left + width, bottom - 20, stamp(end)[:size], 9, MUTED, right=True)
        self.y -= 153

    def map(self, graphic: MapGraphic):
        self.reserve(248)
        w, s, e, n = graphic.bbox
        aspect = cos(radians((s + n) / 2))
        scale = min((AREA - 8) / ((e - w) * aspect), 180 / (n - s))
        width, height = (e - w) * aspect * scale, (n - s) * scale
        left, bottom = LEFT + (AREA - width) / 2, self.y - 94 - height / 2

        def project(p: Position):
            return left + (p[0] - w) * aspect * scale, bottom + (p[1] - s) * scale

        self.rect(LEFT, self.y - 188, AREA, 188, PALE)
        self.pdf.saveState()
        clip = self.pdf.beginPath()
        clip.rect(left, bottom, width, height)
        self.pdf.clipPath(clip, stroke=0)
        for paths, warning in ((graphic.paths, False), (graphic.warning_paths, True)):
            self.pdf.setStrokeColor(HexColor(RED if warning else MUTED))
            self.pdf.setLineWidth(1.6 if warning else 0.65)
            if warning:
                self.pdf.setDash(4, 2)
            for ring in paths:
                if not ring:
                    continue
                path = self.pdf.beginPath()
                path.moveTo(*project(ring[0]))
                for position in ring[1:]:
                    path.lineTo(*project(position))
                self.pdf.drawPath(path)
        self.pdf.setDash()
        self.pdf.setStrokeColor(HexColor("#FFFFFF"))
        self.pdf.setFillColor(HexColor(TEAL))
        self.pdf.setLineWidth(0.6)
        for position in graphic.markers:
            self.pdf.circle(*project(position), 2.45, fill=1, stroke=1)
        if graphic.focus:
            x, y = project(graphic.focus)
            self.pdf.setStrokeColor(HexColor(INK))
            self.pdf.setLineWidth(2)
            self.pdf.line(x - 6, y, x + 6, y)
            self.pdf.line(x, y - 6, x, y + 6)
        self.pdf.restoreState()
        self.y -= 194
        self.paragraph(graphic.caption, 9, BOLD, TEAL)
        symbols = []
        if graphic.focus:
            symbols.append("+ punkt")
        if graphic.markers:
            symbols.append("● stacja")
        if graphic.paths:
            symbols.append("linia ciągła – granica")
        if graphic.warning_paths:
            symbols.append("linia przerywana – ostrzeżenie")
        self.paragraph("   /   ".join(symbols), 9, REGULAR, MUTED)

    def draw(self):
        for block in self.report.blocks:
            if isinstance(block, Table):
                self.table(block)
            elif isinstance(block, Text):
                if block.tone == "heading":
                    self.paragraph(block.body, 12, BOLD, TEAL, keep=80)
                else:
                    self.paragraph(block.body, notice=block.tone == "notice")
            elif isinstance(block, Chart):
                self.chart(block)
            elif isinstance(block, MapGraphic):
                self.map(block)
        if self.report.credits:
            self.paragraph("Źródła dodatkowe", 11, BOLD, TEAL, keep=45)
            for credit in self.report.credits:
                self.paragraph(credit, 9, REGULAR, MUTED)
        self.footer()


def render_pdf(report: Report) -> bytes:
    for name in (REGULAR, BOLD):
        if name not in getRegisteredFontNames():
            path = Path(__file__).with_name("fonts") / f"{name}.ttf"
            registerFont(TTFont(name, str(path)))
    output = BytesIO()
    pdf = Canvas(
        output, pagesize=A4, invariant=1, pageCompression=1, lang="pl-PL", initialFontName=REGULAR
    )
    pdf.setAuthor("MeteoLens")
    pdf.setTitle(f"MeteoLens / {TITLES[report.kind]} / {report.title}")
    pdf.setSubject(" ".join([SOURCE, PROCESSED, ALERTING_DISCLAIMER, *report.credits]))
    pdf.setKeywords(f"IMGW-PIB, MeteoLens, {report.kind}, {stamp(report.generated_at)} UTC")
    pdf.setCreator("MeteoLens / alpha")
    pdf.setDateFormatter(lambda *_: report.generated_at.astimezone(UTC).strftime("D:%Y%m%d%H%M%SZ"))
    Layout(pdf, report).draw()
    pdf.save()
    if output.tell() > MAX_PDF_BYTES:
        raise ReportError("report_limit")
    return output.getvalue()
