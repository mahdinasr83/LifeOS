"""Security primitives: Argon2id password hashing, session/CSRF tokens, and Windows DPAPI vault."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import hashlib
import hmac
import re
import secrets
import sys
from pathlib import Path

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerifyMismatchError, VerificationError

from backend.core.exceptions import AuthorizationError, ValidationError

# Argon2id tuned for responsive local desktop logins while maintaining strong memory-hardness
_PASSWORD_HASHER = PasswordHasher(
    time_cost=3,
    memory_cost=65536,  # 64 MiB
    parallelism=4,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)

_DPAPI_ENTROPY = b"LifeOS.SecretVault.v1"
_CRYPTPROTECT_UI_FORBIDDEN = 0x01
_VAULT_KEY_RE = re.compile(r"^[a-z0-9_.-]{1,64}$")


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    if not plain_password or len(plain_password) < 8:
        raise ValidationError("Password must be at least 8 characters long.", code="weak_password")
    return _PASSWORD_HASHER.hash(plain_password)


def hash_recovery_secret(secret_text: str) -> str:
    """Hash a recovery key or security answer using Argon2id (allows shorter user answers)."""
    if not secret_text or len(secret_text.strip()) < 2:
        raise ValidationError("Recovery secret cannot be empty.", code="empty_recovery_secret")
    return _PASSWORD_HASHER.hash(secret_text)


def verify_password(plain_password: str, stored_hash: str) -> tuple[bool, bool]:
    """Verify a password against an Argon2id hash. Returns (is_valid, needs_rehash)."""
    if not plain_password or not stored_hash:
        return False, False
    try:
        _PASSWORD_HASHER.verify(stored_hash, plain_password)
        return True, _PASSWORD_HASHER.check_needs_rehash(stored_hash)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False, False


def generate_session_token() -> str:
    """Generate a high-entropy opaque session token."""
    return secrets.token_urlsafe(32)


def generate_csrf_token() -> str:
    """Generate a high-entropy CSRF token bound to a session."""
    return secrets.token_urlsafe(24)


def hash_session_token(raw_token: str) -> str:
    """Hash a session token with SHA-256 before persistence or lookup."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def verify_csrf_token(expected_token: str, provided_token: str | None) -> bool:
    """Constant-time comparison of CSRF tokens."""
    if not expected_token or not provided_token:
        return False
    return hmac.compare_digest(expected_token.encode("utf-8"), provided_token.encode("utf-8"))


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", ctypes.wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


def _win32_dpapi_protect(data: bytes, entropy: bytes = _DPAPI_ENTROPY) -> bytes:
    """Encrypt bytes using Windows DPAPI (CryptProtectData) bound to current Windows user."""
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32

    in_buf = ctypes.create_string_buffer(data, len(data))
    in_blob = _DATA_BLOB(len(data), ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_char)))

    ent_buf = ctypes.create_string_buffer(entropy, len(entropy))
    ent_blob = _DATA_BLOB(len(entropy), ctypes.cast(ent_buf, ctypes.POINTER(ctypes.c_char)))

    out_blob = _DATA_BLOB()
    ok = crypt32.CryptProtectData(
        ctypes.byref(in_blob),
        "LifeOS Secret",
        ctypes.byref(ent_blob),
        None,
        None,
        _CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(out_blob),
    )
    if not ok:
        raise ctypes.WinError()

    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _win32_dpapi_unprotect(cipher_bytes: bytes, entropy: bytes = _DPAPI_ENTROPY) -> bytes:
    """Decrypt Windows DPAPI protected bytes for the current Windows user."""
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32

    in_buf = ctypes.create_string_buffer(cipher_bytes, len(cipher_bytes))
    in_blob = _DATA_BLOB(len(cipher_bytes), ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_char)))

    ent_buf = ctypes.create_string_buffer(entropy, len(entropy))
    ent_blob = _DATA_BLOB(len(entropy), ctypes.cast(ent_buf, ctypes.POINTER(ctypes.c_char)))

    out_blob = _DATA_BLOB()
    ok = crypt32.CryptUnprotectData(
        ctypes.byref(in_blob),
        None,
        ctypes.byref(ent_blob),
        None,
        None,
        _CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(out_blob),
    )
    if not ok:
        raise ctypes.WinError()

    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


class SecretVault:
    """Stores sensitive secrets (e.g., AI API keys) outside DB/Frontend using Windows DPAPI."""

    def __init__(self, vault_dir: Path) -> None:
        self.vault_dir = Path(vault_dir)

    def _secret_path(self, key_name: str) -> Path:
        cleaned = key_name.strip().lower()
        if not _VAULT_KEY_RE.match(cleaned):
            raise ValidationError("Invalid secret key identifier.", code="invalid_secret_key")
        return self.vault_dir / f"{cleaned}.dpapi"

    def set_secret(self, key_name: str, secret_value: str) -> None:
        if not secret_value:
            raise ValidationError("Secret value cannot be empty.", code="empty_secret")
        if sys.platform != "win32":
            raise AuthorizationError(
                "Windows DPAPI secret vault requires Windows.",
                code="dpapi_unavailable",
            )
        self.vault_dir.mkdir(parents=True, exist_ok=True)
        protected = _win32_dpapi_protect(secret_value.encode("utf-8"))
        self._secret_path(key_name).write_bytes(protected)

    def get_secret(self, key_name: str) -> str | None:
        path = self._secret_path(key_name)
        if not path.exists():
            return None
        if sys.platform != "win32":
            raise AuthorizationError(
                "Windows DPAPI secret vault requires Windows.",
                code="dpapi_unavailable",
            )
        raw = _win32_dpapi_unprotect(path.read_bytes())
        return raw.decode("utf-8")

    def has_secret(self, key_name: str) -> bool:
        return self._secret_path(key_name).exists()

    def delete_secret(self, key_name: str) -> bool:
        path = self._secret_path(key_name)
        if path.exists():
            path.unlink()
            return True
        return False
