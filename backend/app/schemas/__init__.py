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
from app.schemas.poi import DestinationPOIsResponse, POICategory, POIItem
from app.schemas.profile import (
    InterestScores,
    ProfileSubmissionRequest,
    PublicQuestion,
    PublicQuestionnaireResponse,
    PublicQuestionOption,
    TravelPreferences,
    UserProfileResponse,
)

__all__ = [
    "APIModel",
    "DatabaseHealthResponse",
    "DestinationAffordability",
    "DestinationDetail",
    "DestinationListResponse",
    "DestinationPlanningEligibility",
    "DestinationPrimaryCategory",
    "DestinationPOIsResponse",
    "DestinationSummary",
    "ErrorDetail",
    "ErrorResponse",
    "HealthResponse",
    "InterestScores",
    "MonthlyClimateRecord",
    "POICategory",
    "POIItem",
    "PaginatedResponse",
    "ProfileSubmissionRequest",
    "PublicQuestion",
    "PublicQuestionOption",
    "PublicQuestionnaireResponse",
    "TravelPreferences",
    "UserProfileResponse",
]
