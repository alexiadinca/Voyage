"""Branded PDF export of a saved trip itinerary (VOY-40 / FR-21).

The PDF is rendered from the persisted ``SavedTripDetailResponse`` only, so an export always
matches what the traveler last saved: destination, dates, ordered visits with their local
times, and the saved cost summary. Colors and fonts follow the frontend design tokens in
``frontend/src/app/globals.css`` (ivory, lagoon, ink, sky and the warm "sunrise" accents,
DM Sans and DM Serif Text).
"""

from __future__ import annotations

import io
import math
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from threading import Lock
from xml.sax.saxutils import escape

from reportlab.lib.colors import Color, HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    CondPageBreak,
    Flowable,
    Frame,
    KeepTogether,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from app.schemas.trip_save import SavedItineraryItemResponse, SavedTripDetailResponse

# --------------------------------------------------------------------------- design tokens
IVORY = HexColor("#faf5e9")
SKY = HexColor("#acd9ef")
LAGOON = HexColor("#174f59")
INK = HexColor("#163644")
AQUA = HexColor("#a5ddd6")
SUN = HexColor("#f6d98d")
SAGE = HexColor("#caddbb")
APRICOT = HexColor("#f5c5a3")
BLUSH = HexColor("#efcbd2")


def _mix(a: Color, b: Color, amount: float) -> Color:
    """Blend ``amount`` of ``b`` into ``a`` (an opaque stand-in for CSS opacity modifiers)."""
    return Color(
        a.red + (b.red - a.red) * amount,
        a.green + (b.green - a.green) * amount,
        a.blue + (b.blue - a.blue) * amount,
    )


CARD = _mix(IVORY, Color(1, 1, 1), 0.6)
BORDER = _mix(IVORY, INK, 0.12)
HAIRLINE = _mix(IVORY, INK, 0.08)
MUTED = _mix(IVORY, INK, 0.72)
SOFT = _mix(IVORY, INK, 0.55)
IVORY_SOFT = _mix(LAGOON, IVORY, 0.78)

# Mirrors POI_CATEGORIES in frontend/src/features/destinations/poi-categories.ts.
CATEGORY_STYLES: dict[str, tuple[str, Color]] = {
    "landmark": ("Landmark", LAGOON),
    "museum": ("Museum", SKY),
    "park": ("Park", SAGE),
    "nature": ("Nature", SAGE),
    "adventure": ("Adventure", AQUA),
    "entertainment": ("Entertainment", AQUA),
    "restaurant": ("Restaurant", APRICOT),
    "cafe": ("Café", SUN),
    "nightlife": ("Nightlife", BLUSH),
    "other": ("Other", LAGOON),
}

# Each day gets its own accent: deep enough to read on ivory, still from the brand palette.
DAY_COLORS: tuple[Color, ...] = (
    LAGOON,
    HexColor("#c4724a"),  # deep apricot
    HexColor("#3b7ea1"),  # deep sky
    HexColor("#b25d76"),  # deep blush
    HexColor("#5b8749"),  # deep sage
    HexColor("#b08a2a"),  # deep sun
    HexColor("#348c83"),  # deep aqua
)

SLOT_LABELS: tuple[tuple[str, str, Color], ...] = (
    ("morning", "Morning", SUN),
    ("afternoon", "Afternoon", APRICOT),
    ("evening", "Evening", BLUSH),
)

SETTING_LABELS = {"indoor": "Indoor", "outdoor": "Outdoor", "mixed": "Indoor & outdoor"}

TRAVEL_GROUP_LABELS = {"solo": "Solo", "couple": "Couple", "family": "Family", "friends": "Friends"}

MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

# --------------------------------------------------------------------------- fonts
FONT_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"
SANS = "VoyageSans"
SANS_MEDIUM = "VoyageSans-Medium"
SANS_BOLD = "VoyageSans-Bold"
SERIF = "VoyageSerif"

_font_lock = Lock()
_fonts_registered = False


def _register_fonts() -> None:
    """Register the bundled DM Sans / DM Serif Text faces with ReportLab once per process."""
    global _fonts_registered
    with _font_lock:
        if _fonts_registered:
            return
        pdfmetrics.registerFont(TTFont(SANS, FONT_DIR / "DMSans-Regular.ttf"))
        pdfmetrics.registerFont(TTFont(SANS_MEDIUM, FONT_DIR / "DMSans-Medium.ttf"))
        pdfmetrics.registerFont(TTFont(SANS_BOLD, FONT_DIR / "DMSans-Bold.ttf"))
        pdfmetrics.registerFont(TTFont(SERIF, FONT_DIR / "DMSerifText-Regular.ttf"))
        pdfmetrics.registerFontFamily(
            SANS, normal=SANS, bold=SANS_BOLD, italic=SANS, boldItalic=SANS_BOLD
        )
        _fonts_registered = True


@lru_cache(maxsize=1)
def _supported_codepoints() -> frozenset[int]:
    """Code points every bundled face can draw (DM Serif Text has the smaller set)."""
    _register_fonts()
    sans = set(pdfmetrics.getFont(SANS).face.charToGlyph)
    serif = set(pdfmetrics.getFont(SERIF).face.charToGlyph)
    return frozenset(sans & serif)


