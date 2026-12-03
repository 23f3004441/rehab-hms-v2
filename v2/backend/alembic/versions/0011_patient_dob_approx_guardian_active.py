"""0011 patient approximate DOB flag and patient_guardian active status fields.

Revision ID: 0011_patient_dob_approx_guardian_active
Revises: 0010_views_and_triggers
Create Date: 2026-12-03
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0011_patient_dob_approx_guardian_active"
down_revision = "0010_views_and_triggers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "patient",
        sa.Column(
            "dob_is_approximate",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )

    with op.batch_alter_table("patient_guardian") as batch_op:
        batch_op.add_column(
            sa.Column(
                "is_active",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            )
        )
        batch_op.add_column(
            sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(
            sa.Column("deactivated_by_staff_id", sa.Integer(), nullable=True)
        )
        batch_op.create_foreign_key(
            op.f("fk_patient_guardian_deactivated_by_staff_id_staff"),
            "staff",
            ["deactivated_by_staff_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_index(
            op.f("ix_patient_guardian_deactivated_by_staff_id"),
            ["deactivated_by_staff_id"],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("patient_guardian") as batch_op:
        batch_op.drop_index(op.f("ix_patient_guardian_deactivated_by_staff_id"))
        batch_op.drop_constraint(
            op.f("fk_patient_guardian_deactivated_by_staff_id_staff"),
            type_="foreignkey",
        )
        batch_op.drop_column("deactivated_by_staff_id")
        batch_op.drop_column("deactivated_at")
        batch_op.drop_column("is_active")

    op.drop_column("patient", "dob_is_approximate")
