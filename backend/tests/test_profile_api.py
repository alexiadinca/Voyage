import time
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.database import get_db
from app.main import app
from app.services.questionnaire import CURRENT_QUESTIONNAIRE_VERSION, load_questionnaire

SUPABASE_URL = "https://test-project.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"
JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"

_SQLITE_SCHEMA = """
create table user_profiles (
    user_id text primary key,
    interest_scores text not null default '{}',
    profile_preferences text not null default '{}',
    onboarding_completed boolean not null default 0,
    is_admin boolean not null default 0,
    questionnaire_version integer,
    culture_score numeric,
    nature_score numeric,
    adventure_score numeric,
    relaxation_score numeric,
    gastronomy_score numeric,
    nightlife_score numeric,
    beach_score numeric,
    winter_sports_score numeric,
    travel_pace text,
    climate_preference text,
    comfort_preference text,
    crowd_tolerance text,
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

create table destination_ratings (
    user_id text not null references user_profiles (user_id) on delete cascade,
    destination_id text not null,
    answer text not null,
    stars integer,
    season text,
    top_rank integer,
    updated_at text not null default current_timestamp,
    primary key (user_id, destination_id)
);
"""


def _make_token(user_id: str) -> str:
    now = int(time.time())
    return jwt.encode(
        {
            "sub": user_id,
            "aud": "authenticated",
            "role": "authenticated",
            "iss": ISSUER,
            "iat": now,
            "exp": now + 3600,
            "email": f"{user_id}@example.com",
            "user_metadata": {"first_name": "Tester"},
        },
        JWT_SECRET,
        algorithm="HS256",
    )


