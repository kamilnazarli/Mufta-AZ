"""Tests: demo data, garage onboarding and the garages command-line tool."""

import io
import re
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.geo import in_azerbaijan
from app.db.session import get_sessionmaker
from app.modules.accounts.models import User
from app.modules.audit.models import AuditEntry
from app.modules.garages import admin, cli
from app.modules.garages.demo_data import DEMO_GARAGES, PHOTO_DIR
from app.modules.garages.domain import SLUG_PATTERN, VerificationStatus
from app.modules.garages.models import (
    Garage,
    GarageMembership,
    GaragePhoto,
    GarageQuestion,
    GarageReview,
    GarageService,
    GarageWorkingHours,
    SavedGarage,
    ServiceCategory,
)

API = "/api/v1"
PASSWORD = "correct horse battery"
NOW = datetime(2026, 12, 10, 12, tzinfo=UTC)


def _db() -> Session:
    return get_sessionmaker()()


def _count(db: Session, model: type, *where: object) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*where)) or 0  # type: ignore[arg-type]


def _new_garage(**overrides: object) -> admin.NewGarage:
    values: dict[str, object] = {
        "name": "Real Garage",
        "address_line": "Füzuli küç. 1",
        "city": "Bakı",
        "latitude": Decimal("40.39"),
        "longitude": Decimal("49.85"),
    }
    values.update(overrides)
    return admin.NewGarage(**values)  # type: ignore[arg-type]


def _owner(email: str = "owner@example.az") -> admin.NewOwner:
    return admin.NewOwner(email=email, full_name="Garage Owner", password=PASSWORD)


