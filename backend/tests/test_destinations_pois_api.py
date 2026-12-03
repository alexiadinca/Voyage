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
    source_id text not null,
    osm_type text,
    osm_id integer,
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
    price_level integer,
    rating real,
    review_count integer,
    popularity_score real,
    is_hidden_gem boolean not null default 0,
    wikidata_id text,
    wikipedia_url text,
    google_maps_url text,
    image_url text,
    image_attribution text,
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


def _insert_rows(session_factory, rows: list[dict], coverage: dict | None = None) -> None:
    with session_factory() as session:
        for row in rows:
            session.execute(
                text(
                    """
                    insert into points_of_interest (
                        id, destination_slug, source_id, osm_type, osm_id, name, category,
                        interest_tags, latitude, longitude, description,
                        admission_cost_eur, admission_fee_status, opening_hours, website,
                        visit_duration_minutes, indoor_outdoor, price_level, rating,
                        review_count, popularity_score, is_hidden_gem, wikidata_id,
                        wikipedia_url, google_maps_url, image_url, image_attribution,
                        source, source_attribution, curated_estimates, verification_status
                    ) values (
                        :id, :destination_slug, :source_id, :osm_type, :osm_id, :name, :category,
                        :interest_tags, :latitude, :longitude, :description,
                        :admission_cost_eur, :admission_fee_status, :opening_hours, :website,
                        :visit_duration_minutes, :indoor_outdoor, :price_level, :rating,
                        :review_count, :popularity_score, :is_hidden_gem, :wikidata_id,
                        :wikipedia_url, :google_maps_url, :image_url, :image_attribution,
                        :source, :source_attribution, :curated_estimates, :verification_status
                    )
                    """
                ),
                row,
            )
        if coverage is not None:
            session.execute(
                text(
                    """
                    insert into destination_poi_coverage (
                        destination_slug, usable_poi_count, eligible_for_full_planning,
                        category_counts
                    ) values (
                        :slug, :count, :eligible, :category_counts
                    )
                    """
                ),
                coverage,
            )
        session.commit()


