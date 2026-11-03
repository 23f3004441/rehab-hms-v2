"""
Health Check API Route
"""
from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.orm import Session
from ..deps import get_db

router = APIRouter(tags=["Health"])

@router.get("/health")
def health(db: Session = Depends(get_db)):
    """Verifies that the database engine can execute queries."""
    db.execute(text("SELECT 1"))
    return {"status": "ok"}