@pytest.fixture
def demo_on(api_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("SHOW_DEMO_DATA", "true")
    get_settings.cache_clear()
    return api_client


# --- The demo data itself (no database) -----------------------------------------


def test_demo_data_is_well_formed() -> None:
    slugs = [g.slug for g in DEMO_GARAGES]
    assert len(slugs) == len(set(slugs)) >= 8
    for garage in DEMO_GARAGES:
        assert re.fullmatch(SLUG_PATTERN, garage.slug)
        assert in_azerbaijan(float(garage.latitude), float(garage.longitude)), garage.slug
        # Fictional contact details only: unassigned +994 00 and a reserved domain.
        assert garage.phone.startswith("+99400")
        assert garage.email.endswith(".example")
        assert 3 <= len(garage.reviews) <= 8
        assert all(1 <= r.rating <= 5 for r in garage.reviews)
    assert {g.city for g in DEMO_GARAGES} >= {"Bakı", "Sumqayıt", "Gəncə"}


def test_demo_photos_exist_in_the_frontend() -> None:
    public = Path(__file__).resolve().parents[2] / "frontend" / "public"
    for garage in DEMO_GARAGES:
        for file, _alt in garage.photos:
            assert (public / PHOTO_DIR.lstrip("/") / file).is_file(), file


# --- Seeding --------------------------------------------------------------------------


def test_seed_demo_creates_listed_demo_garages(demo_on: TestClient) -> None:
    with _db() as db:
        result = admin.seed_demo(db, DEMO_GARAGES, now=NOW)
        assert result == admin.SeedResult(created=len(DEMO_GARAGES), updated=0)
        assert _count(db, Garage, Garage.is_demo.is_(True)) == len(DEMO_GARAGES)
        assert _count(db, GarageReview, GarageReview.is_demo.is_(False)) == 0
        assert _count(db, Garage, Garage.verification_status == "VERIFIED") == 0

    body = demo_on.get(f"{API}/garages", params={"limit": 100}).json()
    assert body["total"] == len(DEMO_GARAGES)
    assert all(c["is_demo"] and not c["is_verified"] for c in body["items"])


def test_seed_demo_is_idempotent_and_keeps_user_content(demo_on: TestClient) -> None:
    with _db() as db:
        admin.seed_demo(db, DEMO_GARAGES, now=NOW)
        user = User(email="u@example.az", password_hash="x", full_name="U", role="CUSTOMER")
        db.add(user)
        db.flush()
        garage = db.scalars(select(Garage).where(Garage.slug == DEMO_GARAGES[0].slug)).one()
        db.add(GarageQuestion(garage_id=garage.id, author_id=user.id, question="Open today?"))
        db.add(SavedGarage(user_id=user.id, garage_id=garage.id))
        db.commit()
        before = {
            model: _count(db, model)
            for model in (Garage, GarageService, GarageWorkingHours, GaragePhoto, GarageReview)
        }

        result = admin.seed_demo(db, DEMO_GARAGES, now=NOW)

        assert result == admin.SeedResult(created=0, updated=len(DEMO_GARAGES))
        assert {model: _count(db, model) for model in before} == before
        assert _count(db, GarageQuestion) == 1
        assert _count(db, SavedGarage) == 1


def test_seed_demo_never_overwrites_a_real_garage(demo_on: TestClient) -> None:
    with _db() as db:
        db.add(
            Garage(
                slug=DEMO_GARAGES[1].slug,
                name="Real One",
                address_line="x",
                city="Bakı",
                latitude=Decimal("40.4"),
                longitude=Decimal("49.8"),
                verification_status="VERIFIED",
            )
        )
        db.commit()

        with pytest.raises(AppError) as error:
            admin.seed_demo(db, DEMO_GARAGES, now=NOW)

        assert error.value.code == "slug_taken"
        # All or nothing: the first demo garage was not left behind either.
        assert _count(db, Garage) == 1
        assert db.scalars(select(Garage.name)).one() == "Real One"


def test_remove_demo_keeps_real_garages(demo_on: TestClient) -> None:
    with _db() as db:
        admin.seed_demo(db, DEMO_GARAGES, now=NOW)
        admin.create_garage(db, garage=_new_garage(), owner=_owner())

        assert admin.remove_demo(db) == len(DEMO_GARAGES)

        assert db.scalars(select(Garage.slug)).all() == ["real-garage"]
        assert _count(db, GarageReview) == 0
        assert _count(db, GarageService) == 0
        assert _count(db, ServiceCategory) == 10  # reference data stays


# --- Onboarding a real garage ------------------------------------------------------------


def test_create_garage_makes_pending_garage_owner_and_membership(demo_on: TestClient) -> None:
    with _db() as db:
        created = admin.create_garage(db, garage=_new_garage(), owner=_owner())

        garage = db.get(Garage, created.garage_id)
        owner = db.get(User, created.owner_id)
        assert garage is not None and owner is not None
        assert created.slug == "real-garage"
        assert garage.verification_status == "PENDING"
        assert garage.is_demo is False
        assert owner.role == "GARAGE_STAFF"
        membership = db.scalars(select(GarageMembership)).one()
        assert (membership.user_id, membership.garage_id, membership.role) == (
            owner.id,
            garage.id,
            "OWNER",
        )

    # Pending garages are not listed; the owner can log in and sees the garage.
    assert demo_on.get(f"{API}/garages/real-garage").status_code == 404
    login = {"email": "owner@example.az", "password": PASSWORD}
    assert demo_on.post(f"{API}/auth/login", json=login).status_code == 200
    assert [g["slug"] for g in demo_on.get(f"{API}/users/me/garages").json()] == ["real-garage"]


def test_command_line_actions_are_audited_without_an_actor(demo_on: TestClient) -> None:
    with _db() as db:
        created = admin.create_garage(db, garage=_new_garage(), owner=_owner())
        admin.set_verification(db, slug=created.slug, status=VerificationStatus.VERIFIED)
        admin.set_verification(db, slug=created.slug, status=VerificationStatus.VERIFIED)
        admin.set_services(db, slug=created.slug, category_codes=["BRAKES"])
        entries = db.scalars(select(AuditEntry).order_by(AuditEntry.created_at)).all()

        assert {e.action for e in entries} == {
            "garage.created",
            "garage.verified",
            "garage.services_set",
        }
        assert len(entries) == 3  # the repeated verify changed nothing
        assert all(e.actor_id is None and e.entity_id == created.garage_id for e in entries)


def test_verify_lists_the_garage_and_suspend_hides_it(demo_on: TestClient) -> None:
    with _db() as db:
        admin.create_garage(db, garage=_new_garage(), owner=_owner())

        admin.set_verification(db, slug="real-garage", status=VerificationStatus.VERIFIED)
        card = demo_on.get(f"{API}/garages/real-garage").json()
        assert card["is_verified"] is True

        admin.set_verification(db, slug="real-garage", status=VerificationStatus.SUSPENDED)
        assert demo_on.get(f"{API}/garages/real-garage").status_code == 404


def test_demo_garages_cannot_be_verified(demo_on: TestClient) -> None:
    with _db() as db:
        admin.seed_demo(db, DEMO_GARAGES, now=NOW)
        with pytest.raises(AppError) as error:
            admin.set_verification(
                db, slug=DEMO_GARAGES[0].slug, status=VerificationStatus.VERIFIED
            )
        assert error.value.code == "demo_garage"


def test_same_name_gets_a_numbered_slug(demo_on: TestClient) -> None:
    with _db() as db:
        first = admin.create_garage(db, garage=_new_garage(), owner=_owner("a@example.az"))
        second = admin.create_garage(db, garage=_new_garage(), owner=_owner("b@example.az"))
        third = admin.create_garage(db, garage=_new_garage(), owner=_owner("c@example.az"))
    assert [first.slug, second.slug, third.slug] == [
        "real-garage",
        "real-garage-2",
        "real-garage-3",
    ]


@pytest.mark.parametrize(
    ("garage", "owner", "code"),
    [
        (
            _new_garage(latitude=Decimal("40.18"), longitude=Decimal("44.50")),
            _owner(),
            "location_outside_azerbaijan",
        ),  # Yerevan
        (_new_garage(), admin.NewOwner("owner@example.az", "Owner", "short"), "password_too_short"),
        (_new_garage(), _owner("taken@example.az"), "email_taken"),
    ],
)
def test_create_garage_is_all_or_nothing(
    demo_on: TestClient, garage: admin.NewGarage, owner: admin.NewOwner, code: str
) -> None:
    with _db() as db:
        db.add(User(email="taken@example.az", password_hash="x", full_name="T", role="CUSTOMER"))
        db.commit()

        with pytest.raises(AppError) as error:
            admin.create_garage(db, garage=garage, owner=owner)

        assert error.value.code == code
        assert _count(db, Garage) == 0
        assert _count(db, GarageMembership) == 0
        assert _count(db, User) == 1


# --- Command-line tool --------------------------------------------------------------------


def test_cli_seed_and_remove(demo_on: TestClient, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["seed-demo"]) == 0
    assert f"{len(DEMO_GARAGES)} created" in capsys.readouterr().out
    assert cli.main(["seed-demo"]) == 0
    assert f"{len(DEMO_GARAGES)} refreshed" in capsys.readouterr().out
    assert cli.main(["remove-demo"]) == 0
    assert f"Removed {len(DEMO_GARAGES)}" in capsys.readouterr().out


def test_cli_create_and_verify_garage(
    demo_on: TestClient, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(PASSWORD + "\n"))
    args = [
        "create-garage", "--name", "Əhməd Usta", "--city", "Bakı", "--address", "Nizami küç. 3",
        "--lat", "40.38", "--lon", "49.84", "--phone", "+994000009999",
        "--owner-email", "AHMED@example.az", "--owner-name", "Əhməd Usta", "--password-stdin",
    ]  # fmt: skip

    assert cli.main(args) == 0
    out = capsys.readouterr().out
    assert "ehmed-usta" in out
    assert PASSWORD not in out
    assert cli.main(["verify-garage", "--slug", "ehmed-usta"]) == 0
    assert demo_on.get(f"{API}/garages/ehmed-usta").json()["phone"] == "+994000009999"


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--owner-email", "not-an-email"], "Invalid owner email"),
        (["--lat", "abc"], "Invalid owner email, owner name, phone or coordinates"),
        (["--lat", "55.75", "--lon", "37.61"], "location_outside_azerbaijan"),
    ],
)
def test_cli_create_garage_rejects_bad_input(
    demo_on: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    args: list[str],
    message: str,
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(PASSWORD + "\n"))
    base = {
        "--name": "Bad Garage", "--city": "Bakı", "--address": "x 1", "--lat": "40.38",
        "--lon": "49.84", "--owner-email": "o@example.az", "--owner-name": "Owner",
    }  # fmt: skip
    base.update(dict(zip(args[::2], args[1::2], strict=True)))
    argv = ["create-garage", "--password-stdin"] + [x for pair in base.items() for x in pair]

    assert cli.main(argv) == 1
    assert message in capsys.readouterr().err
    with _db() as db:
        assert _count(db, Garage) == 0


def test_cli_verify_unknown_garage_fails(
    demo_on: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["verify-garage", "--slug", "nope"]) == 1
    assert "not_found" in capsys.readouterr().err