def printable(value: str | None, fallback: str = "") -> str:
    """Drop characters the bundled fonts cannot draw (e.g. CJK or Arabic) instead of boxes.

    POI names occasionally carry a native-script name next to the Latin one; the Latin part is
    kept. A name with no drawable characters falls back to ``fallback``.
    """
    if not value:
        return fallback
    supported = _supported_codepoints()
    text = unicodedata.normalize("NFC", value)
    kept = "".join(ch for ch in text if ord(ch) in supported or ch.isspace())
    kept = re.sub(r"\s+", " ", kept).strip(" -–—·,/()[]")
    return kept or fallback


# --------------------------------------------------------------------------- formatting
def format_money(value: Decimal | float | int | None) -> str:
    """Whole euros with thousands separators, like the frontend's en-GB formatter: €1,234."""
    if value is None:
        return "—"
    amount = float(value)
    sign = "-" if amount < 0 else ""
    return f"{sign}€{abs(amount):,.0f}"


def format_long_date(day: date) -> str:
    return f"{WEEKDAYS[day.weekday()]}, {day.day} {MONTHS[day.month - 1]}"


def format_short_date(day: date) -> str:
    return f"{WEEKDAYS[day.weekday()][:3]} {day.day} {MONTHS[day.month - 1][:3]}"


def format_date_range(start: date, end: date) -> str:
    """'1 – 3 July 2026', '28 June – 3 July 2026' or '30 December 2026 – 2 January 2027'."""
    if start == end:
        return f"{start.day} {MONTHS[start.month - 1]} {start.year}"
    if start.year != end.year:
        return (
            f"{start.day} {MONTHS[start.month - 1]} {start.year} – "
            f"{end.day} {MONTHS[end.month - 1]} {end.year}"
        )
    if start.month != end.month:
        start_label = f"{start.day} {MONTHS[start.month - 1]}"
        return f"{start_label} – {end.day} {MONTHS[end.month - 1]} {end.year}"
    return f"{start.day} – {end.day} {MONTHS[end.month - 1]} {end.year}"


def format_duration(minutes: int) -> str:
    hours, mins = divmod(max(0, minutes), 60)
    if hours == 0:
        return f"{mins} min"
    return f"{hours}h" if mins == 0 else f"{hours}h {mins}m"


def clock(value) -> str:
    """'09:30' from a ``datetime.time``."""
    return value.strftime("%H:%M")


def _plural(count: int, singular: str, plural: str | None = None) -> str:
    return f"{count} {singular if count == 1 else (plural or singular + 's')}"


def admission_label(item: SavedItineraryItemResponse) -> str:
    if item.admission_cost_eur is not None:
        if item.admission_cost_eur == 0:
            return "Free entry"
        return f"Entry about {format_money(item.admission_cost_eur)}"
    if item.admission_fee_status == "free":
        return "Free entry"
    return "Entry price unknown"


def opening_hours_alert(item: SavedItineraryItemResponse) -> str | None:
    """Same wording as the trip page (frontend TripView ``openingHoursAlert``)."""
    if item.opening_hours_warning:
        return item.opening_hours_warning
    if item.opening_hours_status == "unknown":
        return "Opening hours are not known. Check before you go."
    if item.opening_hours_status == "unverified":
        return "Opening hours could not be verified. Check before you go."
    return None


def cost_exclusions(exclusions: Sequence[str]) -> list[str]:
    """Same rule as the trip page: flights are always listed as not included."""
    if not exclusions:
        return ["Flights and intercity transportation"]
    if any(re.search("flight", item, re.IGNORECASE) for item in exclusions):
        return list(exclusions)
    return ["Flights", *exclusions]


def itinerary_pdf_filename(detail: SavedTripDetailResponse) -> str:
    """ASCII-only download name, e.g. ``voyage-paris-2026-07-01.pdf``."""
    base = detail.destination.slug if detail.destination else "trip"
    slug = re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-") or "trip"
    return f"voyage-{slug}-{detail.start_date.isoformat()}.pdf"


# --------------------------------------------------------------------------- day grouping
@dataclass(frozen=True)
class DayPlan:
    number: int
    day: date
    items: list[SavedItineraryItemResponse]

    @property
    def color(self) -> Color:
        return DAY_COLORS[(self.number - 1) % len(DAY_COLORS)]

    @property
    def planned_minutes(self) -> int:
        return sum(item.duration_minutes for item in self.items)


def group_days(detail: SavedTripDetailResponse) -> list[DayPlan]:
    """Every trip date in order (free days included), each with its stops in saved order."""
    by_day: dict[date, list[SavedItineraryItemResponse]] = {}
    for item in detail.itinerary_items:
        by_day.setdefault(item.scheduled_date, []).append(item)

    days: list[date] = []
    current = detail.start_date
    while current <= detail.end_date:
        days.append(current)
        current += timedelta(days=1)
    # Defensive: a stop dated outside the trip window is still exported, never dropped.
    days.extend(sorted(d for d in by_day if d not in set(days)))

    return [
        DayPlan(
            number=index + 1,
            day=day,
            items=sorted(by_day.get(day, []), key=lambda i: (i.start_time, i.position)),
        )
        for index, day in enumerate(days)
    ]


