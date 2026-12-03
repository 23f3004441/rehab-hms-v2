"""Database-enforced rule tests (Section 4 DB rules + connection pragmas)."""
from __future__ import annotations

import secrets
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.db.codes import CODE_PREFIXES, next_code
from app.models.billing import (
    CreditApplication,
    DayClose,
    Invoice,
    InvoiceLine,
    Payment,
    PaymentAllocation,
    Refund,
)
from app.models.care_plan import CarePlan, CarePlanVersion, DuesWaiver, SessionRecord
from app.models.catalogues import InventoryItem, LabTest, Package, ServiceItem
from app.models.clinical import Appointment, Assessment, Episode
from app.models.foundation import AuditLog
from app.models.inpatient import Admission, Bed, BedAssignment, Ward
from app.models.patients import Patient
from app.models.pharmacy_lab import StockBatch
from app.models.staff_ops import SalaryStructure
from tests.conftest import create_branch, create_patient, create_staff


def _expect_integrity_error(session: Session, fn) -> None:
    """Execute `fn()` inside a SAVEPOINT and assert IntegrityError / OperationalError."""
    with pytest.raises((IntegrityError, OperationalError)):
        with session.begin_nested():
            fn()


def test_rule_foreign_keys_on_and_sqlite_pragmas(db_session: Session) -> None:
    """PRAGMA foreign_keys=ON, journal_mode=WAL, busy_timeout=5000 are active and FKs enforce RESTRICT."""
    assert db_session.execute(text("PRAGMA foreign_keys")).scalar_one() == 1
    assert db_session.execute(text("PRAGMA journal_mode")).scalar_one().lower() == "wal"
    assert db_session.execute(text("PRAGMA busy_timeout")).scalar_one() == 5000

    branch = create_branch(db_session)
    staff = create_staff(db_session)
    patient = create_patient(db_session, branch.id, staff.id)
    assert patient.id > 0

    _expect_integrity_error(
        db_session,
        lambda: create_patient(db_session, branch_id=99999999, staff_id=staff.id),
    )


def test_rule_unique_patient_id_per_id_type(db_session: Session) -> None:
    """Duplicate (id_type_value, id_number_norm) is rejected; different id_type_value or child NULL IDs allowed."""
    branch = create_branch(db_session)
    staff = create_staff(db_session)

    create_patient(db_session, branch.id, staff.id, id_type_value="Passport", id_number_norm="P1234567")
    # Different id_type_value with same normalized value is allowed
    create_patient(db_session, branch.id, staff.id, id_type_value="Other", id_number_norm="P1234567")
    # Two children with NULL id_number_norm and distinct dedupe_keys are allowed
    create_patient(
        db_session,
        branch.id,
        staff.id,
        id_type_value=None,
        id_number_norm=None,
        no_id_basis="child_with_guardian",
        dedupe_key="9876543210|child1|2018-01-01",
    )
    create_patient(
        db_session,
        branch.id,
        staff.id,
        id_type_value=None,
        id_number_norm=None,
        no_id_basis="child_with_guardian",
        dedupe_key="9876543210|child2|2019-01-01",
    )

    # Duplicate (Passport, P1234567) must fail
    _expect_integrity_error(
        db_session,
        lambda: create_patient(db_session, branch.id, staff.id, id_type_value="Passport", id_number_norm="P1234567"),
    )


def test_rule_unique_dedupe_key(db_session: Session) -> None:
    """Duplicate non-null dedupe_key is rejected while multiple NULL dedupe_keys are accepted."""
    branch = create_branch(db_session)
    staff = create_staff(db_session)

    create_patient(
        db_session,
        branch.id,
        staff.id,
        id_type_value=None,
        id_number_norm=None,
        no_id_basis="child_with_guardian",
        dedupe_key="9998887776|ananya|2020-02-02",
    )
    # Patients with real IDs and NULL dedupe_key can both exist
    create_patient(db_session, branch.id, staff.id, id_type_value="Passport", id_number_norm="P9990001", dedupe_key=None)
    create_patient(db_session, branch.id, staff.id, id_type_value="Passport", id_number_norm="P9990002", dedupe_key=None)

    _expect_integrity_error(
        db_session,
        lambda: create_patient(
            db_session,
            branch.id,
            staff.id,
            id_type_value=None,
            id_number_norm=None,
            no_id_basis="child_with_guardian",
            dedupe_key="9998887776|ananya|2020-02-02",
        ),
    )


