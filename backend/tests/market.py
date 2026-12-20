"""A small marketplace for Phase 3 API tests: a customer, garages and their staff.

Each actor has its own TestClient (own cookies) on the same app instance.
"""

import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db.session import get_sessionmaker
from app.modules.accounts.domain import Role
from app.modules.accounts.models import User
from app.modules.accounts.security import hash_password
from app.modules.garages.models import Garage, GarageMembership, GarageService, ServiceCategory

API = "/api/v1"
PASSWORD = "correct horse battery"

# Baku: Nəsimi district and nearby; Gəncə is far away.
HERE = (40.3893, 49.8474)
NEAR = (Decimal("40.395"), Decimal("49.850"))
NEAR2 = (Decimal("40.380"), Decimal("49.860"))
GANJA = (Decimal("40.6828"), Decimal("46.3606"))


@dataclass
class Actor:
    client: TestClient
    user_id: uuid.UUID
    email: str

    def csrf(self) -> dict[str, str]:
        return {"X-CSRF-Token": self.client.cookies["mufta_csrf"]}

    def get(self, path: str, **kwargs: Any) -> Any:
        return self.client.get(f"{API}{path}", **kwargs)

    def post(self, path: str, json: Any = None) -> Any:
        return self.client.post(f"{API}{path}", json=json, headers=self.csrf())

    def patch(self, path: str, json: Any = None) -> Any:
        return self.client.patch(f"{API}{path}", json=json, headers=self.csrf())

    def put(self, path: str, json: Any = None) -> Any:
        return self.client.put(f"{API}{path}", json=json, headers=self.csrf())

    def delete(self, path: str) -> Any:
        return self.client.delete(f"{API}{path}", headers=self.csrf())


@dataclass
class Market:
    customer: Actor
    other_customer: Actor
    staff_a: Actor  # owner of garage A
    staff_b: Actor  # owner of garage B
    admin: Actor
    garage_a: uuid.UUID  # verified, BRAKES + ENGINE, near
    garage_b: uuid.UUID  # verified, BRAKES, near
    garage_pending: uuid.UUID  # PENDING, BRAKES, near
    garage_far: uuid.UUID  # verified, BRAKES, Gəncə
    garage_tyres: uuid.UUID  # verified, TYRES only, near
    garage_demo: uuid.UUID  # demo, BRAKES, near
    categories: dict[str, uuid.UUID]
    vehicle_id: str

    def new_request(self, **overrides: Any) -> Any:
        body = {
            "vehicle_id": self.vehicle_id,
            "service_category_id": str(self.categories["BRAKES"]),
            "title": "Brakes squeal",
            "symptoms": "Front brakes squeal when stopping at low speed.",
            "latitude": HERE[0],
            "longitude": HERE[1],
            "district": "Nəsimi",
            "address_details": "Füzuli küç. 10, mənzil 5",
            "garage_ids": [str(self.garage_a), str(self.garage_b)],
        }
        body.update(overrides)
        return self.customer.post("/repair-requests", body)

    def quote(self, staff: Actor, garage_id: uuid.UUID, request_id: str, **overrides: Any) -> Any:
        body = {
            "price_type": "ESTIMATE",
            "items": [
                {
                    "kind": "LABOR",
                    "description": "Replace pads",
                    "quantity": "1.5",
                    "unit_price": "30",
                },
                {
                    "kind": "PART",
                    "description": "Brake pads",
                    "quantity": "2",
                    "unit_price": "45.25",
                },
                {"kind": "DIAGNOSTIC", "description": "Check", "quantity": "1", "unit_price": "0"},
            ],
            "estimated_duration_hours": 3,
            "notes": "Pads are worn.",
            "appointment_options": [
                (datetime.now(UTC) + timedelta(days=2)).replace(second=0, microsecond=0).isoformat()
            ],
        }
        body.update(overrides)
        return staff.post(f"/garage/{garage_id}/repair-requests/{request_id}/quotations", body)


