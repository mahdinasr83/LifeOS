"""Backup, SHA-256 verification, retention pruning, and atomic Restore service."""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Literal

from backend.config import Settings
from backend.core.database import DatabaseManager, new_id, utc_now, utc_now_iso
from backend.core.exceptions import NotFoundError, ValidationError
from backend.core.migrations import apply_migrations, get_schema_version
from backend.version import APP_VERSION

DestinationType = Literal["local", "external", "cloud"]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class BackupService:
    """Handles ZIP+SHA-256 backups of SQLite DB + managed attachments and safe verification/restore."""

    def __init__(self, db: DatabaseManager, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    def _get_keep_versions(self) -> int:
        with self.db.connection() as conn:
            row = conn.execute("SELECT value_json FROM settings WHERE key = 'backup.keep_versions';").fetchone()
        if not row:
            return 10
        try:
            return max(1, min(int(json.loads(row["value_json"])), 100))
        except Exception:
            return 10

    def list_history(self) -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM backup_history ORDER BY created_at DESC, rowid DESC;"
            ).fetchall()
            return [
                {
                    "id": r["id"],
                    "backup_type": r["backup_type"],
                    "destination_type": r["destination_type"],
                    "file_path": r["file_path"],
                    "size_bytes": r["size_bytes"],
                    "sha256": r["sha256"],
                    "includes_attachments": bool(r["includes_attachments"]),
                    "status": r["status"],
                    "error_message": r["error_message"],
                    "created_at": r["created_at"],
                }
                for r in rows
            ]

    def create_backup(
        self,
        *,
        backup_type: Literal["manual", "scheduled", "pre_migration", "pre_update"] = "manual",
        destination_type: DestinationType = "local",
        destination_dir: str | None = None,
        include_attachments: bool = True,
        cloud_consent: bool = False,
    ) -> dict[str, Any]:
        if destination_type == "cloud" and not cloud_consent:
            raise ValidationError(
                "Explicit user consent (cloud_consent=true) is required before transferring backups to cloud storage.",
                code="cloud_consent_required",
            )
        if destination_type in ("external", "cloud") and not destination_dir:
            raise ValidationError(
                "destination_dir is required for external or cloud backups.",
                code="destination_required",
            )

        target_dir = Path(destination_dir).expanduser().resolve() if destination_dir else self.settings.backups_dir.resolve()
        target_dir.mkdir(parents=True, exist_ok=True)

        schema_ver = get_schema_version(self.db)
        ts = utc_now().strftime("%Y%m%dT%H%M%SZ")
        archive_name = f"lifeos_backup_v{schema_ver:04d}_{ts}_{new_id()[:6]}.zip"
        archive_path = target_dir / archive_name

        with tempfile.TemporaryDirectory() as tmp_dir_str:
            tmp_dir = Path(tmp_dir_str)
            db_snapshot = tmp_dir / "lifeos.db"
            self.db.create_sqlite_backup(db_snapshot)
            db_hash = _sha256_file(db_snapshot)

            attachment_hashes: dict[str, str] = {}
            att_files: list[tuple[Path, str]] = []
            if include_attachments and self.settings.attachments_dir.exists():
                for fpath in sorted(self.settings.attachments_dir.rglob("*")):
                    if fpath.is_file():
                        rel_key = fpath.relative_to(self.settings.attachments_dir).as_posix()
                        attachment_hashes[rel_key] = _sha256_file(fpath)
                        att_files.append((fpath, f"attachments/{rel_key}"))

            manifest = {
                "app_name": self.settings.app_name,
                "app_version": APP_VERSION,
                "schema_version": schema_ver,
                "created_at_utc": utc_now_iso(),
                "includes_attachments": include_attachments,
                "db_sha256": db_hash,
                "attachments_sha256": attachment_hashes,
            }

            tmp_zip = tmp_dir / archive_name
            with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
                zf.write(db_snapshot, arcname="db/lifeos.db")
                for src, arc in att_files:
                    zf.write(src, arcname=arc)

            shutil.move(str(tmp_zip), str(archive_path))

        zip_hash = _sha256_file(archive_path)
        zip_size = archive_path.stat().st_size
        backup_id = new_id()
        now_iso = utc_now_iso()

        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO backup_history (
                    id, backup_type, destination_type, file_path, size_bytes, sha256,
                    includes_attachments, status, error_message, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'success', '', ?);
                """,
                (
                    backup_id,
                    backup_type,
                    destination_type,
                    str(archive_path),
                    zip_size,
                    zip_hash,
                    1 if include_attachments else 0,
                    now_iso,
                ),
            )

        self._apply_retention(target_dir)

        return {
            "id": backup_id,
            "backup_type": backup_type,
            "destination_type": destination_type,
            "file_path": str(archive_path),
            "size_bytes": zip_size,
            "sha256": zip_hash,
            "includes_attachments": include_attachments,
            "status": "success",
            "created_at": now_iso,
        }

    def _apply_retention(self, directory: Path) -> None:
        keep = self._get_keep_versions()
        archives = sorted(
            directory.glob("lifeos_backup_*.zip"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for stale in archives[keep:]:
            try:
                stale.unlink()
            except OSError:
                continue

    def verify_backup(
        self,
        *,
        backup_id: str | None = None,
        archive_path: str | None = None,
    ) -> dict[str, Any]:
        target_path: Path | None = None
        expected_zip_sha: str | None = None

        if backup_id:
            with self.db.connection() as conn:
                row = conn.execute("SELECT * FROM backup_history WHERE id = ?;", (backup_id,)).fetchone()
            if row is None:
                raise NotFoundError(f"Backup record '{backup_id}' not found.", code="backup_not_found")
            target_path = Path(row["file_path"])
            expected_zip_sha = row["sha256"] or None
        elif archive_path:
            target_path = Path(archive_path).expanduser().resolve()
        else:
            raise ValidationError("Provide either 'backup_id' or 'archive_path'.")

        if not target_path.exists() or not target_path.is_file():
            raise NotFoundError(f"Backup file not found: {target_path}", code="backup_file_missing")

        actual_zip_sha = _sha256_file(target_path)
        if expected_zip_sha and actual_zip_sha != expected_zip_sha:
            raise ValidationError("Backup archive SHA-256 checksum mismatch.", code="backup_corrupted")

        with tempfile.TemporaryDirectory() as tmp_dir_str:
            tmp_dir = Path(tmp_dir_str)
            try:
                with zipfile.ZipFile(target_path, "r") as zf:
                    zf.extractall(tmp_dir)
            except zipfile.BadZipFile as exc:
                raise ValidationError("Backup archive is not a valid ZIP file.", code="backup_corrupted") from exc

            manifest_file = tmp_dir / "manifest.json"
            db_file = tmp_dir / "db" / "lifeos.db"
            if not manifest_file.exists() or not db_file.exists():
                raise ValidationError("Backup archive is missing manifest.json or db/lifeos.db.", code="backup_corrupted")

            manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
            if _sha256_file(db_file) != manifest.get("db_sha256"):
                raise ValidationError("Database SHA-256 inside backup failed verification.", code="backup_corrupted")

            # SQLite integrity check on extracted DB
            chk_conn = sqlite3.connect(str(db_file))
            try:
                integrity = chk_conn.execute("PRAGMA integrity_check;").fetchone()[0]
                if str(integrity).lower() != "ok":
                    raise ValidationError(f"SQLite integrity check failed: {integrity}", code="backup_corrupted")
            finally:
                chk_conn.close()

            for rel_key, expected_hash in manifest.get("attachments_sha256", {}).items():
                att_file = tmp_dir / "attachments" / rel_key
                if not att_file.exists() or _sha256_file(att_file) != expected_hash:
                    raise ValidationError(f"Attachment '{rel_key}' checksum verification failed.", code="backup_corrupted")

        if backup_id:
            with self.db.transaction() as conn:
                conn.execute("UPDATE backup_history SET status = 'verified' WHERE id = ?;", (backup_id,))

        return {
            "valid": True,
            "file_path": str(target_path),
            "schema_version": manifest.get("schema_version"),
            "app_version": manifest.get("app_version"),
            "attachments_verified": len(manifest.get("attachments_sha256", {})),
            "sha256": actual_zip_sha,
        }

    def restore_backup(
        self,
        *,
        backup_id: str | None = None,
        archive_path: str | None = None,
    ) -> dict[str, Any]:
        """Verify archive integrity, snapshot current DB, then restore DB and managed attachments."""
        verified = self.verify_backup(backup_id=backup_id, archive_path=archive_path)
        source_zip = Path(verified["file_path"])

        # Pre-restore safety snapshot of current DB before overwriting
        if self.db.db_path.exists():
            ts = utc_now().strftime("%Y%m%dT%H%M%SZ")
            safety_path = self.settings.pre_migration_backups_dir / f"lifeos_pre_restore_{ts}.db"
            self.db.create_sqlite_backup(safety_path)

        with tempfile.TemporaryDirectory() as tmp_dir_str:
            tmp_dir = Path(tmp_dir_str)
            with zipfile.ZipFile(source_zip, "r") as zf:
                zf.extractall(tmp_dir)

            src_db = tmp_dir / "db" / "lifeos.db"
            manifest = json.loads((tmp_dir / "manifest.json").read_text(encoding="utf-8"))

            # Remove SQLite WAL/SHM sidecars if present before replacing primary DB file
            for sidecar_suffix in ("-wal", "-shm"):
                sidecar = Path(str(self.db.db_path) + sidecar_suffix)
                if sidecar.exists():
                    sidecar.unlink()

            self.db.db_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_db, self.db.db_path)

            if manifest.get("includes_attachments"):
                self.settings.attachments_dir.mkdir(parents=True, exist_ok=True)
                extracted_att_root = tmp_dir / "attachments"
                if extracted_att_root.exists():
                    for item in extracted_att_root.rglob("*"):
                        if item.is_file():
                            rel = item.relative_to(extracted_att_root)
                            dest = (self.settings.attachments_dir / rel).resolve()
                            dest.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copy2(item, dest)

        # Apply any newer forward migrations if backup came from an older schema version
        apply_migrations(
            self.db,
            self.settings.migrations_dir,
            pre_migration_backup_dir=self.settings.pre_migration_backups_dir,
        )

        restore_id = new_id()
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO backup_history (
                    id, backup_type, destination_type, file_path, size_bytes, sha256,
                    includes_attachments, status, error_message, created_at
                ) VALUES (?, 'manual', 'local', ?, ?, ?, ?, 'restored', '', ?);
                """,
                (
                    restore_id,
                    str(source_zip),
                    source_zip.stat().st_size,
                    verified["sha256"],
                    1 if manifest.get("includes_attachments") else 0,
                    now_iso,
                ),
            )

        return {
            "status": "restored",
            "restored_from": str(source_zip),
            "schema_version": get_schema_version(self.db),
            "attachments_restored": verified["attachments_verified"],
        }
