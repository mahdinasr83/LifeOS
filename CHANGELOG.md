# Changelog

All notable changes to **LifeOS** will be documented in this file.

The format is based on Semantic Versioning (`MAJOR.MINOR.PATCH`).

## [1.1.0] - 2026-12-28 (UX/UI Polish, Offline Vazir Font, Smart Deadline Picker & Account Recovery)
### Added
- Secure Argon2id password recovery (`0003_auth_recovery.sql`, `GET /api/auth/recovery-info`, `POST /api/auth/recover`, `POST /api/auth/recovery-key/regenerate`, `PUT /api/auth/security-question`) with one-time Recovery Key rotation and personal Security Question support, accessible cleanly from Login, Lock, and Settings/Sidebar.
- Bundled offline Vazir Persian typography (`Vazir-Regular.ttf`, `Vazir-Bold.ttf`) loaded via `@font-face` and cached by the PWA Service Worker (`lifeos-shell-v1.1.0`).
- Interactive bilingual Jalali/Gregorian Smart Deadline Picker (`frontend/js/components/deadline_picker.js`) with 1-click presets (`امروز ۱۸:۰۰`, `فردا ۱۸:۰۰`, `+3 Days`, `No Deadline`) and full Task Details inline editing.
- Task-first redesigned Dashboard featuring an SVG completion ring donut chart, KPI icon tiles, 2-column priority task focus workspace, inline category-time bars, and quick deadline chips.
- Global click-outside & Escape key dismissal (`bindOutsideDismiss`) for Notifications bell dropdown and Floating AI Assistant drawer.

## [1.0.0] - 2026-12-28 (Sprint 10: AI Assistant, Privacy Controls, NLP Parser & Multi-Provider Adapter)
### Added
- Provider-agnostic AI backend (`backend/modules/ai/`) supporting `openai`, `anthropic`, `gemini`, `ollama` (local), custom OpenAI-compatible HTTPS endpoints, and resilient local offline fallback (`POST /api/ai/chat`, `/api/ai/preview`, `/api/ai/parse-nl`, `/api/ai/suggestions`, `/api/ai/profile`, `/api/ai/history`, `/api/ai/config`, `/api/ai/api-key`).
- Windows DPAPI encrypted API key management (`SecretVault`) keeping secrets strictly out of frontend JavaScript, SQLite tables, and settings JSON.
- Privacy-preserving minimal context builder enforcing `ai_profiles.allowed_categories`, granular `data_scopes` toggles, and explicit outbound payload preview (`POST /api/ai/preview`).
- Bilingual FA/EN natural-language parser & task breakdown suggestions routed through confirmation-gated `ai_suggestions` (`Approve & Apply` / `Reject`).
- Daily request quota & monthly estimated USD budget enforcement with full request telemetry.
- Dedicated bilingual AI Assistant page (`frontend/js/pages/ai.js`), persistent floating AI drawer across all pages (`frontend/js/components/ai_drawer.js`), inline Dashboard suggestion approvals, and AI configuration card inside Settings.
- Unit and integration tests covering multi-provider transports, base URL HTTPS security, privacy category filtering, offline resilience, quota enforcement, DPAPI masking, and confirmation gating.

### Changed
- Bumped application version to `1.0.0` across `backend/version.py`, `pyproject.toml`, and `frontend/sw.js` (`lifeos-shell-v1.0.0`).

## [0.9.0] - 2026-12-28 (Sprint 9: MVP Integration, E2E Acceptance, Diagnostics, Demo Seeder & Windows Packaging)
### Added
- Authenticated system diagnostics endpoint (`GET /api/system/diagnostics`) reporting runtime version, database schema version, database size, demo mode state, and entity counts.
- Isolated Demo Dataset Seeder (`backend/seeds/demo_data.py` + `scripts/seed_demo.py`) guarded by `assert_demo_mode(settings)` so sample data never touches real user databases.
- Windows shortcut and standalone packaging helper (`scripts/build_windows.ps1` with `-CreateDesktopShortcut` and `-BuildExe`).
- End-to-End MVP acceptance test suite (`tests/integration/test_mvp_acceptance_e2e.py`) covering restart persistence, offline shell assets, core workflows, scheduler/availability/dependencies, backup/restore integrity, bilingual UI metadata, and unified error handling.

### Changed
- Bumped application version to `0.9.0` across `backend/version.py`, `pyproject.toml`, and `frontend/sw.js` cache shell.
- Updated `README.md`, `docs/architecture.md`, `docs/installation.md`, and `docs/maintenance.md` for MVP usage and public-safety compliance.

## [0.8.0] - 2026-12-28 (Sprint 8: Full Dashboard, Analytics, Weekly Review, Motivation & Backup/Restore)
### Added
- Full interactive customizable Dashboard (`/api/dashboard/summary`, `/api/dashboard/quick-add`, `/api/dashboard/widgets`) with date navigation, live timer bar, Quick Add (Task/Note/Event), today tasks/schedule/habits, overdue alerts, active goals/projects, and widget reordering/visibility.
- Analytics & Periodic Reports (`/api/reports/overview`, `/api/reports/periodic`) with category time distribution, estimated-vs-actual variance, period-over-period comparisons, 9-step Friday Weekly Review Wizard (`/api/weekly-reviews`), and non-competitive Milestone Achievements (`/api/achievements`).
- Verified ZIP Backup & Restore (`/api/backup`) bundling hot SQLite snapshots + managed attachments + SHA-256 manifest, integrity checks, retention pruning, cloud consent guard, and pre-restore safety snapshots.
- Full bilingual Dashboard, Analytics/Weekly Review, and Backup/Restore UI pages.

