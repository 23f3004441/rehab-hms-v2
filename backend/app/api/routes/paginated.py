"""
Paginated & Searchable Resource Endpoints (v1)
Prevents /api/state monolithic bottleneck as patient records grow into thousands.
"""
from fastapi import APIRouter, Depends, Query, Request, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import select, func, or_, desc
from typing import Optional

from ...core.security import identity
from ...models import Patient, Appointment, Charge, Payment, SessionNote, Plan, User
from ...services import serialize, get_authorized_patient_ids
from ..deps import get_db

router = APIRouter(prefix="/v1", tags=["Paginated & Searchable APIs"])

# -----------------------------------------------------------------------------
# 1. Paginated Patients
# -----------------------------------------------------------------------------
@router.get("/patients")
def list_patients(
    request: Request,
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(25, ge=1, le=100, description="Items per page"),
    search: Optional[str] = Query(None, description="Search by name, phone, or MRN"),
    status: Optional[str] = Query(None, description="Filter by status (Active / Discharged)"),
    gender: Optional[str] = Query(None, description="Filter by gender"),
    db: Session = Depends(get_db)
):
    """Returns paginated, searchable patient directory scoped to user's access rights."""
    user, _ = identity(db, request)
    scoped_ids = get_authorized_patient_ids(db, user)

    query = select(Patient)
    if scoped_ids is not None:
        query = query.where(Patient.id.in_(scoped_ids))

    if search and search.strip():
        term = f"%{search.strip().lower()}%"
        query = query.where(
            or_(
                func.lower(Patient.name).like(term),
                Patient.phone.like(f"%{search.strip()}%"),
                func.lower(Patient.id).like(term)
            )
        )

    if status and status.lower() != "all":
        query = query.where(Patient.status == status)

    if gender:
        query = query.where(func.lower(Patient.gender) == gender.lower())

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    offset = (page - 1) * limit
    patients = list(db.scalars(query.order_by(desc(Patient.created_at)).offset(offset).limit(limit)))

    total_pages = (total + limit - 1) // limit if total > 0 else 1

    return {
        "items": [serialize(p) for p in patients],
        "total": total,
        "page": page,
        "limit": limit,
        "total_pages": total_pages,
        "has_next": page < total_pages,
        "has_prev": page > 1
    }

# -----------------------------------------------------------------------------
# 2. Paginated Appointments
# -----------------------------------------------------------------------------
@router.get("/appointments")
def list_appointments(
    request: Request,
    page: int = Query(1, ge=1),
    limit: int = Query(30, ge=1, le=100),
    date: Optional[str] = Query(None, description="Filter by date YYYY-MM-DD"),
    therapist_id: Optional[str] = Query(None),
    patient_id: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """Returns paginated appointments with quick date and therapist filters."""
    user, _ = identity(db, request)
    scoped_ids = get_authorized_patient_ids(db, user)

    query = select(Appointment)
    if scoped_ids is not None:
        query = query.where(Appointment.patient.in_(scoped_ids))

    if date:
        query = query.where(Appointment.date == date)
    if therapist_id:
        query = query.where(Appointment.therapist == therapist_id)
    if patient_id:
        query = query.where(Appointment.patient == patient_id)
    if status and status.lower() != "all":
        query = query.where(Appointment.status == status)

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    offset = (page - 1) * limit
    appts = list(db.scalars(query.order_by(desc(Appointment.date), Appointment.time).offset(offset).limit(limit)))
    total_pages = (total + limit - 1) // limit if total > 0 else 1

    return {
        "items": [serialize(a) for a in appts],
        "total": total,
        "page": page,
        "limit": limit,
        "total_pages": total_pages,
        "has_next": page < total_pages,
        "has_prev": page > 1
    }

# -----------------------------------------------------------------------------
# 3. Paginated Billing & Charges
# -----------------------------------------------------------------------------
@router.get("/charges")
def list_charges(
    request: Request,
    page: int = Query(1, ge=1),
    limit: int = Query(25, ge=1, le=100),
    patient_id: Optional[str] = Query(None),
    date: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """Returns paginated financial ledger line items."""
    user, _ = identity(db, request)
    if user.role not in ('super_admin', 'admin', 'accounts', 'clinical_lead'):
        raise HTTPException(403, "Access to financial ledger is restricted.")

    query = select(Charge)
    if patient_id:
        query = query.where(Charge.patient == patient_id)
    if date:
        query = query.where(Charge.date == date)

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    offset = (page - 1) * limit
    charges = list(db.scalars(query.order_by(desc(Charge.date)).offset(offset).limit(limit)))
    total_pages = (total + limit - 1) // limit if total > 0 else 1

    return {
        "items": [serialize(c) for c in charges],
        "total": total,
        "page": page,
        "limit": limit,
        "total_pages": total_pages
    }
