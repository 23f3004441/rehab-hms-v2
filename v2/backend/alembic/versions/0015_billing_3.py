"""0015 billing part 3: package services, session use reversal, follow-up promises, package measures view.

Revision ID: 0015_billing_3
Revises: 0014_billing_2
Create Date: 2026-12-10 16:53:37.775562
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = '0015_billing_3'
down_revision = '0014_billing_2'
branch_labels = None
depends_on = None


def _load(name: str):
    import importlib.util
    from pathlib import Path

    path = Path(__file__).with_name(name)
    spec = importlib.util.spec_from_file_location("mig_" + name[:4], path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_PATIENT_BALANCE_B3 = """
CREATE VIEW v_patient_balance AS
SELECT
    pt.id AS patient_id,
    COALESCE((
        SELECT SUM(vib.balance_paise)
        FROM v_invoice_balance vib
        JOIN invoice i ON i.id = vib.invoice_id
        WHERE i.patient_id = pt.id AND i.status = 'issued' AND i.corporate_account_id IS NULL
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

_USED = "COALESCE((SELECT SUM(u.qty) FROM package_session_use u WHERE u.package_purchase_id = pp.id AND u.status = 'used'), 0)"
_BILLED = (
    "COALESCE((SELECT SUM(il.line_total_paise) FROM invoice_line il JOIN invoice i ON i.id = il.invoice_id "
    "WHERE il.invoice_id = pp.invoice_id AND il.source_type = 'package_instalment' AND i.status = 'issued'), 0)"
)

_PACKAGE_BALANCE_B3 = f"""
CREATE VIEW v_package_balance AS
SELECT
    pp.id AS purchase_id,
    pp.sessions_total AS sessions_total,
    {_USED} AS sessions_used,
    CASE WHEN pp.sessions_total > {_USED} THEN pp.sessions_total - {_USED} ELSE 0 END AS sessions_remaining,
    pp.price_paise_snapshot AS price_paise,
    {_BILLED} AS billed_paise,
    CASE WHEN {_BILLED} > 0 THEN COALESCE((SELECT vib.paid_paise FROM v_invoice_balance vib WHERE vib.invoice_id = pp.invoice_id), 0) ELSE 0 END AS collected_paise,
    ((pp.price_paise_snapshot * {_USED} * 2 + pp.sessions_total) / (pp.sessions_total * 2)) AS consumed_value_paise,
    CASE WHEN {_BILLED} > 0 THEN COALESCE((SELECT vib.balance_paise FROM v_invoice_balance vib WHERE vib.invoice_id = pp.invoice_id), 0) ELSE 0 END AS receivable_paise,
    CASE WHEN {_BILLED} > 0 THEN COALESCE((SELECT vib.credit_paise FROM v_invoice_balance vib WHERE vib.invoice_id = pp.invoice_id), 0) ELSE 0 END AS adjustment_paise
FROM package_purchase pp
"""


def upgrade() -> None:
    op.execute(sa.text('DROP VIEW IF EXISTS v_package_balance'))
    op.execute(sa.text('DROP VIEW IF EXISTS v_patient_balance'))

    
    op.create_table('package_service',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('package_id', sa.Integer(), nullable=False),
    sa.Column('service_item_id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_by_staff_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['created_by_staff_id'], ['staff.id'], name=op.f('fk_package_service_created_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['package_id'], ['package.id'], name=op.f('fk_package_service_package_id_package'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['service_item_id'], ['service_item.id'], name=op.f('fk_package_service_service_item_id_service_item'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_package_service')),
    sa.UniqueConstraint('package_id', 'service_item_id', name='uq_package_service_package_id_service_item_id')
    )
    with op.batch_alter_table('package_service', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_package_service_created_by_staff_id'), ['created_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_package_service_package_id'), ['package_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_package_service_service_item_id'), ['service_item_id'], unique=False)

    with op.batch_alter_table('package', schema=None) as batch_op:
        batch_op.add_column(sa.Column('department_id', sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f('ix_package_department_id'), ['department_id'], unique=False)
        batch_op.create_foreign_key(batch_op.f('fk_package_department_id_department'), 'department', ['department_id'], ['id'], ondelete='RESTRICT')

    with op.batch_alter_table('package_session_use', schema=None) as batch_op:
        batch_op.add_column(sa.Column('reversed_reason', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('reversed_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('reversed_by_staff_id', sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f('ix_package_session_use_reversed_by_staff_id'), ['reversed_by_staff_id'], unique=False)
        batch_op.create_foreign_key(batch_op.f('fk_package_session_use_reversed_by_staff_id_staff'), 'staff', ['reversed_by_staff_id'], ['id'], ondelete='RESTRICT')

    with op.batch_alter_table('receivable_followup', schema=None) as batch_op:
        batch_op.add_column(sa.Column('promised_on', sa.Date(), nullable=True))
        batch_op.add_column(sa.Column('promised_paise', sa.Integer(), nullable=True))
    with op.batch_alter_table('package_session_use', schema=None) as batch_op:
        batch_op.create_check_constraint(op.f('ck_package_session_use_reversed_has_reason'), "status != 'reversed' OR reversed_reason IS NOT NULL")
    with op.batch_alter_table('receivable_followup', schema=None) as batch_op:
        batch_op.create_check_constraint(op.f('ck_receivable_followup_promised_paise_positive'), 'promised_paise IS NULL OR promised_paise > 0')
        batch_op.create_check_constraint(
            op.f('ck_receivable_followup_promise_needs_date_and_amount'),
            "status != 'promised' OR (promised_on IS NOT NULL AND promised_paise IS NOT NULL)",
        )
    op.execute(sa.text(_PATIENT_BALANCE_B3))
    op.execute(sa.text(_PACKAGE_BALANCE_B3))


def downgrade() -> None:
    op.execute(sa.text('DROP VIEW IF EXISTS v_package_balance'))
    op.execute(sa.text('DROP VIEW IF EXISTS v_patient_balance'))
    with op.batch_alter_table('receivable_followup', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_receivable_followup_promise_needs_date_and_amount'), type_='check')
        batch_op.drop_constraint(op.f('ck_receivable_followup_promised_paise_positive'), type_='check')
    with op.batch_alter_table('package_session_use', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_package_session_use_reversed_has_reason'), type_='check')
    
    with op.batch_alter_table('receivable_followup', schema=None) as batch_op:
        batch_op.drop_column('promised_paise')
        batch_op.drop_column('promised_on')

    with op.batch_alter_table('package_session_use', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_package_session_use_reversed_by_staff_id_staff'), type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_package_session_use_reversed_by_staff_id'))
        batch_op.drop_column('reversed_by_staff_id')
        batch_op.drop_column('reversed_at')
        batch_op.drop_column('reversed_reason')

    with op.batch_alter_table('package', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_package_department_id_department'), type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_package_department_id'))
        batch_op.drop_column('department_id')

    with op.batch_alter_table('package_service', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_package_service_service_item_id'))
        batch_op.drop_index(batch_op.f('ix_package_service_package_id'))
        batch_op.drop_index(batch_op.f('ix_package_service_created_by_staff_id'))

    op.drop_table('package_service')
    op.execute(sa.text(_load('0013_finance_mis_schema.py')._PATIENT_BALANCE))
    op.execute(sa.text(_load('0013_finance_mis_schema.py')._PACKAGE_BALANCE))
