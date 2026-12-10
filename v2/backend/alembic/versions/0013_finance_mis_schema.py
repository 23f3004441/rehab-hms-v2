"""0013 finance and MIS schema (DB-2A).

Revision ID: 0013_finance_mis_schema
Revises: 0012_working_hours_lunch_break
Create Date: 2026-12-10 14:09:59.970669
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = '0013_finance_mis_schema'
down_revision = '0012_working_hours_lunch_break'
branch_labels = None
depends_on = None


_OLD_INVOICE_BALANCE = """
CREATE VIEW v_invoice_balance AS
SELECT
    i.id AS invoice_id,
    COALESCE((SELECT SUM(il.line_total_paise) FROM invoice_line il WHERE il.invoice_id = i.id), 0) AS total_paise,
    (
        COALESCE((
            SELECT SUM(pa.amount_paise) FROM payment_allocation pa
            JOIN payment p ON p.id = pa.payment_id
            WHERE pa.invoice_id = i.id AND p.status = 'valid'
        ), 0)
        + COALESCE((
            SELECT SUM(ca.amount_paise) FROM credit_application ca
            JOIN payment p ON p.id = ca.payment_id
            WHERE ca.invoice_id = i.id AND p.status = 'valid'
        ), 0)
    ) AS paid_paise,
    (
        COALESCE((SELECT SUM(il.line_total_paise) FROM invoice_line il WHERE il.invoice_id = i.id), 0)
        - (
            COALESCE((
                SELECT SUM(pa.amount_paise) FROM payment_allocation pa
                JOIN payment p ON p.id = pa.payment_id
                WHERE pa.invoice_id = i.id AND p.status = 'valid'
            ), 0)
            + COALESCE((
                SELECT SUM(ca.amount_paise) FROM credit_application ca
                JOIN payment p ON p.id = ca.payment_id
                WHERE ca.invoice_id = i.id AND p.status = 'valid'
            ), 0)
        )
    ) AS balance_paise
FROM invoice i
"""

_NEW_INVOICE_BALANCE = """
CREATE VIEW v_invoice_balance AS
SELECT
    i.id AS invoice_id,
    COALESCE((SELECT SUM(il.line_total_paise) FROM invoice_line il WHERE il.invoice_id = i.id), 0) AS total_paise,
    (
        COALESCE((
            SELECT SUM(pa.amount_paise) FROM payment_allocation pa
            JOIN payment p ON p.id = pa.payment_id
            WHERE pa.invoice_id = i.id AND p.status = 'valid'
        ), 0)
        + COALESCE((
            SELECT SUM(ca.amount_paise) FROM credit_application ca
            JOIN payment p ON p.id = ca.payment_id
            WHERE ca.invoice_id = i.id AND p.status = 'valid'
        ), 0)
    ) AS paid_paise,
    (
        COALESCE((SELECT SUM(il.line_total_paise) FROM invoice_line il WHERE il.invoice_id = i.id), 0)
        - COALESCE((
            SELECT SUM(cn.amount_paise) FROM credit_note cn
            WHERE cn.invoice_id = i.id AND cn.status = 'issued'
        ), 0)
        - (
            COALESCE((
                SELECT SUM(pa.amount_paise) FROM payment_allocation pa
                JOIN payment p ON p.id = pa.payment_id
                WHERE pa.invoice_id = i.id AND p.status = 'valid'
            ), 0)
            + COALESCE((
                SELECT SUM(ca.amount_paise) FROM credit_application ca
                JOIN payment p ON p.id = ca.payment_id
                WHERE ca.invoice_id = i.id AND p.status = 'valid'
            ), 0)
        )
    ) AS balance_paise,
    COALESCE((
        SELECT SUM(cn.amount_paise) FROM credit_note cn
        WHERE cn.invoice_id = i.id AND cn.status = 'issued'
    ), 0) AS credit_paise
FROM invoice i
"""

_PATIENT_BALANCE = """
CREATE VIEW v_patient_balance AS
SELECT
    pt.id AS patient_id,
    COALESCE((
        SELECT SUM(vib.balance_paise)
        FROM v_invoice_balance vib
        JOIN invoice i ON i.id = vib.invoice_id
        WHERE i.patient_id = pt.id AND i.status = 'issued'
    ), 0) AS dues_paise,
    (
        COALESCE((
            SELECT SUM(p.amount_paise) FROM payment p
            WHERE p.patient_id = pt.id AND p.kind = 'advance_deposit' AND p.status = 'valid'
        ), 0)
        - COALESCE((
            SELECT SUM(ca.amount_paise) FROM credit_application ca
            JOIN payment p ON p.id = ca.payment_id
            WHERE p.patient_id = pt.id AND p.kind = 'advance_deposit' AND p.status = 'valid'
        ), 0)
        - COALESCE((
            SELECT SUM(r.amount_paise) FROM refund r
            JOIN payment p ON p.id = r.payment_id
            WHERE p.patient_id = pt.id AND p.kind = 'advance_deposit' AND p.status = 'valid'
        ), 0)
    ) AS advance_held_paise
FROM patient pt
"""

_PAYMENT_UNALLOCATED = """
CREATE VIEW v_payment_unallocated AS
SELECT
    p.id AS payment_id,
    CASE
        WHEN p.status != 'valid' THEN 0
        ELSE (
            p.amount_paise
            - COALESCE((SELECT SUM(pa.amount_paise) FROM payment_allocation pa WHERE pa.payment_id = p.id), 0)
            - COALESCE((SELECT SUM(ca.amount_paise) FROM credit_application ca WHERE ca.payment_id = p.id), 0)
            - COALESCE((SELECT SUM(r.amount_paise) FROM refund r WHERE r.payment_id = p.id), 0)
        )
    END AS unallocated_paise
FROM payment p
"""

_PACKAGE_BALANCE = """
CREATE VIEW v_package_balance AS
SELECT
    pp.id AS purchase_id,
    pp.sessions_total AS sessions_total,
    COALESCE((
        SELECT SUM(u.qty) FROM package_session_use u
        WHERE u.package_purchase_id = pp.id AND u.status = 'used'
    ), 0) AS sessions_used,
    CASE
        WHEN pp.sessions_total > COALESCE((
            SELECT SUM(u.qty) FROM package_session_use u
            WHERE u.package_purchase_id = pp.id AND u.status = 'used'
        ), 0)
        THEN pp.sessions_total - COALESCE((
            SELECT SUM(u.qty) FROM package_session_use u
            WHERE u.package_purchase_id = pp.id AND u.status = 'used'
        ), 0)
        ELSE 0
    END AS sessions_remaining
