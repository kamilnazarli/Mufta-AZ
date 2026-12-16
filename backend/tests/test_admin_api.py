"""Admin screens' API: garages, users and the audit log (DESIGN.md §17 item 2)."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.db.session import get_sessionmaker
from app.modules.audit.models import AuditEntry
from app.modules.garages import admin as garages_admin
from tests.market import API, HERE, PASSWORD, Market, error, market

__all__ = ["market"]


def _new_garage(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "name": "Yeni Usta",
        "description": "Brakes and suspension.",
        "phone": "+994501112233",
        "email": "info@yeni-usta.example",
        "address_line": "Nizami küç. 5",
        "city": "Bakı",
        "district": "Səbail",
        "latitude": 40.3711,
        "longitude": 49.8370,
        "owner": {
            "email": "Owner@Yeni-Usta.example",
            "full_name": "Elçin Məmmədov",
            "password": PASSWORD,
        },
    }
    body.update(overrides)
    return body


def _audit(market: Market, **params: Any) -> list[dict[str, Any]]:
    response = market.admin.get("/admin/audit-log", params=params)
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items


def _public_slugs(client: TestClient) -> set[str]:
    return {g["slug"] for g in client.get(f"{API}/garages", params={"limit": 100}).json()["items"]}


# --- Access ----------------------------------------------------------------------------


ADMIN_GETS = ["/admin/garages", "/admin/users", "/admin/audit-log"]


@pytest.mark.parametrize("path", ADMIN_GETS)
def test_admin_lists_need_an_admin(market: Market, path: str) -> None:
    anonymous = TestClient(market.admin.client.app)
    assert anonymous.get(f"{API}{path}").status_code == 401
    for actor in (market.customer, market.staff_a):
        response = actor.get(path)
        assert response.status_code == 403
        assert error(response) == "forbidden"
    assert market.admin.get(path).status_code == 200


def test_admin_actions_need_an_admin_and_csrf(market: Market) -> None:
    garage = market.garage_pending
    for actor in (market.customer, market.staff_a):
        assert actor.post("/admin/garages", _new_garage()).status_code == 403
        assert actor.post(f"/admin/garages/{garage}/verify").status_code == 403
        assert (
            actor.post(
                f"/admin/users/{market.customer.user_id}/disable", {"reason": "x"}
            ).status_code
            == 403
        )
    # No CSRF header: refused before anything changes.
    no_csrf = market.admin.client.post(f"{API}/admin/garages/{garage}/verify")
    assert no_csrf.status_code == 403
    assert error(no_csrf) == "csrf_failed"
    assert market.admin.get(f"/admin/garages/{garage}").json()["verification_status"] == "PENDING"
    assert _audit(market) == []


# --- Garages ---------------------------------------------------------------------------


def test_admin_lists_and_filters_garages(market: Market) -> None:
    listed = market.admin.get("/admin/garages", params={"limit": 100}).json()
    slugs = {g["slug"] for g in listed["items"]}
    # Pending and verified real garages; demo garages only on request.
    assert {"garage-a", "garage-pending", "garage-far"} <= slugs
    assert "garage-demo" not in slugs
    garage_a = next(g for g in listed["items"] if g["slug"] == "garage-a")
    assert set(garage_a["category_codes"]) == {"BRAKES", "ENGINE"}
    assert [m["role"] for m in garage_a["members"]] == ["OWNER"]
    assert garage_a["members"][0]["user_id"] == str(market.staff_a.user_id)

    with_demo = market.admin.get("/admin/garages", params={"include_demo": True, "limit": 100})
    assert "garage-demo" in {g["slug"] for g in with_demo.json()["items"]}

    pending = market.admin.get("/admin/garages", params={"status": "PENDING"}).json()
    assert [g["slug"] for g in pending["items"]] == ["garage-pending"]
    search = market.admin.get("/admin/garages", params={"q": "FAR"}).json()
    assert [g["slug"] for g in search["items"]] == ["garage-far"]
    # LIKE wildcards are matched literally.
    assert market.admin.get("/admin/garages", params={"q": "%"}).json()["total"] == 0

    assert market.admin.get("/admin/garages", params={"status": "NOPE"}).status_code == 422
    assert market.admin.get(f"/admin/garages/{uuid.uuid4()}").status_code == 404
    assert market.admin.get("/admin/garages/not-a-uuid").status_code == 422


def test_admin_creates_a_pending_garage_and_its_owner(market: Market) -> None:
    created = market.admin.post("/admin/garages", _new_garage())

    assert created.status_code == 201, created.text
    garage = created.json()
    assert garage["slug"] == "yeni-usta"
    assert garage["verification_status"] == "PENDING"
    assert garage["is_demo"] is False
    assert [m["full_name"] for m in garage["members"]] == ["Elçin Məmmədov"]
    # Not listed before it is verified.
    assert "yeni-usta" not in _public_slugs(market.customer.client)

    # The owner logs in (email lowercased) and works for the garage.
    owner = TestClient(market.admin.client.app)
    login = owner.post(
        f"{API}/auth/login", json={"email": "owner@yeni-usta.example", "password": PASSWORD}
    )
    assert login.status_code == 200, login.text
    assert login.json()["role"] == "GARAGE_STAFF"
    mine = owner.get(f"{API}/users/me/garages").json()
    assert [(g["slug"], g["role"]) for g in mine] == [("yeni-usta", "OWNER")]

    entries = _audit(market, entity_id=garage["id"])
    assert [e["action"] for e in entries] == ["garage.created"]
    assert entries[0]["actor_id"] == str(market.admin.user_id)
    assert entries[0]["actor_name"] == "Admin Test"
    assert entries[0]["details"]["owner_id"] == garage["members"][0]["user_id"]
    assert PASSWORD not in str(entries[0]["details"])

    # Same name again: a new slug.
    second = market.admin.post(
        "/admin/garages", _new_garage(owner={**_new_garage()["owner"], "email": "b@x.example"})
    )
    assert second.json()["slug"] == "yeni-usta-2"


def test_create_garage_is_all_or_nothing(market: Market) -> None:
    taken = _new_garage(owner={**_new_garage()["owner"], "email": market.customer.email})
    response = market.admin.post("/admin/garages", taken)
    assert response.status_code == 409
    assert error(response) == "email_taken"

    weak = market.admin.post(
        "/admin/garages", _new_garage(owner={**_new_garage()["owner"], "password": "short"})
    )
    assert weak.status_code == 422
    assert error(weak) == "password_too_short"

    abroad = market.admin.post("/admin/garages", _new_garage(latitude=35.6892, longitude=51.389))
    assert abroad.status_code == 422
    assert error(abroad) == "location_outside_azerbaijan"

    listed = market.admin.get("/admin/garages", params={"q": "Yeni"}).json()
    assert listed["total"] == 0
    assert _audit(market, entity_type="garage") == []


@pytest.mark.parametrize(
    "change",
    [
        {"name": ""},
        {"name": "x" * 121},
        {"phone": "0501112233"},
        {"email": "not-an-email"},
        {"latitude": 91},
        {"latitude": "north"},
        {"owner": {"email": "o@x.example", "full_name": "O"}},
        {"verification_status": "VERIFIED"},  # unknown fields are refused
        {
            "owner": {
                "email": "o@x.example",
                "full_name": "O",
                "password": PASSWORD,
                "role": "ADMIN",
            }
        },
    ],
)
def test_create_garage_rejects_malformed_input(market: Market, change: dict[str, Any]) -> None:
    response = market.admin.post("/admin/garages", _new_garage(**change))
    assert response.status_code == 422, response.text
    assert error(response) == "validation_error"


def test_concurrent_creates_with_the_same_name_get_different_slugs(
    market: Market, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Simulate losing the race: the first slug picked is already taken by
    # the time the insert happens.
    real = garages_admin._free_slug
    calls: list[str] = []

    def racing(db: Session, name: str) -> str:
        calls.append(name)
        return "garage-a" if len(calls) == 1 else real(db, name)

    monkeypatch.setattr(garages_admin, "_free_slug", racing)
    created = market.admin.post("/admin/garages", _new_garage(name="Garage A"))

    assert created.status_code == 201, created.text
    assert created.json()["slug"] == "garage-a-2"
    assert len(calls) == 2


def test_admin_verifies_and_suspends_a_garage(market: Market) -> None:
    garage = str(market.garage_pending)
    verified = market.admin.post(f"/admin/garages/{garage}/verify")
    assert verified.status_code == 200, verified.text
    assert verified.json()["verification_status"] == "VERIFIED"
    assert "garage-pending" in _public_slugs(market.customer.client)
    assert market.admin.post(f"/admin/garages/{garage}/verify").status_code == 200  # repeat

    no_reason = market.admin.post(f"/admin/garages/{garage}/suspend", {})
    assert no_reason.status_code == 422
    short = market.admin.post(f"/admin/garages/{garage}/suspend", {"reason": "x"})
    assert short.status_code == 422
    suspended = market.admin.post(f"/admin/garages/{garage}/suspend", {"reason": "Fake licence"})
    assert suspended.json()["verification_status"] == "SUSPENDED"
    assert "garage-pending" not in _public_slugs(market.customer.client)

    # A suspended garage no longer receives requests.
    eligible = market.customer.get(
        "/repair-requests/eligible-garages",
        params={"category_id": str(market.categories["BRAKES"]), "lat": HERE[0], "lon": HERE[1]},
    ).json()
    assert garage not in {g["garage"]["id"] for g in eligible}

    entries = _audit(market, entity_id=garage)
    assert [(e["action"], e["details"]) for e in entries] == [
        ("garage.suspended", {"from": "VERIFIED", "to": "SUSPENDED", "reason": "Fake licence"}),
        ("garage.verified", {"from": "PENDING", "to": "VERIFIED"}),
    ]


def test_demo_and_unknown_garages_cannot_be_verified(market: Market) -> None:
    demo = market.admin.post(f"/admin/garages/{market.garage_demo}/verify")
    assert demo.status_code == 409
    assert error(demo) == "demo_garage"
    assert market.admin.post(f"/admin/garages/{uuid.uuid4()}/verify").status_code == 404
    missing = market.admin.post(f"/admin/garages/{uuid.uuid4()}/suspend", {"reason": "Gone"})
    assert missing.status_code == 404
    assert _audit(market) == []


def test_admin_sets_a_garages_services(market: Market) -> None:
    garage = str(market.garage_tyres)
    body = {"category_codes": ["BRAKES", "TYRES", "BRAKES"], "service_radius_km": 25}
    updated = market.admin.put(f"/admin/garages/{garage}/services", body)

    assert updated.status_code == 200, updated.text
    assert set(updated.json()["category_codes"]) == {"BRAKES", "TYRES"}
    assert updated.json()["service_radius_km"] == 25.0
    eligible = market.customer.get(
        "/repair-requests/eligible-garages",
        params={"category_id": str(market.categories["BRAKES"]), "lat": HERE[0], "lon": HERE[1]},
    ).json()
    assert garage in {g["garage"]["id"] for g in eligible}

    unknown = market.admin.put(f"/admin/garages/{garage}/services", {"category_codes": ["NOPE"]})
    assert unknown.status_code == 422
    assert error(unknown) == "unknown_category"
    for radius in (0, 501, "far"):
        bad = market.admin.put(
            f"/admin/garages/{garage}/services",
            {"category_codes": ["TYRES"], "service_radius_km": radius},
        )
        assert bad.status_code == 422
    missing = market.admin.put(f"/admin/garages/{uuid.uuid4()}/services", {"category_codes": []})
    assert missing.status_code == 404
    assert market.customer.put(f"/admin/garages/{garage}/services", body).status_code == 403

    entries = _audit(market, entity_id=garage)
    assert [e["action"] for e in entries] == ["garage.services_set"]
    assert entries[0]["details"] == {
        "name": "Garage Tyres",
        "categories": ["BRAKES", "TYRES"],
        "service_radius_km": "25.0",
    }


# --- Users -----------------------------------------------------------------------------


def test_admin_lists_and_searches_users(market: Market) -> None:
    listed = market.admin.get("/admin/users", params={"limit": 100}).json()
    assert listed["total"] == 5
    customer = next(u for u in listed["items"] if u["email"] == market.customer.email)
    assert customer["role"] == "CUSTOMER"
    assert customer["is_active"] is True
    assert customer["last_seen_at"] is not None  # logged in by the fixture
    assert "password_hash" not in customer

    staff = market.admin.get("/admin/users", params={"role": "GARAGE_STAFF"}).json()
    assert {u["email"] for u in staff["items"]} == {"owner-a@example.az", "owner-b@example.az"}
    by_name = market.admin.get("/admin/users", params={"q": "aysel"}).json()
    assert [u["email"] for u in by_name["items"]] == ["aysel@example.az"]
    assert market.admin.get("/admin/users", params={"q": "_"}).json()["total"] == 0
    assert market.admin.get("/admin/users", params={"role": "ROOT"}).status_code == 422
    assert market.admin.get("/admin/users", params={"q": "x" * 101}).status_code == 422

    one = market.admin.get(f"/admin/users/{market.customer.user_id}")
    assert one.json()["email"] == market.customer.email
    assert market.admin.get(f"/admin/users/{uuid.uuid4()}").status_code == 404


def test_disabling_a_user_ends_their_sessions_until_enabled(market: Market) -> None:
    user = market.customer
    path = f"/admin/users/{user.user_id}"
    disabled = market.admin.post(f"{path}/disable", {"reason": "Fraudulent requests"})

    assert disabled.status_code == 200, disabled.text
    assert disabled.json()["is_active"] is False
    assert disabled.json()["last_seen_at"] is None  # every session ended
    assert user.get("/auth/me").status_code == 401
    relogin = user.client.post(
        f"{API}/auth/login", json={"email": user.email, "password": PASSWORD}
    )
    assert relogin.status_code == 403
    assert error(relogin) == "account_disabled"
    inactive = market.admin.get("/admin/users", params={"active": False}).json()
    assert [u["email"] for u in inactive["items"]] == [user.email]
    assert market.admin.post(f"{path}/disable", {"reason": "Again"}).status_code == 200  # repeat

    enabled = market.admin.post(f"{path}/enable")
    assert enabled.json()["is_active"] is True
    # The old session does not come back; a new login works.
    assert user.get("/auth/me").status_code == 401
    assert (
        user.client.post(
            f"{API}/auth/login", json={"email": user.email, "password": PASSWORD}
        ).status_code
        == 200
    )

    entries = _audit(market, entity_type="user")
    assert [(e["action"], e["details"]) for e in entries] == [
        ("user.enabled", {}),
        ("user.disabled", {"reason": "Fraudulent requests"}),
    ]


def test_admin_accounts_cannot_be_disabled_from_the_web(market: Market) -> None:
    own = market.admin.post(f"/admin/users/{market.admin.user_id}/disable", {"reason": "Oops"})
    assert own.status_code == 409
    assert error(own) == "cannot_change_admin"
    assert market.admin.get("/auth/me").status_code == 200


def test_disable_user_rejects_malformed_input(market: Market) -> None:
    path = f"/admin/users/{market.customer.user_id}/disable"
    for body in ({}, {"reason": "no"}, {"reason": "x" * 501}, {"reason": "Spam", "extra": 1}):
        response = market.admin.post(path, body)
        assert response.status_code == 422, body
    missing = market.admin.post(f"/admin/users/{uuid.uuid4()}/disable", {"reason": "Spam"})
    assert missing.status_code == 404
    assert market.admin.post("/admin/users/not-a-uuid/enable").status_code == 422
    assert market.customer.get("/auth/me").status_code == 200


# --- Audit log -------------------------------------------------------------------------


def test_audit_log_filters_and_pages(market: Market) -> None:
    for garage in (market.garage_pending, market.garage_far):
        market.admin.post(f"/admin/garages/{garage}/suspend", {"reason": "Checking papers"})
    market.admin.post(f"/admin/users/{market.other_customer.user_id}/disable", {"reason": "Spam"})

    page = market.admin.get("/admin/audit-log", params={"limit": 2}).json()
    assert page["total"] == 3
    assert len(page["items"]) == 2
    assert page["items"][0]["action"] == "user.disabled"  # newest first
    assert len(_audit(market, entity_type="garage")) == 2
    assert len(_audit(market, actor_id=str(market.admin.user_id))) == 3
    assert _audit(market, actor_id=str(market.customer.user_id)) == []
    assert market.admin.get("/admin/audit-log", params={"entity_type": "nope"}).status_code == 422


def test_audit_log_is_append_only(market: Market) -> None:
    market.admin.post(f"/admin/garages/{market.garage_pending}/verify")
    with get_sessionmaker()() as db:
        entry = db.scalars(select(AuditEntry)).one()
        for statement in (
            text("UPDATE audit_log SET action = 'garage.suspended'"),
            text("DELETE FROM audit_log"),
        ):
            with pytest.raises(DBAPIError, match="append-only"):
                db.execute(statement)
            db.rollback()
        assert db.get(AuditEntry, entry.id) is not None
