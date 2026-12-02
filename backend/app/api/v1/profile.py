from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.core.config import settings
from app.core.database import get_db
from app.repositories.admin_repository import SQLAlchemyAdminRepository
from app.repositories.profile_repository import ProfileRepository, SQLAlchemyProfileRepository
from app.schemas.common import ErrorResponse
from app.schemas.place_tags import PlaceTagsResponse, PlaceTagsUpdateRequest
from app.schemas.profile import (
    ProfileSubmissionRequest,
    PublicQuestionnaireResponse,
    UserProfileResponse,
)
from app.services.place_tags import build_place_tags_response, validate_selection
from app.services.questionnaire import (
    CURRENT_QUESTIONNAIRE_VERSION,
    evaluate_submission,
    get_public_questionnaire,
)

router = APIRouter(prefix="/profile", tags=["profiles"])


def get_profile_repository(
    db: Annotated[Session, Depends(get_db)],
) -> ProfileRepository:
    """Provide the profile persistence implementation for request handlers."""
    return SQLAlchemyProfileRepository(db)


ProfileRepo = Annotated[ProfileRepository, Depends(get_profile_repository)]


@router.get(
    "/questionnaire",
    response_model=PublicQuestionnaireResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
    },
    summary="Get the active public onboarding questionnaire",
)
def read_questionnaire(_user: CurrentUser) -> PublicQuestionnaireResponse:
    """Return the versioned onboarding prompts and choices without internal scoring metadata."""
    return get_public_questionnaire(CURRENT_QUESTIONNAIRE_VERSION)


@router.get(
    "",
    response_model=UserProfileResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Get the authenticated traveler's profile",
)
def read_profile(
    user: CurrentUser,
    repo: ProfileRepo,
    db: Annotated[Session, Depends(get_db)],
) -> UserProfileResponse:
    """Return the current user's travel profile or onboarding_completed=false if unfinished."""
    if settings.admin_email_set:
        SQLAlchemyAdminRepository(db).promote_if_bootstrap_admin(
            user.id,
            settings.admin_email_set,
        )
    return repo.get_profile(user.id)


@router.get(
    "/place-tags",
    response_model=PlaceTagsResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Get the place tag set and the traveler's current selection",
)
def read_place_tags(user: CurrentUser, repo: ProfileRepo) -> PlaceTagsResponse:
    """Return every selectable place tag, the selection limits and the saved tags."""
    profile = repo.get_profile(user.id)
    return build_place_tags_response(
        profile.place_tags,
        onboarding_completed=profile.onboarding_completed,
    )


@router.put(
    "/place-tags",
    response_model=PlaceTagsResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Replace the traveler's place tag selection",
)
def update_place_tags(
    payload: PlaceTagsUpdateRequest,
    user: CurrentUser,
    repo: ProfileRepo,
) -> PlaceTagsResponse:
    """Validate and store the complete selection. Requires a completed questionnaire."""
    tag_ids = validate_selection(payload.version, payload.tags)
    profile = repo.save_place_tags(user.id, tag_ids, payload.version)
    return build_place_tags_response(
        profile.place_tags,
        onboarding_completed=profile.onboarding_completed,
    )


@router.put(
    "",
    response_model=UserProfileResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Submit or update onboarding questionnaire answers",
)
def upsert_profile(
    payload: ProfileSubmissionRequest,
    user: CurrentUser,
    repo: ProfileRepo,
) -> UserProfileResponse:
    """Validate answers, compute preference scores server-side, and persist atomically."""
    computed = evaluate_submission(payload.questionnaire_version, payload.answers)
    return repo.save_completed_profile(user.id, computed)
