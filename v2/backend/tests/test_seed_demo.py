"""SEED-1: the demo data generator builds a consistent small database and refuses unsafe targets."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

V2_DIR = Path(__file__).resolve().parents[2]
SCRIPT = V2_DIR / "scripts" / "seed_demo.py"


def run_seed(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-W", "ignore", str(SCRIPT), *args], capture_output=True, text=True, timeout=600, cwd=str(V2_DIR))


@pytest.fixture(scope="module")
def seeded(tmp_path_factory: pytest.TempPathFactory):
    db = tmp_path_factory.mktemp("seed1") / "demo.db"
    res = run_seed("--size", "small", "--db", str(db), "--no-readme")
    return db, res


def counts(output: str) -> dict[str, int]:
    block = output.split("COUNTS", 1)[1].split("ACTIVITY", 1)[0]
    return {k.strip(): int(v) for k, v in re.findall(r"^\s{2}([^:\n]+): (\d+)$", block, flags=re.M)}


def test_small_run_passes_every_audit_line(seeded) -> None:
    _db, res = seeded
    assert res.returncode == 0, res.stdout[-2000:] + res.stderr[-2000:]
    audit = res.stdout.split("AUDIT", 1)[1].split("COUNTS", 1)[0]
    assert audit.count("PASS") == 11 and "FAIL" not in audit


def test_small_run_counts_are_above_zero(seeded) -> None:
    _db, res = seeded
    c = counts(res.stdout)
    for key in ("patients", "invoices", "payments", "waivers", "packages sold", "corporate accounts", "consolidated invoices", "appointments total", "appointments completed", "receivable follow-ups"):
        assert c.get(key, 0) > 0, (key, c)
    assert c["refund requests"] > 0


def test_demo_logins_are_printed(seeded) -> None:
    _db, res = seeded
    assert "admin / " in res.stdout and "finance / " in res.stdout and "frontdesk1 / " in res.stdout and "doctor3 / " in res.stdout and "therapist4 / " in res.stdout


def test_second_run_refuses_a_database_with_patients(seeded) -> None:
    db, _res = seeded
    again = run_seed("--size", "small", "--db", str(db), "--no-readme")
    assert again.returncode == 2 and "already has patients" in again.stdout


def test_real_database_is_never_a_target() -> None:
    res = run_seed("--db", str(V2_DIR / "hospai_v2.db"), "--no-readme")
    assert res.returncode == 2 and "Refusing" in res.stdout


def q(db: Path, sql: str):
    import sqlite3

    con = sqlite3.connect(db)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def test_item1_users_and_roles(seeded) -> None:
    db, _ = seeded
    roles = dict(q(db, "SELECT r.name, COUNT(*) FROM staff_role sr JOIN role r ON r.id = sr.role_id GROUP BY r.name"))
    assert roles["Admin"] == 1 and roles["Finance Manager"] == 1 and roles["Reception"] == 2 and roles["Doctor"] == 3 and roles["Therapist"] == 4


def test_item2_services_have_prices_including_registration_fee(seeded) -> None:
    db, _ = seeded
    kinds = {r[0] for r in q(db, "SELECT kind FROM service_item WHERE is_active = 1")}
    assert {"registration", "consultation", "session", "home_visit_travel", "follow_up"} <= kinds
    assert q(db, "SELECT COUNT(*) FROM package")[0][0] >= 2


def test_item3_patients_use_fake_numbers_and_all_fee_outcomes_exist(seeded) -> None:
    db, _ = seeded
    assert q(db, "SELECT COUNT(*) FROM patient WHERE phone NOT LIKE '9000%'")[0][0] == 0
    assert q(db, "SELECT COUNT(*) FROM invoice_waiver WHERE reason_value = 'Staff concession' AND approved_by_staff_id IS NOT NULL")[0][0] > 0
    assert q(db, "SELECT COUNT(*) FROM invoice_line WHERE source_type = 'registration'")[0][0] > 0


def test_items4_and_5_appointments_cover_every_status_and_visits_complete(seeded) -> None:
    db, _ = seeded
    statuses = {r[0] for r in q(db, "SELECT DISTINCT status FROM appointment")}
    assert {"booked", "completed", "cancelled", "no_show"} <= statuses
    assert q(db, "SELECT COUNT(*) FROM episode")[0][0] > 0


def test_item6_billing_has_methods_discounts_waivers_refunds_advances(seeded) -> None:
    db, _ = seeded
    methods = {r[0] for r in q(db, "SELECT DISTINCT method_value FROM payment")}
    assert {"Cash", "UPI"} <= methods
    assert q(db, "SELECT COUNT(*) FROM invoice_line WHERE discount_paise > 0")[0][0] > 0
    assert q(db, "SELECT COUNT(*) FROM invoice_waiver")[0][0] > 0
    assert q(db, "SELECT COUNT(*) FROM payment WHERE kind = 'advance_deposit'")[0][0] > 0
    assert {"requested", "processed"} <= {r[0] for r in q(db, "SELECT DISTINCT status FROM refund_request")}


def test_item7_packages_sold_and_sessions_consumed(seeded) -> None:
    db, _ = seeded
    assert q(db, "SELECT COUNT(*) FROM package_purchase")[0][0] >= 2
    assert q(db, "SELECT COUNT(*) FROM package_session_use WHERE status = 'used'")[0][0] > 0


def test_item8_corporate_accounts_rates_patients_and_consolidated(seeded) -> None:
    db, _ = seeded
    assert q(db, "SELECT COUNT(*) FROM corporate_account")[0][0] == 2
    assert q(db, "SELECT COUNT(*) FROM corporate_rate")[0][0] >= 4
    assert q(db, "SELECT COUNT(*) FROM invoice WHERE corporate_account_id IS NOT NULL")[0][0] > 0
    assert q(db, "SELECT COUNT(*) FROM consolidated_invoice")[0][0] > 0


def test_item9_followups_with_promises(seeded) -> None:
    db, _ = seeded
    assert q(db, "SELECT COUNT(*) FROM receivable_followup WHERE status = 'promised' AND promised_on IS NOT NULL")[0][0] > 0


def test_item10_today_is_never_closed(seeded) -> None:
    db, _ = seeded
    assert q(db, "SELECT COUNT(*) FROM day_close WHERE business_date >= date('now', 'localtime')")[0][0] == 0


def test_b4_expenses_cover_every_state_and_payables_have_a_balance(seeded) -> None:
    db, _ = seeded
    states = {r[0] for r in q(db, "SELECT CASE WHEN e.status = 'approved' THEN CASE WHEN v.outstanding_paise = 0 THEN 'paid' WHEN v.paid_paise > 0 THEN 'partly' ELSE 'unpaid' END ELSE e.status END FROM expense e JOIN v_expense_balance v ON v.expense_id = e.id")}
    assert {"draft", "cancelled", "paid", "partly", "unpaid"} <= states
    assert q(db, "SELECT COALESCE(SUM(v.outstanding_paise), 0) FROM v_expense_balance v JOIN expense e ON e.id = v.expense_id WHERE e.status = 'approved'")[0][0] > 0


def test_b4_past_days_are_closed_once_with_one_small_difference_and_today_is_open(seeded) -> None:
    db, _ = seeded
    assert q(db, "SELECT COUNT(*) FROM day_close WHERE status = 'closed'")[0][0] >= 3
    assert q(db, "SELECT COUNT(*) FROM day_close WHERE variance_paise != 0")[0][0] == 1
    assert q(db, "SELECT COUNT(*) FROM day_close WHERE business_date >= date('now', 'localtime')")[0][0] == 0
