"""Unit tests for label version 1 and the training example writer (VOY-135)."""

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.repositories.ml_example_repository import (
    EXAMPLE_COLUMNS,
    MlExampleWriteError,
    append_training_examples,
)
from app.services.destination_labels import DestinationLabel, compute_destination_label
from tests.fixtures.destination_rating_test_data import (
    DESTINATION_IDS,
    SCORE_COLUMNS,
    create_rating_engine,
    seed_profile,
    seed_rating,
)

MIGRATION_PATH = (
    Path(__file__).resolve().parents[2]
    / "supabase"
    / "migrations"
    / "20261202233000_create_destination_ratings_and_ml_examples.sql"
)

TOP_LABELS = [(1, 100), (2, 96), (3, 92), (4, 88), (5, 84)]


@pytest.mark.parametrize(
    ("answer", "stars"), [("visited", 1), ("visited", 5), ("want_to_go", None)]
)
@pytest.mark.parametrize(("rank", "label"), TOP_LABELS)
def test_top_rank_takes_precedence_over_the_answer(answer, stars, rank, label) -> None:
    assert compute_destination_label(answer, stars, rank) == DestinationLabel(label, 1.0, "top5", 1)


@pytest.mark.parametrize(("stars", "label"), [(1, 10), (2, 30), (3, 50), (4, 70), (5, 85)])
def test_visited_outside_the_top_five_uses_stars(stars, label) -> None:
    expected = DestinationLabel(label, 1.0, "visit", 1)
    assert compute_destination_label("visited", stars, None) == expected


@pytest.mark.parametrize(("answer", "label"), [("want_to_go", 65), ("not_for_me", 15)])
def test_wish_answers_have_half_weight(answer, label) -> None:
    expected = DestinationLabel(label, 0.5, "wish", 1)
    assert compute_destination_label(answer, None, None) == expected


def test_no_opinion_is_unlabeled_but_versioned() -> None:
    expected = DestinationLabel(None, None, None, 1)
    assert compute_destination_label("no_opinion", None, None) == expected


@pytest.mark.parametrize(
    ("answer", "stars", "rank"),
    [
        ("visited", None, None),
        ("visited", 0, None),
        ("visited", 6, None),
        ("want_to_go", None, 0),
        ("want_to_go", None, 6),
        ("loved_it", None, None),
    ],
)
def test_unsupported_responses_are_rejected(answer, stars, rank) -> None:
    with pytest.raises(ValueError):
        compute_destination_label(answer, stars, rank)


@pytest.fixture
def session() -> Iterator[Session]:
    engine = create_rating_engine()
    with Session(engine) as db:
        yield db
    engine.dispose()


@pytest.fixture
def user_id(session: Session) -> UUID:
    user = uuid4()
    seed_profile(session, str(user))
    return user


def _examples(session: Session) -> list[dict[str, Any]]:
    rows = session.execute(text("select * from ml_destination_examples order by id")).mappings()
    return [dict(row) for row in rows]


def _append(session: Session, user_id: UUID, *destination_ids: str) -> int:
    return append_training_examples(session, user_id, [UUID(value) for value in destination_ids])


def test_example_columns_match_the_migration() -> None:
    sql = MIGRATION_PATH.read_text(encoding="utf-8")
    table = re.search(r"create table public\.ml_destination_examples \((.*?)\n\);", sql, re.DOTALL)
    assert table is not None
    columns = set(
        re.findall(
            r"^    ([a-z_0-9]+)\s+(?:bigint|timestamptz|uuid|integer|smallint|text|numeric)",
            table.group(1),
            re.MULTILINE,
        )
    )
    for migration in sorted(MIGRATION_PATH.parent.glob("*.sql")):
        if migration.name <= MIGRATION_PATH.name:
            continue
        alter_blocks = re.findall(
            r"alter table public\.ml_destination_examples\b(.*?);",
            migration.read_text(encoding="utf-8"),
            re.DOTALL | re.IGNORECASE,
        )
        for block in alter_blocks:
            dropped = re.findall(
                r"drop column(?:\s+if exists)?\s+([a-z_0-9]+)", block, re.IGNORECASE
            )
            columns -= set(dropped)
    assert columns - {"id", "created_at"} == set(EXAMPLE_COLUMNS)
    assert len(EXAMPLE_COLUMNS) == len(set(EXAMPLE_COLUMNS))


