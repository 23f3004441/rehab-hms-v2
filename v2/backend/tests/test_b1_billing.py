"""Comprehensive Billing module tests: interface, registration fee, invoices, payments, advances, refunds, waivers, day close, receipts."""
from __future__ import annotations

import inspect
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import CurrentUser, RoleGrant
from app.db.codes import next_code
from app.models.billing import (
    CreditApplication,
    DayClose,
    Invoice,
    InvoiceLine,
    Payment,
    Refund,
)
from app.models.care_plan import DuesWaiver
from app.models.clinical import Episode
from app.models.foundation import AuditLog, Branch
from app.services.billing_interface import add_invoice_line, get_patient_dues
from tests.conftest import CSRF_HEADERS, api_login, create_branch, create_patient, create_staff


def _create_staff_session_user(client, *, username: str, full_name: str, role_name: str):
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
    chg = client.post(
        "/api/auth/change-password",
        json={"current_password": temp_pw, "new_password": "StrongPass!99"},
        headers=CSRF_HEADERS,
    )
    assert chg.status_code == 200
    return created.json()["staff"]


def _adult_patient_payload(phone: str, aadhaar: str, full_name: str = "Asha Nair") -> dict:
    return {
        "full_name": full_name,
        "date_of_birth": "1991-04-12",
        "sex": "female",
        "phone": phone,
        "address_line": "12 MG Road",
        "city": "Bengaluru",
        "id_type_value": "Aadhaar",
        "id_number": aadhaar,
    }


def test_billing_interface_signatures_tax_off_and_no_double_charge(db_session: Session) -> None:
    """Verify exact billing_interface signatures, tax off by default, draft accumulation, and no double charge."""
    sig_add = inspect.signature(add_invoice_line)
    params = list(sig_add.parameters.values())
    assert [p.name for p in params[:2]] == ["session", "ctx"]
    kw_names = [p.name for p in params[2:]]
    assert kw_names == [
        "patient_id",
        "episode_id",
        "source_type",
        "source_id",
        "description",
        "qty",
        "unit_price_paise",
        "tax_basis_points",
    ]
    assert sig_add.parameters["tax_basis_points"].default == 0

    sig_dues = inspect.signature(get_patient_dues)
    assert list(sig_dues.parameters.keys()) == ["session", "patient_id"]

    branch = create_branch(db_session)
    staff = create_staff(db_session)
    patient = create_patient(db_session, branch.id, staff.id)
    ep = Episode(code=next_code(db_session, "EP"), branch_id=branch.id, patient_id=patient.id, episode_no=1, title="Knee")
    db_session.add(ep)
    db_session.flush()

    ctx = CurrentUser(
        session_id=1,
        staff_id=staff.id,
        user_account_id=None,  # type: ignore[arg-type]
        username="clinician",
        full_name=staff.full_name,
        branch_id=branch.id,
        branch_name=branch.name,
        branch_timezone=branch.timezone,
        must_change_password=False,
        roles=(RoleGrant(role_id=1, role_name="Admin", is_system=True, permissions={}),),
        permissions={},
        menu=("Home",),
    )

    # Tax off by default (0 bps) -> tax_paise == 0
    l1 = add_invoice_line(
        db_session,
        ctx,
        patient_id=patient.id,
        episode_id=ep.id,
        source_type="session",
        source_id=101,
        description="Physio Session 1",
        qty=2,
        unit_price_paise=50000,
    )
    assert l1.tax_basis_points == 0
    assert l1.tax_paise == 0
    assert l1.line_total_paise == 100000

    # Second line for same (patient, episode) lands on same draft invoice; explicit 18% tax (1800 bps)
    l2 = add_invoice_line(
        db_session,
        ctx,
        patient_id=patient.id,
        episode_id=ep.id,
        source_type="pharmacy",
        source_id=202,
        description="Knee Brace",
        qty=1,
        unit_price_paise=10000,
        tax_basis_points=1800,
    )
    assert l2.invoice_id == l1.invoice_id
    assert l2.tax_paise == 1800
    assert l2.line_total_paise == 11800

    # Draft invoice dues must be 0 until issued
    assert get_patient_dues(db_session, patient.id) == 0

    # Issuing the invoice makes dues visible via get_patient_dues
    inv = db_session.get(Invoice, l1.invoice_id)
    assert inv is not None
    inv.status = "issued"
    inv.issued_at = datetime.now(timezone.utc)
    db_session.flush()
    assert get_patient_dues(db_session, patient.id) == 111800

    # Duplicate source_type + source_id must fail with 409 DUPLICATE_CHARGE
    import pytest
    from app.core.errors import AppError

    with pytest.raises(AppError) as exc_info:
        add_invoice_line(
            db_session,
            ctx,
            patient_id=patient.id,
            episode_id=ep.id,
            source_type="session",
            source_id=101,
            description="Duplicate Session 1",
            qty=1,
            unit_price_paise=50000,
        )
    assert exc_info.value.code == "DUPLICATE_CHARGE"


