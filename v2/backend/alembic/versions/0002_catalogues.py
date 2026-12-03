"""0002 catalogue tables.

Revision ID: 0002_catalogues
Revises: 0001_foundation
Create Date: 2026-12-03
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.models.enums import (
    InventoryKind,
    OutcomeDirection,
    ServiceKind,
    ServicePricing,
    VitalKey,
    enum_values,
)

revision = "0002_catalogues"
down_revision = "0001_foundation"
branch_labels = None
depends_on = None


def _in_list(column: str, values: tuple[str, ...]) -> str:
    quoted = ", ".join(f"'{v}'" for v in values)
    return f"{column} IN ({quoted})"


def upgrade() -> None:
    op.create_table(
        "service_item",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("pricing", sa.Text(), nullable=False),
        sa.Column("price_paise", sa.Integer(), nullable=False),
        sa.Column("ward_type_value", sa.Text(), nullable=True),
        sa.Column("tax_enabled", sa.Boolean(), nullable=False),
        sa.Column("tax_basis_points", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("kind != 'bed_day' OR ward_type_value IS NOT NULL", name=op.f("ck_service_item_bed_day_requires_ward_type")),
        sa.CheckConstraint(_in_list("kind", enum_values(ServiceKind)), name=op.f("ck_service_item_kind_enum")),
        sa.CheckConstraint("price_paise >= 0", name=op.f("ck_service_item_price_paise_non_negative")),
        sa.CheckConstraint(_in_list("pricing", enum_values(ServicePricing)), name=op.f("ck_service_item_pricing_enum")),
        sa.CheckConstraint("tax_basis_points >= 0", name=op.f("ck_service_item_tax_basis_points_non_negative")),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_service_item_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_service_item_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_service_item_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_service_item")),
        sa.UniqueConstraint("code", name=op.f("uq_service_item_code")),
    )
    op.create_index(op.f("ix_service_item_branch_id"), "service_item", ["branch_id"], unique=False)
    op.create_index(op.f("ix_service_item_created_by_staff_id"), "service_item", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_service_item_updated_by_staff_id"), "service_item", ["updated_by_staff_id"], unique=False)
    op.create_index(
        "uq_service_item_active_no_ward",
        "service_item",
        ["branch_id", "kind"],
        unique=True,
        sqlite_where=sa.text("is_active = 1 AND ward_type_value IS NULL"),
        postgresql_where=sa.text("is_active IS TRUE AND ward_type_value IS NULL"),
    )
    op.create_index(
        "uq_service_item_active_with_ward",
        "service_item",
        ["branch_id", "kind", "ward_type_value"],
        unique=True,
        sqlite_where=sa.text("is_active = 1 AND ward_type_value IS NOT NULL"),
        postgresql_where=sa.text("is_active IS TRUE AND ward_type_value IS NOT NULL"),
    )

    op.create_table(
        "package",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("sessions_count", sa.Integer(), nullable=False),
        sa.Column("price_paise", sa.Integer(), nullable=False),
        sa.Column("valid_days", sa.Integer(), nullable=False),
        sa.Column("tax_enabled", sa.Boolean(), nullable=False),
        sa.Column("tax_basis_points", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("price_paise >= 0", name=op.f("ck_package_price_paise_non_negative")),
        sa.CheckConstraint("sessions_count >= 1", name=op.f("ck_package_sessions_count_positive")),
        sa.CheckConstraint("tax_basis_points >= 0", name=op.f("ck_package_tax_basis_points_non_negative")),
        sa.CheckConstraint("valid_days >= 1", name=op.f("ck_package_valid_days_positive")),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_package_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_package_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_package_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_package")),
        sa.UniqueConstraint("code", name=op.f("uq_package_code")),
    )
    op.create_index(op.f("ix_package_branch_id"), "package", ["branch_id"], unique=False)
    op.create_index(op.f("ix_package_created_by_staff_id"), "package", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_package_updated_by_staff_id"), "package", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "exercise",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("body_region", sa.Text(), nullable=True),
        sa.Column("instructions", sa.Text(), nullable=True),
        sa.Column("media_document_id", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_exercise_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_exercise_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["media_document_id"], ["document.id"], name=op.f("fk_exercise_media_document_id_document"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_exercise_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_exercise")),
        sa.UniqueConstraint("code", name=op.f("uq_exercise_code")),
    )
    op.create_index(op.f("ix_exercise_branch_id"), "exercise", ["branch_id"], unique=False)
    op.create_index(op.f("ix_exercise_created_by_staff_id"), "exercise", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_exercise_media_document_id"), "exercise", ["media_document_id"], unique=False)
    op.create_index(op.f("ix_exercise_updated_by_staff_id"), "exercise", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "inventory_item",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("unit", sa.Text(), nullable=False),
        sa.Column("reorder_level", sa.Integer(), nullable=False),
        sa.Column("mrp_paise", sa.Integer(), nullable=False),
        sa.Column("tax_enabled", sa.Boolean(), nullable=False),
        sa.Column("tax_basis_points", sa.Integer(), nullable=False),
        sa.Column("requires_prescription", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("kind", enum_values(InventoryKind)), name=op.f("ck_inventory_item_kind_enum")),
        sa.CheckConstraint("mrp_paise >= 0", name=op.f("ck_inventory_item_mrp_paise_non_negative")),
        sa.CheckConstraint("reorder_level >= 0", name=op.f("ck_inventory_item_reorder_level_non_negative")),
        sa.CheckConstraint("tax_basis_points >= 0", name=op.f("ck_inventory_item_tax_basis_points_non_negative")),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_inventory_item_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_inventory_item_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_inventory_item_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_inventory_item")),
        sa.UniqueConstraint("code", name=op.f("uq_inventory_item_code")),
    )
    op.create_index(op.f("ix_inventory_item_branch_id"), "inventory_item", ["branch_id"], unique=False)
    op.create_index(op.f("ix_inventory_item_created_by_staff_id"), "inventory_item", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_inventory_item_updated_by_staff_id"), "inventory_item", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "supplier",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("phone", sa.Text(), nullable=True),
        sa.Column("email", sa.Text(), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_supplier_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_supplier_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_supplier_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_supplier")),
    )
    op.create_index(op.f("ix_supplier_branch_id"), "supplier", ["branch_id"], unique=False)
    op.create_index(op.f("ix_supplier_created_by_staff_id"), "supplier", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_supplier_updated_by_staff_id"), "supplier", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "lab_test",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("group_name", sa.Text(), nullable=True),
        sa.Column("price_paise", sa.Integer(), nullable=False),
        sa.Column("tax_enabled", sa.Boolean(), nullable=False),
        sa.Column("tax_basis_points", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("price_paise >= 0", name=op.f("ck_lab_test_price_paise_non_negative")),
        sa.CheckConstraint("tax_basis_points >= 0", name=op.f("ck_lab_test_tax_basis_points_non_negative")),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_lab_test_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_lab_test_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_lab_test_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_test")),
        sa.UniqueConstraint("code", name=op.f("uq_lab_test_code")),
    )
    op.create_index(op.f("ix_lab_test_branch_id"), "lab_test", ["branch_id"], unique=False)
    op.create_index(op.f("ix_lab_test_created_by_staff_id"), "lab_test", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_lab_test_updated_by_staff_id"), "lab_test", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "lab_test_parameter",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("test_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("unit", sa.Text(), nullable=True),
        sa.Column("ref_low", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("ref_high", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("ref_text", sa.Text(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_lab_test_parameter_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["test_id"], ["lab_test.id"], name=op.f("fk_lab_test_parameter_test_id_lab_test"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_lab_test_parameter_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_test_parameter")),
    )
    op.create_index(op.f("ix_lab_test_parameter_created_by_staff_id"), "lab_test_parameter", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_lab_test_parameter_test_id"), "lab_test_parameter", ["test_id"], unique=False)
    op.create_index(op.f("ix_lab_test_parameter_updated_by_staff_id"), "lab_test_parameter", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "diagnosis",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("body_region", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_diagnosis_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_diagnosis_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_diagnosis")),
    )
    op.create_index(op.f("ix_diagnosis_created_by_staff_id"), "diagnosis", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_diagnosis_updated_by_staff_id"), "diagnosis", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "outcome_measure",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("scale_min", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("scale_max", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("direction", sa.Text(), nullable=False),
        sa.Column("unit", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("direction", enum_values(OutcomeDirection)), name=op.f("ck_outcome_measure_direction_enum")),
        sa.CheckConstraint("scale_min IS NULL OR scale_max IS NULL OR scale_max >= scale_min", name=op.f("ck_outcome_measure_scale_bounds_valid")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_outcome_measure_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_outcome_measure_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outcome_measure")),
        sa.UniqueConstraint("code", name=op.f("uq_outcome_measure_code")),
    )
    op.create_index(op.f("ix_outcome_measure_created_by_staff_id"), "outcome_measure", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_outcome_measure_updated_by_staff_id"), "outcome_measure", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "diagnosis_measure",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("diagnosis_id", sa.Integer(), nullable=False),
        sa.Column("measure_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_diagnosis_measure_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["diagnosis_id"], ["diagnosis.id"], name=op.f("fk_diagnosis_measure_diagnosis_id_diagnosis"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["measure_id"], ["outcome_measure.id"], name=op.f("fk_diagnosis_measure_measure_id_outcome_measure"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_diagnosis_measure")),
        sa.UniqueConstraint("diagnosis_id", "measure_id", name="uq_diagnosis_measure_pair"),
    )
    op.create_index(op.f("ix_diagnosis_measure_created_by_staff_id"), "diagnosis_measure", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_diagnosis_measure_diagnosis_id"), "diagnosis_measure", ["diagnosis_id"], unique=False)
    op.create_index(op.f("ix_diagnosis_measure_measure_id"), "diagnosis_measure", ["measure_id"], unique=False)

    op.create_table(
        "vital_range",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("vital_key", sa.Text(), nullable=False),
        sa.Column("low", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("high", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("age_min_years", sa.Integer(), nullable=False),
        sa.Column("age_max_years", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("age_min_years >= 0 AND age_max_years >= age_min_years", name=op.f("ck_vital_range_age_bounds_valid")),
        sa.CheckConstraint("high >= low", name=op.f("ck_vital_range_range_high_gte_low")),
        sa.CheckConstraint(_in_list("vital_key", enum_values(VitalKey)), name=op.f("ck_vital_range_vital_key_enum")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_vital_range_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_vital_range_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vital_range")),
    )
    op.create_index(op.f("ix_vital_range_created_by_staff_id"), "vital_range", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_vital_range_updated_by_staff_id"), "vital_range", ["updated_by_staff_id"], unique=False)


def downgrade() -> None:
    op.drop_table("vital_range")
    op.drop_table("diagnosis_measure")
    op.drop_table("outcome_measure")
    op.drop_table("diagnosis")
    op.drop_table("lab_test_parameter")
    op.drop_table("lab_test")
    op.drop_table("supplier")
    op.drop_table("inventory_item")
    op.drop_table("exercise")
    op.drop_table("package")
    op.drop_table("service_item")
