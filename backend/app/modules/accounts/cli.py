"""Account administration commands.

Create the first administrator (from backend/):

    uv run python -m app.modules.accounts.cli create-admin --email admin@mufta.az --full-name "..."

Set a new password for any account, e.g. when it was forgotten (this also
logs the account out everywhere):

    uv run python -m app.modules.accounts.cli set-password --email owner@example.com

The password is prompted for twice and never echoed. For automation, pipe it
in with --password-stdin. It is never accepted as a command-line argument,
which would leave it in shell history and process listings.

Confirm an account's email by hand, when its confirmation email never arrives
(it cannot log in before):

    uv run python -m app.modules.accounts.cli confirm-email --email customer@example.com
"""

import argparse
import getpass
import sys
from collections.abc import Sequence
from datetime import UTC, datetime

from pydantic import TypeAdapter, ValidationError

from app.core.errors import AppError
from app.db.session import get_sessionmaker
from app.modules.accounts import service
from app.modules.accounts.schemas import Email, FullName

_email = TypeAdapter(Email)
_full_name = TypeAdapter(FullName)


def _read_password(from_stdin: bool) -> str | None:
    if from_stdin:
        return sys.stdin.readline().rstrip("\r\n")
    password = getpass.getpass("Password: ")
    if password != getpass.getpass("Repeat password: "):
        print("Passwords do not match.", file=sys.stderr)
        return None
    return password


def _create_admin(args: argparse.Namespace) -> int:
    # Same input rules as registration through the API.
    try:
        email = _email.validate_python(args.email)
        full_name = _full_name.validate_python(args.full_name)
    except ValidationError:
        print("Invalid email or full name.", file=sys.stderr)
        return 1
    password = _read_password(args.password_stdin)
    if password is None:
        return 1
    try:
        with get_sessionmaker()() as db:
            user_id = service.create_admin(db, email=email, password=password, full_name=full_name)
    except AppError as exc:
        print(f"Could not create admin: {exc.message} ({exc.code})", file=sys.stderr)
        return 1
    print(f"Admin created: {email.lower()} (id {user_id})")
    return 0


def _set_password(args: argparse.Namespace) -> int:
    try:
        email = _email.validate_python(args.email)
    except ValidationError:
        print("Invalid email.", file=sys.stderr)
        return 1
    password = _read_password(args.password_stdin)
    if password is None:
        return 1
    try:
        with get_sessionmaker()() as db:
            service.set_password(db, email=email, new_password=password)
    except AppError as exc:
        print(f"Could not set the password: {exc.message} ({exc.code})", file=sys.stderr)
        return 1
    print(f"Password set for {email.lower()}; all of its sessions were logged out.")
    return 0


def _confirm_email(args: argparse.Namespace) -> int:
    try:
        email = _email.validate_python(args.email)
        with get_sessionmaker()() as db:
            service.confirm_email_manually(db, email=email, now=datetime.now(UTC))
    except ValidationError:
        print("Invalid email.", file=sys.stderr)
        return 1
    except AppError as exc:
        print(f"Could not confirm the email: {exc.message} ({exc.code})", file=sys.stderr)
        return 1
    print(f"Email confirmed: {email.lower()} can log in now.")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="accounts", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)

    create = commands.add_parser("create-admin", help="Create a platform administrator")
    create.add_argument("--email", required=True)
    create.add_argument("--full-name", required=True)
    create.add_argument(
        "--password-stdin", action="store_true", help="Read the password from standard input"
    )
    create.set_defaults(handler=_create_admin)

    reset = commands.add_parser(
        "set-password", help="Set a new password for an account (e.g. a forgotten one)"
    )
    reset.add_argument("--email", required=True)
    reset.add_argument(
        "--password-stdin", action="store_true", help="Read the password from standard input"
    )
    reset.set_defaults(handler=_set_password)

    confirm = commands.add_parser(
        "confirm-email", help="Mark an account's email confirmed (its email never arrived)"
    )
    confirm.add_argument("--email", required=True)
    confirm.set_defaults(handler=_confirm_email)

    args = parser.parse_args(argv)
    handler = args.handler
    result: int = handler(args)
    return result


if __name__ == "__main__":
    sys.exit(main())
