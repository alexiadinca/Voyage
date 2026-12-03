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
DEFAULT_GOOGLE_MAPS_ATTRIBUTION = "Food and nightlife listings via Google Maps"
COMBINED_POI_ATTRIBUTION = (
    "Data © OpenStreetMap contributors (ODbL); food and nightlife via Google Maps"
)


class POIItem(APIModel):
    """Stored point-of-interest record served for destination exploration and mapping."""

    id: str = Field(description="Internal unique POI identifier.")
    destination_slug: str = Field(description="Confirmed destination slug.")
    source_id: str | None = Field(
        default=None,
        description="Stable source-scoped place identifier.",
    )
    osm_type: OSMType | None = Field(
        default=None,
        description="OpenStreetMap element type when sourced from OpenStreetMap.",
    )
    osm_id: int | None = Field(
        default=None,
        description="OpenStreetMap numeric element identifier when sourced from OpenStreetMap.",
    )
    name: str = Field(description="Display name of the point of interest.")
    category: POICategory = Field(description="Primary Voyage POI category.")
    interest_tags: list[str] = Field(
        default_factory=list,
        description="Canonical place tags from place_tags_v1.json.",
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
    price_level: int | None = Field(
        default=None,
        ge=1,
        le=4,
        description="Relative price tier (1-4) when known; null when unavailable.",
    )
    rating: float | None = Field(
        default=None,
        ge=0.0,
        le=5.0,
        description="Source rating (0-5) when available.",
    )
    review_count: int | None = Field(
        default=None,
        ge=0,
        description="Source review count when available.",
    )
    popularity_score: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Within-destination percentile popularity score (0-1).",
    )
    is_hidden_gem: bool = Field(
        default=False,
        description="Whether the place is flagged as a hidden gem.",
    )
    wikidata_id: str | None = Field(
        default=None,
        description="Wikidata entity identifier when linked.",
    )
    wikipedia_url: str | None = Field(
        default=None,
        description="Wikipedia article URL when available.",
    )
    google_maps_url: str | None = Field(
        default=None,
        description="Google Maps listing URL when available.",
    )
    image_url: str | None = Field(
        default=None,
        description="Public URL of the stored place image, when available.",
    )
    image_attribution: str | None = Field(
        default=None,
        description="Author and licence or source credit for the stored image.",
    )
    source: str = Field(description="Data import source identifier.")
    source_attribution: str = Field(description="Required data attribution notice.")
    verification_status: VerificationStatus = Field(
        default="auto_validated",
        description="Data validation status.",
    )
    curated_estimates: dict[str, Any] = Field(
        default_factory=dict,
        description="Curated application estimates kept separate from imported facts.",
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
