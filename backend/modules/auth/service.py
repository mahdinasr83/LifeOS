"""Authentication, session management, auto-lock, and password lifecycle service."""

from __future__ import annotations

import json
import secrets
from dataclasses import dataclass
from datetime import timedelta

from backend.core.database import DatabaseManager, new_id, utc_now, utc_now_iso
from backend.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from backend.core.security import (
    generate_csrf_token,
    generate_session_token,
    hash_password,
    hash_recovery_secret,
    hash_session_token,
    verify_csrf_token,
    verify_password,
)
from backend.core.timezone import format_utc_iso, parse_utc_iso

SESSION_COOKIE_NAME = "lifeos_session"
SESSION_TTL_DAYS = 7
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 5
_RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def generate_recovery_key() -> str:
    """Generate a human-readable 16-character emergency recovery key."""
    groups = [
        "".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(4))
        for _ in range(3)
    ]
    return f"LIFEOS-{'-'.join(groups)}"


def _normalize_security_answer(answer: str) -> str:
    return " ".join(answer.strip().lower().split())


def _normalize_recovery_key(key: str) -> str:
    return key.strip().upper()


@dataclass(frozen=True)
class AuthenticatedSession:
    session_id: str
    user_id: str
    username: str
    display_name: str
    csrf_token: str
    is_locked: bool
    expires_at: str


