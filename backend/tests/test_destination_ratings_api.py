"""Integration tests for the destination ratings API (VOY-135)."""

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
from app.services.questionnaire import CURRENT_QUESTIONNAIRE_VERSION, load_questionnaire
from tests.fixtures.destination_rating_test_data import (
    DESTINATION_IDS,
    create_rating_engine,
    seed_profile,
)

SUPABASE_URL = "https://test-project.supabase.co"
JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"
BASE = "/api/v1/profile/destination-ratings"
A, B, C, D, E, F = DESTINATION_IDS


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
    """Signed-in user with shortcuts for the rating endpoints."""

    def __init__(self, factory: sessionmaker[Session], *, completed: bool = True) -> None:
        self.user_id = str(uuid4())
        self._factory = factory
        self._client = TestClient(app, raise_server_exceptions=False)
        self._client.headers.update(_auth_headers(self.user_id))
        with factory() as session:
            seed_profile(session, self.user_id, completed=completed)
            session.commit()

    def get(self) -> Any:
        return self._client.get(BASE)

    def put(self, destination: str, body: dict[str, Any]) -> Any:
        return self._client.put(f"{BASE}/{destination}", json=body)

    def rate(self, destination: str, answer: str, **extra: Any) -> dict[str, Any]:
        response = self.put(destination, {"answer": answer, **extra})
        assert response.status_code == 200, response.text
        return response.json()

    def put_top(self, *destinations: str) -> Any:
        return self._client.put(f"{BASE}/top", json={"destination_ids": list(destinations)})

    def top(self, *destinations: str) -> list[str]:
        response = self.put_top(*destinations)
        assert response.status_code == 200, response.text
        return response.json()["top_destination_ids"]

    def examples(self) -> list[dict[str, Any]]:
        with self._factory() as session:
            rows = session.execute(
                text("select * from ml_destination_examples where user_id = :u order by id"),
                {"u": self.user_id},
            ).mappings()
            return [dict(row) for row in rows]

    def new_examples(self, since: int) -> dict[str, tuple[str, int | None, int | None]]:
        rows = self.examples()[since:]
        result = {
            row["destination_id"]: (row["answer"], row["top_rank"], row["label"]) for row in rows
        }
        assert len(result) == len(rows), "A destination received more than one example."
        return result


@pytest.fixture
def traveler(session_factory) -> Traveler:
    return Traveler(session_factory)


@pytest.fixture
def ranked(traveler) -> Traveler:
    """A traveler whose five wanted destinations are ranked A to E; F is wanted but unranked."""
    for destination in DESTINATION_IDS:
        traveler.rate(destination, "want_to_go")
    assert traveler.top(A, B, C, D, E) == [A, B, C, D, E]
    return traveler


def test_endpoints_require_authentication(session_factory) -> None:
    client = TestClient(app)
    assert client.get(BASE).status_code == 401
    assert client.put(f"{BASE}/{A}", json={"answer": "no_opinion"}).status_code == 401
    assert client.put(f"{BASE}/top", json={"destination_ids": []}).status_code == 401


def test_endpoints_require_completed_onboarding(session_factory) -> None:
    traveler = Traveler(session_factory, completed=False)
    for response in (
        traveler.get(),
        traveler.put(A, {"answer": "want_to_go"}),
        traveler.put_top(),
    ):
        assert response.status_code == 409
        assert response.json()["error"] == "conflict"
    assert traveler.examples() == []


def test_new_user_has_no_ratings(traveler) -> None:
    assert traveler.get().json() == {"ratings": [], "top_destination_ids": []}


def test_ratings_persist_after_signing_back_in(ranked) -> None:
    ranked.rate(F, "visited", stars=4, season="autumn")

    # A new client with a newly issued token, as after a new sign-in.
    body = TestClient(app).get(BASE, headers=_auth_headers(ranked.user_id)).json()
    assert body["top_destination_ids"] == [A, B, C, D, E]
    assert len(body["ratings"]) == 6
    assert next(r for r in body["ratings"] if r["destination_id"] == F) == {
        "destination_id": F,
        "answer": "visited",
        "stars": 4,
        "season": "autumn",
        "top_rank": None,
    }