# --------------------------------------------------------------------------- styles
def _styles() -> dict[str, ParagraphStyle]:
    base = ParagraphStyle("base", fontName=SANS, fontSize=9.5, leading=13.5, textColor=INK)
    return {
        "body": base,
        "muted": ParagraphStyle("muted", parent=base, textColor=MUTED, fontSize=8.8, leading=12),
        "small": ParagraphStyle("small", parent=base, textColor=MUTED, fontSize=8, leading=11),
        "eyebrow": ParagraphStyle(
            "eyebrow",
            parent=base,
            fontName=SANS_BOLD,
            fontSize=8,
            leading=10,
            textColor=LAGOON,
            spaceAfter=3,
        ),
        "h2": ParagraphStyle(
            "h2",
            parent=base,
            fontName=SERIF,
            fontSize=20,
            leading=24,
            spaceAfter=2,
        ),
        "day_title": ParagraphStyle(
            "day_title",
            parent=base,
            fontName=SERIF,
            fontSize=17,
            leading=20,
        ),
        "stop_name": ParagraphStyle(
            "stop_name",
            parent=base,
            fontName=SANS_BOLD,
            fontSize=11,
            leading=14,
        ),
        "stat_value": ParagraphStyle(
            "stat_value",
            parent=base,
            fontName=SERIF,
            fontSize=19,
            leading=22,
        ),
        "stat_label": ParagraphStyle(
            "stat_label",
            parent=base,
            fontName=SANS_MEDIUM,
            fontSize=7.8,
            leading=10,
            textColor=MUTED,
        ),
        "glance_day": ParagraphStyle(
            "glance_day",
            parent=base,
            fontName=SANS_BOLD,
            fontSize=9,
            leading=12,
        ),
        "warning": ParagraphStyle(
            "warning",
            parent=base,
            fontSize=8.3,
            leading=11,
            textColor=INK,
        ),
    }


