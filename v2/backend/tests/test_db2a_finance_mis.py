"""DB-2A finance and MIS schema tests: constraints, views, migration, bootstrap, settings, reschedule count."""
from __future__ import annotations

import importlib.util
import os
from collections.abc import Callable
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from alembic import command
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.core.settings_registry import SETTINGS_REGISTRY, get_default_settings, validate_setting_value
from app.db.codes import CODE_PREFIXES, next_code
from app.db.session import create_db_engine
from app.models.billing import (
    ConsolidatedInvoice,
    ConsolidatedInvoiceItem,
    CorporateAccount,
    CorporateRate,
    CreditNote,
    DayClose,
    Expense,
    ExpenseCategory,
    ExpensePayment,
    Invoice,
    InvoiceLine,
    PackagePurchase,
    PackageSessionUse,
    Payment,
    PaymentAllocation,
    ReceivableFollowup,
)
from app.models.catalogues import Package, ServiceItem, ServiceRate
from app.models.clinical import Appointment
from app.models.foundation import AuditLog, Department, Permission, RefItem, Role, RolePermission, Setting
from app.models.patients import Complaint, Enquiry, PatientFeedback
from bootstrap import (
    DEFAULT_ROLE_DEFINITIONS,
    PERMISSION_CATALOGUE,
    STARTER_DEPARTMENTS,
    STARTER_EXPENSE_CATEGORIES,
    run_bootstrap,
)
from tests.conftest import (
    CSRF_HEADERS,
    api_login,
    create_branch,
    create_patient,
    create_patient_api,
    create_staff,
    create_staff_with_role,
    freeze_utc,
    make_alembic_config,
    set_staff_working_hours,
)

IST = ZoneInfo("Asia/Kolkata")
TODAY = date(2026, 12, 10)


# --------------------------------------------------------------------------- helpers


