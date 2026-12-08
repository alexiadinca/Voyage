"""Tests for VOY-40 (VOY-130 / VOY-132): owner-scoped PDF export of the latest saved itinerary."""

import io
from datetime import date
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.core.rate_limit import limiter
from app.main import app
from app.services.itinerary_pdf import (
    format_date_range,
    format_money,
    group_days,
    itinerary_pdf_filename,
    printable,
)
from tests.test_trip_save import (  # noqa: F401 (fixtures)
    PARIS_CAFE_ID,
    PARIS_ID,
    PARIS_LANDMARK_UNKNOWN_FEE_ID,
    PARIS_MUSEUM_ID,
    PARIS_PARK_ID,
    _auth_headers,
    _create_trip_draft,
    client,
    db_session_factory,
)


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    limiter.reset()
    yield
    limiter.reset()


def _pdf_text(content: bytes) -> str:
    reader = PdfReader(io.BytesIO(content))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _export(api: TestClient, trip_id: str, user_id: str):
    return api.get(f"/api/v1/trips/{trip_id}/export.pdf", headers=_auth_headers(user_id))


def _save_multi_day_trip(api: TestClient, user_id: str) -> dict:
    """A three-day Paris trip: two stops on day 1, two on day 2, day 3 left free."""
    draft = _create_trip_draft(
        api,
        user_id,
        destination_id=PARIS_ID,
        start_date="2026-07-01",
        end_date="2026-07-03",
        total_budget_eur=1500,
        traveler_count=2,
    )
    response = api.post(
        f"/api/v1/trips/{draft['id']}/save",
        headers=_auth_headers(user_id),
        json={
            # Submitted out of order on purpose: the export follows the saved order.
            "items": [
                {
                    "poi_id": PARIS_PARK_ID,
                    "scheduled_date": "2026-07-02",
                    "start_time": "15:00:00",
                    "end_time": "16:00:00",
                },
                {
                    "poi_id": PARIS_MUSEUM_ID,
                    "scheduled_date": "2026-07-01",
                    "start_time": "09:00:00",
                    "end_time": "11:00:00",
                },
                {
                    "poi_id": PARIS_LANDMARK_UNKNOWN_FEE_ID,
                    "scheduled_date": "2026-07-02",
                    "start_time": "10:00:00",
                    "end_time": "10:45:00",
                },
                {
                    "poi_id": PARIS_CAFE_ID,
                    "scheduled_date": "2026-07-01",
                    "start_time": "11:30:00",
                    "end_time": "12:15:00",
                    "notes": "Try the hot chocolate.",
                },
            ],
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def _assert_matches_saved(text: str, saved: dict) -> None:
    """The export shows the saved destination, dates, ordered visits, local times and costs."""
    assert saved["destination"]["city"] in text
    assert saved["destination"]["country"] in text
    start = date.fromisoformat(saved["start_date"])
    end = date.fromisoformat(saved["end_date"])
    assert format_date_range(start, end) in text

    ordered = sorted(
        saved["itinerary_items"],
        key=lambda item: (item["scheduled_date"], item["start_time"]),
    )
    cursor = -1
    for item in ordered:
        position = text.find(item["name"], cursor + 1)
        assert position > cursor, f"{item['name']} is missing or out of order"
        cursor = position
        assert item["start_time"][:5] in text
        assert item["end_time"][:5] in text

    estimate = saved["cost_estimate"]
    assert format_money(estimate["estimated_total_eur"]) in text
    assert format_money(estimate["user_budget_eur"]) in text
    breakdown = estimate["cost_breakdown"]
    for key in ("accommodation_eur", "food_eur", "local_transport_eur", "attractions_eur"):
        assert format_money(breakdown[key]) in text


def test_export_requires_authentication(client):  # noqa: F811
    assert client.get(f"/api/v1/trips/{uuid4()}/export.pdf").status_code == 401


def test_owner_export_matches_the_saved_multi_day_itinerary(client):  # noqa: F811
    user_id = str(uuid4())
    saved = _save_multi_day_trip(client, user_id)

    response = _export(client, saved["id"], user_id)

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == (
        'attachment; filename="voyage-paris-2026-07-01.pdf"'
    )
    assert response.headers["cache-control"] == "no-store"
    assert response.content.startswith(b"%PDF")

    text = _pdf_text(response.content)
    _assert_matches_saved(text, saved)
    assert "Wednesday, 1 July" in text
    assert "Thursday, 2 July" in text
    assert "Friday, 3 July" in text  # free day still listed
    assert "Try the hot chocolate." in text
    assert "All times are local to Paris (Europe/Paris)" in text


def test_export_after_a_saved_edit_shows_the_revised_visit(client):  # noqa: F811
    user_id = str(uuid4())
    saved = _save_multi_day_trip(client, user_id)
    museum = next(i for i in saved["itinerary_items"] if i["poi_id"] == PARIS_MUSEUM_ID)

    before = _pdf_text(_export(client, saved["id"], user_id).content)
    assert "Louvre Museum" in before

    edit = client.patch(
        f"/api/v1/trips/{saved['id']}/items/{museum['id']}",
        headers=_auth_headers(user_id),
        json={"start_time": "08:15:00", "end_time": "10:20:00", "notes": "Booked entry"},
    )
    assert edit.status_code == 200, edit.text
    revised = edit.json()

    after = _pdf_text(_export(client, saved["id"], user_id).content)
    _assert_matches_saved(after, revised)
    assert "08:15" in after
    assert "10:20" in after
    assert "Booked entry" in after
    assert "Booked entry" not in before


def test_another_account_cannot_export_the_trip(client):  # noqa: F811
    owner_id = str(uuid4())
    other_id = str(uuid4())
    saved = _save_multi_day_trip(client, owner_id)
    _create_trip_draft(client, other_id, destination_id=PARIS_ID)

    response = _export(client, saved["id"], other_id)

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert _export(client, str(uuid4()), owner_id).status_code == 404


def test_trip_without_saved_itinerary_cannot_be_exported(client):  # noqa: F811
    user_id = str(uuid4())
    draft = _create_trip_draft(client, user_id, destination_id=PARIS_ID)

    response = _export(client, draft["id"], user_id)

    assert response.status_code == 409
    assert response.json()["error"] == "conflict"


def test_openapi_documents_pdf_export():
    schema = TestClient(app).get("/api/v1/openapi.json").json()
    operation = schema["paths"]["/api/v1/trips/{trip_id}/export.pdf"]["get"]
    assert "application/pdf" in operation["responses"]["200"]["content"]


def test_printable_drops_glyphs_the_fonts_cannot_draw():
    assert printable("Tokyo Tower 東京タワー") == "Tokyo Tower"
    assert printable("Poiana Brașov · Café") == "Poiana Brașov · Café"
    assert printable("東京タワー", "Landmark") == "Landmark"
    assert printable(None, "Stop") == "Stop"


def test_date_range_and_money_formatting():
    assert format_date_range(date(2026, 7, 1), date(2026, 7, 3)) == "1 – 3 July 2026"
    assert format_date_range(date(2026, 6, 28), date(2026, 7, 3)) == "28 June – 3 July 2026"
    assert (
        format_date_range(date(2026, 12, 30), date(2027, 1, 2))
        == "30 December 2026 – 2 January 2027"
    )
    assert format_money(1180) == "€1,180"
    assert format_money(-35.4) == "-€35"


def test_group_days_and_filename(client):  # noqa: F811
    user_id = str(uuid4())
    saved = _save_multi_day_trip(client, user_id)
    detail = client.get(
        f"/api/v1/trips/{saved['id']}/itinerary", headers=_auth_headers(user_id)
    ).json()

    from app.schemas.trip_save import SavedTripDetailResponse

    model = SavedTripDetailResponse.model_validate(detail)
    days = group_days(model)
    assert [d.day.isoformat() for d in days] == ["2026-07-01", "2026-07-02", "2026-07-03"]
    assert [len(d.items) for d in days] == [2, 2, 0]
    assert [i.name for i in days[1].items] == ["Historic Passage", "Canal Saint-Martin Walk"]
    assert itinerary_pdf_filename(model) == "voyage-paris-2026-07-01.pdf"