def _p(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(text, style)


def _e(text: str | None, fallback: str = "") -> str:
    """Printable and markup-escaped text for a Paragraph."""
    return escape(printable(text, fallback))


# --------------------------------------------------------------------------- flowables
class ChipRow(Flowable):
    """Rounded pills (category, duration, entry price…) that wrap onto extra lines."""

    HEIGHT = 14.5
    GAP = 4
    PAD_X = 6.5
    FONT_SIZE = 7.6

    def __init__(self, chips: Sequence[tuple[str, Color, Color]]):
        super().__init__()
        self.chips = list(chips)
        self._layout: list[tuple[float, float, float, str, Color, Color]] = []

    def wrap(self, available_width, available_height):
        x, y_line = 0.0, 0
        self._layout = []
        for text, bg, fg in self.chips:
            width = pdfmetrics.stringWidth(text, SANS_MEDIUM, self.FONT_SIZE) + 2 * self.PAD_X
            if x > 0 and x + width > available_width:
                x, y_line = 0.0, y_line + 1
            self._layout.append((x, y_line, width, text, bg, fg))
            x += width + self.GAP
        lines = (self._layout[-1][1] + 1) if self._layout else 0
        self.height = lines * self.HEIGHT + max(0, lines - 1) * self.GAP
        self.width = available_width
        return self.width, self.height

    def draw(self):
        canvas = self.canv
        for x, line, width, text, bg, fg in self._layout:
            y = self.height - (line + 1) * self.HEIGHT - line * self.GAP
            canvas.setFillColor(bg)
            canvas.roundRect(x, y, width, self.HEIGHT, self.HEIGHT / 2, stroke=0, fill=1)
            canvas.setFillColor(fg)
            canvas.setFont(SANS_MEDIUM, self.FONT_SIZE)
            canvas.drawString(x + self.PAD_X, y + 4.3, text)


class StopRow(Flowable):
    """One visit on the day timeline: local times, numbered marker on a rail, and a card."""

    TIME_WIDTH = 15 * mm
    RAIL_WIDTH = 10 * mm
    GAP_BELOW = 7

    def __init__(
        self,
        *,
        order: int,
        start: str,
        end: str,
        card: Table,
        accent: Color,
        last: bool,
    ):
        super().__init__()
        self.order = order
        self.start = start
        self.end = end
        self.card = card
        self.accent = accent
        self.last = last

    def wrap(self, available_width, available_height):
        card_width = available_width - self.TIME_WIDTH - self.RAIL_WIDTH
        _, card_height = self.card.wrap(card_width, available_height)
        self.card_height = card_height
        self.width = available_width
        self.height = card_height + self.GAP_BELOW
        return self.width, self.height

    def draw(self):
        canvas = self.canv
        top = self.height
        marker_y = top - 12
        rail_x = self.TIME_WIDTH + self.RAIL_WIDTH / 2

        canvas.setStrokeColor(_mix(IVORY, self.accent, 0.35))
        canvas.setLineWidth(1.4)
        canvas.line(rail_x, marker_y, rail_x, 0 if not self.last else marker_y)

        canvas.setFillColor(self.accent)
        canvas.circle(rail_x, marker_y, 8.2, stroke=0, fill=1)
        canvas.setFillColor(IVORY)
        canvas.setFont(SANS_BOLD, 8.5)
        canvas.drawCentredString(rail_x, marker_y - 3, str(self.order))

        canvas.setFillColor(INK)
        canvas.setFont(SANS_BOLD, 10.5)
        canvas.drawRightString(self.TIME_WIDTH - 2, top - 15, self.start)
        canvas.setFillColor(MUTED)
        canvas.setFont(SANS, 8.8)
        canvas.drawRightString(self.TIME_WIDTH - 2, top - 27, self.end)

        self.card.drawOn(canvas, self.TIME_WIDTH + self.RAIL_WIDTH, self.GAP_BELOW)


class RouteSketch(Flowable):
    """Stops plotted to scale by coordinates and joined per day: a quick sense of the route."""

    def __init__(self, days: Sequence[DayPlan], width: float, height: float):
        super().__init__()
        self.days = days
        self.width = width
        self.height = height

    def wrap(self, available_width, available_height):
        return self.width, self.height

    def _project(self):
        points = [(item.latitude, item.longitude) for day in self.days for item in day.items]
        if not points:
            return None
        mean_lat = sum(lat for lat, _ in points) / len(points)
        scale_x = math.cos(math.radians(mean_lat))
        xs = [lon * scale_x for _, lon in points]
        ys = [lat for lat, _ in points]
        min_x, max_x, min_y, max_y = min(xs), max(xs), min(ys), max(ys)
        span = max(max_x - min_x, max_y - min_y, 1e-4)
        pad = 16
        box_w, box_h = self.width - 2 * pad, self.height - 2 * pad - 10
        factor = min(box_w / span, box_h / span) if span else 1
        offset_x = pad + (box_w - (max_x - min_x) * factor) / 2
        offset_y = pad + (box_h - (max_y - min_y) * factor) / 2

        def project(lat: float, lon: float) -> tuple[float, float]:
            return (
                offset_x + (lon * scale_x - min_x) * factor,
                offset_y + (lat - min_y) * factor,
            )

        return project

    def draw(self):
        canvas = self.canv
        canvas.setFillColor(CARD)
        canvas.setStrokeColor(BORDER)
        canvas.setLineWidth(0.7)
        canvas.roundRect(0, 0, self.width, self.height, 12, stroke=1, fill=1)

        # Dotted "paper map" texture.
        canvas.setFillColor(HAIRLINE)
        step = 9
        for gx in range(1, int(self.width // step)):
            for gy in range(1, int(self.height // step)):
                canvas.circle(gx * step, gy * step, 0.45, stroke=0, fill=1)

        # North marker.
        nx, ny = self.width - 16, self.height - 20
        canvas.setFillColor(LAGOON)
        path = canvas.beginPath()
        path.moveTo(nx, ny + 8)
        path.lineTo(nx - 3.5, ny - 2)
        path.lineTo(nx + 3.5, ny - 2)
        path.close()
        canvas.drawPath(path, stroke=0, fill=1)
        canvas.setFont(SANS_BOLD, 6.5)
        canvas.drawCentredString(nx, ny - 10, "N")

        project = self._project()
        if project is None:
            return
        for day in self.days:
            coords = [project(item.latitude, item.longitude) for item in day.items]
            if len(coords) > 1:
                canvas.setStrokeColor(day.color)
                canvas.setLineWidth(1.3)
                canvas.setDash(2.5, 2.5)
                path = canvas.beginPath()
                path.moveTo(*coords[0])
                for point in coords[1:]:
                    path.lineTo(*point)
                canvas.drawPath(path, stroke=1, fill=0)
                canvas.setDash()
            for index, (x, y) in enumerate(coords):
                canvas.setFillColor(CARD)
                canvas.circle(x, y, 4.2 if index == 0 else 3.2, stroke=0, fill=1)
                canvas.setFillColor(day.color)
                canvas.circle(x, y, 3.2 if index == 0 else 2.3, stroke=0, fill=1)

        canvas.setFillColor(MUTED)
        canvas.setFont(SANS, 6.8)
        canvas.drawString(10, 8, "Stops sketched to scale from their coordinates. Not a map.")


class BudgetBar(Flowable):
    """Stacked bar of the saved cost breakdown, sized to its share of the estimate."""

    def __init__(self, segments: Sequence[tuple[float, Color]], width: float, height: float = 14):
        super().__init__()
        self.segments = [(value, color) for value, color in segments if value > 0]
        self.width = width
        self.height = height

    def wrap(self, available_width, available_height):
        return self.width, self.height

    def draw(self):
        canvas = self.canv
        radius = self.height / 2
        canvas.setFillColor(HAIRLINE)
        canvas.roundRect(0, 0, self.width, self.height, radius, stroke=0, fill=1)
        total = sum(value for value, _ in self.segments)
        if total <= 0:
            return
        clip = canvas.beginPath()
        clip.roundRect(0, 0, self.width, self.height, radius)
        canvas.saveState()
        canvas.clipPath(clip, stroke=0, fill=0)
        x = 0.0
        for value, color in self.segments:
            seg = self.width * value / total
            canvas.setFillColor(color)
            canvas.rect(x, 0, seg, self.height, stroke=0, fill=1)
            x += seg
        canvas.restoreState()


class Swatch(Flowable):
    def __init__(self, color: Color, size: float = 8):
        super().__init__()
        self.color = color
        self.width = self.height = size

    def draw(self):
        self.canv.setFillColor(self.color)
        self.canv.roundRect(0, 0, self.width, self.height, 2.5, stroke=0, fill=1)


# --------------------------------------------------------------------------- page chrome
PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN = 18 * mm
COVER_HEIGHT = 92 * mm


def _sunrise_stripe(canvas, x: float, y: float, width: float, height: float) -> None:
    """The brand's sunrise gradient: sky, blush, apricot, sun, aqua (see ``.sunrise-stripe``)."""
    canvas.saveState()
    clip = canvas.beginPath()
    clip.rect(x, y, width, height)
    canvas.clipPath(clip, stroke=0, fill=0)
    canvas.linearGradient(
        x,
        y,
        x + width,
        y,
        (SKY, BLUSH, APRICOT, SUN, AQUA),
        (0, 0.3, 0.55, 0.78, 1),
        extend=False,
    )
    canvas.restoreState()


@dataclass(frozen=True)
class CoverInfo:
    city: str
    country: str
    date_range: str
    footer_label: str
    generated_on: date


def _draw_page_background(canvas) -> None:
    canvas.setFillColor(IVORY)
    canvas.rect(0, 0, PAGE_WIDTH, PAGE_HEIGHT, stroke=0, fill=1)


def _draw_footer(canvas, doc, info: CoverInfo) -> None:
    _sunrise_stripe(canvas, 0, 0, PAGE_WIDTH, 4)
    canvas.setFont(SANS, 7.8)
    canvas.setFillColor(MUTED)
    canvas.drawString(MARGIN, 11 * mm, info.footer_label)
    canvas.drawRightString(PAGE_WIDTH - MARGIN, 11 * mm, f"Page {doc.page}")


def _draw_tracked(
    canvas, x: float, y: float, text: str, font: str, size: float, color: Color, tracking: float
) -> None:
    """Letter-spaced caps. Saved and restored so the spacing never leaks into later text."""
    canvas.saveState()
    canvas.setFillColor(color)
    text_object = canvas.beginText(x, y)
    text_object.setFont(font, size)
    text_object.setCharSpace(tracking)
    text_object.textOut(text)
    canvas.drawText(text_object)
    canvas.restoreState()


def _draw_wordmark(canvas, x: float, y: float, color: Color, size: float = 10) -> None:
    _draw_tracked(canvas, x, y, "VOYAGE", SANS_BOLD, size, color, size * 0.28)


def _draw_cover(canvas, doc, info: CoverInfo) -> None:
    canvas.saveState()
    _draw_page_background(canvas)
    band_bottom = PAGE_HEIGHT - COVER_HEIGHT

    canvas.setFillColor(LAGOON)
    canvas.rect(0, band_bottom, PAGE_WIDTH, COVER_HEIGHT, stroke=0, fill=1)

    # A sun rising over the horizon with a soft halo, as in the homepage hero intro.
    canvas.saveState()
    clip = canvas.beginPath()
    clip.rect(0, band_bottom, PAGE_WIDTH, COVER_HEIGHT)
    canvas.clipPath(clip, stroke=0, fill=0)
    sun_x, sun_y = PAGE_WIDTH - 46 * mm, band_bottom + 4 * mm
    for radius, amount in ((58 * mm, 0.10), (46 * mm, 0.17), (36 * mm, 0.27)):
        canvas.setFillColor(_mix(LAGOON, APRICOT, amount))
        canvas.circle(sun_x, sun_y, radius, stroke=0, fill=1)
    canvas.setFillColor(_mix(LAGOON, SUN, 0.55))
    canvas.circle(sun_x, sun_y, 27 * mm, stroke=0, fill=1)
    canvas.setFillColor(SUN)
    canvas.circle(sun_x, sun_y, 21 * mm, stroke=0, fill=1)
    canvas.restoreState()

    _sunrise_stripe(canvas, 0, band_bottom - 2.2 * mm, PAGE_WIDTH, 2.2 * mm)

    top = PAGE_HEIGHT - 16 * mm
    _draw_wordmark(canvas, MARGIN, top, IVORY, 10.5)
    canvas.setFont(SANS, 8)
    canvas.setFillColor(IVORY_SOFT)
    canvas.drawRightString(
        PAGE_WIDTH - MARGIN,
        top,
        f"Trip itinerary · Exported {info.generated_on.day} "
        f"{MONTHS[info.generated_on.month - 1][:3]} {info.generated_on.year}",
    )

    _draw_tracked(canvas, MARGIN, top - 22 * mm, "YOUR TRIP TO", SANS_BOLD, 9, SKY, 1.6)

    title_size = 46
    max_title_width = PAGE_WIDTH - 2 * MARGIN - 62 * mm
    while (
        title_size > 24 and pdfmetrics.stringWidth(info.city, SERIF, title_size) > max_title_width
    ):
        title_size -= 2
    canvas.setFillColor(IVORY)
    canvas.setFont(SERIF, title_size)
    canvas.drawString(MARGIN, top - 22 * mm - title_size - 4, info.city)

    subtitle_y = top - 22 * mm - title_size - 22
    canvas.setFont(SANS_MEDIUM, 11.5)
    canvas.setFillColor(IVORY)
    canvas.drawString(MARGIN, subtitle_y, info.date_range)
    if info.country:
        canvas.setFont(SANS, 10)
        canvas.setFillColor(IVORY_SOFT)
        canvas.drawString(MARGIN, subtitle_y - 15, info.country)

    _draw_footer(canvas, doc, info)
    canvas.restoreState()


def _draw_later_page(canvas, doc, info: CoverInfo) -> None:
    canvas.saveState()
    _draw_page_background(canvas)
    header_y = PAGE_HEIGHT - 13 * mm
    _draw_wordmark(canvas, MARGIN, header_y, LAGOON, 8.5)
    canvas.setFont(SANS_MEDIUM, 8.2)
    canvas.setFillColor(MUTED)
    canvas.drawRightString(PAGE_WIDTH - MARGIN, header_y, f"{info.city} · {info.date_range}")
    canvas.setStrokeColor(BORDER)
    canvas.setLineWidth(0.6)
    canvas.line(MARGIN, header_y - 5, PAGE_WIDTH - MARGIN, header_y - 5)
    _draw_footer(canvas, doc, info)
    canvas.restoreState()


# --------------------------------------------------------------------------- sections
def _card(content: list, *, padding: float = 10, background: Color = CARD) -> Table:
    table = Table([[content]], colWidths=["100%"])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), background),
                ("BOX", (0, 0), (-1, -1), 0.7, BORDER),
                ("ROUNDEDCORNERS", [10, 10, 10, 10]),
                ("LEFTPADDING", (0, 0), (-1, -1), padding + 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), padding + 2),
                ("TOPPADDING", (0, 0), (-1, -1), padding),
                ("BOTTOMPADDING", (0, 0), (-1, -1), padding),
            ]
        )
    )
    return table


def _stat_tiles(detail: SavedTripDetailResponse, days: list[DayPlan], styles, width: float):
    stops = len(detail.itinerary_items)
    travelers = detail.traveler_count
    group = TRAVEL_GROUP_LABELS.get(detail.travel_group or "")
    traveler_label = "Traveler" if travelers == 1 else "Travelers"
    if group:
        traveler_label += f" · {group}"
    estimate = detail.cost_estimate
    money_value = estimate.estimated_total_eur if estimate else detail.total_budget_eur
    money_label = "Estimated total" if estimate else "Group budget"

    tiles = [
        (str(len(days)), "Day" if len(days) == 1 else "Days", SKY),
        (str(stops), "Planned stop" if stops == 1 else "Planned stops", SUN),
        (str(travelers), traveler_label, APRICOT),
        (format_money(money_value), money_label, AQUA),
    ]
    gap = 6
    tile_width = (width - gap * (len(tiles) - 1)) / len(tiles)
    cells = []
    for value, label, accent in tiles:
        tile = Table(
            [[_p(escape(value), styles["stat_value"])], [_p(escape(label), styles["stat_label"])]],
            colWidths=[tile_width],
        )
        tile.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), CARD),
                    ("BOX", (0, 0), (-1, -1), 0.7, BORDER),
                    ("LINEABOVE", (0, 0), (-1, 0), 3, accent),
                    ("ROUNDEDCORNERS", [8, 8, 8, 8]),
                    ("LEFTPADDING", (0, 0), (-1, -1), 10),
                    ("TOPPADDING", (0, 0), (-1, 0), 10),
                    ("BOTTOMPADDING", (0, -1), (-1, -1), 9),
                    ("TOPPADDING", (0, 1), (-1, 1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, 0), 1),
                ]
            )
        )
        cells.append(tile)
    row: list = []
    widths: list[float] = []
    for index, tile in enumerate(cells):
        if index:
            row.append("")
            widths.append(gap)
        row.append(tile)
        widths.append(tile_width)
    outer = Table([row], colWidths=widths)
    outer.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return outer


