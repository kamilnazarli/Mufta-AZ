"""Fills a local database with made-up content through the normal use cases, so
every business rule applies. Dates are spread over the past weeks."""

import secrets
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.modules.accounts import admin as accounts_admin
from app.modules.accounts import service as accounts
from app.modules.accounts.domain import Language
from app.modules.bookings import service as bookings
from app.modules.bookings.domain import BookingStatus, ProposalItemKind
from app.modules.community import service as community
from app.modules.community.domain import AuthorRole
from app.modules.demo.data import GARAGE, PEOPLE, POSTS
from app.modules.garages import service as garages
from app.modules.media.domain import OwnerType, process_photo
from app.modules.media.storage import Storage
from app.modules.repair_requests import service as repair_requests
from app.modules.repair_requests.domain import ItemInput, ItemKind, PriceType
from app.modules.vehicles import service as vehicles
from app.modules.vehicles.domain import FuelType, Transmission

REPAIR_TITLE = "Əyləc basanda cırıltı səsi"


class _Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now


@contextmanager
def _dated(db: Session, clock: _Clock) -> Iterator[None]:
    """New rows get the clock's time instead of the database's."""

    def stamp(session: Session, _context: Any, _instances: Any) -> None:
        for row in session.new:
            for field in ("created_at", "updated_at"):
                if hasattr(row, field) and getattr(row, field) is None:
                    setattr(row, field, clock.now)

    event.listen(db, "before_flush", stamp)
    try:
        yield
    finally:
        event.remove(db, "before_flush", stamp)


def find_user(db: Session, email: str) -> uuid.UUID | None:
    users, _ = accounts_admin.list_users(db, q=email, role=None, active=None, limit=50, offset=0)
    return next((u.id for u in users if u.email == email.lower()), None)


def _email(key: str) -> str:
    return f"{key}@mufta-demo.example"


def seed_community(db: Session, *, garage_id: uuid.UUID, now: datetime) -> int:
    """Add the demo posts with comments and likes. Returns how many were added;
    0 when the demo people already exist (seeded before)."""
    if any(find_user(db, _email(key)) for key in PEOPLE):
        return 0
    staff_id = garages.member_user_ids(db, garage_id)[0]
    categories = {c.code: c.id for c in garages.list_categories(db)}
    clock = _Clock(now - timedelta(days=60))
    with _dated(db, clock):
        people = {
            # Nobody logs in as them: the password is random and thrown away.
            key: accounts.register_customer(
                db,
                email=_email(key),
                password=secrets.token_urlsafe(32),
                full_name=name,
                phone=None,
                preferred_language=Language.AZ,
                now=clock.now,
            ).user.id
            for key, name in PEOPLE.items()
        }
        for post in POSTS:
            clock.now = now - timedelta(days=post.days_ago, hours=3)
            make, model, year = post.car or (None, None, None)
            view = community.create_post(
                db,
                author_id=people[post.author],
                author_role=AuthorRole.CUSTOMER,
                data=community.NewPost(
                    category_id=categories[post.category],
                    title=post.title,
                    body=post.body,
                    car_make=make,
                    car_model=model,
                    car_year=year,
                ),
            )
            for author, body in post.comments:
                clock.now += timedelta(minutes=50)
                by_garage = author == GARAGE
                community.add_comment(
                    db,
                    author_id=staff_id if by_garage else people[author],
                    author_role=AuthorRole.GARAGE_STAFF if by_garage else AuthorRole.CUSTOMER,
                    post_id=view.id,
                    body=body,
                )
            for key in post.likes:
                community.set_like(db, user_id=people[key], post_id=view.id, liked=True)
    return len(POSTS)


