"""Integration tests for single-user Auth, CSRF, auto-lock, sessions, settings, and menu config."""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient

from backend.config import Settings
from backend.core.database import DatabaseManager, utc_now
from backend.core.timezone import format_utc_iso
from backend.main import create_app


def _setup_and_login(client: TestClient, username: str = "admin", password: str = "LifeOS#2026") -> str:
    res = client.post(
        "/api/auth/setup",
        json={"username": username, "password": password, "display_name": "Admin User"},
    )
    assert res.status_code == 201
    return res.json()["csrf_token"]


def test_single_user_setup_argon2_and_duplicate_block(
    client: TestClient,
    db_manager: DatabaseManager,
) -> None:
    status_before = client.get("/api/auth/status").json()
    assert status_before["is_configured"] is False
    assert status_before["authenticated"] is False

    csrf = _setup_and_login(client)
    assert csrf

    # Duplicate setup must be rejected
    dup = client.post(
        "/api/auth/setup",
        json={"username": "second", "password": "AnotherPassword123"},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "already_configured"

    # Stored password must be Argon2id, never plaintext
    with db_manager.connection() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE username='admin';").fetchone()
        assert row["password_hash"].startswith("$argon2id$")

    status_after = client.get("/api/auth/status").json()
    assert status_after["is_configured"] is True
    assert status_after["authenticated"] is True
    assert status_after["is_locked"] is False


def test_csrf_and_origin_enforcement(client: TestClient) -> None:
    # Unauthenticated settings access must fail
    assert client.get("/api/settings").status_code == 401

    csrf = _setup_and_login(client)

    # Mutation without X-CSRF-Token must fail
    no_csrf = client.put("/api/settings", json={"appearance": {"theme": "dark"}})
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == "csrf_invalid"

    # Mutation with foreign Origin must fail
    bad_origin = client.put(
        "/api/settings",
        json={"appearance": {"theme": "dark"}},
        headers={"X-CSRF-Token": csrf, "Origin": "https://evil.example"},
    )
    assert bad_origin.status_code == 403
    assert bad_origin.json()["error"]["code"] == "origin_forbidden"

    # Valid CSRF + localhost Origin succeeds
    ok = client.put(
        "/api/settings",
        json={"appearance": {"theme": "dark"}},
        headers={"X-CSRF-Token": csrf, "Origin": "http://127.0.0.1:8420"},
    )
    assert ok.status_code == 200
    assert ok.json()["appearance"]["theme"] == "dark"


def test_inactivity_auto_lock_and_manual_lock_unlock(
    isolated_settings: Settings,
    db_manager: DatabaseManager,
) -> None:
    app = create_app(isolated_settings)
    with TestClient(app) as client:
        csrf = _setup_and_login(client)

        # Manual lock
        lock_res = client.post("/api/auth/lock", headers={"X-CSRF-Token": csrf})
        assert lock_res.status_code == 200
        assert client.get("/api/settings").status_code == 401
        assert client.get("/api/settings").json()["error"]["code"] == "session_locked"

        # Unlock with wrong password fails
        bad_unlock = client.post(
            "/api/auth/unlock",
            json={"password": "wrong-password"},
            headers={"X-CSRF-Token": csrf},
        )
        assert bad_unlock.status_code == 401

        # Unlock with correct password succeeds
        good_unlock = client.post(
            "/api/auth/unlock",
            json={"password": "LifeOS#2026"},
            headers={"X-CSRF-Token": csrf},
        )
        assert good_unlock.status_code == 200
        assert client.get("/api/settings").status_code == 200

        # Simulate inactivity beyond 15 minutes
        stale_iso = format_utc_iso(utc_now() - timedelta(minutes=20))
        with db_manager.transaction() as conn:
            conn.execute("UPDATE sessions SET last_activity_at = ?;", (stale_iso,))

        stale_res = client.get("/api/settings")
        assert stale_res.status_code == 401
        assert stale_res.json()["error"]["code"] == "session_locked"
        assert client.get("/api/auth/status").json()["is_locked"] is True


def test_bruteforce_lockout_and_password_change_and_sessions(
    isolated_settings: Settings,
) -> None:
    app = create_app(isolated_settings)
    with TestClient(app) as client1, TestClient(app) as client2:
        csrf1 = _setup_and_login(client1)
        login2 = client2.post("/api/auth/login", json={"username": "admin", "password": "LifeOS#2026"})
        assert login2.status_code == 200

        sessions = client1.get("/api/auth/sessions").json()
        assert len(sessions) == 2

        # Change password & revoke other sessions
        chg = client1.post(
            "/api/auth/change-password",
            json={
                "current_password": "LifeOS#2026",
                "new_password": "NewStrongPass!2027",
                "revoke_other_sessions": True,
            },
            headers={"X-CSRF-Token": csrf1},
        )
        assert chg.status_code == 200
        assert client2.get("/api/settings").status_code == 401

        # Trigger 5 failed logins on client2 -> temporary lockout
        for _ in range(5):
            r = client2.post("/api/auth/login", json={"username": "admin", "password": "bad"})
            assert r.status_code == 401

        locked_attempt = client2.post(
            "/api/auth/login",
            json={"username": "admin", "password": "NewStrongPass!2027"},
        )
        assert locked_attempt.status_code == 401
        assert locked_attempt.json()["error"]["code"] == "account_temporarily_locked"


def test_settings_language_theme_and_menu_customization_preserve_data(
    client: TestClient,
    db_manager: DatabaseManager,
) -> None:
    csrf = _setup_and_login(client)

    # Insert a task directly in DB to ensure language/theme switching never wipes data
    with db_manager.transaction() as conn:
        conn.execute(
            """
            INSERT INTO tasks (id, title, category_id, status, priority, created_at, updated_at)
            VALUES ('t1', 'Keep across language switch', 'cat_work', 'pending', 'medium', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z');
            """
        )

    res = client.put(
        "/api/settings",
        json={
            "general": {"language": "en", "calendar": "gregorian"},
            "appearance": {"theme": "dark", "primary_color": "#059669", "font_size": "large"},
            "security": {"auto_lock_minutes": 30},
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["general"]["language"] == "en"
    assert body["appearance"]["theme"] == "dark"
    assert body["appearance"]["primary_color"] == "#059669"

    ui = client.get("/api/settings/ui").json()
    assert ui["language"] == "en"
    assert ui["direction"] == "ltr"
    assert ui["theme"] == "dark"

    # Reorder & hide a menu item; settings must always remain visible
    current_menu = body["appearance"]["menu_items"]
    reordered = []
    for item in current_menu:
        if item["id"] == "inbox":
            reordered.append({"id": "inbox", "visible": False, "order": 11})
        elif item["id"] == "settings":
            reordered.append({"id": "settings", "visible": False, "order": 1})
        else:
            reordered.append(item)

    menu_res = client.put(
        "/api/settings/menu",
        json={"menu_items": reordered},
        headers={"X-CSRF-Token": csrf},
    )
    assert menu_res.status_code == 200
    updated_menu = menu_res.json()
    settings_entry = [m for m in updated_menu if m["id"] == "settings"][0]
    inbox_entry = [m for m in updated_menu if m["id"] == "inbox"][0]
    assert settings_entry["visible"] is True
    assert inbox_entry["visible"] is False

    # Verify user data remained intact
    with db_manager.connection() as conn:
        t = conn.execute("SELECT title FROM tasks WHERE id='t1';").fetchone()
        assert t["title"] == "Keep across language switch"


def test_account_recovery_key_rotation_and_security_question(isolated_settings: Settings) -> None:
    app = create_app(isolated_settings)
    with TestClient(app) as client:
        setup = client.post(
            "/api/auth/setup",
            json={
                "username": "recover_user",
                "password": "InitialPass#2026",
                "security_question": "Favorite city?",
                "security_answer": "Tehran",
            },
        )
        assert setup.status_code == 201
        first_key = setup.json()["recovery_key"]
        assert first_key and first_key.startswith("LIFEOS-")
        csrf = setup.json()["csrf_token"]

        info = client.get("/api/auth/recovery-info").json()
        assert info["has_recovery_key"] is True
        assert info["has_security_question"] is True
        assert info["security_question"] == "Favorite city?"

        # Log out and recover via one-time Recovery Key -> rotates to a new key
        client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
        bad = client.post(
            "/api/auth/recover",
            json={"username": "recover_user", "new_password": "ResetPass#2027", "recovery_key": "LIFEOS-WRONG-0000-0000"},
        )
        assert bad.status_code == 401
        assert bad.json()["error"]["code"] == "invalid_recovery_credentials"

        ok_key = client.post(
            "/api/auth/recover",
            json={"username": "recover_user", "new_password": "ResetPass#2027", "recovery_key": first_key},
        )
        assert ok_key.status_code == 200
        rotated_key = ok_key.json()["recovery_key"]
        assert rotated_key and rotated_key != first_key
        csrf2 = ok_key.json()["csrf_token"]

        # Regenerate key explicitly and test Security Question recovery (case/whitespace insensitive)
        regen = client.post(
            "/api/auth/recovery-key/regenerate",
            json={"current_password": "ResetPass#2027"},
            headers={"X-CSRF-Token": csrf2},
        )
        assert regen.status_code == 200
        assert regen.json()["recovery_key"] != rotated_key

        client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf2})
        ok_q = client.post(
            "/api/auth/recover",
            json={"username": "recover_user", "new_password": "FinalPass#2028", "security_answer": "  tehran  "},
        )
        assert ok_q.status_code == 200

        # Login with final recovered password succeeds
        client.post("/api/auth/logout", headers={"X-CSRF-Token": ok_q.json()["csrf_token"]})
        login = client.post(
            "/api/auth/login",
            json={"username": "recover_user", "password": "FinalPass#2028"},
        )
        assert login.status_code == 200

