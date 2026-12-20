"""API tests for /vehicles against the PostgreSQL test database."""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text, update

from app.db.session import get_engine
from app.modules.accounts.models import User
from tests.signup import sign_up

PASSWORD = "correct horse battery"
CAR = {"make": "Toyota", "model": "Prius", "year": 2018}


def _login_as_new_customer(client: TestClient, email: str = "kamal@example.az") -> None:
    client.cookies.clear()
    response = sign_up(client, email=email, password=PASSWORD, full_name="Test Customer")
    assert response.status_code == 200


def _csrf(client: TestClient) -> dict[str, str]:
    return {"X-CSRF-Token": client.cookies["mufta_csrf"]}


def _add(client: TestClient, **overrides: Any) -> Any:
    return client.post("/api/v1/vehicles", json={**CAR, **overrides}, headers=_csrf(client))


def _patch(client: TestClient, vehicle_id: str, body: dict[str, Any]) -> Any:
    return client.patch(f"/api/v1/vehicles/{vehicle_id}", json=body, headers=_csrf(client))


def _delete(client: TestClient, vehicle_id: str) -> Any:
    return client.delete(f"/api/v1/vehicles/{vehicle_id}", headers=_csrf(client))


@pytest.fixture
def customer(api_client: TestClient) -> TestClient:
    _login_as_new_customer(api_client)
    return api_client


# --- Add ------------------------------------------------------------------


def test_add_minimal_vehicle(customer: TestClient) -> None:
    response = _add(customer)

    assert response.status_code == 201
    body = response.json()
    assert body["make"] == "Toyota"
    assert body["fuel_type"] is None
    assert body["plate_number"] is None
    assert "owner_id" not in body
    assert "archived_at" not in body


def test_add_full_vehicle_is_normalized(customer: TestClient) -> None:
    response = _add(
        customer,
        make="  land   rover ",
        model="Defender",
        year=datetime.now(UTC).year + 1,
        fuel_type="DIESEL",
        transmission="MANUAL",
        plate_number=" 10-ab  123 ",
        vin="1hgcm82633a004352",
    )

    assert response.status_code == 201
    body = response.json()
    assert body["make"] == "land rover"  # capitalization kept, spaces tidied
    assert body["plate_number"] == "10-AB 123"
    assert body["vin"] == "1HGCM82633A004352"
    assert body["fuel_type"] == "DIESEL"
    assert body["transmission"] == "MANUAL"


@pytest.mark.parametrize(
    "overrides",
    [
        {"year": 1949},
        {"year": datetime.now(UTC).year + 2},
        {"make": "   "},
        {"model": "x" * 61},
        {"fuel_type": "STEAM"},
        {"transmission": "CVT"},
        {"plate_number": "   "},
        {"plate_number": "A" * 16},
        {"vin": "1HGCM82633AO04352"},  # contains O
        {"vin": "TOO-SHORT"},
        {"owner_id": str(uuid.uuid4())},  # the owner always comes from the session
        {"archived_at": "2026-01-01T00:00:00Z"},
    ],
)
def test_add_rejects_invalid_input(customer: TestClient, overrides: dict[str, Any]) -> None:
    response = _add(customer, **overrides)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_add_requires_make_model_year(customer: TestClient) -> None:
    response = customer.post("/api/v1/vehicles", json={"make": "Toyota"}, headers=_csrf(customer))

    assert response.status_code == 422


# --- List and get ---------------------------------------------------------


def test_list_shows_own_active_vehicles_newest_first(customer: TestClient) -> None:
    first = _add(customer, model="Prius").json()
    second = _add(customer, model="Corolla").json()
    archived = _add(customer, model="Camry").json()
    _delete(customer, archived["id"])

    body = customer.get("/api/v1/vehicles").json()

    assert [v["id"] for v in body["items"]] == [second["id"], first["id"]]
    assert body["total"] == 2
    assert (body["limit"], body["offset"]) == (20, 0)


def test_list_is_paginated(customer: TestClient) -> None:
    ids = [_add(customer, model=f"Model {i}").json()["id"] for i in range(3)]

    page = customer.get("/api/v1/vehicles", params={"limit": 2, "offset": 1}).json()

    assert [v["id"] for v in page["items"]] == [ids[1], ids[0]]
    assert page["total"] == 3
    assert customer.get("/api/v1/vehicles", params={"limit": 101}).status_code == 422
    assert customer.get("/api/v1/vehicles", params={"offset": -1}).status_code == 422


def test_empty_list(customer: TestClient) -> None:
    assert customer.get("/api/v1/vehicles").json() == {
        "items": [],
        "total": 0,
        "limit": 20,
        "offset": 0,
    }


