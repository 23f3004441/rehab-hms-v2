"""0016 DB-2B: patient demographics, outcome measure depth, equipment, exercise defaults, lab test details, diagnostic centres, HR fields, therapy templates.

Revision ID: 0016_db_2b
Revises: 0015_billing_3
Create Date: 2026-12-11 16:15:39.093696
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = '0016_db_2b'
down_revision = '0015_billing_3'
branch_labels = None
depends_on = None

BLOOD_GROUPS = ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-", "unknown")
MARITAL = ("single", "married", "divorced", "widowed", "separated")
PRIORITIES = ("normal", "high", "urgent")
EMPLOYMENT = ("full_time", "part_time", "contract", "consultant", "visiting", "intern")
EQUIP_STATUS = ("in_service", "under_maintenance", "out_of_service", "retired")
SAMPLE_TYPES = ("blood", "serum", "urine", "stool", "swab", "sputum", "fluid", "tissue", "other")
OBS_STATUS = ("recorded", "not_recorded", "not_applicable", "unable_to_assess", "declined")
SIDES = ("left", "right", "both", "na")


def _in(column: str, values: tuple[str, ...], nullable: bool) -> str:
    quoted = ", ".join(f"'{v}'" for v in values)
    expr = f"{column} IN ({quoted})"
    return f"({column} IS NULL OR {expr})" if nullable else expr


def _add_col(table: str, column: str, ddl: str, check: tuple[str, str] | None = None) -> None:
    """ADD COLUMN without rebuilding the table (keeps expression indexes). Named CHECK is column level."""
    sql = f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"
    if check is not None:
        sql += f" CONSTRAINT ck_{table}_{check[0]} CHECK ({check[1]})"
    op.execute(sa.text(sql))


def _save_and_drop_views() -> list[tuple[str, str]]:
    """SQLite rebuilds tables for some ALTERs and refuses while views reference them: save, drop, restore."""
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        return []
    rows = bind.execute(sa.text("SELECT name, sql FROM sqlite_master WHERE type = 'view' ORDER BY rowid")).all()
    saved = [(r[0], r[1]) for r in rows]
    for name, _sql in reversed(saved):
        op.execute(sa.text(f"DROP VIEW IF EXISTS {name}"))
    return saved


def _restore_views(saved: list[tuple[str, str]]) -> None:
    for _name, sql in saved:
        op.execute(sa.text(sql))


def upgrade() -> None:
    saved_views = _save_and_drop_views()
    op.create_table('staff_pay_component',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('staff_id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('amount_paise', sa.Integer(), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('updated_by_staff_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_by_staff_id', sa.Integer(), nullable=True),
    sa.CheckConstraint("kind IN ('allowance', 'deduction')", name=op.f('ck_staff_pay_component_kind_enum')),
    sa.CheckConstraint('amount_paise >= 0', name=op.f('ck_staff_pay_component_amount_paise_non_negative')),
    sa.CheckConstraint('length(trim(name)) > 0', name=op.f('ck_staff_pay_component_name_non_empty')),
    sa.ForeignKeyConstraint(['created_by_staff_id'], ['staff.id'], name=op.f('fk_staff_pay_component_created_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['staff_id'], ['staff.id'], name=op.f('fk_staff_pay_component_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['updated_by_staff_id'], ['staff.id'], name=op.f('fk_staff_pay_component_updated_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_staff_pay_component')),
    sa.UniqueConstraint('staff_id', 'kind', 'name', name='uq_staff_pay_component_name')
    )
    with op.batch_alter_table('staff_pay_component', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_staff_pay_component_created_by_staff_id'), ['created_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_staff_pay_component_staff_id'), ['staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_staff_pay_component_updated_by_staff_id'), ['updated_by_staff_id'], unique=False)

    op.create_table('diagnostic_centre',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('branch_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('contact_person', sa.Text(), nullable=True),
    sa.Column('phone', sa.Text(), nullable=True),
    sa.Column('email', sa.Text(), nullable=True),
    sa.Column('address', sa.Text(), nullable=True),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('updated_by_staff_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_by_staff_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['branch_id'], ['branch.id'], name=op.f('fk_diagnostic_centre_branch_id_branch'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by_staff_id'], ['staff.id'], name=op.f('fk_diagnostic_centre_created_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['updated_by_staff_id'], ['staff.id'], name=op.f('fk_diagnostic_centre_updated_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_diagnostic_centre')),
    sa.UniqueConstraint('code', name=op.f('uq_diagnostic_centre_code'))
    )
    with op.batch_alter_table('diagnostic_centre', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_diagnostic_centre_branch_id'), ['branch_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_diagnostic_centre_created_by_staff_id'), ['created_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_diagnostic_centre_updated_by_staff_id'), ['updated_by_staff_id'], unique=False)

    op.create_table('therapy_template',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('branch_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('body_region', sa.Text(), nullable=True),
    sa.Column('note_text', sa.Text(), nullable=False),
    sa.Column('modalities', sa.Text(), nullable=True),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('updated_by_staff_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_by_staff_id', sa.Integer(), nullable=True),
    sa.CheckConstraint('length(trim(note_text)) > 0', name=op.f('ck_therapy_template_note_text_non_empty')),
    sa.ForeignKeyConstraint(['branch_id'], ['branch.id'], name=op.f('fk_therapy_template_branch_id_branch'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by_staff_id'], ['staff.id'], name=op.f('fk_therapy_template_created_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['updated_by_staff_id'], ['staff.id'], name=op.f('fk_therapy_template_updated_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_therapy_template')),
    sa.UniqueConstraint('code', name=op.f('uq_therapy_template_code'))
    )
    with op.batch_alter_table('therapy_template', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_therapy_template_branch_id'), ['branch_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_therapy_template_created_by_staff_id'), ['created_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_therapy_template_updated_by_staff_id'), ['updated_by_staff_id'], unique=False)

    op.create_table('therapy_template_exercise',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('template_id', sa.Integer(), nullable=False),
    sa.Column('exercise_id', sa.Integer(), nullable=False),
    sa.Column('sets', sa.Integer(), nullable=True),
    sa.Column('reps', sa.Integer(), nullable=True),
    sa.Column('sort_order', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_by_staff_id', sa.Integer(), nullable=True),
    sa.CheckConstraint('reps IS NULL OR (reps BETWEEN 1 AND 500)', name=op.f('ck_therapy_template_exercise_reps_range')),
    sa.CheckConstraint('sets IS NULL OR (sets BETWEEN 1 AND 50)', name=op.f('ck_therapy_template_exercise_sets_range')),
    sa.ForeignKeyConstraint(['created_by_staff_id'], ['staff.id'], name=op.f('fk_therapy_template_exercise_created_by_staff_id_staff'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['exercise_id'], ['exercise.id'], name=op.f('fk_therapy_template_exercise_exercise_id_exercise'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['template_id'], ['therapy_template.id'], name=op.f('fk_therapy_template_exercise_template_id_therapy_template'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_therapy_template_exercise')),
    sa.UniqueConstraint('template_id', 'exercise_id', name='uq_therapy_template_exercise_pair')
    )
    with op.batch_alter_table('therapy_template_exercise', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_therapy_template_exercise_created_by_staff_id'), ['created_by_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_therapy_template_exercise_exercise_id'), ['exercise_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_therapy_template_exercise_template_id'), ['template_id'], unique=False)

    # Plain ALTER TABLE ADD COLUMN for patient and staff keeps their expression indexes intact.
    _add_col("patient", "email", "TEXT")
    _add_col("patient", "blood_group", "TEXT", check=("blood_group_enum", _in("blood_group", BLOOD_GROUPS, True)))
    _add_col("patient", "marital_status", "TEXT", check=("marital_status_enum", _in("marital_status", MARITAL, True)))
    _add_col(
        "patient", "priority", "TEXT NOT NULL DEFAULT 'normal'",
        check=("priority_enum", _in("priority", PRIORITIES, False)),
    )
    _add_col("patient", "referring_doctor", "TEXT")
    _add_col("patient", "referral_centre", "TEXT")
    _add_col("patient", "known_conditions", "TEXT")
    _add_col("staff", "employment_type", "TEXT", check=("employment_type_enum", _in("employment_type", EMPLOYMENT, True)))
    _add_col("staff", "weekly_off", "TEXT")

    with op.batch_alter_table('exercise', schema=None) as batch_op:
        batch_op.add_column(sa.Column('default_sets', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('default_reps', sa.Integer(), nullable=True))
        batch_op.create_check_constraint(
            op.f('ck_exercise_default_sets_range'), 'default_sets IS NULL OR (default_sets BETWEEN 1 AND 50)')
        batch_op.create_check_constraint(
            op.f('ck_exercise_default_reps_range'), 'default_reps IS NULL OR (default_reps BETWEEN 1 AND 500)')

    with op.batch_alter_table('external_referral', schema=None) as batch_op:
        batch_op.add_column(sa.Column('diagnostic_centre_id', sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f('ix_external_referral_diagnostic_centre_id'), ['diagnostic_centre_id'], unique=False)
        batch_op.create_foreign_key(batch_op.f('fk_external_referral_diagnostic_centre_id_diagnostic_centre'), 'diagnostic_centre', ['diagnostic_centre_id'], ['id'], ondelete='RESTRICT')

    with op.batch_alter_table('inventory_item', schema=None) as batch_op:
        batch_op.add_column(sa.Column('serial_number', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('last_service_date', sa.Date(), nullable=True))
        batch_op.add_column(sa.Column('next_service_due', sa.Date(), nullable=True))
        batch_op.add_column(sa.Column('equipment_status', sa.Text(), nullable=True))
        batch_op.create_check_constraint(
            op.f('ck_inventory_item_equipment_status_enum'), _in("equipment_status", EQUIP_STATUS, True))
        batch_op.create_check_constraint(
            op.f('ck_inventory_item_equipment_fields_only_for_equipment'),
            "kind = 'equipment' OR (serial_number IS NULL AND last_service_date IS NULL "
            "AND next_service_due IS NULL AND equipment_status IS NULL)")
        batch_op.create_check_constraint(
            op.f('ck_inventory_item_next_service_after_last'),
            'next_service_due IS NULL OR last_service_date IS NULL OR next_service_due >= last_service_date')

    with op.batch_alter_table('lab_test', schema=None) as batch_op:
        batch_op.add_column(sa.Column('sample_type', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('fasting_required', sa.Boolean(), server_default=sa.text('0'), nullable=False))
        batch_op.add_column(sa.Column('turnaround_hours', sa.Integer(), nullable=True))
        batch_op.create_check_constraint(op.f('ck_lab_test_sample_type_enum'), _in("sample_type", SAMPLE_TYPES, True))
        batch_op.create_check_constraint(
            op.f('ck_lab_test_turnaround_hours_range'),
            'turnaround_hours IS NULL OR (turnaround_hours BETWEEN 1 AND 2160)')

    with op.batch_alter_table('measure_reading', schema=None) as batch_op:
        batch_op.add_column(sa.Column('observation_status', sa.Text(), server_default='recorded', nullable=False))
        batch_op.add_column(sa.Column('status_reason', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('body_region', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('side', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('movement', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('method', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('measure_version', sa.Text(), nullable=True))
        batch_op.alter_column('value', existing_type=sa.NUMERIC(precision=10, scale=2), nullable=True)
        batch_op.create_check_constraint(
            op.f('ck_measure_reading_observation_status_enum'), _in("observation_status", OBS_STATUS, False))
        batch_op.create_check_constraint(op.f('ck_measure_reading_side_enum'), _in("side", SIDES, True))
        batch_op.create_check_constraint(
            op.f('ck_measure_reading_value_matches_observation_status'),
            "(observation_status = 'recorded' AND value IS NOT NULL) "
            "OR (observation_status <> 'recorded' AND value IS NULL)")
        batch_op.create_check_constraint(
            op.f('ck_measure_reading_status_reason_required'),
            "observation_status NOT IN ('unable_to_assess', 'declined') "
            "OR (status_reason IS NOT NULL AND length(trim(status_reason)) >= 10)")

    with op.batch_alter_table('outcome_measure', schema=None) as batch_op:
        batch_op.add_column(sa.Column('version', sa.Text(), server_default='1', nullable=False))
        batch_op.add_column(sa.Column('uses_region', sa.Boolean(), server_default=sa.text('0'), nullable=False))
        batch_op.add_column(sa.Column('uses_side', sa.Boolean(), server_default=sa.text('0'), nullable=False))
        batch_op.add_column(sa.Column('uses_movement', sa.Boolean(), server_default=sa.text('0'), nullable=False))
        batch_op.add_column(sa.Column('keywords', sa.Text(), nullable=True))

    _restore_views(saved_views)


def downgrade() -> None:
    saved_views = _save_and_drop_views()
    with op.batch_alter_table('outcome_measure', schema=None) as batch_op:
        batch_op.drop_column('keywords')
        batch_op.drop_column('uses_movement')
        batch_op.drop_column('uses_side')
        batch_op.drop_column('uses_region')
        batch_op.drop_column('version')

    op.execute(sa.text("DELETE FROM measure_reading WHERE value IS NULL"))
    with op.batch_alter_table('measure_reading', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_measure_reading_status_reason_required'), type_='check')
        batch_op.drop_constraint(op.f('ck_measure_reading_value_matches_observation_status'), type_='check')
        batch_op.drop_constraint(op.f('ck_measure_reading_side_enum'), type_='check')
        batch_op.drop_constraint(op.f('ck_measure_reading_observation_status_enum'), type_='check')
        batch_op.alter_column('value', existing_type=sa.NUMERIC(precision=10, scale=2), nullable=False)
        batch_op.drop_column('measure_version')
        batch_op.drop_column('method')
        batch_op.drop_column('movement')
        batch_op.drop_column('side')
        batch_op.drop_column('body_region')
        batch_op.drop_column('status_reason')
        batch_op.drop_column('observation_status')

    with op.batch_alter_table('lab_test', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_lab_test_turnaround_hours_range'), type_='check')
        batch_op.drop_constraint(op.f('ck_lab_test_sample_type_enum'), type_='check')
        batch_op.drop_column('turnaround_hours')
        batch_op.drop_column('fasting_required')
        batch_op.drop_column('sample_type')

    with op.batch_alter_table('inventory_item', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_inventory_item_next_service_after_last'), type_='check')
        batch_op.drop_constraint(op.f('ck_inventory_item_equipment_fields_only_for_equipment'), type_='check')
        batch_op.drop_constraint(op.f('ck_inventory_item_equipment_status_enum'), type_='check')
        batch_op.drop_column('equipment_status')
        batch_op.drop_column('next_service_due')
        batch_op.drop_column('last_service_date')
        batch_op.drop_column('serial_number')

    with op.batch_alter_table('external_referral', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_external_referral_diagnostic_centre_id_diagnostic_centre'), type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_external_referral_diagnostic_centre_id'))
        batch_op.drop_column('diagnostic_centre_id')

    with op.batch_alter_table('exercise', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_exercise_default_reps_range'), type_='check')
        batch_op.drop_constraint(op.f('ck_exercise_default_sets_range'), type_='check')
        batch_op.drop_column('default_reps')
        batch_op.drop_column('default_sets')

    for table, col in (
        ("staff", "weekly_off"), ("staff", "employment_type"), ("patient", "known_conditions"),
        ("patient", "referral_centre"), ("patient", "referring_doctor"), ("patient", "priority"),
        ("patient", "marital_status"), ("patient", "blood_group"), ("patient", "email"),
    ):
        op.execute(sa.text(f"ALTER TABLE {table} DROP COLUMN {col}"))

    with op.batch_alter_table('therapy_template_exercise', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_therapy_template_exercise_template_id'))
        batch_op.drop_index(batch_op.f('ix_therapy_template_exercise_exercise_id'))
        batch_op.drop_index(batch_op.f('ix_therapy_template_exercise_created_by_staff_id'))

    op.drop_table('therapy_template_exercise')
    with op.batch_alter_table('therapy_template', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_therapy_template_updated_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_therapy_template_created_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_therapy_template_branch_id'))

    op.drop_table('therapy_template')
    with op.batch_alter_table('diagnostic_centre', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_diagnostic_centre_updated_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_diagnostic_centre_created_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_diagnostic_centre_branch_id'))

    op.drop_table('diagnostic_centre')
    with op.batch_alter_table('staff_pay_component', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_staff_pay_component_updated_by_staff_id'))
        batch_op.drop_index(batch_op.f('ix_staff_pay_component_staff_id'))
        batch_op.drop_index(batch_op.f('ix_staff_pay_component_created_by_staff_id'))

    op.drop_table('staff_pay_component')
    _restore_views(saved_views)
