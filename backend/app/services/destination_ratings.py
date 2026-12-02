"""Domain errors and eligibility rules for destination ratings (VOY-135)."""

from app.schemas.common import ErrorDetail

TOP_ELIGIBLE_ANSWERS: frozenset[str] = frozenset({"visited", "want_to_go"})


class DestinationRatingsProfileIncompleteError(RuntimeError):
    """Raised when a user rates destinations before completing the questionnaire."""


class RatedDestinationNotFoundError(LookupError):
    """Raised when the rated destination is not in the active catalog."""


class DestinationRatingsValidationError(ValueError):
    """Raised when a top list contains destinations that cannot be ranked."""

    def __init__(self, message: str, details: list[ErrorDetail] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or []
