"""API tests for garages against the PostgreSQL test database."""

import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.modules.accounts.domain import Role
from app.modules.accounts.models import User
from app.modules.accounts.security import hash_password
from app.modules.garages.models import (
    Garage,
    GarageMembership,
    GaragePhoto,
    GarageQuestion,
    GarageReview,
    GarageService,
    GarageWorkingHours,
    ServiceCategory,
)
from tests.signup import sign_up

API = "/api/v1"
PASSWORD = "correct horse battery"

# Coordinates (all inside Azerbaijan).
NASIMI = (Decimal("40.379100"), Decimal("49.848600"))
YASAMAL = (Decimal("40.400000"), Decimal("49.800000"))
KHATAI = (Decimal("40.450000"), Decimal("49.950000"))
GANJA = (Decimal("40.682800"), Decimal("46.360600"))
YEREVAN = (40.1792, 44.4991)


@dataclass
class World:
    nasimi: Garage
    yasamal: Garage
    ganja: Garage
    demo: Garage
    pending: Garage
    suspended: Garage
    suspended_demo: Garage
    staff_email: str
    other_staff_email: str


def _user(db: Session, email: str, full_name: str, role: Role = Role.CUSTOMER) -> User:
    user = User(
        email=email,
        password_hash=hash_password(PASSWORD),
        full_name=full_name,
        role=role.value,
        email_verified_at=func.now(),  # people who can log in have confirmed their email
    )
    db.add(user)
    db.flush()
    return user


def _garage(
    db: Session,
    slug: str,
    name: str,
    city: str,
    where: tuple[Decimal, Decimal],
    status: str = "VERIFIED",
    is_demo: bool = False,
) -> Garage:
    garage = Garage(
        slug=slug,
        name=name,
        description=f"{name} description",
        phone="+994000000000",
        email=f"{slug}@example.az",
        address_line="Test küç. 1",
        city=city,
        district="Test r.",
        latitude=where[0],
        longitude=where[1],
        verification_status=status,
        is_demo=is_demo,
    )
    db.add(garage)
    db.flush()
    return garage