def _insert_sample_bucharest_pois(session_factory) -> None:
    rows = [
        {
            "id": str(uuid4()),
            "destination_slug": "bucharest",
            "source_id": "way/1001",
            "osm_type": "way",
            "osm_id": 1001,
            "name": "National Museum of Art of Romania",
            "category": "museum",
            "interest_tags": json.dumps(["art_galleries", "history"]),
            "latitude": 44.4396,
            "longitude": 26.0963,
            "description": "National art museum in the former Royal Palace.",
            "admission_cost_eur": 24.0,
            "admission_fee_status": "known_amount",
            "opening_hours": "We-Su 10:00-18:00",
            "website": "https://mnar.arts.ro",
            "visit_duration_minutes": 90,
            "indoor_outdoor": "indoor",
            "price_level": None,
            "rating": None,
            "review_count": None,
            "popularity_score": 0.72,
            "is_hidden_gem": 0,
            "wikidata_id": "Q1260679",
            "wikipedia_url": "https://en.wikipedia.org/wiki/National_Museum_of_Art_of_Romania",
            "google_maps_url": None,
            "image_url": "https://example.supabase.co/storage/v1/object/public/poi-images/bucharest/openstreetmap_overpass-way-1001.webp",
            "image_attribution": "Author Name, CC BY-SA 4.0",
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
            "source_id": "node/1002",
            "osm_type": "node",
            "osm_id": 1002,
            "name": "Palace of the Parliament",
            "category": "landmark",
            "interest_tags": json.dumps(["history", "castles_palaces"]),
            "latitude": 44.4275,
            "longitude": 26.0875,
            "description": None,
            "admission_cost_eur": None,
            "admission_fee_status": "paid_unknown_amount",
            "opening_hours": None,
            "website": None,
            "visit_duration_minutes": 45,
            "indoor_outdoor": "outdoor",
            "price_level": None,
            "rating": None,
            "review_count": None,
            "popularity_score": 0.99,
            "is_hidden_gem": 0,
            "wikidata_id": "Q190373",
            "wikipedia_url": "https://en.wikipedia.org/wiki/Palace_of_the_Parliament",
            "google_maps_url": None,
            "image_url": None,
            "image_attribution": None,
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
            "source_id": "way/1003",
            "osm_type": "way",
            "osm_id": 1003,
            "name": "King Mihai I Park",
            "category": "park",
            "interest_tags": json.dumps(["parks_gardens"]),
            "latitude": 44.4712,
            "longitude": 26.0826,
            "description": None,
            "admission_cost_eur": 0.0,
            "admission_fee_status": "free",
            "opening_hours": None,
            "website": "https://example.org/park",
            "visit_duration_minutes": 60,
            "indoor_outdoor": "outdoor",
            "price_level": None,
            "rating": None,
            "review_count": None,
            "popularity_score": None,
            "is_hidden_gem": 1,
            "wikidata_id": "Q1518116",
            "wikipedia_url": "https://en.wikipedia.org/wiki/King_Michael_I_Park",
            "google_maps_url": None,
            "image_url": None,
            "image_attribution": None,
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
            "source_id": "ChIJcarucubere123",
            "osm_type": None,
            "osm_id": None,
            "name": "Caru cu Bere",
            "category": "restaurant",
            "interest_tags": json.dumps(["local_cuisine"]),
            "latitude": 44.4321,
            "longitude": 26.0981,
            "description": "Historic Romanian restaurant in Old Town.",
            "admission_cost_eur": None,
            "admission_fee_status": "unknown",
            "opening_hours": "Mo-Su 09:00-23:00",
            "website": "https://carucubere.ro",
            "visit_duration_minutes": 75,
            "indoor_outdoor": "indoor",
            "price_level": 2,
            "rating": 4.6,
            "review_count": 32400,
            "popularity_score": 0.95,
            "is_hidden_gem": 0,
            "wikidata_id": None,
            "wikipedia_url": None,
            "google_maps_url": "https://maps.google.com/?cid=123456",
            "image_url": "https://example.supabase.co/storage/v1/object/public/poi-images/bucharest/google_maps-ChIJcarucubere123.webp",
            "image_attribution": "Photo via Google Maps",
            "source": "google_maps",
            "source_attribution": "Food and nightlife listings via Google Maps",
            "curated_estimates": json.dumps(
                {"visit_duration_minutes": {"value": 75, "basis": "category_default"}}
            ),
            "verification_status": "auto_validated",
        },
        {
            "id": str(uuid4()),
            "destination_slug": "bucharest",
            "source_id": "ChIJhiddenbistro456",
            "osm_type": None,
            "osm_id": None,
            "name": "Hidden Courtyard Bistro",
            "category": "cafe",
            "interest_tags": json.dumps(["specialty_coffee"]),
            "latitude": 44.4355,
            "longitude": 26.1011,
            "description": None,
            "admission_cost_eur": None,
            "admission_fee_status": "unknown",
            "opening_hours": None,
            "website": None,
            "visit_duration_minutes": 40,
            "indoor_outdoor": "indoor",
            "price_level": None,
            "rating": 4.8,
            "review_count": 120,
            "popularity_score": 0.35,
            "is_hidden_gem": 1,
            "wikidata_id": None,
            "wikipedia_url": None,
            "google_maps_url": "https://maps.google.com/?cid=789012",
            "image_url": None,
            "image_attribution": None,
            "source": "google_maps",
            "source_attribution": "Food and nightlife listings via Google Maps",
            "curated_estimates": json.dumps(
                {"visit_duration_minutes": {"value": 40, "basis": "category_default"}}
            ),
            "verification_status": "auto_validated",
        },
    ]

    _insert_rows(
        session_factory,
        rows,
        coverage={
            "slug": "bucharest",
            "count": 195,
            "eligible": 1,
            "category_counts": json.dumps(
                {
                    "museum": 25,
                    "landmark": 40,
                    "park": 20,
                    "restaurant": 60,
                    "cafe": 25,
                    "nightlife": 25,
                    "other": 0,
                }
            ),
        },
    )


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


