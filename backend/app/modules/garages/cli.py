"""Garage administration commands (run from backend/).

    uv run python -m app.modules.garages.cli seed-demo
    uv run python -m app.modules.garages.cli remove-demo
    uv run python -m app.modules.garages.cli create-garage --name "..." --city Bakı \\
        --address "..." --lat 40.39 --lon 49.85 --owner-email owner@example.az \\
        --owner-name "..."
    uv run python -m app.modules.garages.cli verify-garage --slug some-garage
    uv run python -m app.modules.garages.cli suspend-garage --slug some-garage

create-garage makes a PENDING garage plus its owner's garage-staff account;
the owner's password is prompted for twice (or read with --password-stdin) and
is never accepted as an argument. The garage is listed after verify-garage.
"""

import argparse
import getpass
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from pydantic import TypeAdapter, ValidationError

from app.core.errors import AppError
from app.db.session import get_sessionmaker
from app.modules.accounts.schemas import Email, FullName, Phone
from app.modules.garages import admin
from app.modules.garages.demo_data import DEMO_GARAGES
from app.modules.garages.domain import NAME_MAX_LENGTH, VerificationStatus

_email = TypeAdapter(Email)
_full_name = TypeAdapter(FullName)
_phone = TypeAdapter(Phone)


def _read_password(from_stdin: bool) -> str | None:
    if from_stdin:
        return sys.stdin.readline().rstrip("\r\n")
    password = getpass.getpass("Owner password: ")
    if password != getpass.getpass("Repeat password: "):
        print("Passwords do not match.", file=sys.stderr)
        return None
    return password


def _run(action: Callable[[], str]) -> int:
    try:
        print(action())
    except AppError as exc:
        print(f"Failed: {exc.message} ({exc.code})", file=sys.stderr)
        return 1
    return 0


def _seed_demo(_args: argparse.Namespace) -> int:
    def action() -> str:
        with get_sessionmaker()() as db:
            result = admin.seed_demo(db, DEMO_GARAGES, now=datetime.now(UTC))
        return f"Demo garages: {result.created} created, {result.updated} refreshed."

    return _run(action)


def _remove_demo(_args: argparse.Namespace) -> int:
    def action() -> str:
        with get_sessionmaker()() as db:
            return f"Removed {admin.remove_demo(db)} demo garages."

    return _run(action)


def _text(value: str, max_length: int) -> str | None:
    text = " ".join(value.split())
    return text if 0 < len(text) <= max_length else None


def _create_garage(args: argparse.Namespace) -> int:
    try:
        email = _email.validate_python(args.owner_email)
        full_name = _full_name.validate_python(args.owner_name)
        phone = _phone.validate_python(args.phone) if args.phone else None
        latitude, longitude = Decimal(args.lat), Decimal(args.lon)
    except (ValidationError, InvalidOperation):
        print("Invalid owner email, owner name, phone or coordinates.", file=sys.stderr)
        return 1
    name = _text(args.name, NAME_MAX_LENGTH)
    address = _text(args.address, 255)
    city = _text(args.city, 80)
    district = _text(args.district, 80) if args.district else None
    if name is None or address is None or city is None:
        print("Name, address and city are required (and not too long).", file=sys.stderr)
        return 1
    password = _read_password(args.password_stdin)
    if password is None:
        return 1

    def action() -> str:
        with get_sessionmaker()() as db:
            created = admin.create_garage(
                db,
                garage=admin.NewGarage(
                    name=name,
                    address_line=address,
                    city=city,
                    district=district,
                    latitude=latitude,
                    longitude=longitude,
                    phone=phone,
                ),
                owner=admin.NewOwner(email=email, full_name=full_name, password=password),
            )
        return (
            f"Garage created (PENDING, not listed yet): {created.slug}\n"
            f"Owner account: {email.lower()}\n"
            f"List it with: verify-garage --slug {created.slug}"
        )

    return _run(action)


def _set_status(status: VerificationStatus) -> Callable[[argparse.Namespace], int]:
    def handler(args: argparse.Namespace) -> int:
        def action() -> str:
            with get_sessionmaker()() as db:
                admin.set_verification(db, slug=args.slug, status=status)
            return f"{args.slug}: {status.value}"

        return _run(action)

    return handler


def _set_services(args: argparse.Namespace) -> int:
    try:
        radius = Decimal(args.radius_km) if args.radius_km else None
    except InvalidOperation:
        print("Invalid radius.", file=sys.stderr)
        return 1
    codes = [c.strip().upper() for c in args.categories if c.strip()]

    def action() -> str:
        with get_sessionmaker()() as db:
            admin.set_services(db, slug=args.slug, category_codes=codes, service_radius_km=radius)
        return f"{args.slug}: offers {', '.join(codes) or 'nothing'}"

    return _run(action)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="garages", description="Garage administration")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("seed-demo", help="Add or refresh the fictional demo garages").set_defaults(
        handler=_seed_demo
    )
    commands.add_parser("remove-demo", help="Delete all demo garages").set_defaults(
        handler=_remove_demo
    )

    create = commands.add_parser("create-garage", help="Create a garage and its owner account")
    create.add_argument("--name", required=True)
    create.add_argument("--city", required=True)
    create.add_argument("--address", required=True)
    create.add_argument("--district")
    create.add_argument("--lat", required=True)
    create.add_argument("--lon", required=True)
    create.add_argument("--phone", help="Business phone, E.164 (+994...); hidden")
    create.add_argument("--owner-email", required=True)
    create.add_argument("--owner-name", required=True)
    create.add_argument(
        "--password-stdin", action="store_true", help="Read the owner password from stdin"
    )
    create.set_defaults(handler=_create_garage)

    services = commands.add_parser(
        "set-services", help="Set the service categories a garage offers (and its radius)"
    )
    services.add_argument("--slug", required=True)
    services.add_argument(
        "--categories", nargs="*", default=[], help="Category codes, e.g. BRAKES ENGINE"
    )
    services.add_argument("--radius-km", help="Service radius in km (default 15)")
    services.set_defaults(handler=_set_services)

    for name, status, help_text in (
        ("verify-garage", VerificationStatus.VERIFIED, "Mark a garage verified (listed)"),
        ("suspend-garage", VerificationStatus.SUSPENDED, "Suspend a garage (hidden)"),
    ):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("--slug", required=True)
        command.set_defaults(handler=_set_status(status))

    args = parser.parse_args(argv)
    result: int = args.handler(args)
    return result


if __name__ == "__main__":
    sys.exit(main())
