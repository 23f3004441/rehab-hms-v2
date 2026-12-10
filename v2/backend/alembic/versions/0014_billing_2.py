"""0014 billing part 2: invoice waivers, refund requests, waiver-aware invoice balance view.

Revision ID: 0014_billing_2
Revises: 0013_finance_mis_schema
Create Date: 2026-12-10 15:58:56.224706
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = '0014_billing_2'
down_revision = '0013_finance_mis_schema'
branch_labels = None
depends_on = None


def _load_0013():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).with_name("0013_finance_mis_schema.py")
    spec = importlib.util.spec_from_file_location("mig0013_views", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_PAID_EXPR = """(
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
        - COALESCE((
            SELECT SUM(r.amount_paise) FROM refund r
            WHERE r.invoice_id = i.id AND r.payment_id IS NULL
        ), 0)
    )"""

_TOTAL_EXPR = "COALESCE((SELECT SUM(il.line_total_paise) FROM invoice_line il WHERE il.invoice_id = i.id), 0)"
_CREDIT_EXPR = (
    "COALESCE((SELECT SUM(cn.amount_paise) FROM credit_note cn WHERE cn.invoice_id = i.id AND cn.status = 'issued'), 0)"
)
_WAIVED_EXPR = "COALESCE((SELECT SUM(w.amount_paise) FROM invoice_waiver w WHERE w.invoice_id = i.id), 0)"

_INVOICE_BALANCE_B2 = f"""
CREATE VIEW v_invoice_balance AS
SELECT
    i.id AS invoice_id,
    {_TOTAL_EXPR} AS total_paise,
    {_PAID_EXPR} AS paid_paise,
    ({_TOTAL_EXPR} - {_CREDIT_EXPR} - {_WAIVED_EXPR} - {_PAID_EXPR}) AS balance_paise,
    {_CREDIT_EXPR} AS credit_paise,
    {_WAIVED_EXPR} AS waived_paise
