"""Domain 3B: Catalogue SQLAlchemy models (11 tables)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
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
    EquipmentStatus,
    InventoryKind,
    SampleType,
    OutcomeDirection,
    PackageKind,
    PackagePeriod,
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
    department_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("department.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    category_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    session_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    effective_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    tax_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tax_basis_points: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        enum_check("kind", ServiceKind),
        enum_check("pricing", ServicePricing),
        non_negative_paise_check("price_paise"),
        CheckConstraint("tax_basis_points >= 0", name="tax_basis_points_non_negative"),
        CheckConstraint(
            "session_minutes IS NULL OR session_minutes > 0",
            name="session_minutes_positive",
        ),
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
    department_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("department.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    kind: Mapped[str] = mapped_column(
        Text, nullable=False, default=PackageKind.FIXED_SESSIONS.value, server_default=text("'fixed_sessions'")
    )
    period: Mapped[str | None] = mapped_column(Text, nullable=True)
    sessions_per_period: Mapped[int | None] = mapped_column(Integer, nullable=True)

    __table_args__ = (
        enum_check("kind", PackageKind),
        enum_check("period", PackagePeriod, nullable=True),
        CheckConstraint("sessions_count >= 1", name="sessions_count_positive"),
        non_negative_paise_check("price_paise"),
        CheckConstraint("valid_days >= 1", name="valid_days_positive"),
        CheckConstraint("tax_basis_points >= 0", name="tax_basis_points_non_negative"),
        CheckConstraint(
            "sessions_per_period IS NULL OR sessions_per_period > 0",
            name="sessions_per_period_positive",
        ),
        CheckConstraint(
            "kind != 'membership' OR period IS NOT NULL",
            name="membership_requires_period",
        ),
    )


class ServiceRate(CreatedAuditMixin, Base):
    __tablename__ = "service_rate"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    service_item_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("service_item.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    branch_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    department_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("department.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    therapist_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        non_negative_paise_check("price_paise"),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_to_after_from",
        ),
        UniqueConstraint(
            "service_item_id",
            "branch_id",
            "department_id",
            "therapist_staff_id",
            "effective_from",
            name="uq_service_rate_scope_effective",
        ),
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
    default_sets: Mapped[int | None] = mapped_column(Integer, nullable=True)
    default_reps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        CheckConstraint("default_sets IS NULL OR (default_sets BETWEEN 1 AND 50)", name="default_sets_range"),
        CheckConstraint("default_reps IS NULL OR (default_reps BETWEEN 1 AND 500)", name="default_reps_range"),
    )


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
    serial_number: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_service_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    next_service_due: Mapped[date | None] = mapped_column(Date, nullable=True)
    equipment_status: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        enum_check("kind", InventoryKind),
        enum_check("equipment_status", EquipmentStatus, nullable=True),
        CheckConstraint(
            "kind = 'equipment' OR (serial_number IS NULL AND last_service_date IS NULL "
            "AND next_service_due IS NULL AND equipment_status IS NULL)",
            name="equipment_fields_only_for_equipment",
        ),
        CheckConstraint(
            "next_service_due IS NULL OR last_service_date IS NULL OR next_service_due >= last_service_date",
            name="next_service_after_last",
        ),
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
    sample_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    fasting_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("0"))
    turnaround_hours: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        non_negative_paise_check("price_paise"),
        CheckConstraint("tax_basis_points >= 0", name="tax_basis_points_non_negative"),
        enum_check("sample_type", SampleType, nullable=True),
        CheckConstraint("turnaround_hours IS NULL OR (turnaround_hours BETWEEN 1 AND 2160)", name="turnaround_hours_range"),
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
    version: Mapped[str] = mapped_column(Text, nullable=False, default="1", server_default="1")
    uses_region: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("0"))
    uses_side: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("0"))
    uses_movement: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("0"))
    keywords: Mapped[str | None] = mapped_column(Text, nullable=True)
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


class PackageService(CreatedAuditMixin, Base):
    """Services a package covers (a visit for any listed service consumes one session)."""

    __tablename__ = "package_service"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    package_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("package.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    service_item_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("service_item.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    __table_args__ = (UniqueConstraint("package_id", "service_item_id", name="uq_package_service_package_id_service_item_id"),)


class DiagnosticCentre(FullAuditMixin, Base):
    """External diagnostic centre catalogue (used by lab referrals in the Lab phase)."""

    __tablename__ = "diagnostic_centre"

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
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class TherapyTemplate(FullAuditMixin, Base):
    """Saved session note template (used when recording sessions)."""

    __tablename__ = "therapy_template"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    body_region: Mapped[str | None] = mapped_column(Text, nullable=True)
    note_text: Mapped[str] = mapped_column(Text, nullable=False)
    modalities: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (CheckConstraint("length(trim(note_text)) > 0", name="note_text_non_empty"),)


class TherapyTemplateExercise(CreatedAuditMixin, Base):
    __tablename__ = "therapy_template_exercise"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    template_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("therapy_template.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    exercise_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("exercise.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    sets: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (
        UniqueConstraint("template_id", "exercise_id", name="uq_therapy_template_exercise_pair"),
        CheckConstraint("sets IS NULL OR (sets BETWEEN 1 AND 50)", name="sets_range"),
        CheckConstraint("reps IS NULL OR (reps BETWEEN 1 AND 500)", name="reps_range"),
    )
