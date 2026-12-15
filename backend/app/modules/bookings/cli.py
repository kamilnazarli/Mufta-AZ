"""Booking maintenance from the command line.

    python -m app.modules.bookings.cli complete-overdue

Completes bookings the customer did not confirm or dispute within
AUTO_CONFIRM_DAYS (3) of the garage marking them done. The API also does this
whenever bookings are read, so running this on a schedule (e.g. hourly) only
keeps rarely opened bookings up to date.
"""

import argparse
import sys
from collections.abc import Sequence
from datetime import UTC, datetime

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.modules.bookings import service


def _complete_overdue(_args: argparse.Namespace) -> int:
    with get_sessionmaker()() as db:
        count = service.settle_overdue(
            db, now=datetime.now(UTC), auto_days=get_settings().auto_confirm_days
        )
    print(f"Completed {count} overdue booking(s).")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bookings", description="Booking maintenance")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "complete-overdue", help="Complete bookings past the confirmation window"
    ).set_defaults(handler=_complete_overdue)
    args = parser.parse_args(argv)
    result: int = args.handler(args)
    return result


if __name__ == "__main__":
    sys.exit(main())
