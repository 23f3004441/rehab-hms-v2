"""Billing B-4 service: the billing dashboard. Every figure is read from the views or the base tables, nothing is recomputed on screen."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import ensure_utc
from app.core.permissions import CurrentUser
from app.core.validation import FieldValidationError
from app.services import expense_service, receivable_service
from app.services.collections_service import _err, _today

RANGES = ("today", "week", "month", "last_month", "custom")
MAX_CHART_DAYS = 92


def resolve_range(ctx: CurrentUser, key: str, date_from: date | None, date_to: date | None) -> tuple[date, date]:
    today = _today(ctx)
    if key == "today":
        return today, today
    if key == "week":
        return today - timedelta(days=today.weekday()), today
    if key == "month":
        return today.replace(day=1), today
    if key == "last_month":
        end = today.replace(day=1) - timedelta(days=1)
        return end.replace(day=1), end
    if key == "custom":
        if date_from is None or date_to is None:
            raise FieldValidationError({"date_from": "Pick both a start and an end date."})
        if date_from > date_to:
            raise FieldValidationError({"date_from": "The start date cannot be after the end date."})
        if (date_to - date_from).days > 366:
            raise FieldValidationError({"date_to": "Pick a period of at most one year."})
        return date_from, date_to
    raise _err(status.HTTP_422_UNPROCESSABLE_CONTENT, "VALIDATION_ERROR", "Pick today, this week, this month, last month or custom.")


def _local(ctx: CurrentUser, value: Any) -> date:
    dt = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    return ensure_utc(dt).astimezone(ZoneInfo(ctx.branch_timezone)).date()


def _window(d_from: date, d_to: date) -> dict:
    return {"lo": datetime.combine(d_from - timedelta(days=1), datetime.min.time()), "hi": datetime.combine(d_to + timedelta(days=2), datetime.min.time())}


def collections_by_day(db: Session, ctx: CurrentUser, d_from: date, d_to: date) -> dict[date, int]:
    rows = db.execute(text("SELECT business_date, SUM(amount_paise) FROM payment WHERE branch_id = :b AND status = 'valid' AND business_date BETWEEN :f AND :t GROUP BY business_date"),
                      {"b": ctx.branch_id, "f": d_from, "t": d_to}).all()
    return {date.fromisoformat(str(r[0])): int(r[1]) for r in rows}


def collections_by_mode(db: Session, ctx: CurrentUser, d_from: date, d_to: date) -> list[tuple[str, int]]:
    rows = db.execute(text("SELECT method_value, SUM(amount_paise) FROM payment WHERE branch_id = :b AND status = 'valid' AND business_date BETWEEN :f AND :t GROUP BY method_value ORDER BY 2 DESC"),
                      {"b": ctx.branch_id, "f": d_from, "t": d_to}).all()
    return [(r[0], int(r[1])) for r in rows]


def refunds_total(db: Session, ctx: CurrentUser, d_from: date, d_to: date) -> int:
    rows = db.execute(text("SELECT amount_paise, refunded_at FROM refund WHERE branch_id = :b AND refunded_at >= :lo AND refunded_at < :hi"), {"b": ctx.branch_id, **_window(d_from, d_to)}).all()
    return sum(int(a) for a, at in rows if d_from <= _local(ctx, at) <= d_to)


def waivers_total(db: Session, ctx: CurrentUser, d_from: date, d_to: date) -> int:
    rows = db.execute(text("SELECT amount_paise, waived_at FROM invoice_waiver WHERE branch_id = :b AND waived_at >= :lo AND waived_at < :hi"), {"b": ctx.branch_id, **_window(d_from, d_to)}).all()
    return sum(int(a) for a, at in rows if d_from <= _local(ctx, at) <= d_to)


def expenses_total(db: Session, ctx: CurrentUser, d_from: date, d_to: date) -> int:
    return int(db.execute(text("SELECT COALESCE(SUM(v.total_paise), 0) FROM v_expense_balance v JOIN expense e ON e.id = v.expense_id WHERE e.branch_id = :b AND e.status = 'approved' AND e.expense_date BETWEEN :f AND :t"),
                          {"b": ctx.branch_id, "f": d_from, "t": d_to}).scalar() or 0)


def expense_payments_total(db: Session, ctx: CurrentUser, d_from: date, d_to: date) -> int:
    return int(db.execute(text("SELECT COALESCE(SUM(ep.amount_paise), 0) FROM expense_payment ep JOIN expense e ON e.id = ep.expense_id WHERE e.branch_id = :b AND ep.status = 'valid' AND ep.business_date BETWEEN :f AND :t"),
                          {"b": ctx.branch_id, "f": d_from, "t": d_to}).scalar() or 0)


def top_services(db: Session, ctx: CurrentUser, d_from: date, d_to: date, limit: int = 5) -> list[dict]:
    rows = db.execute(text("SELECT il.description, il.line_total_paise, i.issued_at FROM invoice_line il JOIN invoice i ON i.id = il.invoice_id WHERE i.branch_id = :b AND i.status = 'issued' AND i.issued_at >= :lo AND i.issued_at < :hi"),
                      {"b": ctx.branch_id, **_window(d_from, d_to)}).all()
    totals: dict[str, int] = defaultdict(int)
    for desc, amount, at in rows:
        if at is not None and d_from <= _local(ctx, at) <= d_to:
            totals[desc] += int(amount)
    return [{"service": k, "revenue_paise": v} for k, v in sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))[:limit] if v > 0]


def advance_held(db: Session) -> int:
    return int(db.execute(text("SELECT COALESCE(SUM(advance_held_paise), 0) FROM v_patient_balance")).scalar() or 0)


def dashboard(db: Session, ctx: CurrentUser, key: str, date_from: date | None, date_to: date | None) -> dict:
    d_from, d_to = resolve_range(ctx, key, date_from, date_to)
    today = _today(ctx)
    by_day = collections_by_day(db, ctx, d_from, d_to)
    by_mode = collections_by_mode(db, ctx, d_from, d_to)
    collections = sum(by_day.values())
    refunds = refunds_total(db, ctx, d_from, d_to)
    expense_paid = expense_payments_total(db, ctx, d_from, d_to)
    rec = receivable_service.receivables(db, ctx)
    payables_out = expense_service.payables_total(db, ctx)
    chart_from = max(d_from, d_to - timedelta(days=MAX_CHART_DAYS - 1))
    days = [{"date": (chart_from + timedelta(days=i)).isoformat(), "collections_paise": by_day.get(chart_from + timedelta(days=i), 0)} for i in range((d_to - chart_from).days + 1)]
    kpis = [
        {"key": "collected_today", "label": "Collected today", "paise": collections_by_day(db, ctx, today, today).get(today, 0), "link": {"tab": "payments", "date_from": today.isoformat(), "date_to": today.isoformat()}},
        {"key": "collections", "label": "Collections", "paise": collections, "link": {"tab": "payments", "date_from": d_from.isoformat(), "date_to": d_to.isoformat()}},
        {"key": "outstanding", "label": "Outstanding dues", "paise": rec["total_outstanding_paise"], "link": {"tab": "receivables"}},
        {"key": "advance_held", "label": "Advance held", "paise": advance_held(db), "link": {"tab": "payments", "kind": "advance_deposit"}},
        {"key": "refunds", "label": "Refunds", "paise": refunds, "link": {"tab": "refunds"}},
        {"key": "waivers", "label": "Waivers", "paise": waivers_total(db, ctx, d_from, d_to), "link": {"tab": "invoices"}},
        {"key": "expenses", "label": "Expenses", "paise": expenses_total(db, ctx, d_from, d_to), "link": {"tab": "expenses", "date_from": d_from.isoformat(), "date_to": d_to.isoformat()}},
        {"key": "payables", "label": "Payables outstanding", "paise": payables_out, "link": {"tab": "payables"}},
        {"key": "net_cash", "label": "Net cash", "paise": collections - refunds - expense_paid, "link": {"tab": "dayclose"}},
    ]
    return {
        "range": key, "date_from": d_from.isoformat(), "date_to": d_to.isoformat(), "as_of": today.isoformat(), "kpis": kpis,
        "expense_payments_paise": expense_paid,
        "charts": {
            "collections_by_day": days, "collections_by_mode": [{"mode": m, "paise": v} for m, v in by_mode],
            "ageing": [{"bucket": b["bucket"], "balance_paise": b["balance_paise"], "count": b.get("count", 0)} for b in rec["buckets"]],
            "top_services": top_services(db, ctx, d_from, d_to),
            "receivables_vs_payables": {"receivables_paise": rec["total_outstanding_paise"], "payables_paise": payables_out},
        },
    }
