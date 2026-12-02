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


def _has_table(table_name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(table_name)


def _existing_columns(table_name: str) -> set[str]:
    if not _has_table(table_name):
        return set()
    return {col['name'] for col in sa.inspect(op.get_bind()).get_columns(table_name)}


def _existing_indexes(table_name: str) -> set[str]:
    if not _has_table(table_name):
        return set()
    return {ix['name'] for ix in sa.inspect(op.get_bind()).get_indexes(table_name) if ix.get('name')}


def _existing_checks(table_name: str) -> set[str]:
    if not _has_table(table_name):
        return set()
    return {chk['name'] for chk in sa.inspect(op.get_bind()).get_check_constraints(table_name) if chk.get('name')}


def _create_index_if_missing(name: str, table_name: str, columns: list[str], **kwargs) -> None:
    if name not in _existing_indexes(table_name):
        op.create_index(name, table_name, columns, **kwargs)


def upgrade() -> None:
    # 1. New tables (skipped individually if already created by app startup create_all)
    if not _has_table('quotations'):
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
    _create_index_if_missing('ix_quotations_quote_code', 'quotations', ['quote_code'], unique=True, if_not_exists=True)
    _create_index_if_missing('ix_quotations_patient', 'quotations', ['patient'], unique=False, if_not_exists=True)
    _create_index_if_missing('ix_quotations_episode_id', 'quotations', ['episode_id'], unique=False, if_not_exists=True)
    _create_index_if_missing('ix_quotations_status', 'quotations', ['status'], unique=False, if_not_exists=True)

    if not _has_table('invoice_lines'):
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
    _create_index_if_missing('ix_invoice_lines_invoice_id', 'invoice_lines', ['invoice_id'], unique=False, if_not_exists=True)

    if not _has_table('payment_allocations'):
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
    _create_index_if_missing('ix_payment_allocations_payment_id', 'payment_allocations', ['payment_id'], unique=False, if_not_exists=True)
    _create_index_if_missing('ix_payment_allocations_invoice_id', 'payment_allocations', ['invoice_id'], unique=False, if_not_exists=True)
    _create_index_if_missing('uq_payment_alloc_pair', 'payment_allocations', ['payment_id', 'invoice_id'], unique=True, if_not_exists=True)

    # 2. Additive nullable / safe-default columns on existing tables (no drops, renames or backfills)
    additive_columns: list[tuple[str, list[sa.Column]]] = [
        ('patients', [
            sa.Column('alt_id_type', sa.String(length=50), nullable=True),
            sa.Column('alt_id_number', sa.String(length=100), nullable=True),
            sa.Column('qr_token', sa.String(length=64), nullable=True),
            sa.Column('qr_token_revoked_at', sa.DateTime(timezone=True), nullable=True),
        ]),
        ('rehabilitation_episodes', [
            sa.Column('home_program_active', sa.Boolean(), nullable=True, server_default=sa.text('false')),
        ]),
        ('assessments', [
            sa.Column('recommended_care_setting', sa.String(length=50), nullable=True),
        ]),
        ('care_plans', [
            sa.Column('billing_mode', sa.String(length=20), nullable=True, server_default='per_session'),
            sa.Column('quotation_id', sa.String(length=36), nullable=True),
            sa.Column('fee_per_session_paise', sa.BigInteger(), nullable=True),
            sa.Column('discount_pct', sa.Integer(), nullable=True, server_default='0'),
            sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('superseded_by', sa.String(length=36), nullable=True),
        ]),
        ('admissions', [
            sa.Column('admitting_doctor', sa.String(length=36), nullable=True),
            sa.Column('admit_date', sa.String(length=10), nullable=True),
            sa.Column('discharge_date', sa.String(length=10), nullable=True),
            sa.Column('daily_rate_paise', sa.BigInteger(), nullable=True),
            sa.Column('expected_stay', sa.Integer(), nullable=True),
        ]),
        ('charges', [
            sa.Column('source_type', sa.String(length=50), nullable=True),
            sa.Column('source_id', sa.String(length=64), nullable=True),
            sa.Column('voided_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('void_reason', sa.String(length=300), nullable=True),
        ]),
        ('invoices', [
            sa.Column('invoice_code', sa.String(length=50), nullable=True),
            sa.Column('episode_id', sa.String(length=36), nullable=True),
            sa.Column('quotation_id', sa.String(length=36), nullable=True),
            sa.Column('subtotal_paise', sa.BigInteger(), nullable=True),
            sa.Column('discount_paise', sa.BigInteger(), nullable=True),
            sa.Column('insurance_cover_paise', sa.BigInteger(), nullable=True),
        ]),
        ('payments', [
            sa.Column('receipt_code', sa.String(length=50), nullable=True),
        ]),
        ('clinical_discharges', [
            sa.Column('admission_id', sa.String(length=36), nullable=True),
            sa.Column('unpaid_balance_paise_snapshot', sa.BigInteger(), nullable=True),
            sa.Column('dues_acknowledged_reason', sa.String(length=500), nullable=True),
        ]),
    ]
    for table_name, columns in additive_columns:
        existing_cols = _existing_columns(table_name)
        for col in columns:
            if col.name not in existing_cols:
                op.add_column(table_name, col)

    # 3. Zero-violation CHECK constraints
    check_specs: list[tuple[str, list[sa.CheckConstraint], list[tuple[str, str]]]] = [
        ('admissions', [], [
            ('chk_admissions_status', "status IN ('Active','Discharged')"),
            ('chk_admissions_discharge_date', 'discharge_date IS NULL OR admit_date IS NULL OR discharge_date >= admit_date'),
        ]),
        ('assessments', [], [
            ('chk_assessments_status', "status IS NULL OR status IN ('Waiting','Draft','Pending review','Awaiting review','Signed','Returned')"),
        ]),
        ('care_plans', [], [
            ('chk_care_plans_status', "status IN ('Draft','Active','Completed','Superseded','Discontinued')"),
            ('chk_care_plans_total_sessions', 'total_sessions IS NULL OR (total_sessions >= 1 AND total_sessions <= 100)'),
            ('chk_care_plans_billing_mode', "billing_mode IS NULL OR billing_mode IN ('package','per_session')"),
            ('chk_care_plans_discount_pct', 'discount_pct IS NULL OR (discount_pct >= 0 AND discount_pct <= 100)'),
        ]),
        ('appointments', [sa.CheckConstraint('duration >= 15 AND duration <= 120')], [
            ('chk_appointments_status', "status IN ('Scheduled','Booked','Arrived','In session','Completed','Cancelled','No-show')"),
        ]),
        ('session_notes', [], [
            ('chk_session_notes_pain_range', '(pain_before IS NULL OR (pain_before >= 0 AND pain_before <= 10)) AND (pain_after IS NULL OR (pain_after >= 0 AND pain_after <= 10))'),
        ]),
        ('invoices', [], [
            ('chk_invoices_total_nonneg', 'total >= 0'),
            ('chk_invoices_status', "status IN ('Unpaid','Partial','Paid','Void')"),
        ]),
        ('payments', [sa.CheckConstraint('amount > 0')], [
            ('chk_payments_method', "method IN ('Cash','UPI','Card','Bank transfer','Insurance')"),
        ]),
    ]
    is_pg = _is_pg()
    for table_name, preserved_table_args, checks in check_specs:
        existing_checks = _existing_checks(table_name)
        missing_checks = [(name, expr) for name, expr in checks if name not in existing_checks]
        if not missing_checks:
            continue
        if is_pg:
            for name, expr in missing_checks:
                op.create_check_constraint(name, table_name, expr)
        else:
            batch_kwargs = {'table_args': preserved_table_args} if preserved_table_args else {}
            with op.batch_alter_table(table_name, **batch_kwargs) as b:
                for name, expr in missing_checks:
                    b.create_check_constraint(name, expr)

    # 4. Zero-violation partial unique indexes
    nonempty = lambda col: sa.text(f"{col} IS NOT NULL AND {col} != ''")
    partial_unique_indexes: list[tuple[str, str, list[str], sa.TextClause]] = [
        ('uq_patients_patient_code', 'patients', ['patient_code'], nonempty('patient_code')),
        ('uq_patients_qr_token', 'patients', ['qr_token'], nonempty('qr_token')),
        ('uq_episodes_episode_code', 'rehabilitation_episodes', ['episode_code'], nonempty('episode_code')),
        ('uq_episodes_one_active_per_patient', 'rehabilitation_episodes', ['patient'], sa.text("status = 'Active'")),
        ('uq_assessments_assessment_code', 'assessments', ['assessment_code'], nonempty('assessment_code')),
        ('uq_care_plans_plan_code', 'care_plans', ['plan_code'], nonempty('plan_code')),
        ('uq_care_plans_one_active_per_episode', 'care_plans', ['episode_id'], sa.text("status = 'Active' AND episode_id IS NOT NULL")),
        ('uq_admissions_admission_code', 'admissions', ['admission_code'], nonempty('admission_code')),
        ('uq_session_notes_session_code', 'session_notes', ['session_code'], nonempty('session_code')),
        ('uq_charges_source_active', 'charges', ['source_type', 'source_id'], sa.text('source_type IS NOT NULL AND source_id IS NOT NULL AND voided_at IS NULL')),
        ('uq_invoices_invoice_code', 'invoices', ['invoice_code'], nonempty('invoice_code')),
        ('uq_payments_receipt_code', 'payments', ['receipt_code'], nonempty('receipt_code')),
        ('uq_discharges_discharge_code', 'clinical_discharges', ['discharge_code'], nonempty('discharge_code')),
        ('uq_discharges_episode_id', 'clinical_discharges', ['episode_id'], nonempty('episode_id')),
        ('uq_pharmacy_purchases_number', 'pharmacy_purchases', ['purchase_number'], nonempty('purchase_number')),
    ]
    for idx_name, tbl, cols, where_clause in partial_unique_indexes:
        _create_index_if_missing(
            idx_name,
            tbl,
            cols,
            unique=True,
            if_not_exists=True,
            postgresql_where=where_clause,
            sqlite_where=where_clause,
        )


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
        if idx in _existing_indexes(tbl):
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
        if col in _existing_columns(tbl):
            op.drop_column(tbl, col)

    for tbl in ('payment_allocations', 'invoice_lines', 'quotations'):
        if _has_table(tbl):
            op.drop_table(tbl)
