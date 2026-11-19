"""
Storage API Routes
Provides secure file upload and download endpoints with authentication checks.
"""
from fastapi import APIRouter, Depends, File, UploadFile, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
import io

from ...core.security import identity
from ...core.storage import storage
from ..deps import get_db
from sqlalchemy.orm import Session

router = APIRouter(prefix="/storage", tags=["Storage & File Uploads"])

MAX_UPLOAD_SIZE = 25 * 1024 * 1024  # 25 MB

@router.post("/upload")
async def upload_file(
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    """Securely uploads a clinical or administrative document to storage."""
    user, _ = identity(db, request)
    
    file_bytes = await file.read()
    if len(file_bytes) > MAX_UPLOAD_SIZE:
        raise HTTPException(413, "Uploaded file exceeds maximum limit of 25MB.")

    result = storage.save_bytes(file_bytes, file.filename or "upload.bin", file.content_type)
    return {
        "ok": True,
        "file": result.to_dict()
    }

@router.get("/file/{path:path}")
def get_file(
    path: str,
    request: Request,
    db: Session = Depends(get_db)
):
    """Retrieves and streams a file with authentication."""
    # Allow authenticated staff or verify valid session
    user, _ = identity(db, request)
    
    try:
        content_bytes, content_type = storage.get_bytes(path)
        return Response(
            content=content_bytes,
            media_type=content_type,
            headers={"Content-Disposition": f'inline; filename="{path.split("/")[-1]}"'}
        )
    except FileNotFoundError:
        raise HTTPException(404, "Requested document not found.")
    except Exception as e:
        raise HTTPException(400, f"Error retrieving document: {str(e)}")