def _at_a_glance(days: list[DayPlan], styles, width: float) -> list:
    sketch_width = 72 * mm
    list_width = width - sketch_width - 8 * mm
    rows = []
    for day in days:
        if day.items:
            names = [printable(item.name, "Stop") for item in day.items]
            preview = ", ".join(names[:3]) + ("…" if len(names) > 3 else "")
            detail_text = f"{_plural(len(day.items), 'stop')} · {escape(preview)}"
        else:
            detail_text = "Free day"
        rows.append(
            [
                Swatch(day.color, 9),
                [
                    _p(f"Day {day.number} · {format_short_date(day.day)}", styles["glance_day"]),
                    _p(detail_text, styles["muted"]),
                ],
            ]
        )
    day_list = Table(rows, colWidths=[16, list_width - 16])
    day_list.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (0, -1), 3.5),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("LINEBELOW", (0, 0), (-1, -2), 0.5, HAIRLINE),
                ("TOPPADDING", (0, 1), (-1, -1), 6),
            ]
        )
    )
    sketch_height = max(70 * mm, min(96 * mm, len(days) * 12 * mm))
    layout = Table(
        [[RouteSketch(days, sketch_width, sketch_height), "", day_list]],
        colWidths=[sketch_width, 8 * mm, list_width],
    )
    layout.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    return [
        _p("AT A GLANCE", styles["eyebrow"]),
        _p("Your route, day by day", styles["h2"]),
        Spacer(1, 8),
        layout,
    ]