class AuthService:
    """Single-user authentication & session service backed by SQLite + Argon2id."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def get_auto_lock_minutes(self) -> int:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT value_json FROM settings WHERE key = 'security.auto_lock_minutes';"
            ).fetchone()
        if not row:
            return 15
        try:
            val = int(json.loads(row["value_json"]))
            return max(0, min(val, 1440))
        except (ValueError, TypeError, json.JSONDecodeError):
            return 15

    def is_configured(self) -> bool:
        with self.db.connection() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM users;").fetchone()
            return bool(row and row["cnt"] > 0)

    def setup_single_user(
        self,
        *,
        username: str,
        password: str,
        display_name: str = "",
        security_question: str = "",
        security_answer: str = "",
        user_agent: str = "",
        ip_address: str = "127.0.0.1",
    ) -> tuple[AuthenticatedSession, str, str]:
        """Create the initial single user account and return session, token, and one-time recovery key."""
        pw_hash = hash_password(password)
        recovery_key = generate_recovery_key()
        recovery_hash = hash_recovery_secret(recovery_key)
        clean_question = security_question.strip()
        answer_hash = (
            hash_recovery_secret(_normalize_security_answer(security_answer))
            if clean_question and security_answer.strip()
            else ""
        )
        now_iso = utc_now_iso()
        user_id = new_id()
        clean_display = display_name.strip() or username

        with self.db.transaction() as conn:
            existing = conn.execute("SELECT COUNT(*) AS cnt FROM users;").fetchone()
            if existing and existing["cnt"] > 0:
                raise ConflictError(
                    "Initial user account is already configured. Please log in.",
                    code="already_configured",
                )
            conn.execute(
                """
                INSERT INTO users (
                    id, username, password_hash, display_name,
                    recovery_key_hash, security_question, security_answer_hash,
                    is_active, failed_attempts, last_login_at_utc, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, 0, ?, ?, ?);
                """,
                (
                    user_id,
                    username,
                    pw_hash,
                    clean_display,
                    recovery_hash,
                    clean_question,
                    answer_hash,
                    now_iso,
                    now_iso,
                    now_iso,
                ),
            )
            session_obj, raw_token = self._create_session_row(
                conn,
                user_id=user_id,
                username=username,
                display_name=clean_display,
                user_agent=user_agent,
                ip_address=ip_address,
            )

        return session_obj, raw_token, recovery_key

    @staticmethod
    def _record_failed_attempt(conn, user_row, now, now_iso: str) -> None:
        attempts = int(user_row["failed_attempts"]) + 1
        lock_until = (
            format_utc_iso(now + timedelta(minutes=LOCKOUT_MINUTES))
            if attempts >= MAX_FAILED_ATTEMPTS
            else None
        )
        conn.execute(
            """
            UPDATE users
            SET failed_attempts = ?, locked_until_utc = ?, updated_at = ?
            WHERE id = ?;
            """,
            (attempts, lock_until, now_iso, user_row["id"]),
        )

    def login(
        self,
        *,
        username: str,
        password: str,
        user_agent: str = "",
        ip_address: str = "127.0.0.1",
    ) -> tuple[AuthenticatedSession, str]:
        """Authenticate the user and issue a new session cookie + CSRF token."""
        now = utc_now()
        now_iso = format_utc_iso(now)
        auth_error: Exception | None = None
        session_obj: AuthenticatedSession | None = None
        raw_token = ""

        with self.db.transaction() as conn:
            user = conn.execute(
                """
                SELECT id, username, password_hash, display_name, is_active,
                       failed_attempts, locked_until_utc
                FROM users
                WHERE username = ?;
                """,
                (username.strip(),),
            ).fetchone()

            if user is None:
                auth_error = AuthenticationError("Invalid username or password.", code="invalid_credentials")
            elif not user["is_active"]:
                auth_error = AuthorizationError("Account is disabled.", code="account_disabled")
            elif user["locked_until_utc"] and parse_utc_iso(user["locked_until_utc"]) > now:
                auth_error = AuthenticationError(
                    "Too many failed attempts. Try again in a few minutes.",
                    code="account_temporarily_locked",
                    details={"locked_until_utc": user["locked_until_utc"]},
                )
            else:
                valid, needs_rehash = verify_password(password, user["password_hash"])
                if not valid:
                    self._record_failed_attempt(conn, user, now, now_iso)
                    auth_error = AuthenticationError("Invalid username or password.", code="invalid_credentials")
                else:
                    new_hash = hash_password(password) if needs_rehash else user["password_hash"]
                    conn.execute(
                        """
                        UPDATE users
                        SET password_hash = ?, failed_attempts = 0, locked_until_utc = NULL,
                            last_login_at_utc = ?, updated_at = ?
                        WHERE id = ?;
                        """,
                        (new_hash, now_iso, now_iso, user["id"]),
                    )
                    session_obj, raw_token = self._create_session_row(
                        conn,
                        user_id=user["id"],
                        username=user["username"],
                        display_name=user["display_name"],
                        user_agent=user_agent,
                        ip_address=ip_address,
                    )

        if auth_error is not None:
            raise auth_error
        assert session_obj is not None
        return session_obj, raw_token

    def _create_session_row(
        self,
        conn,
        *,
        user_id: str,
        username: str,
        display_name: str,
        user_agent: str,
        ip_address: str,
    ) -> tuple[AuthenticatedSession, str]:
        now = utc_now()
        now_iso = format_utc_iso(now)
        expires_iso = format_utc_iso(now + timedelta(days=SESSION_TTL_DAYS))
        session_id = new_id()
        raw_token = generate_session_token()
        token_hash = hash_session_token(raw_token)
        csrf_token = generate_csrf_token()

        conn.execute(
            """
            INSERT INTO sessions (
                id, user_id, token_hash, csrf_token, user_agent, ip_address,
                is_locked, last_activity_at, expires_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?);
            """,
            (
                session_id,
                user_id,
                token_hash,
                csrf_token,
                user_agent[:255],
                ip_address[:64],
                now_iso,
                expires_iso,
                now_iso,
            ),
        )
        return (
            AuthenticatedSession(
                session_id=session_id,
                user_id=user_id,
                username=username,
                display_name=display_name,
                csrf_token=csrf_token,
                is_locked=False,
                expires_at=expires_iso,
            ),
            raw_token,
        )

    def resolve_session(
        self,
        raw_token: str | None,
        *,
        touch_activity: bool = False,
        enforce_unlocked: bool = False,
    ) -> AuthenticatedSession | None:
        """Resolve an active session from cookie token, enforcing inactivity auto-lock."""
        if not raw_token:
            return None

        token_hash = hash_session_token(raw_token)
        now = utc_now()
        now_iso = format_utc_iso(now)
        auto_lock_minutes = self.get_auto_lock_minutes()

        resolved: AuthenticatedSession | None = None
        locked_error = False

        with self.db.transaction() as conn:
            row = conn.execute(
                """
                SELECT s.id AS session_id, s.user_id, s.csrf_token, s.is_locked,
                       s.last_activity_at, s.expires_at, s.revoked_at,
                       u.username, u.display_name, u.is_active
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token_hash = ?;
                """,
                (token_hash,),
            ).fetchone()

            if row is not None and row["revoked_at"] is None and row["is_active"]:
                expires_at = parse_utc_iso(row["expires_at"])
                if expires_at <= now:
                    conn.execute(
                        "UPDATE sessions SET revoked_at = ? WHERE id = ?;",
                        (now_iso, row["session_id"]),
                    )
                else:
                    is_locked = bool(row["is_locked"])
                    if not is_locked and auto_lock_minutes > 0:
                        last_activity = parse_utc_iso(row["last_activity_at"])
                        if now - last_activity > timedelta(minutes=auto_lock_minutes):
                            is_locked = True
                            conn.execute(
                                "UPDATE sessions SET is_locked = 1 WHERE id = ?;",
                                (row["session_id"],),
                            )

                    if enforce_unlocked and is_locked:
                        locked_error = True
                    else:
                        if touch_activity and not is_locked:
                            conn.execute(
                                "UPDATE sessions SET last_activity_at = ? WHERE id = ?;",
                                (now_iso, row["session_id"]),
                            )
                        resolved = AuthenticatedSession(
                            session_id=row["session_id"],
                            user_id=row["user_id"],
                            username=row["username"],
                            display_name=row["display_name"],
                            csrf_token=row["csrf_token"],
                            is_locked=is_locked,
                            expires_at=row["expires_at"],
                        )

        if locked_error:
            raise AuthenticationError(
                "Session is locked due to inactivity or manual lock.",
                code="session_locked",
            )
        return resolved

    def get_status(self, raw_token: str | None) -> dict:
        configured = self.is_configured()
        auto_lock = self.get_auto_lock_minutes()
        session = self.resolve_session(raw_token, touch_activity=False, enforce_unlocked=False)
        if session is None:
            return {
                "is_configured": configured,
                "authenticated": False,
                "is_locked": False,
                "username": None,
                "display_name": None,
                "csrf_token": None,
                "auto_lock_minutes": auto_lock,
            }
        return {
            "is_configured": configured,
            "authenticated": True,
            "is_locked": session.is_locked,
            "username": session.username,
            "display_name": session.display_name,
            "csrf_token": session.csrf_token,
            "auto_lock_minutes": auto_lock,
        }

    def lock_session(self, session_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute("UPDATE sessions SET is_locked = 1 WHERE id = ?;", (session_id,))

    def unlock_session(self, session: AuthenticatedSession, password: str) -> AuthenticatedSession:
        now = utc_now()
        now_iso = format_utc_iso(now)
        auth_error: Exception | None = None

        with self.db.transaction() as conn:
            user = conn.execute(
                "SELECT id, password_hash, failed_attempts, locked_until_utc FROM users WHERE id = ?;",
                (session.user_id,),
            ).fetchone()
            if user is None:
                auth_error = AuthenticationError("User not found.", code="unauthorized")
            elif user["locked_until_utc"] and parse_utc_iso(user["locked_until_utc"]) > now:
                auth_error = AuthenticationError(
                    "Too many failed attempts. Try again in a few minutes.",
                    code="account_temporarily_locked",
                    details={"locked_until_utc": user["locked_until_utc"]},
                )
            else:
                valid, _ = verify_password(password, user["password_hash"])
                if not valid:
                    self._record_failed_attempt(conn, user, now, now_iso)
                    auth_error = AuthenticationError("Incorrect password.", code="invalid_credentials")
                else:
                    conn.execute(
                        "UPDATE users SET failed_attempts = 0, locked_until_utc = NULL, updated_at = ? WHERE id = ?;",
                        (now_iso, user["id"]),
                    )
                    conn.execute(
                        "UPDATE sessions SET is_locked = 0, last_activity_at = ? WHERE id = ?;",
                        (now_iso, session.session_id),
                    )

        if auth_error is not None:
            raise auth_error

        return AuthenticatedSession(
            session_id=session.session_id,
            user_id=session.user_id,
            username=session.username,
            display_name=session.display_name,
            csrf_token=session.csrf_token,
            is_locked=False,
            expires_at=session.expires_at,
        )

    def logout_session(self, session_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE sessions SET revoked_at = ? WHERE id = ?;",
                (utc_now_iso(), session_id),
            )

    def change_password(
        self,
        session: AuthenticatedSession,
        *,
        current_password: str,
        new_password: str,
        revoke_other_sessions: bool = True,
    ) -> None:
        if current_password == new_password:
            raise ValidationError("New password must differ from current password.", code="password_unchanged")

        new_hash = hash_password(new_password)
        now_iso = utc_now_iso()

        with self.db.transaction() as conn:
            user = conn.execute(
                "SELECT password_hash FROM users WHERE id = ?;",
                (session.user_id,),
            ).fetchone()
            if user is None:
                raise AuthenticationError("User not found.")

            valid, _ = verify_password(current_password, user["password_hash"])
            if not valid:
                raise AuthenticationError("Current password is incorrect.", code="invalid_credentials")

            conn.execute(
                "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?;",
                (new_hash, now_iso, session.user_id),
            )
            if revoke_other_sessions:
                conn.execute(
                    """
                    UPDATE sessions
                    SET revoked_at = ?
                    WHERE user_id = ? AND id != ? AND revoked_at IS NULL;
                    """,
                    (now_iso, session.user_id, session.session_id),
                )

    def list_sessions(self, session: AuthenticatedSession) -> list[dict]:
        now_iso = utc_now_iso()
        with self.db.connection() as conn:
            rows = conn.execute(
                """
                SELECT id, user_agent, ip_address, is_locked, last_activity_at, expires_at, created_at
                FROM sessions
                WHERE user_id = ? AND revoked_at IS NULL AND expires_at > ?
                ORDER BY last_activity_at DESC;
                """,
                (session.user_id, now_iso),
            ).fetchall()

        return [
            {
                "id": r["id"],
                "user_agent": r["user_agent"],
                "ip_address": r["ip_address"],
                "is_locked": bool(r["is_locked"]),
                "is_current": r["id"] == session.session_id,
                "last_activity_at": r["last_activity_at"],
                "expires_at": r["expires_at"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def revoke_session(self, current_session: AuthenticatedSession, target_session_id: str) -> None:
        with self.db.transaction() as conn:
            target = conn.execute(
                "SELECT id FROM sessions WHERE id = ? AND user_id = ? AND revoked_at IS NULL;",
                (target_session_id, current_session.user_id),
            ).fetchone()
            if target is None:
                raise NotFoundError("Session not found.", code="session_not_found")
            conn.execute(
                "UPDATE sessions SET revoked_at = ? WHERE id = ?;",
                (utc_now_iso(), target_session_id),
            )

    def touch_session_activity(self, session_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE sessions SET last_activity_at = ? WHERE id = ?;",
                (utc_now_iso(), session_id),
            )

    def get_recovery_info(self) -> dict:
        """Return safe recovery capabilities (never returning secrets or hashes)."""
        with self.db.connection() as conn:
            user = conn.execute(
                "SELECT recovery_key_hash, security_question, security_answer_hash FROM users LIMIT 1;"
            ).fetchone()
        if user is None:
            return {
                "is_configured": False,
                "has_recovery_key": False,
                "has_security_question": False,
                "security_question": "",
            }
        has_q = bool(user["security_question"] and user["security_answer_hash"])
        return {
            "is_configured": True,
            "has_recovery_key": bool(user["recovery_key_hash"]),
            "has_security_question": has_q,
            "security_question": user["security_question"] if has_q else "",
        }

    def regenerate_recovery_key(
        self,
        session: AuthenticatedSession,
        *,
        current_password: str,
    ) -> str:
        """Issue a fresh one-time recovery key after confirming current password."""
        new_key = generate_recovery_key()
        key_hash = hash_recovery_secret(new_key)
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            user = conn.execute(
                "SELECT password_hash FROM users WHERE id = ?;", (session.user_id,)
            ).fetchone()
            if user is None:
                raise AuthenticationError("User not found.")
            valid, _ = verify_password(current_password, user["password_hash"])
            if not valid:
                raise AuthenticationError("Current password is incorrect.", code="invalid_credentials")
            conn.execute(
                "UPDATE users SET recovery_key_hash = ?, updated_at = ? WHERE id = ?;",
                (key_hash, now_iso, session.user_id),
            )
        return new_key

    def set_security_question(
        self,
        session: AuthenticatedSession,
        *,
        current_password: str,
        security_question: str,
        security_answer: str,
    ) -> dict:
        """Store or update the user's personal recovery question and Argon2id-hashed answer."""
        clean_q = security_question.strip()
        clean_a = _normalize_security_answer(security_answer)
        if not clean_q or len(clean_a) < 2:
            raise ValidationError("Security question and answer cannot be empty.")
        ans_hash = hash_recovery_secret(clean_a)
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            user = conn.execute(
                "SELECT password_hash FROM users WHERE id = ?;", (session.user_id,)
            ).fetchone()
            if user is None:
                raise AuthenticationError("User not found.")
            valid, _ = verify_password(current_password, user["password_hash"])
            if not valid:
                raise AuthenticationError("Current password is incorrect.", code="invalid_credentials")
            conn.execute(
                """
                UPDATE users
                SET security_question = ?, security_answer_hash = ?, updated_at = ?
                WHERE id = ?;
                """,
                (clean_q, ans_hash, now_iso, session.user_id),
            )
        return self.get_recovery_info()

    def recover_password(
        self,
        *,
        username: str,
        new_password: str,
        recovery_key: str | None = None,
        security_answer: str | None = None,
        user_agent: str = "",
        ip_address: str = "127.0.0.1",
    ) -> tuple[AuthenticatedSession, str, str | None]:
        """Reset forgotten password using Recovery Key or Security Answer (Argon2id + brute-force safe)."""
        if not (recovery_key and recovery_key.strip()) and not (security_answer and security_answer.strip()):
            raise ValidationError(
                "Provide either a recovery key or your security answer.",
                code="recovery_credential_required",
            )

        now = utc_now()
        now_iso = format_utc_iso(now)
        new_pw_hash = hash_password(new_password)
        rotated_key: str | None = None
        auth_error: Exception | None = None
        session_obj: AuthenticatedSession | None = None
        raw_token = ""

        with self.db.transaction() as conn:
            user = conn.execute(
                """
                SELECT id, username, display_name, is_active,
                       failed_attempts, locked_until_utc,
                       recovery_key_hash, security_question, security_answer_hash
                FROM users
                WHERE username = ?;
                """,
                (username.strip(),),
            ).fetchone()

            if user is None:
                auth_error = AuthenticationError("Invalid recovery credentials.", code="invalid_recovery_credentials")
            elif not user["is_active"]:
                auth_error = AuthorizationError("Account is disabled.", code="account_disabled")
            elif user["locked_until_utc"] and parse_utc_iso(user["locked_until_utc"]) > now:
                auth_error = AuthenticationError(
                    "Too many failed attempts. Try again in a few minutes.",
                    code="account_temporarily_locked",
                    details={"locked_until_utc": user["locked_until_utc"]},
                )
            else:
                verified = False
                used_key = False
                if recovery_key and recovery_key.strip() and user["recovery_key_hash"]:
                    verified, _ = verify_password(
                        _normalize_recovery_key(recovery_key),
                        user["recovery_key_hash"],
                    )
                    used_key = verified
                elif security_answer and security_answer.strip() and user["security_answer_hash"]:
                    verified, _ = verify_password(
                        _normalize_security_answer(security_answer),
                        user["security_answer_hash"],
                    )

                if not verified:
                    self._record_failed_attempt(conn, user, now, now_iso)
                    auth_error = AuthenticationError(
                        "Invalid recovery key or security answer.",
                        code="invalid_recovery_credentials",
                    )
                else:
                    next_recovery_hash = user["recovery_key_hash"]
                    if used_key:
                        rotated_key = generate_recovery_key()
                        next_recovery_hash = hash_recovery_secret(rotated_key)

                    conn.execute(
                        """
                        UPDATE users
                        SET password_hash = ?, recovery_key_hash = ?,
                            failed_attempts = 0, locked_until_utc = NULL,
                            last_login_at_utc = ?, updated_at = ?
                        WHERE id = ?;
                        """,
                        (new_pw_hash, next_recovery_hash, now_iso, now_iso, user["id"]),
                    )
                    conn.execute(
                        "UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL;",
                        (now_iso, user["id"]),
                    )
                    session_obj, raw_token = self._create_session_row(
                        conn,
                        user_id=user["id"],
                        username=user["username"],
                        display_name=user["display_name"],
                        user_agent=user_agent,
                        ip_address=ip_address,
                    )

        if auth_error is not None:
            raise auth_error
        assert session_obj is not None
        return session_obj, raw_token, rotated_key

    @staticmethod
    def assert_csrf(session: AuthenticatedSession, provided_token: str | None) -> None:
        if not verify_csrf_token(session.csrf_token, provided_token):
            raise AuthorizationError("Invalid or missing CSRF token.", code="csrf_invalid")