def test_users_do_not_share_ratings(session_factory, ranked) -> None:
    other = Traveler(session_factory)
    assert other.get().json()["ratings"] == []
    other.rate(A, "want_to_go")
    assert other.top(A) == [A]
    assert ranked.get().json()["top_destination_ids"] == [A, B, C, D, E]


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"answer": "loved_it"},
        {"answer": "visited"},
        {"answer": "visited", "stars": None},
        {"answer": "visited", "stars": 0},
        {"answer": "visited", "stars": 6},
        {"answer": "visited", "stars": 4.5},
        {"answer": "visited", "stars": "4"},
        {"answer": "visited", "stars": True},
        {"answer": "visited", "stars": 4, "season": "monsoon"},
        {"answer": "want_to_go", "top_rank": 1},
        {"answer": "want_to_go", "user_id": "11111111-1111-4111-8111-111111111111"},
    ],
)
def test_invalid_answers_are_rejected(traveler, body) -> None:
    assert traveler.put(A, body).status_code == 422
    assert traveler.get().json()["ratings"] == []
    assert traveler.examples() == []


def test_invalid_destination_ids_are_rejected(session_factory, traveler) -> None:
    assert traveler.put(str(uuid4()), {"answer": "want_to_go"}).status_code == 404
    assert traveler.put("paris", {"answer": "want_to_go"}).status_code == 422
    with session_factory() as session:
        session.execute(text("update destinations set active = 0 where id = :id"), {"id": B})
        session.commit()
    assert traveler.put(B, {"answer": "want_to_go"}).status_code == 404
    assert traveler.examples() == []


@pytest.mark.parametrize("answer", ["want_to_go", "not_for_me", "no_opinion"])
def test_leaving_visited_clears_stars_and_season(traveler, answer) -> None:
    traveler.rate(A, "visited", stars=5, season="summer")
    # Stale values sent by the client are cleared as well.
    (rating,) = traveler.rate(A, answer, stars=5, season="summer")["ratings"]
    assert (rating["answer"], rating["stars"], rating["season"]) == (answer, None, None)

    example = traveler.examples()[-1]
    assert (example["stars"], example["season"]) == (None, None)
    assert example["season_avg_temp_c"] is None


def test_omitting_the_season_clears_it(traveler) -> None:
    traveler.rate(A, "visited", stars=5, season="summer")
    (rating,) = traveler.rate(A, "visited", stars=5)["ratings"]
    assert rating["season"] is None
    assert len(traveler.examples()) == 2


def test_each_change_appends_one_example_and_repeats_append_none(traveler) -> None:
    traveler.rate(A, "visited", stars=3)
    traveler.rate(A, "visited", stars=3)
    traveler.rate(A, "visited", stars=4)
    traveler.rate(A, "no_opinion")
    traveler.rate(A, "no_opinion")
    assert [(e["answer"], e["stars"], e["label"]) for e in traveler.examples()] == [
        ("visited", 3, 50),
        ("visited", 4, 70),
        ("no_opinion", None, None),
    ]


def test_setting_the_top_appends_an_example_for_each_ranked_destination(traveler) -> None:
    for destination in (A, B, C):
        traveler.rate(destination, "want_to_go")
    traveler.top(C, A)
    assert traveler.new_examples(3) == {
        C: ("want_to_go", 1, 100),
        A: ("want_to_go", 2, 96),
    }


def test_repeating_the_top_appends_nothing(ranked) -> None:
    before = len(ranked.examples())
    ranked.top(A, B, C, D, E)
    assert len(ranked.examples()) == before


def test_swapping_ranks_appends_only_the_swapped_destinations(ranked) -> None:
    before = len(ranked.examples())
    assert ranked.top(B, A, C, D, E) == [B, A, C, D, E]
    assert ranked.new_examples(before) == {
        B: ("want_to_go", 1, 100),
        A: ("want_to_go", 2, 96),
    }


