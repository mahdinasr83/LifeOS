"""Tests ensuring no secrets, personal paths, databases, or backups can leak into public Git."""

from __future__ import annotations

from pathlib import Path

from scripts.check_public_safety import get_repo_files, scan_paths


def test_current_repository_contains_no_sensitive_data() -> None:
    files = get_repo_files(staged_only=False)
    assert len(files) > 0
    findings = scan_paths(files)
    assert findings == [], f"Sensitive content detected in repository: {findings}"


def test_scanner_catches_api_keys_and_forbidden_files(tmp_path: Path, monkeypatch) -> None:
    import scripts.check_public_safety as safety

    monkeypatch.setattr(safety, "PROJECT_ROOT", tmp_path)
    (tmp_path / ".env").write_text("API_KEY=something\n", encoding="utf-8")
    synthetic_token = "ghp_" + ("a1b2c3d4" * 4) + "ef12"
    (tmp_path / "leak.py").write_text(f'TOKEN = "{synthetic_token}"\n', encoding="utf-8")
    (tmp_path / "safe.py").write_text('HOST = "127.0.0.1"\n', encoding="utf-8")

    findings = safety.scan_paths([Path(".env"), Path("leak.py"), Path("safe.py")])
    assert len(findings) == 2
    assert any(".env" in item for item in findings)
    assert any("leak.py" in item for item in findings)
