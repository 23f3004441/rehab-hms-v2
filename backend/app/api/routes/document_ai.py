"""
Document AI Extraction API Route
Accepts hospital discharge summaries, doctor prescriptions, referral slips, or raw text,
and extracts structured patient registration data for zero-typing intake.
"""
import base64
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, HTTPException
from pydantic.main import BaseModel
from sqlalchemy.orm import Session

from ...core.doc_extractor import (
    extract_text_from_image_ocr,
    extract_text_from_pdf,
    parse_medical_document_text,
    extract_structured_document,
)
from ...core.security import identity
from ..deps import get_db

router = APIRouter(tags=["Document AI"])


class TextExtractRequest(BaseModel):
    raw_text: Optional[str] = None
    file_data: Optional[str] = None
    filename: Optional[str] = None


@router.post("/extract-document")
async def extract_document(
    request: Request,
    file: Optional[UploadFile] = File(None),
    raw_text: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    """
    Extracts structured patient intake details from an uploaded medical document (PDF / image)
    or from pasted raw referral text.
    """
    # Enforce authentication
    user, _ = identity(db, request)

    text = ""
    filename = ""
    file_bytes = b""
    content_type = ""

    # 1. Handle Multipart File Upload
    if file and file.filename:
        filename = file.filename
        content_type = file.content_type or "application/octet-stream"
        file_bytes = await file.read()

        if filename.lower().endswith(".pdf") or "pdf" in content_type:
            text = extract_text_from_pdf(file_bytes)
        elif any(ext in filename.lower() for ext in [".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"]) or "image" in content_type:
            ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ".png"
            text = extract_text_from_image_ocr(file_bytes, ext)

    # 2. Handle Raw Text Form or JSON Body fallback
    if not text.strip() and raw_text and raw_text.strip():
        text = raw_text.strip()

    # 3. Handle JSON Body (if sent as application/json)
    if not text.strip():
        try:
            body = await request.json()
            if isinstance(body, dict):
                if body.get("raw_text"):
                    text = body["raw_text"]
                elif body.get("file_data"):
                    b64_data = body["file_data"]
                    filename = body.get("filename", "document.pdf")
                    if "," in b64_data:
                        b64_data = b64_data.split(",", 1)[1]
                    file_bytes = base64.b64decode(b64_data)
                    if filename.lower().endswith(".pdf"):
                        text = extract_text_from_pdf(file_bytes)
                    else:
                        text = extract_text_from_image_ocr(file_bytes, ".png")
        except Exception:
            pass

    if not text.strip():
        return {
            "success": False,
            "message": "No readable text could be extracted from this document. Please ensure the document is clear or paste text directly.",
            "extracted": {},
        }

    # Determine page count
    page_count = 1
    if file_bytes and (filename.lower().endswith(".pdf") or "pdf" in content_type):
        try:
            try:
                import fitz
            except ImportError:
                import pymupdf as fitz
            with fitz.open(stream=file_bytes, filetype="pdf") as doc:
                page_count = len(doc)
        except Exception:
            pass

    structured_result = extract_structured_document(text)

    # Encode file for automatic document attachment if file_bytes were provided
    file_attachment = None
    if file_bytes and filename:
        data_uri = f"data:{content_type};base64,{base64.b64encode(file_bytes).decode('ascii')}"
        file_attachment = {
            "name": filename,
            "category": "Referral letter" if "referral" in filename.lower() else ("Discharge summary" if "discharge" in filename.lower() else "Medical document"),
            "size": len(file_bytes),
            "type": content_type,
            "data": data_uri,
        }

    return {
        "success": True,
        "filename": filename,
        "page_count": page_count,
        "document_type": structured_result.get("document_type", "Clinical Document"),
        "is_synthetic_test_data": structured_result.get("is_synthetic_test_data", False),
        "patient": structured_result.get("patient", {}),
        "caregiver": structured_result.get("caregiver", {}),
        "referral": structured_result.get("referral", {}),
        "clinical": structured_result.get("clinical", {}),
        "vitals": structured_result.get("vitals", {}),
        "billing": structured_result.get("billing", {}),
        "roles": structured_result.get("roles", {}),
        "fields": structured_result.get("fields", {}),
        "extracted": structured_result.get("flat_extracted", {}),
        "warnings": structured_result.get("warnings", []),
        "summary": structured_result.get("summary", ""),
        "text_preview": text[:500] + ("..." if len(text) > 500 else ""),
        "attachment": file_attachment,
    }

