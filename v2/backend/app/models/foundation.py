"""Domain 3A: Foundation SQLAlchemy models (17 tables)."""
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
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAuditMixin, FullAuditMixin, utc_now
from app.models.enums import (
    DocumentKind,
    EmploymentType,
    PermissionKind,
    PermissionLevel,
    RefListKey,
    StaffStatus,
    enum_check,
)


class Staff(FullAuditMixin, Base):
    __tablename__ = "staff"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    full_name: Mapped[str] = mapped_column(Text, nullable=False)
    phone: Mapped[str | None] = mapped_column(Text, nullable=True, index=True)
    email: Mapped[str | None] = mapped_column(Text, nullable=True)
    designation: Mapped[str | None] = mapped_column(Text, nullable=True)
    registration_no: Mapped[str | None] = mapped_column(Text, nullable=True)
    joined_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    department_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey(
            "department.id",
            ondelete="RESTRICT",
            use_alter=True,
            name="fk_staff_department_id_department",
        ),
        nullable=True,
        index=True,
    )
    employment_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    weekly_off: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default=StaffStatus.ACTIVE.value)
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deactivated_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        enum_check("status", StaffStatus),
        enum_check("employment_type", EmploymentType, nullable=True),
        Index("ix_staff_lower_full_name", func.lower(full_name)),
        Index("ix_staff_status", "status"),
    )


class Branch(FullAuditMixin, Base):
    __tablename__ = "branch"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone: Mapped[str | None] = mapped_column(Text, nullable=True)
    email: Mapped[str | None] = mapped_column(Text, nullable=True)
    timezone: Mapped[str] = mapped_column(Text, nullable=False, default="Asia/Kolkata")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Department(FullAuditMixin, Base):
    __tablename__ = "department"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (UniqueConstraint("branch_id", "name", name="uq_department_branch_id_name"),)


class Setting(FullAuditMixin, Base):
    __tablename__ = "setting"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    key: Mapped[str] = mapped_column(Text, nullable=False)
    value_json: Mapped[Any | None] = mapped_column(JSON, nullable=True)

    __table_args__ = (UniqueConstraint("branch_id", "key", name="uq_setting_branch_id_key"),)


class Holiday(FullAuditMixin, Base):
    __tablename__ = "holiday"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    holiday_date: Mapped[date] = mapped_column(Date, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (UniqueConstraint("branch_id", "holiday_date", name="uq_holiday_branch_id_holiday_date"),)


class StaffBranch(CreatedAuditMixin, Base):
    __tablename__ = "staff_branch"

    staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), primary_key=True, index=True
    )
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), primary_key=True, index=True
    )


class UserAccount(FullAuditMixin, Base):
    __tablename__ = "user_account"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    username: Mapped[str] = mapped_column(Text, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failed_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint("failed_attempts >= 0", name="failed_attempts_non_negative"),
        Index("uq_user_account_username_lower", func.lower(username), unique=True),
    )


class AuthSession(CreatedAuditMixin, Base):
    __tablename__ = "auth_session"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_account_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("user_account.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    ip: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (CheckConstraint("expires_at > issued_at", name="expires_after_issued"),)


class Permission(FullAuditMixin, Base):
    __tablename__ = "permission"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    area: Mapped[str] = mapped_column(Text, nullable=False)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    max_level: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (
        enum_check("kind", PermissionKind),
        enum_check("max_level", PermissionLevel),
    )


class Role(FullAuditMixin, Base):
    __tablename__ = "role"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class RolePermission(FullAuditMixin, Base):
    __tablename__ = "role_permission"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    role_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("role.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    permission_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("permission.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    level: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (
        enum_check("level", PermissionLevel),
        UniqueConstraint("role_id", "permission_id", name="uq_role_permission_role_id_permission_id"),
    )


class StaffRole(CreatedAuditMixin, Base):
    __tablename__ = "staff_role"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    role_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("role.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    __table_args__ = (UniqueConstraint("staff_id", "role_id", name="uq_staff_role_staff_id_role_id"),)


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now())
    staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    user_account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("user_account.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    branch_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    action: Mapped[str] = mapped_column(Text, nullable=False)
    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    patient_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("patient.id", ondelete="RESTRICT", use_alter=True, name="fk_audit_log_patient_id_patient"),
        nullable=True,
    )
    episode_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("episode.id", ondelete="RESTRICT", use_alter=True, name="fk_audit_log_episode_id_episode"),
        nullable=True,
    )
    before_json: Mapped[Any | None] = mapped_column(JSON, nullable=True)
    after_json: Mapped[Any | None] = mapped_column(JSON, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_audit_log_patient_id", "patient_id"),
        Index("ix_audit_log_episode_id", "episode_id"),
        Index("ix_audit_log_entity", "entity_type", "entity_id"),
        Index("ix_audit_log_at", "at"),
    )


class CodeCounter(Base):
    __tablename__ = "code_counter"

    prefix: Mapped[str] = mapped_column(Text, primary_key=True)
    next_value: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __table_args__ = (CheckConstraint("next_value >= 1", name="next_value_positive"),)


class RefItem(FullAuditMixin, Base):
    __tablename__ = "ref_item"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    list_key: Mapped[str] = mapped_column(Text, nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        enum_check("list_key", RefListKey),
        UniqueConstraint("list_key", "value", name="uq_ref_item_list_key_value"),
    )


class AutocorrectEntry(FullAuditMixin, Base):
    __tablename__ = "autocorrect_entry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    branch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("branch.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    typed: Mapped[str] = mapped_column(Text, nullable=False)
    replacement: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (UniqueConstraint("branch_id", "typed", name="uq_autocorrect_entry_branch_id_typed"),)


class Notification(Base):
    __tablename__ = "notification"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    staff_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    entity_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (Index("ix_notification_staff_read", "staff_id", "read_at"),)


class Document(FullAuditMixin, Base):
    __tablename__ = "document"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    patient_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("patient.id", ondelete="RESTRICT", use_alter=True, name="fk_document_patient_id_patient"),
        nullable=True,
        index=True,
    )
    episode_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("episode.id", ondelete="RESTRICT", use_alter=True, name="fk_document_episode_id_episode"),
        nullable=True,
        index=True,
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    filename: Mapped[str] = mapped_column(Text, nullable=False)
    mime: Mapped[str] = mapped_column(Text, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_key: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(Text, nullable=False)
    uploaded_by_staff_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("staff.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        enum_check("kind", DocumentKind),
        CheckConstraint("size_bytes >= 0", name="size_bytes_non_negative"),
    )
