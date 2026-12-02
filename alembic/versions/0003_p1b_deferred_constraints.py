"""p1b deferred constraints: supplier unique, medicine+batch unique, payroll->employee FK, and episode care setting CHECK.

Revision ID: 0003_p1b_deferred_constraints
Revises: 0002_p1_additive_schema
Create Date: 2026-12-02 14:30:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0003_p1b_deferred_constraints'
down_revision: Union[str, Sequence[str], None] = '0002_p1_additive_schema'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _is_pg() -> bool:
    return op.get_bind().dialect.name == 'postgresql'


def _has_index(table_name: str, index_name: str) -> bool:
    bind = op.get_bind()
    if bind.dialect.name == 'sqlite':
        row = bind.execute(
            sa.text("SELECT 1 FROM sqlite_master WHERE type='index' AND tbl_name=:tbl AND name=:name"),
            {'tbl': table_name, 'name': index_name},
        ).fetchone()
        return row is not None
    if bind.dialect.name == 'postgresql':
        row = bind.execute(
            sa.text("SELECT 1 FROM pg_indexes WHERE tablename=:tbl AND indexname=:name"),
            {'tbl': table_name, 'name': index_name},
        ).fetchone()
        return row is not None
    return any(ix.get('name') == index_name for ix in sa.inspect(bind).get_indexes(table_name))


def _has_check(table_name: str, check_name: str) -> bool:
    bind = op.get_bind()
    return any(chk.get('name') == check_name for chk in sa.inspect(bind).get_check_constraints(table_name))


def _has_fk(table_name: str, constrained_cols: list[str], referred_table: str) -> bool:
    bind = op.get_bind()
    for fk in sa.inspect(bind).get_foreign_keys(table_name):
        if fk.get('constrained_columns') == constrained_cols and fk.get('referred_table') == referred_table:
            return True
    return False


def _has_named_fk(table_name: str, fk_name: str) -> bool:
    bind = op.get_bind()
    return any(fk.get('name') == fk_name for fk in sa.inspect(bind).get_foreign_keys(table_name))


def upgrade() -> None:
    bind = op.get_bind()

    # Guard: never allow orphan hrms_payroll rows even if migration is invoked directly.
    orphan_cnt = bind.execute(
        sa.text('SELECT COUNT(*) FROM hrms_payroll WHERE employee_id NOT IN (SELECT id FROM hrms_employees)')
    ).scalar_one()
    if int(orphan_cnt or 0) > 0:
        raise RuntimeError(
            f'Refusing to apply 0003: {orphan_cnt} orphan hrms_payroll row(s) found. Run scripts/cleanup_dummy_data.py first.'
        )

    # 1. Supplier name unique (case-insensitive, trimmed)
    if not _has_index('pharmacy_suppliers', 'uq_pharmacy_suppliers_name_ci'):
        op.create_index(
            'uq_pharmacy_suppliers_name_ci',
            'pharmacy_suppliers',
            [sa.text('lower(trim(name))')],
            unique=True,
        )

    # 2. Medicine name + batch_number unique (case-insensitive, trimmed)
    if not _has_index('pharmacy_medicines', 'uq_pharmacy_medicines_name_batch_ci'):
        op.create_index(
            'uq_pharmacy_medicines_name_batch_ci',
            'pharmacy_medicines',
            [sa.text('lower(trim(name))'), sa.text('lower(trim(batch_number))')],
            unique=True,
        )

    # 3. Foreign key from hrms_payroll.employee_id -> hrms_employees.id
    if not _has_fk('hrms_payroll', ['employee_id'], 'hrms_employees'):
        if _is_pg():
            op.create_foreign_key(
                'fk_hrms_payroll_employee',
                'hrms_payroll',
                'hrms_employees',
                ['employee_id'],
                ['id'],
            )
        else:
            with op.batch_alter_table('hrms_payroll') as b:
                b.create_foreign_key(
                    'fk_hrms_payroll_employee',
                    'hrms_employees',
                    ['employee_id'],
                    ['id'],
                )

    # 4. Canonical care setting CHECK on rehabilitation_episodes.recommended_care_setting
    if not _has_check('rehabilitation_episodes', 'chk_episodes_recommended_cs_canonical'):
        expr = "recommended_care_setting IS NULL OR recommended_care_setting IN ('OPD','IPD','Home')"
        if _is_pg():
            op.create_check_constraint('chk_episodes_recommended_cs_canonical', 'rehabilitation_episodes', expr)
        else:
            with op.batch_alter_table('rehabilitation_episodes') as b:
                b.create_check_constraint('chk_episodes_recommended_cs_canonical', expr)

    # 5. Ensure invoices.episode_id foreign key matches ORM model
    if not _has_fk('invoices', ['episode_id'], 'rehabilitation_episodes'):
        if _is_pg():
            op.create_foreign_key(
                'fk_invoices_episode_id',
                'invoices',
                'rehabilitation_episodes',
                ['episode_id'],
                ['id'],
            )
        else:
            with op.batch_alter_table('invoices') as b:
                b.create_foreign_key(
                    'fk_invoices_episode_id',
                    'rehabilitation_episodes',
                    ['episode_id'],
                    ['id'],
                )


def downgrade() -> None:
    if _has_named_fk('invoices', 'fk_invoices_episode_id'):
        if _is_pg():
            op.drop_constraint('fk_invoices_episode_id', 'invoices', type_='foreignkey')
        else:
            with op.batch_alter_table('invoices') as b:
                b.drop_constraint('fk_invoices_episode_id', type_='foreignkey')

    if _has_check('rehabilitation_episodes', 'chk_episodes_recommended_cs_canonical'):
        if _is_pg():
            op.drop_constraint('chk_episodes_recommended_cs_canonical', 'rehabilitation_episodes', type_='check')
        else:
            with op.batch_alter_table('rehabilitation_episodes') as b:
                b.drop_constraint('chk_episodes_recommended_cs_canonical', type_='check')

    if _has_named_fk('hrms_payroll', 'fk_hrms_payroll_employee'):
        if _is_pg():
            op.drop_constraint('fk_hrms_payroll_employee', 'hrms_payroll', type_='foreignkey')
        else:
            with op.batch_alter_table('hrms_payroll') as b:
                b.drop_constraint('fk_hrms_payroll_employee', type_='foreignkey')

    if _has_index('pharmacy_medicines', 'uq_pharmacy_medicines_name_batch_ci'):
        op.drop_index('uq_pharmacy_medicines_name_batch_ci', table_name='pharmacy_medicines')

    if _has_index('pharmacy_suppliers', 'uq_pharmacy_suppliers_name_ci'):
        op.drop_index('uq_pharmacy_suppliers_name_ci', table_name='pharmacy_suppliers')
