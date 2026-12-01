import json
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.api.v1.destinations import get_poi_repository  # noqa: E402
from app.core.database import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.repositories.poi_repository import (  # noqa: E402
    CONFIRMED_DESTINATION_SLUGS,
    POIRepositoryError,
)

_SQLITE_POI_SCHEMA = """
create table points_of_interest (
    id text primary key,
    destination_id text,
    destination_slug text not null,
    osm_type text not null,
    osm_id integer not null,
    name text not null,
    category text not null,
    interest_tags text not null default '[]',
    latitude real not null,
    longitude real not null,
    description text,
    admission_cost_eur numeric,
    admission_fee_status text not null default 'unknown',
    opening_hours text,
    website text,
    visit_duration_minutes integer not null,
    indoor_outdoor text not null default 'unknown',
    source text not null default 'openstreetmap_overpass',
    source_attribution text not null default 'Data © OpenStreetMap contributors (ODbL)',
    source_imported_at text not null default current_timestamp,
    source_tags text not null default '{}',
    curated_estimates text not null default '{}',
    verification_status text not null default 'auto_validated'
);

create table destination_poi_coverage (
    destination_slug text primary key,
    destination_id text,
    usable_poi_count integer not null default 0,
    eligible_for_full_planning boolean not null default 0,
    category_counts text not null default '{}',
    manual_verification_status text not null default 'pending',
    manual_verification_notes text,
    last_imported_at text not null default current_timestamp
);
"""


def _insert_sample_bucharest_pois(session_factory) -> None:
    rows = [
        {
            "id": str(uuid4()),
            "destination_slug": "bucharest",
            "osm_type": "way",
            "osm_id": 1001,
            "name": "National Museum of Art of Romania",
            "category": "museum",
            "interest_tags": json.dumps(["art", "culture"]),
            "latitude": 44.4396,
            "longitude": 26.0963,
            "description": "National art museum in the former Royal Palace.",
            "admission_cost_eur": 24.0,
            "admission_fee_status": "known_amount",
            "opening_hours": "We-Su 10:00-18:00",
            "website": "https://mnar.arts.ro",
            "visit_duration_minutes": 90,
            "indoor_outdoor": "indoor",
            "source": "openstreetmap_overpass",
            "source_attribution": "Data © OpenStreetMap contributors (ODbL)",
            "curated_estimates": json.dumps(
                {"visit_duration_minutes": {"value": 90, "basis": "category_default"}}
            ),
            "verification_status": "manually_verified",
        },
        {
            "id": str(uuid4()),
            "destination_slug": "bucharest",
            "osm_type": "node",
            "osm_id": 1002,
            "name": "Palace of the Parliament",
            "category": "landmark",
            "interest_tags": json.dumps(["architecture", "history"]),
            "latitude": 44.4275,
            "longitude": 26.0875,
            "description": None,
            "admission_cost_eur": None,
            "admission_fee_status": "paid_unknown_amount",
            "opening_hours": None,
            "website": None,
            "visit_duration_minutes": 45,
            "indoor_outdoor": "outdoor",
            "source": "openstreetmap_overpass",
            "source_attribution": "Data © OpenStreetMap contributors (ODbL)",
            "curated_estimates": json.dumps(
                {"visit_duration_minutes": {"value": 45, "basis": "category_default"}}
            ),
            "verification_status": "auto_validated",
        },
        {
            "id": str(uuid4()),
            "destination_slug": "bucharest",
            "osm_type": "way",
            "osm_id": 1003,
            "name": "King Mihai I Park",
            "category": "park",
            "interest_tags": json.dumps(["nature", "relaxation"]),
            "latitude": 44.4712,
            "longitude": 26.0826,
            "description": None,
            "admission_cost_eur": 0.0,
            "admission_fee_status": "free",
            "opening_hours": None,
            "website": "https://example.org/park",
            "visit_duration_minutes": 60,
            "indoor_outdoor": "outdoor",
            "source": "openstreetmap_overpass",
            "source_attribution": "Data © OpenStreetMap contributors (ODbL)",
            "curated_estimates": json.dumps(
                {"visit_duration_minutes": {"value": 60, "basis": "category_default"}}
            ),
            "verification_status": "auto_validated",
        },
        {
            "id": str(uuid4()),
            "destination_slug": "bucharest",
            "osm_type": "node",
            "osm_id": 1004,
            "name": "Caru cu Bere",
            "category": "restaurant",
            "interest_tags": json.dumps(["food"]),
            "latitude": 44.4321,
            "longitude": 26.0981,
            "description": None,
            "admission_cost_eur": None,
            "admission_fee_status": "unknown",
            "opening_hours": "Mo-Su 09:00-23:00",
            "website": "https://carucubere.ro",
            "visit_duration_minutes": 75,
            "indoor_outdoor": "indoor",
            "source": "openstreetmap_overpass",
            "source_attribution": "Data © OpenStreetMap contributors (ODbL)",
            "curated_estimates": json.dumps(
                {"visit_duration_minutes": {"value": 75, "basis": "category_default"}}
            ),
            "verification_status": "auto_validated",
        },
    ]

    with session_factory() as session:
        for row in rows:
            session.execute(
                text(
                    """
                    insert into points_of_interest (
                        id, destination_slug, osm_type, osm_id, name, category,
                        interest_tags, latitude, longitude, description,
                        admission_cost_eur, admission_fee_status, opening_hours, website,
                        visit_duration_minutes, indoor_outdoor, source, source_attribution,
                        curated_estimates, verification_status
                    ) values (
                        :id, :destination_slug, :osm_type, :osm_id, :name, :category,
                        :interest_tags, :latitude, :longitude, :description,
                        :admission_cost_eur, :admission_fee_status, :opening_hours, :website,
                        :visit_duration_minutes, :indoor_outdoor, :source, :source_attribution,
                        :curated_estimates, :verification_status
                    )
                    """
                ),
                row,
            )
        session.execute(
            text(
                """
                insert into destination_poi_coverage (
                    destination_slug, usable_poi_count, eligible_for_full_planning, category_counts
                ) values (
                    :slug, :count, :eligible, :category_counts
                )
                """
            ),
            {
                "slug": "bucharest",
                "count": 2502,
                "eligible": 1,
                "category_counts": json.dumps(
                    {"museum": 98, "landmark": 424, "park": 149, "restaurant": 924, "other": 0}
                ),
            },
        )
        session.commit()


