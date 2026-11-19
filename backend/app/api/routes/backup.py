"""
Database Backup & Disaster Recovery API Routes
Allows Super Administrators and Administrators to create and download atomic database snapshots.
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from pathlib import Path

from ...core.security import identity
from ...core.backup import create_backup, list_backups, BACKUP_DIR
from ..deps import get_db

router = APIRouter(prefix="/admin/backup", tags=["Disaster Recovery & Backups"])

@router.post("/create")
def trigger_backup(request: Request, db: Session = Depends(get_db)):
    """Creates an atomic, point-in-time point snapshot of the database."""
    user, _ = identity(db, request)
    if user.role not in ("super_admin", "admin"):
        raise HTTPException(403, "Only administrators are permitted to trigger database backups.")

    try:
        res = create_backup()
        return {
            "ok": True,
            "message": "Point-in-time database backup snapshot created successfully.",
            "backup": res.to_dict()
        }
    except Exception as e:
        raise HTTPException(500, f"Backup creation failed: {str(e)}")

@router.get("/list")
def get_backup_list(request: Request, db: Session = Depends(get_db)):
    """Lists available local and cloud database backups."""
    user, _ = identity(db, request)
    if user.role not in ("super_admin", "admin"):
        raise HTTPException(403, "Access restricted to administrators.")

    return {
        "ok": True,
        "backups": list_backups()
    }

@router.get("/download/{filename}")
def download_backup(filename: str, request: Request, db: Session = Depends(get_db)):
    """Securely downloads an encrypted/compressed database snapshot."""
    user, _ = identity(db, request)
    if user.role not in ("super_admin", "admin"):
        raise HTTPException(403, "Access restricted to administrators.")

    # Guard against directory traversal
    if ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(400, "Invalid backup filename.")

    file_path = BACKUP_DIR / filename
    if not file_path.is_file():
        raise HTTPException(404, "Backup file not found.")

    return FileResponse(
        path=file_path,
        media_type="application/gzip",
        filename=filename,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )
