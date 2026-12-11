"""Billing B-4 exports. Every dataset is built by calling the same service function, with the same filters, as the screen."""
from __future__ import annotations

from datetime import date
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy.orm import Session

from app.core import config as config_mod
from app.core.export import Column, Dataset
from app.core.permissions import CurrentUser
from app.models.foundation import Branch
from app.services import billing_service, collections_service, dashboard_service, dayclose_service, expense_service, receivable_service
from app.services.collections_service import _err

M = True
# report -> (permission key, minimum level)
PERMISSIONS = {
    "invoices": ("billing.view", "view"), "payments": ("billing.view", "view"), "refunds": ("billing.view", "view"), "receivables": ("billing.view", "view"),
    "collections_by_mode": ("billing.view", "view"), "payables": ("billing.expenses", "view"), "expenses": ("billing.expenses", "view"), "day_close": ("billing.reconcile", "view"),
}
REPORTS = tuple(PERMISSIONS)


def _all_pages(fn, db, ctx, **filters) -> list[dict]:
    rows: list[dict] = []
    page = 1
    while True:
        data = fn(db, ctx, page=page, page_size=25, **filters)
        rows += data["items"]
        if len(rows) >= data["total"] or not data["items"]:
            return rows
        page += 1


def _period(date_from: date | None, date_to: date | None) -> str:
    if date_from and date_to:
        return f"{date_from.isoformat()} to {date_to.isoformat()}"
    if date_from:
        return f"from {date_from.isoformat()}"
    if date_to:
        return f"up to {date_to.isoformat()}"
    return "all dates"


def build(db: Session, ctx: CurrentUser, report: str, params: dict) -> Dataset:
    if report not in PERMISSIONS:
        raise _err(status.HTTP_404_NOT_FOUND, "REPORT_NOT_FOUND", "That report does not exist.")
    key, level = PERMISSIONS[report]
    if not ctx.has_permission(key, level):
        raise _err(status.HTTP_403_FORBIDDEN, "PERMISSION_DENIED", f"Missing permission {key} ({level})")
    branch = db.get(Branch, ctx.branch_id)
    now = config_mod.utc_now().astimezone(ZoneInfo(ctx.branch_timezone))
    d_from, d_to = params.get("date_from"), params.get("date_to")
    base = {"business": branch.name if branch else "Centre", "generated": now.strftime("%Y-%m-%d %H:%M")}
    fn = globals()[f"_{report}"]
    columns, rows, name, period = fn(db, ctx, params, d_from, d_to)
    return Dataset(report=name, period=period, columns=columns, rows=rows, **base)


def _invoices(db, ctx, p, d_from, d_to):
    rows = _all_pages(billing_service.list_invoices, db, ctx, q=p.get("q"), status_filter=p.get("status"), patient_id=p.get("patient_id"), date_from=d_from, date_to=d_to)
    cols = [Column("code", "Invoice"), Column("status", "Status"), Column("invoice_date", "Invoice date"), Column("due_date", "Due date"), Column("patient_code", "Patient code"),
            Column("patient_name", "Patient"), Column("total_paise", "Total", M), Column("paid_paise", "Paid", M), Column("credit_paise", "Credit notes", M),
            Column("balance_paise", "Balance", M), Column("payment_status", "Payment status")]
    return cols, rows, "Invoices", _period(d_from, d_to)


def _payments(db, ctx, p, d_from, d_to):
    rows = _all_pages(collections_service.list_payments, db, ctx, q=p.get("q"), status_filter=p.get("status"), method=p.get("method"), patient_id=p.get("patient_id"), kind=p.get("kind"), date_from=d_from, date_to=d_to)
    for r in rows:
        r["patient_code"], r["patient_name"] = (r["patient"] or {}).get("code"), (r["patient"] or {}).get("full_name")
    cols = [Column("receipt_number", "Receipt"), Column("kind", "Type"), Column("status", "Status"), Column("business_date", "Business date"), Column("patient_code", "Patient code"),
            Column("patient_name", "Patient"), Column("method_value", "Mode"), Column("reference", "Reference"), Column("amount_paise", "Amount", M), Column("unallocated_paise", "Not applied", M)]
    return cols, rows, "Payments", _period(d_from, d_to)