@pytest.fixture
def poi_db_session_factory():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    with engine.begin() as conn:
        for statement in _SQLITE_POI_SCHEMA.strip().split(";"):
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
def client(poi_db_session_factory):
    return TestClient(app)


def test_get_destination_pois_returns_stored_items_and_metadata(
    client,
    poi_db_session_factory,
) -> None:
    _insert_sample_bucharest_pois(poi_db_session_factory)

    response = client.get("/api/v1/destinations/bucharest/pois")
    assert response.status_code == 200
    body = response.json()

    assert body["destination_slug"] == "bucharest"
    assert body["total"] == 4
    assert body["limit"] == 200
    assert body["offset"] == 0
    assert body["eligible_for_full_planning"] is True
    assert "OpenStreetMap" in body["source_attribution"]
    assert body["available_categories"] == {
        "museum": 98,
        "landmark": 424,
        "park": 149,
        "restaurant": 924,
    }

    items_by_name = {item["name"]: item for item in body["items"]}
    museum = items_by_name["National Museum of Art of Romania"]
    assert museum["category"] == "museum"
    assert museum["admission_cost_eur"] == 24.0
    assert museum["admission_fee_status"] == "known_amount"
    assert museum["opening_hours"] == "We-Su 10:00-18:00"
    assert museum["website"] == "https://mnar.arts.ro"
    assert museum["curated_estimates"]["visit_duration_minutes"]["basis"] == "category_default"

    palace = items_by_name["Palace of the Parliament"]
    assert palace["admission_cost_eur"] is None
    assert palace["admission_fee_status"] == "paid_unknown_amount"
    assert palace["opening_hours"] is None

    park = items_by_name["King Mihai I Park"]
    assert park["admission_cost_eur"] == 0.0
    assert park["admission_fee_status"] == "free"


def test_get_destination_pois_filters_by_single_repeated_and_comma_categories(
    client,
    poi_db_session_factory,
) -> None:
    _insert_sample_bucharest_pois(poi_db_session_factory)

    single = client.get("/api/v1/destinations/bucharest/pois", params={"category": "museum"})
    assert single.status_code == 200
    assert single.json()["total"] == 1
    assert [i["category"] for i in single.json()["items"]] == ["museum"]
    assert single.json()["available_categories"]["restaurant"] == 924

    repeated = client.get(
        "/api/v1/destinations/bucharest/pois",
        params=[("category", "museum"), ("category", "park")],
    )
    assert repeated.status_code == 200
    assert repeated.json()["total"] == 2
    assert {i["category"] for i in repeated.json()["items"]} == {"museum", "park"}

    comma = client.get(
        "/api/v1/destinations/bucharest/pois",
        params={"category": "museum,park"},
    )
    assert comma.status_code == 200
    assert comma.json()["total"] == 2
    assert {i["category"] for i in comma.json()["items"]} == {"museum", "park"}


