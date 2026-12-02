"""Transactional persistence for destination ratings and the top five (VOY-135)."""

from typing import Protocol
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.repositories.ml_example_repository import append_training_examples
from app.schemas.common import ErrorDetail
from app.schemas.destination_rating import (
    DestinationRating,
    DestinationRatingsResponse,
    DestinationRatingUpdateRequest,
)
from app.services.destination_ratings import (
    TOP_ELIGIBLE_ANSWERS,
    DestinationRatingsProfileIncompleteError,
    DestinationRatingsValidationError,
    RatedDestinationNotFoundError,
)

_UPSERT_SQL = text(
    """
    insert into destination_ratings (user_id, destination_id, answer, stars, season, top_rank)
    values (:user_id, :destination_id, :answer, :stars, :season, :top_rank)
    on conflict (user_id, destination_id) do update set
        answer = excluded.answer,
        stars = excluded.stars,
        season = excluded.season,
        top_rank = excluded.top_rank
    """
)

_SET_RANK_SQL = text(
    "update destination_ratings set top_rank = :top_rank "
    "where user_id = :user_id and destination_id = :destination_id"
)


class DestinationRatingRepository(Protocol):
    """Persistence contract for a traveler's destination ratings."""

    def get_ratings(self, user_id: UUID) -> DestinationRatingsResponse: ...

    def save_rating(
        self,
        user_id: UUID,
        destination_id: UUID,
        update: DestinationRatingUpdateRequest,
    ) -> DestinationRatingsResponse: ...

    def replace_top(
        self,
        user_id: UUID,
        destination_ids: list[UUID],
    ) -> DestinationRatingsResponse: ...


def _top_order(ratings: dict[UUID, DestinationRating]) -> list[UUID]:
    ranked = [rating for rating in ratings.values() if rating.top_rank is not None]
    return [rating.destination_id for rating in sorted(ranked, key=lambda r: r.top_rank or 0)]


class SQLAlchemyDestinationRatingRepository:
    """PostgreSQL (and SQLite test) repository backed by a SQLAlchemy Session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_ratings(self, user_id: UUID) -> DestinationRatingsResponse:
        self._require_onboarding(user_id)
        return self._read_response(user_id)

    def save_rating(
        self,
        user_id: UUID,
        destination_id: UUID,
        update: DestinationRatingUpdateRequest,
    ) -> DestinationRatingsResponse:
        """Save one answer and append its examples; unchanged answers write nothing."""
        try:
            self._require_onboarding(user_id, lock=True)
            self._require_active_destination(destination_id)

            current = self._load_ratings(user_id)
            previous = current.get(destination_id)
            unchanged = previous is not None and (
                (previous.answer, previous.stars, previous.season)
                == (update.answer, update.stars, update.season)
            )
            if not unchanged:
                top = _top_order(current)
                if update.answer not in TOP_ELIGIBLE_ANSWERS and destination_id in top:
                    top.remove(destination_id)
                rank = top.index(destination_id) + 1 if destination_id in top else None

                self._session.execute(
                    _UPSERT_SQL,
                    {
                        "user_id": str(user_id),
                        "destination_id": str(destination_id),
                        "answer": update.answer,
                        "stars": update.stars,
                        "season": update.season,
                        "top_rank": rank,
                    },
                )
                moved = self._write_ranks(user_id, current, top, skip=destination_id)
                append_training_examples(self._session, user_id, [destination_id, *moved])

            response = self._read_response(user_id)
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise
        return response

    def replace_top(
        self,
        user_id: UUID,
        destination_ids: list[UUID],
    ) -> DestinationRatingsResponse:
        """Replace the ordered top list and append an example for every changed rank."""
        try:
            self._require_onboarding(user_id, lock=True)
            current = self._load_ratings(user_id)

            details = [
                ErrorDetail(
                    field=f"destination_ids.{index}",
                    message="Only destinations marked as visited or want to go can be ranked.",
                    type="destination_not_eligible",
                )
                for index, destination_id in enumerate(destination_ids)
                if destination_id not in current
                or current[destination_id].answer not in TOP_ELIGIBLE_ANSWERS
            ]
            if details:
                raise DestinationRatingsValidationError(
                    "The top list contains destinations that cannot be ranked.",
                    details,
                )

            moved = self._write_ranks(user_id, current, destination_ids)
            append_training_examples(self._session, user_id, moved)

            response = self._read_response(user_id)
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise
        return response

    def _require_onboarding(self, user_id: UUID, *, lock: bool = False) -> None:
        """Check onboarding; the row lock also serializes saves and questionnaire retakes."""
        is_pg = self._session.get_bind().dialect.name == "postgresql"
        lock_suffix = " for update" if lock and is_pg else ""
        completed = self._session.execute(
            text(
                "select onboarding_completed from user_profiles "
                f"where user_id = :user_id{lock_suffix}"
            ),
            {"user_id": str(user_id)},
        ).scalar()
        if not completed:
            raise DestinationRatingsProfileIncompleteError(
                "Complete the travel quiz before rating destinations."
            )

    def _require_active_destination(self, destination_id: UUID) -> None:
        active = self._session.execute(
            text("select active from destinations where id = :destination_id"),
            {"destination_id": str(destination_id)},
        ).scalar()
        if not active:
            raise RatedDestinationNotFoundError("Destination was not found.")

    def _load_ratings(self, user_id: UUID) -> dict[UUID, DestinationRating]:
        rows = self._session.execute(
            text(
                "select destination_id, answer, stars, season, top_rank "
                "from destination_ratings where user_id = :user_id order by destination_id"
            ),
            {"user_id": str(user_id)},
        ).mappings()
        ratings = [DestinationRating.model_validate(dict(row)) for row in rows]
        return {rating.destination_id: rating for rating in ratings}

    def _read_response(self, user_id: UUID) -> DestinationRatingsResponse:
        ratings = self._load_ratings(user_id)
        return DestinationRatingsResponse(
            ratings=list(ratings.values()),
            top_destination_ids=_top_order(ratings),
        )

    def _write_ranks(
        self,
        user_id: UUID,
        current: dict[UUID, DestinationRating],
        top: list[UUID],
        *,
        skip: UUID | None = None,
    ) -> list[UUID]:
        """Persist the new order and return the destinations whose rank changed.

        Changed ranks are cleared before any is assigned, so two rows never share a rank.
        """
        target = {destination_id: rank for rank, destination_id in enumerate(top, start=1)}
        moved = [
            destination_id
            for destination_id, rating in current.items()
            if destination_id != skip and rating.top_rank != target.get(destination_id)
        ]

        def set_ranks(rows: list[tuple[UUID, int | None]]) -> None:
            if rows:
                self._session.execute(
                    _SET_RANK_SQL,
                    [
                        {
                            "user_id": str(user_id),
                            "destination_id": str(destination_id),
                            "top_rank": rank,
                        }
                        for destination_id, rank in rows
                    ],
                )

        set_ranks([(d, None) for d in moved if current[d].top_rank is not None])
        set_ranks([(d, target[d]) for d in moved if d in target])
        return moved
