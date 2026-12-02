from datetime import datetime
from uuid import UUID

from pydantic import ConfigDict, Field

from app.schemas.common import APIModel
from app.schemas.profile import InterestScores, TravelPreferences


class AdminUserSummary(APIModel):
    """User account summary listed in GET /api/v1/admin/users."""

    user_id: UUID
    email: str
    created_at: datetime
    email_verified: bool
    onboarding_completed: bool
    is_admin: bool


class AdminUserListResponse(APIModel):
    """Response payload for GET /api/v1/admin/users."""

    users: list[AdminUserSummary]
    total: int = Field(ge=0)


class AdminUserDetailResponse(APIModel):
    """Full travel profile and account metadata for GET /api/v1/admin/users/{user_id}."""

    user_id: UUID
    email: str
    created_at: datetime
    email_verified: bool
    is_admin: bool
    onboarding_completed: bool
    questionnaire_version: int | None = None
    profile_revision: int = Field(default=0, ge=0)
    completed_at: datetime | None = None
    interest_scores: InterestScores | None = None
    travel_preferences: TravelPreferences | None = None


class UpdateAdminStatusRequest(APIModel):
    """Payload accepted by PUT /api/v1/admin/users/{user_id}/admin."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    is_admin: bool


class UpdateAdminStatusResponse(APIModel):
    """Response returned by PUT /api/v1/admin/users/{user_id}/admin."""

    user_id: UUID
    is_admin: bool