def _budget_section(detail: SavedTripDetailResponse, days: list[DayPlan], styles, width: float):
    estimate = detail.cost_estimate
    if estimate is None:
        return []
    breakdown = estimate.cost_breakdown
    nights = max(0, len(days) - 1)
    travelers = detail.traveler_count
    total = estimate.estimated_total_eur
    remaining = estimate.remaining_budget_eur

    parts = [
        (f"Accommodation ({_plural(nights, 'night')})", breakdown.accommodation_eur, SKY),
        ("Food", breakdown.food_eur, APRICOT),
        ("Local transport", breakdown.local_transport_eur, AQUA),
        ("Attractions & admissions", breakdown.attractions_eur, SUN),
    ]
    subtotal = sum(float(value) for _, value, _ in parts) or 1.0

    summary_cells = []
    per_person = (
        f"About {format_money(float(total) / travelers)} per person" if travelers > 1 else ""
    )
    summary_items = [
        ("Estimated total", format_money(total), per_person, CARD),
        ("Group budget", format_money(estimate.user_budget_eur), "", CARD),
        (
            "Remaining budget" if remaining >= 0 else "Over budget",
            format_money(abs(remaining)),
            "",
            _mix(IVORY, SAGE if remaining >= 0 else BLUSH, 0.75),
        ),
    ]
    gap = 6
    cell_width = (width - 2 * gap) / 3
    for label, value, note, background in summary_items:
        content = [_p(escape(label), styles["stat_label"]), _p(escape(value), styles["stat_value"])]
        if note:
            content.append(_p(escape(note), styles["small"]))
        cell = Table([[content]], colWidths=[cell_width])
        cell.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), background),
                    ("BOX", (0, 0), (-1, -1), 0.7, BORDER),
                    ("ROUNDEDCORNERS", [8, 8, 8, 8]),
                    ("LEFTPADDING", (0, 0), (-1, -1), 10),
                    ("TOPPADDING", (0, 0), (-1, -1), 9),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
                ]
            )
        )
        summary_cells.append(cell)
    summary = Table(
        [[summary_cells[0], "", summary_cells[1], "", summary_cells[2]]],
        colWidths=[cell_width, gap, cell_width, gap, cell_width],
    )
    summary.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )

    legend_rows = []
    for label, value, color in parts:
        share = round(100 * float(value) / subtotal)
        legend_rows.append(
            [
                Swatch(color, 8),
                _p(escape(label), styles["body"]),
                _p(f"<b>{escape(format_money(value))}</b>", styles["body"]),
                _p(f"{share}%", styles["muted"]),
            ]
        )
    legend = Table(legend_rows, colWidths=[14, width - 14 - 70 - 40, 70, 40])
    legend.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
                ("LINEBELOW", (0, 0), (-1, -2), 0.5, HAIRLINE),
            ]
        )
    )

    notes = []
    if breakdown.unknown_admission_count > 0:
        count = breakdown.unknown_admission_count
        notes.append(
            f"{count} scheduled {'visit has' if count == 1 else 'visits have'} unknown admission "
            f"prices and {'is' if count == 1 else 'are'} excluded from the attractions subtotal."
        )
    notes.extend(estimate.warnings)

    meta = f"{_plural(travelers, 'traveler')} · {_plural(len(days), 'day')}, " + _plural(
        nights, "night"
    )
    if estimate.is_indicative:
        meta += " · Indicative estimate"

    flowables: list = [
        _p("BUDGET", styles["eyebrow"]),
        _p("Estimated group cost", styles["h2"]),
        _p(escape(meta), styles["muted"]),
        Spacer(1, 10),
        summary,
        Spacer(1, 14),
        BudgetBar([(float(value), color) for _, value, color in parts], width),
        Spacer(1, 8),
        legend,
    ]
    for note in notes:
        flowables += [Spacer(1, 8), _warning_box(escape(printable(note)), styles)]
    flowables += [
        Spacer(1, 8),
        _p(
            "Not included: " + escape(", ".join(cost_exclusions(estimate.exclusions))) + ".",
            styles["small"],
        ),
    ]
    return [KeepTogether(flowables)]


def _warning_box(text: str, styles) -> Table:
    box = Table([[_p(text, styles["warning"])]], colWidths=["100%"])
    box.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), _mix(IVORY, APRICOT, 0.45)),
                ("LINEBEFORE", (0, 0), (0, -1), 2.5, _mix(APRICOT, INK, 0.25)),
                ("ROUNDEDCORNERS", [6, 6, 6, 6]),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return box


def _stop_card(item: SavedItineraryItemResponse, styles) -> Table:
    label, category_color = CATEGORY_STYLES.get(item.category, (item.category.title(), LAGOON))
    category_fg = IVORY if category_color in (LAGOON,) else INK
    neutral = _mix(IVORY, INK, 0.07)
    chips = [
        (printable(label, "Place"), category_color, category_fg),
        (format_duration(item.duration_minutes), neutral, INK),
        (admission_label(item), neutral, INK),
    ]
    setting = SETTING_LABELS.get(item.indoor_outdoor)
    if setting:
        chips.append((setting, neutral, INK))

    content: list = [
        _p(_e(item.name, printable(label, "Stop")), styles["stop_name"]),
        Spacer(1, 4),
        ChipRow(chips),
    ]
    if item.opening_hours:
        content += [
            Spacer(1, 5),
            _p(f"<b>Opening hours</b> · {_e(item.opening_hours)}", styles["muted"]),
        ]
    alert = opening_hours_alert(item)
    if alert:
        content += [Spacer(1, 5), _warning_box(f"<b>Check hours</b> · {_e(alert)}", styles)]
    if item.notes:
        content += [Spacer(1, 5), _p(f"<b>Note</b> · {_e(item.notes)}", styles["body"])]
    if item.website:
        shown = re.sub(r"^https?://(www\.)?", "", item.website).rstrip("/")
        if len(shown) > 48:
            shown = shown[:47] + "…"
        content += [
            Spacer(1, 4),
            _p(
                f'<a href="{escape(item.website, {chr(34): "&quot;"})}" color="#174f59">'
                f"<u>{_e(shown)}</u></a>",
                styles["small"],
            ),
        ]
    return _card(content, padding=9)


