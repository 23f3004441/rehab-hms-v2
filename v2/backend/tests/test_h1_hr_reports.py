"""Comprehensive HR, Home KPI tiles, and Branch Reports tests."""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import RoleGrant
from app.models.foundation import AuditLog, Role, Staff, StaffRole
from tests.conftest import CSRF_HEADERS, api_login, create_branch, create_patient, create_staff


def _create_user_with_role(client, *, username: str, full_name: str, role_name: str):
    roles = client.get("/api/roles").json()
    role_id = next(r["id"] for r in roles if r["name"] == role_name)
    created = client.post(
        "/api/staff",
        json={"full_name": full_name, "username": username, "role_ids": [role_id]},
        headers=CSRF_HEADERS,
    )
    assert created.status_code == 201, created.text
    temp_pw = created.json()["temporary_password"]
    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
    assert api_login(client, username, temp_pw).status_code == 200
    assert (
        client.post(
            "/api/auth/change-password",
            json={"current_password": temp_pw, "new_password": "StrongPass!99"},
            headers=CSRF_HEADERS,
        ).status_code
        == 200
    )
    return created.json()["staff"]


def test_hr_self_service_attendance_and_leave_workflow(api_env):
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200
    doc = _create_user_with_role(client, username="dr_hr_1", full_name="Dr. HR Flow", role_name="Doctor")

    # 1. Self-service check-in & check-out
    ci = client.post("/api/hr/my/check-in", headers=CSRF_HEADERS)
    assert ci.status_code == 200, ci.text
    assert ci.json()["status"] == "present"
    assert ci.json()["check_in"] is not None

    # Duplicate check-in fails cleanly
    dup = client.post("/api/hr/my/check-in", headers=CSRF_HEADERS)
    assert dup.status_code == 409

    co = client.post("/api/hr/my/check-out", headers=CSRF_HEADERS)
    assert co.status_code == 200, co.text
    assert co.json()["check_out"] is not None

    hist = client.get("/api/hr/my/attendance")
    assert hist.status_code == 200
    assert len(hist.json()) == 1

    # 2. Doctor cannot access admin HR endpoints
    assert client.get("/api/hr/salary-structures").status_code == 403
    assert client.post("/api/hr/payroll-runs", json={"month": "2026-12"}, headers=CSRF_HEADERS).status_code == 403

    # 3. Doctor submits self-service leave request; short reason (<10 chars) rejected
    opts = client.get("/api/hr/my/leave-options")
    assert opts.status_code == 200
    leave_type = opts.json()[0]["value"]

    today = date.today()
    bad_lr = client.post(
        "/api/hr/my/leave-requests",
        json={
            "leave_type_value": leave_type,
            "from_date": (today + timedelta(days=5)).isoformat(),
            "to_date": (today + timedelta(days=6)).isoformat(),
            "reason": "short",
        },
        headers=CSRF_HEADERS,
    )
    assert bad_lr.status_code == 422

    lr1 = client.post(
        "/api/hr/my/leave-requests",
        json={
            "leave_type_value": leave_type,
            "from_date": (today + timedelta(days=5)).isoformat(),
            "to_date": (today + timedelta(days=6)).isoformat(),
            "reason": "Attending clinical rehabilitation seminar out of town.",
        },
        headers=CSRF_HEADERS,
    )
    assert lr1.status_code == 201, lr1.text
    lr1_id = lr1.json()["id"]
    assert lr1.json()["status"] == "requested"

    lr2 = client.post(
        "/api/hr/my/leave-requests",
        json={
            "leave_type_value": leave_type,
            "from_date": (today + timedelta(days=10)).isoformat(),
            "to_date": (today + timedelta(days=10)).isoformat(),
            "reason": "Personal family appointment scheduled for the full day.",
        },
        headers=CSRF_HEADERS,
    )
    assert lr2.status_code == 201
    lr2_id = lr2.json()["id"]

    # Cancel lr2 self-service
    cancel_self = client.post(
        f"/api/hr/my/leave-requests/{lr2_id}/cancel",
        json={"reason": "Plan changed and I will be available on clinic duty."},
        headers=CSRF_HEADERS,
    )
    assert cancel_self.status_code == 200
    assert cancel_self.json()["status"] == "cancelled"

    # Admin logs in -> approves lr1, rejects another leave, and checks attendance roster
    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
    assert api_login(client).status_code == 200

    roster = client.get("/api/hr/attendance").json()
    assert any(r["staff_id"] == doc["id"] and r["status"] == "present" for r in roster)

    app_lr = client.post(f"/api/hr/leave-requests/{lr1_id}/approve", headers=CSRF_HEADERS)
    assert app_lr.status_code == 200, app_lr.text
    assert app_lr.json()["leave"]["status"] == "approved"

    # Reject flow via another leave submitted by doc
    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
    api_login(client, "dr_hr_1", "StrongPass!99")
    lr3 = client.post(
        "/api/hr/my/leave-requests",
        json={
            "leave_type_value": leave_type,
            "from_date": (today + timedelta(days=15)).isoformat(),
            "to_date": (today + timedelta(days=15)).isoformat(),
            "reason": "Requesting single day off next month for family function.",
        },
        headers=CSRF_HEADERS,
    )
    assert lr3.status_code == 201
    lr3_id = lr3.json()["id"]

    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
    assert api_login(client).status_code == 200
    rej_lr = client.post(
        f"/api/hr/leave-requests/{lr3_id}/reject",
        json={"reason": "Insufficient clinician coverage on that requested afternoon."},
        headers=CSRF_HEADERS,
    )
    assert rej_lr.status_code == 200
    assert rej_lr.json()["status"] == "rejected"


