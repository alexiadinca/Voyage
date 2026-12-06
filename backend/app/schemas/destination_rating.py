from typing import Literal, Self
from uuid import UUID

from pydantic import ConfigDict, Field, model_validator

from app.schemas.common import APIModel

DestinationAnswer = Literal["visited", "want_to_go", "not_for_me", "no_opinion"]
TravelSeason = Literal["spring", "summer", "autumn", "winter"]

MAX_TOP_DESTINATIONS = 5


class DestinationRatingUpdateRequest(APIModel):
    """Payload accepted by PUT /api/v1/profile/destination-ratings/{destination_id}."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    answer: DestinationAnswer
    stars: int | None = Field(
        default=None,
        ge=1,
        le=5,
        strict=True,
        description="Required when the answer is visited and cleared for any other answer.",
    )
    season: TravelSeason | None = Field(
        default=None,
        description="Optional when the answer is visited and cleared for any other answer.",
    )

    @model_validator(mode="after")
    def _apply_visit_rules(self) -> Self:
        if self.answer == "visited":
            if self.stars is None:
                raise ValueError("A visited destination needs a rating of 1 to 5 stars.")
        else:
            self.stars = None
            self.season = None
        return self


class TopDestinationsUpdateRequest(APIModel):
    """Payload accepted by PUT /api/v1/profile/destination-ratings/top."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    destination_ids: list[UUID] = Field(
        max_length=MAX_TOP_DESTINATIONS,
        description="Zero to five distinct destinations, favorite first.",
    )

    @model_validator(mode="after")
    def _require_distinct_destinations(self) -> Self:
        if len(set(self.destination_ids)) != len(self.destination_ids):
            raise ValueError("Each destination can appear only once in the top list.")
        return self


PICKS_PER_LIST = 5


class DestinationPicksRequest(APIModel):
    """Payload accepted by PUT /api/v1/profile/destination-picks (VOY-143)."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    top: list[UUID] = Field(
        min_length=PICKS_PER_LIST,
        max_length=PICKS_PER_LIST,
        description="Five favorite destinations, favorite first.",
    )
    liked: list[UUID] = Field(
        min_length=PICKS_PER_LIST,
        max_length=PICKS_PER_LIST,
        description="Five more destinations the traveler would enjoy, in no order.",
    )
    least: list[UUID] = Field(
        min_length=PICKS_PER_LIST,
        max_length=PICKS_PER_LIST,
        description="Five destinations that appeal to the traveler least, in no order.",
    )

    @model_validator(mode="after")
    def _require_distinct_destinations(self) -> Self:
        picks = [*self.top, *self.liked, *self.least]
        if len(set(picks)) != len(picks):
            raise ValueError("Each destination can appear only once across the three lists.")
        return self


class DestinationPicksResponse(APIModel):
    """The traveler's three lists of destination picks."""

    completed: bool = Field(description="Whether the picks have been saved at least once.")
    top: list[UUID] = Field(description="Favorite destinations, favorite first.")
    liked: list[UUID] = Field(description="Other destinations the traveler would enjoy.")
    least: list[UUID] = Field(description="Destinations that appeal to the traveler least.")


class DestinationRating(APIModel):
    """Current answer for one destination."""

    destination_id: UUID
    answer: DestinationAnswer
    stars: int | None = Field(default=None, ge=1, le=5)
    season: TravelSeason | None = None
    top_rank: int | None = Field(default=None, ge=1, le=MAX_TOP_DESTINATIONS)


class DestinationRatingsResponse(APIModel):
    """Every current rating of the authenticated traveler."""

    ratings: list[DestinationRating]
    top_destination_ids: list[UUID] = Field(
        description="Top destinations in rank order, favorite first.",
    )