def test_writer_copies_profile_catalog_and_response(session, user_id) -> None:
    destination = DESTINATION_IDS[1]
    seed_rating(session, str(user_id), destination, "visited", stars=4, season="summer", top_rank=2)

    assert _append(session, user_id, destination) == 1

    (example,) = _examples(session)
    assert example["user_id"] == str(user_id)
    assert (example["profile_revision"], example["questionnaire_version"]) == (3, 1)
    for position, column in enumerate(SCORE_COLUMNS, start=1):
        assert example[f"user_{column}"] == pytest.approx(0.1 * position)
        assert example[f"dest_{column}"] == pytest.approx(0.2)
    assert [
        example[f"user_{name}"]
        for name in (
            "travel_pace",
            "climate_preference",
            "comfort_preference",
            "crowd_tolerance",
        )
    ] == ["balanced", "warm", "standard", "medium"]
    assert (example["destination_id"], example["destination_slug"]) == (destination, "city-2")
    assert example["dest_primary_category"] == "beach_seaside"
    assert example["dest_crowding_index"] == 0.4
    assert [
        example[f"dest_{name}"]
        for name in (
            "indicative_daily_cost_eur",
            "accommodation_economy_eur",
            "accommodation_standard_eur",
            "accommodation_premium_eur",
            "daily_food_eur",
            "daily_local_transport_eur",
        )
    ] == [100, 40, 60, 90, 30, 10]
    assert (example["dest_year_avg_temp_c"], example["dest_year_avg_rainy_days"]) == (8.5, 6.5)
    assert (example["answer"], example["stars"]) == ("visited", 4)
    assert (example["season"], example["top_rank"]) == ("summer", 2)
    assert (example["label"], example["sample_weight"]) == (96, 1.0)
    assert (example["label_source"], example["label_version"]) == ("top5", 1)


@pytest.mark.parametrize(
    ("season", "average_month"),
    [("spring", 4), ("summer", 7), ("autumn", 10), ("winter", 5)],
)
def test_season_values_average_its_three_months(session, user_id, season, average_month) -> None:
    # Winter is December, January and February: (12 + 1 + 2) / 3 = 5.
    destination = DESTINATION_IDS[0]
    seed_rating(session, str(user_id), destination, "visited", stars=3, season=season)
    _append(session, user_id, destination)

    (example,) = _examples(session)
    assert example["season_avg_temp_c"] == average_month + 1
    assert example["season_avg_rainy_days"] == average_month


def test_season_values_are_null_without_a_season(session, user_id) -> None:
    seed_rating(session, str(user_id), DESTINATION_IDS[0], "visited", stars=3)
    _append(session, user_id, DESTINATION_IDS[0])

    (example,) = _examples(session)
    assert example["season_avg_temp_c"] is None
    assert example["season_avg_rainy_days"] is None


def test_changing_to_no_opinion_adds_an_unlabeled_row_and_keeps_the_old_one(
    session, user_id
) -> None:
    destination = DESTINATION_IDS[0]
    seed_rating(session, str(user_id), destination, "want_to_go")
    _append(session, user_id, destination)
    session.execute(text("update destination_ratings set answer = 'no_opinion'"))
    _append(session, user_id, destination)

    first, newest = _examples(session)
    assert (first["answer"], first["label"]) == ("want_to_go", 65)
    assert newest["answer"] == "no_opinion"
    assert (newest["label"], newest["sample_weight"], newest["label_source"]) == (None, None, None)
    assert newest["label_version"] == 1


def test_writer_appends_one_row_per_distinct_destination(session, user_id) -> None:
    for destination in DESTINATION_IDS[:3]:
        seed_rating(session, str(user_id), destination, "want_to_go")

    assert _append(session, user_id, *DESTINATION_IDS[:3], DESTINATION_IDS[0]) == 3
    assert _append(session, user_id) == 0
    assert [row["destination_id"] for row in _examples(session)] == list(DESTINATION_IDS[:3])


def test_writer_leaves_the_commit_to_the_caller(session, user_id) -> None:
    seed_rating(session, str(user_id), DESTINATION_IDS[0], "want_to_go")
    session.commit()

    _append(session, user_id, DESTINATION_IDS[0])
    session.rollback()

    assert _examples(session) == []


def test_writer_requires_a_completed_profile(session) -> None:
    user = uuid4()
    seed_profile(session, str(user), completed=False)
    seed_rating(session, str(user), DESTINATION_IDS[0], "want_to_go")
    with pytest.raises(MlExampleWriteError):
        _append(session, user, DESTINATION_IDS[0])


def test_writer_adds_nothing_when_one_destination_is_not_rated(session, user_id) -> None:
    seed_rating(session, str(user_id), DESTINATION_IDS[0], "want_to_go")
    with pytest.raises(MlExampleWriteError):
        _append(session, user_id, DESTINATION_IDS[0], DESTINATION_IDS[1])
    assert _examples(session) == []


def test_writer_rejects_incomplete_climate_data(session, user_id) -> None:
    seed_rating(session, str(user_id), DESTINATION_IDS[0], "want_to_go")
    session.execute(text("delete from destination_monthly_climate where month = 6"))
    with pytest.raises(MlExampleWriteError):
        _append(session, user_id, DESTINATION_IDS[0])


def test_writer_rejects_missing_catalog_features(session, user_id) -> None:
    seed_rating(session, str(user_id), DESTINATION_IDS[0], "want_to_go")
    session.execute(text("delete from destination_features"))
    with pytest.raises(MlExampleWriteError):
        _append(session, user_id, DESTINATION_IDS[0])


def test_rated_destination_with_examples_cannot_be_deleted(session, user_id) -> None:
    seed_rating(session, str(user_id), DESTINATION_IDS[0], "want_to_go")
    _append(session, user_id, DESTINATION_IDS[0])
    with pytest.raises(IntegrityError):
        session.execute(text("delete from destinations where id = :id"), {"id": DESTINATION_IDS[0]})
