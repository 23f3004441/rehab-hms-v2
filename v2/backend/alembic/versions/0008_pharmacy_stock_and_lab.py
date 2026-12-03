"""0008 pharmacy, stock and lab tables.

Revision ID: 0008_pharmacy_stock_and_lab
Revises: 0007_billing
Create Date: 2026-12-03
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.models.enums import (
    ExternalReferralStatus,
    LabFlag,
    LabRequestStatus,
    PrescriptionStatus,
    PurchaseOrderStatus,
    StockMovementReason,
    enum_values,
)

revision = "0008_pharmacy_stock_and_lab"
down_revision = "0007_billing"
branch_labels = None
depends_on = None


def _in_list(column: str, values: tuple[str, ...], *, nullable: bool = False) -> str:
    quoted = ", ".join(f"'{v}'" for v in values)
    expr = f"{column} IN ({quoted})"
    return f"({column} IS NULL OR {expr})" if nullable else expr


def upgrade() -> None:
    op.create_table(
        "stock_batch",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("batch_no", sa.Text(), nullable=False),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("cost_paise", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("cost_paise >= 0", name=op.f("ck_stock_batch_cost_paise_non_negative")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_stock_batch_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["item_id"], ["inventory_item.id"], name=op.f("fk_stock_batch_item_id_inventory_item"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_stock_batch_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_batch")),
        sa.UniqueConstraint("item_id", "batch_no", name="uq_stock_batch_item_batch"),
    )
    op.create_index(op.f("ix_stock_batch_created_by_staff_id"), "stock_batch", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_stock_batch_item_id"), "stock_batch", ["item_id"], unique=False)
    op.create_index(op.f("ix_stock_batch_updated_by_staff_id"), "stock_batch", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "stock_movement",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("qty_delta", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("ref_type", sa.Text(), nullable=True),
        sa.Column("ref_id", sa.Integer(), nullable=True),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("by_staff_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("qty_delta != 0", name=op.f("ck_stock_movement_qty_delta_non_zero")),
        sa.CheckConstraint(_in_list("reason", enum_values(StockMovementReason)), name=op.f("ck_stock_movement_reason_enum")),
        sa.ForeignKeyConstraint(["batch_id"], ["stock_batch.id"], name=op.f("fk_stock_movement_batch_id_stock_batch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["by_staff_id"], ["staff.id"], name=op.f("fk_stock_movement_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_stock_movement_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["item_id"], ["inventory_item.id"], name=op.f("fk_stock_movement_item_id_inventory_item"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_movement")),
    )
    op.create_index(op.f("ix_stock_movement_batch_id"), "stock_movement", ["batch_id"], unique=False)
    op.create_index(op.f("ix_stock_movement_by_staff_id"), "stock_movement", ["by_staff_id"], unique=False)
    op.create_index(op.f("ix_stock_movement_created_by_staff_id"), "stock_movement", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_stock_movement_item_id"), "stock_movement", ["item_id"], unique=False)

    op.create_table(
        "prescription",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("episode_id", sa.Integer(), nullable=True),
        sa.Column("prescriber_staff_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("status", enum_values(PrescriptionStatus)), name=op.f("ck_prescription_status_enum")),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_prescription_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_prescription_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episode.id"], name=op.f("fk_prescription_episode_id_episode"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patient.id"], name=op.f("fk_prescription_patient_id_patient"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["prescriber_staff_id"], ["staff.id"], name=op.f("fk_prescription_prescriber_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_prescription_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_prescription")),
        sa.UniqueConstraint("code", name=op.f("uq_prescription_code")),
    )
    op.create_index(op.f("ix_prescription_branch_id"), "prescription", ["branch_id"], unique=False)
    op.create_index(op.f("ix_prescription_created_by_staff_id"), "prescription", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_prescription_episode_id"), "prescription", ["episode_id"], unique=False)
    op.create_index(op.f("ix_prescription_patient_id"), "prescription", ["patient_id"], unique=False)
    op.create_index(op.f("ix_prescription_prescriber_staff_id"), "prescription", ["prescriber_staff_id"], unique=False)
    op.create_index(op.f("ix_prescription_updated_by_staff_id"), "prescription", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "prescription_item",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("prescription_id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("dose", sa.Text(), nullable=True),
        sa.Column("frequency", sa.Text(), nullable=True),
        sa.Column("duration", sa.Text(), nullable=True),
        sa.Column("instructions", sa.Text(), nullable=True),
        sa.Column("qty", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("qty > 0", name=op.f("ck_prescription_item_qty_positive")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_prescription_item_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["item_id"], ["inventory_item.id"], name=op.f("fk_prescription_item_item_id_inventory_item"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["prescription_id"], ["prescription.id"], name=op.f("fk_prescription_item_prescription_id_prescription"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_prescription_item_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_prescription_item")),
    )
    op.create_index(op.f("ix_prescription_item_created_by_staff_id"), "prescription_item", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_prescription_item_item_id"), "prescription_item", ["item_id"], unique=False)
    op.create_index(op.f("ix_prescription_item_prescription_id"), "prescription_item", ["prescription_id"], unique=False)
    op.create_index(op.f("ix_prescription_item_updated_by_staff_id"), "prescription_item", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "dispense",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("prescription_item_id", sa.Integer(), nullable=False),
        sa.Column("qty", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("stock_movement_id", sa.Integer(), nullable=False),
        sa.Column("dispensed_by_staff_id", sa.Integer(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("allergy_override_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("qty > 0", name=op.f("ck_dispense_qty_positive")),
        sa.ForeignKeyConstraint(["batch_id"], ["stock_batch.id"], name=op.f("fk_dispense_batch_id_stock_batch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_dispense_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["dispensed_by_staff_id"], ["staff.id"], name=op.f("fk_dispense_dispensed_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["prescription_item_id"], ["prescription_item.id"], name=op.f("fk_dispense_prescription_item_id_prescription_item"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["stock_movement_id"], ["stock_movement.id"], name=op.f("fk_dispense_stock_movement_id_stock_movement"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dispense")),
    )
    op.create_index(op.f("ix_dispense_batch_id"), "dispense", ["batch_id"], unique=False)
    op.create_index(op.f("ix_dispense_created_by_staff_id"), "dispense", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_dispense_dispensed_by_staff_id"), "dispense", ["dispensed_by_staff_id"], unique=False)
    op.create_index(op.f("ix_dispense_prescription_item_id"), "dispense", ["prescription_item_id"], unique=False)
    op.create_index(op.f("ix_dispense_stock_movement_id"), "dispense", ["stock_movement_id"], unique=False)

    op.create_table(
        "purchase_order",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("supplier_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("ordered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("status", enum_values(PurchaseOrderStatus)), name=op.f("ck_purchase_order_status_enum")),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_purchase_order_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_purchase_order_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["supplier_id"], ["supplier.id"], name=op.f("fk_purchase_order_supplier_id_supplier"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_purchase_order_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_order")),
        sa.UniqueConstraint("code", name=op.f("uq_purchase_order_code")),
    )
    op.create_index(op.f("ix_purchase_order_branch_id"), "purchase_order", ["branch_id"], unique=False)
    op.create_index(op.f("ix_purchase_order_created_by_staff_id"), "purchase_order", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_purchase_order_supplier_id"), "purchase_order", ["supplier_id"], unique=False)
    op.create_index(op.f("ix_purchase_order_updated_by_staff_id"), "purchase_order", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "po_line",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("po_id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("qty_ordered", sa.Integer(), nullable=False),
        sa.Column("cost_paise", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("cost_paise >= 0", name=op.f("ck_po_line_cost_paise_non_negative")),
        sa.CheckConstraint("qty_ordered > 0", name=op.f("ck_po_line_qty_ordered_positive")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_po_line_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["item_id"], ["inventory_item.id"], name=op.f("fk_po_line_item_id_inventory_item"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["po_id"], ["purchase_order.id"], name=op.f("fk_po_line_po_id_purchase_order"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_po_line_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_po_line")),
    )
    op.create_index(op.f("ix_po_line_created_by_staff_id"), "po_line", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_po_line_item_id"), "po_line", ["item_id"], unique=False)
    op.create_index(op.f("ix_po_line_po_id"), "po_line", ["po_id"], unique=False)
    op.create_index(op.f("ix_po_line_updated_by_staff_id"), "po_line", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "goods_receipt",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("po_line_id", sa.Integer(), nullable=False),
        sa.Column("qty", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("by_staff_id", sa.Integer(), nullable=False),
        sa.Column("stock_movement_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("qty > 0", name=op.f("ck_goods_receipt_qty_positive")),
        sa.ForeignKeyConstraint(["batch_id"], ["stock_batch.id"], name=op.f("fk_goods_receipt_batch_id_stock_batch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["by_staff_id"], ["staff.id"], name=op.f("fk_goods_receipt_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_goods_receipt_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["po_line_id"], ["po_line.id"], name=op.f("fk_goods_receipt_po_line_id_po_line"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["stock_movement_id"], ["stock_movement.id"], name=op.f("fk_goods_receipt_stock_movement_id_stock_movement"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_goods_receipt")),
    )
    op.create_index(op.f("ix_goods_receipt_batch_id"), "goods_receipt", ["batch_id"], unique=False)
    op.create_index(op.f("ix_goods_receipt_by_staff_id"), "goods_receipt", ["by_staff_id"], unique=False)
    op.create_index(op.f("ix_goods_receipt_created_by_staff_id"), "goods_receipt", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_goods_receipt_po_line_id"), "goods_receipt", ["po_line_id"], unique=False)
    op.create_index(op.f("ix_goods_receipt_stock_movement_id"), "goods_receipt", ["stock_movement_id"], unique=False)

    op.create_table(
        "lab_request",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("episode_id", sa.Integer(), nullable=True),
        sa.Column("ordered_by_staff_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("collected_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("cancel_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("status", enum_values(LabRequestStatus)), name=op.f("ck_lab_request_status_enum")),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_lab_request_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["collected_by_staff_id"], ["staff.id"], name=op.f("fk_lab_request_collected_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_lab_request_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episode.id"], name=op.f("fk_lab_request_episode_id_episode"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["ordered_by_staff_id"], ["staff.id"], name=op.f("fk_lab_request_ordered_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patient.id"], name=op.f("fk_lab_request_patient_id_patient"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_lab_request_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_request")),
        sa.UniqueConstraint("code", name=op.f("uq_lab_request_code")),
    )
    op.create_index(op.f("ix_lab_request_branch_id"), "lab_request", ["branch_id"], unique=False)
    op.create_index(op.f("ix_lab_request_collected_by_staff_id"), "lab_request", ["collected_by_staff_id"], unique=False)
    op.create_index(op.f("ix_lab_request_created_by_staff_id"), "lab_request", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_lab_request_episode_id"), "lab_request", ["episode_id"], unique=False)
    op.create_index(op.f("ix_lab_request_ordered_by_staff_id"), "lab_request", ["ordered_by_staff_id"], unique=False)
    op.create_index(op.f("ix_lab_request_patient_id"), "lab_request", ["patient_id"], unique=False)
    op.create_index(op.f("ix_lab_request_updated_by_staff_id"), "lab_request", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "lab_request_test",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("request_id", sa.Integer(), nullable=False),
        sa.Column("test_id", sa.Integer(), nullable=False),
        sa.Column("is_external", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_lab_request_test_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["request_id"], ["lab_request.id"], name=op.f("fk_lab_request_test_request_id_lab_request"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["test_id"], ["lab_test.id"], name=op.f("fk_lab_request_test_test_id_lab_test"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_lab_request_test_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_request_test")),
    )
    op.create_index(op.f("ix_lab_request_test_created_by_staff_id"), "lab_request_test", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_lab_request_test_request_id"), "lab_request_test", ["request_id"], unique=False)
    op.create_index(op.f("ix_lab_request_test_test_id"), "lab_request_test", ["test_id"], unique=False)
    op.create_index(op.f("ix_lab_request_test_updated_by_staff_id"), "lab_request_test", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "lab_result",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("lab_request_test_id", sa.Integer(), nullable=False),
        sa.Column("parameter_id", sa.Integer(), nullable=False),
        sa.Column("value_text", sa.Text(), nullable=True),
        sa.Column("value_numeric", sa.Numeric(precision=12, scale=4), nullable=True),
        sa.Column("unit_snapshot", sa.Text(), nullable=True),
        sa.Column("ref_low_snapshot", sa.Numeric(precision=12, scale=4), nullable=True),
        sa.Column("ref_high_snapshot", sa.Numeric(precision=12, scale=4), nullable=True),
        sa.Column("flag_snapshot", sa.Text(), nullable=True),
        sa.Column("entered_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("verified_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("flag_snapshot", enum_values(LabFlag), nullable=True), name=op.f("ck_lab_result_flag_snapshot_enum")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_lab_result_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["entered_by_staff_id"], ["staff.id"], name=op.f("fk_lab_result_entered_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["lab_request_test_id"], ["lab_request_test.id"], name=op.f("fk_lab_result_lab_request_test_id_lab_request_test"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["parameter_id"], ["lab_test_parameter.id"], name=op.f("fk_lab_result_parameter_id_lab_test_parameter"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_lab_result_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["verified_by_staff_id"], ["staff.id"], name=op.f("fk_lab_result_verified_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_result")),
    )
    op.create_index(op.f("ix_lab_result_created_by_staff_id"), "lab_result", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_lab_result_entered_by_staff_id"), "lab_result", ["entered_by_staff_id"], unique=False)
    op.create_index(op.f("ix_lab_result_lab_request_test_id"), "lab_result", ["lab_request_test_id"], unique=False)
    op.create_index(op.f("ix_lab_result_parameter_id"), "lab_result", ["parameter_id"], unique=False)
    op.create_index(op.f("ix_lab_result_updated_by_staff_id"), "lab_result", ["updated_by_staff_id"], unique=False)
    op.create_index(op.f("ix_lab_result_verified_by_staff_id"), "lab_result", ["verified_by_staff_id"], unique=False)

    op.create_table(
        "external_referral",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("lab_request_test_id", sa.Integer(), nullable=False),
        sa.Column("external_lab_name", sa.Text(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("report_document_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("status", enum_values(ExternalReferralStatus)), name=op.f("ck_external_referral_status_enum")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_external_referral_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["lab_request_test_id"], ["lab_request_test.id"], name=op.f("fk_external_referral_lab_request_test_id_lab_request_test"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["report_document_id"], ["document.id"], name=op.f("fk_external_referral_report_document_id_document"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_external_referral_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_external_referral")),
    )
    op.create_index(op.f("ix_external_referral_created_by_staff_id"), "external_referral", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_external_referral_lab_request_test_id"), "external_referral", ["lab_request_test_id"], unique=False)
    op.create_index(op.f("ix_external_referral_report_document_id"), "external_referral", ["report_document_id"], unique=False)
    op.create_index(op.f("ix_external_referral_updated_by_staff_id"), "external_referral", ["updated_by_staff_id"], unique=False)

    with op.batch_alter_table("session_supply") as batch_op:
        batch_op.create_foreign_key(
            "fk_session_supply_stock_movement_id_stock_movement",
            "stock_movement",
            ["stock_movement_id"],
            ["id"],
            ondelete="RESTRICT",
        )

    with op.batch_alter_table("sale_return") as batch_op:
        batch_op.create_foreign_key(
            "fk_sale_return_stock_movement_id_stock_movement",
            "stock_movement",
            ["stock_movement_id"],
            ["id"],
            ondelete="RESTRICT",
        )


def downgrade() -> None:
    with op.batch_alter_table("sale_return") as batch_op:
        batch_op.drop_constraint("fk_sale_return_stock_movement_id_stock_movement", type_="foreignkey")

    with op.batch_alter_table("session_supply") as batch_op:
        batch_op.drop_constraint("fk_session_supply_stock_movement_id_stock_movement", type_="foreignkey")

    op.drop_table("external_referral")
    op.drop_table("lab_result")
    op.drop_table("lab_request_test")
    op.drop_table("lab_request")
    op.drop_table("goods_receipt")
    op.drop_table("po_line")
    op.drop_table("purchase_order")
    op.drop_table("dispense")
    op.drop_table("prescription_item")
    op.drop_table("prescription")
    op.drop_table("stock_movement")
    op.drop_table("stock_batch")