def seed_repair(
    db: Session,
    *,
    customer_id: uuid.UUID,
    garage_id: uuid.UUID,
    latitude: float,
    longitude: float,
    storage: Storage | None,
    photo_dir: Path,
    now: datetime,
    auto_days: int,
) -> uuid.UUID | None:
    """One finished brake repair: request, offer, booking, progress with photos, approved
    extra work, confirmation and review. Returns the booking id; None if it exists.
    Without `storage` the progress updates have no photos."""
    existing, _ = repair_requests.list_my_requests(
        db, customer_id=customer_id, statuses=None, limit=100, offset=0
    )
    if any(r.title == REPAIR_TITLE for r in existing):
        return None
    staff_id = garages.member_user_ids(db, garage_id)[0]
    brakes = next(c.id for c in garages.list_categories(db) if c.code == "BRAKES")
    # 09:00 in Baku (UTC+4), so every step falls in the daytime.
    morning = now.astimezone(UTC).replace(hour=5, minute=0, second=0, microsecond=0)
    clock = _Clock(morning - timedelta(days=6))

    with _dated(db, clock):
        car = vehicles.add_vehicle(
            db,
            owner_id=customer_id,
            data=vehicles.VehicleData(
                make="Toyota",
                model="Corolla",
                year=2016,
                fuel_type=FuelType.PETROL,
                transmission=Transmission.AUTOMATIC,
            ),
        )
        request = repair_requests.create_request(
            db,
            customer_id=customer_id,
            data=repair_requests.NewRequest(
                vehicle_id=car.id,
                service_category_id=brakes,
                title=REPAIR_TITLE,
                symptoms="Aşağı sürətdə əyləc basanda ön təkərlərdən cırıltı səsi gəlir. "
                "Son günlər səs güclənib.",
                latitude=latitude,
                longitude=longitude,
                district="Nərimanov",
                address_details=None,
                garage_ids=[garage_id],
            ),
            max_recipients=1,
        )
        clock.now += timedelta(hours=2)
        start = (clock.now + timedelta(days=2)).replace(minute=0, second=0, microsecond=0)
        quote = repair_requests.submit_quotation(
            db,
            user_id=staff_id,
            garage_id=garage_id,
            request_id=request.id,
            data=repair_requests.NewQuotation(
                price_type=PriceType.ESTIMATE,
                items=[
                    ItemInput(ItemKind.DIAGNOSTIC, "Əyləc sisteminin yoxlanması", Decimal(1), 1000),
                    ItemInput(ItemKind.LABOR, "Ön bəndlərin dəyişdirilməsi", Decimal(1), 3000),
                    ItemInput(ItemKind.PART, "Ön əyləc bəndləri (dəst)", Decimal(1), 7000),
                ],
                estimated_duration_hours=3,
                notes="Diskləri yerində yoxlayacağıq. Əlavə iş lazım olsa, əvvəlcə soruşacağıq.",
                appointment_options=[start],
            ),
            now=clock.now,
        )
        clock.now += timedelta(hours=3)
        booking, _ = bookings.accept_quotation(
            db,
            customer_id=customer_id,
            request_id=request.id,
            quotation_id=quote.id,
            appointment=start,
            now=clock.now,
            auto_days=auto_days,
        )

        def move(target: BookingStatus) -> None:
            bookings.change_status(
                db,
                user_id=staff_id,
                garage_id=garage_id,
                booking_id=booking.id,
                target=target,
                note=None,
                now=clock.now,
                auto_days=auto_days,
            )

        def progress(message: str, photo: str) -> None:
            seen = {p.id for p in booking.progress}
            view = bookings.post_progress(
                db,
                user_id=staff_id,
                garage_id=garage_id,
                booking_id=booking.id,
                message=message,
                now=clock.now,
                auto_days=auto_days,
            )
            added = max((p for p in view.progress if p.id not in seen), key=lambda p: p.created_at)
            path = photo_dir / photo
            if storage is not None and path.is_file():
                bookings.add_booking_photo(
                    db,
                    storage,
                    user_id=staff_id,
                    garage_id=garage_id,
                    booking_id=booking.id,
                    owner_type=OwnerType.PROGRESS_UPDATE,
                    owner_id=added.id,
                    photo=process_photo(path.read_bytes()),
                    max_photos=1,
                )

        clock.now = start
        move(BookingStatus.IN_REPAIR)
        clock.now += timedelta(minutes=30)
        progress("Avtomobil qaldırıldı, ön əyləclər yoxlanılır.", "repair-bay.jpg")
        clock.now += timedelta(minutes=30)
        view = bookings.propose_additional_work(
            db,
            user_id=staff_id,
            garage_id=garage_id,
            booking_id=booking.id,
            reason="Ön disklər yeyilib. Yeni bəndlərlə səs qalmasın deyə "
            "disklərin yonulmasını təklif edirik.",
            items=[
                bookings.ProposalItemInput(
                    ProposalItemKind.LABOR, "Ön disklərin yonulması", Decimal(2), 1500
                )
            ],
            now=clock.now,
            auto_days=auto_days,
        )
        clock.now += timedelta(minutes=20)
        bookings.decide_proposal(
            db,
            customer_id=customer_id,
            booking_id=booking.id,
            proposal_id=view.proposals[0].id,
            approve=True,
            note="Razıyam.",
            now=clock.now,
            auto_days=auto_days,
        )
        clock.now += timedelta(hours=2)
        progress("Disklər yonuldu, yeni bəndlər quraşdırıldı.", "alloy-wheel.jpg")
        clock.now += timedelta(minutes=20)
        move(BookingStatus.AWAITING_CONFIRMATION)
        clock.now += timedelta(hours=3)
        bookings.confirm_completion(
            db, customer_id=customer_id, booking_id=booking.id, now=clock.now, auto_days=auto_days
        )
        clock.now += timedelta(minutes=10)
        bookings.review_booking(
            db,
            customer_id=customer_id,
            booking_id=booking.id,
            rating=5,
            comment="Səs tam kəsildi. Əlavə işi əvvəlcədən soruşdular, qiymət aydın idi.",
            now=clock.now,
            auto_days=auto_days,
        )
    return booking.id