def test_hr_salary_payroll_attendance_deductions_and_self_payslips(api_env):
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200
    st = _create_user_with_role(client, username="nurse_pay", full_name="Nurse Payroll", role_name="Doctor")

    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
    assert api_login(client).status_code == 200

    # Set monthly salary structure = Rs. 30,000.00 (3,000,000 paise)
    sal = client.post(
        "/api/hr/salary-structures",
        json={
            "staff_id": st["id"],
            "base_rupees": "30000.00",
            "valid_from": "2026-01-01",
        },
        headers=CSRF_HEADERS,
    )
    assert sal.status_code == 201, sal.text
    assert sal.json()["base_paise"] == 3_000_000

    # Mark 1 absent day and 1 half_day in November 2026 (30 days -> daily = Rs. 1,000.00)
    # Deduction = 1.0 + 0.5 = 1.5 days = Rs. 1,500.00 (150,000 paise)
    m1 = client.put(
        "/api/hr/attendance",
        json={"staff_id": st["id"], "attendance_date": "2026-11-03", "status": "absent"},
        headers=CSRF_HEADERS,
    )
    assert m1.status_code == 200
    m2 = client.put(
        "/api/hr/attendance",
        json={"staff_id": st["id"], "attendance_date": "2026-11-04", "status": "half_day"},
        headers=CSRF_HEADERS,
    )
    assert m2.status_code == 200

    # Generate November 2026 payroll run
    run = client.post("/api/hr/payroll-runs", json={"month": "2026-11"}, headers=CSRF_HEADERS)
    assert run.status_code == 201, run.text
    run_id = run.json()["id"]
    assert run.json()["status"] == "draft"
    slip = next(s for s in run.json()["payslips"] if s["staff_id"] == st["id"])
    assert slip["base_paise"] == 3_000_000
    assert slip["deductions_paise"] == 150_000
    assert slip["net_paise"] == 2_850_000

    # Add an allowance (+Rs. 500.00) while draft
    adj = client.post(
        f"/api/hr/payslips/{slip['id']}/lines",
        json={"kind": "allowance", "label": "Night shift allowance", "amount_rupees": "500.00"},
        headers=CSRF_HEADERS,
    )
    assert adj.status_code == 200, adj.text
    assert adj.json()["allowances_paise"] == 50_000
    assert adj.json()["net_paise"] == 2_900_000

    # Duplicate run for same month rejected
    dup_run = client.post("/api/hr/payroll-runs", json={"month": "2026-11"}, headers=CSRF_HEADERS)
    assert dup_run.status_code == 409

    # Staff cannot view draft payslip yet
    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
    api_login(client, "nurse_pay", "StrongPass!99")
    assert client.get("/api/hr/my/payslips").json() == []

    # Admin finalizes run -> tries editing finalized slip (blocked) -> marks paid
    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
    assert api_login(client).status_code == 200
    fin = client.post(f"/api/hr/payroll-runs/{run_id}/finalize", headers=CSRF_HEADERS)
    assert fin.status_code == 200, fin.text
    assert fin.json()["status"] == "final"

    locked_edit = client.post(
        f"/api/hr/payslips/{slip['id']}/lines",
        json={"kind": "allowance", "label": "Too late", "amount_rupees": "100.00"},
        headers=CSRF_HEADERS,
    )
    assert locked_edit.status_code == 409

    paid = client.post(f"/api/hr/payslips/{slip['id']}/pay", headers=CSRF_HEADERS)
    assert paid.status_code == 200
    assert paid.json()["status"] == "paid"

    # Staff sees finalized paid payslip
    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
    api_login(client, "nurse_pay", "StrongPass!99")
    my_slips = client.get("/api/hr/my/payslips")
    assert my_slips.status_code == 200
    assert len(my_slips.json()) == 1
    assert my_slips.json()[0]["net_rupees"] == "29000.00"
    assert my_slips.json()[0]["status"] == "paid"


def test_home_tiles_and_branch_reports(api_env):
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    # Home summary for Admin includes clinical, billing, pharmacy, lab, admin tiles
    home_admin = client.get("/api/home/summary")
    assert home_admin.status_code == 200, home_admin.text
    tile_ids = {t["id"] for t in home_admin.json()["tiles"]}
    assert {"appts_today", "billing_dues", "pharmacy_queue", "lab_orders", "hr_leave_approvals"}.issubset(tile_ids)

    # All 4 reports endpoints return valid scoped structures
    r_rev = client.get("/api/reports/revenue")
    assert r_rev.status_code == 200, r_rev.text
    assert "total_collected_rupees" in r_rev.json()

    r_ops = client.get("/api/reports/operations")
    assert r_ops.status_code == 200, r_ops.text
    assert "clinician_workload" in r_ops.json()

    r_ph = client.get("/api/reports/pharmacy")
    assert r_ph.status_code == 200, r_ph.text
    assert "total_stock_value_rupees" in r_ph.json()

    r_lh = client.get("/api/reports/lab-hr")
    assert r_lh.status_code == 200, r_lh.text
    assert "attendance_by_status" in r_lh.json()

    # Invalid range fails strictly
    bad_range = client.get("/api/reports/revenue?date_from=2026-12-10&date_to=2026-12-01")
    assert bad_range.status_code == 422

    # Pharmacist role gets restricted home tiles and 403 on Reports
    _create_user_with_role(client, username="pharm_home", full_name="Pharmacist Home", role_name="Pharmacist")
    home_pharm = client.get("/api/home/summary")
    assert home_pharm.status_code == 200
    pharm_tile_ids = {t["id"] for t in home_pharm.json()["tiles"]}
    assert "pharmacy_queue" in pharm_tile_ids
    assert "billing_dues" not in pharm_tile_ids
    assert client.get("/api/reports/revenue").status_code == 403
