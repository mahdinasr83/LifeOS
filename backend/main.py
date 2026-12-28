"""FastAPI application factory, lifespan management, and router registration."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.config import Settings, get_settings
from backend.core.database import DatabaseManager
from backend.core.exceptions import register_exception_handlers
from backend.core.migrations import apply_migrations
from backend.core.security import SecretVault
from backend.modules.ai.router import router as ai_router
from backend.modules.analytics.router import (
    achievements_router,
    reports_router,
    weekly_reviews_router,
)
from backend.modules.attachments.router import router as attachments_router
from backend.modules.auth.router import router as auth_router
from backend.modules.backup.router import router as backup_router
from backend.modules.calendar.router import (
    availability_router,
    calendar_router,
    time_blocks_router,
)
from backend.modules.categories.router import router as categories_router
from backend.modules.dashboard.router import router as dashboard_router
from backend.modules.goals.router import goals_router, milestones_router
from backend.modules.habits.router import habit_logs_router, habits_router
from backend.modules.inbox.router import router as inbox_router
from backend.modules.notes.router import router as notes_router
from backend.modules.notifications.router import router as notifications_router
from backend.modules.projects.router import router as projects_router
from backend.modules.settings.router import router as settings_router
from backend.modules.system.router import router as system_router
from backend.modules.tags.router import router as tags_router
from backend.modules.tasks.router import router as tasks_router


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the LifeOS FastAPI application."""
    resolved_settings = settings or get_settings()
    db = DatabaseManager(resolved_settings.effective_db_path)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.settings.ensure_directories()
        apply_migrations(
            app.state.db,
            app.state.settings.migrations_dir,
            pre_migration_backup_dir=app.state.settings.pre_migration_backups_dir,
        )
        yield

    app = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        description="Local-first Personal Life Management System API",
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.db = db
    app.state.vault = SecretVault(resolved_settings.vault_dir)

    register_exception_handlers(app)
    app.include_router(system_router)
    app.include_router(auth_router)
    app.include_router(settings_router)
    app.include_router(categories_router)
    app.include_router(tags_router)
    app.include_router(tasks_router)
    app.include_router(calendar_router)
    app.include_router(time_blocks_router)
    app.include_router(availability_router)
    app.include_router(goals_router)
    app.include_router(milestones_router)
    app.include_router(projects_router)
    app.include_router(habits_router)
    app.include_router(habit_logs_router)
    app.include_router(notes_router)
    app.include_router(attachments_router)
    app.include_router(inbox_router)
    app.include_router(notifications_router)
    app.include_router(dashboard_router)
    app.include_router(reports_router)
    app.include_router(weekly_reviews_router)
    app.include_router(achievements_router)
    app.include_router(backup_router)
    app.include_router(ai_router)

    frontend_dir = Path(resolved_settings.frontend_dir)
    if frontend_dir.exists():
        static_css = frontend_dir / "css"
        static_js = frontend_dir / "js"
        static_assets = frontend_dir / "assets"
        if static_css.exists():
            app.mount("/css", StaticFiles(directory=str(static_css)), name="css")
        if static_js.exists():
            app.mount("/js", StaticFiles(directory=str(static_js)), name="js")
        if static_assets.exists():
            app.mount("/assets", StaticFiles(directory=str(static_assets)), name="assets")

        @app.get("/manifest.json", include_in_schema=False)
        def serve_manifest() -> FileResponse:
            return FileResponse(str(frontend_dir / "manifest.json"), media_type="application/manifest+json")

        @app.get("/sw.js", include_in_schema=False)
        def serve_sw() -> FileResponse:
            return FileResponse(str(frontend_dir / "sw.js"), media_type="application/javascript")

        @app.get("/", include_in_schema=False)
        def serve_index() -> FileResponse:
            return FileResponse(str(frontend_dir / "index.html"))
    else:
        @app.get("/", include_in_schema=False)
        def root_status() -> JSONResponse:
            return JSONResponse(
                {
                    "app": resolved_settings.app_name,
                    "version": resolved_settings.app_version,
                    "status": "running",
                    "api_docs": "/docs",
                }
            )

    return app


app = create_app()