def _user(db: Any, email: str, role: Role) -> User:
    user = User(
        email=email,
        password_hash=hash_password(PASSWORD),
        full_name=email.split("@")[0].title() + " Test",
        role=role.value,
        email_verified_at=func.now(),  # people who can log in have confirmed their email
    )
    db.add(user)
    db.flush()
    return user


def _garage(
    db: Any,
    slug: str,
    where: tuple[Decimal, Decimal],
    categories: list[uuid.UUID],
    status: str = "VERIFIED",
    is_demo: bool = False,
    owner: User | None = None,
) -> uuid.UUID:
    garage = Garage(
        slug=slug,
        name=slug.replace("-", " ").title(),
        phone="+994000000000",
        email=f"{slug}@example.az",
        address_line="Test küç. 1",
        city="Bakı",
        district="Nəsimi",
        latitude=where[0],
        longitude=where[1],
        verification_status=status,
        is_demo=is_demo,
    )
    db.add(garage)
    db.flush()
    for category_id in categories:
        db.add(GarageService(garage_id=garage.id, service_category_id=category_id))
    if owner is not None:
        db.add(GarageMembership(user_id=owner.id, garage_id=garage.id, role="OWNER"))
    return garage.id


def _login(app: Any, email: str, user_id: uuid.UUID) -> Actor:
    client = TestClient(app, raise_server_exceptions=False)
    response = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return Actor(client, user_id, email)


@pytest.fixture
def market(api_client: TestClient) -> Iterator[Market]:
    with get_sessionmaker()() as db:
        categories = {c.code: c.id for c in db.scalars(select(ServiceCategory))}
        brakes, engine, tyres = categories["BRAKES"], categories["ENGINE"], categories["TYRES"]
        customer = _user(db, "aysel@example.az", Role.CUSTOMER)
        other = _user(db, "rauf@example.az", Role.CUSTOMER)
        owner_a = _user(db, "owner-a@example.az", Role.GARAGE_STAFF)
        owner_b = _user(db, "owner-b@example.az", Role.GARAGE_STAFF)
        admin = _user(db, "admin@example.az", Role.ADMIN)
        ids = {
            "a": _garage(db, "garage-a", NEAR, [brakes, engine], owner=owner_a),
            "b": _garage(db, "garage-b", NEAR2, [brakes], owner=owner_b),
            "pending": _garage(db, "garage-pending", NEAR, [brakes], status="PENDING"),
            "far": _garage(db, "garage-far", GANJA, [brakes]),
            "tyres": _garage(db, "garage-tyres", NEAR, [tyres]),
            "demo": _garage(db, "garage-demo", NEAR, [brakes], status="PENDING", is_demo=True),
        }
        db.commit()
        users = {u.email: u.id for u in (customer, other, owner_a, owner_b, admin)}

    app = api_client.app
    actors = {email: _login(app, email, user_id) for email, user_id in users.items()}
    cust = actors["aysel@example.az"]
    car = cust.post(
        "/vehicles", {"make": "Toyota", "model": "Prius", "year": 2018, "plate_number": "10-AB-123"}
    )
    assert car.status_code == 201, car.text
    try:
        yield Market(
            customer=cust,
            other_customer=actors["rauf@example.az"],
            staff_a=actors["owner-a@example.az"],
            staff_b=actors["owner-b@example.az"],
            admin=actors["admin@example.az"],
            garage_a=ids["a"],
            garage_b=ids["b"],
            garage_pending=ids["pending"],
            garage_far=ids["far"],
            garage_tyres=ids["tyres"],
            garage_demo=ids["demo"],
            categories=categories,
            vehicle_id=car.json()["id"],
        )
    finally:
        for actor in actors.values():
            actor.client.close()


def error(response: Any) -> str:
    code: str = response.json()["error"]["code"]
    return code
