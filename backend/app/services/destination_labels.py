"""Training label calculation for destination ratings (VOY-135, label version 1)."""

from dataclasses import dataclass
from typing import Literal

DestinationAnswer = Literal["visited", "want_to_go", "not_for_me", "no_opinion"]
TravelSeason = Literal["spring", "summer", "autumn", "winter"]
LabelSource = Literal["top5", "visit", "wish"]

LABEL_VERSION = 1

_TOP_RANK_LABELS: dict[int, int] = {1: 100, 2: 96, 3: 92, 4: 88, 5: 84}
_VISIT_STAR_LABELS: dict[int, int] = {1: 10, 2: 30, 3: 50, 4: 70, 5: 85}
_WISH_LABELS: dict[str, int] = {"want_to_go": 65, "not_for_me": 15}

_FULL_WEIGHT = 1.0
_WISH_WEIGHT = 0.5

SEASON_MONTHS: dict[str, tuple[int, int, int]] = {
    "spring": (3, 4, 5),
    "summer": (6, 7, 8),
    "autumn": (9, 10, 11),
    "winter": (12, 1, 2),
}


@dataclass(frozen=True)
class DestinationLabel:
    """Derived training target; every field except the version is None when unlabeled."""

    label: int | None
    sample_weight: float | None
    label_source: LabelSource | None
    label_version: int = LABEL_VERSION


def compute_destination_label(
    answer: str,
    stars: int | None,
    top_rank: int | None,
) -> DestinationLabel:
    """Apply the first matching label rule: top five, then visit, then wish, then no opinion."""
    if top_rank is not None:
        if top_rank not in _TOP_RANK_LABELS:
            raise ValueError(f"Unsupported top rank: {top_rank}.")
        return DestinationLabel(_TOP_RANK_LABELS[top_rank], _FULL_WEIGHT, "top5")

    if answer == "visited":
        if stars not in _VISIT_STAR_LABELS:
            raise ValueError(f"A visited destination needs 1 to 5 stars (got {stars}).")
        return DestinationLabel(_VISIT_STAR_LABELS[stars], _FULL_WEIGHT, "visit")

    if answer in _WISH_LABELS:
        return DestinationLabel(_WISH_LABELS[answer], _WISH_WEIGHT, "wish")

    if answer == "no_opinion":
        return DestinationLabel(None, None, None)

    raise ValueError(f"Unsupported destination answer: {answer}.")