FROM invoice i
"""


def _drop_views() -> None:
    for name in ("v_corporate_balance", "v_patient_balance", "v_invoice_balance"):
        op.execute(sa.text(f"DROP VIEW IF EXISTS {name}"))


def upgrade() -> None:
    _drop_views()

    
    op.create_table('invoice_waiver',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('branch_id', sa.Integer(), nullable=False),
    sa.Column('invoice_id', sa.Integer(), nullable=False),
    sa.Column('patient_id', sa.Integer(), nullable=False),
    sa.Column('amount_paise', sa.Integer(), nullable=False),
    sa.Column('reason_value', sa.Text(), nullable=False),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('approved_by_staff_id', sa.Integer(), nullable=False),
    sa.Column('waived_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_by_staff_id', sa.Integer(), nullable=True),
    sa.CheckConstraint('amount_paise > 0', name=op.f('ck_invoice_waiver_amount_paise_positive')),
    sa.CheckConstraint('length(trim(reason_value)) > 0', name=op.f('ck_invoice_waiver_reason_value_non_empty')),
    sa.ForeignKeyConstraint(['approved_by_staff_id'], ['staff.id'], name=op.f('fk_invoice_waiver_approved_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['branch_id'], ['branch.id'], name=op.f('fk_invoice_waiver_branch_id_branch'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by_staff_id'], ['staff.id'], name=op.f('fk_invoice_waiver_created_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['invoice_id'], ['invoice.id'], name=op.f('fk_invoice_waiver_invoice_id_invoice'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['patient_id'], ['patient.id'], name=op.f('fk_invoice_waiver_patient_id_patient'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_invoice_waiver')),
    sa.UniqueConstraint('code', name=op.f('uq_invoice_waiver_code'))
    )
    with op.batch_alter_table('invoice_waiver', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_invoice_waiver_approved_by_staff_id'), ['approved_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_invoice_waiver_branch_id'), ['branch_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_invoice_waiver_created_by_staff_id'), ['created_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_invoice_waiver_invoice_id'), ['invoice_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_invoice_waiver_patient_id'), ['patient_id'], unique=False)

    op.create_table('refund_request',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('branch_id', sa.Integer(), nullable=False),
    sa.Column('patient_id', sa.Integer(), nullable=False),
    sa.Column('payment_id', sa.Integer(), nullable=True),
    sa.Column('credit_note_id', sa.Integer(), nullable=True),
    sa.Column('amount_paise', sa.Integer(), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('method_value', sa.Text(), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('requested_by_staff_id', sa.Integer(), nullable=False),
    sa.Column('decided_by_staff_id', sa.Integer(), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('reject_reason', sa.Text(), nullable=True),
    sa.Column('processed_by_staff_id', sa.Integer(), nullable=True),
    sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('process_reference', sa.Text(), nullable=True),
    sa.Column('refund_id', sa.Integer(), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('updated_by_staff_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_by_staff_id', sa.Integer(), nullable=True),
    sa.CheckConstraint("status != 'processed' OR refund_id IS NOT NULL", name=op.f('ck_refund_request_processed_has_refund')),
    sa.CheckConstraint("status IN ('requested', 'approved', 'rejected', 'processed')", name=op.f('ck_refund_request_status_enum')),
    sa.CheckConstraint('(payment_id IS NOT NULL AND credit_note_id IS NULL) OR (payment_id IS NULL AND credit_note_id IS NOT NULL)', name=op.f('ck_refund_request_one_source')),
    sa.CheckConstraint('amount_paise > 0', name=op.f('ck_refund_request_amount_paise_positive')),
    sa.ForeignKeyConstraint(['branch_id'], ['branch.id'], name=op.f('fk_refund_request_branch_id_branch'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by_staff_id'], ['staff.id'], name=op.f('fk_refund_request_created_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['credit_note_id'], ['credit_note.id'], name=op.f('fk_refund_request_credit_note_id_credit_note'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['decided_by_staff_id'], ['staff.id'], name=op.f('fk_refund_request_decided_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['patient_id'], ['patient.id'], name=op.f('fk_refund_request_patient_id_patient'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['payment_id'], ['payment.id'], name=op.f('fk_refund_request_payment_id_payment'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['processed_by_staff_id'], ['staff.id'], name=op.f('fk_refund_request_processed_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['refund_id'], ['refund.id'], name=op.f('fk_refund_request_refund_id_refund'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['requested_by_staff_id'], ['staff.id'], name=op.f('fk_refund_request_requested_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['updated_by_staff_id'], ['staff.id'], name=op.f('fk_refund_request_updated_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_refund_request')),
    sa.UniqueConstraint('code', name=op.f('uq_refund_request_code'))
    )
    with op.batch_alter_table('refund_request', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_refund_request_branch_id'), ['branch_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_refund_request_created_by_staff_id'), ['created_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_refund_request_credit_note_id'), ['credit_note_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_refund_request_decided_by_staff_id'), ['decided_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_refund_request_patient_id'), ['patient_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_refund_request_payment_id'), ['payment_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_refund_request_processed_by_staff_id'), ['processed_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_refund_request_refund_id'), ['refund_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_refund_request_requested_by_staff_id'), ['requested_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_refund_request_updated_by_staff_id'), ['updated_by_staff_id'], unique=False)
    m = _load_0013()
    op.execute(sa.text(_INVOICE_BALANCE_B2))
    op.execute(sa.text(m._PATIENT_BALANCE))
    op.execute(sa.text(m._CORPORATE_BALANCE))


def downgrade() -> None:
    _drop_views()
    
    with op.batch_alter_table('refund_request', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_refund_request_updated_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_refund_request_requested_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_refund_request_refund_id'))
        batch_op.drop_index(batch_op.f('ix_refund_request_processed_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_refund_request_payment_id'))
        batch_op.drop_index(batch_op.f('ix_refund_request_patient_id'))
        batch_op.drop_index(batch_op.f('ix_refund_request_decided_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_refund_request_credit_note_id'))
        batch_op.drop_index(batch_op.f('ix_refund_request_created_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_refund_request_branch_id'))

    op.drop_table('refund_request')
    with op.batch_alter_table('invoice_waiver', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_invoice_waiver_patient_id'))
        batch_op.drop_index(batch_op.f('ix_invoice_waiver_invoice_id'))
        batch_op.drop_index(batch_op.f('ix_invoice_waiver_created_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_invoice_waiver_branch_id'))
        batch_op.drop_index(batch_op.f('ix_invoice_waiver_approved_by_staff_id'))

    op.drop_table('invoice_waiver')
    m = _load_0013()
    op.execute(sa.text(m._NEW_INVOICE_BALANCE))
    op.execute(sa.text(m._PATIENT_BALANCE))
    op.execute(sa.text(m._CORPORATE_BALANCE))