def test_rule_aadhaar_12_digits(db_session: Session) -> None:
    """Aadhaar id_number_norm must be exactly 12 ASCII digits; non-Aadhaar IDs are unconstrained."""
    branch = create_branch(db_session)
    staff = create_staff(db_session)

    create_patient(db_session, branch.id, staff.id, id_type_value="Aadhaar", id_number_norm="123456789012")
    create_patient(db_session, branch.id, staff.id, id_type_value="Passport", id_number_norm="ABC123")

    for bad_aadhaar in ("12345678901", "1234567890123", "12345678901A", "1234 5678 90"):
        _expect_integrity_error(
            db_session,
            lambda val=bad_aadhaar: create_patient(
                db_session, branch.id, staff.id, id_type_value="Aadhaar", id_number_norm=val
            ),
        )


def test_rule_patient_identity_required(db_session: Session) -> None:
    """Patient must have either id_number_norm or (no_id_basis AND dedupe_key)."""
    branch = create_branch(db_session)
    staff = create_staff(db_session)

    def _insert_patient(*, no_id_basis: str | None, dedupe_key: str | None) -> None:
        p = Patient(
            code=next_code(db_session, CODE_PREFIXES["patient"]),
            full_name="Unknown Identity",
            date_of_birth=date(2019, 1, 1),
            sex="female",
            phone="9876543210",
            home_branch_id=branch.id,
            id_type_value=None,
            id_number=None,
            id_number_norm=None,
            no_id_basis=no_id_basis,
            dedupe_key=dedupe_key,
            qr_token=secrets.token_urlsafe(32),
            status="active",
            registered_by_staff_id=staff.id,
        )
        db_session.add(p)
        db_session.flush()

    _expect_integrity_error(db_session, lambda: _insert_patient(no_id_basis=None, dedupe_key=None))
    _expect_integrity_error(db_session, lambda: _insert_patient(no_id_basis="child_with_guardian", dedupe_key=None))
    _insert_patient(no_id_basis="child_with_guardian", dedupe_key="9876543210|unknown identity|2019-01-01")


def test_rule_audit_log_append_only(db_session: Session) -> None:
    """audit_log allows INSERT and blocks UPDATE and DELETE at the database trigger layer."""
    branch = create_branch(db_session)
    staff = create_staff(db_session)

    entry = AuditLog(
        staff_id=staff.id,
        branch_id=branch.id,
        action="patient.create",
        entity_type="patient",
        entity_id=1,
        after_json={"status": "active"},
    )
    db_session.add(entry)
    db_session.flush()
    assert entry.id > 0

    with pytest.raises(Exception, match="append-only"):
        with db_session.begin_nested():
            db_session.execute(
                text("UPDATE audit_log SET action = 'tampered' WHERE id = :id"),
                {"id": entry.id},
            )

    with pytest.raises(Exception, match="append-only"):
        with db_session.begin_nested():
            db_session.execute(
                text("DELETE FROM audit_log WHERE id = :id"),
                {"id": entry.id},
            )


