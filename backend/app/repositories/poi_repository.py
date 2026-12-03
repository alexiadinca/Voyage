"""Read-only database access for stored destination points of interest (VOY-70)."""

import json
import logging
from typing import Any, Protocol

from sqlalchemy import bindparam, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.schemas.poi import (
    COMBINED_POI_ATTRIBUTION,
    DEFAULT_GOOGLE_MAPS_ATTRIBUTION,
    DEFAULT_OSM_ATTRIBUTION,
    DestinationPOIsResponse,
    POIItem,
)

logger = logging.getLogger(__name__)

CONFIRMED_DESTINATION_SLUGS: frozenset[str] = frozenset(
    {
        "paris",
        "rome",
        "barcelona",
        "madrid",
        "lisbon",
        "amsterdam",
        "prague",
        "vienna",
        "florence",
        "venice",
        "athens",
        "istanbul",
        "tokyo",
        "new-york-city",
        "marrakech",
        "budapest",
        "bucharest",
        "santorini",
        "palma-de-mallorca",
        "zakynthos",
        "antalya",
        "dubai",
        "mamaia",
        "ibiza",
        "tenerife",
        "mykonos",
        "miami",
        "punta-cana",
        "val-thorens",
        "cortina-dampezzo",
        "bansko",
        "poiana-brasov",
        "interlaken",
        "bled",
        "tromso",
    }
)


class POIRepositoryError(RuntimeError):
    """Raised when reading destination POIs fails at the database layer."""