def test_reversing_and_replacing_ranks(ranked) -> None:
    assert ranked.top(E, D, C, B, A) == [E, D, C, B, A]
    before = len(ranked.examples())
    assert ranked.top(F, E, D, C, B) == [F, E, D, C, B]
    assert ranked.new_examples(before) == {
        F: ("want_to_go", 1, 100),
        E: ("want_to_go", 2, 96),
        D: ("want_to_go", 3, 92),
        C: ("want_to_go", 4, 88),
        B: ("want_to_go", 5, 84),
        A: ("want_to_go", None, 65),
    }


def test_removing_from_the_top_covers_removed_and_shifted(ranked) -> None:
    before = len(ranked.examples())
    assert ranked.top(A, B, D, E) == [A, B, D, E]
    assert ranked.new_examples(before) == {
        C: ("want_to_go", None, 65),
        D: ("want_to_go", 3, 92),
        E: ("want_to_go", 4, 88),
    }


def test_top_can_be_emptied(ranked) -> None:
    before = len(ranked.examples())
    assert ranked.top() == []
    assert set(ranked.new_examples(before)) == {A, B, C, D, E}


@pytest.mark.parametrize(("answer", "label"), [("not_for_me", 15), ("no_opinion", None)])
def test_ineligible_answer_leaves_the_top_and_closes_the_gap(ranked, answer, label) -> None:
    before = len(ranked.examples())
    assert ranked.rate(B, answer)["top_destination_ids"] == [A, C, D, E]
    assert ranked.new_examples(before) == {
        B: (answer, None, label),
        C: ("want_to_go", 2, 96),
        D: ("want_to_go", 3, 92),
        E: ("want_to_go", 4, 88),
    }


def test_eligible_answer_change_keeps_the_rank(ranked) -> None:
    before = len(ranked.examples())
    body = ranked.rate(B, "visited", stars=2)
    assert body["top_destination_ids"] == [A, B, C, D, E]
    assert ranked.new_examples(before) == {B: ("visited", 2, 96)}


@pytest.mark.parametrize(
    "destinations",
    [
        [A, A],
        [A, B, C, D, E, F],
        [A, "99999999-9999-4999-8999-999999999999"],
        ["paris"],
    ],
)
def test_invalid_top_lists_change_nothing(ranked, destinations) -> None:
    before = len(ranked.examples())
    assert ranked.put_top(*destinations).status_code == 422
    assert ranked.get().json()["top_destination_ids"] == [A, B, C, D, E]
    assert len(ranked.examples()) == before


@pytest.mark.parametrize("answer", ["not_for_me", "no_opinion"])
def test_top_rejects_ineligible_and_unrated_destinations(traveler, answer) -> None:
    traveler.rate(A, "want_to_go")
    traveler.rate(B, answer)
    for destinations in ([A, B], [A, C]):
        response = traveler.put_top(*destinations)
        assert response.status_code == 422
        assert response.json()["details"][0]["field"] == "destination_ids.1"
    assert traveler.get().json()["top_destination_ids"] == []
    assert len(traveler.examples()) == 2


def test_failed_example_rolls_back_the_answer_and_the_ranks(session_factory, ranked) -> None:
    before = ranked.get().json()
    count = len(ranked.examples())
    with session_factory() as session:
        # D only shifts when B leaves the top, so the failure comes from a secondary example.
        session.execute(
            text("delete from destination_monthly_climate where destination_id = :id"), {"id": D}
        )
        session.commit()

    response = ranked.put(B, {"answer": "not_for_me"})
    assert response.status_code == 503
    assert response.json()["error"] == "service_unavailable"
    assert ranked.put_top(D).status_code == 503
    assert ranked.get().json() == before
    assert len(ranked.examples()) == count


def test_database_failure_while_inserting_the_example_rolls_back(session_factory, traveler) -> None:
    with session_factory() as session:
        session.execute(text("drop table ml_destination_examples"))
        session.commit()
    assert traveler.put(A, {"answer": "want_to_go"}).status_code == 500
    assert traveler.get().json()["ratings"] == []


def _submit_questionnaire(
    user_id: str, interest_option: str, preference_option: str = "A02"
) -> Any:
    definition = load_questionnaire(CURRENT_QUESTIONNAIRE_VERSION)
    return TestClient(app, raise_server_exceptions=False).put(
        "/api/v1/profile",
        json={
            "questionnaire_version": CURRENT_QUESTIONNAIRE_VERSION,
            "answers": {
                q.id: interest_option if q.kind == "interest" else preference_option
                for q in definition.questions
            },
        },
        headers=_auth_headers(user_id),
    )


