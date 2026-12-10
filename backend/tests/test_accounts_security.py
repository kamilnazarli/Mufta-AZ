"""Unit tests for password hashing and session/CSRF tokens."""

from app.modules.accounts.security import (
    burn_password_check,
    hash_password,
    hash_token,
    new_token,
    password_needs_rehash,
    token_matches,
    verify_password,
)


def test_password_hash_is_argon2id_and_not_plaintext() -> None:
    password_hash = hash_password("correct horse battery")

    assert password_hash.startswith("$argon2id$")
    assert "correct horse battery" not in password_hash
    assert not password_needs_rehash(password_hash)


def test_same_password_hashes_differently_each_time() -> None:
    assert hash_password("correct horse battery") != hash_password("correct horse battery")


def test_verify_password_accepts_right_and_rejects_wrong() -> None:
    password_hash = hash_password("correct horse battery")

    assert verify_password(password_hash, "correct horse battery")
    assert not verify_password(password_hash, "wrong horse battery")


def test_verify_password_rejects_malformed_hash() -> None:
    assert not verify_password("not-a-hash", "anything at all")


def test_burn_password_check_does_not_raise() -> None:
    burn_password_check("whatever password")


def test_tokens_are_random_and_long() -> None:
    tokens = {new_token() for _ in range(100)}

    assert len(tokens) == 100
    assert all(len(token) >= 43 for token in tokens)  # 32 bytes, base64url


def test_token_hash_is_sha256_and_matches_only_its_token() -> None:
    token = new_token()
    token_hash = hash_token(token)

    assert len(token_hash) == 32
    assert token_matches(token, token_hash)
    assert not token_matches(new_token(), token_hash)