@pytest.fixture
def world(api_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> Iterator[World]:
    monkeypatch.setenv("SHOW_DEMO_DATA", "true")
    get_settings.cache_clear()
    with get_sessionmaker()() as db:
        categories = {c.code: c.id for c in db.scalars(select(ServiceCategory))}
        nasimi = _garage(db, "nasimi-avto", "Nəsimi Avto", "Bakı", NASIMI)
        yasamal = _garage(db, "yasamal-motors", "Yasamal Motors", "Bakı", YASAMAL)
        ganja = _garage(db, "gence-servis", "Gəncə Servis", "Gəncə", GANJA)
        demo = _garage(db, "demo-garage", "Demo Garage", "Bakı", KHATAI, "PENDING", is_demo=True)
        pending = _garage(db, "pending-garage", "Pending Garage", "Bakı", NASIMI, "PENDING")
        suspended = _garage(db, "suspended-garage", "Suspended Garage", "Bakı", NASIMI, "SUSPENDED")
        suspended_demo = _garage(
            db, "suspended-demo", "Suspended Demo", "Bakı", NASIMI, "SUSPENDED", is_demo=True
        )

        def service(garage: Garage, code: str, azn: int | None) -> None:
            price = None if azn is None else azn * 100
            db.add(
                GarageService(
                    garage_id=garage.id, service_category_id=categories[code], price_from=price
                )
            )

        service(nasimi, "ENGINE", 30)
        service(nasimi, "BRAKES", 20)
        service(yasamal, "BRAKES", 15)
        service(ganja, "ENGINE", None)
        service(demo, "OIL_SERVICE", 25)
        for garage in (pending, suspended, suspended_demo):
            service(garage, "BRAKES", 1)

        # Nəsimi is open around the clock, every day.
        for day in range(7):
            db.add(
                GarageWorkingHours(
                    garage_id=nasimi.id,
                    weekday=day,
                    opens_at=time(0),
                    closes_at=time(23, 59, 59, 999999),
                )
            )
        db.add(GaragePhoto(garage_id=nasimi.id, url="/demo/b.svg", alt="Workshop", position=1))
        db.add(GaragePhoto(garage_id=nasimi.id, url="/demo/a.svg", alt="Front", position=0))

        reviewer = _user(db, "rauf@example.az", "Rauf Həsənov")
        now = datetime.now(UTC)
        db.add(
            GarageReview(
                garage_id=nasimi.id,
                author_id=reviewer.id,
                rating=5,
                comment="Great",
                created_at=now - timedelta(days=2),
            )
        )
        db.add(
            GarageReview(
                garage_id=nasimi.id,
                author_id=reviewer.id,
                rating=4,
                comment="Good",
                created_at=now - timedelta(days=1),
            )
        )
        db.add(GarageReview(garage_id=yasamal.id, author_id=reviewer.id, rating=3))
        db.add(GarageReview(garage_id=demo.id, author_name="Aysel M.", is_demo=True, rating=5))
        db.add(GarageReview(garage_id=pending.id, author_id=reviewer.id, rating=5))

        staff = _user(db, "staff@example.az", "Staff Nasimi", Role.GARAGE_STAFF)
        other = _user(db, "other@example.az", "Staff Yasamal", Role.GARAGE_STAFF)
        db.add(GarageMembership(user_id=staff.id, garage_id=nasimi.id, role="OWNER"))
        db.add(GarageMembership(user_id=other.id, garage_id=yasamal.id, role="OWNER"))
        db.commit()
        yield World(
            nasimi,
            yasamal,
            ganja,
            demo,
            pending,
            suspended,
            suspended_demo,
            "staff@example.az",
            "other@example.az",
        )


def _slugs(response: Any) -> list[str]:
    assert response.status_code == 200, response.text
    return [item["slug"] for item in response.json()["items"]]


def _list(client: TestClient, **params: Any) -> Any:
    return client.get(f"{API}/garages", params=params)


def _register(client: TestClient, email: str = "kamal@example.az") -> None:
    client.cookies.clear()
    response = sign_up(client, email=email, password=PASSWORD, full_name="Kamal Əliyev")
    assert response.status_code == 200


def _login(client: TestClient, email: str) -> None:
    client.cookies.clear()
    body = {"email": email, "password": PASSWORD}
    assert client.post(f"{API}/auth/login", json=body).status_code == 200


def _csrf(client: TestClient) -> dict[str, str]:
    return {"X-CSRF-Token": client.cookies["mufta_csrf"]}


def _error(response: Any) -> str:
    return str(response.json()["error"]["code"])


# --- Categories and listing ------------------------------------------------------


def test_service_categories_are_public_and_ordered(api_client: TestClient) -> None:
    response = api_client.get(f"{API}/service-categories")

    assert response.status_code == 200
    body = response.json()
    assert [c["code"] for c in body][:3] == ["DIAGNOSTICS", "ENGINE", "BRAKES"]
    assert body[0]["name_az"] == "Diaqnostika"


def test_listing_is_public_and_sorted_by_rating(api_client: TestClient, world: World) -> None:
    response = _list(api_client)

    # Demo 5.0 (1 review), Nəsimi 4.5, Yasamal 3.0, Gəncə unrated last.
    assert _slugs(response) == ["demo-garage", "nasimi-avto", "yasamal-motors", "gence-servis"]
    assert response.json()["total"] == 4


def test_card_contents(api_client: TestClient, world: World) -> None:
    cards = {c["slug"]: c for c in _list(api_client).json()["items"]}
    nasimi = cards["nasimi-avto"]

    assert nasimi["rating"] == {"average": 4.5, "count": 2}
    assert nasimi["starting_price"] == {"amount": "20.00", "currency": "AZN"}
    assert [s["code"] for s in nasimi["services"]] == ["ENGINE", "BRAKES"]
    assert nasimi["cover_photo"] == {"url": "/demo/a.svg", "alt": "Front"}
    assert nasimi["is_open_now"] is True
    assert nasimi["is_verified"] is True
    assert nasimi["is_demo"] is False
    assert nasimi["distance_km"] is None
    assert nasimi["latitude"] == pytest.approx(40.3791)
    assert not {"phone", "email", "website"} & nasimi.keys()

    assert cards["gence-servis"]["starting_price"] is None  # price on request
    assert cards["gence-servis"]["is_open_now"] is None  # hours not listed
    assert cards["gence-servis"]["rating"] == {"average": None, "count": 0}
    # A demo garage is never presented as verified.
    assert cards["demo-garage"]["is_demo"] is True
    assert cards["demo-garage"]["is_verified"] is False


def test_demo_garages_hidden_when_demo_data_is_off(
    api_client: TestClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SHOW_DEMO_DATA", "false")
    get_settings.cache_clear()

    assert "demo-garage" not in _slugs(_list(api_client))
    assert api_client.get(f"{API}/garages/demo-garage").status_code == 404


@pytest.mark.parametrize("slug", ["pending-garage", "suspended-garage", "suspended-demo"])
def test_unlisted_garages_are_hidden_everywhere(
    api_client: TestClient, world: World, slug: str
) -> None:
    assert slug not in _slugs(_list(api_client))
    for path in ("", "/reviews", "/questions"):
        response = api_client.get(f"{API}/garages/{slug}{path}")
        assert response.status_code == 404
        assert _error(response) == "not_found"


def test_search_by_name(api_client: TestClient, world: World) -> None:
    assert _slugs(_list(api_client, q="yasamal")) == ["yasamal-motors"]
    assert _slugs(_list(api_client, q="NƏSIMI AVTO")) == ["nasimi-avto"]  # case-insensitive
    # LIKE wildcards are treated as text.
    assert _slugs(_list(api_client, q="%")) == []
    assert _slugs(_list(api_client, q="_")) == []


def test_filter_by_city_and_list_cities(api_client: TestClient, world: World) -> None:
    assert _slugs(_list(api_client, city="Gəncə")) == ["gence-servis"]

    cities = api_client.get(f"{API}/garages/cities").json()
    assert cities == [
        {"city": "Bakı", "garage_count": 3},
        {"city": "Gəncə", "garage_count": 1},
    ]


def test_filter_by_category_prices_that_category(api_client: TestClient, world: World) -> None:
    response = _list(api_client, category="BRAKES", sort="price")

    assert _slugs(response) == ["yasamal-motors", "nasimi-avto"]
    prices = [c["starting_price"]["amount"] for c in response.json()["items"]]
    assert prices == ["15.00", "20.00"]


def test_unknown_category_is_rejected(api_client: TestClient, world: World) -> None:
    response = _list(api_client, category="ROCKETS")
    assert response.status_code == 422
    assert _error(response) == "unknown_category"


def test_filter_by_minimum_rating(api_client: TestClient, world: World) -> None:
    assert _slugs(_list(api_client, min_rating=4)) == ["demo-garage", "nasimi-avto"]
    assert _list(api_client, min_rating=6).status_code == 422


def test_sort_by_lowest_price_puts_unpriced_last(api_client: TestClient, world: World) -> None:
    assert _slugs(_list(api_client, sort="price")) == [
        "yasamal-motors",
        "nasimi-avto",
        "demo-garage",
        "gence-servis",
    ]


def test_sort_by_distance(api_client: TestClient, world: World) -> None:
    response = _list(api_client, sort="distance", lat=40.4, lon=49.8)

    assert _slugs(response) == ["yasamal-motors", "nasimi-avto", "demo-garage", "gence-servis"]
    distances = [c["distance_km"] for c in response.json()["items"]]
    assert distances[0] == 0
    assert distances[1] == pytest.approx(4.6, abs=0.3)
    assert distances[3] == pytest.approx(293, abs=10)  # Baku to Ganja


def test_location_rules(api_client: TestClient, world: World) -> None:
    response = _list(api_client, sort="distance")
    assert (response.status_code, _error(response)) == (422, "location_required")

    response = _list(api_client, lat=40.4)
    assert (response.status_code, _error(response)) == (422, "location_incomplete")

    response = _list(api_client, lat=YEREVAN[0], lon=YEREVAN[1])
    assert (response.status_code, _error(response)) == (422, "location_outside_azerbaijan")

    response = api_client.get(f"{API}/garages/nasimi-avto", params={"lat": 55.75, "lon": 37.61})
    assert (response.status_code, _error(response)) == (422, "location_outside_azerbaijan")


def test_pagination_is_stable(api_client: TestClient, world: World) -> None:
    first = _list(api_client, limit=2, offset=0).json()
    second = _list(api_client, limit=2, offset=2).json()

    assert first["total"] == second["total"] == 4
    assert [c["slug"] for c in first["items"] + second["items"]] == _slugs(_list(api_client))


# --- Profile, reviews and questions ---------------------------------------------------


def test_profile(api_client: TestClient, world: World) -> None:
    response = api_client.get(f"{API}/garages/nasimi-avto", params={"lat": 40.4, "lon": 49.8})

    assert response.status_code == 200
    body = response.json()
    assert body["description"] == "Nəsimi Avto description"
    # Contacts stay hidden; customers reach the garage through in-app messages.
    assert not {"phone", "email", "website"} & body.keys()
    assert body["is_accepting_requests"] is True
    assert [p["alt"] for p in body["photos"]] == ["Front", "Workshop"]
    assert [
        (s["category"]["code"], s["starting_price"]["amount"]) for s in body["service_prices"]
    ] == [("ENGINE", "30.00"), ("BRAKES", "20.00")]
    assert len(body["working_hours"]) == 7
    assert body["working_hours"][0]["opens_at"] == "00:00:00"
    assert body["rating_breakdown"] == {"1": 0, "2": 0, "3": 0, "4": 1, "5": 1}
    assert body["distance_km"] == pytest.approx(4.6, abs=0.3)


def test_unknown_profile_is_404(api_client: TestClient, world: World) -> None:
    assert api_client.get(f"{API}/garages/no-such-garage").status_code == 404


def test_reviews_show_public_names_only(api_client: TestClient, world: World) -> None:
    body = api_client.get(f"{API}/garages/nasimi-avto/reviews").json()

    assert body["total"] == 2
    assert [r["comment"] for r in body["items"]] == ["Good", "Great"]  # newest first
    assert {r["author_name"] for r in body["items"]} == {"Rauf H."}
    assert "rauf@example.az" not in str(body)

    demo = api_client.get(f"{API}/garages/demo-garage/reviews").json()["items"]
    assert demo[0]["author_name"] == "Aysel M."
    assert demo[0]["is_demo"] is True


def test_asking_a_question(api_client: TestClient, world: World) -> None:
    path = f"{API}/garages/nasimi-avto/questions"
    body = {"question": "  Are you open on Sundays?  "}

    assert api_client.post(path, json=body).status_code == 401
    _register(api_client)
    response = api_client.post(path, json=body)
    assert (response.status_code, _error(response)) == (403, "csrf_failed")

    response = api_client.post(path, json=body, headers=_csrf(api_client))
    assert response.status_code == 201
    question = response.json()
    assert question["question"] == "Are you open on Sundays?"
    assert question["author_name"] == "Kamal Ə."
    assert question["answer"] is None

    listed = api_client.get(path).json()
    assert [q["id"] for q in listed["items"]] == [question["id"]]
    assert "kamal@example.az" not in str(listed)


def test_questions_and_answers_with_contact_details_are_refused(
    api_client: TestClient, world: World
) -> None:
    question_id = _ask(api_client, "nasimi-avto")
    response = api_client.post(
        f"{API}/garages/nasimi-avto/questions",
        json={"question": "What is your number? Mine is 050 123 45 67"},
        headers=_csrf(api_client),
    )
    assert (response.status_code, _error(response)) == (422, "contact_info_not_allowed")
    _login(api_client, world.staff_email)
    response = _answer(api_client, "nasimi-avto", question_id, "Write to info@nasimi.az")
    assert (response.status_code, _error(response)) == (422, "contact_info_not_allowed")


@pytest.mark.parametrize("text", ["", "Hi?", "x" * 1001])
def test_question_length_is_validated(api_client: TestClient, world: World, text: str) -> None:
    _register(api_client)
    response = api_client.post(
        f"{API}/garages/nasimi-avto/questions", json={"question": text}, headers=_csrf(api_client)
    )
    assert response.status_code == 422


def test_cannot_ask_an_unlisted_garage(api_client: TestClient, world: World) -> None:
    _register(api_client)
    response = api_client.post(
        f"{API}/garages/pending-garage/questions",
        json={"question": "Are you open?"},
        headers=_csrf(api_client),
    )
    assert response.status_code == 404


def test_questions_are_rate_limited(api_client: TestClient, world: World) -> None:
    _register(api_client)
    path = f"{API}/garages/nasimi-avto/questions"
    for i in range(10):
        body = {"question": f"Question number {i}?"}
        assert api_client.post(path, json=body, headers=_csrf(api_client)).status_code == 201

    response = api_client.post(path, json={"question": "One more?"}, headers=_csrf(api_client))
    assert (response.status_code, _error(response)) == (429, "rate_limited")
    assert int(response.headers["Retry-After"]) > 0


def _ask(client: TestClient, slug: str) -> str:
    _register(client, f"asker-{uuid.uuid4().hex[:6]}@example.az")
    response = client.post(
        f"{API}/garages/{slug}/questions",
        json={"question": "Do you repair hybrids?"},
        headers=_csrf(client),
    )
    assert response.status_code == 201
    return str(response.json()["id"])


def _answer(client: TestClient, slug: str, question_id: str, text: str = "Yes, we do.") -> Any:
    return client.post(
        f"{API}/garages/{slug}/questions/{question_id}/answer",
        json={"answer": text},
        headers=_csrf(client),
    )


def test_staff_answers_own_garage_question(api_client: TestClient, world: World) -> None:
    question_id = _ask(api_client, "nasimi-avto")
    _login(api_client, world.staff_email)

    response = _answer(api_client, "nasimi-avto", question_id)

    assert response.status_code == 200
    assert response.json()["answer"] == "Yes, we do."
    assert response.json()["answered_at"] is not None
    # Answering again corrects the answer.
    assert _answer(api_client, "nasimi-avto", question_id, "Yes, hybrids too.").status_code == 200
    listed = api_client.get(f"{API}/garages/nasimi-avto/questions").json()["items"]
    assert listed[0]["answer"] == "Yes, hybrids too."


def test_customer_cannot_answer(api_client: TestClient, world: World) -> None:
    question_id = _ask(api_client, "nasimi-avto")  # logged in as the customer who asked

    response = _answer(api_client, "nasimi-avto", question_id)
    assert (response.status_code, _error(response)) == (403, "forbidden")


def test_staff_of_another_garage_cannot_answer(api_client: TestClient, world: World) -> None:
    question_id = _ask(api_client, "nasimi-avto")
    _login(api_client, world.other_staff_email)

    # Through the other garage's slug, and through their own garage's slug.
    assert _answer(api_client, "nasimi-avto", question_id).status_code == 404
    assert _answer(api_client, "yasamal-motors", question_id).status_code == 404

    with get_sessionmaker()() as db:
        assert db.get(GarageQuestion, uuid.UUID(question_id)).answer is None  # type: ignore[union-attr]


def test_answer_needs_csrf_and_valid_ids(api_client: TestClient, world: World) -> None:
    question_id = _ask(api_client, "nasimi-avto")
    _login(api_client, world.staff_email)
    path = f"{API}/garages/nasimi-avto/questions/{question_id}/answer"

    assert api_client.post(path, json={"answer": "Yes"}).status_code == 403
    assert _answer(api_client, "nasimi-avto", str(uuid.uuid4())).status_code == 404
    assert _answer(api_client, "nasimi-avto", question_id, "   ").status_code == 422


# --- Saved garages and memberships ------------------------------------------------------


def test_saved_garages(api_client: TestClient, world: World) -> None:
    path = f"{API}/users/me/saved-garages"
    assert api_client.get(path).status_code == 401

    _register(api_client)
    for garage in (world.yasamal, world.nasimi, world.nasimi):  # saving twice is fine
        response = api_client.put(f"{path}/{garage.id}", headers=_csrf(api_client))
        assert response.status_code == 204

    body = api_client.get(path).json()
    assert [c["slug"] for c in body["items"]] == ["nasimi-avto", "yasamal-motors"]
    assert body["total"] == 2

    for _ in range(2):  # removing twice is fine
        response = api_client.delete(f"{path}/{world.nasimi.id}", headers=_csrf(api_client))
        assert response.status_code == 204
    assert [c["slug"] for c in api_client.get(path).json()["items"]] == ["yasamal-motors"]


def test_saved_garages_are_private(api_client: TestClient, world: World) -> None:
    path = f"{API}/users/me/saved-garages"
    _register(api_client, "first@example.az")
    api_client.put(f"{path}/{world.nasimi.id}", headers=_csrf(api_client))

    _register(api_client, "second@example.az")
    assert api_client.get(path).json()["items"] == []


def test_cannot_save_unlisted_or_unknown_garage(api_client: TestClient, world: World) -> None:
    _register(api_client)
    path = f"{API}/users/me/saved-garages"
    for garage_id in (world.pending.id, uuid.uuid4()):
        assert api_client.put(f"{path}/{garage_id}", headers=_csrf(api_client)).status_code == 404
    assert api_client.put(f"{path}/{world.nasimi.id}").status_code == 403  # no CSRF


def test_my_garages(api_client: TestClient, world: World) -> None:
    assert api_client.get(f"{API}/users/me/garages").status_code == 401

    _login(api_client, world.staff_email)
    assert api_client.get(f"{API}/users/me/garages").json() == [
        {
            "garage_id": str(world.nasimi.id),
            "slug": "nasimi-avto",
            "name": "Nəsimi Avto",
            "role": "OWNER",
        }
    ]

    _register(api_client)
    assert api_client.get(f"{API}/users/me/garages").json() == []
