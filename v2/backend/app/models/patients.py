"""Domain 3C: Patient & Enquiry SQLAlchemy models (5 tables)."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    false as sql_false,
    func,
    text,
    true as sql_true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAuditMixin, FullAuditMixin, utc_now
from app.models.enums import (
    AllergySeverity,
    BloodGroup,
    MaritalStatus,
    PatientPriority,
    ComplaintStatus,
    EnquiryStatus,
    NoIdBasis,
    PatientStatus,
    Sex,
    enum_check,
)

_AADHAAR_DIGIT_CHECKS = " AND ".join(
    f"substr(id_number_norm, {pos}, 1) BETWEEN '0' AND '9'" for pos in range(1, 13)
)
_AADHAAR_CHECK_SQL = (
    "(id_type_value IS NULL OR lower(id_type_value) != 'aadhaar' "
    f"OR (id_number_norm IS NOT NULL AND length(id_number_norm) = 12 AND {_AADHAAR_DIGIT_CHECKS}))"
)


class Patient(FullAuditMixin, Base):
    __tablename__ = "patient"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    full_name: Mapped[str] = mapped_column(Text, nullable=False)
    date_of_birth: Mapped[date] = mapped_column(Date, nullable=False)
    dob_is_approximate: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sql_false()
    )
    sex: Mapped[str] = mapped_column(Text, nullable=False)
    phone: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    address_line: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(Text, nullable=True)
    state: Mapped[str | None] = mapped_column(Text, nullable=True)
    pincode: Mapped[str | None] = mapped_column(Text, nullable=True)
    home_branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    id_type_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    id_number: Mapped[str | None] = mapped_column(Text, nullable=True)
    id_number_norm: Mapped[str | None] = mapped_column(Text, nullable=True, index=True)
    no_id_basis: Mapped[str | None] = mapped_column(Text, nullable=True)
    dedupe_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    referral_source_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    referred_by: Mapped[str | None] = mapped_column(Text, nullable=True)
    email: Mapped[str | None] = mapped_column(Text, nullable=True)
    blood_group: Mapped[str | None] = mapped_column(Text, nullable=True)
    marital_status: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority: Mapped[str] = mapped_column(
        Text, nullable=False, default=PatientPriority.NORMAL.value, server_default=PatientPriority.NORMAL.value
    )
    referring_doctor: Mapped[str | None] = mapped_column(Text, nullable=True)
    referral_centre: Mapped[str | None] = mapped_column(Text, nullable=True)
    known_conditions: Mapped[str | None] = mapped_column(Text, nullable=True)
    corporate_account_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey(
            "corporate_account.id",
            ondelete="RESTRICT",
            use_alter=True,
            name="fk_patient_corporate_account_id_corporate_account",
        ),
        nullable=True,
        index=True,
    )
    qr_token: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default=PatientStatus.ACTIVE.value)
    deactivated_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    registered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    registered_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )

    __table_args__ = (
        enum_check("sex", Sex),
        enum_check("no_id_basis", NoIdBasis, nullable=True),
        enum_check("status", PatientStatus),
        enum_check("blood_group", BloodGroup, nullable=True),
        enum_check("marital_status", MaritalStatus, nullable=True),
        enum_check("priority", PatientPriority),
        CheckConstraint(
            "id_number_norm IS NOT NULL OR (no_id_basis IS NOT NULL AND dedupe_key IS NOT NULL)",
            name="identity_or_guardian_dedupe_required",
        ),
        CheckConstraint(_AADHAAR_CHECK_SQL, name="aadhaar_12_digits"),
        CheckConstraint("length(qr_token) >= 32", name="qr_token_min_length"),
        Index("ix_patient_lower_full_name", func.lower(full_name)),
        Index(
            "uq_patient_id_type_norm",
            "id_type_value",
            "id_number_norm",
            unique=True,
            sqlite_where=text("id_number_norm IS NOT NULL"),
            postgresql_where=text("id_number_norm IS NOT NULL"),
        ),
        Index(
            "uq_patient_dedupe_key",
            "dedupe_key",
            unique=True,
            sqlite_where=text("dedupe_key IS NOT NULL"),
            postgresql_where=text("dedupe_key IS NOT NULL"),
        ),
    )


class PatientGuardian(FullAuditMixin, Base):
    __tablename__ = "patient_guardian"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    patient_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("patient.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    phone: Mapped[str] = mapped_column(Text, nullable=False)
    relationship_value: Mapped[str] = mapped_column(Text, nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=sql_true()
    )
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deactivated_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )


class PatientAllergy(FullAuditMixin, Base):
    __tablename__ = "patient_allergy"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    patient_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("patient.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    substance: Mapped[str] = mapped_column(Text, nullable=False)
    reaction: Mapped[str | None] = mapped_column(Text, nullable=True)
    severity: Mapped[str] = mapped_column(Text, nullable=False)
    recorded_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (enum_check("severity", AllergySeverity),)


class Enquiry(FullAuditMixin, Base):
    __tablename__ = "enquiry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    phone: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    source_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    need: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default=EnquiryStatus.OPEN.value)
    lost_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    converted_patient_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("patient.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    enquired_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    campaign: Mapped[str | None] = mapped_column(Text, nullable=True)
    enquiry_date: Mapped[date | None] = mapped_column(
        Date, nullable=True, default=lambda: utc_now().date()
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (enum_check("status", EnquiryStatus),)


class EnquiryFollowup(CreatedAuditMixin, Base):
    __tablename__ = "enquiry_followup"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    enquiry_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("enquiry.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    note: Mapped[str] = mapped_column(Text, nullable=False)
    by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )


class PatientFeedback(FullAuditMixin, Base):
    __tablename__ = "patient_feedback"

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
    staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    department_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("department.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    collected_on: Mapped[date] = mapped_column(Date, nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    discontinuation_reason_value: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),
    )


class Complaint(FullAuditMixin, Base):
    __tablename__ = "complaint"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    patient_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("patient.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    raised_on: Mapped[date] = mapped_column(Date, nullable=False)
    category_value: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default=ComplaintStatus.OPEN.value)
    assigned_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (enum_check("status", ComplaintStatus),)
