"""0007 billing tables.

Revision ID: 0007_billing
Revises: 0006_inpatient
Create Date: 2026-12-03
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.models.enums import (
    DayCloseStatus,
    InvoiceKind,
    InvoiceSourceType,
    InvoiceStatus,
    PaymentKind,
    PaymentStatus,
    enum_values,
)

revision = "0007_billing"
down_revision = "0006_inpatient"
branch_labels = None
depends_on = None


def _in_list(column: str, values: tuple[str, ...]) -> str:
    quoted = ", ".join(f"'{v}'" for v in values)
    return f"{column} IN ({quoted})"


def upgrade() -> None:
    op.create_table(
        "invoice",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=True),
        sa.Column("walk_in_name", sa.Text(), nullable=True),
        sa.Column("episode_id", sa.Integer(), nullable=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("void_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("kind = 'counter_sale' OR patient_id IS NOT NULL", name=op.f("ck_invoice_clinical_requires_patient")),
        sa.CheckConstraint(_in_list("kind", enum_values(InvoiceKind)), name=op.f("ck_invoice_kind_enum")),
        sa.CheckConstraint("patient_id IS NOT NULL OR walk_in_name IS NOT NULL", name=op.f("ck_invoice_patient_or_walk_in_required")),
        sa.CheckConstraint(_in_list("status", enum_values(InvoiceStatus)), name=op.f("ck_invoice_status_enum")),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_invoice_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_invoice_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episode.id"], name=op.f("fk_invoice_episode_id_episode"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patient.id"], name=op.f("fk_invoice_patient_id_patient"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_invoice_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invoice")),
        sa.UniqueConstraint("code", name=op.f("uq_invoice_code")),
    )
    op.create_index(op.f("ix_invoice_branch_id"), "invoice", ["branch_id"], unique=False)
    op.create_index(op.f("ix_invoice_created_by_staff_id"), "invoice", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_invoice_episode_id"), "invoice", ["episode_id"], unique=False)
    op.create_index(op.f("ix_invoice_patient_id"), "invoice", ["patient_id"], unique=False)
    op.create_index(op.f("ix_invoice_updated_by_staff_id"), "invoice", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "invoice_line",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("invoice_id", sa.Integer(), nullable=False),
        sa.Column("source_type", sa.Text(), nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("qty", sa.Integer(), nullable=False),
        sa.Column("unit_price_paise", sa.Integer(), nullable=False),
        sa.Column("tax_basis_points", sa.Integer(), nullable=False),
        sa.Column("tax_paise", sa.Integer(), nullable=False),
        sa.Column("line_total_paise", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("line_total_paise >= 0", name=op.f("ck_invoice_line_line_total_paise_non_negative")),
        sa.CheckConstraint("qty > 0", name=op.f("ck_invoice_line_qty_positive")),
        sa.CheckConstraint(_in_list("source_type", enum_values(InvoiceSourceType)), name=op.f("ck_invoice_line_source_type_enum")),
        sa.CheckConstraint("tax_basis_points >= 0", name=op.f("ck_invoice_line_tax_basis_points_non_negative")),
        sa.CheckConstraint("tax_paise >= 0", name=op.f("ck_invoice_line_tax_paise_non_negative")),
        sa.CheckConstraint("unit_price_paise >= 0", name=op.f("ck_invoice_line_unit_price_paise_non_negative")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_invoice_line_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoice.id"], name=op.f("fk_invoice_line_invoice_id_invoice"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_invoice_line_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invoice_line")),
    )
    op.create_index(op.f("ix_invoice_line_created_by_staff_id"), "invoice_line", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_invoice_line_invoice_id"), "invoice_line", ["invoice_id"], unique=False)
    op.create_index(op.f("ix_invoice_line_source_id"), "invoice_line", ["source_id"], unique=False)
    op.create_index(op.f("ix_invoice_line_updated_by_staff_id"), "invoice_line", ["updated_by_staff_id"], unique=False)
    op.create_index(
        "uq_invoice_line_source_once",
        "invoice_line",
        ["source_type", "source_id"],
        unique=True,
        sqlite_where=sa.text("source_id IS NOT NULL"),
        postgresql_where=sa.text("source_id IS NOT NULL"),
    )

    op.create_table(
        "payment",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("method_value", sa.Text(), nullable=False),
        sa.Column("reference", sa.Text(), nullable=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("reversed_reason", sa.Text(), nullable=True),
        sa.Column("received_by_staff_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("amount_paise > 0", name=op.f("ck_payment_amount_paise_positive")),
        sa.CheckConstraint(_in_list("kind", enum_values(PaymentKind)), name=op.f("ck_payment_kind_enum")),
        sa.CheckConstraint(_in_list("status", enum_values(PaymentStatus)), name=op.f("ck_payment_status_enum")),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_payment_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_payment_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patient.id"], name=op.f("fk_payment_patient_id_patient"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["received_by_staff_id"], ["staff.id"], name=op.f("fk_payment_received_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_payment_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payment")),
        sa.UniqueConstraint("code", name=op.f("uq_payment_code")),
    )
    op.create_index(op.f("ix_payment_branch_id"), "payment", ["branch_id"], unique=False)
    op.create_index(op.f("ix_payment_business_date"), "payment", ["business_date"], unique=False)
    op.create_index(op.f("ix_payment_created_by_staff_id"), "payment", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_payment_patient_id"), "payment", ["patient_id"], unique=False)
    op.create_index(op.f("ix_payment_received_by_staff_id"), "payment", ["received_by_staff_id"], unique=False)
    op.create_index(op.f("ix_payment_updated_by_staff_id"), "payment", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "payment_allocation",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("payment_id", sa.Integer(), nullable=False),
        sa.Column("invoice_id", sa.Integer(), nullable=True),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("amount_paise > 0", name=op.f("ck_payment_allocation_amount_paise_positive")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_payment_allocation_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoice.id"], name=op.f("fk_payment_allocation_invoice_id_invoice"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["payment_id"], ["payment.id"], name=op.f("fk_payment_allocation_payment_id_payment"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_payment_allocation_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payment_allocation")),
    )
    op.create_index(op.f("ix_payment_allocation_created_by_staff_id"), "payment_allocation", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_payment_allocation_invoice_id"), "payment_allocation", ["invoice_id"], unique=False)
    op.create_index(op.f("ix_payment_allocation_payment_id"), "payment_allocation", ["payment_id"], unique=False)
    op.create_index(op.f("ix_payment_allocation_updated_by_staff_id"), "payment_allocation", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "credit_application",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("payment_id", sa.Integer(), nullable=False),
        sa.Column("invoice_id", sa.Integer(), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("by_staff_id", sa.Integer(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("amount_paise > 0", name=op.f("ck_credit_application_amount_paise_positive")),
        sa.ForeignKeyConstraint(["by_staff_id"], ["staff.id"], name=op.f("fk_credit_application_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_credit_application_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoice.id"], name=op.f("fk_credit_application_invoice_id_invoice"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["payment_id"], ["payment.id"], name=op.f("fk_credit_application_payment_id_payment"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_credit_application")),
    )
    op.create_index(op.f("ix_credit_application_by_staff_id"), "credit_application", ["by_staff_id"], unique=False)
    op.create_index(op.f("ix_credit_application_created_by_staff_id"), "credit_application", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_credit_application_invoice_id"), "credit_application", ["invoice_id"], unique=False)
    op.create_index(op.f("ix_credit_application_payment_id"), "credit_application", ["payment_id"], unique=False)

    op.create_table(
        "refund",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("payment_id", sa.Integer(), nullable=True),
        sa.Column("invoice_id", sa.Integer(), nullable=True),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("policy_snapshot_json", sa.JSON(), nullable=False),
        sa.Column("approved_by_staff_id", sa.Integer(), nullable=False),
        sa.Column("refunded_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("method_value", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("amount_paise > 0", name=op.f("ck_refund_amount_paise_positive")),
        sa.ForeignKeyConstraint(["approved_by_staff_id"], ["staff.id"], name=op.f("fk_refund_approved_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_refund_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_refund_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoice.id"], name=op.f("fk_refund_invoice_id_invoice"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patient.id"], name=op.f("fk_refund_patient_id_patient"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["payment_id"], ["payment.id"], name=op.f("fk_refund_payment_id_payment"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_refund_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refund")),
        sa.UniqueConstraint("code", name=op.f("uq_refund_code")),
    )
    op.create_index(op.f("ix_refund_approved_by_staff_id"), "refund", ["approved_by_staff_id"], unique=False)
    op.create_index(op.f("ix_refund_branch_id"), "refund", ["branch_id"], unique=False)
    op.create_index(op.f("ix_refund_created_by_staff_id"), "refund", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_refund_invoice_id"), "refund", ["invoice_id"], unique=False)
    op.create_index(op.f("ix_refund_patient_id"), "refund", ["patient_id"], unique=False)
    op.create_index(op.f("ix_refund_payment_id"), "refund", ["payment_id"], unique=False)
    op.create_index(op.f("ix_refund_updated_by_staff_id"), "refund", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "day_close",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("expected_cash_paise", sa.Integer(), nullable=False),
        sa.Column("counted_cash_paise", sa.Integer(), nullable=False),
        sa.Column("variance_paise", sa.Integer(), nullable=False),
        sa.Column("variance_reason", sa.Text(), nullable=True),
        sa.Column("closed_by_staff_id", sa.Integer(), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("reopened_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("reopened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reopen_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("counted_cash_paise >= 0", name=op.f("ck_day_close_counted_cash_paise_non_negative")),
        sa.CheckConstraint("expected_cash_paise >= 0", name=op.f("ck_day_close_expected_cash_paise_non_negative")),
        sa.CheckConstraint(_in_list("status", enum_values(DayCloseStatus)), name=op.f("ck_day_close_status_enum")),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_day_close_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["closed_by_staff_id"], ["staff.id"], name=op.f("fk_day_close_closed_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_day_close_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reopened_by_staff_id"], ["staff.id"], name=op.f("fk_day_close_reopened_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_day_close_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_day_close")),
        sa.UniqueConstraint("branch_id", "business_date", name="uq_day_close_branch_date"),
    )
    op.create_index(op.f("ix_day_close_branch_id"), "day_close", ["branch_id"], unique=False)
    op.create_index(op.f("ix_day_close_closed_by_staff_id"), "day_close", ["closed_by_staff_id"], unique=False)
    op.create_index(op.f("ix_day_close_created_by_staff_id"), "day_close", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_day_close_reopened_by_staff_id"), "day_close", ["reopened_by_staff_id"], unique=False)
    op.create_index(op.f("ix_day_close_updated_by_staff_id"), "day_close", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "sale_return",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("invoice_line_id", sa.Integer(), nullable=False),
        sa.Column("qty", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("refund_id", sa.Integer(), nullable=True),
        sa.Column("stock_movement_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("qty > 0", name=op.f("ck_sale_return_qty_positive")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_sale_return_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["invoice_line_id"], ["invoice_line.id"], name=op.f("fk_sale_return_invoice_line_id_invoice_line"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["refund_id"], ["refund.id"], name=op.f("fk_sale_return_refund_id_refund"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_sale_return_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sale_return")),
    )
    op.create_index(op.f("ix_sale_return_created_by_staff_id"), "sale_return", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_sale_return_invoice_line_id"), "sale_return", ["invoice_line_id"], unique=False)
    op.create_index(op.f("ix_sale_return_refund_id"), "sale_return", ["refund_id"], unique=False)
    op.create_index(op.f("ix_sale_return_stock_movement_id"), "sale_return", ["stock_movement_id"], unique=False)
    op.create_index(op.f("ix_sale_return_updated_by_staff_id"), "sale_return", ["updated_by_staff_id"], unique=False)


def downgrade() -> None:
    op.drop_table("sale_return")
    op.drop_table("day_close")
    op.drop_table("refund")
    op.drop_table("credit_application")
    op.drop_table("payment_allocation")
    op.drop_table("payment")
    op.drop_table("invoice_line")
    op.drop_table("invoice")