def test_get_destination_pois_filters_by_search_and_indoor_outdoor(
    client,
    poi_db_session_factory,
) -> None:
    _insert_sample_bucharest_pois(poi_db_session_factory)

    search_resp = client.get("/api/v1/destinations/bucharest/pois", params={"search": "palace"})
    assert search_resp.status_code == 200
    assert search_resp.json()["total"] == 1
    assert search_resp.json()["items"][0]["name"] == "Palace of the Parliament"

    indoor_resp = client.get(
        "/api/v1/destinations/bucharest/pois",
        params={"indoor_outdoor": "indoor"},
    )
    assert indoor_resp.status_code == 200
    assert indoor_resp.json()["total"] == 2
    assert all(item["indoor_outdoor"] == "indoor" for item in indoor_resp.json()["items"])


def test_get_destination_pois_supports_pagination(
    client,
    poi_db_session_factory,
) -> None:
    _insert_sample_bucharest_pois(poi_db_session_factory)

    page1 = client.get("/api/v1/destinations/bucharest/pois", params={"limit": 2, "offset": 0})
    page2 = client.get("/api/v1/destinations/bucharest/pois", params={"limit": 2, "offset": 2})

    assert page1.status_code == 200
    assert page2.status_code == 200
    assert page1.json()["total"] == 4
    assert page2.json()["total"] == 4
    assert len(page1.json()["items"]) == 2
    assert len(page2.json()["items"]) == 2
    # manually_verified items appear before auto_validated items
    assert page1.json()["items"][0]["verification_status"] == "manually_verified"

    ids_1 = {item["id"] for item in page1.json()["items"]}
    ids_2 = {item["id"] for item in page2.json()["items"]}
    assert ids_1.isdisjoint(ids_2)


def test_get_destination_pois_rejects_invalid_category_with_422(
    client,
    poi_db_session_factory,
) -> None:
    _insert_sample_bucharest_pois(poi_db_session_factory)

    response = client.get(
        "/api/v1/destinations/bucharest/pois",
        params={"category": "invalid_cat"},
    )
    assert response.status_code == 422
    assert response.json()["error"] == "validation_error"


def test_get_destination_pois_returns_empty_list_for_known_destination_without_pois(
    client,
) -> None:
    response = client.get("/api/v1/destinations/ibiza/pois")
    assert response.status_code == 200
    body = response.json()
    assert body["destination_slug"] == "ibiza"
    assert body["items"] == []
    assert body["total"] == 0
    assert body["eligible_for_full_planning"] is False
    assert body["available_categories"] == {}


def test_get_destination_pois_returns_404_for_unknown_destination(client) -> None:
    response = client.get("/api/v1/destinations/atlantis/pois")
    assert response.status_code == 404
    assert response.json()["error"] == "not_found"


def test_get_destination_pois_normalizes_slug_case(
    client,
    poi_db_session_factory,
) -> None:
    _insert_sample_bucharest_pois(poi_db_session_factory)

    response = client.get("/api/v1/destinations/Bucharest/pois")
    assert response.status_code == 200
    assert response.json()["destination_slug"] == "bucharest"
    assert response.json()["total"] == 4


def test_get_destination_pois_returns_503_on_database_error(client) -> None:
    class FailingPOIRepo:
        def get_destination_pois(self, *_args, **_kwargs):
            raise POIRepositoryError("POI catalog is temporarily unavailable.")

    app.dependency_overrides[get_poi_repository] = lambda: FailingPOIRepo()
    try:
        response = client.get("/api/v1/destinations/bucharest/pois")
    finally:
        app.dependency_overrides.pop(get_poi_repository, None)

    assert response.status_code == 503
    assert response.json()["error"] == "service_unavailable"


def test_get_destination_pois_is_documented_in_openapi(client) -> None:
    response = client.get("/api/v1/openapi.json")
    assert response.status_code == 200
    spec = response.json()
    assert "/api/v1/destinations/{slug}/pois" in spec["paths"]
    op = spec["paths"]["/api/v1/destinations/{slug}/pois"]["get"]
    assert "destinations" in op["tags"]


def test_confirmed_destination_slugs_match_seeded_catalog() -> None:
    seed_path = REPO_ROOT / "data" / "seed" / "destinations_v1.json"
    raw = json.loads(seed_path.read_text(encoding="utf-8"))
    seed_destinations = raw["destinations"] if isinstance(raw, dict) else raw
    seed_slugs = {entry["slug"] for entry in seed_destinations}
    assert CONFIRMED_DESTINATION_SLUGS == seed_slugs
    assert len(CONFIRMED_DESTINATION_SLUGS) == 35
