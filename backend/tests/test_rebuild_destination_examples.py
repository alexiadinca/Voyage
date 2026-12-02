"""Tests for the ML destination example rebuild script (VOY-135)."""

from collections.abc import Iterator
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.ml.rebuild_destination_examples import REBUILT_COLUMNS, rebuild_examples
from app.repositories.ml_example_repository import MlExampleWriteError, append_training_examples
from app.services import destination_labels
from tests.fixtures.destination_rating_test_data import (
    DESTINATION_IDS,
    create_rating_engine,
    seed_profile,
    seed_rating,
)

A, B, C, D = DESTINATION_IDS[:4]


@pytest.fixture
def session() -> Iterator[Session]:
    """Four examples of one user: a seasonal visit, a ranked wish, a refusal and no opinion."""
    engine = create_rating_engine()
    with Session(engine) as db:
        user = uuid4()
        seed_profile(db, str(user))
        seed_rating(db, str(user), A, "visited", stars=4, season="winter")
        seed_rating(db, str(user), B, "want_to_go", top_rank=1)
        seed_rating(db, str(user), C, "not_for_me")
        seed_rating(db, str(user), D, "no_opinion")
        append_training_examples(db, user, [UUID(value) for value in (A, B, C, D)])
        # The current state moves on, so only the stored response can produce the old labels.
        db.execute(text("update destination_ratings set top_rank = null"))
        db.execute(text("update user_profiles set culture_score = 0.99, profile_revision = 9"))
        db.commit()
        yield db
    engine.dispose()


def _rows(session: Session) -> dict[str, dict[str, Any]]:
    rows = session.execute(text("select * from ml_destination_examples order by id")).mappings()
    return {row["destination_id"]: dict(row) for row in rows}


def _correct_catalog(session: Session) -> None:
    session.execute(
        text(
            "update destination_features set culture_score = 0.77, crowding_index = 0.9, "
            "indicative_daily_cost_eur = 123.45 where destination_id = :id"
        ),
        {"id": A},
    )
    session.execute(
        text("update destinations set slug = 'renamed' where id = :id"),
        {"id": A},
    )
    session.execute(
        text(
            "update destination_monthly_climate set avg_temp_c = avg_temp_c + 3 "
            "where destination_id = :id and month = 1"
        ),
        {"id": A},
    )
    session.commit()


def test_unchanged_catalog_changes_nothing(session) -> None:
    before = _rows(session)
    result = rebuild_examples(session, apply=True)
    assert (result.total, result.changed) == (4, 0)
    assert _rows(session) == before


def test_catalog_and_seasonal_values_are_refreshed_and_the_rest_is_preserved(session) -> None:
    before = _rows(session)
    _correct_catalog(session)

    result = rebuild_examples(session, apply=True)
    after = _rows(session)

    assert (result.total, result.changed) == (4, 1)
    assert after[A]["dest_culture_score"] == 0.77
    assert after[A]["dest_crowding_index"] == 0.9
    assert after[A]["dest_indicative_daily_cost_eur"] == 123.45
    assert after[A]["destination_slug"] == "renamed"
    assert after[A]["dest_year_avg_temp_c"] == before[A]["dest_year_avg_temp_c"] + 0.25
    assert after[A]["season_avg_temp_c"] == before[A]["season_avg_temp_c"] + 1
    for destination, row in before.items():
        kept = {key: value for key, value in row.items() if key not in REBUILT_COLUMNS}
        assert {key: after[destination][key] for key in kept} == kept
    assert {key: row for key, row in after.items() if key != A} == {
        key: row for key, row in before.items() if key != A
    }


def test_rebuild_is_repeatable(session) -> None:
    _correct_catalog(session)
    assert rebuild_examples(session, apply=True).changed == 1
    assert rebuild_examples(session, apply=True).changed == 0


def test_preview_writes_nothing(session) -> None:
    before = _rows(session)
    _correct_catalog(session)
    result = rebuild_examples(session, apply=False)
    assert result.changed == 1
    assert result.changed_columns["dest_culture_score"] == 1
    assert _rows(session) == before


def test_labels_are_recomputed_from_the_stored_response(session) -> None:
    expected = _rows(session)
    session.execute(
        text(
            "update ml_destination_examples set label = 1, sample_weight = 0.1, "
            "label_source = 'wish', label_version = 7"
        )
    )
    session.commit()

    assert rebuild_examples(session, apply=True).changed == 4
    assert _rows(session) == expected
    assert {key: row["label"] for key, row in expected.items()} == {A: 70, B: 100, C: 15, D: None}


def test_a_new_label_rule_reaches_existing_rows(session, monkeypatch) -> None:
    monkeypatch.setitem(destination_labels._WISH_LABELS, "not_for_me", 5)
    result = rebuild_examples(session, apply=True)
    assert result.changed == 1
    assert _rows(session)[C]["label"] == 5


def test_seasonal_values_stay_null_without_a_season(session) -> None:
    rebuild_examples(session, apply=True)
    assert _rows(session)[B]["season_avg_temp_c"] is None


def test_incomplete_catalog_rolls_everything_back(session) -> None:
    before = _rows(session)
    _correct_catalog(session)
    session.execute(
        text("delete from destination_monthly_climate where destination_id = :id and month = 5"),
        {"id": D},
    )
    session.commit()
    with pytest.raises(MlExampleWriteError):
        rebuild_examples(session, apply=True)
    assert _rows(session) == before


def test_empty_table(session) -> None:
    session.execute(text("delete from ml_destination_examples"))
    session.commit()
    result = rebuild_examples(session, apply=True)
    assert (result.total, result.changed) == (0, 0)