class POIRepository(Protocol):
    """Read contract for querying stored destination POIs."""

    def get_destination_pois(
        self,
        slug: str,
        *,
        categories: list[str] | None = None,
        search: str | None = None,
        indoor_outdoor: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> DestinationPOIsResponse | None: ...


def _parse_json_list(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, (list, tuple)):
        return [str(item) for item in raw]
    if isinstance(raw, str):
        stripped = raw.strip()
        if stripped.startswith("["):
            parsed = json.loads(stripped)
            return [str(item) for item in parsed] if isinstance(parsed, list) else []
        if stripped.startswith("{") and stripped.endswith("}"):
            inner = stripped[1:-1].strip()
            if not inner:
                return []
            return [part.strip().strip('"') for part in inner.split(",")]
    return []


def _parse_json_dict(raw: Any) -> dict[str, Any]:
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    return {}


def _build_source_attribution(sources: set[str], items: list[POIItem]) -> str:
    has_osm = "openstreetmap_overpass" in sources
    has_google = "google_maps" in sources
    if has_osm and has_google:
        return COMBINED_POI_ATTRIBUTION
    if has_google:
        return items[0].source_attribution if items else DEFAULT_GOOGLE_MAPS_ATTRIBUTION
    if items:
        return items[0].source_attribution
    return DEFAULT_OSM_ATTRIBUTION


class SQLAlchemyPOIRepository:
    """PostgreSQL (and SQLite test) repository for stored destination POIs."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_destination_pois(
        self,
        slug: str,
        *,
        categories: list[str] | None = None,
        search: str | None = None,
        indoor_outdoor: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> DestinationPOIsResponse | None:
        """Query stored POIs and coverage metadata for a destination slug."""
        try:
            coverage_row = self._session.execute(
                text(
                    """
                    select
                        usable_poi_count,
                        eligible_for_full_planning,
                        category_counts
                    from destination_poi_coverage
                    where destination_slug = :slug
                    """
                ),
                {"slug": slug},
            ).fetchone()

            category_rows = self._session.execute(
                text(
                    """
                    select category, count(*) as cnt
                    from points_of_interest
                    where destination_slug = :slug
                    group by category
                    """
                ),
                {"slug": slug},
            ).fetchall()

            live_category_counts = {
                str(row._mapping["category"]): int(row._mapping["cnt"])
                for row in category_rows
                if int(row._mapping["cnt"]) > 0
            }
            total_for_slug = sum(live_category_counts.values())

            if (
                coverage_row is None
                and total_for_slug == 0
                and slug not in CONFIRMED_DESTINATION_SLUGS
            ):
                return None

            eligible = False
            available_categories = live_category_counts
            if coverage_row is not None:
                cov = coverage_row._mapping
                eligible = bool(cov["eligible_for_full_planning"])
                parsed_counts = _parse_json_dict(cov["category_counts"])
                non_zero_cov = {
                    str(key): int(val)
                    for key, val in parsed_counts.items()
                    if int(val) > 0
                }
                if non_zero_cov:
                    available_categories = non_zero_cov

            conditions = ["destination_slug = :slug"]
            params: dict[str, Any] = {"slug": slug}

            if categories:
                conditions.append("category in :categories")
                params["categories"] = categories

            if search:
                conditions.append("lower(name) like :search_pattern")
                params["search_pattern"] = f"%{search.lower()}%"

            if indoor_outdoor:
                conditions.append("indoor_outdoor = :indoor_outdoor")
                params["indoor_outdoor"] = indoor_outdoor

            where_sql = " and ".join(conditions)

            count_stmt = text(f"select count(*) from points_of_interest where {where_sql}")
            sources_stmt = text(
                f"select distinct source from points_of_interest where {where_sql}"
            )
            items_stmt = text(
                f"""
                select
                    cast(id as text) as id,
                    destination_slug,
                    source_id,
                    osm_type,
                    osm_id,
                    name,
                    category,
                    interest_tags,
                    latitude,
                    longitude,
                    description,
                    admission_cost_eur,
                    admission_fee_status,
                    opening_hours,
                    website,
                    visit_duration_minutes,
                    indoor_outdoor,
                    price_level,
                    rating,
                    review_count,
                    popularity_score,
                    is_hidden_gem,
                    wikidata_id,
                    wikipedia_url,
                    google_maps_url,
                    image_url,
                    image_attribution,
                    source,
                    source_attribution,
                    verification_status,
                    curated_estimates
                from points_of_interest
                where {where_sql}
                order by
                    case verification_status
                        when 'manually_verified' then 0
                        when 'auto_validated' then 1
                        else 2
                    end,
                    case when popularity_score is null then 1 else 0 end asc,
                    popularity_score desc,
                    name asc,
                    id asc
                limit :limit
                offset :offset
                """
            )

            if categories:
                count_stmt = count_stmt.bindparams(bindparam("categories", expanding=True))
                sources_stmt = sources_stmt.bindparams(bindparam("categories", expanding=True))
                items_stmt = items_stmt.bindparams(bindparam("categories", expanding=True))

            total = int(self._session.execute(count_stmt, params).scalar_one())
            sources = {
                str(row[0])
                for row in self._session.execute(sources_stmt, params).fetchall()
                if row[0] is not None
            }
            rows = self._session.execute(
                items_stmt,
                {**params, "limit": limit, "offset": offset},
            ).fetchall()
        except SQLAlchemyError as exc:
            logger.exception("Database query failed while reading POIs for %s.", slug)
            raise POIRepositoryError("POI catalog is temporarily unavailable.") from exc

        items: list[POIItem] = []
        for row in rows:
            m = row._mapping
            raw_cost = m["admission_cost_eur"]
            raw_osm_id = m["osm_id"]
            raw_price_level = m["price_level"]
            raw_rating = m["rating"]
            raw_review_count = m["review_count"]
            raw_popularity = m["popularity_score"]
            items.append(
                POIItem(
                    id=str(m["id"]),
                    destination_slug=str(m["destination_slug"]),
                    source_id=str(m["source_id"]) if m["source_id"] is not None else None,
                    osm_type=m["osm_type"],
                    osm_id=int(raw_osm_id) if raw_osm_id is not None else None,
                    name=str(m["name"]),
                    category=m["category"],
                    interest_tags=_parse_json_list(m["interest_tags"]),
                    latitude=float(m["latitude"]),
                    longitude=float(m["longitude"]),
                    description=m["description"],
                    admission_cost_eur=float(raw_cost) if raw_cost is not None else None,
                    admission_fee_status=m["admission_fee_status"],
                    opening_hours=m["opening_hours"],
                    website=m["website"],
                    visit_duration_minutes=int(m["visit_duration_minutes"]),
                    indoor_outdoor=m["indoor_outdoor"],
                    price_level=int(raw_price_level) if raw_price_level is not None else None,
                    rating=float(raw_rating) if raw_rating is not None else None,
                    review_count=int(raw_review_count) if raw_review_count is not None else None,
                    popularity_score=(
                        float(raw_popularity) if raw_popularity is not None else None
                    ),
                    is_hidden_gem=bool(m["is_hidden_gem"]),
                    wikidata_id=m["wikidata_id"],
                    wikipedia_url=m["wikipedia_url"],
                    google_maps_url=m["google_maps_url"],
                    image_url=m["image_url"],
                    image_attribution=m["image_attribution"],
                    source=str(m["source"]),
                    source_attribution=str(m["source_attribution"]),
                    verification_status=m["verification_status"],
                    curated_estimates=_parse_json_dict(m["curated_estimates"]),
                )
            )

        attribution = _build_source_attribution(sources, items)
        return DestinationPOIsResponse(
            destination_slug=slug,
            items=items,
            total=total,
            limit=limit,
            offset=offset,
            available_categories=available_categories,
            eligible_for_full_planning=eligible,
            source_attribution=attribution,
        )