def test_b1_registration_fee_line_and_no_double_bill(api_env) -> None:
    """Configuring registration fee automatically bills new patients once without double-billing."""
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    # 1. Configure active registration service item (tax off)
    srv = client.post(
        "/api/catalogues/services",
        json={
            "name": "Patient Registration Fee",
            "kind": "registration",
            "pricing": "one_time",
            "price_rupees": "250.00",
            "tax_enabled": False,
            "tax_basis_points": 1800,
        },
        headers=CSRF_HEADERS,
    )
    assert srv.status_code == 201, srv.text

    # 2. Register patient -> automatically creates draft invoice with registration fee line (tax off!)
    pt_res = client.post(
        "/api/patients",
        json=_adult_patient_payload("9876543210", "2345 6789 0123"),
        headers=CSRF_HEADERS,
    )
    assert pt_res.status_code == 201, pt_res.text
    pt_id = pt_res.json()["id"]

    summary = client.get(f"/api/billing/patients/{pt_id}/summary")
    assert summary.status_code == 200
    s_data = summary.json()
    assert s_data["registration_fee_billed"] is True
    assert s_data["dues_paise"] == 0  # still draft
    assert len(s_data["invoices"]) == 1
    inv_id = s_data["invoices"][0]["id"]
    assert s_data["invoices"][0]["status"] == "draft"
    assert s_data["invoices"][0]["total_paise"] == 25000

    inv_detail = client.get(f"/api/billing/invoices/{inv_id}").json()
    assert inv_detail["lines"][0]["source_type"] == "registration"
    assert inv_detail["lines"][0]["source_id"] == pt_id
    assert inv_detail["lines"][0]["tax_paise"] == 0

    # 3. Attempting to bill registration fee again returns 409 DUPLICATE_CHARGE
    dup_reg = client.post(f"/api/billing/patients/{pt_id}/registration-fee", headers=CSRF_HEADERS)
    assert dup_reg.status_code == 409
    assert dup_reg.json()["error"]["code"] == "DUPLICATE_CHARGE"

    # 4. Issue invoice -> dues become 25000
    issued = client.post(f"/api/billing/invoices/{inv_id}/issue", headers=CSRF_HEADERS)
    assert issued.status_code == 200
    assert issued.json()["status"] == "issued"
    assert issued.json()["balance_paise"] == 25000
    assert client.get(f"/api/billing/patients/{pt_id}/summary").json()["dues_paise"] == 25000