def _setup_inpatient_pair(db_session: Session):
    now = datetime.now(timezone.utc)
    branch = create_branch(db_session)
    staff = create_staff(db_session)
    p1 = create_patient(db_session, branch.id, staff.id)
    p2 = create_patient(db_session, branch.id, staff.id)
    ep1 = Episode(code=next_code(db_session, "EP"), branch_id=branch.id, patient_id=p1.id, episode_no=1, title="Knee")
    ep2 = Episode(code=next_code(db_session, "EP"), branch_id=branch.id, patient_id=p2.id, episode_no=1, title="Back")
    ward = Ward(branch_id=branch.id, name="Rehab Ward", ward_type_value="General", is_active=True)
    db_session.add_all([ep1, ep2, ward])
    db_session.flush()

    bed1 = Bed(ward_id=ward.id, code="B-01", housekeeping_status="ready", is_active=True)
    bed2 = Bed(ward_id=ward.id, code="B-02", housekeeping_status="ready", is_active=True)
    adm1 = Admission(
        code=next_code(db_session, "ADM"),
        branch_id=branch.id,
        patient_id=p1.id,
        episode_id=ep1.id,
        ordered_by_staff_id=staff.id,
        admitted_at=now,
        admitted_by_staff_id=staff.id,
        status="active",
    )
    adm2 = Admission(
        code=next_code(db_session, "ADM"),
        branch_id=branch.id,
        patient_id=p2.id,
        episode_id=ep2.id,
        ordered_by_staff_id=staff.id,
        admitted_at=now,
        admitted_by_staff_id=staff.id,
        status="active",
    )
    db_session.add_all([bed1, bed2, adm1, adm2])
    db_session.flush()
    return staff, bed1, bed2, adm1, adm2, now


def test_rule_one_occupant_per_bed(db_session: Session) -> None:
    """Only one open bed_assignment (to_at IS NULL) is allowed per bed; closed then new open is accepted."""
    staff, bed1, _bed2, adm1, adm2, now = _setup_inpatient_pair(db_session)

    first = BedAssignment(admission_id=adm1.id, bed_id=bed1.id, from_at=now, by_staff_id=staff.id)
    db_session.add(first)
    db_session.flush()

    # Second open assignment on same bed must fail
    _expect_integrity_error(
        db_session,
        lambda: (
            db_session.add(BedAssignment(admission_id=adm2.id, bed_id=bed1.id, from_at=now, by_staff_id=staff.id)),
            db_session.flush(),
        ),
    )

    # Closing first assignment allows adm2 to take bed1
    first.to_at = now + timedelta(hours=1)
    db_session.flush()
    db_session.add(BedAssignment(admission_id=adm2.id, bed_id=bed1.id, from_at=now + timedelta(hours=2), by_staff_id=staff.id))
    db_session.flush()


def test_rule_one_open_bed_per_admission(db_session: Session) -> None:
    """Only one open bed_assignment (to_at IS NULL) is allowed per admission; transfer after closing works."""
    staff, bed1, bed2, adm1, _adm2, now = _setup_inpatient_pair(db_session)

    first = BedAssignment(admission_id=adm1.id, bed_id=bed1.id, from_at=now, by_staff_id=staff.id)
    db_session.add(first)
    db_session.flush()

    _expect_integrity_error(
        db_session,
        lambda: (
            db_session.add(BedAssignment(admission_id=adm1.id, bed_id=bed2.id, from_at=now, by_staff_id=staff.id)),
            db_session.flush(),
        ),
    )

    first.to_at = now + timedelta(hours=1)
    db_session.flush()
    db_session.add(BedAssignment(admission_id=adm1.id, bed_id=bed2.id, from_at=now + timedelta(hours=1), by_staff_id=staff.id))
    db_session.flush()


