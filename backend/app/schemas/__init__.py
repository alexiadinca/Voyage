from app.schemas.common import APIModel, ErrorDetail, ErrorResponse, PaginatedResponse
from app.schemas.destination import (
    DestinationAffordability,
    DestinationDetail,
    DestinationListResponse,
    DestinationPlanningEligibility,
    DestinationPrimaryCategory,
    DestinationSummary,
    MonthlyClimateRecord,
)
from app.schemas.health import DatabaseHealthResponse, HealthResponse
from app.schemas.profile import (
    InterestScores,
    ProfileSubmissionRequest,
    PublicQuestion,
    PublicQuestionnaireResponse,
    PublicQuestionOption,
    TravelPreferences,
    UserProfileResponse,
)
from app.schemas.trip import (
    EffectiveTripPreferences,
    InterestScoreOverrides,
    TripDraftCreateRequest,
    TripDraftResponse,
    TripDraftUpdateRequest,
    TripPreferenceOverrides,
    TripStatus,
)

__all__ = [
    "APIModel",
    "DatabaseHealthResponse",
    "DestinationAffordability",
    "DestinationDetail",
    "DestinationListResponse",
    "DestinationPlanningEligibility",
    "DestinationPrimaryCategory",
    "DestinationSummary",
    "EffectiveTripPreferences",
    "ErrorDetail",
    "ErrorResponse",
    "HealthResponse",
    "InterestScoreOverrides",
    "InterestScores",
    "MonthlyClimateRecord",
    "PaginatedResponse",
    "ProfileSubmissionRequest",
    "PublicQuestion",
    "PublicQuestionOption",
    "PublicQuestionnaireResponse",
    "TravelPreferences",
    "TripDraftCreateRequest",
    "TripDraftResponse",
    "TripDraftUpdateRequest",
    "TripPreferenceOverrides",
    "TripStatus",
    "UserProfileResponse",
]