def test_b1_invoices_payments_modes_advances_and_service_rules(api_env) -> None:
    """Test invoice lifecycle, payment modes, Rule S1/S2, advance deposits, credit application, and reversals."""
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    # Reception collects billing
    _create_staff_session_user(client, username="rec_bill", full_name="Reception Billing", role_name="Reception")

    pt = client.post(
        "/api/patients",
        json=_adult_patient_payload("9876543220", "3456 7890 1234", full_name="Kiran Rao"),
        headers=CSRF_HEADERS,
    ).json()
    pt_id = pt["id"]

    # Create draft invoice with 2 lines (one untaxed, one with explicit 5% tax)
    inv_res = client.post(
        "/api/billing/invoices",
        json={
            "patient_id": pt_id,
            "issue_now": False,
            "lines": [
                {"description": "Physio Assessment", "qty": 1, "unit_price_rupees": "800.00"},
                {"description": "Theraband", "qty": 2, "unit_price_rupees": "100.00", "tax_basis_points": 500},
            ],
        },
        headers=CSRF_HEADERS,
    )
    assert inv_res.status_code == 201, inv_res.text
    inv1 = inv_res.json()
    assert inv1["total_paise"] == 101000  # 80000 + (20000 + 1000 tax)
    assert inv1["tax_total_paise"] == 1000
    assert inv1["status"] == "draft"

    # Remove second line while draft, add a fresh line, then issue
    line2_id = inv1["lines"][1]["id"]
    after_rem = client.delete(f"/api/billing/invoices/{inv1['id']}/lines/{line2_id}", headers=CSRF_HEADERS)
    assert after_rem.status_code == 200
    assert after_rem.json()["total_paise"] == 80000

    after_add = client.post(
        f"/api/billing/invoices/{inv1['id']}/lines",
        json={"description": "Hot Pack", "qty": 1, "unit_price_rupees": "200.00"},
        headers=CSRF_HEADERS,
    )
    assert after_add.status_code == 200
    assert after_add.json()["total_paise"] == 100000

    issued1 = client.post(f"/api/billing/invoices/{inv1['id']}/issue", headers=CSRF_HEADERS)
    assert issued1.status_code == 200
    assert issued1.json()["balance_paise"] == 100000

    # Rule S1: Payment exceeding dues (1200 > 1000) is blocked
    overpay = client.post(
        "/api/billing/payments",
        json={"patient_id": pt_id, "kind": "payment", "method_value": "Cash", "amount_rupees": "1200.00"},
        headers=CSRF_HEADERS,
    )
    assert overpay.status_code == 409
    assert overpay.json()["error"]["code"] == "PAYMENT_EXCEEDS_DUES"

    # Pay Rs. 400 in Cash (partial) -> auto allocates to inv1
    p1 = client.post(
        "/api/billing/payments",
        json={"patient_id": pt_id, "kind": "payment", "method_value": "Cash", "amount_rupees": "400.00"},
        headers=CSRF_HEADERS,
    )
    assert p1.status_code == 201, p1.text
    assert p1.json()["code"].startswith("RC-")
    assert p1.json()["unallocated_paise"] == 0
    assert client.get(f"/api/billing/invoices/{inv1['id']}").json()["balance_paise"] == 60000

    # Rule S2: Explicit allocation exceeding invoice balance (700 > 600) is blocked
    over_alloc = client.post(
        "/api/billing/payments",
        json={
            "patient_id": pt_id,
            "kind": "payment",
            "method_value": "UPI",
            "amount_rupees": "600.00",
            "allocations": [{"invoice_id": inv1["id"], "amount_rupees": "700.00"}],
        },
        headers=CSRF_HEADERS,
    )
    assert over_alloc.status_code == 409

    # Record Advance Deposit of Rs. 1000 via UPI
    adv = client.post(
        "/api/billing/payments",
        json={
            "patient_id": pt_id,
            "kind": "advance_deposit",
            "method_value": "UPI",
            "reference": "UPI-882211",
            "amount_rupees": "1000.00",
        },
        headers=CSRF_HEADERS,
    )
    assert adv.status_code == 201, adv.text
    assert adv.json()["unallocated_paise"] == 100000

    # Apply Rs. 600 from advance deposit to settle inv1
    applied = client.post(
        "/api/billing/advance/apply",
        json={"patient_id": pt_id, "invoice_id": inv1["id"], "amount_rupees": "600.00"},
        headers=CSRF_HEADERS,
    )
    assert applied.status_code == 200, applied.text
    assert applied.json()["invoice_balance_paise"] == 0
    assert applied.json()["advance_held_paise"] == 40000

    # Cannot reverse advance deposit after credit application
    rev_adv = client.post(
        f"/api/billing/payments/{adv.json()['id']}/reverse",
        json={"reason": "Attempt reverse"},
        headers=CSRF_HEADERS,
    )
    assert rev_adv.status_code == 409
    assert rev_adv.json()["error"]["code"] == "ADVANCE_ALREADY_APPLIED"

    # Cannot void settled invoice
    void_settled = client.post(
        f"/api/billing/invoices/{inv1['id']}/void",
        json={"reason": "Trying to void paid invoice"},
        headers=CSRF_HEADERS,
    )
    assert void_settled.status_code == 409
    assert void_settled.json()["error"]["code"] == "INVOICE_HAS_PAYMENTS"

    # Reverse Cash payment p1 -> invoice balance returns to 40000
    rev_p1 = client.post(
        f"/api/billing/payments/{p1.json()['id']}/reverse",
        json={"reason": "Entered wrong amount"},
        headers=CSRF_HEADERS,
    )
    assert rev_p1.status_code == 200
    assert rev_p1.json()["status"] == "reversed"
    assert client.get(f"/api/billing/invoices/{inv1['id']}").json()["balance_paise"] == 40000

    # Pay remaining 400 in Card
    p2 = client.post(
        "/api/billing/payments",
        json={"patient_id": pt_id, "kind": "payment", "method_value": "Card", "reference": "CARD-991", "amount_rupees": "400.00"},
        headers=CSRF_HEADERS,
    )
    assert p2.status_code == 201
    assert client.get(f"/api/billing/invoices/{inv1['id']}").json()["balance_paise"] == 0

    # Check printable payment receipt & invoice receipt
    rcpt = client.get(f"/api/billing/payments/{p2.json()['id']}/receipt")
    assert rcpt.status_code == 200
    r_data = rcpt.json()
    assert r_data["code"] == p2.json()["code"]
    assert r_data["method_value"] == "Card"
    assert r_data["amount_paise"] == 40000
    assert "qr_token" not in rcpt.text

    inv_rcpt = client.get(f"/api/billing/invoices/{inv1['id']}/receipt")
    assert inv_rcpt.status_code == 200
    assert len(inv_rcpt.json()["lines"]) == 2