def test_rule_one_current_care_plan_version(db_session: Session) -> None:
    """Only one care_plan_version per care_plan may have is_current=True."""
    branch = create_branch(db_session)
    staff = create_staff(db_session)
    patient = create_patient(db_session, branch.id, staff.id)
    ep = Episode(code=next_code(db_session, "EP"), branch_id=branch.id, patient_id=patient.id, episode_no=1, title="Shoulder")
    db_session.add(ep)
    db_session.flush()

    cp = CarePlan(code=next_code(db_session, "CP"), episode_id=ep.id, status="draft")
    db_session.add(cp)
    db_session.flush()

    v1 = CarePlanVersion(
        care_plan_id=cp.id,
        version_no=1,
        is_current=True,
        care_setting="opd",
        sessions_total=10,
        sessions_per_week=3,
        expected_duration_weeks=4,
    )
    v0 = CarePlanVersion(
        care_plan_id=cp.id,
        version_no=2,
        is_current=False,
        care_setting="opd",
        sessions_total=12,
        sessions_per_week=3,
        expected_duration_weeks=4,
    )
    db_session.add_all([v1, v0])
    db_session.flush()

    _expect_integrity_error(
        db_session,
        lambda: (
            db_session.add(
                CarePlanVersion(
                    care_plan_id=cp.id,
                    version_no=3,
                    is_current=True,
                    care_setting="opd",
                    sessions_total=15,
                    sessions_per_week=3,
                    expected_duration_weeks=5,
                )
            ),
            db_session.flush(),
        ),
    )


def test_rule_one_signed_assessment_per_appointment(db_session: Session) -> None:
    """Multiple draft assessments are allowed per appointment, but at most one signed assessment."""
    now = datetime.now(timezone.utc)
    branch = create_branch(db_session)
    staff = create_staff(db_session)
    patient = create_patient(db_session, branch.id, staff.id)
    ep = Episode(code=next_code(db_session, "EP"), branch_id=branch.id, patient_id=patient.id, episode_no=1, title="Spine")
    db_session.add(ep)
    db_session.flush()

    appt = Appointment(
        code=next_code(db_session, "AP"),
        branch_id=branch.id,
        patient_id=patient.id,
        episode_id=ep.id,
        kind="assessment",
        staff_id=staff.id,
        starts_at=now,
        ends_at=now + timedelta(minutes=45),
        location="opd",
        status="in_progress",
    )
    db_session.add(appt)
    db_session.flush()

    d1 = Assessment(code=next_code(db_session, "AS"), episode_id=ep.id, appointment_id=appt.id, clinician_staff_id=staff.id, status="draft")
    d2 = Assessment(code=next_code(db_session, "AS"), episode_id=ep.id, appointment_id=appt.id, clinician_staff_id=staff.id, status="draft")
    s1 = Assessment(code=next_code(db_session, "AS"), episode_id=ep.id, appointment_id=appt.id, clinician_staff_id=staff.id, status="signed", signed_at=now, signed_by_staff_id=staff.id)
    db_session.add_all([d1, d2, s1])
    db_session.flush()

    _expect_integrity_error(
        db_session,
        lambda: (
            db_session.add(
                Assessment(
                    code=next_code(db_session, "AS"),
                    episode_id=ep.id,
                    appointment_id=appt.id,
                    clinician_staff_id=staff.id,
                    status="signed",
                    signed_at=now,
                    signed_by_staff_id=staff.id,
                )
            ),
            db_session.flush(),
        ),
    )


