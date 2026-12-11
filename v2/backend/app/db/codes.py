"""Transactional sequential human code generator backed by code_counter."""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

CODE_PREFIXES: dict[str, str] = {
    "branch": "BR",
    "department": "DEPT",
    "staff": "STF",
    "service_item": "SRV",
    "package": "PKG",
    "package_purchase": "PKP",
    "exercise": "EXR",
    "inventory_item": "ITM",
    "lab_test": "TST",
    "patient": "PT",
    "enquiry": "ENQ",
    "patient_feedback": "FB",
    "complaint": "CMP",
    "episode": "EP",
    "appointment": "AP",
    "assessment": "AS",
    "care_plan": "CP",
    "quotation": "QT",
    "session": "SE",
    "discharge": "DC",
    "admission": "ADM",
    "invoice": "INV",
    "credit_note": "CN",
    "payment": "RC",
    "refund": "RF",
    "refund_request": "RQ",
    "invoice_waiver": "WV",
    "corporate_account": "CA",
    "consolidated_invoice": "CI",
    "expense": "EXP",
    "prescription": "RX",
    "purchase_order": "PO",
    "lab_request": "LR",
    "diagnostic_centre": "DGC",
    "therapy_template": "TPL",
}


def next_code(session: Session, prefix: str, *, width: int = 6) -> str:
    """Allocate the next sequential code for `prefix` inside the caller's transaction.

    Uses a single atomic INSERT ... ON CONFLICT DO UPDATE ... RETURNING statement
    compatible with both SQLite (>= 3.35) and PostgreSQL.
    """
    clean_prefix = prefix.strip().upper()
    if not clean_prefix:
        raise ValueError("Code prefix must be a non-empty string")
    stmt = text(
        """
        INSERT INTO code_counter (prefix, next_value)
        VALUES (:prefix, 2)
        ON CONFLICT (prefix) DO UPDATE
            SET next_value = code_counter.next_value + 1
        RETURNING next_value
        """
    )
    new_next = session.execute(stmt, {"prefix": clean_prefix}).scalar_one()
    allocated = int(new_next) - 1
    return f"{clean_prefix}-{allocated:0{width}d}"
