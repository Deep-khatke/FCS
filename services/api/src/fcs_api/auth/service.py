"""Authentication service: password hashing, verification, rate limiting, and JWT issuance."""

import hashlib
import hmac
import secrets
import sqlite3
import time
import uuid
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt

from ..config import settings

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_WINDOW_SECONDS = 60.0
_schema_ready = False


@contextmanager
def _auth_db() -> Generator[sqlite3.Connection, None, None]:
    """Provide a SQLite connection with auth tables initialized."""
    global _schema_ready
    from ..database import get_db, init_db

    if not _schema_ready:
        init_db()
        _schema_ready = True
    with get_db() as conn:
        yield conn


def _token_identifier(token: str) -> tuple[str, str | None]:
    """Resolve a verified token's JTI and expiry, falling back to a token digest."""
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"verify_exp": False, "verify_signature": True, "verify_aud": False},
        )
    except jwt.PyJWTError:
        return digest, None
    jti = payload.get("jti") or digest
    exp = payload.get("exp")
    expires_at = datetime.fromtimestamp(exp, UTC).isoformat() if isinstance(exp, (int, float)) else None
    return str(jti), expires_at


def hash_password(password: str, salt: str | None = None) -> str:
    """Hash password using PBKDF2-HMAC-SHA256 with 100,000 rounds."""
    if not salt:
        salt = secrets.token_hex(16)
    key = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        100000,
    )
    return f"pbkdf2_sha256$100000${salt}${key.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify raw password against stored PBKDF2 hash."""
    try:
        parts = stored_hash.split("$")
        if len(parts) == 4 and parts[0] == "pbkdf2_sha256":
            rounds = int(parts[1])
            salt = parts[2]
            expected_hex = parts[3]
            key = hashlib.pbkdf2_hmac(
                "sha256",
                password.encode("utf-8"),
                salt.encode("utf-8"),
                rounds,
            )
            return hmac.compare_digest(key.hex(), expected_hex)
        elif len(parts) == 3:
            meta, salt, expected_hex = parts
            rounds = int(meta.split(":")[2])
            key = hashlib.pbkdf2_hmac(
                "sha256",
                password.encode("utf-8"),
                salt.encode("utf-8"),
                rounds,
            )
            return hmac.compare_digest(key.hex(), expected_hex)
        return False
    except Exception:
        return False


def _prune_login_attempts(conn: sqlite3.Connection, cutoff: float) -> None:
    """Delete login attempts that have aged out of the lockout window."""
    conn.execute("DELETE FROM login_attempts WHERE attempted_at < ?", (cutoff,))


def record_failed_attempt(identifier: str) -> int:
    """Record a failed login attempt in SQLite and return current count in window."""
    now = time.time()
    cutoff = now - LOCKOUT_WINDOW_SECONDS
    with _auth_db() as conn:
        _prune_login_attempts(conn, cutoff)
        conn.execute(
            "INSERT INTO login_attempts (username, attempted_at, success) VALUES (?, ?, 0)",
            (identifier, now),
        )
        row = conn.execute(
            "SELECT COUNT(*) AS count FROM login_attempts WHERE username = ? AND success = 0",
            (identifier,),
        ).fetchone()
        return int(row["count"])


def is_rate_limited(identifier: str) -> bool:
    """Check SQLite for failed attempts exceeding maximum in the lockout window."""
    now = time.time()
    cutoff = now - LOCKOUT_WINDOW_SECONDS
    with _auth_db() as conn:
        _prune_login_attempts(conn, cutoff)
        row = conn.execute(
            "SELECT COUNT(*) AS count FROM login_attempts WHERE username = ? AND success = 0",
            (identifier,),
        ).fetchone()
        return int(row["count"]) >= MAX_FAILED_ATTEMPTS


def reset_failed_attempts(identifier: str) -> None:
    """Reset failed attempts for identifier in SQLite on successful authentication."""
    with _auth_db() as conn:
        conn.execute("DELETE FROM login_attempts WHERE username = ?", (identifier,))


def revoke_token(token: str) -> None:
    """Persist a JWT token revocation in SQLite."""
    jti, expires_at = _token_identifier(token)
    with _auth_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO revoked_tokens (jti, expires_at, revoked_at) VALUES (?, ?, ?)",
            (jti, expires_at, datetime.now(UTC).isoformat()),
        )


def is_token_revoked(token: str) -> bool:
    """Check SQLite for an explicit JWT revocation, pruning expired entries lazily."""
    jti, _ = _token_identifier(token)
    with _auth_db() as conn:
        conn.execute("DELETE FROM revoked_tokens WHERE expires_at IS NOT NULL AND expires_at < ?", (datetime.now(UTC).isoformat(),))
        row = conn.execute("SELECT 1 FROM revoked_tokens WHERE jti = ?", (jti,)).fetchone()
        return row is not None


def create_access_token(
    user_id: str,
    username: str,
    tenant_id: str | None,
    role: str,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed JWT access token with unique JTI, issuer, and audience claims."""
    expire = datetime.now(UTC) + (expires_delta or timedelta(minutes=settings.jwt_expiration_minutes))
    payload: dict[str, Any] = {
        "jti": str(uuid.uuid4()),
        "sub": user_id,
        "username": username,
        "tenant_id": tenant_id,
        "role": role,
        "iss": "federated-cyber-shield",
        "aud": "fcs-api",
        "exp": expire,
        "iat": datetime.now(UTC),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT access token, verifying expiration and revocation."""
    if is_token_revoked(token):
        raise ValueError("Token has been revoked.")

    return jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
        options={"verify_exp": True, "verify_signature": True, "verify_aud": False},
    )
