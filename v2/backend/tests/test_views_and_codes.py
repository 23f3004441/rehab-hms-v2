"""Tests for transactional code generation and all 7 canonical SQL views."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.codes import CODE_PREFIXES, next_code
from app.models.billing import CreditApplication, Invoice, InvoiceLine, Payment, PaymentAllocation, Refund
from app.models.care_plan import CarePlan, CarePlanVersion, SessionRecord
from app.models.catalogues import InventoryItem
from app.models.clinical import Appointment, Episode, Goal
from app.models.inpatient import Admission, Bed, BedAssignment, Ward
from app.models.pharmacy_lab import StockBatch, StockMovement
from tests.conftest import create_branch, create_patient, create_staff


def test_next_code_never_repeats_sequentially(db_session: Session) -> None:
    """Two sequential next_code calls return monotonically increasing distinct codes."""
    first = next_code(db_session, CODE_PREFIXES["patient"])
    second = next_code(db_session, CODE_PREFIXES["patient"])
    third = next_code(db_session, CODE_PREFIXES["episode"])

    assert first != second
    first_num = int(first.split("-")[1])
    second_num = int(second.split("-")[1])
    assert second_num == first_num + 1
    assert first.startswith("PT-")
    assert third.startswith("EP-")


def test_views_invoice_patient_and_payment_balances(db_session: Session) -> None:
    """Verify v_invoice_balance, v_patient_balance, and v_payment_unallocated on hand-built data."""
    branch = create_branch(db_session)
    staff = create_staff(db_session)
    patient = create_patient(db_session, branch.id, staff.id)

    # Invoice 1 (issued): lines = 10000 + 5000 = 15000 paise
    inv1 = Invoice(code=next_code(db_session, "INV"), branch_id=branch.id, patient_id=patient.id, kind="clinical", status="issued")
    # Invoice 2 (draft): line = 8000 paise (draft dues must NOT appear in v_patient_balance.dues_paise)
    inv2 = Invoice(code=next_code(db_session, "INV"), branch_id=branch.id, patient_id=patient.id, kind="clinical", status="draft")
    db_session.add_all([inv1, inv2])
    db_session.flush()

    db_session.add_all(
        [
            InvoiceLine(invoice_id=inv1.id, source_type="manual", description="Line A", qty=1, unit_price_paise=10000, tax_basis_points=0, tax_paise=0, line_total_paise=10000),
            InvoiceLine(invoice_id=inv1.id, source_type="manual", description="Line B", qty=1, unit_price_paise=5000, tax_basis_points=0, tax_paise=0, line_total_paise=5000),
            InvoiceLine(invoice_id=inv2.id, source_type="manual", description="Draft Line", qty=1, unit_price_paise=8000, tax_basis_points=0, tax_paise=0, line_total_paise=8000),
        ]
    )

    # Direct payment 10000 -> 6000 allocated to inv1 (4000 unallocated)
    p_direct = Payment(
        code=next_code(db_session, "RC"),
        branch_id=branch.id,
        patient_id=patient.id,
        business_date=date(2026, 12, 3),
        amount_paise=10000,
        method_value="Cash",
        kind="payment",
        status="valid",
        received_by_staff_id=staff.id,
    )
    # Advance deposit 20000 -> 3000 credit applied to inv1, 2000 refunded -> 15000 advance held & unallocated
    p_adv = Payment(
        code=next_code(db_session, "RC"),
        branch_id=branch.id,
        patient_id=patient.id,
        business_date=date(2026, 12, 3),
        amount_paise=20000,
        method_value="UPI",
        kind="advance_deposit",
        status="valid",
        received_by_staff_id=staff.id,
    )
    db_session.add_all([p_direct, p_adv])
    db_session.flush()

    db_session.add(PaymentAllocation(payment_id=p_direct.id, invoice_id=inv1.id, amount_paise=6000))
    db_session.add(CreditApplication(payment_id=p_adv.id, invoice_id=inv1.id, amount_paise=3000, by_staff_id=staff.id))
    db_session.add(
        Refund(
            code=next_code(db_session, "RF"),
            branch_id=branch.id,
            patient_id=patient.id,
            payment_id=p_adv.id,
            amount_paise=2000,
            reason="Partial advance refund",
            policy_snapshot_json={"mode": "full"},
            approved_by_staff_id=staff.id,
            method_value="UPI",
        )
    )
    db_session.flush()

    row_inv1 = db_session.execute(
        text("SELECT total_paise, paid_paise, balance_paise FROM v_invoice_balance WHERE invoice_id = :id"),
        {"id": inv1.id},
    ).one()
    assert tuple(row_inv1) == (15000, 9000, 6000)

    row_pat = db_session.execute(
        text("SELECT dues_paise, advance_held_paise FROM v_patient_balance WHERE patient_id = :id"),
        {"id": patient.id},
    ).one()
    assert tuple(row_pat) == (6000, 15000)

    unalloc_direct = db_session.execute(
        text("SELECT unallocated_paise FROM v_payment_unallocated WHERE payment_id = :id"),
        {"id": p_direct.id},
    ).scalar_one()
    unalloc_adv = db_session.execute(
        text("SELECT unallocated_paise FROM v_payment_unallocated WHERE payment_id = :id"),
        {"id": p_adv.id},
    ).scalar_one()
    assert unalloc_direct == 4000
    assert unalloc_adv == 15000


def test_view_stock_on_hand(db_session: Session) -> None:
    """v_stock_on_hand aggregates stock movements per item and batch."""
    branch = create_branch(db_session)
    staff = create_staff(db_session)
    item = InventoryItem(
        code=next_code(db_session, "ITM"),
        branch_id=branch.id,
        name="Diclofenac Gel",
        kind="medicine",
        unit="tube",
        reorder_level=5,
        mrp_paise=12000,
        tax_enabled=False,
        tax_basis_points=0,
        requires_prescription=False,
        is_active=True,
    )
    db_session.add(item)
    db_session.flush()

    b1 = StockBatch(item_id=item.id, batch_no="BATCH-1", cost_paise=8000)
    b2 = StockBatch(item_id=item.id, batch_no="BATCH-2", cost_paise=8500)
    db_session.add_all([b1, b2])
    db_session.flush()

    db_session.add_all(
        [
            StockMovement(item_id=item.id, batch_id=b1.id, qty_delta=50, reason="receipt", by_staff_id=staff.id),
            StockMovement(item_id=item.id, batch_id=b1.id, qty_delta=-12, reason="dispense", by_staff_id=staff.id),
            StockMovement(item_id=item.id, batch_id=b1.id, qty_delta=2, reason="return", by_staff_id=staff.id),
            StockMovement(item_id=item.id, batch_id=b2.id, qty_delta=20, reason="receipt", by_staff_id=staff.id),
        ]
    )
    db_session.flush()

    rows = db_session.execute(
        text("SELECT batch_id, qty_on_hand FROM v_stock_on_hand WHERE item_id = :id ORDER BY batch_id"),
        {"id": item.id},
    ).all()
    assert rows == [(b1.id, 40), (b2.id, 20)]


def test_view_bed_state(db_session: Session) -> None:
    """v_bed_state reports occupancy, admission_id, and patient_id from open bed assignments."""
    now = datetime.now(timezone.utc)
    branch = create_branch(db_session)
    staff = create_staff(db_session)
    patient = create_patient(db_session, branch.id, staff.id)
    ep = Episode(code=next_code(db_session, "EP"), branch_id=branch.id, patient_id=patient.id, episode_no=1, title="Neuro")
    ward = Ward(branch_id=branch.id, name="W1", ward_type_value="General", is_active=True)
    db_session.add_all([ep, ward])
    db_session.flush()

    bed_occ = Bed(ward_id=ward.id, code="B1", housekeeping_status="ready", is_active=True)
    bed_free = Bed(ward_id=ward.id, code="B2", housekeeping_status="ready", is_active=True)
    adm = Admission(code=next_code(db_session, "ADM"), branch_id=branch.id, patient_id=patient.id, episode_id=ep.id, ordered_by_staff_id=staff.id, admitted_at=now, admitted_by_staff_id=staff.id, status="active")
    db_session.add_all([bed_occ, bed_free, adm])
    db_session.flush()

    db_session.add(BedAssignment(admission_id=adm.id, bed_id=bed_occ.id, from_at=now, by_staff_id=staff.id))
    db_session.flush()

    occ_row = db_session.execute(
        text("SELECT is_occupied, admission_id, patient_id FROM v_bed_state WHERE bed_id = :id"),
        {"id": bed_occ.id},
    ).one()
    free_row = db_session.execute(
        text("SELECT is_occupied, admission_id, patient_id FROM v_bed_state WHERE bed_id = :id"),
        {"id": bed_free.id},
    ).one()
    assert tuple(occ_row) == (1, adm.id, patient.id)
    assert tuple(free_row) == (0, None, None)


def test_views_plan_progress_and_goal_summary(db_session: Session) -> None:
    """v_plan_progress counts only signed sessions vs current version; v_goal_summary counts met goals."""
    now = datetime.now(timezone.utc)
    branch = create_branch(db_session)
    staff = create_staff(db_session)
    patient = create_patient(db_session, branch.id, staff.id)
    ep = Episode(code=next_code(db_session, "EP"), branch_id=branch.id, patient_id=patient.id, episode_no=1, title="Ortho")
    db_session.add(ep)
    db_session.flush()

    cp = CarePlan(code=next_code(db_session, "CP"), episode_id=ep.id, status="active")
    db_session.add(cp)
    db_session.flush()

    db_session.add_all(
        [
            CarePlanVersion(care_plan_id=cp.id, version_no=1, is_current=False, care_setting="opd", sessions_total=6, sessions_per_week=3, expected_duration_weeks=2),
            CarePlanVersion(care_plan_id=cp.id, version_no=2, is_current=True, care_setting="opd", sessions_total=10, sessions_per_week=3, expected_duration_weeks=4),
        ]
    )

    ap1 = Appointment(code=next_code(db_session, "AP"), branch_id=branch.id, patient_id=patient.id, episode_id=ep.id, kind="session", staff_id=staff.id, starts_at=now, ends_at=now + timedelta(minutes=45), location="opd", status="completed")
    ap2 = Appointment(code=next_code(db_session, "AP"), branch_id=branch.id, patient_id=patient.id, episode_id=ep.id, kind="session", staff_id=staff.id, starts_at=now + timedelta(days=1), ends_at=now + timedelta(days=1, minutes=45), location="opd", status="completed")
    ap3 = Appointment(code=next_code(db_session, "AP"), branch_id=branch.id, patient_id=patient.id, episode_id=ep.id, kind="session", staff_id=staff.id, starts_at=now + timedelta(days=2), ends_at=now + timedelta(days=2, minutes=45), location="opd", status="in_progress")
    db_session.add_all([ap1, ap2, ap3])
    db_session.flush()

    db_session.add_all(
        [
            SessionRecord(code=next_code(db_session, "SE"), appointment_id=ap1.id, care_plan_id=cp.id, episode_id=ep.id, session_no=1, therapist_staff_id=staff.id, status="signed", signed_at=now, signed_by_staff_id=staff.id),
            SessionRecord(code=next_code(db_session, "SE"), appointment_id=ap2.id, care_plan_id=cp.id, episode_id=ep.id, session_no=2, therapist_staff_id=staff.id, status="signed", signed_at=now, signed_by_staff_id=staff.id),
            SessionRecord(code=next_code(db_session, "SE"), appointment_id=ap3.id, care_plan_id=cp.id, episode_id=ep.id, session_no=3, therapist_staff_id=staff.id, status="draft"),
            Goal(episode_id=ep.id, text="Walk 500m", status="met"),
            Goal(episode_id=ep.id, text="Climb stairs", status="open"),
            Goal(episode_id=ep.id, text="Pain < 2", status="met"),
        ]
    )
    db_session.flush()

    plan_row = db_session.execute(
        text("SELECT sessions_total, sessions_done, sessions_remaining FROM v_plan_progress WHERE care_plan_id = :id"),
        {"id": cp.id},
    ).one()
    assert tuple(plan_row) == (10, 2, 8)

    goal_row = db_session.execute(
        text("SELECT goals_total, goals_met FROM v_goal_summary WHERE episode_id = :id"),
        {"id": ep.id},
    ).one()
    assert tuple(goal_row) == (3, 2)