def _refunds(db, ctx, p, d_from, d_to):
    rows = _all_pages(collections_service.list_refunds, db, ctx, status_filter=p.get("status"), patient_id=p.get("patient_id"))
    for r in rows:
        r["patient_code"], r["patient_name"] = r["patient"]["code"], r["patient"]["full_name"]
    cols = [Column("code", "Request"), Column("status", "Status"), Column("patient_code", "Patient code"), Column("patient_name", "Patient"), Column("source_code", "Against"),
            Column("amount_paise", "Amount", M), Column("method_value", "Mode"), Column("reason", "Reason"), Column("requested_by", "Requested by"), Column("requested_at", "Requested at"),
            Column("decided_by", "Decided by"), Column("processed_at", "Paid out at"), Column("refund_code", "Refund")]
    return cols, rows, "Refunds", "all dates"


def _receivables(db, ctx, p, d_from, d_to):
    data = receivable_service.receivables(db, ctx, bucket=p.get("bucket"), department_id=p.get("department_id"), corporate_account_id=p.get("corporate_account_id"), q=p.get("q"), billed_to=p.get("billed_to"))
    cols = [Column("invoice_code", "Invoice"), Column("patient_code", "Patient code"), Column("patient_name", "Patient"), Column("corporate_name", "Corporate account"), Column("invoice_date", "Invoice date"),
            Column("due_date", "Due date"), Column("days_past_due", "Days past due"), Column("bucket", "Ageing bucket"), Column("total_paise", "Total", M), Column("paid_paise", "Paid", M),
            Column("credit_paise", "Credit notes", M), Column("waived_paise", "Waived", M), Column("balance_paise", "Balance", M)]
    return cols, data["rows"], "Receivables ageing", f"as of {data['as_of']}"


def _payables(db, ctx, p, d_from, d_to):
    data = expense_service.payables(db, ctx, category_id=p.get("category_id"), q=p.get("q"), status_filter=p.get("status"), date_from=d_from, date_to=d_to, bucket=p.get("bucket"))
    cols = _expense_cols() + [Column("days_past_due", "Days past due"), Column("bucket", "Ageing bucket")]
    return cols, data["rows"], "Payables", f"as of {data['as_of']}"


def _expense_cols():
    return [Column("code", "Expense"), Column("expense_date", "Date"), Column("category", "Category"), Column("payee_name", "Vendor or payee"), Column("description", "Description"),
            Column("bill_reference", "Bill number"), Column("due_date", "Due date"), Column("display_status", "Status"), Column("total_paise", "Total", M), Column("paid_paise", "Paid", M),
            Column("outstanding_paise", "Outstanding", M)]


def _expenses(db, ctx, p, d_from, d_to):
    data = expense_service.list_expenses(db, ctx, status_filter=p.get("status"), category_id=p.get("category_id"), q=p.get("q"), date_from=d_from, date_to=d_to, everything=True)
    return _expense_cols(), data["items"], "Expenses", _period(d_from, d_to)


def _day_close(db, ctx, p, d_from, d_to):
    data = dayclose_service.history(db, ctx, date_from=d_from, date_to=d_to, status_filter=p.get("status"))
    cols = [Column("business_date", "Business date"), Column("status", "Status"), Column("opening_cash_paise", "Opening cash", M), Column("expected_cash_paise", "Expected cash", M),
            Column("counted_cash_paise", "Counted cash", M), Column("difference_paise", "Cash difference", M), Column("total_expected_paise", "Total expected", M),
            Column("total_counted_paise", "Total counted", M), Column("total_difference_paise", "Total difference", M), Column("reason", "Reason"), Column("closed_by", "Closed by"), Column("closed_at", "Closed at")]
    return cols, data["items"], "Day close history", _period(d_from, d_to)


def _collections_by_mode(db, ctx, p, d_from, d_to):
    key = p.get("range") or "month"
    start, end = dashboard_service.resolve_range(ctx, key, d_from, d_to)
    rows = [{"mode": m, "paise": v} for m, v in dashboard_service.collections_by_mode(db, ctx, start, end)]
    return [Column("mode", "Payment mode"), Column("paise", "Collected", M)], rows, "Collections by payment mode", _period(start, end)
