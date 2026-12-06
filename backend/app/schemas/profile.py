from datetime import datetime
from typing import Literal

from pydantic import ConfigDict, Field

from app.schemas.common import APIModel

TravelPace = Literal["relaxed", "balanced", "active"]
ClimatePreference = Literal["cold", "cool", "mild", "warm", "no_preference"]
ComfortPreference = Literal["economy", "standard", "premium"]
PreferredEnvironment = Literal["urban", "nature", "mixed"]
CrowdTolerance = Literal["low", "medium", "high"]
PlanningStyle = Literal["structured", "flexible", "spontaneous"]


class PublicQuestionOption(APIModel):
    """Single selectable answer choice exposed to the frontend wizard."""

    id: str = Field(description="Stable option identifier scoped to the question.")
    label: str = Field(description="User-facing option text.")


class PublicQuestion(APIModel):
    """Public questionnaire prompt without internal scoring or feature metadata."""

    id: str = Field(description="Stable question identifier (for example Q01).")
    display_order: int = Field(ge=1, description="Fixed 1-based display order.")
    required: bool = Field(description="Whether an answer is required.")
    prompt: str = Field(description="User-facing question prompt.")
    options: list[PublicQuestionOption] = Field(description="Ordered selectable choices.")


class PublicQuestionnaireResponse(APIModel):
    """Public definition returned by GET /api/v1/profile/questionnaire."""

    questionnaire_version: int = Field(ge=1)
    id: str
    locale: str
    title: str
    description: str
    total_questions: int = Field(ge=1)
    questions: list[PublicQuestion]


class ProfileSubmissionRequest(APIModel):
    """Payload accepted by PUT /api/v1/profile. Extra fields (such as scores) are rejected."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    questionnaire_version: int = Field(ge=1, description="Questionnaire version being submitted.")
    answers: dict[str, str] = Field(
        description="Complete mapping of question_id to selected option_id.",
    )


class InterestScores(APIModel):
    """Eight independent normalized travel interest scores in [0, 1]."""

    culture: float = Field(ge=0.0, le=1.0)
    nature: float = Field(ge=0.0, le=1.0)
    adventure: float = Field(ge=0.0, le=1.0)
    relaxation: float = Field(ge=0.0, le=1.0)
    gastronomy: float = Field(ge=0.0, le=1.0)
    nightlife: float = Field(ge=0.0, le=1.0)
    beach: float = Field(ge=0.0, le=1.0)
    winter_sports: float = Field(ge=0.0, le=1.0)


class TravelPreferences(APIModel):
    """Six categorical travel preferences derived from the onboarding questionnaire."""

    travel_pace: TravelPace
    preferred_environment: PreferredEnvironment
    climate_preference: ClimatePreference
    crowd_tolerance: CrowdTolerance
    planning_style: PlanningStyle
    comfort_preference: ComfortPreference


class UserProfileResponse(APIModel):
    """Current authenticated traveler profile returned by GET and PUT /api/v1/profile."""

    onboarding_completed: bool
    is_admin: bool = False
    questionnaire_version: int | None = None
    profile_revision: int = Field(default=0, ge=0)
    completed_at: datetime | None = None
    interest_scores: InterestScores | None = None
    travel_preferences: TravelPreferences | None = None
    place_tags: list[str] = Field(default_factory=list)
    destination_picks_completed: bool = Field(
        default=False,
        description="Whether the traveler has saved their three lists of destination picks.",
    )
