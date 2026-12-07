import json
import re
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.services.place_tags import (
    PLACE_TAG_FILES,
    PlaceTagsDefinitionError,
    load_place_tags,
    parse_place_tags_definition,
)
from app.services.questionnaire import CURRENT_QUESTIONNAIRE_VERSION
from tests.test_profile_api import (  # noqa: F401 (fixtures)
    _auth_headers,
    _complete_answers,
    client,
    db_session_factory,
)

URL = "/api/v1/profile/place-tags"
MIGRATION = (
    Path(__file__).resolve().parents[2]
    / "supabase"
    / "migrations"
    / "20261202230000_add_user_profiles_place_tags.sql"
)

THREE_TAGS = ["local_cuisine", "history", "hiking"]
TWELVE_TAGS = [
    "local_cuisine",
    "street_food",
    "seafood",
    "wine_bars",
    "live_music",
    "rooftop_views",
    "history",
    "street_art",
    "markets_shopping",
    "viewpoints",
    "hiking",
    "water_sports",
]
TEN_TAGS = TWELVE_TAGS[:10]


@pytest.fixture
def user(client):  # noqa: F811
    """Headers of a user who has completed the questionnaire."""
    headers = _auth_headers(str(uuid4()))
    response = client.put(
        "/api/v1/profile",
        headers=headers,
        json={
            "questionnaire_version": CURRENT_QUESTIONNAIRE_VERSION,
            "answers": _complete_answers(),
        },
    )
    assert response.status_code == 200
    return headers


def _save(client, headers, tags, version=1):  # noqa: F811
    return client.put(URL, headers=headers, json={"version": version, "tags": tags})


def test_tag_file_has_29_unique_tags_in_four_groups():
    definition = load_place_tags()
    assert definition.version == 1
    assert (definition.max_per_group, definition.max_total, definition.min_total) == (3, 12, 3)
    assert [group.label for group in definition.groups] == [
        "Food",
        "Drinks and night",
        "Culture",
        "Outdoors",
    ]
    assert len(definition.tags) == len({tag.id for tag in definition.tags}) == 29
    sizes = [sum(t.group == g.id for t in definition.tags) for g in definition.groups]
    assert sizes == [8, 7, 9, 5]


def _duplicate_tag(raw):
    raw["tags"].append(raw["tags"][0])


def _unknown_group(raw):
    raw["tags"][0]["group"] = "nope"


def _missing_hint(raw):
    del raw["tags"][0]["hint"]


def _bad_limit(raw):
    raw["limits"]["min_total"] = raw["limits"]["max_total"] + 1


def _empty_group(raw):
    raw["groups"].append({"id": "extra", "label": "Extra"})


@pytest.mark.parametrize(
    "breakage",
    [_duplicate_tag, _unknown_group, _missing_hint, _bad_limit, _empty_group],
)
def test_broken_tag_files_are_rejected(breakage):
    raw = json.loads(PLACE_TAG_FILES[1].read_text(encoding="utf-8"))
    breakage(raw)
    with pytest.raises(PlaceTagsDefinitionError):
        parse_place_tags_definition(raw)


def test_endpoints_require_authentication(client):  # noqa: F811
    assert client.get(URL).status_code == 401
    assert client.put(URL, json={"version": 1, "tags": []}).status_code == 401


def test_get_returns_tag_set_and_empty_selection(client):  # noqa: F811
    body = client.get(URL, headers=_auth_headers(str(uuid4()))).json()
    assert body["version"] == 1
    assert body["limits"] == {"max_per_group": 3, "max_total": 12, "min_total": 3}
    assert sum(len(group["tags"]) for group in body["groups"]) == 29
    assert body["selected"] == []
    assert body["onboarding_completed"] is False


@pytest.mark.parametrize("tags", [[], THREE_TAGS, TEN_TAGS, TWELVE_TAGS])
def test_allowed_selections_persist(client, user, tags):  # noqa: F811
    response = _save(client, user, tags)
    assert response.status_code == 200
    assert response.json()["selected"] == tags

    assert client.get(URL, headers=user).json()["selected"] == tags
    profile = client.get("/api/v1/profile", headers=user).json()
    assert profile["place_tags"] == tags
    assert profile["profile_revision"] == 1


def test_selection_can_be_changed_and_cleared_and_survives_a_retake(client, user):  # noqa: F811
    _save(client, user, TWELVE_TAGS)
    assert _save(client, user, THREE_TAGS).json()["selected"] == THREE_TAGS

    retake = client.put(
        "/api/v1/profile",
        headers=user,
        json={
            "questionnaire_version": CURRENT_QUESTIONNAIRE_VERSION,
            "answers": _complete_answers("A01", "A01"),
        },
    )
    assert retake.json()["place_tags"] == THREE_TAGS

    assert _save(client, user, []).json()["selected"] == []


def test_selection_is_isolated_between_users(client, user):  # noqa: F811
    _save(client, user, THREE_TAGS)
    assert client.get(URL, headers=_auth_headers(str(uuid4()))).json()["selected"] == []


@pytest.mark.parametrize(
    ("tags", "version", "error_type"),
    [
        (["history"], 1, "too_few_tags"),
        (["history", "hiking"], 1, "too_few_tags"),
        ([*TWELVE_TAGS, "parks_gardens"], 1, "too_many_tags"),
        (["local_cuisine", "street_food", "seafood", "brunch"], 1, "too_many_tags_in_group"),
        (["history", "hiking", "nope"], 1, "unknown_tag"),
        (["history", "hiking", "hiking"], 1, "duplicate_tag"),
        (THREE_TAGS, 2, "unsupported_version"),
    ],
)
def test_invalid_selections_are_rejected(client, user, tags, version, error_type):  # noqa: F811
    _save(client, user, THREE_TAGS)
    response = _save(client, user, tags, version)
    assert response.status_code == 422
    assert error_type in {detail["type"] for detail in response.json()["details"]}
    assert client.get(URL, headers=user).json()["selected"] == THREE_TAGS


@pytest.mark.parametrize("row_exists", [False, True])
def test_questionnaire_must_be_completed_first(
    client,  # noqa: F811
    db_session_factory,  # noqa: F811
    row_exists,
):
    user_id = str(uuid4())
    if row_exists:
        with db_session_factory() as session:
            session.execute(
                text("insert into user_profiles (user_id) values (:uid)"),
                {"uid": user_id},
            )
            session.commit()

    response = _save(client, _auth_headers(user_id), THREE_TAGS)
    assert response.status_code == 409
    assert response.json()["error"] == "conflict"


def test_retired_tags_are_ignored_on_read(client, user, db_session_factory):  # noqa: F811
    with db_session_factory() as session:
        session.execute(
            text("update user_profiles set place_tags = :tags"),
            {"tags": json.dumps([*THREE_TAGS, "retired_tag"])},
        )
        session.commit()

    assert client.get(URL, headers=user).json()["selected"] == THREE_TAGS
    assert client.get("/api/v1/profile", headers=user).json()["place_tags"] == THREE_TAGS


def test_migration_adds_the_place_tag_columns():
    sql = re.sub(r"\s+", " ", MIGRATION.read_text(encoding="utf-8"))
    assert "place_tags text[] not null default '{}'" in sql
    assert "place_tags_version integer" in sql
    assert "place_tags_updated_at timestamptz" in sql
