from typing import Any, Literal

from pydantic import Field

from app.schemas.common import APIModel

POICategory = Literal[
    "museum",
    "landmark",
    "park",
    "restaurant",
    "cafe",
    "nature",
    "adventure",
    "entertainment",
    "nightlife",
    "other",
]

VALID_POI_CATEGORIES: tuple[str, ...] = (
    "museum",
    "landmark",
    "park",
    "restaurant",
    "cafe",
    "nature",
    "adventure",
    "entertainment",
    "nightlife",
    "other",
)

AdmissionFeeStatus = Literal["free", "known_amount", "paid_unknown_amount", "unknown"]
IndoorOutdoor = Literal["indoor", "outdoor", "mixed", "unknown"]
VerificationStatus = Literal["unverified", "auto_validated", "manually_verified"]
OSMType = Literal["node", "way", "relation"]

DEFAULT_OSM_ATTRIBUTION = "Data © OpenStreetMap contributors (ODbL)"


class POIItem(APIModel):
    """Stored point-of-interest record served for destination exploration and mapping."""

    id: str = Field(description="Internal unique POI identifier.")
    destination_slug: str = Field(description="Confirmed destination slug.")
    osm_type: OSMType = Field(description="OpenStreetMap element type.")
    osm_id: int = Field(description="OpenStreetMap numeric element identifier.")
    name: str = Field(description="Display name of the point of interest.")
    category: POICategory = Field(description="Primary Voyage POI category.")
    interest_tags: list[str] = Field(
        default_factory=list,
        description="Secondary interest and attribute tags.",
    )
    latitude: float = Field(description="WGS84 latitude.")
    longitude: float = Field(description="WGS84 longitude.")
    description: str | None = Field(default=None, description="Optional place description.")
    admission_cost_eur: float | None = Field(
        default=None,
        description="Admission cost in EUR when known; null when unavailable or unconfirmed.",
    )
    admission_fee_status: AdmissionFeeStatus = Field(
        default="unknown",
        description="Whether admission is free, known amount, paid unknown, or unknown.",
    )
    opening_hours: str | None = Field(
        default=None,
        description="OSM opening_hours string when known; null when unavailable.",
    )
    website: str | None = Field(
        default=None,
        description="External informational website URL, when available.",
    )
    visit_duration_minutes: int = Field(
        gt=0,
        description="Expected visit duration in minutes.",
    )
    indoor_outdoor: IndoorOutdoor = Field(
        default="unknown",
        description="Indoor/outdoor classification.",
    )
    source: str = Field(description="Data import source identifier.")
    source_attribution: str = Field(description="Required data attribution notice.")
    verification_status: VerificationStatus = Field(
        default="auto_validated",
        description="Data validation status.",
    )
    curated_estimates: dict[str, Any] = Field(
        default_factory=dict,
        description="Curated application estimates kept separate from imported OSM facts.",
    )


class DestinationPOIsResponse(APIModel):
    """Paginated stored POIs and coverage metadata for a destination."""

    destination_slug: str = Field(description="Normalized destination slug.")
    items: list[POIItem] = Field(description="Matching POI items for the current page.")
    total: int = Field(ge=0, description="Total matching POIs for the applied filters.")
    limit: int = Field(ge=1, description="Maximum number of items requested.")
    offset: int = Field(ge=0, description="Zero-based pagination offset.")
    available_categories: dict[str, int] = Field(
        default_factory=dict,
        description="Total stored POI counts per category for this destination.",
    )
    eligible_for_full_planning: bool = Field(
        default=False,
        description="Whether the destination meets minimum POI coverage for full planning.",
    )
    source_attribution: str = Field(
        default=DEFAULT_OSM_ATTRIBUTION,
        description="Attribution string for the returned catalog data.",
    )
