"""0012 add optional lunch break columns to working_hours.

Revision ID: 0012_working_hours_lunch_break
Revises: 0011_patient_dob_approx_guardian_active
Create Date: 2026-12-09
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0012_working_hours_lunch_break"
down_revision = "0011_patient_dob_approx_guardian_active"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("working_hours") as batch_op:
        batch_op.add_column(sa.Column("break_start", sa.Time(), nullable=True))
        batch_op.add_column(sa.Column("break_end", sa.Time(), nullable=True))
        batch_op.create_check_constraint(
            op.f("ck_working_hours_break_both_or_neither"),
            "(break_start IS NULL AND break_end IS NULL) OR (break_start IS NOT NULL AND break_end IS NOT NULL)",
        )
        batch_op.create_check_constraint(
            op.f("ck_working_hours_break_inside_shift"),
            "break_start IS NULL OR (break_start > start_time AND break_end > break_start AND break_end < end_time)",
        )


def downgrade() -> None:
    with op.batch_alter_table("working_hours") as batch_op:
        batch_op.drop_constraint(op.f("ck_working_hours_break_inside_shift"), type_="check")
        batch_op.drop_constraint(op.f("ck_working_hours_break_both_or_neither"), type_="check")
        batch_op.drop_column("break_end")
        batch_op.drop_column("break_start")
