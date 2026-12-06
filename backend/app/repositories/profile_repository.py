"""Transactional persistence for traveler profiles and raw questionnaire answers."""

import json
from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.repositories.ml_example_repository import append_training_examples
from app.schemas.profile import InterestScores, TravelPreferences, UserProfileResponse
from app.services.place_tags import PlaceTagsProfileIncompleteError, known_tags
from app.services.questionnaire import ComputedProfile

_PROFILE_SELECT_SQL = """
    select
        onboarding_completed,
        is_admin,
        questionnaire_version,
        profile_revision,
        completed_at,
        culture_score,
        nature_score,
        adventure_score,
        relaxation_score,
        gastronomy_score,
        nightlife_score,
        beach_score,
        winter_sports_score,
        travel_pace,
        preferred_environment,
        climate_preference,
        crowd_tolerance,
        planning_style,
        comfort_preference,
        place_tags,
        destination_picks_completed_at
    from user_profiles
    where user_id = :user_id
"""


class ProfileRepository(Protocol):
    """Persistence contract for reading and atomically saving user travel profiles."""

    def get_profile(self, user_id: UUID) -> UserProfileResponse: ...

    def save_completed_profile(
        self,
        user_id: UUID,
        computed: ComputedProfile,
    ) -> UserProfileResponse: ...

    def save_place_tags(
        self,
        user_id: UUID,
        tag_ids: list[str],
        version: int,
    ) -> UserProfileResponse: ...


def _read_place_tags(value: Any) -> list[str]:
    """Read a text[] (PostgreSQL) or JSON text (SQLite tests) column, dropping retired tags."""
    if isinstance(value, str):
        value = json.loads(value)
    return known_tags(value or [])


def _row_to_profile_response(row: Any | None) -> UserProfileResponse:
    if row is None:
        return UserProfileResponse(onboarding_completed=False)

    mapping = row._mapping
    completed = bool(mapping["onboarding_completed"])
    is_admin = bool(mapping["is_admin"])
    place_tags = _read_place_tags(mapping["place_tags"])
    picks_completed = mapping["destination_picks_completed_at"] is not None
    revision = int(mapping["profile_revision"] or 0)
    version = (
        int(mapping["questionnaire_version"])
        if mapping["questionnaire_version"] is not None
        else None
    )

    if not completed:
        return UserProfileResponse(
            onboarding_completed=False,
            is_admin=is_admin,
            questionnaire_version=version,
            profile_revision=revision,
            place_tags=place_tags,
            destination_picks_completed=picks_completed,
        )

    completed_at = mapping["completed_at"]
    if isinstance(completed_at, str):
        completed_at = datetime.fromisoformat(completed_at)

    return UserProfileResponse(
        onboarding_completed=True,
        is_admin=is_admin,
        questionnaire_version=version,
        profile_revision=revision,
        completed_at=completed_at,
        interest_scores=InterestScores(
            culture=float(mapping["culture_score"]),
            nature=float(mapping["nature_score"]),
            adventure=float(mapping["adventure_score"]),
            relaxation=float(mapping["relaxation_score"]),
            gastronomy=float(mapping["gastronomy_score"]),
            nightlife=float(mapping["nightlife_score"]),
            beach=float(mapping["beach_score"]),
            winter_sports=float(mapping["winter_sports_score"]),
        ),
        travel_preferences=TravelPreferences(
            travel_pace=mapping["travel_pace"],
            preferred_environment=mapping["preferred_environment"],
            climate_preference=mapping["climate_preference"],
            crowd_tolerance=mapping["crowd_tolerance"],
            planning_style=mapping["planning_style"],
            comfort_preference=mapping["comfort_preference"],
        ),
        place_tags=place_tags,
        destination_picks_completed=picks_completed,
    )


