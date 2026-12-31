"""Unit tests for PBKDF2 password hashing and JWT token issuance."""

from datetime import timedelta

import pytest

from fcs_api.auth import service as auth_service
from fcs_api.auth.service import (
    create_access_token,
    decode_access_token,
    hash_password,
    is_rate_limited,
    record_failed_attempt,
    reset_failed_attempts,
    revoke_token,
    verify_password,
)
from fcs_api.database import _local


def test_password_hashing_and_verification():
    raw_password = "SecureSOCPassword2026!"
    hashed = hash_password(raw_password)

    assert hashed != raw_password
    assert hashed.startswith("pbkdf2_sha256$")

    # Correct password succeeds
    assert verify_password(raw_password, hashed) is True

    # Wrong password fails
    assert verify_password("WrongPassword123", hashed) is False


def test_jwt_token_creation_and_decoding():
    token = create_access_token(
        user_id="usr_test_01",
        username="analyst_bob",
        tenant_id="rural-isp-alpha",
        role="SECURITY_ANALYST",
        expires_delta=timedelta(minutes=60),
    )

    assert isinstance(token, str)
    payload = decode_access_token(token)

    assert payload["sub"] == "usr_test_01"
    assert payload["username"] == "analyst_bob"
    assert payload["tenant_id"] == "rural-isp-alpha"
    assert payload["role"] == "SECURITY_ANALYST"


def test_revocation_persists_across_simulated_restart():
    token = create_access_token(
        user_id="usr_revoked",
        username="revoked_user",
        tenant_id="rural-isp-alpha",
        role="SECURITY_RESPONDER",
        expires_delta=timedelta(minutes=30),
    )
    revoke_token(token)
    try:
        with pytest.raises(ValueError, match="Token has been revoked"):
            decode_access_token(token)

        auth_service._schema_ready = False
        for conn in getattr(_local, "connections", {}).values():
            conn.close()
        _local.connections = {}

        with pytest.raises(ValueError, match="Token has been revoked"):
            decode_access_token(token)
    finally:
        auth_service._schema_ready = False
        for conn in getattr(_local, "connections", {}).values():
            conn.close()
        _local.connections = {}
        with auth_service._auth_db() as conn:
            conn.execute("DELETE FROM revoked_tokens")


def test_failed_login_attempts_accumulate_in_sqlite():
    identifier = "sqlite_bruteforce_user"
    reset_failed_attempts(identifier)
    try:
        for expected in range(1, 6):
            assert record_failed_attempt(identifier) == expected
            assert is_rate_limited(identifier) is (expected >= 5)

        auth_service._schema_ready = False
        for conn in getattr(_local, "connections", {}).values():
            conn.close()
        _local.connections = {}

        assert is_rate_limited(identifier) is True
        reset_failed_attempts(identifier)
        assert is_rate_limited(identifier) is False
    finally:
        reset_failed_attempts(identifier)
