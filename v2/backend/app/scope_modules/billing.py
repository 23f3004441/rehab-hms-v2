"""Billing row visibility: invoices and credit notes are visible to roles with a billing access key."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import ColumnElement, false, true

from app.core.permissions import LEVEL_RANK, CurrentUser

BILLING_VIEW_KEYS = ("billing.view", "billing.collect", "billing.catalogue", "billing.reconcile")


def _invoice_scope(user: CurrentUser, now: datetime) -> ColumnElement[bool]:
    _ = now
    for key in BILLING_VIEW_KEYS:
        if LEVEL_RANK.get(user.level_for(key), 0) >= LEVEL_RANK["view"]:
            return true()
    return false()


ENTITY_SCOPES = {
    "invoice": _invoice_scope,
    "credit_note": _invoice_scope,
}