class SQLAlchemyProfileRepository:
    """PostgreSQL (and SQLite test) repository backed by a SQLAlchemy Session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _is_postgres(self) -> bool:
        bind = self._session.get_bind()
        return bind.dialect.name == "postgresql"

    def get_profile(self, user_id: UUID) -> UserProfileResponse:
        row = self._session.execute(
            text(_PROFILE_SELECT_SQL),
            {"user_id": str(user_id)},
        ).fetchone()
        return _row_to_profile_response(row)

    def save_completed_profile(
        self,
        user_id: UUID,
        computed: ComputedProfile,
    ) -> UserProfileResponse:
        """Persist derived profile fields and all raw answers in a single DB transaction."""
        user_id_str = str(user_id)
        now = datetime.now(UTC)
        scores = computed.interest_scores
        prefs = computed.travel_preferences

        interest_json = json.dumps({k: float(v) for k, v in scores.items()})
        prefs_json = json.dumps(prefs)
        is_pg = self._is_postgres()

        try:
            # Ensure a profile row exists (handles users created before the auth trigger).
            self._session.execute(
                text(
                    "insert into user_profiles (user_id) values (:user_id) "
                    "on conflict (user_id) do nothing",
                ),
                {"user_id": user_id_str},
            )

            # Lock the user's profile row on PostgreSQL for safe revision increments.
            if is_pg:
                self._session.execute(
                    text(
                        "select profile_revision from user_profiles "
                        "where user_id = :user_id for update",
                    ),
                    {"user_id": user_id_str},
                )

            jsonb_cast = (
                "cast(:interest_scores_json as jsonb)" if is_pg else ":interest_scores_json"
            )
            prefs_cast = (
                "cast(:travel_preferences_json as jsonb)" if is_pg else ":travel_preferences_json"
            )

            score_val = (lambda value: value) if is_pg else float
            ts_val = now if is_pg else now.isoformat()

            self._session.execute(
                text(
                    f"""
                    update user_profiles
                    set
                        culture_score = :culture_score,
                        nature_score = :nature_score,
                        adventure_score = :adventure_score,
                        relaxation_score = :relaxation_score,
                        gastronomy_score = :gastronomy_score,
                        nightlife_score = :nightlife_score,
                        beach_score = :beach_score,
                        winter_sports_score = :winter_sports_score,
                        travel_pace = :travel_pace,
                        preferred_environment = :preferred_environment,
                        climate_preference = :climate_preference,
                        crowd_tolerance = :crowd_tolerance,
                        planning_style = :planning_style,
                        comfort_preference = :comfort_preference,
                        interest_scores = {jsonb_cast},
                        profile_preferences = {prefs_cast},
                        questionnaire_version = :questionnaire_version,
                        profile_revision = profile_revision + 1,
                        onboarding_completed = true,
                        completed_at = :completed_at,
                        updated_at = :updated_at
                    where user_id = :user_id
                    """,
                ),
                {
                    "user_id": user_id_str,
                    "culture_score": score_val(scores["culture"]),
                    "nature_score": score_val(scores["nature"]),
                    "adventure_score": score_val(scores["adventure"]),
                    "relaxation_score": score_val(scores["relaxation"]),
                    "gastronomy_score": score_val(scores["gastronomy"]),
                    "nightlife_score": score_val(scores["nightlife"]),
                    "beach_score": score_val(scores["beach"]),
                    "winter_sports_score": score_val(scores["winter_sports"]),
                    "travel_pace": prefs["travel_pace"],
                    "preferred_environment": prefs["preferred_environment"],
                    "climate_preference": prefs["climate_preference"],
                    "crowd_tolerance": prefs["crowd_tolerance"],
                    "planning_style": prefs["planning_style"],
                    "comfort_preference": prefs["comfort_preference"],
                    "interest_scores_json": interest_json,
                    "travel_preferences_json": prefs_json,
                    "questionnaire_version": computed.questionnaire_version,
                    "completed_at": ts_val,
                    "updated_at": ts_val,
                },
            )

            # Atomically replace raw answers for this user and questionnaire version.
            self._session.execute(
                text(
                    "delete from profile_answers "
                    "where user_id = :user_id and questionnaire_version = :questionnaire_version",
                ),
                {
                    "user_id": user_id_str,
                    "questionnaire_version": computed.questionnaire_version,
                },
            )

            answer_rows = [
                {
                    "user_id": user_id_str,
                    "questionnaire_version": computed.questionnaire_version,
                    "question_id": question_id,
                    "option_id": option_id,
                    "updated_at": ts_val,
                }
                for question_id, option_id in computed.answers.items()
            ]
            self._session.execute(
                text(
                    """
                    insert into profile_answers (
                        user_id,
                        questionnaire_version,
                        question_id,
                        option_id,
                        updated_at
                    ) values (
                        :user_id,
                        :questionnaire_version,
                        :question_id,
                        :option_id,
                        :updated_at
                    )
                    """,
                ),
                answer_rows,
            )

            self._append_retake_examples(user_id)
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise

        return self.get_profile(user_id)

    def _append_retake_examples(self, user_id: UUID) -> None:
        """Append one example per current rating, using the profile values just written."""
        destination_ids = self._session.execute(
            text(
                "select destination_id from destination_ratings "
                "where user_id = :user_id order by destination_id"
            ),
            {"user_id": str(user_id)},
        ).scalars()
        append_training_examples(
            self._session,
            user_id,
            [UUID(str(destination_id)) for destination_id in destination_ids],
        )

    def save_place_tags(
        self,
        user_id: UUID,
        tag_ids: list[str],
        version: int,
    ) -> UserProfileResponse:
        """Replace the tag selection of a user who has completed the questionnaire."""
        now = datetime.now(UTC)
        is_pg = self._is_postgres()
        tags_cast = "cast(:place_tags as text[])" if is_pg else ":place_tags"

        try:
            result = self._session.execute(
                text(
                    f"""
                    update user_profiles
                    set
                        place_tags = {tags_cast},
                        place_tags_version = :version,
                        place_tags_updated_at = :updated_at
                    where user_id = :user_id and onboarding_completed
                    """,
                ),
                {
                    "user_id": str(user_id),
                    "place_tags": tag_ids if is_pg else json.dumps(tag_ids),
                    "version": version,
                    "updated_at": now if is_pg else now.isoformat(),
                },
            )
            if result.rowcount == 0:
                raise PlaceTagsProfileIncompleteError(
                    "Complete the travel quiz before adding place tags.",
                )
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise

        return self.get_profile(user_id)
