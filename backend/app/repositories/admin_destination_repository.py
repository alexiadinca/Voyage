"""Transactional updates and audit logging for destination review corrections (VOY-134)."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.repositories.destination_repository import SQLAlchemyDestinationRepository
from app.schemas.admin_destinations import (
    EDITABLE_FEATURE_FIELDS,
    EDITABLE_SCORE_FIELDS,
    DestinationFeatureChangeItem,
    DestinationFeatureChangeListResponse,
    DestinationFeaturesPatchRequest,
    DestinationFeaturesUpdateResponse,
)
from app.schemas.common import ErrorDetail

logger = logging.getLogger(__name__)

_INTEREST_JSON_KEYS: tuple[tuple[str, str], ...] = (
    ("culture", "culture_score"),
    ("nature", "nature_score"),
    ("adventure", "adventure_score"),
    ("relaxation", "relaxation_score"),
    ("gastronomy", "gastronomy_score"),
    ("nightlife", "nightlife_score"),
    ("beach", "beach_score"),
    ("winter_sports", "winter_sports_score"),
)


class AdminDestinationValidationError(ValueError):
    """Raised when merged destination feature values violate catalog invariants."""

    def __init__(self, message: str, details: list[ErrorDetail] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or []


class AdminDestinationRepository(Protocol):
    """Persistence contract for updating destination features and querying change logs."""

    def update_destination_features(
        self,
        slug: str,
        patch: DestinationFeaturesPatchRequest,
        *,
        changed_by: UUID,
        changed_by_email: str | None = None,
    ) -> DestinationFeaturesUpdateResponse | None: ...

    def list_feature_changes(
        self,
        *,
        slug: str | None = None,
        limit: int = 200,
    ) -> DestinationFeatureChangeListResponse: ...


def _round_field_value(field: str, value: float) -> float:
    decimals = 4 if field in EDITABLE_SCORE_FIELDS else 2
    return round(float(value), decimals)


def _validate_merged_features(merged: dict[str, float]) -> None:
    details: list[ErrorDetail] = []

    for field in EDITABLE_SCORE_FIELDS:
        val = merged[field]
        if not (0.0 <= val <= 1.0):
            details.append(
                ErrorDetail(
                    field=field,
                    message=f"{field} must be between 0 and 1 (got {val}).",
                    type="out_of_range",
                )
            )

    for field in (
        "accommodation_economy_eur",
        "accommodation_standard_eur",
        "accommodation_premium_eur",
        "daily_food_eur",
    ):
        val = merged[field]
        if val <= 0.0:
            details.append(
                ErrorDetail(
                    field=field,
                    message=f"{field} must be greater than 0 EUR (got {val}).",
                    type="invalid_cost",
                )
            )

    if merged["daily_local_transport_eur"] < 0.0:
        details.append(
            ErrorDetail(
                field="daily_local_transport_eur",
                message="daily_local_transport_eur cannot be negative.",
                type="invalid_cost",
            )
        )

    economy = merged["accommodation_economy_eur"]
    standard = merged["accommodation_standard_eur"]
    premium = merged["accommodation_premium_eur"]
    if economy > standard:
        details.append(
            ErrorDetail(
                field="accommodation_economy_eur",
                message=(
                    f"Economy accommodation ({economy:.2f} EUR) cannot exceed "
                    f"standard accommodation ({standard:.2f} EUR)."
                ),
                type="accommodation_order",
            )
        )
    if standard > premium:
        details.append(
            ErrorDetail(
                field="accommodation_premium_eur",
                message=(
                    f"Standard accommodation ({standard:.2f} EUR) cannot exceed "
                    f"premium accommodation ({premium:.2f} EUR)."
                ),
                type="accommodation_order",
            )
        )

    if details:
        raise AdminDestinationValidationError(
            details[0].message,
            details=details,
        )


class SQLAlchemyAdminDestinationRepository:
    """PostgreSQL (and SQLite test) repository for destination feature review updates."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _is_postgres(self) -> bool:
        return self._session.get_bind().dialect.name == "postgresql"

    def update_destination_features(
        self,
        slug: str,
        patch: DestinationFeaturesPatchRequest,
        *,
        changed_by: UUID,
        changed_by_email: str | None = None,
    ) -> DestinationFeaturesUpdateResponse | None:
        """Update typed and JSON feature values, recalculate daily cost, and log changes."""
        normalized_slug = slug.strip().lower()
        if not normalized_slug:
            return None

        is_pg = self._is_postgres()
        jsonb_expr = (
            (lambda name: f"cast(:{name} as jsonb)") if is_pg else (lambda name: f":{name}")
        )
        now = datetime.now(UTC)
        now_val: Any = now if is_pg else now.isoformat()

        try:
            dest_row = self._session.execute(
                text("select id, slug, city from destinations where slug = :slug"),
                {"slug": normalized_slug},
            ).fetchone()
            if dest_row is None:
                return None

            dest_id = UUID(str(dest_row._mapping["id"]))
            dest_id_str = str(dest_id)
            dest_city = str(dest_row._mapping["city"])

            lock_suffix = " for update" if is_pg else ""
            feat_cols = ", ".join(EDITABLE_FEATURE_FIELDS)
            feat_row = self._session.execute(
                text(
                    f"select {feat_cols} from destination_features "
                    f"where destination_id = :destination_id{lock_suffix}"
                ),
                {"destination_id": dest_id_str},
            ).fetchone()
            if feat_row is None:
                return None

            current: dict[str, float] = {
                field: _round_field_value(field, float(feat_row._mapping[field]))
                for field in EDITABLE_FEATURE_FIELDS
            }
            merged = dict(current)
            for field in EDITABLE_FEATURE_FIELDS:
                incoming = getattr(patch, field)
                if incoming is not None:
                    merged[field] = _round_field_value(field, incoming)

            _validate_merged_features(merged)

            indicative_daily_cost = round(
                merged["accommodation_standard_eur"]
                + merged["daily_food_eur"]
                + merged["daily_local_transport_eur"],
                2,
            )

            interest_json = json.dumps(
                {json_key: merged[col] for json_key, col in _INTEREST_JSON_KEYS},
                ensure_ascii=False,
            )
            affordability_json = json.dumps(
                {
                    "currency": "EUR",
                    "indicative_daily_cost_eur": indicative_daily_cost,
                    "accommodation_economy_eur": merged["accommodation_economy_eur"],
                    "accommodation_standard_eur": merged["accommodation_standard_eur"],
                    "accommodation_premium_eur": merged["accommodation_premium_eur"],
                    "daily_food_eur": merged["daily_food_eur"],
                    "daily_local_transport_eur": merged["daily_local_transport_eur"],
                    "crowding_index": merged["crowding_index"],
                },
                ensure_ascii=False,
            )

            set_clauses = [f"{field} = :{field}" for field in EDITABLE_FEATURE_FIELDS]
            set_clauses.extend(
                [
                    "indicative_daily_cost_eur = :indicative_daily_cost_eur",
                    f"interest_category_scores = {jsonb_expr('interest_category_scores')}",
                    f"affordability_indicators = {jsonb_expr('affordability_indicators')}",
                ]
            )
            if is_pg:
                set_clauses.append("updated_at = :updated_at")

            update_params: dict[str, Any] = {
                **merged,
                "destination_id": dest_id_str,
                "indicative_daily_cost_eur": indicative_daily_cost,
                "interest_category_scores": interest_json,
                "affordability_indicators": affordability_json,
                "updated_at": now_val,
            }
            self._session.execute(
                text(
                    f"update destination_features set {', '.join(set_clauses)} "
                    "where destination_id = :destination_id"
                ),
                update_params,
            )

            logged_changes: list[DestinationFeatureChangeItem] = []
            change_rows_to_insert: list[dict[str, Any]] = []
            for field in EDITABLE_FEATURE_FIELDS:
                old_val = current[field]
                new_val = merged[field]
                if new_val == old_val:
                    continue
                change_id = uuid4()
                change_rows_to_insert.append(
                    {
                        "id": str(change_id),
                        "destination_id": dest_id_str,
                        "field": field,
                        "old_value": old_val,
                        "new_value": new_val,
                        "changed_by": str(changed_by),
                        "changed_at": now_val,
                    }
                )
                logged_changes.append(
                    DestinationFeatureChangeItem(
                        id=change_id,
                        destination_id=dest_id,
                        destination_slug=normalized_slug,
                        destination_city=dest_city,
                        field=field,
                        old_value=old_val,
                        new_value=new_val,
                        changed_by=changed_by,
                        changed_by_email=changed_by_email,
                        changed_at=now,
                    )
                )

            if change_rows_to_insert:
                self._session.execute(
                    text(
                        """
                        insert into destination_feature_changes (
                            id, destination_id, field, old_value, new_value,
                            changed_by, changed_at
                        ) values (
                            :id, :destination_id, :field, :old_value, :new_value,
                            :changed_by, :changed_at
                        )
                        """
                    ),
                    change_rows_to_insert,
                )

            self._session.commit()
        except Exception:
            self._session.rollback()
            raise

        detail = SQLAlchemyDestinationRepository(self._session).get_destination_by_slug(
            normalized_slug
        )
        if detail is None:
            return None

        return DestinationFeaturesUpdateResponse(
            destination=detail,
            changes=logged_changes,
        )

    def list_feature_changes(
        self,
        *,
        slug: str | None = None,
        limit: int = 200,
    ) -> DestinationFeatureChangeListResponse:
        """Return logged destination feature changes, newest first."""
        is_pg = self._is_postgres()
        email_select = "u.email as changed_by_email" if is_pg else "null as changed_by_email"
        user_join = "left join auth.users u on u.id = c.changed_by" if is_pg else ""

        conditions: list[str] = []
        params: dict[str, Any] = {"limit": limit}
        if slug is not None and slug.strip():
            conditions.append("d.slug = :slug")
            params["slug"] = slug.strip().lower()

        where_sql = f" where {' and '.join(conditions)}" if conditions else ""
        rows = self._session.execute(
            text(
                f"""
                select
                    c.id,
                    c.destination_id,
                    d.slug as destination_slug,
                    d.city as destination_city,
                    c.field,
                    c.old_value,
                    c.new_value,
                    c.changed_by,
                    {email_select},
                    c.changed_at
                from destination_feature_changes c
                inner join destinations d on d.id = c.destination_id
                {user_join}
                {where_sql}
                order by c.changed_at desc, c.id desc
                limit :limit
                """
            ),
            params,
        ).fetchall()

        items: list[DestinationFeatureChangeItem] = []
        for row in rows:
            m = row._mapping
            changed_at = m["changed_at"]
            if isinstance(changed_at, str):
                changed_at = datetime.fromisoformat(changed_at)
            changed_by_raw = m["changed_by"]
            items.append(
                DestinationFeatureChangeItem(
                    id=UUID(str(m["id"])),
                    destination_id=UUID(str(m["destination_id"])),
                    destination_slug=str(m["destination_slug"]),
                    destination_city=str(m["destination_city"]),
                    field=str(m["field"]),
                    old_value=float(m["old_value"]),
                    new_value=float(m["new_value"]),
                    changed_by=UUID(str(changed_by_raw)) if changed_by_raw else None,
                    changed_by_email=(
                        str(m["changed_by_email"]) if m["changed_by_email"] else None
                    ),
                    changed_at=changed_at,
                )
            )

        return DestinationFeatureChangeListResponse(items=items, total=len(items))
