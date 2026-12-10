"""Password hashing (Argon2id) and opaque session/CSRF tokens.

Never log or return passwords, password hashes, or raw tokens.
"""

import hashlib
import hmac
import secrets
from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

# argon2-cffi's defaults use Argon2id with the RFC 9106 low-memory profile.
_hasher = PasswordHasher()

TOKEN_BYTES = 32


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """True when the hash uses older parameters and should be replaced on next login."""
    return _hasher.check_needs_rehash(password_hash)


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    return _hasher.hash(secrets.token_urlsafe(16))


def burn_password_check(password: str) -> None:
    """Spend the same time as a real check, for logins with an unknown email.

    This keeps response timing from revealing whether an account exists.
    """
    verify_password(_dummy_hash(), password)


def new_token() -> str:
    """A random, URL-safe token for a cookie (32 bytes of entropy)."""
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_token(token: str) -> bytes:
    """SHA-256 of a token. Only this hash is stored in the database."""
    return hashlib.sha256(token.encode()).digest()


def token_matches(token: str, expected_hash: bytes) -> bool:
    return hmac.compare_digest(hash_token(token), expected_hash)