def _day_section(day: DayPlan, styles, width: float) -> list:
    hours = format_duration(day.planned_minutes)
    meta = (
        f"{_plural(len(day.items), 'stop')} · {hours} of visits planned"
        if day.items
        else "Nothing planned"
    )
    pill = Table(
        [
            [
                _p(
                    f"<b>DAY {day.number}</b>",
                    ParagraphStyle(
                        "pill",
                        fontName=SANS_BOLD,
                        fontSize=8.5,
                        leading=10,
                        textColor=IVORY,
                        alignment=1,
                    ),
                )
            ]
        ],
        colWidths=[17 * mm],
    )
    pill.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), day.color),
                ("ROUNDEDCORNERS", [9, 9, 9, 9]),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    header = Table(
        [
            [
                pill,
                _p(escape(format_long_date(day.day)), styles["day_title"]),
                _p(escape(meta), ParagraphStyle("meta_r", parent=styles["muted"], alignment=2)),
            ]
        ],
        colWidths=[17 * mm + 8, None, 62 * mm],
    )
    header.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("LEFTPADDING", (1, 0), (1, 0), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("LINEBELOW", (0, 0), (-1, 0), 1.4, day.color),
            ]
        )
    )

    block: list = [header, Spacer(1, 10)]
    if not day.items:
        block.append(
            _card(
                [
                    _p("<b>A free day</b>", styles["body"]),
                    _p(
                        "No stops are planned. Wander, rest, or add a stop to your trip in "
                        "Voyage and export again.",
                        styles["muted"],
                    ),
                ],
                background=_mix(IVORY, SKY, 0.18),
            )
        )
        block.append(Spacer(1, 16))
        return [KeepTogether(block)]

    order = 0
    opening: list = []
    rest: list = []
    for slot_id, slot_label, slot_color in SLOT_LABELS:
        slot_items = [item for item in day.items if item.time_slot == slot_id]
        if not slot_items:
            continue
        slot_heading = Table(
            [
                [
                    Swatch(slot_color, 7),
                    _p(
                        slot_label.upper(),
                        ParagraphStyle(
                            "slot",
                            fontName=SANS_BOLD,
                            fontSize=7.8,
                            leading=9,
                            textColor=MUTED,
                        ),
                    ),
                ]
            ],
            colWidths=[12, None],
        )
        slot_heading.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        rows: list = []
        for item in slot_items:
            order += 1
            rows.append(
                StopRow(
                    order=order,
                    start=clock(item.start_time),
                    end=clock(item.end_time),
                    card=_stop_card(item, styles),
                    accent=day.color,
                    last=order == len(day.items),
                )
            )
        if not opening:
            # Keep the day header with the first label and stop, so a day never starts at
            # the foot of a page. KeepTogether must not be nested: an inner one reports an
            # oversized height that would always push the whole day onto a new page.
            opening = [*block, slot_heading, rows[0]]
            rest.extend(rows[1:])
        else:
            # Keep each later time-slot label with its first stop.
            rest.append(KeepTogether([slot_heading, rows[0]]))
            rest.extend(rows[1:])

    return [KeepTogether(opening), *rest, Spacer(1, 14)]


# --------------------------------------------------------------------------- entry point
def render_itinerary_pdf(
    detail: SavedTripDetailResponse,
    *,
    generated_on: date | None = None,
) -> bytes:
    """Render the saved trip as a branded A4 PDF and return its bytes."""
    _register_fonts()
    styles = _styles()
    days = group_days(detail)

    destination = detail.destination
    city = printable(destination.city if destination else None, "Your trip")
    country = printable(destination.country if destination else None)
    date_range = format_date_range(detail.start_date, detail.end_date)
    info = CoverInfo(
        city=city,
        country=country,
        date_range=date_range,
        footer_label=f"Voyage · {city} itinerary",
        generated_on=generated_on or date.today(),
    )

    buffer = io.BytesIO()
    doc = BaseDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=24 * mm,
        bottomMargin=20 * mm,
        title=f"{city} itinerary · {date_range}",
        author="Voyage",
        subject="Trip itinerary exported from Voyage",
        creator="Voyage",
    )
    content_width = doc.width
    cover_frame = Frame(
        MARGIN,
        doc.bottomMargin,
        content_width,
        PAGE_HEIGHT - COVER_HEIGHT - 10 * mm - doc.bottomMargin,
        id="cover",
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )
    body_frame = Frame(
        MARGIN,
        doc.bottomMargin,
        content_width,
        doc.height,
        id="body",
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )
    doc.addPageTemplates(
        [
            PageTemplate(
                id="Cover",
                frames=[cover_frame],
                onPage=lambda c, d: _draw_cover(c, d, info),
                autoNextPageTemplate="Body",
            ),
            PageTemplate(
                id="Body",
                frames=[body_frame],
                onPage=lambda c, d: _draw_later_page(c, d, info),
            ),
        ]
    )

    timezone = destination.timezone if destination else None
    tz_note = (
        f"All times are local to {city}"
        + (f" ({escape(timezone)})" if timezone else "")
        + ". Opening hours and prices can change, so check before you go."
    )

    story: list = [
        _stat_tiles(detail, days, styles, content_width),
        Spacer(1, 18),
        *_at_a_glance(days, styles, content_width),
        CondPageBreak(90 * mm),
        Spacer(1, 22),
        _p("DAY BY DAY", styles["eyebrow"]),
        _p("Your itinerary", styles["h2"]),
        _p(tz_note, styles["muted"]),
        Spacer(1, 14),
    ]
    for day in days:
        story.extend(_day_section(day, styles, content_width))

    story += [
        CondPageBreak(60 * mm),
        Spacer(1, 10),
        *_budget_section(detail, days, styles, content_width),
        Spacer(1, 18),
        _card(
            [
                _p(
                    "<b>Bon voyage!</b>",
                    ParagraphStyle(
                        "closing",
                        parent=styles["body"],
                        fontName=SERIF,
                        fontSize=15,
                        leading=19,
                    ),
                ),
                _p(
                    "This copy matches your trip as saved in Voyage. If you edit the trip, "
                    "download a new PDF from your dashboard.",
                    styles["muted"],
                ),
            ],
            background=_mix(IVORY, SKY, 0.25),
        ),
    ]

    doc.build(story)
    return buffer.getvalue()
