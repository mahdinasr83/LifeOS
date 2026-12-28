"""Integration tests for FastAPI app, /api/system endpoints, and unified error handling."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.version import APP_VERSION


def test_system_health_and_version_endpoints(client: TestClient) -> None:
    health_res = client.get("/api/system/health")
    assert health_res.status_code == 200
    health = health_res.json()
    assert health["status"] == "ok"
    assert health["app_name"] == "LifeOS"
    assert health["app_version"] == APP_VERSION
    assert health["database_connected"] is True
    assert health["schema_version"] == 3
    assert health["current_date"]["timezone"] == "Asia/Tehran"
    assert health["current_date"]["week"]["starts_on"] == "saturday"

    ver_res = client.get("/api/system/version")
    assert ver_res.status_code == 200
    ver = ver_res.json()
    assert ver["app_version"] == APP_VERSION
    assert ver["schema_version"] == 3
    assert [m["version"] for m in ver["applied_migrations"]] == [1, 2, 3]


def test_calendar_conversion_endpoint_and_error_envelope(client: TestClient) -> None:
    g2j = client.get("/api/system/calendar/convert", params={"gregorian": "2026-12-28"})
    assert g2j.status_code == 200
    payload = g2j.json()
    assert payload["jalali"]["slash"] == "1405/10/07"
    assert payload["weekday"]["key"] == "monday"

    j2g = client.get("/api/system/calendar/convert", params={"jalali": "1403/12/30"})
    assert j2g.status_code == 200
    assert j2g.json()["gregorian"]["iso"] == "2025-03-20"
    assert j2g.json()["jalali"]["is_leap_year"] is True

    # Invalid request must return unified error JSON envelope
    bad_both = client.get(
        "/api/system/calendar/convert",
        params={"gregorian": "2026-12-28", "jalali": "1405/10/07"},
    )
    assert bad_both.status_code == 422
    err = bad_both.json()
    assert "error" in err
    assert err["error"]["code"] == "validation_error"

    bad_date = client.get("/api/system/calendar/convert", params={"jalali": "1404/12/30"})
    assert bad_date.status_code == 422
    assert bad_date.json()["error"]["code"] == "validation_error"


def test_frontend_shell_and_pwa_assets_served(client: TestClient) -> None:
    res = client.get("/")
    assert res.status_code == 200
    assert "LifeOS" in res.text
    assert 'dir="rtl"' in res.text

    manifest = client.get("/manifest.json")
    assert manifest.status_code == 200
    assert manifest.json()["name"] == "LifeOS"

    sw = client.get("/sw.js")
    assert sw.status_code == 200
    assert "CACHE_NAME" in sw.text

    app_js = client.get("/js/app.js")
    assert app_js.status_code == 200
