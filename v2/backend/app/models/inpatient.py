"""Domain 3F: Inpatient SQLAlchemy models (8 tables)."""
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
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, FullAuditMixin, utc_now
from app.models.enums import (
    AdmissionStatus,
    HousekeepingStatus,
    NursingTaskStatus,
    ShiftName,
    enum_check,
)


class Ward(FullAuditMixin, Base):
    __tablename__ = "ward"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    ward_type_value: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Room(FullAuditMixin, Base):
    __tablename__ = "room"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ward_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("ward.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)


class Bed(FullAuditMixin, Base):
    __tablename__ = "bed"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ward_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("ward.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    room_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("room.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    code: Mapped[str] = mapped_column(Text, nullable=False)
    housekeeping_status: Mapped[str] = mapped_column(
        Text, nullable=False, default=HousekeepingStatus.READY.value
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        enum_check("housekeeping_status", HousekeepingStatus),
        UniqueConstraint("ward_id", "code", name="uq_bed_ward_id_code"),
    )


class Admission(FullAuditMixin, Base):
    __tablename__ = "admission"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    patient_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("patient.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    episode_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("episode.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    admission_advice_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("admission_advice.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    ordered_by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    admitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    admitted_by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default=AdmissionStatus.ACTIVE.value)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected_stay_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    attendant_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    attendant_phone: Mapped[str | None] = mapped_column(Text, nullable=True)
    insurance_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    discharged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        enum_check("status", AdmissionStatus),
        CheckConstraint("expected_stay_days IS NULL OR expected_stay_days >= 1", name="expected_stay_positive"),
    )


class BedAssignment(FullAuditMixin, Base):
    __tablename__ = "bed_assignment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    admission_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admission.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    bed_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("bed.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    from_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    to_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    by_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        CheckConstraint("to_at IS NULL OR to_at >= from_at", name="to_at_after_from_at"),
        Index(
            "uq_bed_assignment_open_bed",
            "bed_id",
            unique=True,
            sqlite_where=text("to_at IS NULL"),
            postgresql_where=text("to_at IS NULL"),
        ),
        Index(
            "uq_bed_assignment_open_admission",
            "admission_id",
            unique=True,
            sqlite_where=text("to_at IS NULL"),
            postgresql_where=text("to_at IS NULL"),
        ),
    )


class NursingTask(FullAuditMixin, Base):
    __tablename__ = "nursing_task"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    admission_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admission.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    shift: Mapped[str] = mapped_column(Text, nullable=False)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default=NursingTaskStatus.OPEN.value)
    done_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        enum_check("shift", ShiftName),
        enum_check("status", NursingTaskStatus),
    )


class ShiftHandover(FullAuditMixin, Base):
    __tablename__ = "shift_handover"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    admission_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("admission.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    ward_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("ward.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    from_staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    shift: Mapped[str] = mapped_column(Text, nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False)
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    acknowledged_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (enum_check("shift", ShiftName),)


class StaffWard(FullAuditMixin, Base):
    __tablename__ = "staff_ward"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    ward_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("ward.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    from_date: Mapped[date] = mapped_column(Date, nullable=False)
    to_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    __table_args__ = (CheckConstraint("to_date IS NULL OR to_date >= from_date", name="to_date_after_from_date"),)
