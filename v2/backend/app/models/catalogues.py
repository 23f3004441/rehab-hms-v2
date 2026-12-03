"""Domain 3B: Catalogue SQLAlchemy models (11 tables)."""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAuditMixin, FullAuditMixin, non_negative_paise_check
from app.models.enums import (
    InventoryKind,
    OutcomeDirection,
    ServiceKind,
    ServicePricing,
    VitalKey,
    enum_check,
)


class ServiceItem(FullAuditMixin, Base):
    __tablename__ = "service_item"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    pricing: Mapped[str] = mapped_column(Text, nullable=False)
    price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    ward_type_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    tax_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tax_basis_points: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        enum_check("kind", ServiceKind),
        enum_check("pricing", ServicePricing),
        non_negative_paise_check("price_paise"),
        CheckConstraint("tax_basis_points >= 0", name="tax_basis_points_non_negative"),
        CheckConstraint("kind != 'bed_day' OR ward_type_value IS NOT NULL", name="bed_day_requires_ward_type"),
        Index(
            "uq_service_item_active_no_ward",
            "branch_id",
            "kind",
            unique=True,
            sqlite_where=text("is_active = 1 AND ward_type_value IS NULL"),
            postgresql_where=text("is_active IS TRUE AND ward_type_value IS NULL"),
        ),
        Index(
            "uq_service_item_active_with_ward",
            "branch_id",
            "kind",
            "ward_type_value",
            unique=True,
            sqlite_where=text("is_active = 1 AND ward_type_value IS NOT NULL"),
            postgresql_where=text("is_active IS TRUE AND ward_type_value IS NOT NULL"),
        ),
    )


class Package(FullAuditMixin, Base):
    __tablename__ = "package"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    sessions_count: Mapped[int] = mapped_column(Integer, nullable=False)
    price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    valid_days: Mapped[int] = mapped_column(Integer, nullable=False)
    tax_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tax_basis_points: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        CheckConstraint("sessions_count >= 1", name="sessions_count_positive"),
        non_negative_paise_check("price_paise"),
        CheckConstraint("valid_days >= 1", name="valid_days_positive"),
        CheckConstraint("tax_basis_points >= 0", name="tax_basis_points_non_negative"),
    )


class Exercise(FullAuditMixin, Base):
    __tablename__ = "exercise"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    body_region: Mapped[str | None] = mapped_column(Text, nullable=True)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    media_document_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("document.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class InventoryItem(FullAuditMixin, Base):
    __tablename__ = "inventory_item"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    unit: Mapped[str] = mapped_column(Text, nullable=False)
    reorder_level: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    mrp_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tax_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tax_basis_points: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    requires_prescription: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        enum_check("kind", InventoryKind),
        CheckConstraint("reorder_level >= 0", name="reorder_level_non_negative"),
        non_negative_paise_check("mrp_paise"),
        CheckConstraint("tax_basis_points >= 0", name="tax_basis_points_non_negative"),
    )


class Supplier(FullAuditMixin, Base):
    __tablename__ = "supplier"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    phone: Mapped[str | None] = mapped_column(Text, nullable=True)
    email: Mapped[str | None] = mapped_column(Text, nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class LabTest(FullAuditMixin, Base):
    __tablename__ = "lab_test"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    group_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    tax_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tax_basis_points: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        non_negative_paise_check("price_paise"),
        CheckConstraint("tax_basis_points >= 0", name="tax_basis_points_non_negative"),
    )


class LabTestParameter(FullAuditMixin, Base):
    __tablename__ = "lab_test_parameter"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    test_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("lab_test.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    unit: Mapped[str | None] = mapped_column(Text, nullable=True)
    ref_low: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    ref_high: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    ref_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Diagnosis(FullAuditMixin, Base):
    __tablename__ = "diagnosis"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    body_region: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class OutcomeMeasure(FullAuditMixin, Base):
    __tablename__ = "outcome_measure"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    scale_min: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    scale_max: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    direction: Mapped[str] = mapped_column(Text, nullable=False)
    unit: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        enum_check("direction", OutcomeDirection),
        CheckConstraint("scale_min IS NULL OR scale_max IS NULL OR scale_max >= scale_min", name="scale_bounds_valid"),
    )


class DiagnosisMeasure(CreatedAuditMixin, Base):
    __tablename__ = "diagnosis_measure"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    diagnosis_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("diagnosis.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    measure_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("outcome_measure.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    __table_args__ = (UniqueConstraint("diagnosis_id", "measure_id", name="uq_diagnosis_measure_pair"),)


class VitalRange(FullAuditMixin, Base):
    __tablename__ = "vital_range"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    vital_key: Mapped[str] = mapped_column(Text, nullable=False)
    low: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    high: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    age_min_years: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    age_max_years: Mapped[int] = mapped_column(Integer, nullable=False, default=150)

    __table_args__ = (
        enum_check("vital_key", VitalKey),
        CheckConstraint("high >= low", name="range_high_gte_low"),
        CheckConstraint("age_min_years >= 0 AND age_max_years >= age_min_years", name="age_bounds_valid"),
    )