def test_rule_one_session_per_appointment(db_session: Session) -> None:
    """A single appointment can map to at most one session row."""
    now = datetime.now(timezone.utc)
    branch = create_branch(db_session)
    staff = create_staff(db_session)
    patient = create_patient(db_session, branch.id, staff.id)
    ep = Episode(code=next_code(db_session, "EP"), branch_id=branch.id, patient_id=patient.id, episode_no=1, title="Hip")
    db_session.add(ep)
    db_session.flush()

    ap1 = Appointment(
        code=next_code(db_session, "AP"),
        branch_id=branch.id,
        patient_id=patient.id,
        episode_id=ep.id,
        kind="session",
        staff_id=staff.id,
        starts_at=now,
        ends_at=now + timedelta(minutes=45),
        location="opd",
        status="completed",
    )
    ap2 = Appointment(
        code=next_code(db_session, "AP"),
        branch_id=branch.id,
        patient_id=patient.id,
        episode_id=ep.id,
        kind="session",
        staff_id=staff.id,
        starts_at=now + timedelta(days=1),
        ends_at=now + timedelta(days=1, minutes=45),
        location="opd",
        status="completed",
    )
    db_session.add_all([ap1, ap2])
    db_session.flush()

    db_session.add(SessionRecord(code=next_code(db_session, "SE"), appointment_id=ap1.id, episode_id=ep.id, session_no=1, therapist_staff_id=staff.id, status="draft"))
    db_session.add(SessionRecord(code=next_code(db_session, "SE"), appointment_id=ap2.id, episode_id=ep.id, session_no=2, therapist_staff_id=staff.id, status="draft"))
    db_session.flush()

    _expect_integrity_error(
        db_session,
        lambda: (
            db_session.add(SessionRecord(code=next_code(db_session, "SE"), appointment_id=ap1.id, episode_id=ep.id, session_no=3, therapist_staff_id=staff.id, status="draft")),
            db_session.flush(),
        ),
    )


def test_rule_no_double_charge_per_source(db_session: Session) -> None:
    """Duplicate non-null (source_type, source_id) in invoice_line is blocked; manual NULL source_ids allowed."""
    branch = create_branch(db_session)
    staff = create_staff(db_session)
    patient = create_patient(db_session, branch.id, staff.id)
    inv = Invoice(code=next_code(db_session, "INV"), branch_id=branch.id, patient_id=patient.id, kind="clinical", status="draft")
    db_session.add(inv)
    db_session.flush()

    db_session.add_all(
        [
            InvoiceLine(invoice_id=inv.id, source_type="session", source_id=42, description="Session 1", qty=1, unit_price_paise=80000, tax_basis_points=0, tax_paise=0, line_total_paise=80000),
            InvoiceLine(invoice_id=inv.id, source_type="lab", source_id=42, description="Lab Test 42", qty=1, unit_price_paise=50000, tax_basis_points=0, tax_paise=0, line_total_paise=50000),
            InvoiceLine(invoice_id=inv.id, source_type="manual", source_id=None, description="Manual 1", qty=1, unit_price_paise=10000, tax_basis_points=0, tax_paise=0, line_total_paise=10000),
            InvoiceLine(invoice_id=inv.id, source_type="manual", source_id=None, description="Manual 2", qty=1, unit_price_paise=20000, tax_basis_points=0, tax_paise=0, line_total_paise=20000),
        ]
    )
    db_session.flush()

    _expect_integrity_error(
        db_session,
        lambda: (
            db_session.add(
                InvoiceLine(
                    invoice_id=inv.id,
                    source_type="session",
                    source_id=42,
                    description="Double Charge",
                    qty=1,
                    unit_price_paise=80000,
                    tax_basis_points=0,
                    tax_paise=0,
                    line_total_paise=80000,
                )
            ),
            db_session.flush(),
        ),
    )


