from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.core import database
from app.main import app
from app.schemas import APIModel, PaginatedResponse

client = TestClient(app)


def test_openapi_schema_is_served_under_api_v1():
    response = client.get("/api/v1/openapi.json")
    assert response.status_code == 200

    schema = response.json()
    assert schema["info"]["title"] == "Voyage API"
    assert "/api/v1/health" in schema["paths"]
    assert "/api/v1/health/db" in schema["paths"]

    components = schema["components"]["schemas"]
    assert "HealthResponse" in components
    assert "DatabaseHealthResponse" in components
    assert "ErrorResponse" in components


def test_swagger_docs_points_to_v1_openapi():
    response = client.get("/docs")
    assert response.status_code == 200
    assert "/api/v1/openapi.json" in response.text


def test_not_found_returns_standard_error_envelope():
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    assert response.json() == {
        "error": "not_found",
        "message": "Not Found",
        "details": [],
    }


def test_api_model_strips_whitespace_and_reads_attributes():
    class SampleItem(APIModel):
        name: str

    orm_obj = SimpleNamespace(name="  Lisbon  ")
    parsed = SampleItem.model_validate(orm_obj)
    assert parsed.name == "Lisbon"

    page = PaginatedResponse[SampleItem](items=[parsed], total=1, limit=20, offset=0)
    assert page.model_dump() == {
        "items": [{"name": "Lisbon"}],
        "total": 1,
        "limit": 20,
        "offset": 0,
    }


def test_normalize_database_url_and_configuration_detection():
    assert (
        database.normalize_database_url("postgresql://user:pass@host:5432/db")
        == "postgresql+psycopg://user:pass@host:5432/db"
    )
    assert (
        database.normalize_database_url("postgres://user:pass@host:5432/db")
        == "postgresql+psycopg://user:pass@host:5432/db"
    )
    assert (
        database.normalize_database_url("postgresql+psycopg://user:pass@host:5432/db")
        == "postgresql+psycopg://user:pass@host:5432/db"
    )

    assert not database.is_database_configured("")
    assert not database.is_database_configured(
        "postgresql+psycopg://postgres:pw@db.your-project-ref.supabase.co:5432/postgres",
    )
    assert database.is_database_configured("sqlite:///:memory:")


def test_health_db_returns_ok_when_connected(monkeypatch):
    monkeypatch.setattr(
        "app.api.v1.router.check_db_connection",
        lambda: (True, "connected"),
    )
    response = client.get("/api/v1/health/db")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}


def test_health_db_returns_503_when_unconfigured(monkeypatch):
    monkeypatch.setattr(
        "app.api.v1.router.check_db_connection",
        lambda: (False, "unconfigured"),
    )
    response = client.get("/api/v1/health/db")
    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "database": "unconfigured"}


def test_health_db_returns_503_when_unavailable(monkeypatch):
    monkeypatch.setattr(
        "app.api.v1.router.check_db_connection",
        lambda: (False, "unavailable"),
    )
    response = client.get("/api/v1/health/db")
    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "database": "unavailable"}


def test_check_db_connection_against_in_memory_sqlite(monkeypatch):
    database.reset_engine_cache()
    monkeypatch.setattr(database.settings, "database_url", "sqlite:///:memory:")
    try:
        assert database.check_db_connection() == (True, "connected")
    finally:
        database.reset_engine_cache()
