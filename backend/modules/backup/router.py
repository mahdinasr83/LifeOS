"""API router for /api/backup endpoints."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from backend.modules.auth.dependencies import require_active_session
from backend.modules.auth.service import AuthenticatedSession
from backend.modules.backup.service import BackupService, DestinationType

router = APIRouter(prefix="/api/backup", tags=["Backup & Restore"])


class BackupCreateRequest(BaseModel):
    backup_type: Literal["manual", "scheduled", "pre_migration", "pre_update"] = "manual"
    destination_type: DestinationType = "local"
    destination_dir: str | None = None
    include_attachments: bool = True
    cloud_consent: bool = False


class BackupTargetRequest(BaseModel):
    backup_id: str | None = None
    archive_path: str | None = None


def _get_service(request: Request) -> BackupService:
    return BackupService(request.app.state.db, request.app.state.settings)


@router.get("/history")
def list_backup_history(
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    return _get_service(request).list_history()


@router.post("/create", status_code=201)
def create_backup(
    payload: BackupCreateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).create_backup(
        backup_type=payload.backup_type,
        destination_type=payload.destination_type,
        destination_dir=payload.destination_dir,
        include_attachments=payload.include_attachments,
        cloud_consent=payload.cloud_consent,
    )


@router.post("/verify")
def verify_backup(
    payload: BackupTargetRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).verify_backup(
        backup_id=payload.backup_id,
        archive_path=payload.archive_path,
    )


@router.post("/restore")
def restore_backup(
    payload: BackupTargetRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).restore_backup(
        backup_id=payload.backup_id,
        archive_path=payload.archive_path,
    )