def test_rule_money_never_negative(db_session: Session) -> None:
    """Money columns ending in _paise reject negative values, allow zero, while signed variance allows negative."""
    branch = create_branch(db_session)
    staff = create_staff(db_session)

    # Zero accepted; signed negative variance accepted on day_close
    db_session.add(ServiceItem(code=next_code(db_session, "SRV"), branch_id=branch.id, name="Reg", kind="registration", pricing="one_time", price_paise=0, tax_enabled=False, tax_basis_points=0, is_active=True))
    db_session.add(DayClose(branch_id=branch.id, business_date=date(2026, 12, 1), expected_cash_paise=10000, counted_cash_paise=9500, variance_paise=-500, closed_by_staff_id=staff.id, status="closed"))
    db_session.flush()

    _expect_integrity_error(
        db_session,
        lambda: (
            db_session.add(ServiceItem(code=next_code(db_session, "SRV"), branch_id=branch.id, name="Bad", kind="other", pricing="flat", price_paise=-1, tax_enabled=False, tax_basis_points=0, is_active=True)),
            db_session.flush(),
        ),
    )
    _expect_integrity_error(
        db_session,
        lambda: (
            db_session.add(Package(code=next_code(db_session, "PKG"), branch_id=branch.id, name="BadPkg", sessions_count=5, price_paise=-100, valid_days=30, tax_enabled=False, tax_basis_points=0, is_active=True)),
            db_session.flush(),
        ),
    )
    _expect_integrity_error(
        db_session,
        lambda: (
            db_session.add(InventoryItem(code=next_code(db_session, "ITM"), branch_id=branch.id, name="Bandage", kind="supply", unit="roll", reorder_level=5, mrp_paise=-10, tax_enabled=False, tax_basis_points=0, requires_prescription=False, is_active=True)),
            db_session.flush(),
        ),
    )
    _expect_integrity_error(
        db_session,
        lambda: (
            db_session.add(LabTest(code=next_code(db_session, "TST"), branch_id=branch.id, name="CBC", price_paise=-50, tax_enabled=False, tax_basis_points=0, is_active=True)),
            db_session.flush(),
        ),
    )
    _expect_integrity_error(
        db_session,
        lambda: (
            db_session.add(SalaryStructure(staff_id=staff.id, base_paise=-1, valid_from=date(2026, 1, 1))),
            db_session.flush(),
        ),
    )


def test_rule_payment_allocation_refund_credit_above_zero(db_session: Session) -> None:
    """payment, payment_allocation, refund, and credit_application amounts must all be strictly > 0."""
    branch = create_branch(db_session)
    staff = create_staff(db_session)
    patient = create_patient(db_session, branch.id, staff.id)
    inv = Invoice(code=next_code(db_session, "INV"), branch_id=branch.id, patient_id=patient.id, kind="clinical", status="issued")
    db_session.add(inv)
    db_session.flush()

    pay = Payment(
        code=next_code(db_session, "RC"),
        branch_id=branch.id,
        patient_id=patient.id,
        business_date=date(2026, 12, 3),
        amount_paise=1000,
        method_value="Cash",
        kind="advance_deposit",
        status="valid",
        received_by_staff_id=staff.id,
    )
    db_session.add(pay)
    db_session.flush()

    db_session.add(PaymentAllocation(payment_id=pay.id, invoice_id=inv.id, amount_paise=100))
    db_session.add(CreditApplication(payment_id=pay.id, invoice_id=inv.id, amount_paise=100, by_staff_id=staff.id))
    db_session.add(Refund(code=next_code(db_session, "RF"), branch_id=branch.id, patient_id=patient.id, payment_id=pay.id, invoice_id=inv.id, amount_paise=100, reason="Excess", policy_snapshot_json={"mode": "full"}, approved_by_staff_id=staff.id, method_value="Cash"))
    db_session.flush()

    for bad_amt in (0, -50):
        _expect_integrity_error(
            db_session,
            lambda amt=bad_amt: (
                db_session.add(Payment(code=next_code(db_session, "RC"), branch_id=branch.id, patient_id=patient.id, business_date=date(2026, 12, 3), amount_paise=amt, method_value="Cash", kind="payment", status="valid", received_by_staff_id=staff.id)),
                db_session.flush(),
            ),
        )
        _expect_integrity_error(
            db_session,
            lambda amt=bad_amt: (
                db_session.add(PaymentAllocation(payment_id=pay.id, invoice_id=inv.id, amount_paise=amt)),
                db_session.flush(),
            ),
        )
        _expect_integrity_error(
            db_session,
            lambda amt=bad_amt: (
                db_session.add(CreditApplication(payment_id=pay.id, invoice_id=inv.id, amount_paise=amt, by_staff_id=staff.id)),
                db_session.flush(),
            ),
        )
        _expect_integrity_error(
            db_session,
            lambda amt=bad_amt: (
                db_session.add(Refund(code=next_code(db_session, "RF"), branch_id=branch.id, patient_id=patient.id, payment_id=pay.id, amount_paise=amt, reason="Zero/Neg", policy_snapshot_json={}, approved_by_staff_id=staff.id, method_value="Cash")),
                db_session.flush(),
            ),
        )


def test_rule_unique_episode_no_per_patient(db_session: Session) -> None:
    """Duplicate (patient_id, episode_no) is rejected; same episode_no on another patient is allowed."""
    branch = create_branch(db_session)
    staff = create_staff(db_session)
    p1 = create_patient(db_session, branch.id, staff.id)
    p2 = create_patient(db_session, branch.id, staff.id)

    db_session.add(Episode(code=next_code(db_session, "EP"), branch_id=branch.id, patient_id=p1.id, episode_no=1, title="Knee"))
    db_session.add(Episode(code=next_code(db_session, "EP"), branch_id=branch.id, patient_id=p2.id, episode_no=1, title="Ankle"))
    db_session.flush()

    _expect_integrity_error(
        db_session,
        lambda: (
            db_session.add(Episode(code=next_code(db_session, "EP"), branch_id=branch.id, patient_id=p1.id, episode_no=1, title="Duplicate")),
            db_session.flush(),
        ),
    )


def test_rule_unique_branch_business_date_day_close(db_session: Session) -> None:
    """At most one day_close row per (branch_id, business_date)."""
    b1 = create_branch(db_session, "Branch A")
    b2 = create_branch(db_session, "Branch B")
    staff = create_staff(db_session)
    d = date(2026, 12, 3)

    db_session.add(DayClose(branch_id=b1.id, business_date=d, expected_cash_paise=0, counted_cash_paise=0, variance_paise=0, closed_by_staff_id=staff.id, status="closed"))
    db_session.add(DayClose(branch_id=b2.id, business_date=d, expected_cash_paise=0, counted_cash_paise=0, variance_paise=0, closed_by_staff_id=staff.id, status="closed"))
    db_session.flush()

    _expect_integrity_error(
        db_session,
        lambda: (
            db_session.add(DayClose(branch_id=b1.id, business_date=d, expected_cash_paise=0, counted_cash_paise=0, variance_paise=0, closed_by_staff_id=staff.id, status="closed")),
            db_session.flush(),
        ),
    )


def test_rule_refund_has_approver(db_session: Session) -> None:
    """Refund requires a non-null approved_by_staff_id FK."""
    branch = create_branch(db_session)
    staff = create_staff(db_session)
    patient = create_patient(db_session, branch.id, staff.id)

    valid = Refund(
        code=next_code(db_session, "RF"),
        branch_id=branch.id,
        patient_id=patient.id,
        amount_paise=500,
        reason="Cancelled",
        policy_snapshot_json={"mode": "full"},
        approved_by_staff_id=staff.id,
        method_value="Cash",
    )
    db_session.add(valid)
    db_session.flush()

    _expect_integrity_error(
        db_session,
        lambda: (
            db_session.add(
                Refund(
                    code=next_code(db_session, "RF"),
                    branch_id=branch.id,
                    patient_id=patient.id,
                    amount_paise=500,
                    reason="No approver",
                    policy_snapshot_json={"mode": "full"},
                    approved_by_staff_id=None,  # type: ignore[arg-type]
                    method_value="Cash",
                )
            ),
            db_session.flush(),
        ),
    )


