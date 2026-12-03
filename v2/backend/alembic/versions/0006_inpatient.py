"""0006 inpatient tables.

Revision ID: 0006_inpatient
Revises: 0005_care_plan_and_discharge
Create Date: 2026-12-03
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.models.enums import (
    AdmissionStatus,
    HousekeepingStatus,
    NursingTaskStatus,
    ShiftName,
    enum_values,
)

revision = "0006_inpatient"
down_revision = "0005_care_plan_and_discharge"
branch_labels = None
depends_on = None


def _in_list(column: str, values: tuple[str, ...]) -> str:
    quoted = ", ".join(f"'{v}'" for v in values)
    return f"{column} IN ({quoted})"


def upgrade() -> None:
    op.create_table(
        "ward",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("ward_type_value", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_ward_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_ward_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_ward_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ward")),
    )
    op.create_index(op.f("ix_ward_branch_id"), "ward", ["branch_id"], unique=False)
    op.create_index(op.f("ix_ward_created_by_staff_id"), "ward", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_ward_updated_by_staff_id"), "ward", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "room",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("ward_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_room_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_room_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["ward_id"], ["ward.id"], name=op.f("fk_room_ward_id_ward"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_room")),
    )
    op.create_index(op.f("ix_room_created_by_staff_id"), "room", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_room_updated_by_staff_id"), "room", ["updated_by_staff_id"], unique=False)
    op.create_index(op.f("ix_room_ward_id"), "room", ["ward_id"], unique=False)

    op.create_table(
        "bed",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("ward_id", sa.Integer(), nullable=False),
        sa.Column("room_id", sa.Integer(), nullable=True),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("housekeeping_status", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("housekeeping_status", enum_values(HousekeepingStatus)), name=op.f("ck_bed_housekeeping_status_enum")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_bed_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["room_id"], ["room.id"], name=op.f("fk_bed_room_id_room"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_bed_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["ward_id"], ["ward.id"], name=op.f("fk_bed_ward_id_ward"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bed")),
        sa.UniqueConstraint("ward_id", "code", name="uq_bed_ward_id_code"),
    )
    op.create_index(op.f("ix_bed_created_by_staff_id"), "bed", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_bed_room_id"), "bed", ["room_id"], unique=False)
    op.create_index(op.f("ix_bed_updated_by_staff_id"), "bed", ["updated_by_staff_id"], unique=False)
    op.create_index(op.f("ix_bed_ward_id"), "bed", ["ward_id"], unique=False)

    op.create_table(
        "admission",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("episode_id", sa.Integer(), nullable=False),
        sa.Column("admission_advice_id", sa.Integer(), nullable=True),
        sa.Column("ordered_by_staff_id", sa.Integer(), nullable=False),
        sa.Column("admitted_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("admitted_by_staff_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("expected_stay_days", sa.Integer(), nullable=True),
        sa.Column("attendant_name", sa.Text(), nullable=True),
        sa.Column("attendant_phone", sa.Text(), nullable=True),
        sa.Column("insurance_value", sa.Text(), nullable=True),
        sa.Column("discharged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("expected_stay_days IS NULL OR expected_stay_days >= 1", name=op.f("ck_admission_expected_stay_positive")),
        sa.CheckConstraint(_in_list("status", enum_values(AdmissionStatus)), name=op.f("ck_admission_status_enum")),
        sa.ForeignKeyConstraint(["admission_advice_id"], ["admission_advice.id"], name=op.f("fk_admission_admission_advice_id_admission_advice"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["admitted_by_staff_id"], ["staff.id"], name=op.f("fk_admission_admitted_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_admission_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_admission_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episode.id"], name=op.f("fk_admission_episode_id_episode"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["ordered_by_staff_id"], ["staff.id"], name=op.f("fk_admission_ordered_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patient.id"], name=op.f("fk_admission_patient_id_patient"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_admission_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admission")),
        sa.UniqueConstraint("code", name=op.f("uq_admission_code")),
    )
    op.create_index(op.f("ix_admission_admission_advice_id"), "admission", ["admission_advice_id"], unique=False)
    op.create_index(op.f("ix_admission_admitted_by_staff_id"), "admission", ["admitted_by_staff_id"], unique=False)
    op.create_index(op.f("ix_admission_branch_id"), "admission", ["branch_id"], unique=False)
    op.create_index(op.f("ix_admission_created_by_staff_id"), "admission", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_admission_episode_id"), "admission", ["episode_id"], unique=False)
    op.create_index(op.f("ix_admission_ordered_by_staff_id"), "admission", ["ordered_by_staff_id"], unique=False)
    op.create_index(op.f("ix_admission_patient_id"), "admission", ["patient_id"], unique=False)
    op.create_index(op.f("ix_admission_updated_by_staff_id"), "admission", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "bed_assignment",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("admission_id", sa.Integer(), nullable=False),
        sa.Column("bed_id", sa.Integer(), nullable=False),
        sa.Column("from_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("to_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("by_staff_id", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("to_at IS NULL OR to_at >= from_at", name=op.f("ck_bed_assignment_to_at_after_from_at")),
        sa.ForeignKeyConstraint(["admission_id"], ["admission.id"], name=op.f("fk_bed_assignment_admission_id_admission"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["bed_id"], ["bed.id"], name=op.f("fk_bed_assignment_bed_id_bed"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["by_staff_id"], ["staff.id"], name=op.f("fk_bed_assignment_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_bed_assignment_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_bed_assignment_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bed_assignment")),
    )
    op.create_index(op.f("ix_bed_assignment_admission_id"), "bed_assignment", ["admission_id"], unique=False)
    op.create_index(op.f("ix_bed_assignment_bed_id"), "bed_assignment", ["bed_id"], unique=False)
    op.create_index(op.f("ix_bed_assignment_by_staff_id"), "bed_assignment", ["by_staff_id"], unique=False)
    op.create_index(op.f("ix_bed_assignment_created_by_staff_id"), "bed_assignment", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_bed_assignment_updated_by_staff_id"), "bed_assignment", ["updated_by_staff_id"], unique=False)
    op.create_index(
        "uq_bed_assignment_open_admission",
        "bed_assignment",
        ["admission_id"],
        unique=True,
        sqlite_where=sa.text("to_at IS NULL"),
        postgresql_where=sa.text("to_at IS NULL"),
    )
    op.create_index(
        "uq_bed_assignment_open_bed",
        "bed_assignment",
        ["bed_id"],
        unique=True,
        sqlite_where=sa.text("to_at IS NULL"),
        postgresql_where=sa.text("to_at IS NULL"),
    )

    op.create_table(
        "nursing_task",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("admission_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("shift", sa.Text(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("done_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("done_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("shift", enum_values(ShiftName)), name=op.f("ck_nursing_task_shift_enum")),
        sa.CheckConstraint(_in_list("status", enum_values(NursingTaskStatus)), name=op.f("ck_nursing_task_status_enum")),
        sa.ForeignKeyConstraint(["admission_id"], ["admission.id"], name=op.f("fk_nursing_task_admission_id_admission"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_nursing_task_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["done_by_staff_id"], ["staff.id"], name=op.f("fk_nursing_task_done_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_nursing_task_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_nursing_task")),
    )
    op.create_index(op.f("ix_nursing_task_admission_id"), "nursing_task", ["admission_id"], unique=False)
    op.create_index(op.f("ix_nursing_task_created_by_staff_id"), "nursing_task", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_nursing_task_done_by_staff_id"), "nursing_task", ["done_by_staff_id"], unique=False)
    op.create_index(op.f("ix_nursing_task_updated_by_staff_id"), "nursing_task", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "shift_handover",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("admission_id", sa.Integer(), nullable=True),
        sa.Column("ward_id", sa.Integer(), nullable=False),
        sa.Column("from_staff_id", sa.Integer(), nullable=False),
        sa.Column("shift", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("acknowledged_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("shift", enum_values(ShiftName)), name=op.f("ck_shift_handover_shift_enum")),
        sa.ForeignKeyConstraint(["acknowledged_by_staff_id"], ["staff.id"], name=op.f("fk_shift_handover_acknowledged_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["admission_id"], ["admission.id"], name=op.f("fk_shift_handover_admission_id_admission"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_shift_handover_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["from_staff_id"], ["staff.id"], name=op.f("fk_shift_handover_from_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_shift_handover_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["ward_id"], ["ward.id"], name=op.f("fk_shift_handover_ward_id_ward"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shift_handover")),
    )
    op.create_index(op.f("ix_shift_handover_acknowledged_by_staff_id"), "shift_handover", ["acknowledged_by_staff_id"], unique=False)
    op.create_index(op.f("ix_shift_handover_admission_id"), "shift_handover", ["admission_id"], unique=False)
    op.create_index(op.f("ix_shift_handover_created_by_staff_id"), "shift_handover", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_shift_handover_from_staff_id"), "shift_handover", ["from_staff_id"], unique=False)
    op.create_index(op.f("ix_shift_handover_updated_by_staff_id"), "shift_handover", ["updated_by_staff_id"], unique=False)
    op.create_index(op.f("ix_shift_handover_ward_id"), "shift_handover", ["ward_id"], unique=False)

    op.create_table(
        "staff_ward",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("staff_id", sa.Integer(), nullable=False),
        sa.Column("ward_id", sa.Integer(), nullable=False),
        sa.Column("from_date", sa.Date(), nullable=False),
        sa.Column("to_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("to_date IS NULL OR to_date >= from_date", name=op.f("ck_staff_ward_to_date_after_from_date")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_staff_ward_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["staff_id"], ["staff.id"], name=op.f("fk_staff_ward_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_staff_ward_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["ward_id"], ["ward.id"], name=op.f("fk_staff_ward_ward_id_ward"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_staff_ward")),
    )
    op.create_index(op.f("ix_staff_ward_created_by_staff_id"), "staff_ward", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_staff_ward_staff_id"), "staff_ward", ["staff_id"], unique=False)
    op.create_index(op.f("ix_staff_ward_updated_by_staff_id"), "staff_ward", ["updated_by_staff_id"], unique=False)
    op.create_index(op.f("ix_staff_ward_ward_id"), "staff_ward", ["ward_id"], unique=False)

    with op.batch_alter_table("vitals") as batch_op:
        batch_op.create_foreign_key(
            "fk_vitals_admission_id_admission",
            "admission",
            ["admission_id"],
            ["id"],
            ondelete="RESTRICT",
        )

    with op.batch_alter_table("admission_advice") as batch_op:
        batch_op.create_foreign_key(
            "fk_admission_advice_admission_id_admission",
            "admission",
            ["admission_id"],
            ["id"],
            ondelete="RESTRICT",
        )


def downgrade() -> None:
    with op.batch_alter_table("admission_advice") as batch_op:
        batch_op.drop_constraint("fk_admission_advice_admission_id_admission", type_="foreignkey")

    with op.batch_alter_table("vitals") as batch_op:
        batch_op.drop_constraint("fk_vitals_admission_id_admission", type_="foreignkey")

    op.drop_table("staff_ward")
    op.drop_table("shift_handover")
    op.drop_table("nursing_task")
    op.drop_table("bed_assignment")
    op.drop_table("admission")
    op.drop_table("bed")
    op.drop_table("room")
    op.drop_table("ward")
