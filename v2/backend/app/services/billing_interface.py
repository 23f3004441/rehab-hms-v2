"""Fixed Billing integration contract stub for parallel module development.

Signatures in this module are FROZEN. When the Billing module is implemented,
only the function bodies below are replaced while keeping every signature,
dataclass, constant, and error code intact.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from fastapi import status
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.permissions import CurrentUser

ALLOWED_BILLING_SOURCE_TYPES: tuple[str, ...] = (
    "registration",
    "consultation",
    "session",
    "package_instalment",
    "bed_day",
    "home_travel",
    "lab",
    "pharmacy",
    "manual",
)

BillingSourceType = Literal[
    "registration",
    "consultation",
    "session",
    "package_instalment",
    "bed_day",
    "home_travel",
    "lab",
    "pharmacy",
    "manual",
]

RegistrationFeeStatus = Literal["not_charged", "due", "paid", "waived"]


@dataclass(frozen=True)
class PatientAccount:
    """Canonical integer-paise financial summary for a patient."""

    billed_paise: int
    paid_paise: int
    advance_held_paise: int
    refunded_paise: int
    waived_paise: int
    dues_paise: int


class BillingNotAvailable(AppError):
    """Raised when a caller invokes billing writes before Billing is enabled."""

    def __init__(self, message: str = "Billing module is not enabled yet.") -> None:
        super().__init__(status.HTTP_501_NOT_IMPLEMENTED, "BILLING_NOT_AVAILABLE", message)


def add_invoice_line(
    session: Session,
    ctx: CurrentUser,
    *,
    patient_id: int,
    episode_id: int | None,
    source_type: BillingSourceType,
    source_id: int | None,
    description: str,
    qty: int,
    unit_price_paise: int,
    tax_basis_points: int = 0,
) -> int:
    """Create a chargeable invoice line and return the new `invoice_line.id`."""
    if source_type not in ALLOWED_BILLING_SOURCE_TYPES:
        raise ValueError(f"Unsupported billing source_type: {source_type!r}")
    _ = (session, ctx, patient_id, episode_id, source_id, description, qty, unit_price_paise, tax_basis_points)
    raise BillingNotAvailable()


def get_patient_dues(session: Session, patient_id: int) -> int:
    """Return total unpaid patient dues in integer paise."""
    _ = (session, patient_id)
    return 0


def get_patient_account(session: Session, patient_id: int) -> PatientAccount:
    """Return the patient's canonical integer-paise account totals."""
    _ = (session, patient_id)
    return PatientAccount(
        billed_paise=0,
        paid_paise=0,
        advance_held_paise=0,
        refunded_paise=0,
        waived_paise=0,
        dues_paise=0,
    )


def get_registration_fee_status(session: Session, patient_id: int) -> RegistrationFeeStatus:
    """Return registration fee status ('not_charged', 'due', 'paid', or 'waived')."""
    _ = (session, patient_id)
    return "not_charged"