class World:
    """Small hand-built dataset created inside each test."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.branch = create_branch(db)
        self.staff = create_staff(db)
        self.approver = create_staff(db, "Approver One")
        self.patient = create_patient(db, self.branch.id, self.staff.id)
        self.n = 0

    def code(self, key: str) -> str:
        return next_code(self.db, CODE_PREFIXES[key])

    def add(self, obj):
        self.db.add(obj)
        self.db.flush()
        return obj

    def rejects(self, make: Callable[[], object]) -> None:
        """The object built by `make` must be refused by the database."""
        with pytest.raises((IntegrityError, OperationalError)):
            with self.db.begin_nested():
                self.db.add(make())
                self.db.flush()

    def accepts(self, make: Callable[[], object]):
        with self.db.begin_nested():
            obj = make()
            self.db.add(obj)
            self.db.flush()
        return obj

    # factories
    def department(self, name: str = "Dept A") -> Department:
        return self.add(Department(code=self.code("department"), branch_id=self.branch.id, name=name))

    def invoice(self, status: str = "issued", corporate_id: int | None = None, patient_id: int | None = None) -> Invoice:
        return self.add(
            Invoice(
                code=self.code("invoice"),
                branch_id=self.branch.id,
                patient_id=patient_id or self.patient.id,
                kind="clinical",
                status=status,
                corporate_account_id=corporate_id,
            )
        )

    def line(self, invoice_id: int, total: int, **kw) -> InvoiceLine:
        return self.add(
            InvoiceLine(
                invoice_id=invoice_id,
                source_type="manual",
                description="Line",
                qty=kw.pop("qty", 1),
                unit_price_paise=kw.pop("unit_price_paise", total),
                tax_basis_points=0,
                tax_paise=0,
                line_total_paise=total,
                **kw,
            )
        )

    def payment(self, amount: int, status: str = "valid", **kw) -> Payment:
        kw.setdefault("patient_id", self.patient.id)
        kw.setdefault("kind", "payment")
        return self.add(
            Payment(
                code=self.code("payment"),
                branch_id=self.branch.id,
                business_date=TODAY,
                amount_paise=amount,
                method_value="Cash",
                status=status,
                received_by_staff_id=self.staff.id,
                **kw,
            )
        )

    def corporate(self, **kw) -> CorporateAccount:
        return self.add(
            CorporateAccount(code=self.code("corporate_account"), branch_id=self.branch.id, name=kw.pop("name", "Acme Ltd"), **kw)
        )

    def service(self) -> ServiceItem:
        return self.add(
            ServiceItem(
                code=self.code("service_item"),
                branch_id=self.branch.id,
                name="Physio session",
                kind="session",
                pricing="flat",
                price_paise=50000,
            )
        )

    def package(self, **kw) -> Package:
        return self.add(
            Package(
                code=self.code("package"),
                branch_id=self.branch.id,
                name=kw.pop("name", "10 sessions"),
                sessions_count=10,
                price_paise=400000,
                valid_days=90,
                **kw,
            )
        )

    def purchase(self, package_id: int, **kw) -> PackagePurchase:
        return self.add(self._purchase(package_id, **kw))

    def _purchase(self, package_id: int, **kw) -> PackagePurchase:
        base = dict(
            code=self.code("package_purchase"),
            branch_id=self.branch.id,
            patient_id=self.patient.id,
            package_id=package_id,
            purchased_on=TODAY,
            valid_from=TODAY,
            valid_to=TODAY + timedelta(days=90),
            sessions_total=10,
            price_paise_snapshot=400000,
        )
        base.update(kw)
        return PackagePurchase(**base)

    def appointment(self, starts: datetime | None = None) -> Appointment:
        starts = starts or datetime(2026, 12, 11, 4, 30, tzinfo=timezone.utc) + timedelta(hours=self.n)
        self.n += 1
        return self.add(
            Appointment(
                code=self.code("appointment"),
                branch_id=self.branch.id,
                patient_id=self.patient.id,
                kind="session",
                staff_id=self.staff.id,
                starts_at=starts,
                ends_at=starts + timedelta(minutes=45),
                location="opd",
                status="booked",
            )
        )

    def expense_category(self, name: str = "Rent", kind: str = "rent") -> ExpenseCategory:
        return self.add(ExpenseCategory(branch_id=self.branch.id, name=name, kind=kind))

    def expense(self, category_id: int, **kw) -> Expense:
        return self.add(self._expense(category_id, **kw))

    def _expense(self, category_id: int, **kw) -> Expense:
        base = dict(
            code=self.code("expense"),
            branch_id=self.branch.id,
            category_id=category_id,
            payee_type="other",
            payee_name="Landlord",
            description="Monthly rent",
            expense_date=TODAY,
            amount_paise=100000,
        )
        base.update(kw)
        return Expense(**base)


@pytest.fixture()
def w(db_session: Session) -> World:
    return World(db_session)


def _scalar(db: Session, sql: str, **params):
    return db.execute(text(sql), params).scalar_one()


# --------------------------------------------------------------------------- S1 department


def test_s1_department_unique_name_per_branch(w: World) -> None:
    w.department("Sports")
    w.rejects(lambda: Department(code=w.code("department"), branch_id=w.branch.id, name="Sports"))
    other_branch = create_branch(w.db, "Second Branch")
    w.accepts(lambda: Department(code=w.code("department"), branch_id=other_branch.id, name="Sports"))


def test_s1_department_links_on_staff_and_service_item(w: World) -> None:
    dept = w.department("Neuro")
    w.staff.department_id = dept.id
    svc = w.service()
    svc.department_id = dept.id
    w.db.flush()
    assert _scalar(w.db, "SELECT department_id FROM staff WHERE id = :i", i=w.staff.id) == dept.id
    with pytest.raises((IntegrityError, OperationalError)):
        with w.db.begin_nested():
            w.staff.department_id = 999999
            w.db.flush()
    w.db.refresh(w.staff)


# --------------------------------------------------------------------------- S2 service master and rates


def test_s2_service_item_session_minutes_positive(w: World) -> None:
    svc = w.service()
    svc.session_minutes = 45
    svc.category_value = "Physiotherapy"
    svc.effective_from = TODAY
    w.db.flush()
    with pytest.raises((IntegrityError, OperationalError)):
        with w.db.begin_nested():
            svc.session_minutes = 0
            w.db.flush()
    w.db.refresh(svc)


def test_s2_service_rate_effective_dates(w: World) -> None:
    svc = w.service()

    def rate(**kw):
        base = dict(service_item_id=svc.id, price_paise=60000, effective_from=TODAY)
        base.update(kw)
        return ServiceRate(**base)

    w.accepts(lambda: rate(effective_to=TODAY))
    w.accepts(lambda: rate(effective_from=TODAY + timedelta(days=1), effective_to=None))
    w.rejects(lambda: rate(effective_from=TODAY + timedelta(days=5), effective_to=TODAY))
    w.rejects(lambda: rate(effective_from=TODAY + timedelta(days=9), price_paise=-1))


def test_s2_service_rate_unique_scope_and_start(w: World) -> None:
    svc = w.service()
    dept = w.department()

    def rate(**kw):
        base = dict(
            service_item_id=svc.id,
            branch_id=w.branch.id,
            department_id=dept.id,
            therapist_staff_id=w.staff.id,
            price_paise=70000,
            effective_from=TODAY,
        )
        base.update(kw)
        return ServiceRate(**base)

    w.accepts(rate)
    w.rejects(rate)
    w.accepts(lambda: rate(effective_from=TODAY + timedelta(days=30)))


# --------------------------------------------------------------------------- S3 line discounts


def test_s3_discount_reason_required_when_discount_given(w: World) -> None:
    inv = w.invoice()
    w.accepts(lambda: InvoiceLine(invoice_id=inv.id, source_type="manual", description="ok", qty=1, unit_price_paise=10000,
                                  line_total_paise=9000, discount_type="fixed", discount_value=1000, discount_paise=1000,
                                  discount_reason_value="Promotional", discount_approved_by_staff_id=w.approver.id))
    w.rejects(lambda: InvoiceLine(invoice_id=inv.id, source_type="manual", description="bad", qty=1, unit_price_paise=10000,
                                  line_total_paise=9000, discount_type="fixed", discount_value=1000, discount_paise=1000))
    w.rejects(lambda: InvoiceLine(invoice_id=inv.id, source_type="manual", description="blank", qty=1, unit_price_paise=10000,
                                  line_total_paise=9000, discount_paise=1000, discount_reason_value="  "))


def test_s3_discount_cannot_exceed_line_value(w: World) -> None:
    inv = w.invoice()

    def line(discount: int):
        return InvoiceLine(invoice_id=inv.id, source_type="manual", description="d", qty=2, unit_price_paise=5000,
                           line_total_paise=0, discount_paise=discount, discount_reason_value="Other")

    w.accepts(lambda: line(10000))
    w.rejects(lambda: line(10001))
    w.rejects(lambda: line(-1))


def test_s3_discount_type_enum_and_existing_defaults(w: World) -> None:
    inv = w.invoice()
    plain = w.line(inv.id, 5000)
    assert plain.discount_paise == 0 and plain.discount_type is None and plain.list_price_paise is None
    w.rejects(lambda: InvoiceLine(invoice_id=inv.id, source_type="manual", description="x", qty=1, unit_price_paise=100,
                                  line_total_paise=100, discount_type="bogus"))
    w.accepts(lambda: InvoiceLine(invoice_id=inv.id, source_type="manual", description="pct", qty=1, unit_price_paise=100,
                                  line_total_paise=100, discount_type="percent", discount_value=1000, list_price_paise=100,
                                  service_date=TODAY, department_id=w.department().id, therapist_staff_id=w.staff.id))


# --------------------------------------------------------------------------- S4 credit notes and invoice depth


def _credit_note(w: World, invoice_id: int, **kw) -> CreditNote:
    base = dict(
        code=w.code("credit_note"),
        branch_id=w.branch.id,
        invoice_id=invoice_id,
        patient_id=w.patient.id,
        amount_paise=1000,
        kind="adjustment",
        reason="Wrong service billed to the patient",
        issued_by_staff_id=w.staff.id,
        approved_by_staff_id=w.approver.id,
    )
    base.update(kw)
    return CreditNote(**base)


def test_s4_credit_note_requires_approver(w: World) -> None:
    inv = w.invoice()
    w.accepts(lambda: _credit_note(w, inv.id))
    w.rejects(lambda: _credit_note(w, inv.id, approved_by_staff_id=None))


def test_s4_credit_note_amount_kind_status_and_reason_length(w: World) -> None:
    inv = w.invoice()
    w.rejects(lambda: _credit_note(w, inv.id, amount_paise=0))
    w.rejects(lambda: _credit_note(w, inv.id, kind="refund"))
    w.rejects(lambda: _credit_note(w, inv.id, status="pending"))
    w.rejects(lambda: _credit_note(w, inv.id, reason="too short"))
    w.rejects(lambda: _credit_note(w, inv.id, reason="x" * 501))
    w.accepts(lambda: _credit_note(w, inv.id, reason="x" * 10, status="void"))
    w.accepts(lambda: _credit_note(w, inv.id, reason="y" * 500))


def test_s4_invoice_due_void_and_corporate_columns(w: World) -> None:
    corp = w.corporate()
    inv = w.invoice(corporate_id=corp.id)
    inv.due_date = TODAY + timedelta(days=30)
    inv.voided_at = datetime(2026, 12, 10, tzinfo=timezone.utc)
    inv.voided_by_staff_id = w.approver.id
    w.db.flush()
    assert _scalar(w.db, "SELECT corporate_account_id FROM invoice WHERE id = :i", i=inv.id) == corp.id


# --------------------------------------------------------------------------- S5 payments


def test_s5_payment_needs_patient_or_corporate_account(w: World) -> None:
    corp = w.corporate()
    w.accepts(lambda: _payment(w, patient_id=w.patient.id))
    w.accepts(lambda: _payment(w, patient_id=None, corporate_account_id=corp.id))
    w.rejects(lambda: _payment(w, patient_id=None))


def _payment(w: World, **kw) -> Payment:
    base = dict(
        code=w.code("payment"),
        branch_id=w.branch.id,
        business_date=TODAY,
        amount_paise=100,
        method_value="Cheque",
        kind="payment",
        status="valid",
        received_by_staff_id=w.staff.id,
    )
    base.update(kw)
    return Payment(**base)


def test_s5_payment_reversal_audit_columns(w: World) -> None:
    pay = w.payment(500)
    pay.status = "reversed"
    pay.reversed_reason = "Entered on wrong patient"
    pay.reversed_at = datetime(2026, 12, 10, tzinfo=timezone.utc)
    pay.reversed_by_staff_id = w.approver.id
    w.db.flush()
    assert _scalar(w.db, "SELECT reversed_by_staff_id FROM payment WHERE id = :i", i=pay.id) == w.approver.id


def test_s5_payment_method_list_has_cheque_and_online(db_session: Session) -> None:
    run_bootstrap(db_session)
    labels = set(db_session.scalars(select(RefItem.value).where(RefItem.list_key == "payment_method")).all())
    assert {"Cash", "UPI", "Card", "Bank transfer", "Cheque", "Online payment"} <= labels


# --------------------------------------------------------------------------- S6 packages


def test_s6_membership_requires_period(w: World) -> None:
    w.accepts(lambda: _package(w, kind="fixed_sessions"))
    w.accepts(lambda: _package(w, kind="membership", period="monthly", sessions_per_period=8))
    w.rejects(lambda: _package(w, kind="membership"))
    w.rejects(lambda: _package(w, kind="membership", period="yearly"))
    w.rejects(lambda: _package(w, kind="lifetime"))
    w.rejects(lambda: _package(w, kind="membership", period="quarterly", sessions_per_period=0))


def _package(w: World, **kw) -> Package:
    return Package(code=w.code("package"), branch_id=w.branch.id, name=f"P{w.code('package')}", sessions_count=4,
                   price_paise=1000, valid_days=30, **kw)


def test_s6_package_purchase_rules(w: World) -> None:
    pkg = w.package()
    w.accepts(lambda: w._purchase(pkg.id))
    w.rejects(lambda: w._purchase(pkg.id, sessions_total=0))
    w.rejects(lambda: w._purchase(pkg.id, valid_to=TODAY - timedelta(days=1)))
    w.rejects(lambda: w._purchase(pkg.id, status="paused"))
    w.rejects(lambda: w._purchase(pkg.id, price_paise_snapshot=-1))


def test_s6_package_session_use_unique_per_appointment(w: World) -> None:
    pkg = w.package()
    p1 = w.purchase(pkg.id)
    p2 = w.purchase(pkg.id)
    appt = w.appointment()

    def use(purchase_id: int, appointment_id: int, **kw):
        return PackageSessionUse(package_purchase_id=purchase_id, appointment_id=appointment_id, used_on=TODAY,
                                 by_staff_id=w.staff.id, **kw)

    w.accepts(lambda: use(p1.id, appt.id))
    w.rejects(lambda: use(p2.id, appt.id))
    w.rejects(lambda: use(p1.id, w.appointment().id, qty=0))
    w.rejects(lambda: use(p1.id, w.appointment().id, status="void"))


# --------------------------------------------------------------------------- S7 receivable follow-up


def test_s7_receivable_followup_enums(w: World) -> None:
    inv = w.invoice()

    def fu(**kw):
        base = dict(invoice_id=inv.id, patient_id=w.patient.id, by_staff_id=w.staff.id, channel="call", note="Called")
        base.update(kw)
        return ReceivableFollowup(**base)

    w.accepts(fu)
    w.accepts(lambda: fu(status="promised", next_followup_on=TODAY + timedelta(days=3), promised_on=TODAY + timedelta(days=3), promised_paise=100))
    w.rejects(lambda: fu(status="promised", next_followup_on=TODAY + timedelta(days=3)))
    w.rejects(lambda: fu(channel="pigeon"))
    w.rejects(lambda: fu(status="lost"))


# --------------------------------------------------------------------------- S8 corporate


def test_s8_corporate_account_and_rate_rules(w: World) -> None:
    w.accepts(lambda: CorporateAccount(code=w.code("corporate_account"), branch_id=w.branch.id, name="A", credit_period_days=30))
    w.rejects(lambda: CorporateAccount(code=w.code("corporate_account"), branch_id=w.branch.id, name="B", credit_period_days=-1))
    w.rejects(lambda: CorporateAccount(code=w.code("corporate_account"), branch_id=w.branch.id, name="C", status="paused"))
    corp = w.corporate(name="D")
    svc = w.service()
    w.accepts(lambda: CorporateRate(corporate_account_id=corp.id, service_item_id=svc.id, price_paise=1, effective_from=TODAY))
    w.rejects(lambda: CorporateRate(corporate_account_id=corp.id, service_item_id=svc.id, price_paise=1,
                                    effective_from=TODAY, effective_to=TODAY - timedelta(days=1)))


def test_s8_patient_can_link_to_corporate_account(w: World) -> None:
    corp = w.corporate()
    w.patient.corporate_account_id = corp.id
    w.db.flush()
    assert _scalar(w.db, "SELECT corporate_account_id FROM patient WHERE id = :i", i=w.patient.id) == corp.id


def test_s8_one_consolidated_item_per_invoice(w: World) -> None:
    corp = w.corporate()
    inv = w.invoice(corporate_id=corp.id)

    def ci(**kw):
        base = dict(code=w.code("consolidated_invoice"), branch_id=w.branch.id, corporate_account_id=corp.id,
                    period_from=TODAY, period_to=TODAY + timedelta(days=30))
        base.update(kw)
        return ConsolidatedInvoice(**base)

    c1 = w.add(ci())
    c2 = w.add(ci())
    w.rejects(lambda: ci(period_to=TODAY - timedelta(days=1)))
    w.rejects(lambda: ci(status="paid"))
    w.accepts(lambda: ConsolidatedInvoiceItem(consolidated_invoice_id=c1.id, invoice_id=inv.id))
    w.rejects(lambda: ConsolidatedInvoiceItem(consolidated_invoice_id=c2.id, invoice_id=inv.id))


# --------------------------------------------------------------------------- S9 expenses


def test_s9_expense_category_rules(w: World) -> None:
    w.expense_category("Rent", "rent")
    w.rejects(lambda: ExpenseCategory(branch_id=w.branch.id, name="Rent", kind="rent"))
    w.rejects(lambda: ExpenseCategory(branch_id=w.branch.id, name="Odd", kind="luxury"))


def test_s9_expense_amount_tax_status_and_payee(w: World) -> None:
    cat = w.expense_category()
    w.accepts(lambda: w._expense(cat.id, amount_paise=0, tax_paise=0))
    w.rejects(lambda: w._expense(cat.id, amount_paise=-1))
    w.rejects(lambda: w._expense(cat.id, tax_paise=-1))
    w.rejects(lambda: w._expense(cat.id, status="paid"))
    w.rejects(lambda: w._expense(cat.id, payee_type="alien"))
    w.accepts(lambda: w._expense(cat.id, payee_type="staff", staff_id=w.staff.id, department_id=w.department().id))


def test_s9_expense_payment_amount_positive_and_status(w: World) -> None:
    exp = w.expense(w.expense_category().id)

    def pay(**kw):
        base = dict(expense_id=exp.id, business_date=TODAY, amount_paise=100, method_value="Cash", paid_by_staff_id=w.staff.id)
        base.update(kw)
        return ExpensePayment(**base)

    w.accepts(pay)
    w.rejects(lambda: pay(amount_paise=0))
    w.rejects(lambda: pay(status="void"))


# --------------------------------------------------------------------------- S10 day close


def test_s10_day_close_opening_cash_and_approval(w: World) -> None:
    def close(day: date, **kw):
        base = dict(branch_id=w.branch.id, business_date=day, expected_cash_paise=1000, counted_cash_paise=1000,
                    variance_paise=0, closed_by_staff_id=w.staff.id)
        base.update(kw)
        return DayClose(**base)

    dc = w.accepts(lambda: close(TODAY, opening_cash_paise=5000, closing_approved_by_staff_id=w.approver.id,
                                 closing_approved_at=datetime(2026, 12, 10, tzinfo=timezone.utc),
                                 snapshot_json={"collections": {"Cash": 1000}, "refunds": 0, "cash_expenses": 0}))
    assert dc.snapshot_json["collections"]["Cash"] == 1000
    w.rejects(lambda: close(TODAY + timedelta(days=1), opening_cash_paise=-1))
    assert w.accepts(lambda: close(TODAY + timedelta(days=2))).opening_cash_paise == 0


# --------------------------------------------------------------------------- S11 / S12 MIS tables


def test_s11_feedback_rating_range(w: World) -> None:
    def fb(rating: int, **kw):
        return PatientFeedback(code=w.code("patient_feedback"), branch_id=w.branch.id, patient_id=w.patient.id,
                               collected_on=TODAY, rating=rating, **kw)

    for good in (1, 3, 5):
        w.accepts(lambda g=good: fb(g))
    w.rejects(lambda: fb(0))
    w.rejects(lambda: fb(6))
    w.accepts(lambda: fb(2, discontinuation_reason_value="Cost", staff_id=w.staff.id, department_id=w.department().id))


def test_s11_complaint_status_and_optional_patient(w: World) -> None:
    def cmp(**kw):
        base = dict(code=w.code("complaint"), branch_id=w.branch.id, raised_on=TODAY, category_value="Billing", description="Wrong bill")
        base.update(kw)
        return Complaint(**base)

    w.accepts(cmp)
    w.accepts(lambda: cmp(patient_id=w.patient.id, status="in_progress", assigned_staff_id=w.staff.id))
    w.rejects(lambda: cmp(status="escalated"))


def test_s12_enquiry_campaign_date_notes_and_status(w: World) -> None:
    def enq(**kw):
        base = dict(code=w.code("enquiry"), branch_id=w.branch.id, name="Asha", phone="9876543210", source_value="Phone Enquiry",
                    need="Knee pain", status="open")
        base.update(kw)
        return Enquiry(**base)

    e = w.accepts(lambda: enq(campaign="Diwali offer", enquiry_date=TODAY, notes="Call back"))
    assert e.enquiry_date == TODAY
    w.rejects(lambda: enq(status="maybe"))


# --------------------------------------------------------------------------- S13 appointment timing


def test_s13_appointment_timing_and_reschedule_count_rules(w: World) -> None:
    appt = w.appointment()
    assert appt.reschedule_count == 0
    appt.started_at = datetime(2026, 12, 11, 5, 0, tzinfo=timezone.utc)
    appt.ended_at = datetime(2026, 12, 11, 5, 40, tzinfo=timezone.utc)
    w.db.flush()
    with pytest.raises((IntegrityError, OperationalError)):
        with w.db.begin_nested():
            appt.ended_at = datetime(2026, 12, 11, 4, 0, tzinfo=timezone.utc)
            w.db.flush()
    w.db.refresh(appt)
    with pytest.raises((IntegrityError, OperationalError)):
        with w.db.begin_nested():
            appt.reschedule_count = -1
            w.db.flush()
    w.db.refresh(appt)


def test_s13_reschedule_increments_count_via_service(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, engine, _url = api_env
    mon = date(2026, 6, 8)
    tue = mon + timedelta(days=1)
    freeze_utc(monkeypatch, datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200
    doc, _ = create_staff_with_role(client, full_name="Dr. Resched", username="doc_resched", role_names=["Doctor"])
    set_staff_working_hours(client, doc["id"], [{"weekday": 1, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}])
    pt = create_patient_api(client)
    bk = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc["id"], "date": tue.isoformat(), "start_time": "10:00"},
        headers=CSRF_HEADERS,
    )
    assert bk.status_code == 201, bk.text
    appt_id = bk.json()["id"]

    def count() -> int:
        with Session(engine) as s:
            return s.get(Appointment, appt_id).reschedule_count

    assert count() == 0
    for n, start in enumerate(("11:00", "12:00"), start=1):
        rs = client.post(
            f"/api/appointments/{appt_id}/reschedule",
            json={"date": tue.isoformat(), "start_time": start, "reason": "Patient asked for a later slot"},
            headers=CSRF_HEADERS,
        )
        assert rs.status_code == 200, rs.text
        assert count() == n
    # A refused reschedule (doctor has no working hours on Sunday) must not change the count.
    bad = client.post(
        f"/api/appointments/{appt_id}/reschedule",
        json={"date": (tue + timedelta(days=5)).isoformat(), "start_time": "09:00", "reason": "Outside working hours check"},
        headers=CSRF_HEADERS,
    )
    assert bad.status_code >= 400
    assert count() == 2


def _load_migration():
    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "0013_finance_mis_schema.py"
    spec = importlib.util.spec_from_file_location("mig0013", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_s13_backfill_matches_audit_log_reschedule_entries(w: World) -> None:
    a1, a2, a3 = w.appointment(), w.appointment(), w.appointment()
    for appt, n in ((a1, 3), (a2, 1)):
        for _ in range(n):
            w.add(AuditLog(action="appointment.reschedule", entity_type="appointment", entity_id=appt.id, staff_id=w.staff.id))
    w.add(AuditLog(action="appointment.cancel", entity_type="appointment", entity_id=a3.id, staff_id=w.staff.id))
    w.add(AuditLog(action="appointment.reschedule", entity_type="patient", entity_id=a3.id, staff_id=w.staff.id))
    w.db.execute(text("UPDATE appointment SET reschedule_count = 0"))
    old_enq = w.add(Enquiry(code=w.code("enquiry"), branch_id=w.branch.id, name="Old", phone="9876543210",
                            source_value="Phone Enquiry", need="x", status="open",
                            enquired_at=datetime(2026, 3, 4, 8, 0, tzinfo=timezone.utc)))
    w.db.execute(text("UPDATE enquiry SET enquiry_date = NULL"))

    mig = _load_migration()
    conn = w.db.connection()
    with Operations.context(MigrationContext.configure(conn)):
        mig._backfill()

    counts = {r[0]: r[1] for r in w.db.execute(text("SELECT id, reschedule_count FROM appointment")).all()}
    assert counts[a1.id] == 3 and counts[a2.id] == 1 and counts[a3.id] == 0
    assert str(_scalar(w.db, "SELECT enquiry_date FROM enquiry WHERE id = :i", i=old_enq.id)) == "2026-03-04"


# --------------------------------------------------------------------------- S16 views


def test_s16_invoice_balance_with_credit_note_and_reversed_payment(w: World) -> None:
    inv = w.invoice()
    w.line(inv.id, 10000)
    w.line(inv.id, 5000)  # total 15000
    good = w.payment(4000)
    reversed_pay = w.payment(7000, status="reversed", reversed_reason="Bounced cheque")
    w.add(PaymentAllocation(payment_id=good.id, invoice_id=inv.id, amount_paise=4000))
    w.add(PaymentAllocation(payment_id=reversed_pay.id, invoice_id=inv.id, amount_paise=7000))
    w.add(_credit_note(w, inv.id, amount_paise=2000))
    w.add(_credit_note(w, inv.id, amount_paise=900, status="void", reason="Voided note not counted"))

    row = w.db.execute(
        text("SELECT total_paise, paid_paise, balance_paise, credit_paise FROM v_invoice_balance WHERE invoice_id = :i"), {"i": inv.id}
    ).one()
    assert tuple(row) == (15000, 4000, 9000, 2000)  # balance = total - credit - paid


def test_s16_patient_balance_consistent_with_invoice_balance(w: World) -> None:
    issued = w.invoice("issued")
    draft = w.invoice("draft")
    w.line(issued.id, 10000)
    w.line(draft.id, 99999)
    pay = w.payment(3000)
    w.add(PaymentAllocation(payment_id=pay.id, invoice_id=issued.id, amount_paise=3000))
    w.add(_credit_note(w, issued.id, amount_paise=1000))
    adv = w.payment(8000, kind="advance_deposit")
    dues, advance = w.db.execute(
        text("SELECT dues_paise, advance_held_paise FROM v_patient_balance WHERE patient_id = :p"), {"p": w.patient.id}
    ).one()
    assert dues == 6000  # 10000 - 1000 credit - 3000 paid; draft excluded
    assert advance == 8000
    assert dues == _scalar(w.db, "SELECT balance_paise FROM v_invoice_balance WHERE invoice_id = :i", i=issued.id)
    assert adv.id


def test_s16_package_balance(w: World) -> None:
    pkg = w.package()
    purchase = w.purchase(pkg.id, sessions_total=5)
    for status in ("used", "used", "reversed"):
        w.add(PackageSessionUse(package_purchase_id=purchase.id, appointment_id=w.appointment().id, used_on=TODAY,
                                by_staff_id=w.staff.id, status=status,
                                reversed_reason="Reversed in test" if status == "reversed" else None))
    row = w.db.execute(
        text("SELECT sessions_total, sessions_used, sessions_remaining FROM v_package_balance WHERE purchase_id = :p"),
        {"p": purchase.id},
    ).one()
    assert tuple(row) == (5, 2, 3)
    empty = w.purchase(pkg.id, sessions_total=2)
    assert tuple(w.db.execute(text("SELECT sessions_used, sessions_remaining FROM v_package_balance WHERE purchase_id = :p"),
                              {"p": empty.id}).one()) == (0, 2)


def test_s16_expense_balance_excludes_reversed_payments(w: World) -> None:
    exp = w.expense(w.expense_category().id, amount_paise=10000, tax_paise=1800)
    for amount, status in ((3000, "valid"), (2000, "valid"), (5000, "reversed")):
        w.add(ExpensePayment(expense_id=exp.id, business_date=TODAY, amount_paise=amount, method_value="Cash",
                             paid_by_staff_id=w.staff.id, status=status,
                                reversed_reason="Reversed in test" if status == "reversed" else None))
    row = w.db.execute(
        text("SELECT total_paise, paid_paise, outstanding_paise FROM v_expense_balance WHERE expense_id = :e"), {"e": exp.id}
    ).one()
    assert tuple(row) == (11800, 5000, 6800)


def test_s16_corporate_balance(w: World) -> None:
    corp = w.corporate()
    other = w.corporate(name="Other Co")
    inv1 = w.invoice(corporate_id=corp.id)
    inv2 = w.invoice(corporate_id=corp.id)
    draft = w.invoice("draft", corporate_id=corp.id)
    w.line(inv1.id, 20000)
    w.line(inv2.id, 10000)
    w.line(draft.id, 77777)
    pay = w.payment(12000, patient_id=None, corporate_account_id=corp.id)
    w.add(PaymentAllocation(payment_id=pay.id, invoice_id=inv1.id, amount_paise=12000))
    w.add(_credit_note(w, inv2.id, amount_paise=1000))
    row = w.db.execute(
        text("SELECT billed_paise, paid_paise, outstanding_paise FROM v_corporate_balance WHERE corporate_account_id = :c"),
        {"c": corp.id},
    ).one()
    assert tuple(row) == (29000, 12000, 17000)
    assert tuple(w.db.execute(text("SELECT billed_paise, paid_paise, outstanding_paise FROM v_corporate_balance WHERE corporate_account_id = :c"),
                              {"c": other.id}).one()) == (0, 0, 0)


def test_s16_existing_view_columns_preserved(db_session: Session) -> None:
    cols = {r[1] for r in db_session.execute(text("PRAGMA table_info(v_invoice_balance)")).all()}
    assert {"invoice_id", "total_paise", "paid_paise", "balance_paise", "credit_paise"} <= cols
    pcols = {r[1] for r in db_session.execute(text("PRAGMA table_info(v_patient_balance)")).all()}
    assert {"patient_id", "dues_paise", "advance_held_paise"} <= pcols
    ucols = {r[1] for r in db_session.execute(text("PRAGMA table_info(v_payment_unallocated)")).all()}
    assert {"payment_id", "unallocated_paise"} <= ucols


# --------------------------------------------------------------------------- migration


def test_migration_0013_upgrade_downgrade_upgrade_and_no_drift(tmp_path: Path) -> None:
    url = f"sqlite:///{(tmp_path / 'm13.db').as_posix()}"
    prev = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    try:
        cfg = make_alembic_config(url)
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "0012_working_hours_lunch_break")
        engine = create_db_engine(url)
        try:
            insp = inspect(engine)
            tables = set(insp.get_table_names())
            assert "department" not in tables and "credit_note" not in tables
            assert "reschedule_count" not in {c["name"] for c in insp.get_columns("appointment")}
            assert len(insp.get_view_names()) == 7
            assert {c["name"]: c["nullable"] for c in insp.get_columns("payment")}["patient_id"] is False
        finally:
            engine.dispose()
        command.upgrade(cfg, "head")
        command.check(cfg)
        engine = create_db_engine(url)
        try:
            insp = inspect(engine)
            assert {"department", "service_rate", "credit_note", "package_purchase", "package_session_use", "receivable_followup",
                    "corporate_account", "corporate_rate", "consolidated_invoice", "consolidated_invoice_item", "expense_category",
                    "expense", "expense_payment", "patient_feedback", "complaint"} <= set(insp.get_table_names())
            assert {"v_package_balance", "v_expense_balance", "v_corporate_balance"} <= set(insp.get_view_names())
            assert {c["name"]: c["nullable"] for c in insp.get_columns("payment")}["patient_id"] is True
        finally:
            engine.dispose()
    finally:
        if prev is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev


# --------------------------------------------------------------------------- bootstrap, roles, settings

S14_NEW_KEYS = {
    "billing.view", "billing.catalogue", "billing.expenses", "billing.reconcile",
    "reports.management", "reports.operations", "reports.clinical", "reports.financial", "reports.hr",
    "approve.expense", "approve.credit_note", "approve.payment_reversal",
}
S14_NEW_ROLES = {"Finance Manager", "HR Manager", "Operations Manager", "Clinical Head", "Department Head", "Management"}


def _snapshot(db: Session) -> dict[str, int]:
    return {
        "permissions": db.scalar(select(func.count()).select_from(Permission)),
        "roles": db.scalar(select(func.count()).select_from(Role)),
        "role_permissions": db.scalar(select(func.count()).select_from(RolePermission)),
        "ref_items": db.scalar(select(func.count()).select_from(RefItem)),
        "settings": db.scalar(select(func.count()).select_from(Setting)),
        "departments": db.scalar(select(func.count()).select_from(Department)),
        "expense_categories": db.scalar(select(func.count()).select_from(ExpenseCategory)),
    }


def test_s14_new_permissions_and_roles_exist_after_bootstrap(db_session: Session) -> None:
    run_bootstrap(db_session)
    perms = {p.key: p for p in db_session.scalars(select(Permission)).all()}
    assert S14_NEW_KEYS <= set(perms)
    assert all(perms[k].kind == "approval" for k in ("approve.expense", "approve.credit_note", "approve.payment_reversal"))
    assert all(perms[k].kind == "access" for k in S14_NEW_KEYS if not k.startswith("approve."))
    roles = {r.name: r for r in db_session.scalars(select(Role)).all()}
    assert S14_NEW_ROLES <= set(roles)
    assert all("Editable" in roles[n].description for n in S14_NEW_ROLES)

    def grants(role: str) -> dict[str, str]:
        rows = db_session.execute(
            text("SELECT p.key, rp.level FROM role_permission rp JOIN permission p ON p.id = rp.permission_id WHERE rp.role_id = :r"),
            {"r": roles[role].id},
        ).all()
        return {k: lvl for k, lvl in rows}

    fm = grants("Finance Manager")
    for key in ("billing.view", "billing.catalogue", "billing.expenses", "billing.reconcile"):
        assert fm[key] == "edit"
    assert fm["reports.financial"] == "view" and fm["reports.management"] == "view"
    for key in ("approve.refund", "approve.discount", "approve.expense", "approve.credit_note", "approve.payment_reversal"):
        assert fm[key] == "yes"
    assert grants("HR Manager")["reports.hr"] == "view"
    assert set(grants("Operations Manager")) >= {"reports.operations", "reports.management"}
    assert "reports.clinical" in grants("Clinical Head")
    assert {"reports.operations", "reports.clinical"} <= set(grants("Department Head"))
    mgmt = grants("Management")
    assert {"reports.management", "reports.operations", "reports.clinical", "reports.financial", "reports.hr"} <= set(mgmt)
    assert all(v == "view" for v in mgmt.values())
    assert set(grants("Admin")) == {k for k, *_ in PERMISSION_CATALOGUE}
    assert len(DEFAULT_ROLE_DEFINITIONS) == 13


def test_s14_bootstrap_twice_changes_nothing(db_session: Session) -> None:
    run_bootstrap(db_session)
    first = _snapshot(db_session)
    run_bootstrap(db_session)
    assert _snapshot(db_session) == first
    assert first["departments"] == len(STARTER_DEPARTMENTS) == 10
    assert first["expense_categories"] == len(STARTER_EXPENSE_CATEGORIES)


def test_s14_customised_role_keeps_its_edited_levels(db_session: Session) -> None:
    run_bootstrap(db_session)
    fm = db_session.scalar(select(Role).where(Role.name == "Finance Manager"))
    perm = db_session.scalar(select(Permission).where(Permission.key == "billing.view"))
    drop = db_session.scalar(select(Permission).where(Permission.key == "approve.expense"))
    rp = db_session.scalar(select(RolePermission).where(RolePermission.role_id == fm.id, RolePermission.permission_id == perm.id))
    rp.level = "view"
    db_session.delete(db_session.scalar(select(RolePermission).where(RolePermission.role_id == fm.id, RolePermission.permission_id == drop.id)))
    db_session.flush()
    run_bootstrap(db_session)
    assert db_session.scalar(select(RolePermission.level).where(RolePermission.role_id == fm.id, RolePermission.permission_id == perm.id)) == "view"
    assert db_session.scalar(select(RolePermission).where(RolePermission.role_id == fm.id, RolePermission.permission_id == drop.id)) is None


def test_s14_existing_admin_gains_only_newly_added_permissions(db_session: Session) -> None:
    run_bootstrap(db_session)
    admin = db_session.scalar(select(Role).where(Role.name == "Admin"))
    # Simulate a database bootstrapped before DB-2A: new permissions absent, an admin-edited removal elsewhere.
    new_ids = [p.id for p in db_session.scalars(select(Permission).where(Permission.key.in_(S14_NEW_KEYS))).all()]
    db_session.execute(text("DELETE FROM role_permission WHERE permission_id IN (%s)" % ",".join(map(str, new_ids))))
    db_session.execute(text("DELETE FROM permission WHERE id IN (%s)" % ",".join(map(str, new_ids))))
    removed = db_session.scalar(select(Permission).where(Permission.key == "approve.waive_dues"))
    db_session.execute(text("DELETE FROM role_permission WHERE role_id = :r AND permission_id = :p"), {"r": admin.id, "p": removed.id})
    db_session.flush()
    run_bootstrap(db_session)
    keys = set(db_session.scalars(
        select(Permission.key).join(RolePermission, RolePermission.permission_id == Permission.id).where(RolePermission.role_id == admin.id)
    ).all())
    assert S14_NEW_KEYS <= keys
    assert "approve.waive_dues" not in keys  # an earlier edit is never undone


def test_s9_starter_lists_exist_and_are_editable_data(db_session: Session) -> None:
    run_bootstrap(db_session)
    depts = set(db_session.scalars(select(Department.name)).all())
    assert {"Physiotherapy", "Neuro rehabilitation", "Fitness and wellness", "Speech therapy"} <= depts
    cats = {r[0]: r[1] for r in db_session.execute(select(ExpenseCategory.name, ExpenseCategory.kind)).all()}
    assert cats["Rent"] == "rent" and cats["Salaries"] == "salary"
    lists = {}
    for key, value in db_session.execute(select(RefItem.list_key, RefItem.value)).all():
        lists.setdefault(key, set()).add(value)
    assert {"Physiotherapy", "Home visit", "Other"} <= lists["service_category"]
    assert {"Promotional", "Staff concession", "Package discount"} <= lists["discount_reason"]
    assert lists["complaint_category"] and lists["discontinuation_reason"]
    # renaming a starter department is not undone by a re-run of bootstrap
    dept = db_session.scalar(select(Department).where(Department.name == "Sports"))
    dept.is_active = False
    db_session.flush()
    run_bootstrap(db_session)
    assert db_session.scalar(select(Department.is_active).where(Department.name == "Sports")) is False


def test_s15_settings_registered_with_defaults(db_session: Session) -> None:
    defaults = get_default_settings()
    assert defaults["discount_approval_threshold_percent"] == 0
    assert defaults["refund_requires_approval"] is True
    assert defaults["package_revenue_recognition"] == "on_delivery"
    assert defaults["absence_flag_days"] == 15
    assert defaults["registration_fee_blocks_booking"] is False
    run_bootstrap(db_session)
    stored = {s.key: s.value_json for s in db_session.scalars(select(Setting)).all()}
    for key in ("discount_approval_threshold_percent", "refund_requires_approval", "package_revenue_recognition",
                "absence_flag_days", "registration_fee_blocks_booking"):
        assert key in stored and stored[key] == defaults[key]
        assert key in SETTINGS_REGISTRY


def test_s15_setting_validators_accept_valid_and_reject_invalid() -> None:
    assert validate_setting_value("discount_approval_threshold_percent", 10) == 10
    assert validate_setting_value("package_revenue_recognition", "on_collection") == "on_collection"
    assert validate_setting_value("refund_requires_approval", False) is False
    assert validate_setting_value("registration_fee_blocks_booking", True) is True
    for day in (7, 15, 30):
        assert validate_setting_value("absence_flag_days", day) == day
    for key, bad in (
        ("discount_approval_threshold_percent", 101),
        ("discount_approval_threshold_percent", -1),
        ("package_revenue_recognition", "sometime"),
        ("refund_requires_approval", "yes"),
        ("registration_fee_blocks_booking", 1),
        ("absence_flag_days", 10),
        ("absence_flag_days", 0),
    ):
        with pytest.raises(ValueError):
            validate_setting_value(key, bad)


# --------------------------------------------------------------------------- regression: upgraded dev database


def test_regression_bootstrap_after_alembic_upgrade_from_0012_and_cycle_with_data(tmp_path: Path) -> None:
    """A database built at 0012 (old ref_item CHECK) upgrades to head, bootstraps cleanly, and survives a data-bearing cycle."""
    url = f"sqlite:///{(tmp_path / 'upgraded.db').as_posix()}"
    prev = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    try:
        cfg = make_alembic_config(url)
        command.upgrade(cfg, "0012_working_hours_lunch_break")

        engine = create_db_engine(url)
        try:
            # Proof the starting point is the old schema: new list keys are refused.
            with Session(engine) as s:
                with pytest.raises(IntegrityError):
                    s.add(RefItem(list_key="service_category", value="Other", label="Other", sort_order=1, is_active=True))
                    s.flush()
                s.rollback()
        finally:
            engine.dispose()

        command.upgrade(cfg, "head")

        def bootstrap_and_check() -> None:
            eng = create_db_engine(url)
            try:
                with Session(eng) as s:
                    with s.begin():
                        run_bootstrap(s)
                    lists = {}
                    for key, value in s.execute(select(RefItem.list_key, RefItem.value)).all():
                        lists.setdefault(key, set()).add(value)
                    for key in ("service_category", "discount_reason", "complaint_category", "discontinuation_reason"):
                        assert lists[key]
                    assert {"Cheque", "Online payment"} <= lists["payment_method"]
                    assert S14_NEW_ROLES <= set(s.scalars(select(Role.name)).all())
                    assert S14_NEW_KEYS <= set(s.scalars(select(Permission.key)).all())
            finally:
                eng.dispose()

        bootstrap_and_check()
        command.downgrade(cfg, "0012_working_hours_lunch_break")  # with bootstrap data present
        eng = create_db_engine(url)
        try:
            with Session(eng) as s:
                assert s.scalar(select(func.count()).select_from(RefItem).where(RefItem.list_key == "service_category")) == 0
                with pytest.raises(IntegrityError):
                    s.add(RefItem(list_key="discount_reason", value="X", label="X", sort_order=1, is_active=True))
                    s.flush()
                s.rollback()
        finally:
            eng.dispose()
        command.upgrade(cfg, "head")
        bootstrap_and_check()
        command.check(cfg)
    finally:
        if prev is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev
