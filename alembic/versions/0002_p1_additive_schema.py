"""p1 additive schema: quotations, invoice_lines, payment_allocations, nullable columns, and verified constraints.

Revision ID: 0002_p1_additive_schema
Revises: 0001_baseline_55_tables
Create Date: 2026-12-02 12:48:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0002_p1_additive_schema'
down_revision: Union[str, Sequence[str], None] = '0001_baseline_55_tables'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _is_pg() -> bool:
    return op.get_bind().dialect.name == 'postgresql'


def upgrade() -> None:
    # 1. New tables
    op.create_table(
        'quotations',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('quote_code', sa.String(length=50), nullable=False),
        sa.Column('patient', sa.String(length=36), nullable=False),
        sa.Column('episode_id', sa.String(length=36), nullable=True),
        sa.Column('care_plan_id', sa.String(length=36), nullable=True),
        sa.Column('sessions', sa.Integer(), nullable=False, server_default='12'),
        sa.Column('rate_per_session_paise', sa.BigInteger(), nullable=False, server_default='80000'),
        sa.Column('discount_pct', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('insurance_cover_paise', sa.BigInteger(), nullable=False, server_default='0'),
        sa.Column('net_total_paise', sa.BigInteger(), nullable=False, server_default='0'),
        sa.Column('status', sa.String(length=20), nullable=False, server_default='Draft'),
        sa.Column('valid_until', sa.String(length=10), nullable=True),
        sa.Column('converted_invoice_id', sa.String(length=36), nullable=True),
        sa.Column('created_by', sa.String(length=36), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('data', sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(['patient'], ['patients.id']),
        sa.ForeignKeyConstraint(['episode_id'], ['rehabilitation_episodes.id']),
        sa.ForeignKeyConstraint(['care_plan_id'], ['care_plans.id']),
        sa.ForeignKeyConstraint(['converted_invoice_id'], ['invoices.id']),
        sa.ForeignKeyConstraint(['created_by'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint("status IN ('Draft','Sent','Accepted','Expired')", name='chk_quotation_status'),
        sa.CheckConstraint('discount_pct >= 0 AND discount_pct <= 100', name='chk_quotation_discount'),
    )
    op.create_index('ix_quotations_quote_code', 'quotations', ['quote_code'], unique=True, if_not_exists=True)
    op.create_index('ix_quotations_patient', 'quotations', ['patient'], unique=False, if_not_exists=True)
    op.create_index('ix_quotations_episode_id', 'quotations', ['episode_id'], unique=False, if_not_exists=True)
    op.create_index('ix_quotations_status', 'quotations', ['status'], unique=False, if_not_exists=True)

    op.create_table(
        'invoice_lines',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('invoice_id', sa.String(length=36), nullable=False),
        sa.Column('description', sa.String(length=300), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('unit_price_paise', sa.BigInteger(), nullable=False, server_default='0'),
        sa.Column('line_total_paise', sa.BigInteger(), nullable=False, server_default='0'),
        sa.Column('source_type', sa.String(length=50), nullable=True),
        sa.Column('source_id', sa.String(length=64), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['invoice_id'], ['invoices.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint('quantity >= 1', name='chk_inv_line_qty'),
        sa.CheckConstraint('line_total_paise >= 0', name='chk_inv_line_total'),
    )
    op.create_index('ix_invoice_lines_invoice_id', 'invoice_lines', ['invoice_id'], unique=False, if_not_exists=True)

    op.create_table(
        'payment_allocations',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('payment_id', sa.String(length=36), nullable=False),
        sa.Column('invoice_id', sa.String(length=36), nullable=False),
        sa.Column('allocated_amount', sa.BigInteger(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['payment_id'], ['payments.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['invoice_id'], ['invoices.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint('allocated_amount > 0', name='chk_payment_alloc_positive'),
    )
    op.create_index('ix_payment_allocations_payment_id', 'payment_allocations', ['payment_id'], unique=False, if_not_exists=True)
    op.create_index('ix_payment_allocations_invoice_id', 'payment_allocations', ['invoice_id'], unique=False, if_not_exists=True)
    op.create_index('uq_payment_alloc_pair', 'payment_allocations', ['payment_id', 'invoice_id'], unique=True, if_not_exists=True)

    # 2. Additive nullable / safe-default columns on existing tables (no drops, renames or backfills)
    op.add_column('patients', sa.Column('alt_id_type', sa.String(length=50), nullable=True))
    op.add_column('patients', sa.Column('alt_id_number', sa.String(length=100), nullable=True))
    op.add_column('patients', sa.Column('qr_token', sa.String(length=64), nullable=True))
    op.add_column('patients', sa.Column('qr_token_revoked_at', sa.DateTime(timezone=True), nullable=True))

    op.add_column('rehabilitation_episodes', sa.Column('home_program_active', sa.Boolean(), nullable=True, server_default=sa.text('false')))
    op.add_column('assessments', sa.Column('recommended_care_setting', sa.String(length=50), nullable=True))

    op.add_column('care_plans', sa.Column('billing_mode', sa.String(length=20), nullable=True, server_default='per_session'))
    op.add_column('care_plans', sa.Column('quotation_id', sa.String(length=36), nullable=True))
    op.add_column('care_plans', sa.Column('fee_per_session_paise', sa.BigInteger(), nullable=True))
    op.add_column('care_plans', sa.Column('discount_pct', sa.Integer(), nullable=True, server_default='0'))
    op.add_column('care_plans', sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('care_plans', sa.Column('superseded_by', sa.String(length=36), nullable=True))

    op.add_column('admissions', sa.Column('admitting_doctor', sa.String(length=36), nullable=True))
    op.add_column('admissions', sa.Column('admit_date', sa.String(length=10), nullable=True))
    op.add_column('admissions', sa.Column('discharge_date', sa.String(length=10), nullable=True))
    op.add_column('admissions', sa.Column('daily_rate_paise', sa.BigInteger(), nullable=True))
    op.add_column('admissions', sa.Column('expected_stay', sa.Integer(), nullable=True))

    op.add_column('charges', sa.Column('source_type', sa.String(length=50), nullable=True))
    op.add_column('charges', sa.Column('source_id', sa.String(length=64), nullable=True))
    op.add_column('charges', sa.Column('voided_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('charges', sa.Column('void_reason', sa.String(length=300), nullable=True))

    op.add_column('invoices', sa.Column('invoice_code', sa.String(length=50), nullable=True))
    op.add_column('invoices', sa.Column('episode_id', sa.String(length=36), nullable=True))
    op.add_column('invoices', sa.Column('quotation_id', sa.String(length=36), nullable=True))
    op.add_column('invoices', sa.Column('subtotal_paise', sa.BigInteger(), nullable=True))
    op.add_column('invoices', sa.Column('discount_paise', sa.BigInteger(), nullable=True))
    op.add_column('invoices', sa.Column('insurance_cover_paise', sa.BigInteger(), nullable=True))

    op.add_column('payments', sa.Column('receipt_code', sa.String(length=50), nullable=True))

    op.add_column('clinical_discharges', sa.Column('admission_id', sa.String(length=36), nullable=True))
    op.add_column('clinical_discharges', sa.Column('unpaid_balance_paise_snapshot', sa.BigInteger(), nullable=True))
    op.add_column('clinical_discharges', sa.Column('dues_acknowledged_reason', sa.String(length=500), nullable=True))

    # 3. Zero-violation CHECK constraints
    if _is_pg():
        op.create_check_constraint('chk_assessments_status', 'assessments', "status IS NULL OR status IN ('Waiting','Draft','Pending review','Awaiting review','Signed','Returned')")
        op.create_check_constraint('chk_care_plans_status', 'care_plans', "status IN ('Draft','Active','Completed','Superseded','Discontinued')")
        op.create_check_constraint('chk_care_plans_total_sessions', 'care_plans', 'total_sessions IS NULL OR (total_sessions >= 1 AND total_sessions <= 100)')
        op.create_check_constraint('chk_care_plans_billing_mode', 'care_plans', "billing_mode IS NULL OR billing_mode IN ('package','per_session')")
        op.create_check_constraint('chk_care_plans_discount_pct', 'care_plans', 'discount_pct IS NULL OR (discount_pct >= 0 AND discount_pct <= 100)')
        op.create_check_constraint('chk_appointments_status', 'appointments', "status IN ('Scheduled','Booked','Arrived','In session','Completed','Cancelled','No-show')")
        op.create_check_constraint('chk_session_notes_pain_range', 'session_notes', '(pain_before IS NULL OR (pain_before >= 0 AND pain_before <= 10)) AND (pain_after IS NULL OR (pain_after >= 0 AND pain_after <= 10))')
        op.create_check_constraint('chk_admissions_status', 'admissions', "status IN ('Active','Discharged')")
        op.create_check_constraint('chk_admissions_discharge_date', 'admissions', 'discharge_date IS NULL OR admit_date IS NULL OR discharge_date >= admit_date')
        op.create_check_constraint('chk_invoices_total_nonneg', 'invoices', 'total >= 0')
        op.create_check_constraint('chk_invoices_status', 'invoices', "status IN ('Unpaid','Partial','Paid','Void')")
        op.create_check_constraint('chk_payments_method', 'payments', "method IN ('Cash','UPI','Card','Bank transfer','Insurance')")
    else:
        with op.batch_alter_table('admissions') as b:
            b.create_check_constraint('chk_admissions_status', "status IN ('Active','Discharged')")
            b.create_check_constraint('chk_admissions_discharge_date', 'discharge_date IS NULL OR admit_date IS NULL OR discharge_date >= admit_date')
        with op.batch_alter_table('assessments') as b:
            b.create_check_constraint('chk_assessments_status', "status IS NULL OR status IN ('Waiting','Draft','Pending review','Awaiting review','Signed','Returned')")
        with op.batch_alter_table('care_plans') as b:
            b.create_check_constraint('chk_care_plans_status', "status IN ('Draft','Active','Completed','Superseded','Discontinued')")
            b.create_check_constraint('chk_care_plans_total_sessions', 'total_sessions IS NULL OR (total_sessions >= 1 AND total_sessions <= 100)')
            b.create_check_constraint('chk_care_plans_billing_mode', "billing_mode IS NULL OR billing_mode IN ('package','per_session')")
            b.create_check_constraint('chk_care_plans_discount_pct', 'discount_pct IS NULL OR (discount_pct >= 0 AND discount_pct <= 100)')
        with op.batch_alter_table('appointments', table_args=[sa.CheckConstraint('duration >= 15 AND duration <= 120')]) as b:
            b.create_check_constraint('chk_appointments_status', "status IN ('Scheduled','Booked','Arrived','In session','Completed','Cancelled','No-show')")
        with op.batch_alter_table('session_notes') as b:
            b.create_check_constraint('chk_session_notes_pain_range', '(pain_before IS NULL OR (pain_before >= 0 AND pain_before <= 10)) AND (pain_after IS NULL OR (pain_after >= 0 AND pain_after <= 10))')
        with op.batch_alter_table('invoices') as b:
            b.create_check_constraint('chk_invoices_total_nonneg', 'total >= 0')
            b.create_check_constraint('chk_invoices_status', "status IN ('Unpaid','Partial','Paid','Void')")
        with op.batch_alter_table('payments', table_args=[sa.CheckConstraint('amount > 0')]) as b:
            b.create_check_constraint('chk_payments_method', "method IN ('Cash','UPI','Card','Bank transfer','Insurance')")

    # 4. Zero-violation partial unique indexes
    nonempty = lambda col: sa.text(f"{col} IS NOT NULL AND {col} != ''")
    op.create_index('uq_patients_patient_code', 'patients', ['patient_code'], unique=True, if_not_exists=True, postgresql_where=nonempty('patient_code'), sqlite_where=nonempty('patient_code'))
    op.create_index('uq_patients_qr_token', 'patients', ['qr_token'], unique=True, if_not_exists=True, postgresql_where=nonempty('qr_token'), sqlite_where=nonempty('qr_token'))
    op.create_index('uq_episodes_episode_code', 'rehabilitation_episodes', ['episode_code'], unique=True, if_not_exists=True, postgresql_where=nonempty('episode_code'), sqlite_where=nonempty('episode_code'))
    op.create_index('uq_episodes_one_active_per_patient', 'rehabilitation_episodes', ['patient'], unique=True, if_not_exists=True, postgresql_where=sa.text("status = 'Active'"), sqlite_where=sa.text("status = 'Active'"))
    op.create_index('uq_assessments_assessment_code', 'assessments', ['assessment_code'], unique=True, if_not_exists=True, postgresql_where=nonempty('assessment_code'), sqlite_where=nonempty('assessment_code'))
    op.create_index('uq_care_plans_plan_code', 'care_plans', ['plan_code'], unique=True, if_not_exists=True, postgresql_where=nonempty('plan_code'), sqlite_where=nonempty('plan_code'))
    op.create_index('uq_care_plans_one_active_per_episode', 'care_plans', ['episode_id'], unique=True, if_not_exists=True, postgresql_where=sa.text("status = 'Active' AND episode_id IS NOT NULL"), sqlite_where=sa.text("status = 'Active' AND episode_id IS NOT NULL"))
    op.create_index('uq_admissions_admission_code', 'admissions', ['admission_code'], unique=True, if_not_exists=True, postgresql_where=nonempty('admission_code'), sqlite_where=nonempty('admission_code'))
    op.create_index('uq_session_notes_session_code', 'session_notes', ['session_code'], unique=True, if_not_exists=True, postgresql_where=nonempty('session_code'), sqlite_where=nonempty('session_code'))
    op.create_index('uq_charges_source_active', 'charges', ['source_type', 'source_id'], unique=True, if_not_exists=True, postgresql_where=sa.text('source_type IS NOT NULL AND source_id IS NOT NULL AND voided_at IS NULL'), sqlite_where=sa.text('source_type IS NOT NULL AND source_id IS NOT NULL AND voided_at IS NULL'))
    op.create_index('uq_invoices_invoice_code', 'invoices', ['invoice_code'], unique=True, if_not_exists=True, postgresql_where=nonempty('invoice_code'), sqlite_where=nonempty('invoice_code'))
    op.create_index('uq_payments_receipt_code', 'payments', ['receipt_code'], unique=True, if_not_exists=True, postgresql_where=nonempty('receipt_code'), sqlite_where=nonempty('receipt_code'))
    op.create_index('uq_discharges_discharge_code', 'clinical_discharges', ['discharge_code'], unique=True, if_not_exists=True, postgresql_where=nonempty('discharge_code'), sqlite_where=nonempty('discharge_code'))
    op.create_index('uq_discharges_episode_id', 'clinical_discharges', ['episode_id'], unique=True, if_not_exists=True, postgresql_where=nonempty('episode_id'), sqlite_where=nonempty('episode_id'))
    op.create_index('uq_pharmacy_purchases_number', 'pharmacy_purchases', ['purchase_number'], unique=True, if_not_exists=True, postgresql_where=nonempty('purchase_number'), sqlite_where=nonempty('purchase_number'))


def downgrade() -> None:
    for idx, tbl in [
        ('uq_pharmacy_purchases_number', 'pharmacy_purchases'),
        ('uq_discharges_episode_id', 'clinical_discharges'),
        ('uq_discharges_discharge_code', 'clinical_discharges'),
        ('uq_payments_receipt_code', 'payments'),
        ('uq_invoices_invoice_code', 'invoices'),
        ('uq_charges_source_active', 'charges'),
        ('uq_session_notes_session_code', 'session_notes'),
        ('uq_admissions_admission_code', 'admissions'),
        ('uq_care_plans_one_active_per_episode', 'care_plans'),
        ('uq_care_plans_plan_code', 'care_plans'),
        ('uq_assessments_assessment_code', 'assessments'),
        ('uq_episodes_one_active_per_patient', 'rehabilitation_episodes'),
        ('uq_episodes_episode_code', 'rehabilitation_episodes'),
        ('uq_patients_qr_token', 'patients'),
        ('uq_patients_patient_code', 'patients'),
    ]:
        op.drop_index(idx, table_name=tbl, if_exists=True)

    for tbl, col in [
        ('clinical_discharges', 'dues_acknowledged_reason'),
        ('clinical_discharges', 'unpaid_balance_paise_snapshot'),
        ('clinical_discharges', 'admission_id'),
        ('payments', 'receipt_code'),
        ('invoices', 'insurance_cover_paise'),
        ('invoices', 'discount_paise'),
        ('invoices', 'subtotal_paise'),
        ('invoices', 'quotation_id'),
        ('invoices', 'episode_id'),
        ('invoices', 'invoice_code'),
        ('charges', 'void_reason'),
        ('charges', 'voided_at'),
        ('charges', 'source_id'),
        ('charges', 'source_type'),
        ('admissions', 'expected_stay'),
        ('admissions', 'daily_rate_paise'),
        ('admissions', 'discharge_date'),
        ('admissions', 'admit_date'),
        ('admissions', 'admitting_doctor'),
        ('care_plans', 'superseded_by'),
        ('care_plans', 'approved_at'),
        ('care_plans', 'discount_pct'),
        ('care_plans', 'fee_per_session_paise'),
        ('care_plans', 'quotation_id'),
        ('care_plans', 'billing_mode'),
        ('assessments', 'recommended_care_setting'),
        ('rehabilitation_episodes', 'home_program_active'),
        ('patients', 'qr_token_revoked_at'),
        ('patients', 'qr_token'),
        ('patients', 'alt_id_number'),
        ('patients', 'alt_id_type'),
    ]:
        op.drop_column(tbl, col)

    op.drop_table('payment_allocations')
    op.drop_table('invoice_lines')
    op.drop_table('quotations')
