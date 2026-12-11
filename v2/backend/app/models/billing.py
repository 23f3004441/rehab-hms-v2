"""Domain 3G: Billing SQLAlchemy models (8 tables)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import (
    Base,
    CreatedAuditMixin,
    FullAuditMixin,
    non_negative_paise_check,
    positive_paise_check,
    utc_now,
)
from app.models.enums import (
    ConsolidatedInvoiceStatus,
    CorporateStatus,
    CreditNoteKind,
    CreditNoteStatus,
    DayCloseStatus,
    DiscountType,
    ExpenseCategoryKind,
    ExpensePaymentStatus,
    ExpenseStatus,
    InvoiceKind,
    InvoiceSourceType,
    InvoiceStatus,
    PackagePurchaseStatus,
    PackageSessionUseStatus,
    PayeeType,
    PaymentKind,
    PaymentStatus,
    ReceivableChannel,
    ReceivableStatus,
    RefundRequestStatus,
    enum_check,
)


class CorporateAccount(FullAuditMixin, Base):
    __tablename__ = "corporate_account"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    contact_person: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone: Mapped[str | None] = mapped_column(Text, nullable=True)
    email: Mapped[str | None] = mapped_column(Text, nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    credit_period_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    status: Mapped[str] = mapped_column(Text, nullable=False, default=CorporateStatus.ACTIVE.value)

    __table_args__ = (
        enum_check("status", CorporateStatus),
        CheckConstraint("credit_period_days >= 0", name="credit_period_days_non_negative"),
    )


class CorporateRate(FullAuditMixin, Base):
    __tablename__ = "corporate_rate"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    corporate_account_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("corporate_account.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    service_item_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("service_item.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)

    __table_args__ = (
        non_negative_paise_check("price_paise"),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_to_after_from",
        ),
    )


class Invoice(FullAuditMixin, Base):
    __tablename__ = "invoice"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    patient_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("patient.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    walk_in_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    episode_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("episode.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default=InvoiceStatus.DRAFT.value)
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    corporate_account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("corporate_account.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    void_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        enum_check("kind", InvoiceKind),
        enum_check("status", InvoiceStatus),
        CheckConstraint("patient_id IS NOT NULL OR walk_in_name IS NOT NULL", name="patient_or_walk_in_required"),
        CheckConstraint("kind = 'counter_sale' OR patient_id IS NOT NULL", name="clinical_requires_patient"),
    )


class InvoiceLine(FullAuditMixin, Base):
    __tablename__ = "invoice_line"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    invoice_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("invoice.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    source_type: Mapped[str] = mapped_column(Text, nullable=False)
    source_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    qty: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    unit_price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    list_price_paise: Mapped[int | None] = mapped_column(Integer, nullable=True)
    discount_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    discount_value: Mapped[int | None] = mapped_column(Integer, nullable=True)
    discount_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    discount_reason_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    discount_approved_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    discount_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    service_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    department_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("department.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    therapist_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    tax_basis_points: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tax_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    line_total_paise: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (
        enum_check("source_type", InvoiceSourceType),
        enum_check("discount_type", DiscountType, nullable=True),
        CheckConstraint("qty > 0", name="qty_positive"),
        non_negative_paise_check("unit_price_paise"),
        CheckConstraint(
            "list_price_paise IS NULL OR list_price_paise >= 0",
            name="list_price_paise_non_negative",
        ),
        CheckConstraint(
            "discount_value IS NULL OR discount_value >= 0",
            name="discount_value_non_negative",
        ),
        CheckConstraint(
            "discount_paise >= 0 AND discount_paise <= qty * unit_price_paise",
            name="discount_paise_within_line",
        ),
        CheckConstraint(
            "discount_paise = 0 OR (discount_reason_value IS NOT NULL AND length(trim(discount_reason_value)) > 0)",
            name="discount_reason_required",
        ),
        CheckConstraint("tax_basis_points >= 0", name="tax_basis_points_non_negative"),
        non_negative_paise_check("tax_paise"),
        non_negative_paise_check("line_total_paise"),
        Index(
            "uq_invoice_line_source_once",
            "source_type",
            "source_id",
            unique=True,
            sqlite_where=text("source_id IS NOT NULL"),
            postgresql_where=text("source_id IS NOT NULL"),
        ),
    )


class Payment(FullAuditMixin, Base):
    __tablename__ = "payment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    patient_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("patient.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    corporate_account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("corporate_account.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    business_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    method_value: Mapped[str] = mapped_column(Text, nullable=False)
    reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default=PaymentStatus.VALID.value)
    reversed_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reversed_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    received_by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    __table_args__ = (
        enum_check("kind", PaymentKind),
        enum_check("status", PaymentStatus),
        positive_paise_check("amount_paise"),
        CheckConstraint(
            "patient_id IS NOT NULL OR corporate_account_id IS NOT NULL",
            name="patient_or_corporate_required",
        ),
    )


class PaymentAllocation(FullAuditMixin, Base):
    __tablename__ = "payment_allocation"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("payment.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    invoice_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("invoice.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (positive_paise_check("amount_paise"),)


class CreditApplication(CreatedAuditMixin, Base):
    __tablename__ = "credit_application"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("payment.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    invoice_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("invoice.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )

    __table_args__ = (positive_paise_check("amount_paise"),)


class Refund(FullAuditMixin, Base):
    __tablename__ = "refund"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    patient_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("patient.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    payment_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("payment.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    invoice_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("invoice.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    policy_snapshot_json: Mapped[Any] = mapped_column(JSON, nullable=False)
    approved_by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    refunded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    method_value: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (positive_paise_check("amount_paise"),)


class DayClose(FullAuditMixin, Base):
    __tablename__ = "day_close"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    business_date: Mapped[date] = mapped_column(Date, nullable=False)
    opening_cash_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    expected_cash_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    counted_cash_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    variance_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    variance_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    closed_by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    closed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    closing_approved_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    closing_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    snapshot_json: Mapped[Any | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default=DayCloseStatus.CLOSED.value)
    reopened_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    reopened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reopen_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        enum_check("status", DayCloseStatus),
        non_negative_paise_check("opening_cash_paise"),
        non_negative_paise_check("expected_cash_paise"),
        non_negative_paise_check("counted_cash_paise"),
        UniqueConstraint("branch_id", "business_date", name="uq_day_close_branch_date"),
    )


class SaleReturn(FullAuditMixin, Base):
    __tablename__ = "sale_return"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    invoice_line_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("invoice_line.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    qty: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    refund_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("refund.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    stock_movement_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey(
            "stock_movement.id",
            ondelete="RESTRICT",
            use_alter=True,
            name="fk_sale_return_stock_movement_id_stock_movement",
        ),
        nullable=True,
        index=True,
    )

    __table_args__ = (CheckConstraint("qty > 0", name="qty_positive"),)


class CreditNote(FullAuditMixin, Base):
    __tablename__ = "credit_note"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    invoice_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("invoice.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    patient_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("patient.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    invoice_line_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("invoice_line.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    issued_by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    approved_by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default=CreditNoteStatus.ISSUED.value)

    __table_args__ = (
        enum_check("kind", CreditNoteKind),
        enum_check("status", CreditNoteStatus),
        positive_paise_check("amount_paise"),
        CheckConstraint("length(trim(reason)) BETWEEN 10 AND 500", name="reason_length"),
    )


class PackagePurchase(FullAuditMixin, Base):
    __tablename__ = "package_purchase"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    patient_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("patient.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    package_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("package.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    invoice_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("invoice.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    purchased_on: Mapped[date] = mapped_column(Date, nullable=False)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_to: Mapped[date] = mapped_column(Date, nullable=False)
    sessions_total: Mapped[int] = mapped_column(Integer, nullable=False)
    price_paise_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default=PackagePurchaseStatus.PENDING_PAYMENT.value
    )
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    close_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    renewed_from_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("package_purchase.id", ondelete="RESTRICT"), nullable=True, index=True
    )

    __table_args__ = (
        enum_check("status", PackagePurchaseStatus),
        CheckConstraint("sessions_total > 0", name="sessions_total_positive"),
        non_negative_paise_check("price_paise_snapshot"),
        CheckConstraint("valid_to >= valid_from", name="valid_to_after_from"),
    )


class PackageSessionUse(FullAuditMixin, Base):
    __tablename__ = "package_session_use"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    package_purchase_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("package_purchase.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    appointment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("appointment.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    used_on: Mapped[date] = mapped_column(Date, nullable=False)
    qty: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default=PackageSessionUseStatus.USED.value)
    reversed_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reversed_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )

    __table_args__ = (
        enum_check("status", PackageSessionUseStatus),
        CheckConstraint("status != 'reversed' OR reversed_reason IS NOT NULL", name="reversed_has_reason"),
        CheckConstraint("qty > 0", name="qty_positive"),
        UniqueConstraint("appointment_id", name="uq_package_session_use_appointment_id"),
    )


class ReceivableFollowup(CreatedAuditMixin, Base):
    __tablename__ = "receivable_followup"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    invoice_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("invoice.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    patient_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("patient.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    channel: Mapped[str] = mapped_column(Text, nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default=ReceivableStatus.OPEN.value)
    next_followup_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    promised_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    promised_paise: Mapped[int | None] = mapped_column(Integer, nullable=True)

    __table_args__ = (
        enum_check("channel", ReceivableChannel),
        enum_check("status", ReceivableStatus),
        CheckConstraint("promised_paise IS NULL OR promised_paise > 0", name="promised_paise_positive"),
        CheckConstraint(
            "status != 'promised' OR (promised_on IS NOT NULL AND promised_paise IS NOT NULL)",
            name="promise_needs_date_and_amount",
        ),
    )


class ConsolidatedInvoice(FullAuditMixin, Base):
    __tablename__ = "consolidated_invoice"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    corporate_account_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("corporate_account.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    period_from: Mapped[date] = mapped_column(Date, nullable=False)
    period_to: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default=ConsolidatedInvoiceStatus.DRAFT.value
    )
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        enum_check("status", ConsolidatedInvoiceStatus),
        CheckConstraint("period_to >= period_from", name="period_to_after_from"),
    )


class ConsolidatedInvoiceItem(CreatedAuditMixin, Base):
    __tablename__ = "consolidated_invoice_item"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    consolidated_invoice_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("consolidated_invoice.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    invoice_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("invoice.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    __table_args__ = (
        UniqueConstraint("invoice_id", name="uq_consolidated_invoice_item_invoice_id"),
    )


class ExpenseCategory(FullAuditMixin, Base):
    __tablename__ = "expense_category"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        enum_check("kind", ExpenseCategoryKind),
        UniqueConstraint("branch_id", "name", name="uq_expense_category_branch_id_name"),
    )


class Expense(FullAuditMixin, Base):
    __tablename__ = "expense"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    category_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("expense_category.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    payee_type: Mapped[str] = mapped_column(Text, nullable=False)
    supplier_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("supplier.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    payee_name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    bill_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    expense_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    tax_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    department_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("department.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default=ExpenseStatus.DRAFT.value)
    approved_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    document_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("document.id", ondelete="RESTRICT"), nullable=True, index=True
    )

    __table_args__ = (
        enum_check("payee_type", PayeeType),
        enum_check("status", ExpenseStatus),
        non_negative_paise_check("amount_paise"),
        non_negative_paise_check("tax_paise"),
    )


class ExpensePayment(FullAuditMixin, Base):
    __tablename__ = "expense_payment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    expense_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("expense.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    business_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    method_value: Mapped[str] = mapped_column(Text, nullable=False)
    reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    paid_by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    paid_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default=ExpensePaymentStatus.VALID.value)
    reversed_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        enum_check("status", ExpensePaymentStatus),
        positive_paise_check("amount_paise"),
    )


class InvoiceWaiver(CreatedAuditMixin, Base):
    """A recorded waiver that lowers an invoice balance. Never deleted; distinct from discounts and credit notes."""

    __tablename__ = "invoice_waiver"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    invoice_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("invoice.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    patient_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("patient.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    reason_value: Mapped[str] = mapped_column(Text, nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    waived_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )

    __table_args__ = (
        positive_paise_check("amount_paise"),
        CheckConstraint("length(trim(reason_value)) > 0", name="reason_value_non_empty"),
    )


class RefundRequest(FullAuditMixin, Base):
    """Refund workflow: requested, approved or rejected, then processed (which posts a `refund` row)."""

    __tablename__ = "refund_request"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    patient_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("patient.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    payment_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("payment.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    credit_note_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("credit_note.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    method_value: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default=RefundRequestStatus.REQUESTED.value)
    requested_by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    decided_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reject_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    processed_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    process_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    refund_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("refund.id", ondelete="RESTRICT"), nullable=True, index=True
    )

    __table_args__ = (
        enum_check("status", RefundRequestStatus),
        positive_paise_check("amount_paise"),
        CheckConstraint(
            "(payment_id IS NOT NULL AND credit_note_id IS NULL) OR (payment_id IS NULL AND credit_note_id IS NOT NULL)",
            name="one_source",
        ),
        CheckConstraint("status != 'processed' OR refund_id IS NOT NULL", name="processed_has_refund"),
    )
