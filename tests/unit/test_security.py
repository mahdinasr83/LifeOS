"""Unit tests for Argon2id password hashing, CSRF checks, and Windows DPAPI SecretVault."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from backend.core.exceptions import ValidationError
from backend.core.security import (
    SecretVault,
    hash_password,
    hash_session_token,
    verify_csrf_token,
    verify_password,
)


def test_argon2id_hashing_and_verification() -> None:
    hashed = hash_password("StrongPass!2026")
    assert hashed.startswith("$argon2id$")

    ok, needs_rehash = verify_password("StrongPass!2026", hashed)
    assert ok is True
    assert needs_rehash is False

    bad_ok, _ = verify_password("WrongPass!2026", hashed)
    assert bad_ok is False

    with pytest.raises(ValidationError):
        hash_password("short")


def test_session_token_hash_and_csrf_verification() -> None:
    h1 = hash_session_token("raw-token-abc")
    h2 = hash_session_token("raw-token-abc")
    assert h1 == h2
    assert h1 != "raw-token-abc"

    assert verify_csrf_token("csrf-secret-123", "csrf-secret-123") is True
    assert verify_csrf_token("csrf-secret-123", "wrong") is False
    assert verify_csrf_token("csrf-secret-123", None) is False


@pytest.mark.skipif(sys.platform != "win32", reason="Windows DPAPI test requires win32")
def test_windows_dpapi_secret_vault_roundtrip(tmp_path: Path) -> None:
    vault = SecretVault(tmp_path / "vault")
    secret_key = "demo-secret-key-for-dpapi-roundtrip-check"
    vault.set_secret("openai_api_key", secret_key)

    assert vault.has_secret("openai_api_key") is True
    stored_blob = (tmp_path / "vault" / "openai_api_key.dpapi").read_bytes()
    assert secret_key.encode("utf-8") not in stored_blob

    assert vault.get_secret("openai_api_key") == secret_key
    assert vault.delete_secret("openai_api_key") is True
    assert vault.has_secret("openai_api_key") is False
    assert vault.get_secret("openai_api_key") is None


def test_secret_vault_rejects_invalid_key_names(tmp_path: Path) -> None:
    vault = SecretVault(tmp_path / "vault")
    with pytest.raises(ValidationError):
        vault.set_secret("../escape", "value12345")