def _auth_headers(user_id: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {_make_token(user_id)}"}


def _complete_answers(
    interest_opt: str = "A04",
    pref_opt: str = "A02",
    version: int = CURRENT_QUESTIONNAIRE_VERSION,
) -> dict[str, str]:
    definition = load_questionnaire(version)
    return {q.id: interest_opt if q.kind == "interest" else pref_opt for q in definition.questions}


@pytest.fixture
def db_session_factory(monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", SUPABASE_URL)
    monkeypatch.setattr(settings, "supabase_jwt_secret", JWT_SECRET)

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    with engine.begin() as conn:
        for statement in _SQLITE_SCHEMA.strip().split(";"):
            stmt = statement.strip()
            if stmt:
                conn.execute(text(stmt))

    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def _override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield session_factory
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


@pytest.fixture
def client(db_session_factory):
    return TestClient(app)


def test_profile_endpoints_require_authentication(client):
    assert client.get("/api/v1/profile/questionnaire").status_code == 401
    assert client.get("/api/v1/profile").status_code == 401
    assert (
        client.put(
            "/api/v1/profile",
            json={
                "questionnaire_version": CURRENT_QUESTIONNAIRE_VERSION,
                "answers": _complete_answers(),
            },
        ).status_code
        == 401
    )


def test_get_questionnaire_returns_20_ordered_public_questions(client):
    user_id = str(uuid4())
    response = client.get("/api/v1/profile/questionnaire", headers=_auth_headers(user_id))
    assert response.status_code == 200
    body = response.json()
    assert body["questionnaire_version"] == 2
    assert body["total_questions"] == 20
    assert [q["id"] for q in body["questions"]] == [f"Q{i:02d}" for i in range(1, 21)]
    assert "score_contributions" not in response.text
    assert "feature_key" not in response.text


def test_get_profile_returns_incomplete_without_placeholder_scores(client):
    user_id = str(uuid4())
    response = client.get("/api/v1/profile", headers=_auth_headers(user_id))
    assert response.status_code == 200
    assert response.json() == {
        "onboarding_completed": False,
        "is_admin": False,
        "questionnaire_version": None,
        "profile_revision": 0,
        "completed_at": None,
        "interest_scores": None,
        "travel_preferences": None,
        "place_tags": [],
        "destination_picks_completed": False,
    }


def test_put_profile_persists_20_answers_and_profile_and_increments_revision(
    client,
    db_session_factory,
):
    user_id = str(uuid4())
    headers = _auth_headers(user_id)

    answers_v2 = _complete_answers("A04", "A02")
    answers_v2["Q01"] = "A05"
    answers_v2["Q12"] = "A03"

    first = client.put(
        "/api/v1/profile",
        headers=headers,
        json={"questionnaire_version": 2, "answers": answers_v2},
    )
    assert first.status_code == 200
    body = first.json()
    assert body["onboarding_completed"] is True
    assert body["questionnaire_version"] == 2
    assert body["profile_revision"] == 1
    assert body["completed_at"] is not None
    assert body["interest_scores"]["culture"] == 0.75
    assert body["travel_preferences"] == {
        "travel_pace": "balanced",
        "climate_preference": "cool",
        "crowd_tolerance": "medium",
        "comfort_preference": "standard",
    }

    with db_session_factory() as session:
        count = session.execute(
            text("select count(*) from profile_answers where user_id = :uid"),
            {"uid": user_id},
        ).scalar_one()
        assert count == 20

    # Edit answers and verify revision increments cleanly while keeping exactly 20 answers.
    answers_edit = _complete_answers("A01", "A01")
    answers_edit["Q04"] = "A01"
    answers_edit["Q16"] = "A02"
    second = client.put(
        "/api/v1/profile",
        headers=headers,
        json={"questionnaire_version": 2, "answers": answers_edit},
    )
    assert second.status_code == 200
    body2 = second.json()
    assert body2["profile_revision"] == 2
    assert body2["interest_scores"]["beach"] == 0.125
    assert body2["interest_scores"]["culture"] == 0.0
    assert body2["travel_preferences"]["travel_pace"] == "relaxed"

    with db_session_factory() as session:
        count = session.execute(
            text("select count(*) from profile_answers where user_id = :uid"),
            {"uid": user_id},
        ).scalar_one()
        assert count == 20


def test_v1_completed_profile_keeps_working_without_redoing_onboarding(
    client,
    db_session_factory,
):
    user_id = str(uuid4())
    headers = _auth_headers(user_id)

    # Existing v1 profile already saved before v2 rollout.
    with db_session_factory() as session:
        session.execute(
            text(
                """
                insert into user_profiles (
                    user_id, onboarding_completed, questionnaire_version, profile_revision,
                    completed_at, culture_score, nature_score, adventure_score, relaxation_score,
                    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
                    travel_pace, climate_preference, comfort_preference, crowd_tolerance
                ) values (
                    :uid, 1, 1, 1, '2026-12-01T10:00:00+00:00',
                    0.75, 0.5, 0.5, 0.5, 0.75, 0.25, 0.5, 0.0,
                    'balanced', 'warm', 'standard', 'medium'
                )
                """,
            ),
            {"uid": user_id},
        )
        session.commit()

    response = client.get("/api/v1/profile", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["onboarding_completed"] is True
    assert body["questionnaire_version"] == 1
    assert body["interest_scores"]["culture"] == 0.75
    assert body["travel_preferences"] == {
        "travel_pace": "balanced",
        "climate_preference": "warm",
        "crowd_tolerance": "medium",
        "comfort_preference": "standard",
    }


@pytest.mark.parametrize(
    "payload",
    [
        {"questionnaire_version": 99, "answers": _complete_answers()},
        {
            "questionnaire_version": 2,
            "answers": {k: v for k, v in _complete_answers().items() if k != "Q01"},
        },
        {"questionnaire_version": 2, "answers": {**_complete_answers(), "Q99": "A01"}},
        {"questionnaire_version": 2, "answers": {**_complete_answers(), "Q01": "A99"}},
        {
            "questionnaire_version": 2,
            "answers": _complete_answers(),
            "interest_scores": {"culture": 1.0},
        },
    ],
    ids=[
        "unsupported-version",
        "missing-question",
        "extra-question",
        "invalid-option",
        "client-scores",
    ],
)
def test_invalid_submissions_return_422_and_write_nothing(client, db_session_factory, payload):
    user_id = str(uuid4())
    response = client.put("/api/v1/profile", headers=_auth_headers(user_id), json=payload)
    assert response.status_code == 422
    assert response.json()["error"] == "validation_error"

    with db_session_factory() as session:
        profile_count = session.execute(text("select count(*) from user_profiles")).scalar_one()
        answer_count = session.execute(text("select count(*) from profile_answers")).scalar_one()
        assert profile_count == 0
        assert answer_count == 0


def test_failed_answer_write_rolls_back_profile_update(db_session_factory):
    user_id = str(uuid4())
    headers = _auth_headers(user_id)

    # Create a trigger that aborts inserting Q20 to simulate a mid-transaction write failure.
    with db_session_factory() as session:
        session.execute(
            text(
                """
                create trigger fail_on_q20
                before insert on profile_answers
                when new.question_id = 'Q20'
                begin
                    select raise(abort, 'simulated failure');
                end;
                """,
            ),
        )
        session.commit()

    failing_client = TestClient(app, raise_server_exceptions=False)
    response = failing_client.put(
        "/api/v1/profile",
        headers=headers,
        json={"questionnaire_version": 2, "answers": _complete_answers()},
    )
    assert response.status_code == 500

    with db_session_factory() as session:
        profile_count = session.execute(
            text("select count(*) from user_profiles where user_id = :uid"),
            {"uid": user_id},
        ).scalar_one()
        answer_count = session.execute(
            text("select count(*) from profile_answers where user_id = :uid"),
            {"uid": user_id},
        ).scalar_one()
        assert profile_count == 0
        assert answer_count == 0


def test_cross_account_isolation(client):
    user_a = str(uuid4())
    user_b = str(uuid4())

    save_a = client.put(
        "/api/v1/profile",
        headers=_auth_headers(user_a),
        json={"questionnaire_version": 2, "answers": _complete_answers("A05", "A03")},
    )
    assert save_a.status_code == 200
    assert save_a.json()["interest_scores"]["culture"] == 1.0

    # User B cannot see User A's completed profile.
    read_b = client.get("/api/v1/profile", headers=_auth_headers(user_b))
    assert read_b.status_code == 200
    assert read_b.json()["onboarding_completed"] is False

    # User B saving their own profile does not affect User A.
    save_b = client.put(
        "/api/v1/profile",
        headers=_auth_headers(user_b),
        json={"questionnaire_version": 2, "answers": _complete_answers("A01", "A01")},
    )
    assert save_b.status_code == 200
    assert save_b.json()["interest_scores"]["culture"] == 0.0

    read_a = client.get("/api/v1/profile", headers=_auth_headers(user_a))
    assert read_a.status_code == 200
    assert read_a.json()["onboarding_completed"] is True
    assert read_a.json()["interest_scores"]["culture"] == 1.0
    assert read_a.json()["profile_revision"] == 1
