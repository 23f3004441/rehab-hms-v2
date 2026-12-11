"""Domain 3H: Pharmacy, Stock & Lab SQLAlchemy models (12 tables)."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAuditMixin, FullAuditMixin, non_negative_paise_check, utc_now
from app.models.enums import (
    ExternalReferralStatus,
    LabFlag,
    LabRequestStatus,
    PrescriptionStatus,
    PurchaseOrderStatus,
    StockMovementReason,
    enum_check,
)


class StockBatch(FullAuditMixin, Base):
    __tablename__ = "stock_batch"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    item_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("inventory_item.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_no: Mapped[str] = mapped_column(Text, nullable=False)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    cost_paise: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (
        non_negative_paise_check("cost_paise"),
        UniqueConstraint("item_id", "batch_no", name="uq_stock_batch_item_batch"),
    )


class StockMovement(CreatedAuditMixin, Base):
    __tablename__ = "stock_movement"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    item_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("inventory_item.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("stock_batch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    qty_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    ref_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    ref_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    __table_args__ = (
        CheckConstraint("qty_delta != 0", name="qty_delta_non_zero"),
        enum_check("reason", StockMovementReason),
    )


class Prescription(FullAuditMixin, Base):
    __tablename__ = "prescription"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    patient_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("patient.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    episode_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("episode.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    prescriber_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default=PrescriptionStatus.PENDING.value)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (enum_check("status", PrescriptionStatus),)


class PrescriptionItem(FullAuditMixin, Base):
    __tablename__ = "prescription_item"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    prescription_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("prescription.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    item_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("inventory_item.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    dose: Mapped[str | None] = mapped_column(Text, nullable=True)
    frequency: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration: Mapped[str | None] = mapped_column(Text, nullable=True)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    qty: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (CheckConstraint("qty > 0", name="qty_positive"),)


class Dispense(CreatedAuditMixin, Base):
    __tablename__ = "dispense"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    prescription_item_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("prescription_item.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    qty: Mapped[int] = mapped_column(Integer, nullable=False)
    batch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("stock_batch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    stock_movement_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("stock_movement.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    dispensed_by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    allergy_override_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (CheckConstraint("qty > 0", name="qty_positive"),)


class PurchaseOrder(FullAuditMixin, Base):
    __tablename__ = "purchase_order"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    supplier_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("supplier.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default=PurchaseOrderStatus.DRAFT.value)
    ordered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (enum_check("status", PurchaseOrderStatus),)


class POLine(FullAuditMixin, Base):
    __tablename__ = "po_line"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    po_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("purchase_order.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    item_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("inventory_item.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    qty_ordered: Mapped[int] = mapped_column(Integer, nullable=False)
    cost_paise: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (
        CheckConstraint("qty_ordered > 0", name="qty_ordered_positive"),
        non_negative_paise_check("cost_paise"),
    )


class GoodsReceipt(CreatedAuditMixin, Base):
    __tablename__ = "goods_receipt"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    po_line_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("po_line.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    qty: Mapped[int] = mapped_column(Integer, nullable=False)
    batch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("stock_batch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    stock_movement_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("stock_movement.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    __table_args__ = (CheckConstraint("qty > 0", name="qty_positive"),)


class LabRequest(FullAuditMixin, Base):
    __tablename__ = "lab_request"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    patient_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("patient.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    episode_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("episode.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    ordered_by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default=LabRequestStatus.REQUESTED.value)
    collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    collected_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (enum_check("status", LabRequestStatus),)


class LabRequestTest(FullAuditMixin, Base):
    __tablename__ = "lab_request_test"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("lab_request.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    test_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("lab_test.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    is_external: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class LabResult(FullAuditMixin, Base):
    __tablename__ = "lab_result"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lab_request_test_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("lab_request_test.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    parameter_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("lab_test_parameter.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    value_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    value_numeric: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    unit_snapshot: Mapped[str | None] = mapped_column(Text, nullable=True)
    ref_low_snapshot: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    ref_high_snapshot: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    flag_snapshot: Mapped[str | None] = mapped_column(Text, nullable=True)
    entered_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    verified_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (enum_check("flag_snapshot", LabFlag, nullable=True),)


class ExternalReferral(FullAuditMixin, Base):
    __tablename__ = "external_referral"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lab_request_test_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("lab_request_test.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    external_lab_name: Mapped[str] = mapped_column(Text, nullable=False)
    diagnostic_centre_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("diagnostic_centre.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default=ExternalReferralStatus.SENT.value)
    report_document_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("document.id", ondelete="RESTRICT"), nullable=True, index=True
    )

    __table_args__ = (enum_check("status", ExternalReferralStatus),)
