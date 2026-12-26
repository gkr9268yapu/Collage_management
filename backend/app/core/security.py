"""Passwords and login tokens.

- Passwords are stored only as argon2 hashes.
- Access token: a signed JWT that lives `access_token_minutes` (default 60).
- Refresh token: a long random string; only its SHA-256 hash is stored in `refresh_tokens`.
"""
import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings

_hasher = PasswordHash.recommended()
_DUMMY_HASH = _hasher.hash("timing-protection-dummy")
_ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> tuple[bool, str | None]:
    """Returns (is_valid, new_hash_or_None). A new hash is returned when the
    hashing settings were upgraded, so the caller can store it."""
    return _hasher.verify_and_update(password, password_hash)


def verify_dummy(password: str) -> None:
    """Spend the same time as a real check, so attackers cannot tell from the
    response time whether a login ID exists."""
    _hasher.verify(password, _DUMMY_HASH)


def create_access_token(user_id: int, role: str, device_id: int) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "role": role,
        "did": device_id,  # which phone or browser (login_devices)
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=get_settings().access_token_minutes),
    }
    return jwt.encode(payload, get_settings().jwt_secret, algorithm=_ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Raises jwt.PyJWTError if the token is invalid, expired or not an access token."""
    payload = jwt.decode(
        token,
        get_settings().jwt_secret,
        algorithms=[_ALGORITHM],
        options={"require": ["exp", "sub", "type"]},
    )
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("not an access token")
    return payload


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode()).hexdigest()


def new_refresh_token() -> tuple[str, str]:
    """Returns (raw token for the app, hash for the database)."""
    raw = secrets.token_urlsafe(48)
    return raw, hash_token(raw)


def generate_temporary_password() -> str:
    """12 random URL-safe characters, given once to a new user by the admin."""
    return secrets.token_urlsafe(9)