def _rate_every_answer(traveler: Traveler) -> None:
    traveler.rate(A, "visited", stars=4, season="summer")
    traveler.rate(B, "want_to_go")
    traveler.rate(C, "not_for_me")
    traveler.rate(D, "no_opinion")
    traveler.top(B)


def test_retake_appends_one_example_per_rating_with_the_new_profile(traveler) -> None:
    assert _submit_questionnaire(traveler.user_id, "A01").status_code == 200
    _rate_every_answer(traveler)
    ratings = traveler.get().json()
    earlier = traveler.examples()

    response = _submit_questionnaire(traveler.user_id, "A05", "A03")
    assert response.status_code == 200
    profile = response.json()

    examples = traveler.examples()
    assert examples[: len(earlier)] == earlier
    added = {row["destination_id"]: row for row in examples[len(earlier) :]}
    assert len(examples) - len(earlier) == len(added) == len(ratings["ratings"]) == 4

    for row in added.values():
        assert row["profile_revision"] == profile["profile_revision"]
        assert row["profile_revision"] > earlier[-1]["profile_revision"]
        assert row["questionnaire_version"] == CURRENT_QUESTIONNAIRE_VERSION
        for dimension, score in profile["interest_scores"].items():
            assert row[f"user_{dimension}_score"] == pytest.approx(score)
        for name, value in profile["travel_preferences"].items():
            assert row[f"user_{name}"] == value
    assert added[A]["user_culture_score"] != earlier[0]["user_culture_score"]
    assert added[A]["user_travel_pace"] != earlier[0]["user_travel_pace"]

    for rating in ratings["ratings"]:
        row = added[rating["destination_id"]]
        assert {key: row[key] for key in rating} == rating
    assert added[A]["season_avg_temp_c"] == 8
    assert {key: row["label"] for key, row in added.items()} == {A: 70, B: 100, C: 15, D: None}
    # The retake does not touch the ratings themselves.
    assert traveler.get().json() == ratings


def test_every_retake_adds_a_new_set_of_examples(traveler) -> None:
    _rate_every_answer(traveler)
    count = len(traveler.examples())
    for _ in range(2):
        assert _submit_questionnaire(traveler.user_id, "A04").status_code == 200
    added = traveler.examples()[count:]
    assert [row["profile_revision"] for row in added] == [4] * 4 + [5] * 4


def test_first_submission_and_retake_without_ratings_add_no_examples(session_factory) -> None:
    traveler = Traveler(session_factory, completed=False)
    for _ in range(2):
        assert _submit_questionnaire(traveler.user_id, "A04").status_code == 200
    assert traveler.examples() == []


def test_retake_only_adds_examples_for_the_submitting_user(session_factory, traveler) -> None:
    other = Traveler(session_factory)
    other.rate(A, "want_to_go")
    traveler.rate(B, "want_to_go")
    assert _submit_questionnaire(traveler.user_id, "A04").status_code == 200
    assert len(other.examples()) == 1
    assert len(traveler.examples()) == 2


def test_failed_example_rolls_back_the_retake(session_factory, traveler) -> None:
    assert _submit_questionnaire(traveler.user_id, "A01").status_code == 200
    _rate_every_answer(traveler)
    examples = traveler.examples()

    def stored_state() -> tuple[Any, Any]:
        with session_factory() as session:
            params = {"u": traveler.user_id}
            return (
                session.execute(
                    text("select * from user_profiles where user_id = :u"), params
                ).fetchall(),
                session.execute(
                    text(
                        "select question_id, option_id from profile_answers "
                        "where user_id = :u order by question_id"
                    ),
                    params,
                ).fetchall(),
            )

    before = stored_state()
    with session_factory() as session:
        session.execute(
            text("delete from destination_monthly_climate where destination_id = :id"), {"id": D}
        )
        session.commit()

    assert _submit_questionnaire(traveler.user_id, "A05").status_code == 503
    assert stored_state() == before
    assert traveler.examples() == examples