def test_get_own_vehicle(customer: TestClient) -> None:
    car = _add(customer).json()

    assert customer.get(f"/api/v1/vehicles/{car['id']}").json() == car


def test_unknown_or_malformed_id(customer: TestClient) -> None:
    assert customer.get(f"/api/v1/vehicles/{uuid.uuid4()}").status_code == 404
    assert customer.get("/api/v1/vehicles/not-a-uuid").status_code == 422


# --- Edit -----------------------------------------------------------------


def test_partial_edit(customer: TestClient) -> None:
    car = _add(customer, plate_number="10-AB-123").json()

    response = _patch(customer, car["id"], {"year": 2019, "transmission": "AUTOMATIC"})

    assert response.status_code == 200
    body = response.json()
    assert body["year"] == 2019
    assert body["transmission"] == "AUTOMATIC"
    assert body["plate_number"] == "10-AB-123"  # untouched
    assert body["make"] == "Toyota"


def test_optional_fields_can_be_cleared(customer: TestClient) -> None:
    car = _add(customer, plate_number="10-AB-123", vin="1HGCM82633A004352").json()

    body = _patch(customer, car["id"], {"plate_number": None, "vin": None}).json()

    assert body["plate_number"] is None
    assert body["vin"] is None


@pytest.mark.parametrize(
    "body",
    [
        {"make": None},
        {"year": None},
        {"year": 1900},
        {"vin": "nope"},
        {"owner_id": str(uuid.uuid4())},
    ],
)
def test_invalid_edits_are_rejected(customer: TestClient, body: dict[str, Any]) -> None:
    car = _add(customer).json()

    assert _patch(customer, car["id"], body).status_code == 422
    assert customer.get(f"/api/v1/vehicles/{car['id']}").json() == car


def test_archived_vehicle_cannot_be_edited_or_viewed(customer: TestClient) -> None:
    car = _add(customer).json()
    _delete(customer, car["id"])

    assert _patch(customer, car["id"], {"year": 2019}).status_code == 404
    assert customer.get(f"/api/v1/vehicles/{car['id']}").status_code == 404


# --- Remove (archive) -----------------------------------------------------


def test_remove_archives_and_keeps_the_record(customer: TestClient) -> None:
    car = _add(customer).json()

    assert _delete(customer, car["id"]).status_code == 204
    assert customer.get("/api/v1/vehicles").json()["total"] == 0

    with get_engine().connect() as connection:
        archived_at = connection.execute(
            text("SELECT archived_at FROM vehicles WHERE id = :id"), {"id": car["id"]}
        ).scalar_one()
    assert archived_at is not None  # still stored for repair history


def test_removing_twice_is_harmless(customer: TestClient) -> None:
    car = _add(customer).json()
    _delete(customer, car["id"])

    assert _delete(customer, car["id"]).status_code == 204


# --- Ownership ------------------------------------------------------------


def test_other_customers_vehicles_do_not_exist_for_you(api_client: TestClient) -> None:
    _login_as_new_customer(api_client, "owner@example.az")
    car = _add(api_client).json()
    _login_as_new_customer(api_client, "stranger@example.az")

    assert api_client.get("/api/v1/vehicles").json()["total"] == 0
    for response in (
        api_client.get(f"/api/v1/vehicles/{car['id']}"),
        _patch(api_client, car["id"], {"year": 2019}),
        _delete(api_client, car["id"]),
    ):
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"

    # The owner's car is untouched.
    with get_engine().connect() as connection:
        row = connection.execute(
            text("SELECT year, archived_at FROM vehicles WHERE id = :id"), {"id": car["id"]}
        ).one()
    assert row == (2018, None)


# --- Access ---------------------------------------------------------------


def test_vehicles_need_login(api_client: TestClient) -> None:
    assert api_client.get("/api/v1/vehicles").status_code == 401
    assert api_client.post("/api/v1/vehicles", json=CAR).status_code == 401


@pytest.mark.parametrize("role", ["GARAGE_STAFF", "ADMIN"])
def test_only_customers_have_vehicles(customer: TestClient, role: str) -> None:
    with get_engine().begin() as connection:
        connection.execute(update(User).values(role=role))

    response = customer.get("/api/v1/vehicles")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
    assert _add(customer).status_code == 403


def test_changes_need_csrf_token(customer: TestClient) -> None:
    car = _add(customer).json()

    for response in (
        customer.post("/api/v1/vehicles", json=CAR),
        customer.patch(f"/api/v1/vehicles/{car['id']}", json={"year": 2019}),
        customer.delete(f"/api/v1/vehicles/{car['id']}"),
    ):
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "csrf_failed"