## [0.7.0] - 2026-12-28 (Sprint 7: Notifications Engine & Windows Companion)
### Added
- Comprehensive notification evaluator and queue (`/api/notifications`) supporting task reminders, upcoming events, daily habit reminders, overdue alerts, daily summary digests, schedule conflicts, and Friday weekly review prompts with per-type toggles and deduplication.
- Standalone Windows Companion service (`companion/`) featuring backend process supervision, Win32 System Tray icon & menu, HKCU Windows auto-start management, DPAPI-authenticated local IPC polling, and native WinRT Toast notifications independent of browser lifecycle.
- In-app topbar notification bell (`frontend/js/components/notifications.js`) and Companion/Notification channel controls in Settings.

## [0.6.0] - 2026-12-28 (Sprint 6: Habits, Notes, Inbox & Attachments)
### Added
- Independent Habit Tracker (`/api/habits`, `/api/habit-logs`) supporting Simple and Quantified habits, daily/weekly adherence, streaks, 30-day continuity strips, and Jalali monthly reports.
- Notes module (`/api/notes`) with full-text search, pinning, tags, and polymorphic links to Tasks, Projects, Goals, and Events.
- Attachments module (`/api/attachments`) supporting managed uploads, external local path links, text/image/PDF/Office previews, and strict non-deletion of user-linked external originals.
- Quick-capture Inbox (`/api/inbox`) with atomic conversion into Tasks, Notes, Events, or Goals.
- Bilingual Habits, Notes/Attachments, and Inbox UI pages integrated into the main PWA shell.

## [0.5.0] - 2026-12-28 (Sprint 5: Goals, Milestones & Simple/Advanced Projects)
### Added
- Multi-horizon Goals (`/api/goals`) supporting Short/Mid/Long-term horizons, sub-goals with cycle prevention, weighted milestones, and automatic hybrid progress calculation combining manual %, linked tasks, and weighted milestones.
- Unified Milestones API (`/api/milestones`) serving both Goal milestones and Project milestones.
- Projects module (`/api/projects`) supporting Simple and Advanced workflows with automatic progress recalculation synchronized with linked tasks and milestones.
- Bilingual Goals and Projects frontend pages (`frontend/js/pages/goals.js`, `frontend/js/pages/projects.js`) wired into the main navigation shell.

## [0.4.0] - 2026-12-28 (Sprint 4: Calendar, Time Blocking, Availability & Deterministic Scheduler)
### Added
- Deterministic Scheduling & Conflict Detection Engine (`backend/core/scheduler_engine.py`), strictly independent of AI, factoring priority, deadline proximity, active goal weight, category `Busy / Reserved / Flexible` availability, task dependencies, and daily energy.
- Calendar, Events, Time Blocks, and Availability APIs (`/api/calendar/*`, `/api/time-blocks/*`, `/api/availability/*`) with Saturday-start week views, Jalali/Gregorian month views, independent deadline markers, conflict enforcement, missed-task rescheduling proposals, and confirmation-gated schedule application.
- Interactive Calendar & Planner UI (`frontend/js/pages/calendar.js`) supporting Day/Week/Month/Agenda views, Jalali/Gregorian switching, drag-and-drop time blocking, duration resizing, availability rules/exceptions management, and approval-gated scheduling.

## [0.3.0] - 2026-12-28 (Sprint 3: Categories, Tags, Tasks, Subtasks, Dependencies & Recurrence)
### Added
- Full CRUD for life categories (`/api/categories`) and tags (`/api/tags`) supporting custom colors, icons, descriptions, and safe task unlinking on category deletion.
- Complete task management module (`/api/tasks`) with dynamic `is_overdue` computation, multi-filter search, subtasks, cycle-safe task dependencies with completion/scheduling blocking, multi-stage relative & absolute reminders, recurring rules (`daily`, `weekly`, `monthly`, `yearly`, `interval_days`, `custom`) with independent occurrence history, start/stop timer & manual time logs, and task change history audit trail.
- Interactive bilingual Tasks & Categories page (`frontend/js/pages/tasks.js`) integrated into the RTL/LTR Light/Dark PWA shell.

## [0.2.0] - 2026-12-28 (Sprint 2: Auth, Security, Settings & Bilingual PWA Shell)
### Added
- Single-user authentication (`backend/modules/auth/`) with Argon2id password hashing, HttpOnly cookie sessions, CSRF validation, loopback Origin checks, brute-force temporary lockout, and inactivity auto-lock.
- Windows DPAPI `SecretVault` (`backend/core/security.py`) keeping sensitive secrets outside database and frontend assets.
- Typed settings API (`backend/modules/settings/`) supporting General, Appearance, Menu order/visibility customization, Security, Notifications, and Reports.
- Bilingual Persian (RTL default) & English (LTR) modular Vanilla JS PWA shell (`frontend/`) with Light/Dark theme switching, live accent/font sizing, and 11-section configurable navigation.
- Public repository secret scanner (`scripts/check_public_safety.py`) and local Git pre-commit guard (`scripts/git-hooks/pre-commit`).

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
