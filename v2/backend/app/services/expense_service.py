"""Billing B-4 service: expense categories, expenses, expense payments and the payables list.

Every payable figure comes from the v_expense_balance view. Nothing is added up in the screen.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from fastapi import status
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.core import config as config_mod
from app.core.audit import write_audit
from app.core.permissions import CurrentUser
from app.core.validation import FieldValidationError, escape_like
from app.db.codes import CODE_PREFIXES, next_code
from app.models.billing import Expense, ExpenseCategory, ExpensePayment
from app.models.foundation import Department, Staff
from app.schemas.finance import CancelRequest, CategoryCreateRequest, ExpenseBody, ExpensePaymentRequest
from app.services.billing_service import resolve_approver
from app.services.collections_service import BACKDATE_LIMIT_DAYS, _assert_open_date, _err, _method_ok, _needs_reference, _today

BUCKETS = ("not_due", "0-30", "31-60", "61-90", "90+")
BUCKET_LABELS = {"not_due": "Not due", "0-30": "0 to 30 days", "31-60": "31 to 60 days", "61-90": "61 to 90 days", "90+": "Over 90 days"}
DISPLAY_STATUSES = ("draft", "approved", "partly_paid", "paid", "cancelled")
EXPENSE_APPROVAL_KEY = "approve.expense"


def bucket_for(days_past_due: int) -> str:
    if days_past_due <= 0:
        return "not_due"
    if days_past_due <= 30:
        return "0-30"
    if days_past_due <= 60:
        return "31-60"
    if days_past_due <= 90:
        return "61-90"
    return "90+"


# --------------------------------------------------------------------------- categories


def _category_out(c: ExpenseCategory) -> dict:
    return {"id": c.id, "name": c.name, "kind": c.kind, "is_active": bool(c.is_active)}


def list_categories(db: Session, ctx: CurrentUser, *, include_inactive: bool = True) -> list[dict]:
    stmt = select(ExpenseCategory).where(ExpenseCategory.branch_id == ctx.branch_id)
    if not include_inactive:
        stmt = stmt.where(ExpenseCategory.is_active.is_(True))
    return [_category_out(c) for c in db.scalars(stmt.order_by(ExpenseCategory.name)).all()]


def create_category(db: Session, ctx: CurrentUser, payload: CategoryCreateRequest) -> dict:
    exists = db.scalar(select(ExpenseCategory.id).where(ExpenseCategory.branch_id == ctx.branch_id, func.lower(ExpenseCategory.name) == payload.name.lower()))
    if exists is not None:
        raise FieldValidationError({"name": "A category with this name already exists."})
    cat = ExpenseCategory(branch_id=ctx.branch_id, name=payload.name, kind=payload.kind, is_active=True, created_by_staff_id=ctx.staff_id)
    db.add(cat)
    db.flush()
    write_audit(db, ctx, action="expense_category.created", entity_type="expense_category", entity_id=cat.id, after=_category_out(cat))
    return _category_out(cat)


def set_category_active(db: Session, ctx: CurrentUser, category_id: int, active: bool) -> dict:
    cat = db.get(ExpenseCategory, category_id)
    if cat is None or cat.branch_id != ctx.branch_id:
        raise _err(status.HTTP_404_NOT_FOUND, "CATEGORY_NOT_FOUND", "Expense category not found.")
    before = _category_out(cat)
    cat.is_active = active
    cat.updated_by_staff_id = ctx.staff_id
    db.flush()
    write_audit(db, ctx, action="expense_category.activated" if active else "expense_category.deactivated", entity_type="expense_category", entity_id=cat.id, before=before, after=_category_out(cat))
    return _category_out(cat)


# --------------------------------------------------------------------------- expenses


def _balances(db: Session, ids: list[int]) -> dict[int, tuple[int, int, int]]:
    if not ids:
        return {}
    rows = db.execute(text("SELECT expense_id, total_paise, paid_paise, outstanding_paise FROM v_expense_balance WHERE expense_id IN (%s)" % ",".join(str(int(i)) for i in ids))).all()
    return {r[0]: (int(r[1]), int(r[2]), int(r[3])) for r in rows}


def display_status(stored: str, total: int, paid: int) -> str:
    if stored != "approved":
        return stored
    if total > 0 and paid >= total:
        return "paid"
    return "partly_paid" if paid > 0 else "approved"


def _names(db: Session, ids: set[int | None]) -> dict[int, str]:
    clean = {i for i in ids if i}
    if not clean:
        return {}
    return {s.id: s.full_name for s in db.scalars(select(Staff).where(Staff.id.in_(clean))).all()}


def _expense_rows(db: Session, ctx: CurrentUser, items: list[Expense]) -> list[dict]:
    bal = _balances(db, [e.id for e in items])
    cats = {c.id: c.name for c in db.scalars(select(ExpenseCategory).where(ExpenseCategory.branch_id == ctx.branch_id)).all()}
    depts = {d.id: d.name for d in db.scalars(select(Department).where(Department.branch_id == ctx.branch_id)).all()}
    staff = _names(db, {e.created_by_staff_id for e in items} | {e.approved_by_staff_id for e in items})
    today = _today(ctx)
    out = []
    for e in items:
        total, paid, outstanding = bal.get(e.id, (e.amount_paise + e.tax_paise, 0, e.amount_paise + e.tax_paise))
        due = e.due_date or e.expense_date
        live = e.status == "approved" and outstanding > 0
        days = (today - due).days if live else None
        out.append({
            "id": e.id, "code": e.code, "expense_date": e.expense_date.isoformat(), "due_date": e.due_date.isoformat() if e.due_date else None,
            "category_id": e.category_id, "category": cats.get(e.category_id, ""), "payee_name": e.payee_name, "description": e.description,
            "bill_reference": e.bill_reference, "department_id": e.department_id, "department": depts.get(e.department_id) if e.department_id else None,
            "status": e.status, "display_status": display_status(e.status, total, paid),
            "total_paise": total, "paid_paise": paid, "outstanding_paise": outstanding if e.status != "cancelled" else 0,
            "days_past_due": max(days, 0) if days is not None else None, "bucket": bucket_for(days) if days is not None else None,
            "entered_by": staff.get(e.created_by_staff_id), "approved_by": staff.get(e.approved_by_staff_id),
            "approved_at": e.approved_at.isoformat() if e.approved_at else None, "cancel_reason": e.cancel_reason, "has_attachment": e.document_id is not None,
        })
    return out


def _get(db: Session, ctx: CurrentUser, expense_id: int) -> Expense:
    e = db.get(Expense, expense_id)
    if e is None or e.branch_id != ctx.branch_id:
        raise _err(status.HTTP_404_NOT_FOUND, "EXPENSE_NOT_FOUND", "Expense not found.")
    return e


def _snap(row: dict) -> dict:
    keys = ("code", "expense_date", "category", "payee_name", "total_paise", "status", "bill_reference", "due_date")
    return {k: row[k] for k in keys}


def _validate_body(db: Session, ctx: CurrentUser, body: ExpenseBody) -> None:
    fields: dict[str, str] = {}
    cat = db.get(ExpenseCategory, body.category_id)
    if cat is None or cat.branch_id != ctx.branch_id or not cat.is_active:
        fields["category_id"] = "Pick an active category from the list."
    if body.department_id is not None:
        dept = db.scalar(select(Department.id).where(Department.id == body.department_id, Department.branch_id == ctx.branch_id))
        if dept is None:
            fields["department_id"] = "Pick a department from the list."
    if body.expense_date > _today(ctx):
        fields["expense_date"] = "The expense date cannot be in the future."
    if body.due_date is not None and body.due_date < body.expense_date:
        fields["due_date"] = "The due date cannot be before the expense date."
    if fields:
        raise FieldValidationError(fields)


def create_expense(db: Session, ctx: CurrentUser, body: ExpenseBody) -> dict:
    _validate_body(db, ctx, body)
    e = Expense(
        code=next_code(db, CODE_PREFIXES["expense"]), branch_id=ctx.branch_id, category_id=body.category_id, payee_type="other", payee_name=body.payee_name,
        description=body.description, bill_reference=body.bill_reference, expense_date=body.expense_date, due_date=body.due_date, amount_paise=body.amount_paise(),
        tax_paise=0, department_id=body.department_id, status="draft", created_by_staff_id=ctx.staff_id,
    )
    db.add(e)
    db.flush()
    row = _expense_rows(db, ctx, [e])[0]
    write_audit(db, ctx, action="expense.created", entity_type="expense", entity_id=e.id, after=_snap(row))
    return row


def update_expense(db: Session, ctx: CurrentUser, expense_id: int, body: ExpenseBody) -> dict:
    e = _get(db, ctx, expense_id)
    if e.status != "draft":
        raise _err(status.HTTP_409_CONFLICT, "EXPENSE_LOCKED", "Only a draft expense can be edited. Cancel this one and enter it again.")
    _validate_body(db, ctx, body)
    before = _snap(_expense_rows(db, ctx, [e])[0])
    e.category_id, e.payee_name, e.description, e.bill_reference = body.category_id, body.payee_name, body.description, body.bill_reference
    e.expense_date, e.due_date, e.amount_paise, e.department_id = body.expense_date, body.due_date, body.amount_paise(), body.department_id
    e.updated_by_staff_id = ctx.staff_id
    db.flush()
    row = _expense_rows(db, ctx, [e])[0]
    write_audit(db, ctx, action="expense.updated", entity_type="expense", entity_id=e.id, before=before, after=_snap(row))
    return row


def get_expense(db: Session, ctx: CurrentUser, expense_id: int) -> dict:
    e = _get(db, ctx, expense_id)
    row = _expense_rows(db, ctx, [e])[0]
    pays = db.scalars(select(ExpensePayment).where(ExpensePayment.expense_id == e.id).order_by(ExpensePayment.id)).all()
    staff = _names(db, {p.paid_by_staff_id for p in pays})
    row["payments"] = [
        {"id": p.id, "business_date": p.business_date.isoformat(), "amount_paise": p.amount_paise, "method_value": p.method_value, "reference": p.reference,
         "status": p.status, "paid_by": staff.get(p.paid_by_staff_id)}
        for p in pays
    ]
    return row


def _need_approval(db: Session, ctx: CurrentUser, approver: Any, what: str) -> int:
    approver_id = resolve_approver(db, ctx, EXPENSE_APPROVAL_KEY, approver)
    if approver_id is None:
        raise _err(status.HTTP_409_CONFLICT, "EXPENSE_APPROVAL_REQUIRED", f"{what} needs an approver. Ask someone who can approve expenses to enter their username and password.")
    return approver_id


def approve_expense(db: Session, ctx: CurrentUser, expense_id: int, approver: Any) -> dict:
    e = _get(db, ctx, expense_id)
    approver_id = _need_approval(db, ctx, approver, "Approving an expense")
    if e.status != "draft":
        raise _err(status.HTTP_409_CONFLICT, "EXPENSE_NOT_DRAFT", "Only a draft expense can be approved.")
    if e.amount_paise + e.tax_paise <= 0:
        raise _err(status.HTTP_409_CONFLICT, "EXPENSE_ZERO", "An expense with no amount cannot be approved.")
    before = _snap(_expense_rows(db, ctx, [e])[0])
    e.status = "approved"
    e.approved_by_staff_id = approver_id
    e.approved_at = config_mod.utc_now()
    e.updated_by_staff_id = ctx.staff_id
    db.flush()
    row = _expense_rows(db, ctx, [e])[0]
    write_audit(db, ctx, action="expense.approved", entity_type="expense", entity_id=e.id, before=before, after={**_snap(row), "approved_by_staff_id": approver_id, "entered_by_staff_id": e.created_by_staff_id})
    return row


def cancel_expense(db: Session, ctx: CurrentUser, expense_id: int, payload: CancelRequest) -> dict:
    e = _get(db, ctx, expense_id)
    approver_id = _need_approval(db, ctx, payload.approver, "Cancelling an expense")
    if e.status not in ("draft", "approved"):
        raise _err(status.HTTP_409_CONFLICT, "EXPENSE_NOT_CANCELLABLE", "This expense is already cancelled.")
    paid = _balances(db, [e.id])[e.id][1]
    if paid > 0:
        raise _err(status.HTTP_409_CONFLICT, "EXPENSE_HAS_PAYMENTS", "This expense already has payments. It cannot be cancelled.")
    before = _snap(_expense_rows(db, ctx, [e])[0])
    e.status = "cancelled"
    e.cancel_reason = payload.reason
    e.updated_by_staff_id = ctx.staff_id
    db.flush()
    row = _expense_rows(db, ctx, [e])[0]
    write_audit(db, ctx, action="expense.cancelled", entity_type="expense", entity_id=e.id, before=before, after={**_snap(row), "approved_by_staff_id": approver_id}, reason=payload.reason)
    return row


def pay_expense(db: Session, ctx: CurrentUser, expense_id: int, payload: ExpensePaymentRequest) -> dict:
    e = _get(db, ctx, expense_id)
    today = _today(ctx)
    bdate = payload.business_date or today
    fields: dict[str, str] = {}
    if bdate > today:
        fields["business_date"] = "The payment date cannot be in the future."
    elif bdate < today - timedelta(days=BACKDATE_LIMIT_DAYS):
        fields["business_date"] = f"The payment date cannot be more than {BACKDATE_LIMIT_DAYS} days back."
    try:
        _method_ok(db, payload.method_value)
    except FieldValidationError as exc:
        fields.update(exc.fields if hasattr(exc, "fields") else {"method_value": "Pick a payment mode from the list."})
    if _needs_reference(payload.method_value) and not payload.reference:
        fields["reference"] = "Enter the transaction or cheque reference."
    if fields:
        raise FieldValidationError(fields)
    if e.status != "approved":
        raise _err(status.HTTP_409_CONFLICT, "EXPENSE_NOT_APPROVED", "Only an approved expense can be paid.")
    _assert_open_date(db, ctx, bdate, what="Expense payments")
    amount = payload.amount_paise()
    total, paid, outstanding = _balances(db, [e.id])[e.id]
    if amount > outstanding:
        raise _err(status.HTTP_409_CONFLICT, "EXPENSE_OVERPAID", "This is more than what is still owed on the expense.", outstanding_paise=outstanding)
    pay = ExpensePayment(expense_id=e.id, business_date=bdate, amount_paise=amount, method_value=payload.method_value, reference=payload.reference,
                         paid_by_staff_id=ctx.staff_id, paid_at=config_mod.utc_now(), status="valid", created_by_staff_id=ctx.staff_id)
    db.add(pay)
    db.flush()
    row = _expense_rows(db, ctx, [e])[0]
    write_audit(db, ctx, action="expense.payment_recorded", entity_type="expense_payment", entity_id=pay.id, after={
        "expense_code": e.code, "amount_paise": amount, "method_value": payload.method_value, "business_date": bdate.isoformat(),
        "outstanding_paise": row["outstanding_paise"]})
    return row


# --------------------------------------------------------------------------- lists


def _filtered(db: Session, ctx: CurrentUser, *, category_id, q, date_from, date_to, only_status=None) -> list[Expense]:
    stmt = select(Expense).where(Expense.branch_id == ctx.branch_id)
    if category_id:
        stmt = stmt.where(Expense.category_id == category_id)
    if q and q.strip():
        like = f"%{escape_like(q.strip())}%"
        stmt = stmt.where(or_(Expense.payee_name.ilike(like, escape="\\"), Expense.description.ilike(like, escape="\\"), Expense.code.ilike(like, escape="\\"), Expense.bill_reference.ilike(like, escape="\\")))
    if date_from:
        stmt = stmt.where(Expense.expense_date >= date_from)
    if date_to:
        stmt = stmt.where(Expense.expense_date <= date_to)
    if only_status:
        stmt = stmt.where(Expense.status.in_(only_status))
    return list(db.scalars(stmt.order_by(Expense.expense_date.desc(), Expense.id.desc())).all())


def list_expenses(db: Session, ctx: CurrentUser, *, status_filter: str | None = None, category_id: int | None = None, q: str | None = None,
                  date_from: date | None = None, date_to: date | None = None, page: int = 1, page_size: int = 25, everything: bool = False) -> dict:
    rows = _expense_rows(db, ctx, _filtered(db, ctx, category_id=category_id, q=q, date_from=date_from, date_to=date_to))
    if status_filter:
        rows = [r for r in rows if r["display_status"] == status_filter]
    live = [r for r in rows if r["status"] != "cancelled"]
    totals = {"total_paise": sum(r["total_paise"] for r in live), "paid_paise": sum(r["paid_paise"] for r in live), "outstanding_paise": sum(r["outstanding_paise"] for r in live if r["status"] == "approved")}
    total = len(rows)
    if not everything:
        rows = rows[(page - 1) * page_size: page * page_size]
    return {"items": rows, "total": total, "page": page, "page_size": page_size, "totals": totals}


def payables(db: Session, ctx: CurrentUser, *, category_id: int | None = None, q: str | None = None, status_filter: str | None = None,
             date_from: date | None = None, date_to: date | None = None, bucket: str | None = None) -> dict:
    rows = _expense_rows(db, ctx, _filtered(db, ctx, category_id=category_id, q=q, date_from=date_from, date_to=date_to, only_status=("approved",)))
    rows = [r for r in rows if r["outstanding_paise"] > 0]
    if status_filter:
        rows = [r for r in rows if r["display_status"] == status_filter]
    buckets = [{"bucket": b, "label": BUCKET_LABELS[b], "count": sum(1 for r in rows if r["bucket"] == b), "outstanding_paise": sum(r["outstanding_paise"] for r in rows if r["bucket"] == b)} for b in BUCKETS]
    if bucket:
        rows = [r for r in rows if r["bucket"] == bucket]
    rows.sort(key=lambda r: (r["due_date"] or r["expense_date"], r["id"]))
    return {"as_of": _today(ctx).isoformat(), "rows": rows, "buckets": buckets, "total_outstanding_paise": sum(r["outstanding_paise"] for r in rows), "count": len(rows)}


def payables_total(db: Session, ctx: CurrentUser) -> int:
    return int(db.execute(text(
        "SELECT COALESCE(SUM(v.outstanding_paise), 0) FROM v_expense_balance v JOIN expense e ON e.id = v.expense_id WHERE e.branch_id = :b AND e.status = 'approved'"), {"b": ctx.branch_id}).scalar() or 0)