def test_rule_waiver_has_reason_and_approver(db_session: Session) -> None:
    """dues_waiver requires non-empty reason and non-null approved_by_staff_id."""
    branch = create_branch(db_session)
    staff = create_staff(db_session)
    patient = create_patient(db_session, branch.id, staff.id)
    ep = Episode(code=next_code(db_session, "EP"), branch_id=branch.id, patient_id=patient.id, episode_no=1, title="Back")
    db_session.add(ep)
    db_session.flush()

    db_session.add(DuesWaiver(episode_id=ep.id, amount_paise=25000, reason="Financial hardship approved", approved_by_staff_id=staff.id))
    db_session.flush()

    _expect_integrity_error(
        db_session,
        lambda: (
            db_session.add(DuesWaiver(episode_id=ep.id, amount_paise=100, reason="   ", approved_by_staff_id=staff.id)),
            db_session.flush(),
        ),
    )
    _expect_integrity_error(
        db_session,
        lambda: (
            db_session.add(DuesWaiver(episode_id=ep.id, amount_paise=100, reason="Valid reason", approved_by_staff_id=None)),  # type: ignore[arg-type]
            db_session.flush(),
        ),
    )


def test_rule_unique_qr_token(db_session: Session) -> None:
    """patient.qr_token must be unique and at least 32 characters."""
    branch = create_branch(db_session)
    staff = create_staff(db_session)
    tok = secrets.token_urlsafe(32)

    create_patient(db_session, branch.id, staff.id, qr_token=tok)

    _expect_integrity_error(
        db_session,
        lambda: create_patient(db_session, branch.id, staff.id, qr_token=tok),
    )
    _expect_integrity_error(
        db_session,
        lambda: create_patient(db_session, branch.id, staff.id, qr_token="too-short-token"),
    )


def test_rule_one_active_service_price_per_branch_kind_ward(db_session: Session) -> None:
    """At most one active service_item per (branch_id, kind, ward_type_value), including NULL ward_type_value."""
    b1 = create_branch(db_session, "Main")
    b2 = create_branch(db_session, "Second")

    # Active registration in b1 + inactive registration in b1 + active registration in b2 -> OK
    db_session.add_all(
        [
            ServiceItem(code=next_code(db_session, "SRV"), branch_id=b1.id, name="Reg Active", kind="registration", pricing="one_time", price_paise=50000, tax_enabled=False, tax_basis_points=0, is_active=True),
            ServiceItem(code=next_code(db_session, "SRV"), branch_id=b1.id, name="Reg Old", kind="registration", pricing="one_time", price_paise=30000, tax_enabled=False, tax_basis_points=0, is_active=False),
            ServiceItem(code=next_code(db_session, "SRV"), branch_id=b2.id, name="Reg B2", kind="registration", pricing="one_time", price_paise=50000, tax_enabled=False, tax_basis_points=0, is_active=True),
            ServiceItem(code=next_code(db_session, "SRV"), branch_id=b1.id, name="Bed Gen", kind="bed_day", pricing="per_day", ward_type_value="General", price_paise=150000, tax_enabled=False, tax_basis_points=0, is_active=True),
            ServiceItem(code=next_code(db_session, "SRV"), branch_id=b1.id, name="Bed Pvt", kind="bed_day", pricing="per_day", ward_type_value="Private", price_paise=400000, tax_enabled=False, tax_basis_points=0, is_active=True),
        ]
    )
    db_session.flush()

    # Second active registration (NULL ward_type) in b1 rejected
    _expect_integrity_error(
        db_session,
        lambda: (
            db_session.add(ServiceItem(code=next_code(db_session, "SRV"), branch_id=b1.id, name="Reg Dup", kind="registration", pricing="one_time", price_paise=60000, tax_enabled=False, tax_basis_points=0, is_active=True)),
            db_session.flush(),
        ),
    )

    # Second active bed_day + General in b1 rejected
    _expect_integrity_error(
        db_session,
        lambda: (
            db_session.add(ServiceItem(code=next_code(db_session, "SRV"), branch_id=b1.id, name="Bed Gen Dup", kind="bed_day", pricing="per_day", ward_type_value="General", price_paise=160000, tax_enabled=False, tax_basis_points=0, is_active=True)),
            db_session.flush(),
        ),
    )
