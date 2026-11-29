"""Password hashing, token hashing, OTP generation, and JWT helpers."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from typing import Any, Dict

import jwt

PBKDF2_ITERATIONS = 200_000


def hash_password(password: str) -> str:
    """Hash a plaintext password using salted PBKDF2-HMAC-SHA256."""
    salt = secrets.token_hex(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    ).hex()
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${derived}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    try:
        algorithm, iter_str, salt, expected_hex = stored_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
    except ValueError:
        return False

    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        iterations,
    ).hex()
    return hmac.compare_digest(derived, expected_hex)


def hash_token(raw_value: str) -> str:
    """Return a SHA-256 hex digest of an OTP, pairing token, or session token."""
    return hashlib.sha256(raw_value.encode("utf-8")).hexdigest()


def verify_token_hash(raw_value: str, expected_hash: str) -> bool:
    """Constant-time comparison of a raw token/OTP against its SHA-256 hex digest."""
    return hmac.compare_digest(hash_token(raw_value), expected_hash)


def generate_otp_code() -> str:
    """Generate a cryptographically random 6-digit numeric OTP."""
    return f"{secrets.randbelow(1_000_000):06d}"


def create_access_token(
    subject: str,
    secret_key: str,
    expires_minutes: int = 60,
    extra_claims: Dict[str, Any] | None = None,
) -> str:
    """Create a signed HS256 JWT access token."""
    now = datetime.now(timezone.utc)
    payload: Dict[str, Any] = {
        "sub": subject,
        "iat": now,
        "exp": now + timedelta(minutes=expires_minutes),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, secret_key, algorithm="HS256")


def decode_access_token(token: str, secret_key: str) -> Dict[str, Any]:
    """Decode and validate an HS256 JWT access token."""
    return jwt.decode(token, secret_key, algorithms=["HS256"])
