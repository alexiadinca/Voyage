from pydantic import ConfigDict, Field

from app.schemas.common import APIModel


class PlaceTag(APIModel):
    """One kind of place a traveler can say they enjoy."""

    id: str = Field(description="Stable tag identifier.")
    label: str = Field(description="User-facing tag name.")
    hint: str = Field(description="One-line explanation of the tag.")


class PlaceTagGroup(APIModel):
    """Ordered group of place tags."""

    id: str
    label: str
    tags: list[PlaceTag]


class PlaceTagLimits(APIModel):
    """Selection limits. An empty selection is always allowed."""

    max_per_group: int = Field(ge=1)
    max_total: int = Field(ge=1)
    min_total: int = Field(ge=1, description="Smallest non-empty selection.")


class PlaceTagsResponse(APIModel):
    """Tag set and current selection returned by GET and PUT /api/v1/profile/place-tags."""

    version: int = Field(ge=1)
    limits: PlaceTagLimits
    groups: list[PlaceTagGroup]
    selected: list[str] = Field(description="Tag ids the user currently has selected.")
    onboarding_completed: bool = Field(description="Whether the user may save a selection.")


class PlaceTagsUpdateRequest(APIModel):
    """Payload accepted by PUT /api/v1/profile/place-tags. Replaces the whole selection."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    version: int = Field(ge=1, description="Tag set version the selection was made from.")
    tags: list[str] = Field(max_length=100, description="Complete list of selected tag ids.")
