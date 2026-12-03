"""Domain 3G: Billing SQLAlchemy models (8 tables)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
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
    DayCloseStatus,
    InvoiceKind,
    InvoiceSourceType,
    InvoiceStatus,
    PaymentKind,
    PaymentStatus,
    enum_check,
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
    tax_basis_points: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tax_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    line_total_paise: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (
        enum_check("source_type", InvoiceSourceType),
        CheckConstraint("qty > 0", name="qty_positive"),
        non_negative_paise_check("unit_price_paise"),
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
    patient_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("patient.id", ondelete="RESTRICT"), nullable=False, index=True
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
    received_by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    __table_args__ = (
        enum_check("kind", PaymentKind),
        enum_check("status", PaymentStatus),
        positive_paise_check("amount_paise"),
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
    status: Mapped[str] = mapped_column(Text, nullable=False, default=DayCloseStatus.CLOSED.value)
    reopened_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    reopened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reopen_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        enum_check("status", DayCloseStatus),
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
