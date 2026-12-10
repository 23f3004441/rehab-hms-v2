"""0001 foundation tables.

Revision ID: 0001_foundation
Revises:
Create Date: 2026-12-03
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.models.enums import (
    DocumentKind,
    PermissionKind,
    PermissionLevel,
    RefListKey,
    StaffStatus,
    enum_values,
)

revision = "0001_foundation"
down_revision = None
branch_labels = None
depends_on = None


# Frozen at the 0001 definition so later enum additions never rewrite history (0013 widens it).
_REF_LIST_KEYS_0001 = (
    "referral_source",
    "payment_method",
    "insurance_provider",
    "id_type",
    "guardian_relationship",
    "ward_type",
    "leave_type",
)


def _in_list(column: str, values: tuple[str, ...]) -> str:
    quoted = ", ".join(f"'{v}'" for v in values)
    return f"{column} IN ({quoted})"


def upgrade() -> None:
    op.create_table(
        "staff",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("full_name", sa.Text(), nullable=False),
        sa.Column("phone", sa.Text(), nullable=True),
        sa.Column("email", sa.Text(), nullable=True),
        sa.Column("designation", sa.Text(), nullable=True),
        sa.Column("registration_no", sa.Text(), nullable=True),
        sa.Column("joined_on", sa.Date(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deactivated_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("status", enum_values(StaffStatus)), name=op.f("ck_staff_status_enum")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_staff_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_staff_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_staff")),
        sa.UniqueConstraint("code", name=op.f("uq_staff_code")),
    )
    op.create_index(op.f("ix_staff_created_by_staff_id"), "staff", ["created_by_staff_id"], unique=False)
    op.create_index("ix_staff_lower_full_name", "staff", [sa.text("lower(full_name)")], unique=False)
    op.create_index(op.f("ix_staff_phone"), "staff", ["phone"], unique=False)
    op.create_index("ix_staff_status", "staff", ["status"], unique=False)
    op.create_index(op.f("ix_staff_updated_by_staff_id"), "staff", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "branch",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("phone", sa.Text(), nullable=True),
        sa.Column("email", sa.Text(), nullable=True),
        sa.Column("timezone", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_branch_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_branch_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_branch")),
        sa.UniqueConstraint("code", name=op.f("uq_branch_code")),
    )
    op.create_index(op.f("ix_branch_created_by_staff_id"), "branch", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_branch_updated_by_staff_id"), "branch", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "code_counter",
        sa.Column("prefix", sa.Text(), nullable=False),
        sa.Column("next_value", sa.Integer(), nullable=False),
        sa.CheckConstraint("next_value >= 1", name=op.f("ck_code_counter_next_value_positive")),
        sa.PrimaryKeyConstraint("prefix", name=op.f("pk_code_counter")),
    )

    op.create_table(
        "permission",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("area", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("max_level", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("kind", enum_values(PermissionKind)), name=op.f("ck_permission_kind_enum")),
        sa.CheckConstraint(_in_list("max_level", enum_values(PermissionLevel)), name=op.f("ck_permission_max_level_enum")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_permission_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_permission_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_permission")),
        sa.UniqueConstraint("key", name=op.f("uq_permission_key")),
    )
    op.create_index(op.f("ix_permission_created_by_staff_id"), "permission", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_permission_updated_by_staff_id"), "permission", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "role",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_system", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_role_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_role_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_role")),
        sa.UniqueConstraint("name", name=op.f("uq_role_name")),
    )
    op.create_index(op.f("ix_role_created_by_staff_id"), "role", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_role_updated_by_staff_id"), "role", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "ref_item",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("list_key", sa.Text(), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("list_key", _REF_LIST_KEYS_0001), name=op.f("ck_ref_item_list_key_enum")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_ref_item_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_ref_item_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ref_item")),
        sa.UniqueConstraint("list_key", "value", name="uq_ref_item_list_key_value"),
    )
    op.create_index(op.f("ix_ref_item_created_by_staff_id"), "ref_item", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_ref_item_updated_by_staff_id"), "ref_item", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "setting",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("value_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_setting_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_setting_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_setting_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_setting")),
        sa.UniqueConstraint("branch_id", "key", name="uq_setting_branch_id_key"),
    )
    op.create_index(op.f("ix_setting_branch_id"), "setting", ["branch_id"], unique=False)
    op.create_index(op.f("ix_setting_created_by_staff_id"), "setting", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_setting_updated_by_staff_id"), "setting", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "holiday",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("holiday_date", sa.Date(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_holiday_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_holiday_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_holiday_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_holiday")),
        sa.UniqueConstraint("branch_id", "holiday_date", name="uq_holiday_branch_id_holiday_date"),
    )
    op.create_index(op.f("ix_holiday_branch_id"), "holiday", ["branch_id"], unique=False)
    op.create_index(op.f("ix_holiday_created_by_staff_id"), "holiday", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_holiday_updated_by_staff_id"), "holiday", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "staff_branch",
        sa.Column("staff_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_staff_branch_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_staff_branch_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["staff_id"], ["staff.id"], name=op.f("fk_staff_branch_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("staff_id", "branch_id", name=op.f("pk_staff_branch")),
    )
    op.create_index(op.f("ix_staff_branch_branch_id"), "staff_branch", ["branch_id"], unique=False)
    op.create_index(op.f("ix_staff_branch_created_by_staff_id"), "staff_branch", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_staff_branch_staff_id"), "staff_branch", ["staff_id"], unique=False)

    op.create_table(
        "user_account",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("staff_id", sa.Integer(), nullable=False),
        sa.Column("username", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("must_change_password", sa.Boolean(), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failed_attempts", sa.Integer(), nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("failed_attempts >= 0", name=op.f("ck_user_account_failed_attempts_non_negative")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_user_account_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["staff_id"], ["staff.id"], name=op.f("fk_user_account_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_user_account_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_account")),
        sa.UniqueConstraint("staff_id", name=op.f("uq_user_account_staff_id")),
    )
    op.create_index(op.f("ix_user_account_created_by_staff_id"), "user_account", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_user_account_updated_by_staff_id"), "user_account", ["updated_by_staff_id"], unique=False)
    op.create_index("uq_user_account_username_lower", "user_account", [sa.text("lower(username)")], unique=True)

    op.create_table(
        "auth_session",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_account_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("ip", sa.Text(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("expires_at > issued_at", name=op.f("ck_auth_session_expires_after_issued")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_auth_session_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["revoked_by_staff_id"], ["staff.id"], name=op.f("fk_auth_session_revoked_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_account_id"], ["user_account.id"], name=op.f("fk_auth_session_user_account_id_user_account"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_auth_session")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_auth_session_token_hash")),
    )
    op.create_index(op.f("ix_auth_session_created_by_staff_id"), "auth_session", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_auth_session_revoked_by_staff_id"), "auth_session", ["revoked_by_staff_id"], unique=False)
    op.create_index(op.f("ix_auth_session_user_account_id"), "auth_session", ["user_account_id"], unique=False)

    op.create_table(
        "role_permission",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("permission_id", sa.Integer(), nullable=False),
        sa.Column("level", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("level", enum_values(PermissionLevel)), name=op.f("ck_role_permission_level_enum")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_role_permission_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["permission_id"], ["permission.id"], name=op.f("fk_role_permission_permission_id_permission"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["role_id"], ["role.id"], name=op.f("fk_role_permission_role_id_role"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_role_permission_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_role_permission")),
        sa.UniqueConstraint("role_id", "permission_id", name="uq_role_permission_role_id_permission_id"),
    )
    op.create_index(op.f("ix_role_permission_created_by_staff_id"), "role_permission", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_role_permission_permission_id"), "role_permission", ["permission_id"], unique=False)
    op.create_index(op.f("ix_role_permission_role_id"), "role_permission", ["role_id"], unique=False)
    op.create_index(op.f("ix_role_permission_updated_by_staff_id"), "role_permission", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "staff_role",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("staff_id", sa.Integer(), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_staff_role_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["role_id"], ["role.id"], name=op.f("fk_staff_role_role_id_role"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["staff_id"], ["staff.id"], name=op.f("fk_staff_role_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_staff_role")),
        sa.UniqueConstraint("staff_id", "role_id", name="uq_staff_role_staff_id_role_id"),
    )
    op.create_index(op.f("ix_staff_role_created_by_staff_id"), "staff_role", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_staff_role_role_id"), "staff_role", ["role_id"], unique=False)
    op.create_index(op.f("ix_staff_role_staff_id"), "staff_role", ["staff_id"], unique=False)

    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("staff_id", sa.Integer(), nullable=True),
        sa.Column("user_account_id", sa.Integer(), nullable=True),
        sa.Column("branch_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("entity_type", sa.Text(), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=True),
        sa.Column("patient_id", sa.Integer(), nullable=True),
        sa.Column("episode_id", sa.Integer(), nullable=True),
        sa.Column("before_json", sa.JSON(), nullable=True),
        sa.Column("after_json", sa.JSON(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("ip", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_audit_log_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["staff_id"], ["staff.id"], name=op.f("fk_audit_log_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_account_id"], ["user_account.id"], name=op.f("fk_audit_log_user_account_id_user_account"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_log")),
    )
    op.create_index("ix_audit_log_at", "audit_log", ["at"], unique=False)
    op.create_index(op.f("ix_audit_log_branch_id"), "audit_log", ["branch_id"], unique=False)
    op.create_index("ix_audit_log_entity", "audit_log", ["entity_type", "entity_id"], unique=False)
    op.create_index("ix_audit_log_episode_id", "audit_log", ["episode_id"], unique=False)
    op.create_index("ix_audit_log_patient_id", "audit_log", ["patient_id"], unique=False)
    op.create_index(op.f("ix_audit_log_staff_id"), "audit_log", ["staff_id"], unique=False)
    op.create_index(op.f("ix_audit_log_user_account_id"), "audit_log", ["user_account_id"], unique=False)

    op.create_table(
        "autocorrect_entry",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("typed", sa.Text(), nullable=False),
        sa.Column("replacement", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_autocorrect_entry_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_autocorrect_entry_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_autocorrect_entry_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_autocorrect_entry")),
        sa.UniqueConstraint("branch_id", "typed", name="uq_autocorrect_entry_branch_id_typed"),
    )
    op.create_index(op.f("ix_autocorrect_entry_branch_id"), "autocorrect_entry", ["branch_id"], unique=False)
    op.create_index(op.f("ix_autocorrect_entry_created_by_staff_id"), "autocorrect_entry", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_autocorrect_entry_updated_by_staff_id"), "autocorrect_entry", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "notification",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("staff_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("entity_type", sa.Text(), nullable=True),
        sa.Column("entity_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["staff_id"], ["staff.id"], name=op.f("fk_notification_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notification")),
    )
    op.create_index(op.f("ix_notification_staff_id"), "notification", ["staff_id"], unique=False)
    op.create_index("ix_notification_staff_read", "notification", ["staff_id", "read_at"], unique=False)

    op.create_table(
        "document",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=True),
        sa.Column("episode_id", sa.Integer(), nullable=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("filename", sa.Text(), nullable=False),
        sa.Column("mime", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("uploaded_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("kind", enum_values(DocumentKind)), name=op.f("ck_document_kind_enum")),
        sa.CheckConstraint("size_bytes >= 0", name=op.f("ck_document_size_bytes_non_negative")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_document_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_document_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["uploaded_by_staff_id"], ["staff.id"], name=op.f("fk_document_uploaded_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document")),
    )
    op.create_index(op.f("ix_document_created_by_staff_id"), "document", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_document_episode_id"), "document", ["episode_id"], unique=False)
    op.create_index(op.f("ix_document_patient_id"), "document", ["patient_id"], unique=False)
    op.create_index(op.f("ix_document_updated_by_staff_id"), "document", ["updated_by_staff_id"], unique=False)
    op.create_index(op.f("ix_document_uploaded_by_staff_id"), "document", ["uploaded_by_staff_id"], unique=False)


def downgrade() -> None:
    op.drop_table("document")
    op.drop_table("notification")
    op.drop_table("autocorrect_entry")
    op.drop_table("audit_log")
    op.drop_table("staff_role")
    op.drop_table("role_permission")
    op.drop_table("auth_session")
    op.drop_table("user_account")
    op.drop_table("staff_branch")
    op.drop_table("holiday")
    op.drop_table("setting")
    op.drop_table("ref_item")
    op.drop_table("role")
    op.drop_table("permission")
    op.drop_table("code_counter")
    op.drop_table("branch")
    op.drop_table("staff")
