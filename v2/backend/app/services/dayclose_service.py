"""Billing B-4 service: daily cash close and reconciliation.

Expected amounts come from payment, refund and expense_payment rows for the business date. Per-mode detail is kept in
day_close.snapshot_json so the screen, the printed report and the exports read the same stored numbers.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core import config as config_mod
from app.core.audit import write_audit
from app.core.config import ensure_utc
from app.core.permissions import CurrentUser
from app.core.validation import FieldValidationError
from app.models.billing import DayClose, Invoice, RefundRequest
from app.models.foundation import RefItem, Staff
from app.schemas.finance import DayCloseRequest, ReopenRequest
from app.services.billing_service import resolve_approver
from app.services.collections_service import _err, _today


def _is_cash(mode: str) -> bool:
    return mode.strip().lower() == "cash"


def _mode_list(db: Session) -> list[tuple[str, str]]:
    items = db.scalars(select(RefItem).where(RefItem.list_key == "payment_method", RefItem.is_active.is_(True)).order_by(RefItem.sort_order, RefItem.id)).all()
    return [(i.value, i.label) for i in items]


def _local(ctx: CurrentUser, dt: datetime) -> date:
    return ensure_utc(dt).astimezone(ZoneInfo(ctx.branch_timezone)).date()


def _sums(db: Session, sql: str, **params: Any) -> dict[str, int]:
    return {r[0]: int(r[1]) for r in db.execute(text(sql), params).all()}


def figures(db: Session, ctx: CurrentUser, bdate: date, opening_override: int | None = None) -> dict:
    """Expected amounts by payment mode for one business date."""
    collected = _sums(db, "SELECT method_value, SUM(amount_paise) FROM payment WHERE branch_id = :b AND business_date = :d AND status = 'valid' GROUP BY method_value", b=ctx.branch_id, d=bdate)
    expense_paid = _sums(
        db, "SELECT ep.method_value, SUM(ep.amount_paise) FROM expense_payment ep JOIN expense e ON e.id = ep.expense_id "
        "WHERE e.branch_id = :b AND ep.business_date = :d AND ep.status = 'valid' GROUP BY ep.method_value", b=ctx.branch_id, d=bdate)
    refunds: dict[str, int] = {}
    window = db.execute(text("SELECT method_value, amount_paise, refunded_at FROM refund WHERE branch_id = :b AND refunded_at >= :lo AND refunded_at < :hi"),
                        {"b": ctx.branch_id, "lo": datetime.combine(bdate - timedelta(days=1), datetime.min.time()), "hi": datetime.combine(bdate + timedelta(days=2), datetime.min.time())}).all()
    for method, amount, at in window:
        at = at if isinstance(at, datetime) else datetime.fromisoformat(str(at))
        if _local(ctx, at) == bdate:
            refunds[method] = refunds.get(method, 0) + int(amount)
    modes = _mode_list(db)
    known = {v for v, _ in modes}
    for extra in sorted((set(collected) | set(refunds) | set(expense_paid)) - known):
        modes.append((extra, extra))
    previous = db.scalar(select(DayClose).where(DayClose.branch_id == ctx.branch_id, DayClose.business_date < bdate, DayClose.status == "closed").order_by(DayClose.business_date.desc()))
    default_opening = previous.counted_cash_paise if previous is not None else 0
    opening = default_opening if opening_override is None else opening_override
    rows = []
    for value, label in modes:
        c, r, x = collected.get(value, 0), refunds.get(value, 0), expense_paid.get(value, 0)
        cash_mode = _is_cash(value)
        # Only cash leaves the drawer. Refunds and expenses paid by UPI, card, cheque or bank come out of the bank, not out of the day's takings.
        rows.append({"mode": value, "label": label, "is_cash": cash_mode, "collected_paise": c, "refunds_paise": r, "expense_paise": x, "net_paise": (c - r - x) if cash_mode else c})
    cash_net = sum(r["net_paise"] for r in rows if r["is_cash"])
    for r in rows:
        r["expected_paise"] = r["net_paise"] + (opening if r["is_cash"] else 0)
    return {
        "business_date": bdate.isoformat(), "modes": rows, "opening_cash_paise": opening, "default_opening_cash_paise": default_opening,
        "expected_cash_paise": opening + cash_net, "total_collected_paise": sum(r["collected_paise"] for r in rows),
        "total_refunds_paise": sum(r["refunds_paise"] for r in rows), "total_expense_paise": sum(r["expense_paise"] for r in rows),
    }


def warnings(db: Session, ctx: CurrentUser, bdate: date) -> list[dict]:
    out = []
    drafts = [i for i in db.scalars(select(Invoice).where(Invoice.branch_id == ctx.branch_id, Invoice.status == "draft")).all() if _local(ctx, i.created_at) == bdate]
    if drafts:
        out.append({"kind": "draft_invoices", "count": len(drafts), "message": f"{len(drafts)} draft invoice(s) dated this day are not issued yet.", "items": [i.code for i in drafts][:10]})
    pending = [r for r in db.scalars(select(RefundRequest).where(RefundRequest.branch_id == ctx.branch_id, RefundRequest.status == "requested")).all() if _local(ctx, r.created_at) <= bdate]
    if pending:
        out.append({"kind": "pending_refunds", "count": len(pending), "message": f"{len(pending)} refund request(s) are still waiting for a decision.", "items": [r.code for r in pending][:10]})
    return out


def _names(db: Session, ids: set[int | None]) -> dict[int, str]:
    clean = {i for i in ids if i}
    return {s.id: s.full_name for s in db.scalars(select(Staff).where(Staff.id.in_(clean))).all()} if clean else {}


def _row_out(db: Session, ctx: CurrentUser, dc: DayClose, names: dict[int, str] | None = None) -> dict:
    names = names or _names(db, {dc.closed_by_staff_id, dc.reopened_by_staff_id})
    snap = dc.snapshot_json or {}
    return {
        "id": dc.id, "business_date": dc.business_date.isoformat(), "status": dc.status, "opening_cash_paise": dc.opening_cash_paise,
        "expected_cash_paise": dc.expected_cash_paise, "counted_cash_paise": dc.counted_cash_paise, "difference_paise": dc.variance_paise,
        "total_expected_paise": snap.get("total_expected_paise", dc.expected_cash_paise), "total_counted_paise": snap.get("total_counted_paise", dc.counted_cash_paise),
        "total_difference_paise": snap.get("total_difference_paise", dc.variance_paise), "reason": dc.variance_reason,
        "closed_by": names.get(dc.closed_by_staff_id), "closed_at": dc.closed_at.isoformat() if dc.closed_at else None,
        "reopened_by": names.get(dc.reopened_by_staff_id) if dc.reopened_by_staff_id else None,
        "reopened_at": dc.reopened_at.isoformat() if dc.reopened_at else None, "reopen_reason": dc.reopen_reason,
        "modes": snap.get("modes", []), "warnings": snap.get("warnings", []), "history": snap.get("history", []),
    }


def _existing(db: Session, ctx: CurrentUser, bdate: date) -> DayClose | None:
    return db.scalar(select(DayClose).where(DayClose.branch_id == ctx.branch_id, DayClose.business_date == bdate))


def preview(db: Session, ctx: CurrentUser, bdate: date, opening: int | None = None) -> dict:
    data = figures(db, ctx, bdate, opening)
    dc = _existing(db, ctx, bdate)
    return {**data, "warnings": warnings(db, ctx, bdate), "close": _row_out(db, ctx, dc) if dc is not None else None,
            "can_close": bdate <= _today(ctx) and (dc is None or dc.status != "closed"), "is_future": bdate > _today(ctx)}


def _prepare(db: Session, ctx: CurrentUser, payload: DayCloseRequest, *, strict: bool) -> tuple[DayClose | None, dict, list[dict], int]:
    """Work out expected, counted and difference for every mode. With strict=False nothing is refused for a missing reason."""
    bdate = payload.business_date
    if bdate > _today(ctx):
        raise FieldValidationError({"business_date": "A day that has not happened yet cannot be closed."})
    dc = _existing(db, ctx, bdate)
    if dc is not None and dc.status == "closed":
        raise _err(status.HTTP_409_CONFLICT, "DAY_ALREADY_CLOSED", f"The business day {bdate.isoformat()} is already closed.")
    data = figures(db, ctx, bdate, payload.opening_paise())
    counted = payload.counted_paise()
    fields: dict[str, str] = {}
    rows = []
    for r in data["modes"]:
        value = r["mode"]
        if value not in counted:
            if r["expected_paise"] != 0 or r["is_cash"]:
                fields[f"counted.{value}"] = f"Enter the counted amount for {r['label']}."
            counted_paise = 0
        else:
            counted_paise = counted[value]
        rows.append({**r, "counted_paise": counted_paise, "difference_paise": counted_paise - r["expected_paise"]})
    for u in sorted(set(counted) - {r["mode"] for r in rows}):
        fields[f"counted.{u}"] = "This payment mode is not in the list."
    if fields:
        raise FieldValidationError(fields)
    total_diff = sum(r["difference_paise"] for r in rows)
    if strict and any(r["difference_paise"] != 0 for r in rows) and not payload.reason:
        raise FieldValidationError({"reason": "Give a reason for the difference between expected and counted."})
    return dc, data, rows, total_diff


def check_counts(db: Session, ctx: CurrentUser, payload: DayCloseRequest) -> dict:
    """Show the differences for the counts typed so far. Nothing is saved."""
    _dc, data, rows, total_diff = _prepare(db, ctx, payload, strict=False)
    return {"business_date": payload.business_date.isoformat(), "modes": rows, "opening_cash_paise": data["opening_cash_paise"], "expected_cash_paise": data["expected_cash_paise"],
            "total_expected_paise": sum(r["expected_paise"] for r in rows), "total_counted_paise": sum(r["counted_paise"] for r in rows), "total_difference_paise": total_diff,
            "reason_required": total_diff != 0 or any(r["difference_paise"] != 0 for r in rows), "expected_cash_negative": data["expected_cash_paise"] < 0}


def close_day(db: Session, ctx: CurrentUser, payload: DayCloseRequest) -> dict:
    bdate = payload.business_date
    dc, data, rows, total_diff = _prepare(db, ctx, payload, strict=True)
    cash = [r for r in rows if r["is_cash"]]
    expected_cash, counted_cash = data["expected_cash_paise"], sum(r["counted_paise"] for r in cash)
    if expected_cash < 0:
        raise _err(status.HTTP_409_CONFLICT, "EXPECTED_CASH_NEGATIVE", "Cash paid out is more than the cash available. Check the opening cash.")
    warns = warnings(db, ctx, bdate)
    now = config_mod.utc_now()
    event = {"event": "closed", "at": now.isoformat(), "by": ctx.staff_id, "reason": payload.reason}
    snap = {
        "modes": rows, "opening_cash_paise": data["opening_cash_paise"], "total_expected_paise": sum(r["expected_paise"] for r in rows),
        "total_counted_paise": sum(r["counted_paise"] for r in rows), "total_difference_paise": total_diff, "warnings": warns,
        "history": ((dc.snapshot_json or {}).get("history", []) if dc is not None else []) + [event],
    }
    before = None
    if dc is None:
        dc = DayClose(branch_id=ctx.branch_id, business_date=bdate, created_by_staff_id=ctx.staff_id)
        db.add(dc)
    else:
        before = _row_out(db, ctx, dc)
    dc.expected_cash_paise, dc.counted_cash_paise, dc.variance_paise = expected_cash, counted_cash, counted_cash - expected_cash
    dc.variance_reason, dc.closed_by_staff_id, dc.closed_at, dc.status = payload.reason, ctx.staff_id, now, "closed"
    dc.opening_cash_paise, dc.snapshot_json = data["opening_cash_paise"], snap
    dc.reopened_by_staff_id = dc.reopened_at = dc.reopen_reason = None
    dc.updated_by_staff_id = ctx.staff_id
    db.flush()
    out = _row_out(db, ctx, dc)
    write_audit(db, ctx, action="day_close.closed", entity_type="day_close", entity_id=dc.id, before=before, after={
        "business_date": out["business_date"], "expected_cash_paise": out["expected_cash_paise"], "counted_cash_paise": out["counted_cash_paise"],
        "total_difference_paise": out["total_difference_paise"]}, reason=payload.reason)
    return out


def reopen_day(db: Session, ctx: CurrentUser, day_close_id: int, payload: ReopenRequest) -> dict:
    dc = db.get(DayClose, day_close_id)
    if dc is None or dc.branch_id != ctx.branch_id:
        raise _err(status.HTTP_404_NOT_FOUND, "DAY_CLOSE_NOT_FOUND", "Day close not found.")
    approver_id = resolve_approver(db, ctx, "approve.reopen_day", payload.approver)
    if approver_id is None:
        raise _err(status.HTTP_409_CONFLICT, "DAY_REOPEN_APPROVAL_REQUIRED", "Reopening a closed day needs an approver. Ask someone who can approve to enter their username and password.")
    if dc.status != "closed":
        raise _err(status.HTTP_409_CONFLICT, "DAY_NOT_CLOSED", "This day is not closed.")
    before = _row_out(db, ctx, dc)
    now = config_mod.utc_now()
    snap = dict(dc.snapshot_json or {})
    snap["history"] = list(snap.get("history", [])) + [{"event": "reopened", "at": now.isoformat(), "by": ctx.staff_id, "approved_by": approver_id, "reason": payload.reason}]
    dc.snapshot_json = snap
    dc.status, dc.reopened_by_staff_id, dc.reopened_at, dc.reopen_reason = "reopened", ctx.staff_id, now, payload.reason
    dc.closing_approved_by_staff_id, dc.closing_approved_at = approver_id, now
    dc.updated_by_staff_id = ctx.staff_id
    db.flush()
    out = _row_out(db, ctx, dc)
    write_audit(db, ctx, action="day_close.reopened", entity_type="day_close", entity_id=dc.id, before={"status": before["status"], "business_date": before["business_date"]},
                after={"status": "reopened", "approved_by_staff_id": approver_id}, reason=payload.reason)
    return out


def history(db: Session, ctx: CurrentUser, *, date_from: date | None = None, date_to: date | None = None, status_filter: str | None = None) -> dict:
    stmt = select(DayClose).where(DayClose.branch_id == ctx.branch_id)
    if date_from:
        stmt = stmt.where(DayClose.business_date >= date_from)
    if date_to:
        stmt = stmt.where(DayClose.business_date <= date_to)
    if status_filter:
        stmt = stmt.where(DayClose.status == status_filter)
    items = db.scalars(stmt.order_by(DayClose.business_date.desc())).all()
    names = _names(db, {i.closed_by_staff_id for i in items} | {i.reopened_by_staff_id for i in items})
    rows = [_row_out(db, ctx, i, names) for i in items]
    return {"items": rows, "total": len(rows)}


def get_close(db: Session, ctx: CurrentUser, day_close_id: int) -> dict:
    dc = db.get(DayClose, day_close_id)
    if dc is None or dc.branch_id != ctx.branch_id:
        raise _err(status.HTTP_404_NOT_FOUND, "DAY_CLOSE_NOT_FOUND", "Day close not found.")
    return _row_out(db, ctx, dc)
