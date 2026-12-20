"""Made-up community posts and one example repair, for local demonstrations.

    uv run python -m app.modules.demo.cli seed --customer-email customer@example.com \\
        --garage-slug some-garage

Adds 10 community posts with comments, and one finished brake repair between
that customer and that garage (verified, offering BRAKES). Safe to repeat:
what is already there is skipped. Refused in staging and production, because
community posts have no "Demo" label.
"""

import argparse
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.session import get_sessionmaker
from app.modules.demo import service
from app.modules.garages import service as garages
from app.modules.media.storage import get_storage

# Only in a checkout of the repository; elsewhere the repair gets no photos.
PHOTO_DIR = Path(__file__).resolve().parents[3].parent / "frontend/public/demo/garages"


def _seed(args: argparse.Namespace) -> int:
    settings = get_settings()
    if settings.environment not in ("local", "ci"):
        print("Demo content is only for local databases.", file=sys.stderr)
        return 1
    now = datetime.now(UTC)
    has_photos = PHOTO_DIR.is_dir()
    try:
        with get_sessionmaker()() as db:
            customer_id = service.find_user(db, args.customer_email)
            if customer_id is None:
                print("No account has that customer email.", file=sys.stderr)
                return 1
            garage = garages.get_profile(
                db, slug=args.garage_slug, include_demo=False, origin=None, now=now
            )
            booking_id = service.seed_repair(
                db,
                customer_id=customer_id,
                garage_id=garage.id,
                latitude=garage.latitude,
                longitude=garage.longitude,
                storage=get_storage() if has_photos else None,
                photo_dir=PHOTO_DIR,
                now=now,
                auto_days=settings.auto_confirm_days,
            )
            posts = service.seed_community(db, garage_id=garage.id, now=now)
    except AppError as exc:
        print(f"Could not add the demo content: {exc.message} ({exc.code})", file=sys.stderr)
        return 1
    if not has_photos:
        print("Demo photos not found: the repair has no photos.")
    print(f"Example repair: {f'added, booking {booking_id}' if booking_id else 'already there'}.")
    print(f"Community posts: {f'added {posts}' if posts else 'already there'}.")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="demo", description="Local demo content")
    commands = parser.add_subparsers(dest="command", required=True)
    seed = commands.add_parser("seed", help="Add community posts and one example repair")
    seed.add_argument("--customer-email", required=True)
    seed.add_argument("--garage-slug", required=True)
    seed.set_defaults(handler=_seed)
    args = parser.parse_args(argv)
    result: int = args.handler(args)
    return result


if __name__ == "__main__":
    sys.exit(main())
