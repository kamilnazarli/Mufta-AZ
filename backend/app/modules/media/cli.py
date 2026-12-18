"""Photo storage commands.

Create the photo bucket if it does not exist (local development and CI;
from backend/, with the S3_* settings in the environment or backend/.env):

    uv run python -m app.modules.media.cli ensure-bucket

The bucket stays private: files are only read through short-lived links.
"""

import argparse
import sys
from collections.abc import Sequence

from app.core.config import get_settings
from app.modules.media.storage import S3Storage, get_storage


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.modules.media.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("ensure-bucket", help="create the photo bucket if it is missing")
    parser.parse_args(argv)

    storage = get_storage()
    if not isinstance(storage, S3Storage):  # pragma: no cover (tests override storage)
        print("Storage is not S3-compatible; nothing to do.", file=sys.stderr)
        return 1
    storage.ensure_bucket()
    print(f"Bucket ready: {get_settings().s3_bucket}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