FROM package_purchase pp
"""

_EXPENSE_BALANCE = """
CREATE VIEW v_expense_balance AS
SELECT
    e.id AS expense_id,
    (e.amount_paise + e.tax_paise) AS total_paise,
    COALESCE((
        SELECT SUM(ep.amount_paise) FROM expense_payment ep
        WHERE ep.expense_id = e.id AND ep.status = 'valid'
    ), 0) AS paid_paise,
    (
        (e.amount_paise + e.tax_paise)
        - COALESCE((
            SELECT SUM(ep.amount_paise) FROM expense_payment ep
            WHERE ep.expense_id = e.id AND ep.status = 'valid'
        ), 0)
    ) AS outstanding_paise
FROM expense e
"""

_CORPORATE_BALANCE = """
CREATE VIEW v_corporate_balance AS
SELECT
    ca.id AS corporate_account_id,
    COALESCE((
        SELECT SUM(vib.total_paise - vib.credit_paise)
        FROM v_invoice_balance vib
        JOIN invoice i ON i.id = vib.invoice_id
        WHERE i.corporate_account_id = ca.id AND i.status = 'issued'
    ), 0) AS billed_paise,
    COALESCE((
        SELECT SUM(vib.paid_paise)
        FROM v_invoice_balance vib
        JOIN invoice i ON i.id = vib.invoice_id
        WHERE i.corporate_account_id = ca.id AND i.status = 'issued'
    ), 0) AS paid_paise,
    COALESCE((
        SELECT SUM(vib.balance_paise)
        FROM v_invoice_balance vib
        JOIN invoice i ON i.id = vib.invoice_id
        WHERE i.corporate_account_id = ca.id AND i.status = 'issued'
    ), 0) AS outstanding_paise
