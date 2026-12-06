"""SQLite schema and catalog rows shared by the destination rating tests (VOY-135)."""

from typing import Any

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.repositories.ml_example_repository import EXAMPLE_COLUMNS

SCORE_COLUMNS = (
    "culture_score",
    "nature_score",
    "adventure_score",
    "relaxation_score",
    "gastronomy_score",
    "nightlife_score",
    "beach_score",
    "winter_sports_score",
)

# Six destinations with distinct, predictable values.
DESTINATION_IDS = tuple(f"{n}0000000-0000-4000-8000-000000000000" for n in range(1, 7))

_RATING_CHECKS = """
    check ((answer = 'visited' and stars is not null and stars between 1 and 5)
        or (answer <> 'visited' and stars is null and season is null)),
    check (top_rank is null
        or (top_rank between 1 and 5 and answer in ('visited', 'want_to_go')))
"""

_NULLABLE_EXAMPLE_COLUMNS = {
    "season_avg_temp_c",
    "season_avg_rainy_days",
    "stars",
    "season",
    "top_rank",
    "label",
    "sample_weight",
    "label_source",
}

_EXAMPLE_COLUMNS_SQL = ", ".join(
    column if column in _NULLABLE_EXAMPLE_COLUMNS else f"{column} not null"
    for column in EXAMPLE_COLUMNS
)

_SCORES_SQL = ", ".join(f"{column} numeric" for column in SCORE_COLUMNS)

SQLITE_SCHEMA = f"""
create table user_profiles (
    user_id text primary key,
    interest_scores text not null default '{{}}',
    profile_preferences text not null default '{{}}',
    onboarding_completed boolean not null default 0,
    is_admin boolean not null default 0,
    questionnaire_version integer,
    {_SCORES_SQL},
    travel_pace text,
    climate_preference text,
    comfort_preference text,
    preferred_environment text,
    crowd_tolerance text,
    planning_style text,
    profile_revision integer not null default 0,
    completed_at text,
    place_tags text not null default '[]',
    place_tags_version integer,
    place_tags_updated_at text,
    destination_picks_completed_at text,
    created_at text not null default current_timestamp,
    updated_at text not null default current_timestamp
);

create table profile_answers (
    user_id text not null references user_profiles (user_id) on delete cascade,
    questionnaire_version integer not null,
    question_id text not null,
    option_id text not null,
    updated_at text not null default current_timestamp,
    primary key (user_id, questionnaire_version, question_id)
);

create table destinations (
    id text primary key,
    slug text not null unique,
    city text not null,
    country text not null,
    primary_category text not null,
    description text not null,
    active integer not null default 1
);

create table destination_features (
    destination_id text primary key references destinations (id) on delete cascade,
    {_SCORES_SQL},
    crowding_index numeric not null,
    indicative_daily_cost_eur numeric not null,
    accommodation_economy_eur numeric not null,
    accommodation_standard_eur numeric not null,
    accommodation_premium_eur numeric not null,
    daily_food_eur numeric not null,
    daily_local_transport_eur numeric not null
);

create table destination_monthly_climate (
    destination_id text not null references destinations (id) on delete cascade,
    month integer not null,
    avg_temp_c numeric not null,
    rainy_days numeric not null,
    primary key (destination_id, month)
);

create table destination_ratings (
    user_id text not null references user_profiles (user_id) on delete cascade,
    destination_id text not null references destinations (id) on delete cascade,
    answer text not null,
    stars integer,
    season text,
    top_rank integer,
    updated_at text not null default current_timestamp,
    primary key (user_id, destination_id),
    unique (user_id, top_rank),
    {_RATING_CHECKS}
);

create table ml_destination_examples (
    id integer primary key autoincrement,
    created_at text not null default current_timestamp,
    {_EXAMPLE_COLUMNS_SQL},
    foreign key (destination_id) references destinations (id) on delete restrict,
    {_RATING_CHECKS}
);
"""


def create_rating_engine() -> Engine:
    """Return an in-memory SQLite engine with the schema and six seeded destinations."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )

    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(connection: Any, _record: Any) -> None:
        connection.execute("pragma foreign_keys = on")

    with engine.begin() as connection:
        for statement in SQLITE_SCHEMA.split(";"):
            if statement.strip():
                connection.execute(text(statement))
    with Session(engine) as session:
        for index, destination_id in enumerate(DESTINATION_IDS, start=1):
            seed_destination(session, destination_id, index)
        session.commit()
    return engine


def seed_destination(session: Session, destination_id: str, index: int) -> None:
    """Insert a destination whose monthly values are month + index (temp) and month (rain)."""
    session.execute(
        text(
            "insert into destinations (id, slug, city, country, primary_category, description) "
            "values (:id, :slug, :city, 'Testland', 'beach_seaside', 'A test destination.')"
        ),
        {"id": destination_id, "slug": f"city-{index}", "city": f"City {index}"},
    )
    features: dict[str, Any] = {column: 0.1 * index for column in SCORE_COLUMNS}
    features |= {
        "destination_id": destination_id,
        "crowding_index": 0.4,
        "indicative_daily_cost_eur": 100,
        "accommodation_economy_eur": 40,
        "accommodation_standard_eur": 60,
        "accommodation_premium_eur": 90,
        "daily_food_eur": 30,
        "daily_local_transport_eur": 10,
    }
    session.execute(
        text(
            f"insert into destination_features ({', '.join(features)}) "
            f"values ({', '.join(f':{name}' for name in features)})"
        ),
        features,
    )
    session.execute(
        text(
            "insert into destination_monthly_climate "
            "(destination_id, month, avg_temp_c, rainy_days) "
            "values (:destination_id, :month, :temp, :rain)"
        ),
        [
            {"destination_id": destination_id, "month": month, "temp": month + index, "rain": month}
            for month in range(1, 13)
        ],
    )


def seed_profile(session: Session, user_id: str, *, completed: bool = True) -> None:
    """Insert a travel profile; an incomplete one has no scores or preferences."""
    if not completed:
        session.execute(
            text("insert into user_profiles (user_id) values (:user_id)"), {"user_id": user_id}
        )
        return
    values: dict[str, Any] = {
        column: round(0.1 * position, 1) for position, column in enumerate(SCORE_COLUMNS, start=1)
    }
    values |= {
        "user_id": user_id,
        "onboarding_completed": True,
        "questionnaire_version": 1,
        "profile_revision": 3,
        "travel_pace": "balanced",
        "climate_preference": "warm",
        "comfort_preference": "standard",
        "preferred_environment": "mixed",
        "crowd_tolerance": "medium",
        "planning_style": "flexible",
        "completed_at": "2026-12-01T10:00:00+00:00",
    }
    session.execute(
        text(
            f"insert into user_profiles ({', '.join(values)}) "
            f"values ({', '.join(f':{name}' for name in values)})"
        ),
        values,
    )


def seed_rating(
    session: Session,
    user_id: str,
    destination_id: str,
    answer: str,
    *,
    stars: int | None = None,
    season: str | None = None,
    top_rank: int | None = None,
) -> None:
    session.execute(
        text(
            "insert into destination_ratings "
            "(user_id, destination_id, answer, stars, season, top_rank) "
            "values (:user_id, :destination_id, :answer, :stars, :season, :top_rank)"
        ),
        {
            "user_id": user_id,
            "destination_id": destination_id,
            "answer": answer,
            "stars": stars,
            "season": season,
            "top_rank": top_rank,
        },
    )