def test_get_destination_pois_returns_mixed_osm_and_google_items_with_curated_fields(
    client,
    poi_db_session_factory,
) -> None:
    _insert_sample_bucharest_pois(poi_db_session_factory)

    response = client.get("/api/v1/destinations/bucharest/pois")
    assert response.status_code == 200
    body = response.json()

    assert body["destination_slug"] == "bucharest"
    assert body["total"] == 5
    assert body["limit"] == 200
    assert body["offset"] == 0
    assert body["eligible_for_full_planning"] is True
    assert "OpenStreetMap contributors" in body["source_attribution"]
    assert "Google Maps" in body["source_attribution"]
    assert body["available_categories"] == {
        "museum": 25,
        "landmark": 40,
        "park": 20,
        "restaurant": 60,
        "cafe": 25,
        "nightlife": 25,
    }

    # Ordering: manually_verified first, then popularity_score descending, nulls last.
    assert [item["name"] for item in body["items"]] == [
        "National Museum of Art of Romania",
        "Palace of the Parliament",
        "Caru cu Bere",
        "Hidden Courtyard Bistro",
        "King Mihai I Park",
    ]

    items_by_name = {item["name"]: item for item in body["items"]}
    museum = items_by_name["National Museum of Art of Romania"]
    assert museum["source_id"] == "way/1001"
    assert museum["osm_type"] == "way"
    assert museum["osm_id"] == 1001
    assert museum["category"] == "museum"
    assert museum["admission_cost_eur"] == 24.0
    assert museum["admission_fee_status"] == "known_amount"
    assert museum["opening_hours"] == "We-Su 10:00-18:00"
    assert museum["website"] == "https://mnar.arts.ro"
    assert museum["wikidata_id"] == "Q1260679"
    assert museum["wikipedia_url"] is not None
    assert museum["price_level"] is None
    assert museum["rating"] is None
    assert museum["review_count"] is None
    assert museum["popularity_score"] == 0.72
    assert museum["is_hidden_gem"] is False
    assert museum["image_attribution"] == "Author Name, CC BY-SA 4.0"
    assert museum["curated_estimates"]["visit_duration_minutes"]["basis"] == "category_default"

    restaurant = items_by_name["Caru cu Bere"]
    assert restaurant["source"] == "google_maps"
    assert restaurant["source_id"] == "ChIJcarucubere123"
    assert restaurant["osm_type"] is None
    assert restaurant["osm_id"] is None
    assert restaurant["price_level"] == 2
    assert restaurant["rating"] == 4.6
    assert restaurant["review_count"] == 32400
    assert restaurant["popularity_score"] == 0.95
    assert restaurant["is_hidden_gem"] is False
    assert restaurant["google_maps_url"] == "https://maps.google.com/?cid=123456"
    assert restaurant["image_attribution"] == "Photo via Google Maps"

    bistro = items_by_name["Hidden Courtyard Bistro"]
    assert bistro["osm_type"] is None
    assert bistro["osm_id"] is None
    assert bistro["price_level"] is None
    assert bistro["image_url"] is None
    assert bistro["opening_hours"] is None
    assert bistro["is_hidden_gem"] is True

    park = items_by_name["King Mihai I Park"]
    assert park["admission_cost_eur"] == 0.0
    assert park["admission_fee_status"] == "free"
    assert park["popularity_score"] is None
    assert park["is_hidden_gem"] is True


