"""Public repository safety scanner: blocks secrets, local DBs, backups, and personal paths."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

FORBIDDEN_FILENAMES = {
    ".env",
    "secrets.json",
    "credentials.json",
    "lifeos.db",
}

FORBIDDEN_EXTENSIONS = {
    ".db",
    ".db-wal",
    ".db-shm",
    ".sqlite",
    ".sqlite3",
    ".bak",
    ".zip",
    ".key",
    ".pem",
    ".p12",
    ".pfx",
    ".dpapi",
    ".vault",
    ".token",
}

FORBIDDEN_DIR_SEGMENTS = {
    "data",
    "demo_data",
    "backups",
    "attachments",
    "logs",
}

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("OpenAI-style API key", re.compile(r"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{20,}\b")),
    ("Anthropic API key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b")),
    ("Google/Gemini API key", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b")),
    ("Google/Gemini AQ API key", re.compile(r"\bAQ\.[A-Za-z0-9_-]{35,}\b")),
    ("GitHub token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b")),
    ("GitHub fine-grained PAT", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{30,}\b")),
    ("Private key block", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("Hardcoded user home path (Windows)", re.compile(r"[A-Za-z]:[\\/]Users[\\/](?!<user>|Public|Default)[A-Za-z0-9._-]+", re.IGNORECASE)),
    ("Hardcoded user home path (POSIX)", re.compile(r"/(?:home|Users)/(?!<user>)[A-Za-z0-9._-]+/")),
)

TEXT_ALLOWLIST_SKIP_BINARY_EXTS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".woff",
    ".woff2",
    ".ttf",
    ".pdf",
}


def get_repo_files(staged_only: bool = False) -> list[Path]:
    """Return paths relative to PROJECT_ROOT for staged or tracked/working-tree files."""
    if staged_only:
        cmd = ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"]
        res = subprocess.run(cmd, cwd=PROJECT_ROOT, capture_output=True, text=True, check=False)
        if res.returncode == 0:
            return [Path(line.strip()) for line in res.stdout.splitlines() if line.strip()]

    git_check = subprocess.run(
        ["git", "rev-parse", "--is-inside-work-tree"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if git_check.returncode == 0:
        res = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        return [Path(line.strip()) for line in res.stdout.splitlines() if line.strip()]

    # Fallback when git is not initialized yet
    files: list[Path] = []
    for p in PROJECT_ROOT.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(PROJECT_ROOT)
        if any(part in {".git", "__pycache__", ".pytest_cache", ".venv", "venv"} for part in rel.parts):
            continue
        files.append(rel)
    return files


def scan_paths(relative_paths: list[Path]) -> list[str]:
    """Scan given relative paths and return human-readable security findings."""
    findings: list[str] = []

    for rel in relative_paths:
        parts_lower = {p.lower() for p in rel.parts[:-1]}
        name_lower = rel.name.lower()
        suffix_lower = rel.suffix.lower()

        if name_lower != ".env.example" and (name_lower in FORBIDDEN_FILENAMES or name_lower.startswith(".env.")):
            findings.append(f"{rel.as_posix()}: forbidden sensitive filename '{rel.name}'")
            continue

        if suffix_lower in FORBIDDEN_EXTENSIONS:
            findings.append(f"{rel.as_posix()}: forbidden sensitive extension '{rel.suffix}'")
            continue

        bad_dirs = parts_lower.intersection(FORBIDDEN_DIR_SEGMENTS)
        if bad_dirs:
            findings.append(f"{rel.as_posix()}: file sits inside runtime-only directory {sorted(bad_dirs)}")
            continue

        if suffix_lower in TEXT_ALLOWLIST_SKIP_BINARY_EXTS:
            continue

        full_path = PROJECT_ROOT / rel
        if not full_path.exists():
            continue

        try:
            content = full_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue

        for lineno, line in enumerate(content.splitlines(), start=1):
            if "nosecret" in line:
                continue
            for label, pattern in SECRET_PATTERNS:
                if pattern.search(line):
                    findings.append(f"{rel.as_posix()}:{lineno}: potential {label} detected")

    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Check repository files before public GitHub commit/push.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--staged", action="store_true", help="Scan only git staged files.")
    mode.add_argument("--all", action="store_true", help="Scan all tracked & non-ignored files.")
    args = parser.parse_args()

    files = get_repo_files(staged_only=args.staged)
    findings = scan_paths(files)
    if findings:
        print("PUBLIC REPO SAFETY CHECK FAILED:", file=sys.stderr)
        for item in findings:
            print(f"  - {item}", file=sys.stderr)
        return 1

    print(f"Public repo safety check passed ({len(files)} files verified).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
