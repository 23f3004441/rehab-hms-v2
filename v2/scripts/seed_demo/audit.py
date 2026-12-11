"""Consistency audit of the generated data. Recomputes everything from base tables and compares with the views."""
from __future__ import annotations

from sqlalchemy import text


def _scalar(conn, sql: str, **kw):
    return conn.execute(text(sql), kw).scalar() or 0


def run_audit(engine) -> tuple[list[tuple[str, bool, str]], dict]:
    results: list[tuple[str, bool, str]] = []
    counts: dict = {}

    def check(label: str, bad: int, detail: str = "") -> None:
        results.append((label, bad == 0, detail if bad else "ok"))

    with engine.connect() as c:
        # a. invoice balance recomputed from base tables
        bad = _scalar(c, """
            SELECT COUNT(*) FROM v_invoice_balance v WHERE v.balance_paise != (
              COALESCE((SELECT SUM(line_total_paise) FROM invoice_line WHERE invoice_id = v.invoice_id), 0)
              - COALESCE((SELECT SUM(pa.amount_paise) FROM payment_allocation pa JOIN payment p ON p.id = pa.payment_id WHERE pa.invoice_id = v.invoice_id AND p.status = 'valid'), 0)
              - COALESCE((SELECT SUM(ca.amount_paise) FROM credit_application ca JOIN payment p ON p.id = ca.payment_id WHERE ca.invoice_id = v.invoice_id AND p.status = 'valid'), 0)
              + COALESCE((SELECT SUM(r.amount_paise) FROM refund r WHERE r.invoice_id = v.invoice_id AND r.payment_id IS NULL), 0)
              - COALESCE((SELECT SUM(w.amount_paise) FROM invoice_waiver w WHERE w.invoice_id = v.invoice_id), 0)
              - COALESCE((SELECT SUM(cn.amount_paise) FROM credit_note cn WHERE cn.invoice_id = v.invoice_id AND cn.status = 'issued'), 0))""")
        check("a. invoice balance = total - payments - waived - credit notes", bad, f"{bad} invoices differ")
        # b. patient dues equal open non corporate invoice balances
        pb = _scalar(c, "SELECT SUM(dues_paise) FROM v_patient_balance")
        ob = _scalar(c, "SELECT SUM(v.balance_paise) FROM v_invoice_balance v JOIN invoice i ON i.id = v.invoice_id WHERE i.status = 'issued' AND i.corporate_account_id IS NULL")
        check("b. patient balances = open non corporate invoice balances", 0 if pb == ob else 1, f"{pb} vs {ob}")
        # c. no over allocation, every payment but advances fully allocated
        over = _scalar(c, "SELECT COUNT(*) FROM v_payment_unallocated WHERE unallocated_paise < 0")
        loose = _scalar(c, "SELECT COUNT(*) FROM v_payment_unallocated u JOIN payment p ON p.id = u.payment_id WHERE p.kind != 'advance_deposit' AND p.status = 'valid' AND u.unallocated_paise != 0")
        check("c. no payment over allocated, non advance payments fully allocated", over + loose, f"{over} over, {loose} loose")
        # d. package sessions
        bad = _scalar(c, "SELECT COUNT(*) FROM v_package_balance WHERE sessions_remaining != MAX(sessions_total - sessions_used, 0) OR sessions_used > sessions_total")
        check("d. package sold - used = remaining", bad, f"{bad} packages differ")
        # e. covered visits not billed as single sessions
        bad = _scalar(c, """SELECT COUNT(*) FROM package_session_use u JOIN invoice_line il ON il.source_type = 'session' AND il.source_id = u.appointment_id
                            JOIN invoice i ON i.id = il.invoice_id WHERE u.status = 'used' AND i.status != 'void'""")
        check("e. no package covered visit billed as a single session", bad, f"{bad} lines")
        # f. no negative balances anywhere
        neg = _scalar(c, "SELECT COUNT(*) FROM v_invoice_balance WHERE balance_paise < 0")
        neg += _scalar(c, "SELECT COUNT(*) FROM v_patient_balance WHERE dues_paise < 0 OR advance_held_paise < 0") if _has_col(c, "v_patient_balance", "advance_held_paise") else 0
        check("f. no negative balance", neg, f"{neg} rows")
        # g. every money write audited
        miss = _scalar(c, """SELECT COUNT(*) FROM payment p WHERE NOT EXISTS (SELECT 1 FROM audit_log a WHERE a.entity_id = p.id AND a.entity_type LIKE 'payment%')""")
        miss += _scalar(c, """SELECT COUNT(*) FROM invoice_waiver w WHERE NOT EXISTS (SELECT 1 FROM audit_log a WHERE a.entity_id = w.id AND a.entity_type LIKE '%waiver%')""")
        miss += _scalar(c, """SELECT COUNT(*) FROM refund r WHERE NOT EXISTS (SELECT 1 FROM audit_log a WHERE a.entity_type LIKE 'refund%' AND (a.entity_id = r.id OR a.entity_id = (SELECT id FROM refund_request q WHERE q.refund_id = r.id)))""")
        check("g. every payment, waiver and refund has an audit entry", miss, f"{miss} without audit")
        # h. corporate invoices not in any patient due
        bad = _scalar(c, """SELECT COUNT(*) FROM v_patient_balance b WHERE b.dues_paise != COALESCE((
                              SELECT SUM(v.balance_paise) FROM v_invoice_balance v JOIN invoice j ON j.id = v.invoice_id
                              WHERE j.patient_id = b.patient_id AND j.status = 'issued' AND j.corporate_account_id IS NULL), 0)""")
        corp_open = _scalar(c, "SELECT COUNT(*) FROM invoice WHERE corporate_account_id IS NOT NULL AND status = 'issued'")
        bad += 0 if corp_open > 0 else 1
        check("h. corporate invoices are not in patient dues", bad, f"{bad} problems (or no corporate invoices at all)")
        # j. expense balances recomputed from base rows, no overpayment, cancelled expenses carry no payments
        bad = _scalar(c, """SELECT COUNT(*) FROM v_expense_balance v JOIN expense e ON e.id = v.expense_id WHERE v.outstanding_paise != (e.amount_paise + e.tax_paise)
                            - COALESCE((SELECT SUM(ep.amount_paise) FROM expense_payment ep WHERE ep.expense_id = e.id AND ep.status = 'valid'), 0)""")
        bad += _scalar(c, "SELECT COUNT(*) FROM v_expense_balance WHERE outstanding_paise < 0")
        bad += _scalar(c, "SELECT COUNT(*) FROM expense e WHERE e.status = 'cancelled' AND EXISTS (SELECT 1 FROM expense_payment ep WHERE ep.expense_id = e.id AND ep.status = 'valid')")
        bad += _scalar(c, "SELECT COUNT(*) FROM expense e WHERE e.status != 'approved' AND EXISTS (SELECT 1 FROM expense_payment ep WHERE ep.expense_id = e.id)")
        check("j. expense balance = total - payments, none overpaid, only approved expenses paid", bad, f"{bad} problems")
        # k. approvals and audit trail for expenses and day closes
        miss = _scalar(c, "SELECT COUNT(*) FROM expense e WHERE e.status = 'approved' AND e.approved_by_staff_id IS NULL")
        miss += _scalar(c, "SELECT COUNT(*) FROM expense_payment p WHERE NOT EXISTS (SELECT 1 FROM audit_log a WHERE a.entity_type = 'expense_payment' AND a.entity_id = p.id)")
        miss += _scalar(c, "SELECT COUNT(*) FROM expense e WHERE e.status != 'draft' AND NOT EXISTS (SELECT 1 FROM audit_log a WHERE a.entity_type = 'expense' AND a.entity_id = e.id AND a.action IN ('expense.approved', 'expense.cancelled'))")
        miss += _scalar(c, "SELECT COUNT(*) FROM day_close d WHERE NOT EXISTS (SELECT 1 FROM audit_log a WHERE a.entity_type = 'day_close' AND a.entity_id = d.id)")
        check("k. every expense approval, expense payment and day close has an audit entry", miss, f"{miss} without audit")
        # l. day close arithmetic recomputed from base rows; no future or open-today close
        bad = _scalar(c, """SELECT COUNT(*) FROM day_close d WHERE d.expected_cash_paise != d.opening_cash_paise
              + COALESCE((SELECT SUM(p.amount_paise) FROM payment p WHERE p.business_date = d.business_date AND p.status = 'valid' AND lower(p.method_value) = 'cash'), 0)
              - COALESCE((SELECT SUM(r.amount_paise) FROM refund r WHERE date(r.refunded_at) = d.business_date AND lower(r.method_value) = 'cash'), 0)
              - COALESCE((SELECT SUM(ep.amount_paise) FROM expense_payment ep WHERE ep.business_date = d.business_date AND ep.status = 'valid' AND lower(ep.method_value) = 'cash'), 0)""")
        bad += _scalar(c, "SELECT COUNT(*) FROM day_close WHERE variance_paise != counted_cash_paise - expected_cash_paise")
        bad += _scalar(c, "SELECT COUNT(*) FROM day_close WHERE variance_paise != 0 AND (variance_reason IS NULL OR variance_reason = '') AND (snapshot_json IS NULL)")
        bad += _scalar(c, "SELECT COUNT(*) FROM day_close WHERE business_date >= date('now', 'localtime', '-0 day') AND status = 'closed'")
        check("l. day close cash = opening + cash in - cash refunds - cash expenses; today is not closed", bad, f"{bad} problems")
        # i. counts
        for label, sql in (
            ("patients", "SELECT COUNT(*) FROM patient"), ("invoices", "SELECT COUNT(*) FROM invoice"), ("payments", "SELECT COUNT(*) FROM payment"),
            ("refund requests", "SELECT COUNT(*) FROM refund_request"), ("refunds paid out", "SELECT COUNT(*) FROM refund"), ("waivers", "SELECT COUNT(*) FROM invoice_waiver"),
            ("packages sold", "SELECT COUNT(*) FROM package_purchase"), ("corporate accounts", "SELECT COUNT(*) FROM corporate_account"),
            ("consolidated invoices", "SELECT COUNT(*) FROM consolidated_invoice"), ("receivable follow-ups", "SELECT COUNT(*) FROM receivable_followup"),
        ):
            counts[label] = _scalar(c, sql)
        for st, n in c.execute(text("SELECT status, COUNT(*) FROM appointment GROUP BY status")):
            counts[f"appointments {st}"] = n
        for st, n in c.execute(text("SELECT CASE WHEN status = 'approved' THEN CASE WHEN outstanding = 0 THEN 'paid' WHEN paid > 0 THEN 'partly paid' ELSE 'approved, unpaid' END ELSE status END, COUNT(*) FROM "
                                    "(SELECT e.status, v.outstanding_paise outstanding, v.paid_paise paid FROM expense e JOIN v_expense_balance v ON v.expense_id = e.id) GROUP BY 1")):
            counts[f"expenses {st}"] = n
        counts["expense payments"] = _scalar(c, "SELECT COUNT(*) FROM expense_payment")
        counts["payables outstanding (paise)"] = _scalar(c, "SELECT SUM(v.outstanding_paise) FROM v_expense_balance v JOIN expense e ON e.id = v.expense_id WHERE e.status = 'approved'")
        counts["days closed"] = _scalar(c, "SELECT COUNT(*) FROM day_close WHERE status = 'closed'")
        counts["days closed with a difference"] = _scalar(c, "SELECT COUNT(*) FROM day_close WHERE variance_paise != 0")
        counts["appointments total"] = _scalar(c, "SELECT COUNT(*) FROM appointment")
        # k. DB-2B reference data and patient fields
        bad = _scalar(c, "SELECT COUNT(*) FROM patient WHERE priority NOT IN ('normal','high','urgent')")
        bad += _scalar(c, "SELECT COUNT(*) FROM patient WHERE email IS NOT NULL AND (email != lower(email) OR instr(email, '@') = 0)")
        check("p. patient priority and email values are valid", bad, f"{bad} patients differ")
        bad = _scalar(c, "SELECT COUNT(*) FROM inventory_item WHERE kind != 'equipment' AND (serial_number IS NOT NULL OR next_service_due IS NOT NULL OR equipment_status IS NOT NULL)")
        bad += _scalar(c, "SELECT COUNT(*) FROM inventory_item WHERE kind = 'equipment' AND equipment_status IS NULL")
        check("q. equipment fields only on equipment, every equipment item has a status", bad, f"{bad} items differ")
        bad = _scalar(c, "SELECT COUNT(*) FROM measure_reading WHERE (observation_status = 'recorded') != (value IS NOT NULL)")
        check("r. every reading value matches its observation status", bad, f"{bad} readings differ")
        bad = 1 if _scalar(c, "SELECT COUNT(*) FROM outcome_measure") < 12 else 0
        check("s. the 12 starter outcome measures exist", bad, "starter measures missing")
        counts["diagnostic centres"] = _scalar(c, "SELECT COUNT(*) FROM diagnostic_centre")
        counts["therapy templates"] = _scalar(c, "SELECT COUNT(*) FROM therapy_template")
        counts["equipment items"] = _scalar(c, "SELECT COUNT(*) FROM inventory_item WHERE kind = 'equipment'")
        counts["staff pay components"] = _scalar(c, "SELECT COUNT(*) FROM staff_pay_component WHERE is_active = 1")
        counts["patients with blood group"] = _scalar(c, "SELECT COUNT(*) FROM patient WHERE blood_group IS NOT NULL")
    return results, counts


def _has_col(conn, table: str, col: str) -> bool:
    return any(r[1] == col for r in conn.execute(text(f"PRAGMA table_info({table})")))


def _has_table(conn, table: str) -> bool:
    return conn.execute(text("SELECT 1 FROM sqlite_master WHERE name = :n"), {"n": table}).first() is not None