def test_get_destination_pois_attribution_reflects_osm_only_destination(
    client,
    poi_db_session_factory,
) -> None:
    _insert_rows(
        poi_db_session_factory,
        [
            {
                "id": str(uuid4()),
                "destination_slug": "bled",
                "source_id": "way/2001",
                "osm_type": "way",
                "osm_id": 2001,
                "name": "Bled Castle",
                "category": "landmark",
                "interest_tags": json.dumps(["castles_palaces"]),
                "latitude": 46.3692,
                "longitude": 14.1006,
                "description": None,
                "admission_cost_eur": None,
                "admission_fee_status": "unknown",
                "opening_hours": None,
                "website": None,
                "visit_duration_minutes": 45,
                "indoor_outdoor": "outdoor",
                "price_level": None,
                "rating": None,
                "review_count": None,
                "popularity_score": 0.9,
                "is_hidden_gem": 0,
                "wikidata_id": "Q139543",
                "wikipedia_url": "https://en.wikipedia.org/wiki/Bled_Castle",
                "google_maps_url": None,
                "image_url": None,
                "image_attribution": None,
                "source": "openstreetmap_overpass",
                "source_attribution": "Data © OpenStreetMap contributors (ODbL)",
                "curated_estimates": json.dumps({}),
                "verification_status": "auto_validated",
            }
        ],
    )

    response = client.get("/api/v1/destinations/bled/pois")
    assert response.status_code == 200
    body = response.json()
    assert "OpenStreetMap" in body["source_attribution"]
    assert "Google Maps" not in body["source_attribution"]


def test_get_destination_pois_filters_by_single_repeated_and_comma_categories(
    client,
    poi_db_session_factory,
) -> None:
    _insert_sample_bucharest_pois(poi_db_session_factory)

    single = client.get("/api/v1/destinations/bucharest/pois", params={"category": "museum"})
    assert single.status_code == 200
    assert single.json()["total"] == 1
    assert [i["category"] for i in single.json()["items"]] == ["museum"]
    assert single.json()["available_categories"]["restaurant"] == 60

    repeated = client.get(
        "/api/v1/destinations/bucharest/pois",
        params=[("category", "museum"), ("category", "park")],
    )
    assert repeated.status_code == 200
    assert repeated.json()["total"] == 2
    assert {i["category"] for i in repeated.json()["items"]} == {"museum", "park"}

    comma = client.get(
        "/api/v1/destinations/bucharest/pois",
        params={"category": "museum,restaurant"},
    )
    assert comma.status_code == 200
    assert comma.json()["total"] == 2
    assert {i["category"] for i in comma.json()["items"]} == {"museum", "restaurant"}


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
    assert indoor_resp.json()["total"] == 3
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
    assert page1.json()["total"] == 5
    assert page2.json()["total"] == 5
    assert len(page1.json()["items"]) == 2
    assert len(page2.json()["items"]) == 2
    assert page1.json()["items"][0]["verification_status"] == "manually_verified"
    assert "Google Maps" in page1.json()["source_attribution"]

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
    assert response.json()["total"] == 5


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


def test_get_destination_pois_is_documented_in_openapi_with_curated_fields(client) -> None:
    response = client.get("/api/v1/openapi.json")
    assert response.status_code == 200
    spec = response.json()
    assert "/api/v1/destinations/{slug}/pois" in spec["paths"]
    op = spec["paths"]["/api/v1/destinations/{slug}/pois"]["get"]
    assert "destinations" in op["tags"]

    poi_schema = spec["components"]["schemas"]["POIItem"]
    props = poi_schema["properties"]
    for field_name in (
        "source_id",
        "osm_type",
        "osm_id",
        "price_level",
        "rating",
        "review_count",
        "popularity_score",
        "is_hidden_gem",
        "wikidata_id",
        "wikipedia_url",
        "google_maps_url",
        "image_url",
        "image_attribution",
    ):
        assert field_name in props, f"Missing {field_name} in OpenAPI POIItem"

    required_fields = set(poi_schema.get("required", []))
    assert "osm_type" not in required_fields
    assert "osm_id" not in required_fields


def test_confirmed_destination_slugs_match_seeded_catalog() -> None:
    seed_path = REPO_ROOT / "data" / "seed" / "destinations_v1.json"
    raw = json.loads(seed_path.read_text(encoding="utf-8"))
    seed_destinations = raw["destinations"] if isinstance(raw, dict) else raw
    seed_slugs = {entry["slug"] for entry in seed_destinations}
    assert CONFIRMED_DESTINATION_SLUGS == seed_slugs
    assert len(CONFIRMED_DESTINATION_SLUGS) == 35