def test_b1_refund_policy_approvals_waivers_and_day_close(api_env) -> None:
    """Test approval gates, refund_policy modes (none/partial/full), dues waiver, day close cash count, Rule S3, and reopen."""
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    # Create a Reception user and a patient + episode + issued invoice + advance deposit
    _create_staff_session_user(client, username="rec_ops", full_name="Reception Ops", role_name="Reception")

    pt = client.post(
        "/api/patients",
        json=_adult_patient_payload("9876543230", "4567 8901 2345", full_name="Vikram Seth"),
        headers=CSRF_HEADERS,
    ).json()
    pt_id = pt["id"]

    with Session(bind=engine) as sess:
        branch = sess.scalar(select(Branch).limit(1))
        assert branch is not None
        ep = Episode(code=next_code(sess, "EP"), branch_id=branch.id, patient_id=pt_id, episode_no=1, title="Back Pain")
        sess.add(ep)
        sess.commit()
        ep_id = ep.id

    inv = client.post(
        "/api/billing/invoices",
        json={
            "patient_id": pt_id,
            "episode_id": ep_id,
            "issue_now": True,
            "lines": [{"description": "Consultation", "qty": 1, "unit_price_rupees": "1000.00"}],
        },
        headers=CSRF_HEADERS,
    ).json()

    # Collect Rs. 500 Cash payment + Rs. 1000 UPI advance deposit + Rs. 200 Cash advance deposit
    client.post(
        "/api/billing/payments",
        json={"patient_id": pt_id, "kind": "payment", "method_value": "Cash", "amount_rupees": "500.00"},
        headers=CSRF_HEADERS,
    )
    adv_upi = client.post(
        "/api/billing/payments",
        json={"patient_id": pt_id, "kind": "advance_deposit", "method_value": "UPI", "amount_rupees": "1000.00"},
        headers=CSRF_HEADERS,
    ).json()
    client.post(
        "/api/billing/payments",
        json={"patient_id": pt_id, "kind": "advance_deposit", "method_value": "Cash", "amount_rupees": "200.00"},
        headers=CSRF_HEADERS,
    )

    # Reception CANNOT approve refunds or dues waivers
    denied_ref = client.post(
        "/api/billing/refunds",
        json={
            "patient_id": pt_id,
            "payment_id": adv_upi["id"],
            "method_value": "UPI",
            "amount_rupees": "200.00",
            "reason": "Patient requested",
        },
        headers=CSRF_HEADERS,
    )
    assert denied_ref.status_code == 403
    assert denied_ref.json()["error"]["code"] == "APPROVAL_REQUIRED"

    denied_waiver = client.post(
        "/api/billing/waivers",
        json={"episode_id": ep_id, "amount_rupees": "500.00", "reason": "Financial hardship"},
        headers=CSRF_HEADERS,
    )
    assert denied_waiver.status_code == 403
    assert denied_waiver.json()["error"]["code"] == "APPROVAL_REQUIRED"

    # Log in as Admin (has approvals)
    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
    assert api_login(client).status_code == 200

    # Set refund_policy = none -> refunds blocked
    assert client.put(
        "/api/settings/refund_policy",
        json={"value": {"mode": "none", "partial_percent": 0}},
        headers=CSRF_HEADERS,
    ).status_code == 200
    ref_none = client.post(
        "/api/billing/refunds",
        json={
            "patient_id": pt_id,
            "payment_id": adv_upi["id"],
            "method_value": "UPI",
            "amount_rupees": "100.00",
            "reason": "Cancelled plan",
        },
        headers=CSRF_HEADERS,
    )
    assert ref_none.status_code == 409
    assert ref_none.json()["error"]["code"] == "REFUNDS_DISABLED"

    # Set refund_policy = partial 50% -> max Rs. 500 on Rs. 1000 advance
    assert client.put(
        "/api/settings/refund_policy",
        json={"value": {"mode": "partial", "partial_percent": 50}},
        headers=CSRF_HEADERS,
    ).status_code == 200
    ref_over = client.post(
        "/api/billing/refunds",
        json={
            "patient_id": pt_id,
            "payment_id": adv_upi["id"],
            "method_value": "UPI",
            "amount_rupees": "600.00",
            "reason": "Too high",
        },
        headers=CSRF_HEADERS,
    )
    assert ref_over.status_code == 409
    assert ref_over.json()["error"]["code"] == "REFUND_EXCEEDS_POLICY"

    # Issue Rs. 400 Cash refund against adv_upi -> allowed (<= 500), reduces expected cash in drawer!
    ref_ok = client.post(
        "/api/billing/refunds",
        json={
            "patient_id": pt_id,
            "payment_id": adv_upi["id"],
            "method_value": "Cash",
            "amount_rupees": "400.00",
            "reason": "Partial refund per policy",
        },
        headers=CSRF_HEADERS,
    )
    assert ref_ok.status_code == 201, ref_ok.text
    rf_data = ref_ok.json()
    assert rf_data["code"].startswith("RF-")
    assert rf_data["policy_snapshot_json"]["mode"] == "partial"
    assert rf_data["policy_snapshot_json"]["max_allowed_paise"] == 50000

    # Refund receipt works
    rf_rcpt = client.get(f"/api/billing/refunds/{rf_data['id']}/receipt")
    assert rf_rcpt.status_code == 200
    assert rf_rcpt.json()["amount_paise"] == 40000

    # Dues waiver: remaining dues on inv = 50000; waiving 60000 fails, waiving 50000 succeeds
    wv_over = client.post(
        "/api/billing/waivers",
        json={"episode_id": ep_id, "amount_rupees": "600.00", "reason": "Exceeds balance"},
        headers=CSRF_HEADERS,
    )
    assert wv_over.status_code == 409
    assert wv_over.json()["error"]["code"] == "WAIVER_EXCEEDS_DUES"

    wv_ok = client.post(
        "/api/billing/waivers",
        json={"episode_id": ep_id, "amount_rupees": "500.00", "reason": "Director approved concession"},
        headers=CSRF_HEADERS,
    )
    assert wv_ok.status_code == 201, wv_ok.text
    assert client.get(f"/api/billing/patients/{pt_id}/summary").json()["net_dues_paise"] == 0

    # Day close preview: Cash collected = 500 + 200 = 700, Cash refunded = 400 -> expected_cash = 300 (30000 paise)
    dc_prev = client.get("/api/billing/day-close").json()
    assert dc_prev["status"] == "open"
    assert dc_prev["expected_cash_paise"] == 30000
    assert dc_prev["total_collected_paise"] == 170000
    assert dc_prev["total_refunded_paise"] == 40000

    # Variance without reason fails 422
    dc_bad = client.post(
        "/api/billing/day-close",
        json={"counted_cash_rupees": "250.00"},
        headers=CSRF_HEADERS,
    )
    assert dc_bad.status_code == 422

    # Close day with -50.00 variance and reason
    dc_close = client.post(
        "/api/billing/day-close",
        json={"counted_cash_rupees": "250.00", "variance_reason": "Shortage of Rs 50 noted in drawer"},
        headers=CSRF_HEADERS,
    )
    assert dc_close.status_code == 201, dc_close.text
    dc_id = dc_close.json()["id"]
    assert dc_close.json()["variance_paise"] == -5000
    assert dc_close.json()["variance_rupees"] == "-50.00"
    assert dc_close.json()["status"] == "closed"

    # Rule S3: Payment on closed date is blocked with 409 DAY_CLOSED
    blocked_pay = client.post(
        "/api/billing/payments",
        json={"patient_id": pt_id, "kind": "advance_deposit", "method_value": "Cash", "amount_rupees": "100.00"},
        headers=CSRF_HEADERS,
    )
    assert blocked_pay.status_code == 409
    assert blocked_pay.json()["error"]["code"] == "DAY_CLOSED"

    # Reception cannot reopen closed day
    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
    assert api_login(client, "rec_ops", "StrongPass!99").status_code == 200
    denied_reopen = client.post(
        f"/api/billing/day-close/{dc_id}/reopen",
        json={"reason": "Need to add missed cash receipt"},
        headers=CSRF_HEADERS,
    )
    assert denied_reopen.status_code == 403

    # Admin reopens closed day -> preserves previous figures in audit_log, allows new payment, then re-closes
    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
    assert api_login(client).status_code == 200

    reopened = client.post(
        f"/api/billing/day-close/{dc_id}/reopen",
        json={"reason": "Adding missed cash deposit found in envelope"},
        headers=CSRF_HEADERS,
    )
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "reopened"

    with Session(bind=engine) as sess:
        reopen_audit = sess.scalar(select(AuditLog).where(AuditLog.action == "day_close.reopen"))
        assert reopen_audit is not None
        assert reopen_audit.before_json["counted_cash_paise"] == 25000
        assert reopen_audit.before_json["variance_paise"] == -5000

    # Record the missed Rs. 50 Cash deposit -> expected cash is now 350.00
    missed = client.post(
        "/api/billing/payments",
        json={"patient_id": pt_id, "kind": "advance_deposit", "method_value": "Cash", "amount_rupees": "50.00"},
        headers=CSRF_HEADERS,
    )
    assert missed.status_code == 201

    reclosed = client.post(
        "/api/billing/day-close",
        json={"counted_cash_rupees": "350.00"},
        headers=CSRF_HEADERS,
    )
    assert reclosed.status_code == 201
    assert reclosed.json()["expected_cash_paise"] == 35000
    assert reclosed.json()["variance_paise"] == 0
    assert reclosed.json()["status"] == "closed"

    # Patient dues list endpoint
    dues_list = client.get("/api/billing/dues?dues_only=false")
    assert dues_list.status_code == 200
    assert any(row["patient_id"] == pt_id for row in dues_list.json()["items"])
