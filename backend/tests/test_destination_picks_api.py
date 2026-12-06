"""Integration tests for saving the three lists of destination picks (VOY-143)."""

import time
from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.database import get_db
from app.main import app
from tests.fixtures.destination_rating_test_data import (
    DESTINATION_IDS,
    create_rating_engine,
    seed_destination,
    seed_profile,
    seed_rating,
)

SUPABASE_URL = "https://test-project.supabase.co"
JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"
PICKS = "/api/v1/profile/destination-picks"
RATINGS = "/api/v1/profile/destination-ratings"

# 6 destinations from the shared fixture plus 15 more: 21 in the catalog.
EXTRA_IDS = tuple(f"{index:08x}-0000-4000-8000-0000000000aa" for index in range(7, 22))
ALL_IDS = (*DESTINATION_IDS, *EXTRA_IDS)
TOP = list(ALL_IDS[0:5])
LIKED = list(ALL_IDS[5:10])
LEAST = list(ALL_IDS[10:15])
UNPICKED = list(ALL_IDS[15:])


def _auth_headers(user_id: str) -> dict[str, str]:
    now = int(time.time())
    token = jwt.encode(
        {
            "sub": user_id,
            "aud": "authenticated",
            "role": "authenticated",
            "iss": f"{SUPABASE_URL}/auth/v1",
            "iat": now,
            "exp": now + 3600,
            "email": f"{user_id}@example.com",
        },
        JWT_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def session_factory(monkeypatch) -> Iterator[sessionmaker[Session]]:
    monkeypatch.setattr(settings, "supabase_url", SUPABASE_URL)
    monkeypatch.setattr(settings, "supabase_jwt_secret", JWT_SECRET)
    engine = create_rating_engine()
    with Session(engine) as session:
        for index, destination_id in enumerate(EXTRA_IDS, start=7):
            seed_destination(session, destination_id, index)
        session.commit()
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def _override_get_db() -> Iterator[Session]:
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield factory
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


class Traveler:
    """Signed-in user with shortcuts for the picks endpoints."""

    def __init__(self, factory: sessionmaker[Session], *, completed: bool = True) -> None:
        self.user_id = str(uuid4())
        self._factory = factory
        self._client = TestClient(app, raise_server_exceptions=False)
        self._client.headers.update(_auth_headers(self.user_id))
        with factory() as session:
            seed_profile(session, self.user_id, completed=completed)
            session.commit()

    def put_picks(self, top: list[str], liked: list[str], least: list[str]) -> Any:
        return self._client.put(PICKS, json={"top": top, "liked": liked, "least": least})

    def save(self, top: list[str], liked: list[str], least: list[str]) -> dict[str, Any]:
        response = self.put_picks(top, liked, least)
        assert response.status_code == 200, response.text
        return response.json()

    def picks(self) -> dict[str, Any]:
        response = self._client.get(PICKS)
        assert response.status_code == 200, response.text
        return response.json()

    def ratings(self) -> dict[str, tuple[str, int | None, str | None, int | None]]:
        body = self._client.get(RATINGS).json()
        return {
            r["destination_id"]: (r["answer"], r["stars"], r["season"], r["top_rank"])
            for r in body["ratings"]
        }

    def profile(self) -> dict[str, Any]:
        return self._client.get("/api/v1/profile").json()

    def examples(self) -> list[dict[str, Any]]:
        with self._factory() as session:
            rows = session.execute(
                text("select * from ml_destination_examples where user_id = :u order by id"),
                {"u": self.user_id},
            ).mappings()
            return [dict(row) for row in rows]

    def labels_since(self, since: int) -> dict[str, tuple[str, int | None, int | None]]:
        rows = self.examples()[since:]
        result = {r["destination_id"]: (r["answer"], r["top_rank"], r["label"]) for r in rows}
        assert len(result) == len(rows), "A destination received more than one example."
        return result

    def seed(self, destination_id: str, answer: str, **extra: Any) -> None:
        with self._factory() as session:
            seed_rating(session, self.user_id, destination_id, answer, **extra)
            session.commit()


@pytest.fixture
def traveler(session_factory) -> Traveler:
    return Traveler(session_factory)


def _expected_labels() -> dict[str, tuple[str, int | None, int | None]]:
    labels = {
        d: ("want_to_go", rank, label)
        for rank, (d, label) in enumerate(zip(TOP, (100, 96, 92, 88, 84), strict=True), start=1)
    }
    labels |= {d: ("want_to_go", None, 65) for d in LIKED}
    labels |= {d: ("not_for_me", None, 15) for d in LEAST}
    return labels


def test_endpoints_require_authentication(session_factory) -> None:
    client = TestClient(app)
    assert client.get(PICKS).status_code == 401
    assert client.put(PICKS, json={"top": TOP, "liked": LIKED, "least": LEAST}).status_code == 401


def test_new_profile_has_no_picks(traveler) -> None:
    assert traveler.profile()["destination_picks_completed"] is False
    assert traveler.picks() == {"completed": False, "top": [], "liked": [], "least": []}


def test_valid_save_stores_fifteen_answers_and_sets_the_flag(traveler) -> None:
    body = traveler.save(TOP, LIKED, LEAST)
    assert body["completed"] is True
    assert body["top"] == TOP
    assert set(body["liked"]) == set(LIKED)
    assert set(body["least"]) == set(LEAST)

    assert traveler.picks() == body
    assert traveler.profile()["destination_picks_completed"] is True

    ratings = traveler.ratings()
    assert len(ratings) == 15
    for rank, destination_id in enumerate(TOP, start=1):
        assert ratings[destination_id] == ("want_to_go", None, None, rank)
    for destination_id in LIKED:
        assert ratings[destination_id] == ("want_to_go", None, None, None)
    for destination_id in LEAST:
        assert ratings[destination_id] == ("not_for_me", None, None, None)

    assert traveler.labels_since(0) == _expected_labels()
    assert {row["label_version"] for row in traveler.examples()} == {1}


def test_saving_the_same_picks_again_adds_no_examples(traveler) -> None:
    traveler.save(TOP, LIKED, LEAST)
    before = len(traveler.examples())
    traveler.save(TOP, LIKED, LEAST)
    assert len(traveler.examples()) == before


def test_replacing_one_favourite_changes_only_it_and_the_replaced_one(traveler) -> None:
    traveler.save(TOP, LIKED, LEAST)
    before = len(traveler.examples())
    new_top = [*TOP[:2], UNPICKED[0], *TOP[3:]]

    body = traveler.save(new_top, LIKED, LEAST)
    assert body["top"] == new_top
    assert traveler.labels_since(before) == {
        UNPICKED[0]: ("want_to_go", 3, 92),
        TOP[2]: ("no_opinion", None, None),
    }
    assert traveler.ratings()[TOP[2]] == ("no_opinion", None, None, None)


def test_reordering_the_top_changes_only_the_moved_destinations(traveler) -> None:
    traveler.save(TOP, LIKED, LEAST)
    before = len(traveler.examples())
    swapped = [TOP[1], TOP[0], *TOP[2:]]
    assert traveler.save(swapped, LIKED, LEAST)["top"] == swapped
    assert traveler.labels_since(before) == {
        TOP[1]: ("want_to_go", 1, 100),
        TOP[0]: ("want_to_go", 2, 96),
    }


def test_moving_a_destination_between_lists(traveler) -> None:
    traveler.save(TOP, LIKED, LEAST)
    before = len(traveler.examples())
    liked = [LEAST[0], *LIKED[1:]]
    least = [LIKED[0], *LEAST[1:]]
    traveler.save(TOP, liked, least)
    assert traveler.labels_since(before) == {
        LEAST[0]: ("want_to_go", None, 65),
        LIKED[0]: ("not_for_me", None, 15),
    }


def test_older_answers_are_replaced_not_mixed_in(traveler) -> None:
    traveler.seed(UNPICKED[0], "visited", stars=4, season="summer", top_rank=1)
    traveler.seed(UNPICKED[1], "want_to_go", top_rank=2)
    traveler.seed(UNPICKED[2], "not_for_me")
    traveler.seed(TOP[0], "visited", stars=2, season="winter", top_rank=3)
    traveler.seed(LIKED[0], "want_to_go", top_rank=4)
    traveler.seed(LEAST[0], "not_for_me")

    before_picks = traveler.picks()
    assert before_picks["completed"] is False
    assert before_picks["top"] == [UNPICKED[0], UNPICKED[1], TOP[0], LIKED[0]]
    assert before_picks["liked"] == before_picks["least"] == []

    traveler.save(TOP, LIKED, LEAST)
    ratings = traveler.ratings()
    assert len(ratings) == 18
    for destination_id in UNPICKED[:3]:
        assert ratings[destination_id] == ("no_opinion", None, None, None)
    assert ratings[TOP[0]] == ("want_to_go", None, None, 1)
    assert ratings[LIKED[0]] == ("want_to_go", None, None, None)

    added = traveler.labels_since(0)
    # LEAST[0] was already not_for_me, so it gets no new example.
    assert LEAST[0] not in added
    assert len(added) == 17
    assert added[UNPICKED[0]] == ("no_opinion", None, None)
    assert added[TOP[0]] == ("want_to_go", 1, 100)


@pytest.mark.parametrize(
    "body",
    [
        {"top": TOP[:4], "liked": LIKED, "least": LEAST},
        {"top": TOP, "liked": [*LIKED, UNPICKED[0]], "least": LEAST},
        {"top": TOP, "liked": LIKED, "least": []},
        {"top": TOP, "liked": LIKED},
        {"top": [TOP[0], *TOP[:4]], "liked": LIKED, "least": LEAST},
        {"top": TOP, "liked": [TOP[0], *LIKED[1:]], "least": LEAST},
        {"top": TOP, "liked": LIKED, "least": [LIKED[0], *LEAST[1:]]},
        {"top": [*TOP[:4], "paris"], "liked": LIKED, "least": LEAST},
        {"top": TOP, "liked": LIKED, "least": LEAST, "user_id": str(uuid4())},
    ],
)
def test_malformed_picks_are_rejected_and_change_nothing(traveler, body) -> None:
    traveler.save(TOP, LIKED, LEAST)
    before = (traveler.ratings(), len(traveler.examples()))

    response = traveler._client.put(PICKS, json=body)
    assert response.status_code == 422
    assert response.json()["error"] == "validation_error"
    assert (traveler.ratings(), len(traveler.examples())) == before


def test_unknown_and_inactive_destinations_are_rejected(session_factory, traveler) -> None:
    unknown = str(uuid4())
    response = traveler.put_picks(TOP, LIKED, [*LEAST[:4], unknown])
    assert response.status_code == 422
    assert [d["field"] for d in response.json()["details"]] == ["least.4"]

    with session_factory() as session:
        session.execute(text("update destinations set active = 0 where id = :id"), {"id": TOP[2]})
        session.commit()
    response = traveler.put_picks(TOP, LIKED, LEAST)
    assert response.status_code == 422
    assert [d["field"] for d in response.json()["details"]] == ["top.2"]

    assert traveler.ratings() == {}
    assert traveler.examples() == []
    assert traveler.profile()["destination_picks_completed"] is False


def test_incomplete_questionnaire_is_rejected(session_factory) -> None:
    traveler = Traveler(session_factory, completed=False)
    assert traveler._client.get(PICKS).status_code == 409
    response = traveler.put_picks(TOP, LIKED, LEAST)
    assert response.status_code == 409
    assert response.json()["error"] == "conflict"
    assert traveler.examples() == []


def test_failed_example_rolls_back_everything(session_factory, traveler) -> None:
    with session_factory() as session:
        session.execute(
            text("delete from destination_monthly_climate where destination_id = :id"),
            {"id": LEAST[4]},
        )
        session.commit()
    assert traveler.put_picks(TOP, LIKED, LEAST).status_code == 503
    assert traveler.ratings() == {}
    assert traveler.examples() == []
    assert traveler.profile()["destination_picks_completed"] is False


def test_completion_time_is_kept_on_later_saves(session_factory, traveler) -> None:
    def completed_at() -> Any:
        with session_factory() as session:
            return session.execute(
                text("select destination_picks_completed_at from user_profiles where user_id = :u"),
                {"u": traveler.user_id},
            ).scalar()

    traveler.save(TOP, LIKED, LEAST)
    first = completed_at()
    assert first is not None
    traveler.save(list(reversed(TOP)), LIKED, LEAST)
    assert completed_at() == first


def test_users_do_not_share_picks(session_factory, traveler) -> None:
    other = Traveler(session_factory)
    traveler.save(TOP, LIKED, LEAST)
    assert other.picks()["completed"] is False
    assert other.ratings() == {}


def test_migration_adds_the_flag_column() -> None:
    from pathlib import Path

    migration = (
        Path(__file__).resolve().parents[2]
        / "supabase"
        / "migrations"
        / "20261207120000_add_user_profiles_destination_picks_completed_at.sql"
    )
    sql = migration.read_text(encoding="utf-8")
    assert "add column if not exists destination_picks_completed_at timestamptz" in sql
