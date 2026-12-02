import logging
from collections.abc import Callable
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import AdminUser
from app.core.database import get_db
from app.repositories.admin_repository import AdminRepository, SQLAlchemyAdminRepository
from app.schemas.admin import (
    AdminUserDetailResponse,
    AdminUserListResponse,
    UpdateAdminStatusRequest,
    UpdateAdminStatusResponse,
)
from app.schemas.common import ErrorResponse
from app.services.supabase_admin import (
    SupabaseAdminError,
    SupabaseUserNotFoundError,
    delete_auth_user,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["admin"])


def get_admin_repository(
    db: Annotated[Session, Depends(get_db)],
) -> AdminRepository:
    """Provide the admin repository implementation for request handlers."""
    return SQLAlchemyAdminRepository(db)


def get_auth_user_deleter() -> Callable[[UUID], None]:
    """Provide the function that deletes a user from Supabase Auth."""
    return delete_auth_user


AdminRepo = Annotated[AdminRepository, Depends(get_admin_repository)]
AuthUserDeleter = Annotated[Callable[[UUID], None], Depends(get_auth_user_deleter)]


@router.get(
    "/users",
    response_model=AdminUserListResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_403_FORBIDDEN: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="List all registered users for the admin panel",
)
def list_users(_admin: AdminUser, repo: AdminRepo) -> AdminUserListResponse:
    """Return every account with email, sign-up date, verification, quiz, and admin status."""
    users = repo.list_users()
    return AdminUserListResponse(users=users, total=len(users))


@router.get(
    "/users/{user_id}",
    response_model=AdminUserDetailResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_403_FORBIDDEN: {"model": ErrorResponse},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Inspect a single user's travel profile",
)
def get_user_detail(
    user_id: UUID,
    _admin: AdminUser,
    repo: AdminRepo,
) -> AdminUserDetailResponse:
    """Return a user's interest scores, travel preferences, and questionnaire metadata."""
    detail = repo.get_user_detail(user_id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    return detail


@router.put(
    "/users/{user_id}/admin",
    response_model=UpdateAdminStatusResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_403_FORBIDDEN: {"model": ErrorResponse},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Grant or remove admin rights for another user",
)
def update_user_admin_status(
    user_id: UUID,
    payload: UpdateAdminStatusRequest,
    admin: AdminUser,
    repo: AdminRepo,
) -> UpdateAdminStatusResponse:
    """Grant or revoke admin privileges; rejects self-modification with 409."""
    if user_id == admin.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You cannot change your own admin rights.",
        )
    updated = repo.set_admin_status(user_id, payload.is_admin)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    return updated


def _delete_training_examples(repo: AdminRepository, user_id: UUID) -> int:
    try:
        return repo.delete_training_examples(user_id)
    except SQLAlchemyError as exc:
        logger.exception("Training examples of deleted user %s could not be removed.", user_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The account was deleted, but its training data was not. Please try again.",
        ) from exc


@router.delete(
    "/users/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_403_FORBIDDEN: {"model": ErrorResponse},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Delete a non-admin user account",
)
def delete_user_account(
    user_id: UUID,
    admin: AdminUser,
    repo: AdminRepo,
    delete_user: AuthUserDeleter,
) -> Response:
    """Delete a non-admin account via Supabase Auth so cascade rules clean up user data.

    ML examples have no user foreign key and are deleted explicitly. This happens after the account
    is gone, because a rating saved in the meantime could otherwise add new examples. Repeating the
    request removes examples that an earlier attempt left behind.
    """
    if user_id == admin.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You cannot delete your own account from the admin panel.",
        )

    target_is_admin = repo.get_user_admin_status(user_id)
    if target_is_admin is None:
        if _delete_training_examples(repo, user_id) > 0:
            return Response(status_code=status.HTTP_204_NO_CONTENT)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    if target_is_admin:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Admin accounts cannot be deleted.",
        )

    try:
        delete_user(user_id)
    except SupabaseUserNotFoundError as exc:
        # Someone else may have just deleted the account. If our database still has it, the Auth
        # API answer is not trustworthy and the data of a live account must be kept.
        if repo.get_user_admin_status(user_id) is None:
            _delete_training_examples(repo, user_id)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        ) from exc
    except SupabaseAdminError as exc:
        logger.warning("Failed to delete user %s via Supabase Auth Admin API: %s", user_id, exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not delete user account right now.",
        ) from exc

    _delete_training_examples(repo, user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
