# Changelog

All notable changes to **LifeOS** will be documented in this file.

The format is based on Semantic Versioning (`MAJOR.MINOR.PATCH`).

## [0.1.0] - 2026-12-28 (Sprint 1: Core Infrastructure)
### Added
- Modular project directory layout (`backend/`, `frontend/`, `companion/`, `scripts/`, `docs/`, `tests/`).
- Application configuration (`backend/config.py`) enforcing `127.0.0.1` localhost binding and isolated user/demo/test data directories.
- SQLite engine (`backend/core/database.py`) with `PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`, and explicit transaction management.
- Versioned SQL migration runner (`backend/core/migrations.py`) with checksum validation and automatic pre-migration database backups.
- Initial relational schema (`0001_initial_schema.sql`) and PRD baseline defaults (`0002_initial_defaults.sql`).
- Pure-Python Jalali/Gregorian conversion engine (`backend/core/jalali.py`) and `Asia/Tehran` UTC conversion utilities (`backend/core/timezone.py`).
- Standard error envelope and exception handlers (`backend/core/exceptions.py`).
- FastAPI application skeleton (`backend/main.py`), `/api/system` endpoints, launcher (`run_lifeos.py`), and initial Sprint 1 unit & integration tests.