FROM corporate_account ca
"""


_OLD_REF_LIST_KEYS = (
    "referral_source", "payment_method", "insurance_provider", "id_type",
    "guardian_relationship", "ward_type", "leave_type",
)
_NEW_REF_LIST_KEYS = _OLD_REF_LIST_KEYS + (
    "service_category", "discount_reason", "complaint_category", "discontinuation_reason",
)


def _ref_in_list(keys) -> str:
    return "list_key IN (" + ", ".join(f"'{k}'" for k in keys) + ")"


def _drop_balance_views() -> None:
    for name in ("v_corporate_balance", "v_expense_balance", "v_package_balance", "v_payment_unallocated", "v_patient_balance", "v_invoice_balance"):
        op.execute(sa.text(f"DROP VIEW IF EXISTS {name}"))


def _backfill() -> None:
    dialect = op.get_bind().dialect.name
    op.execute(
        sa.text(
            "UPDATE appointment SET reschedule_count = ("
            "SELECT COUNT(*) FROM audit_log al "
            "WHERE al.action = 'appointment.reschedule' AND al.entity_type = 'appointment' "
            "AND al.entity_id = appointment.id)"
        )
    )
    date_expr = "date(enquired_at)" if dialect == "sqlite" else "CAST(enquired_at AS DATE)"
    op.execute(sa.text(f"UPDATE enquiry SET enquiry_date = {date_expr} WHERE enquiry_date IS NULL"))


def upgrade() -> None:
    # SQLite batch rebuilds drop and rename tables; drop dependent views first, recreate at the end.
    _drop_balance_views()
    with op.batch_alter_table('ref_item', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_ref_item_list_key_enum'), type_='check')
        batch_op.create_check_constraint(op.f('ck_ref_item_list_key_enum'), _ref_in_list(_NEW_REF_LIST_KEYS))

    
    op.create_table('corporate_account',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('branch_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('contact_person', sa.Text(), nullable=True),
    sa.Column('phone', sa.Text(), nullable=True),
    sa.Column('email', sa.Text(), nullable=True),
    sa.Column('address', sa.Text(), nullable=True),
    sa.Column('credit_period_days', sa.Integer(), server_default='0', nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('updated_by_staff_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_by_staff_id', sa.Integer(), nullable=True),
    sa.CheckConstraint("status IN ('active', 'inactive')", name=op.f('ck_corporate_account_status_enum')),
    sa.CheckConstraint('credit_period_days >= 0', name=op.f('ck_corporate_account_credit_period_days_non_negative')),
    sa.ForeignKeyConstraint(['branch_id'], ['branch.id'], name=op.f('fk_corporate_account_branch_id_branch'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by_staff_id'], ['staff.id'], name=op.f('fk_corporate_account_created_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['updated_by_staff_id'], ['staff.id'], name=op.f('fk_corporate_account_updated_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_corporate_account')),
    sa.UniqueConstraint('code', name=op.f('uq_corporate_account_code'))
    )
    with op.batch_alter_table('corporate_account', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_corporate_account_branch_id'), ['branch_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_corporate_account_created_by_staff_id'), ['created_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_corporate_account_updated_by_staff_id'), ['updated_by_staff_id'], unique=False)

    op.create_table('department',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('branch_id', sa.Integer(), nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('updated_by_staff_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_by_staff_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['branch_id'], ['branch.id'], name=op.f('fk_department_branch_id_branch'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by_staff_id'], ['staff.id'], name=op.f('fk_department_created_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['updated_by_staff_id'], ['staff.id'], name=op.f('fk_department_updated_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_department')),
    sa.UniqueConstraint('branch_id', 'name', name='uq_department_branch_id_name'),
    sa.UniqueConstraint('code', name=op.f('uq_department_code'))
    )
    with op.batch_alter_table('department', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_department_branch_id'), ['branch_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_department_created_by_staff_id'), ['created_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_department_updated_by_staff_id'), ['updated_by_staff_id'], unique=False)

    op.create_table('expense_category',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('branch_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('updated_by_staff_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_by_staff_id', sa.Integer(), nullable=True),
    sa.CheckConstraint("kind IN ('salary', 'consultant', 'rent', 'utilities', 'equipment', 'consumables', 'administrative', 'software', 'marketing', 'reimbursement', 'other')", name=op.f('ck_expense_category_kind_enum')),
    sa.ForeignKeyConstraint(['branch_id'], ['branch.id'], name=op.f('fk_expense_category_branch_id_branch'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by_staff_id'], ['staff.id'], name=op.f('fk_expense_category_created_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['updated_by_staff_id'], ['staff.id'], name=op.f('fk_expense_category_updated_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_expense_category')),
    sa.UniqueConstraint('branch_id', 'name', name='uq_expense_category_branch_id_name')
    )
    with op.batch_alter_table('expense_category', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_expense_category_branch_id'), ['branch_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_expense_category_created_by_staff_id'), ['created_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_expense_category_updated_by_staff_id'), ['updated_by_staff_id'], unique=False)

    op.create_table('complaint',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('branch_id', sa.Integer(), nullable=False),
    sa.Column('patient_id', sa.Integer(), nullable=True),
    sa.Column('raised_on', sa.Date(), nullable=False),
    sa.Column('category_value', sa.Text(), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('assigned_staff_id', sa.Integer(), nullable=True),
    sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('resolution_note', sa.Text(), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('updated_by_staff_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_by_staff_id', sa.Integer(), nullable=True),
    sa.CheckConstraint("status IN ('open', 'in_progress', 'resolved', 'closed')", name=op.f('ck_complaint_status_enum')),
    sa.ForeignKeyConstraint(['assigned_staff_id'], ['staff.id'], name=op.f('fk_complaint_assigned_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['branch_id'], ['branch.id'], name=op.f('fk_complaint_branch_id_branch'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by_staff_id'], ['staff.id'], name=op.f('fk_complaint_created_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['patient_id'], ['patient.id'], name=op.f('fk_complaint_patient_id_patient'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['updated_by_staff_id'], ['staff.id'], name=op.f('fk_complaint_updated_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_complaint')),
    sa.UniqueConstraint('code', name=op.f('uq_complaint_code'))
    )
    with op.batch_alter_table('complaint', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_complaint_assigned_staff_id'), ['assigned_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_complaint_branch_id'), ['branch_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_complaint_created_by_staff_id'), ['created_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_complaint_patient_id'), ['patient_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_complaint_updated_by_staff_id'), ['updated_by_staff_id'], unique=False)

    op.create_table('consolidated_invoice',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('branch_id', sa.Integer(), nullable=False),
    sa.Column('corporate_account_id', sa.Integer(), nullable=False),
    sa.Column('period_from', sa.Date(), nullable=False),
    sa.Column('period_to', sa.Date(), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('issued_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('updated_by_staff_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_by_staff_id', sa.Integer(), nullable=True),
    sa.CheckConstraint("status IN ('draft', 'issued', 'void')", name=op.f('ck_consolidated_invoice_status_enum')),
    sa.CheckConstraint('period_to >= period_from', name=op.f('ck_consolidated_invoice_period_to_after_from')),
    sa.ForeignKeyConstraint(['branch_id'], ['branch.id'], name=op.f('fk_consolidated_invoice_branch_id_branch'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['corporate_account_id'], ['corporate_account.id'], name=op.f('fk_consolidated_invoice_corporate_account_id_corporate_account'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by_staff_id'], ['staff.id'], name=op.f('fk_consolidated_invoice_created_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['updated_by_staff_id'], ['staff.id'], name=op.f('fk_consolidated_invoice_updated_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_consolidated_invoice')),
    sa.UniqueConstraint('code', name=op.f('uq_consolidated_invoice_code'))
    )
    with op.batch_alter_table('consolidated_invoice', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_consolidated_invoice_branch_id'), ['branch_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_consolidated_invoice_corporate_account_id'), ['corporate_account_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_consolidated_invoice_created_by_staff_id'), ['created_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_consolidated_invoice_updated_by_staff_id'), ['updated_by_staff_id'], unique=False)

    op.create_table('expense',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('branch_id', sa.Integer(), nullable=False),
    sa.Column('category_id', sa.Integer(), nullable=False),
    sa.Column('payee_type', sa.Text(), nullable=False),
    sa.Column('supplier_id', sa.Integer(), nullable=True),
    sa.Column('staff_id', sa.Integer(), nullable=True),
    sa.Column('payee_name', sa.Text(), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('bill_reference', sa.Text(), nullable=True),
    sa.Column('expense_date', sa.Date(), nullable=False),
    sa.Column('due_date', sa.Date(), nullable=True),
    sa.Column('amount_paise', sa.Integer(), nullable=False),
    sa.Column('tax_paise', sa.Integer(), server_default='0', nullable=False),
    sa.Column('department_id', sa.Integer(), nullable=True),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('approved_by_staff_id', sa.Integer(), nullable=True),
    sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('cancel_reason', sa.Text(), nullable=True),
    sa.Column('document_id', sa.Integer(), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('updated_by_staff_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_by_staff_id', sa.Integer(), nullable=True),
    sa.CheckConstraint("payee_type IN ('supplier', 'staff', 'other')", name=op.f('ck_expense_payee_type_enum')),
    sa.CheckConstraint("status IN ('draft', 'submitted', 'approved', 'rejected', 'cancelled')", name=op.f('ck_expense_status_enum')),
    sa.CheckConstraint('amount_paise >= 0', name=op.f('ck_expense_amount_paise_non_negative')),
    sa.CheckConstraint('tax_paise >= 0', name=op.f('ck_expense_tax_paise_non_negative')),
    sa.ForeignKeyConstraint(['approved_by_staff_id'], ['staff.id'], name=op.f('fk_expense_approved_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['branch_id'], ['branch.id'], name=op.f('fk_expense_branch_id_branch'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['category_id'], ['expense_category.id'], name=op.f('fk_expense_category_id_expense_category'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by_staff_id'], ['staff.id'], name=op.f('fk_expense_created_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['department_id'], ['department.id'], name=op.f('fk_expense_department_id_department'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['document_id'], ['document.id'], name=op.f('fk_expense_document_id_document'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['staff_id'], ['staff.id'], name=op.f('fk_expense_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['supplier_id'], ['supplier.id'], name=op.f('fk_expense_supplier_id_supplier'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['updated_by_staff_id'], ['staff.id'], name=op.f('fk_expense_updated_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_expense')),
    sa.UniqueConstraint('code', name=op.f('uq_expense_code'))
    )
    with op.batch_alter_table('expense', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_expense_approved_by_staff_id'), ['approved_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_expense_branch_id'), ['branch_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_expense_category_id'), ['category_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_expense_created_by_staff_id'), ['created_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_expense_department_id'), ['department_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_expense_document_id'), ['document_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_expense_staff_id'), ['staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_expense_supplier_id'), ['supplier_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_expense_updated_by_staff_id'), ['updated_by_staff_id'], unique=False)

    op.create_table('corporate_rate',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('corporate_account_id', sa.Integer(), nullable=False),
    sa.Column('service_item_id', sa.Integer(), nullable=False),
    sa.Column('price_paise', sa.Integer(), nullable=False),
    sa.Column('effective_from', sa.Date(), nullable=False),
    sa.Column('effective_to', sa.Date(), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('updated_by_staff_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_by_staff_id', sa.Integer(), nullable=True),
    sa.CheckConstraint('effective_to IS NULL OR effective_to >= effective_from', name=op.f('ck_corporate_rate_effective_to_after_from')),
    sa.CheckConstraint('price_paise >= 0', name=op.f('ck_corporate_rate_price_paise_non_negative')),
    sa.ForeignKeyConstraint(['corporate_account_id'], ['corporate_account.id'], name=op.f('fk_corporate_rate_corporate_account_id_corporate_account'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by_staff_id'], ['staff.id'], name=op.f('fk_corporate_rate_created_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['service_item_id'], ['service_item.id'], name=op.f('fk_corporate_rate_service_item_id_service_item'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['updated_by_staff_id'], ['staff.id'], name=op.f('fk_corporate_rate_updated_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_corporate_rate'))
    )
    with op.batch_alter_table('corporate_rate', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_corporate_rate_corporate_account_id'), ['corporate_account_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_corporate_rate_created_by_staff_id'), ['created_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_corporate_rate_service_item_id'), ['service_item_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_corporate_rate_updated_by_staff_id'), ['updated_by_staff_id'], unique=False)

    op.create_table('expense_payment',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('expense_id', sa.Integer(), nullable=False),
    sa.Column('business_date', sa.Date(), nullable=False),
    sa.Column('amount_paise', sa.Integer(), nullable=False),
    sa.Column('method_value', sa.Text(), nullable=False),
    sa.Column('reference', sa.Text(), nullable=True),
    sa.Column('paid_by_staff_id', sa.Integer(), nullable=False),
    sa.Column('paid_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('reversed_reason', sa.Text(), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('updated_by_staff_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_by_staff_id', sa.Integer(), nullable=True),
    sa.CheckConstraint("status IN ('valid', 'reversed')", name=op.f('ck_expense_payment_status_enum')),
    sa.CheckConstraint('amount_paise > 0', name=op.f('ck_expense_payment_amount_paise_positive')),
    sa.ForeignKeyConstraint(['created_by_staff_id'], ['staff.id'], name=op.f('fk_expense_payment_created_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['expense_id'], ['expense.id'], name=op.f('fk_expense_payment_expense_id_expense'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['paid_by_staff_id'], ['staff.id'], name=op.f('fk_expense_payment_paid_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['updated_by_staff_id'], ['staff.id'], name=op.f('fk_expense_payment_updated_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_expense_payment'))
    )
    with op.batch_alter_table('expense_payment', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_expense_payment_business_date'), ['business_date'], unique=False)
        batch_op.create_index(batch_op.f('ix_expense_payment_created_by_staff_id'), ['created_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_expense_payment_expense_id'), ['expense_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_expense_payment_paid_by_staff_id'), ['paid_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_expense_payment_updated_by_staff_id'), ['updated_by_staff_id'], unique=False)

    op.create_table('patient_feedback',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('branch_id', sa.Integer(), nullable=False),
    sa.Column('patient_id', sa.Integer(), nullable=False),
    sa.Column('episode_id', sa.Integer(), nullable=True),
    sa.Column('staff_id', sa.Integer(), nullable=True),
    sa.Column('department_id', sa.Integer(), nullable=True),
    sa.Column('collected_on', sa.Date(), nullable=False),
    sa.Column('rating', sa.Integer(), nullable=False),
    sa.Column('comment', sa.Text(), nullable=True),
    sa.Column('discontinuation_reason_value', sa.Text(), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('updated_by_staff_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_by_staff_id', sa.Integer(), nullable=True),
    sa.CheckConstraint('rating BETWEEN 1 AND 5', name=op.f('ck_patient_feedback_rating_range')),
    sa.ForeignKeyConstraint(['branch_id'], ['branch.id'], name=op.f('fk_patient_feedback_branch_id_branch'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by_staff_id'], ['staff.id'], name=op.f('fk_patient_feedback_created_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['department_id'], ['department.id'], name=op.f('fk_patient_feedback_department_id_department'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['episode_id'], ['episode.id'], name=op.f('fk_patient_feedback_episode_id_episode'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['patient_id'], ['patient.id'], name=op.f('fk_patient_feedback_patient_id_patient'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['staff_id'], ['staff.id'], name=op.f('fk_patient_feedback_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['updated_by_staff_id'], ['staff.id'], name=op.f('fk_patient_feedback_updated_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_patient_feedback')),
    sa.UniqueConstraint('code', name=op.f('uq_patient_feedback_code'))
    )
    with op.batch_alter_table('patient_feedback', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_patient_feedback_branch_id'), ['branch_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_patient_feedback_created_by_staff_id'), ['created_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_patient_feedback_department_id'), ['department_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_patient_feedback_episode_id'), ['episode_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_patient_feedback_patient_id'), ['patient_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_patient_feedback_staff_id'), ['staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_patient_feedback_updated_by_staff_id'), ['updated_by_staff_id'], unique=False)

    op.create_table('service_rate',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('service_item_id', sa.Integer(), nullable=False),
    sa.Column('branch_id', sa.Integer(), nullable=True),
    sa.Column('department_id', sa.Integer(), nullable=True),
    sa.Column('therapist_staff_id', sa.Integer(), nullable=True),
    sa.Column('price_paise', sa.Integer(), nullable=False),
    sa.Column('effective_from', sa.Date(), nullable=False),
    sa.Column('effective_to', sa.Date(), nullable=True),
    sa.Column('reason', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_by_staff_id', sa.Integer(), nullable=True),
    sa.CheckConstraint('effective_to IS NULL OR effective_to >= effective_from', name=op.f('ck_service_rate_effective_to_after_from')),
    sa.CheckConstraint('price_paise >= 0', name=op.f('ck_service_rate_price_paise_non_negative')),
    sa.ForeignKeyConstraint(['branch_id'], ['branch.id'], name=op.f('fk_service_rate_branch_id_branch'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by_staff_id'], ['staff.id'], name=op.f('fk_service_rate_created_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['department_id'], ['department.id'], name=op.f('fk_service_rate_department_id_department'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['service_item_id'], ['service_item.id'], name=op.f('fk_service_rate_service_item_id_service_item'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['therapist_staff_id'], ['staff.id'], name=op.f('fk_service_rate_therapist_staff_id_staff'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_service_rate')),
    sa.UniqueConstraint('service_item_id', 'branch_id', 'department_id', 'therapist_staff_id', 'effective_from', name='uq_service_rate_scope_effective')
    )
    with op.batch_alter_table('service_rate', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_service_rate_branch_id'), ['branch_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_service_rate_created_by_staff_id'), ['created_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_service_rate_department_id'), ['department_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_service_rate_service_item_id'), ['service_item_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_service_rate_therapist_staff_id'), ['therapist_staff_id'], unique=False)

    op.create_table('consolidated_invoice_item',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('consolidated_invoice_id', sa.Integer(), nullable=False),
    sa.Column('invoice_id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_by_staff_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['consolidated_invoice_id'], ['consolidated_invoice.id'], name=op.f('fk_consolidated_invoice_item_consolidated_invoice_id_consolidated_invoice'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by_staff_id'], ['staff.id'], name=op.f('fk_consolidated_invoice_item_created_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['invoice_id'], ['invoice.id'], name=op.f('fk_consolidated_invoice_item_invoice_id_invoice'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_consolidated_invoice_item')),
    sa.UniqueConstraint('invoice_id', name='uq_consolidated_invoice_item_invoice_id')
    )
    with op.batch_alter_table('consolidated_invoice_item', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_consolidated_invoice_item_consolidated_invoice_id'), ['consolidated_invoice_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_consolidated_invoice_item_created_by_staff_id'), ['created_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_consolidated_invoice_item_invoice_id'), ['invoice_id'], unique=False)

    op.create_table('package_purchase',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('branch_id', sa.Integer(), nullable=False),
    sa.Column('patient_id', sa.Integer(), nullable=False),
    sa.Column('package_id', sa.Integer(), nullable=False),
    sa.Column('invoice_id', sa.Integer(), nullable=True),
    sa.Column('purchased_on', sa.Date(), nullable=False),
    sa.Column('valid_from', sa.Date(), nullable=False),
    sa.Column('valid_to', sa.Date(), nullable=False),
    sa.Column('sessions_total', sa.Integer(), nullable=False),
    sa.Column('price_paise_snapshot', sa.Integer(), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('activated_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('close_reason', sa.Text(), nullable=True),
    sa.Column('renewed_from_id', sa.Integer(), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('updated_by_staff_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_by_staff_id', sa.Integer(), nullable=True),
    sa.CheckConstraint("status IN ('pending_payment', 'active', 'completed', 'expired', 'cancelled', 'refunded')", name=op.f('ck_package_purchase_status_enum')),
    sa.CheckConstraint('price_paise_snapshot >= 0', name=op.f('ck_package_purchase_price_paise_snapshot_non_negative')),
    sa.CheckConstraint('sessions_total > 0', name=op.f('ck_package_purchase_sessions_total_positive')),
    sa.CheckConstraint('valid_to >= valid_from', name=op.f('ck_package_purchase_valid_to_after_from')),
    sa.ForeignKeyConstraint(['branch_id'], ['branch.id'], name=op.f('fk_package_purchase_branch_id_branch'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by_staff_id'], ['staff.id'], name=op.f('fk_package_purchase_created_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['invoice_id'], ['invoice.id'], name=op.f('fk_package_purchase_invoice_id_invoice'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['package_id'], ['package.id'], name=op.f('fk_package_purchase_package_id_package'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['patient_id'], ['patient.id'], name=op.f('fk_package_purchase_patient_id_patient'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['renewed_from_id'], ['package_purchase.id'], name=op.f('fk_package_purchase_renewed_from_id_package_purchase'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['updated_by_staff_id'], ['staff.id'], name=op.f('fk_package_purchase_updated_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_package_purchase')),
    sa.UniqueConstraint('code', name=op.f('uq_package_purchase_code'))
    )
    with op.batch_alter_table('package_purchase', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_package_purchase_branch_id'), ['branch_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_package_purchase_created_by_staff_id'), ['created_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_package_purchase_invoice_id'), ['invoice_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_package_purchase_package_id'), ['package_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_package_purchase_patient_id'), ['patient_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_package_purchase_renewed_from_id'), ['renewed_from_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_package_purchase_updated_by_staff_id'), ['updated_by_staff_id'], unique=False)

    op.create_table('receivable_followup',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('invoice_id', sa.Integer(), nullable=False),
    sa.Column('patient_id', sa.Integer(), nullable=False),
    sa.Column('at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('by_staff_id', sa.Integer(), nullable=False),
    sa.Column('channel', sa.Text(), nullable=False),
    sa.Column('note', sa.Text(), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('next_followup_on', sa.Date(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_by_staff_id', sa.Integer(), nullable=True),
    sa.CheckConstraint("channel IN ('call', 'visit', 'message', 'other')", name=op.f('ck_receivable_followup_channel_enum')),
    sa.CheckConstraint("status IN ('open', 'promised', 'paid', 'escalated', 'closed')", name=op.f('ck_receivable_followup_status_enum')),
    sa.ForeignKeyConstraint(['by_staff_id'], ['staff.id'], name=op.f('fk_receivable_followup_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by_staff_id'], ['staff.id'], name=op.f('fk_receivable_followup_created_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['invoice_id'], ['invoice.id'], name=op.f('fk_receivable_followup_invoice_id_invoice'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['patient_id'], ['patient.id'], name=op.f('fk_receivable_followup_patient_id_patient'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_receivable_followup'))
    )
    with op.batch_alter_table('receivable_followup', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_receivable_followup_by_staff_id'), ['by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_receivable_followup_created_by_staff_id'), ['created_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_receivable_followup_invoice_id'), ['invoice_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_receivable_followup_patient_id'), ['patient_id'], unique=False)

    op.create_table('credit_note',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('branch_id', sa.Integer(), nullable=False),
    sa.Column('invoice_id', sa.Integer(), nullable=False),
    sa.Column('patient_id', sa.Integer(), nullable=False),
    sa.Column('invoice_line_id', sa.Integer(), nullable=True),
    sa.Column('amount_paise', sa.Integer(), nullable=False),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('issued_by_staff_id', sa.Integer(), nullable=False),
    sa.Column('approved_by_staff_id', sa.Integer(), nullable=False),
    sa.Column('issued_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('updated_by_staff_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_by_staff_id', sa.Integer(), nullable=True),
    sa.CheckConstraint("kind IN ('adjustment', 'cancelled_service', 'correction')", name=op.f('ck_credit_note_kind_enum')),
    sa.CheckConstraint("status IN ('issued', 'void')", name=op.f('ck_credit_note_status_enum')),
    sa.CheckConstraint('amount_paise > 0', name=op.f('ck_credit_note_amount_paise_positive')),
    sa.CheckConstraint('length(trim(reason)) BETWEEN 10 AND 500', name=op.f('ck_credit_note_reason_length')),
    sa.ForeignKeyConstraint(['approved_by_staff_id'], ['staff.id'], name=op.f('fk_credit_note_approved_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['branch_id'], ['branch.id'], name=op.f('fk_credit_note_branch_id_branch'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by_staff_id'], ['staff.id'], name=op.f('fk_credit_note_created_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['invoice_id'], ['invoice.id'], name=op.f('fk_credit_note_invoice_id_invoice'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['invoice_line_id'], ['invoice_line.id'], name=op.f('fk_credit_note_invoice_line_id_invoice_line'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['issued_by_staff_id'], ['staff.id'], name=op.f('fk_credit_note_issued_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['patient_id'], ['patient.id'], name=op.f('fk_credit_note_patient_id_patient'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['updated_by_staff_id'], ['staff.id'], name=op.f('fk_credit_note_updated_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_credit_note')),
    sa.UniqueConstraint('code', name=op.f('uq_credit_note_code'))
    )
    with op.batch_alter_table('credit_note', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_credit_note_approved_by_staff_id'), ['approved_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_credit_note_branch_id'), ['branch_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_credit_note_created_by_staff_id'), ['created_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_credit_note_invoice_id'), ['invoice_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_credit_note_invoice_line_id'), ['invoice_line_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_credit_note_issued_by_staff_id'), ['issued_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_credit_note_patient_id'), ['patient_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_credit_note_updated_by_staff_id'), ['updated_by_staff_id'], unique=False)

    op.create_table('package_session_use',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('package_purchase_id', sa.Integer(), nullable=False),
    sa.Column('appointment_id', sa.Integer(), nullable=False),
    sa.Column('used_on', sa.Date(), nullable=False),
    sa.Column('qty', sa.Integer(), nullable=False),
    sa.Column('by_staff_id', sa.Integer(), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('updated_by_staff_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_by_staff_id', sa.Integer(), nullable=True),
    sa.CheckConstraint("status IN ('used', 'reversed')", name=op.f('ck_package_session_use_status_enum')),
    sa.CheckConstraint('qty > 0', name=op.f('ck_package_session_use_qty_positive')),
    sa.ForeignKeyConstraint(['appointment_id'], ['appointment.id'], name=op.f('fk_package_session_use_appointment_id_appointment'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['by_staff_id'], ['staff.id'], name=op.f('fk_package_session_use_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by_staff_id'], ['staff.id'], name=op.f('fk_package_session_use_created_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['package_purchase_id'], ['package_purchase.id'], name=op.f('fk_package_session_use_package_purchase_id_package_purchase'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['updated_by_staff_id'], ['staff.id'], name=op.f('fk_package_session_use_updated_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_package_session_use')),
    sa.UniqueConstraint('appointment_id', name='uq_package_session_use_appointment_id')
    )
    with op.batch_alter_table('package_session_use', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_package_session_use_appointment_id'), ['appointment_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_package_session_use_by_staff_id'), ['by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_package_session_use_created_by_staff_id'), ['created_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_package_session_use_package_purchase_id'), ['package_purchase_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_package_session_use_updated_by_staff_id'), ['updated_by_staff_id'], unique=False)

    with op.batch_alter_table('appointment', schema=None) as batch_op:
        batch_op.add_column(sa.Column('started_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('reschedule_count', sa.Integer(), server_default='0', nullable=False))
        batch_op.create_check_constraint(op.f('ck_appointment_ended_after_started'), 'ended_at IS NULL OR started_at IS NULL OR ended_at >= started_at')
        batch_op.create_check_constraint(op.f('ck_appointment_reschedule_count_non_negative'), 'reschedule_count >= 0')

    with op.batch_alter_table('day_close', schema=None) as batch_op:
        batch_op.add_column(sa.Column('opening_cash_paise', sa.Integer(), server_default='0', nullable=False))
        batch_op.add_column(sa.Column('closing_approved_by_staff_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('closing_approved_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('snapshot_json', sa.JSON(), nullable=True))
        batch_op.create_index(batch_op.f('ix_day_close_closing_approved_by_staff_id'), ['closing_approved_by_staff_id'], unique=False)
        batch_op.create_foreign_key(batch_op.f('fk_day_close_closing_approved_by_staff_id_staff'), 'staff', ['closing_approved_by_staff_id'], ['id'], ondelete='RESTRICT')
        batch_op.create_check_constraint(op.f('ck_day_close_opening_cash_paise_non_negative'), 'opening_cash_paise >= 0')

    with op.batch_alter_table('enquiry', schema=None) as batch_op:
        batch_op.add_column(sa.Column('campaign', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('enquiry_date', sa.Date(), nullable=True))
        batch_op.add_column(sa.Column('notes', sa.Text(), nullable=True))

    with op.batch_alter_table('invoice', schema=None) as batch_op:
        batch_op.add_column(sa.Column('due_date', sa.Date(), nullable=True))
        batch_op.add_column(sa.Column('corporate_account_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('voided_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('voided_by_staff_id', sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f('ix_invoice_corporate_account_id'), ['corporate_account_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_invoice_voided_by_staff_id'), ['voided_by_staff_id'], unique=False)
        batch_op.create_foreign_key(batch_op.f('fk_invoice_corporate_account_id_corporate_account'), 'corporate_account', ['corporate_account_id'], ['id'], ondelete='RESTRICT')
        batch_op.create_foreign_key(batch_op.f('fk_invoice_voided_by_staff_id_staff'), 'staff', ['voided_by_staff_id'], ['id'], ondelete='RESTRICT')

    with op.batch_alter_table('invoice_line', schema=None) as batch_op:
        batch_op.add_column(sa.Column('list_price_paise', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('discount_type', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('discount_value', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('discount_paise', sa.Integer(), server_default='0', nullable=False))
        batch_op.add_column(sa.Column('discount_reason_value', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('discount_approved_by_staff_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('discount_approved_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('service_date', sa.Date(), nullable=True))
        batch_op.add_column(sa.Column('department_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('therapist_staff_id', sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f('ix_invoice_line_department_id'), ['department_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_invoice_line_discount_approved_by_staff_id'), ['discount_approved_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_invoice_line_therapist_staff_id'), ['therapist_staff_id'], unique=False)
        batch_op.create_foreign_key(batch_op.f('fk_invoice_line_therapist_staff_id_staff'), 'staff', ['therapist_staff_id'], ['id'], ondelete='RESTRICT')
        batch_op.create_foreign_key(batch_op.f('fk_invoice_line_department_id_department'), 'department', ['department_id'], ['id'], ondelete='RESTRICT')
        batch_op.create_foreign_key(batch_op.f('fk_invoice_line_discount_approved_by_staff_id_staff'), 'staff', ['discount_approved_by_staff_id'], ['id'], ondelete='RESTRICT')
        batch_op.create_check_constraint(op.f('ck_invoice_line_discount_type_enum'), "(discount_type IS NULL OR discount_type IN ('percent', 'fixed'))")
        batch_op.create_check_constraint(op.f('ck_invoice_line_list_price_paise_non_negative'), 'list_price_paise IS NULL OR list_price_paise >= 0')
        batch_op.create_check_constraint(op.f('ck_invoice_line_discount_value_non_negative'), 'discount_value IS NULL OR discount_value >= 0')
        batch_op.create_check_constraint(op.f('ck_invoice_line_discount_paise_within_line'), 'discount_paise >= 0 AND discount_paise <= qty * unit_price_paise')
        batch_op.create_check_constraint(op.f('ck_invoice_line_discount_reason_required'), 'discount_paise = 0 OR (discount_reason_value IS NOT NULL AND length(trim(discount_reason_value)) > 0)')

    with op.batch_alter_table('package', schema=None) as batch_op:
        batch_op.add_column(sa.Column('kind', sa.Text(), server_default=sa.text("'fixed_sessions'"), nullable=False))
        batch_op.add_column(sa.Column('period', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('sessions_per_period', sa.Integer(), nullable=True))
        batch_op.create_check_constraint(op.f('ck_package_kind_enum'), "kind IN ('fixed_sessions', 'membership')")
        batch_op.create_check_constraint(op.f('ck_package_period_enum'), "(period IS NULL OR period IN ('monthly', 'quarterly'))")
        batch_op.create_check_constraint(op.f('ck_package_sessions_per_period_positive'), 'sessions_per_period IS NULL OR sessions_per_period > 0')
        batch_op.create_check_constraint(op.f('ck_package_membership_requires_period'), "kind != 'membership' OR period IS NOT NULL")

    with op.batch_alter_table('patient', schema=None) as batch_op:
        batch_op.add_column(sa.Column('corporate_account_id', sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f('ix_patient_corporate_account_id'), ['corporate_account_id'], unique=False)
        batch_op.create_foreign_key('fk_patient_corporate_account_id_corporate_account', 'corporate_account', ['corporate_account_id'], ['id'], ondelete='RESTRICT', use_alter=True)

    with op.batch_alter_table('payment', schema=None) as batch_op:
        batch_op.add_column(sa.Column('corporate_account_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('reversed_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('reversed_by_staff_id', sa.Integer(), nullable=True))
        batch_op.alter_column('patient_id',
               existing_type=sa.INTEGER(),
               nullable=True)
        batch_op.create_index(batch_op.f('ix_payment_corporate_account_id'), ['corporate_account_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_payment_reversed_by_staff_id'), ['reversed_by_staff_id'], unique=False)
        batch_op.create_foreign_key(batch_op.f('fk_payment_corporate_account_id_corporate_account'), 'corporate_account', ['corporate_account_id'], ['id'], ondelete='RESTRICT')
        batch_op.create_foreign_key(batch_op.f('fk_payment_reversed_by_staff_id_staff'), 'staff', ['reversed_by_staff_id'], ['id'], ondelete='RESTRICT')
        batch_op.create_check_constraint(op.f('ck_payment_patient_or_corporate_required'), 'patient_id IS NOT NULL OR corporate_account_id IS NOT NULL')

    with op.batch_alter_table('service_item', schema=None) as batch_op:
        batch_op.add_column(sa.Column('department_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('category_value', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('description', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('session_minutes', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('effective_from', sa.Date(), nullable=True))
        batch_op.create_index(batch_op.f('ix_service_item_department_id'), ['department_id'], unique=False)
        batch_op.create_foreign_key(batch_op.f('fk_service_item_department_id_department'), 'department', ['department_id'], ['id'], ondelete='RESTRICT')
        batch_op.create_check_constraint(op.f('ck_service_item_session_minutes_positive'), 'session_minutes IS NULL OR session_minutes > 0')

    with op.batch_alter_table('staff', schema=None) as batch_op:
        batch_op.add_column(sa.Column('department_id', sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f('ix_staff_department_id'), ['department_id'], unique=False)
        batch_op.create_foreign_key('fk_staff_department_id_department', 'department', ['department_id'], ['id'], ondelete='RESTRICT', use_alter=True)

    

    _backfill()
    for stmt in (_NEW_INVOICE_BALANCE, _PATIENT_BALANCE, _PAYMENT_UNALLOCATED, _PACKAGE_BALANCE, _EXPENSE_BALANCE, _CORPORATE_BALANCE):
        op.execute(sa.text(stmt))


def downgrade() -> None:
    _drop_balance_views()
    op.execute(sa.text(
        "DELETE FROM ref_item WHERE list_key IN ('service_category', 'discount_reason', 'complaint_category', 'discontinuation_reason')"
    ))
    # Cheque and Online payment were added to the existing payment_method list by bootstrap; they are valid there and stay.
    with op.batch_alter_table('ref_item', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_ref_item_list_key_enum'), type_='check')
        batch_op.create_check_constraint(op.f('ck_ref_item_list_key_enum'), _ref_in_list(_OLD_REF_LIST_KEYS))
    
    with op.batch_alter_table('staff', schema=None) as batch_op:
        batch_op.drop_constraint('fk_staff_department_id_department', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_staff_department_id'))
        batch_op.drop_column('department_id')

    with op.batch_alter_table('service_item', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_service_item_session_minutes_positive'), type_='check')
        batch_op.drop_constraint(batch_op.f('fk_service_item_department_id_department'), type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_service_item_department_id'))
        batch_op.drop_column('effective_from')
        batch_op.drop_column('session_minutes')
        batch_op.drop_column('description')
        batch_op.drop_column('category_value')
        batch_op.drop_column('department_id')

    with op.batch_alter_table('payment', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_payment_patient_or_corporate_required'), type_='check')
        batch_op.drop_constraint(batch_op.f('fk_payment_reversed_by_staff_id_staff'), type_='foreignkey')
        batch_op.drop_constraint(batch_op.f('fk_payment_corporate_account_id_corporate_account'), type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_payment_reversed_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_payment_corporate_account_id'))
        batch_op.alter_column('patient_id',
               existing_type=sa.INTEGER(),
               nullable=False)
        batch_op.drop_column('reversed_by_staff_id')
        batch_op.drop_column('reversed_at')
        batch_op.drop_column('corporate_account_id')

    with op.batch_alter_table('patient', schema=None) as batch_op:
        batch_op.drop_constraint('fk_patient_corporate_account_id_corporate_account', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_patient_corporate_account_id'))
        batch_op.drop_column('corporate_account_id')

    with op.batch_alter_table('package', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_package_kind_enum'), type_='check')
        batch_op.drop_constraint(op.f('ck_package_period_enum'), type_='check')
        batch_op.drop_constraint(op.f('ck_package_sessions_per_period_positive'), type_='check')
        batch_op.drop_constraint(op.f('ck_package_membership_requires_period'), type_='check')
        batch_op.drop_column('sessions_per_period')
        batch_op.drop_column('period')
        batch_op.drop_column('kind')

    with op.batch_alter_table('invoice_line', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_invoice_line_discount_type_enum'), type_='check')
        batch_op.drop_constraint(op.f('ck_invoice_line_list_price_paise_non_negative'), type_='check')
        batch_op.drop_constraint(op.f('ck_invoice_line_discount_value_non_negative'), type_='check')
        batch_op.drop_constraint(op.f('ck_invoice_line_discount_paise_within_line'), type_='check')
        batch_op.drop_constraint(op.f('ck_invoice_line_discount_reason_required'), type_='check')
        batch_op.drop_constraint(batch_op.f('fk_invoice_line_discount_approved_by_staff_id_staff'), type_='foreignkey')
        batch_op.drop_constraint(batch_op.f('fk_invoice_line_department_id_department'), type_='foreignkey')
        batch_op.drop_constraint(batch_op.f('fk_invoice_line_therapist_staff_id_staff'), type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_invoice_line_therapist_staff_id'))
        batch_op.drop_index(batch_op.f('ix_invoice_line_discount_approved_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_invoice_line_department_id'))
        batch_op.drop_column('therapist_staff_id')
        batch_op.drop_column('department_id')
        batch_op.drop_column('service_date')
        batch_op.drop_column('discount_approved_at')
        batch_op.drop_column('discount_approved_by_staff_id')
        batch_op.drop_column('discount_reason_value')
        batch_op.drop_column('discount_paise')
        batch_op.drop_column('discount_value')
        batch_op.drop_column('discount_type')
        batch_op.drop_column('list_price_paise')

    with op.batch_alter_table('invoice', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_invoice_voided_by_staff_id_staff'), type_='foreignkey')
        batch_op.drop_constraint(batch_op.f('fk_invoice_corporate_account_id_corporate_account'), type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_invoice_voided_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_invoice_corporate_account_id'))
        batch_op.drop_column('voided_by_staff_id')
        batch_op.drop_column('voided_at')
        batch_op.drop_column('corporate_account_id')
        batch_op.drop_column('due_date')

    with op.batch_alter_table('enquiry', schema=None) as batch_op:
        batch_op.drop_column('notes')
        batch_op.drop_column('enquiry_date')
        batch_op.drop_column('campaign')

    with op.batch_alter_table('day_close', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_day_close_opening_cash_paise_non_negative'), type_='check')
        batch_op.drop_constraint(batch_op.f('fk_day_close_closing_approved_by_staff_id_staff'), type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_day_close_closing_approved_by_staff_id'))
        batch_op.drop_column('snapshot_json')
        batch_op.drop_column('closing_approved_at')
        batch_op.drop_column('closing_approved_by_staff_id')
        batch_op.drop_column('opening_cash_paise')

    with op.batch_alter_table('appointment', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_appointment_ended_after_started'), type_='check')
        batch_op.drop_constraint(op.f('ck_appointment_reschedule_count_non_negative'), type_='check')
        batch_op.drop_column('reschedule_count')
        batch_op.drop_column('ended_at')
        batch_op.drop_column('started_at')

    with op.batch_alter_table('package_session_use', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_package_session_use_updated_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_package_session_use_package_purchase_id'))
        batch_op.drop_index(batch_op.f('ix_package_session_use_created_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_package_session_use_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_package_session_use_appointment_id'))

    op.drop_table('package_session_use')
    with op.batch_alter_table('credit_note', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_credit_note_updated_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_credit_note_patient_id'))
        batch_op.drop_index(batch_op.f('ix_credit_note_issued_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_credit_note_invoice_line_id'))
        batch_op.drop_index(batch_op.f('ix_credit_note_invoice_id'))
        batch_op.drop_index(batch_op.f('ix_credit_note_created_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_credit_note_branch_id'))
        batch_op.drop_index(batch_op.f('ix_credit_note_approved_by_staff_id'))

    op.drop_table('credit_note')
    with op.batch_alter_table('receivable_followup', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_receivable_followup_patient_id'))
        batch_op.drop_index(batch_op.f('ix_receivable_followup_invoice_id'))
        batch_op.drop_index(batch_op.f('ix_receivable_followup_created_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_receivable_followup_by_staff_id'))

    op.drop_table('receivable_followup')
    with op.batch_alter_table('package_purchase', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_package_purchase_updated_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_package_purchase_renewed_from_id'))
        batch_op.drop_index(batch_op.f('ix_package_purchase_patient_id'))
        batch_op.drop_index(batch_op.f('ix_package_purchase_package_id'))
        batch_op.drop_index(batch_op.f('ix_package_purchase_invoice_id'))
        batch_op.drop_index(batch_op.f('ix_package_purchase_created_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_package_purchase_branch_id'))

    op.drop_table('package_purchase')
    with op.batch_alter_table('consolidated_invoice_item', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_consolidated_invoice_item_invoice_id'))
        batch_op.drop_index(batch_op.f('ix_consolidated_invoice_item_created_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_consolidated_invoice_item_consolidated_invoice_id'))

    op.drop_table('consolidated_invoice_item')
    with op.batch_alter_table('service_rate', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_service_rate_therapist_staff_id'))
        batch_op.drop_index(batch_op.f('ix_service_rate_service_item_id'))
        batch_op.drop_index(batch_op.f('ix_service_rate_department_id'))
        batch_op.drop_index(batch_op.f('ix_service_rate_created_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_service_rate_branch_id'))

    op.drop_table('service_rate')
    with op.batch_alter_table('patient_feedback', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_patient_feedback_updated_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_patient_feedback_staff_id'))
        batch_op.drop_index(batch_op.f('ix_patient_feedback_patient_id'))
        batch_op.drop_index(batch_op.f('ix_patient_feedback_episode_id'))
        batch_op.drop_index(batch_op.f('ix_patient_feedback_department_id'))
        batch_op.drop_index(batch_op.f('ix_patient_feedback_created_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_patient_feedback_branch_id'))

    op.drop_table('patient_feedback')
    with op.batch_alter_table('expense_payment', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_expense_payment_updated_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_expense_payment_paid_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_expense_payment_expense_id'))
        batch_op.drop_index(batch_op.f('ix_expense_payment_created_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_expense_payment_business_date'))

    op.drop_table('expense_payment')
    with op.batch_alter_table('corporate_rate', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_corporate_rate_updated_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_corporate_rate_service_item_id'))
        batch_op.drop_index(batch_op.f('ix_corporate_rate_created_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_corporate_rate_corporate_account_id'))

    op.drop_table('corporate_rate')
    with op.batch_alter_table('expense', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_expense_updated_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_expense_supplier_id'))
        batch_op.drop_index(batch_op.f('ix_expense_staff_id'))
        batch_op.drop_index(batch_op.f('ix_expense_document_id'))
        batch_op.drop_index(batch_op.f('ix_expense_department_id'))
        batch_op.drop_index(batch_op.f('ix_expense_created_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_expense_category_id'))
        batch_op.drop_index(batch_op.f('ix_expense_branch_id'))
        batch_op.drop_index(batch_op.f('ix_expense_approved_by_staff_id'))

    op.drop_table('expense')
    with op.batch_alter_table('consolidated_invoice', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_consolidated_invoice_updated_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_consolidated_invoice_created_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_consolidated_invoice_corporate_account_id'))
        batch_op.drop_index(batch_op.f('ix_consolidated_invoice_branch_id'))

    op.drop_table('consolidated_invoice')
    with op.batch_alter_table('complaint', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_complaint_updated_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_complaint_patient_id'))
        batch_op.drop_index(batch_op.f('ix_complaint_created_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_complaint_branch_id'))
        batch_op.drop_index(batch_op.f('ix_complaint_assigned_staff_id'))

    op.drop_table('complaint')
    with op.batch_alter_table('expense_category', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_expense_category_updated_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_expense_category_created_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_expense_category_branch_id'))

    op.drop_table('expense_category')
    with op.batch_alter_table('department', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_department_updated_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_department_created_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_department_branch_id'))

    op.drop_table('department')
    with op.batch_alter_table('corporate_account', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_corporate_account_updated_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_corporate_account_created_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_corporate_account_branch_id'))

    op.drop_table('corporate_account')
    op.execute(sa.text(_OLD_INVOICE_BALANCE))
    op.execute(sa.text(_PATIENT_BALANCE))
    op.execute(sa.text(_PAYMENT_UNALLOCATED))
