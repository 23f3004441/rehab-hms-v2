"""0003 patient and enquiry tables.

Revision ID: 0003_patients
Revises: 0002_catalogues
Create Date: 2026-12-03
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.models.enums import (
    AllergySeverity,
    EnquiryStatus,
    NoIdBasis,
    PatientStatus,
    Sex,
    enum_values,
)

revision = "0003_patients"
down_revision = "0002_catalogues"
branch_labels = None
depends_on = None

_AADHAAR_DIGIT_CHECKS = " AND ".join(
    f"substr(id_number_norm, {pos}, 1) BETWEEN '0' AND '9'" for pos in range(1, 13)
)
_AADHAAR_CHECK_SQL = (
    "(id_type_value IS NULL OR lower(id_type_value) != 'aadhaar' "
    f"OR (id_number_norm IS NOT NULL AND length(id_number_norm) = 12 AND {_AADHAAR_DIGIT_CHECKS}))"
)


def _in_list(column: str, values: tuple[str, ...], *, nullable: bool = False) -> str:
    quoted = ", ".join(f"'{v}'" for v in values)
    expr = f"{column} IN ({quoted})"
    return f"({column} IS NULL OR {expr})" if nullable else expr


def upgrade() -> None:
    op.create_table(
        "patient",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("full_name", sa.Text(), nullable=False),
        sa.Column("date_of_birth", sa.Date(), nullable=False),
        sa.Column("sex", sa.Text(), nullable=False),
        sa.Column("phone", sa.Text(), nullable=False),
        sa.Column("address_line", sa.Text(), nullable=True),
        sa.Column("city", sa.Text(), nullable=True),
        sa.Column("state", sa.Text(), nullable=True),
        sa.Column("pincode", sa.Text(), nullable=True),
        sa.Column("home_branch_id", sa.Integer(), nullable=False),
        sa.Column("id_type_value", sa.Text(), nullable=True),
        sa.Column("id_number", sa.Text(), nullable=True),
        sa.Column("id_number_norm", sa.Text(), nullable=True),
        sa.Column("no_id_basis", sa.Text(), nullable=True),
        sa.Column("dedupe_key", sa.Text(), nullable=True),
        sa.Column("referral_source_value", sa.Text(), nullable=True),
        sa.Column("referred_by", sa.Text(), nullable=True),
        sa.Column("qr_token", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("deactivated_reason", sa.Text(), nullable=True),
        sa.Column("registered_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("registered_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_AADHAAR_CHECK_SQL, name=op.f("ck_patient_aadhaar_12_digits")),
        sa.CheckConstraint(
            "id_number_norm IS NOT NULL OR (no_id_basis IS NOT NULL AND dedupe_key IS NOT NULL)",
            name=op.f("ck_patient_identity_or_guardian_dedupe_required"),
        ),
        sa.CheckConstraint(_in_list("no_id_basis", enum_values(NoIdBasis), nullable=True), name=op.f("ck_patient_no_id_basis_enum")),
        sa.CheckConstraint("length(qr_token) >= 32", name=op.f("ck_patient_qr_token_min_length")),
        sa.CheckConstraint(_in_list("sex", enum_values(Sex)), name=op.f("ck_patient_sex_enum")),
        sa.CheckConstraint(_in_list("status", enum_values(PatientStatus)), name=op.f("ck_patient_status_enum")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_patient_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["home_branch_id"], ["branch.id"], name=op.f("fk_patient_home_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["registered_by_staff_id"], ["staff.id"], name=op.f("fk_patient_registered_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_patient_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_patient")),
        sa.UniqueConstraint("code", name=op.f("uq_patient_code")),
        sa.UniqueConstraint("qr_token", name=op.f("uq_patient_qr_token")),
    )
    op.create_index(op.f("ix_patient_created_by_staff_id"), "patient", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_patient_home_branch_id"), "patient", ["home_branch_id"], unique=False)
    op.create_index(op.f("ix_patient_id_number_norm"), "patient", ["id_number_norm"], unique=False)
    op.create_index("ix_patient_lower_full_name", "patient", [sa.text("lower(full_name)")], unique=False)
    op.create_index(op.f("ix_patient_phone"), "patient", ["phone"], unique=False)
    op.create_index(op.f("ix_patient_registered_by_staff_id"), "patient", ["registered_by_staff_id"], unique=False)
    op.create_index(op.f("ix_patient_updated_by_staff_id"), "patient", ["updated_by_staff_id"], unique=False)
    op.create_index(
        "uq_patient_dedupe_key",
        "patient",
        ["dedupe_key"],
        unique=True,
        sqlite_where=sa.text("dedupe_key IS NOT NULL"),
        postgresql_where=sa.text("dedupe_key IS NOT NULL"),
    )
    op.create_index(
        "uq_patient_id_type_norm",
        "patient",
        ["id_type_value", "id_number_norm"],
        unique=True,
        sqlite_where=sa.text("id_number_norm IS NOT NULL"),
        postgresql_where=sa.text("id_number_norm IS NOT NULL"),
    )

    op.create_table(
        "patient_guardian",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("phone", sa.Text(), nullable=False),
        sa.Column("relationship_value", sa.Text(), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_patient_guardian_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patient.id"], name=op.f("fk_patient_guardian_patient_id_patient"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_patient_guardian_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_patient_guardian")),
    )
    op.create_index(op.f("ix_patient_guardian_created_by_staff_id"), "patient_guardian", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_patient_guardian_patient_id"), "patient_guardian", ["patient_id"], unique=False)
    op.create_index(op.f("ix_patient_guardian_updated_by_staff_id"), "patient_guardian", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "patient_allergy",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("substance", sa.Text(), nullable=False),
        sa.Column("reaction", sa.Text(), nullable=True),
        sa.Column("severity", sa.Text(), nullable=False),
        sa.Column("recorded_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("severity", enum_values(AllergySeverity)), name=op.f("ck_patient_allergy_severity_enum")),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_patient_allergy_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patient.id"], name=op.f("fk_patient_allergy_patient_id_patient"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["recorded_by_staff_id"], ["staff.id"], name=op.f("fk_patient_allergy_recorded_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_patient_allergy_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_patient_allergy")),
    )
    op.create_index(op.f("ix_patient_allergy_created_by_staff_id"), "patient_allergy", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_patient_allergy_patient_id"), "patient_allergy", ["patient_id"], unique=False)
    op.create_index(op.f("ix_patient_allergy_recorded_by_staff_id"), "patient_allergy", ["recorded_by_staff_id"], unique=False)
    op.create_index(op.f("ix_patient_allergy_updated_by_staff_id"), "patient_allergy", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "enquiry",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("phone", sa.Text(), nullable=False),
        sa.Column("source_value", sa.Text(), nullable=True),
        sa.Column("need", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("lost_reason", sa.Text(), nullable=True),
        sa.Column("converted_patient_id", sa.Integer(), nullable=True),
        sa.Column("enquired_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_staff_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(_in_list("status", enum_values(EnquiryStatus)), name=op.f("ck_enquiry_status_enum")),
        sa.ForeignKeyConstraint(["branch_id"], ["branch.id"], name=op.f("fk_enquiry_branch_id_branch"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["converted_patient_id"], ["patient.id"], name=op.f("fk_enquiry_converted_patient_id_patient"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_enquiry_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_staff_id"], ["staff.id"], name=op.f("fk_enquiry_updated_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_enquiry")),
        sa.UniqueConstraint("code", name=op.f("uq_enquiry_code")),
    )
    op.create_index(op.f("ix_enquiry_branch_id"), "enquiry", ["branch_id"], unique=False)
    op.create_index(op.f("ix_enquiry_converted_patient_id"), "enquiry", ["converted_patient_id"], unique=False)
    op.create_index(op.f("ix_enquiry_created_by_staff_id"), "enquiry", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_enquiry_phone"), "enquiry", ["phone"], unique=False)
    op.create_index(op.f("ix_enquiry_updated_by_staff_id"), "enquiry", ["updated_by_staff_id"], unique=False)

    op.create_table(
        "enquiry_followup",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("enquiry_id", sa.Integer(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("by_staff_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by_staff_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["by_staff_id"], ["staff.id"], name=op.f("fk_enquiry_followup_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_staff_id"], ["staff.id"], name=op.f("fk_enquiry_followup_created_by_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["enquiry_id"], ["enquiry.id"], name=op.f("fk_enquiry_followup_enquiry_id_enquiry"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_enquiry_followup")),
    )
    op.create_index(op.f("ix_enquiry_followup_by_staff_id"), "enquiry_followup", ["by_staff_id"], unique=False)
    op.create_index(op.f("ix_enquiry_followup_created_by_staff_id"), "enquiry_followup", ["created_by_staff_id"], unique=False)
    op.create_index(op.f("ix_enquiry_followup_enquiry_id"), "enquiry_followup", ["enquiry_id"], unique=False)

    with op.batch_alter_table("audit_log") as batch_op:
        batch_op.create_foreign_key(
            "fk_audit_log_patient_id_patient",
            "patient",
            ["patient_id"],
            ["id"],
            ondelete="RESTRICT",
        )

    with op.batch_alter_table("document") as batch_op:
        batch_op.create_foreign_key(
            "fk_document_patient_id_patient",
            "patient",
            ["patient_id"],
            ["id"],
            ondelete="RESTRICT",
        )


def downgrade() -> None:
    with op.batch_alter_table("document") as batch_op:
        batch_op.drop_constraint("fk_document_patient_id_patient", type_="foreignkey")

    with op.batch_alter_table("audit_log") as batch_op:
        batch_op.drop_constraint("fk_audit_log_patient_id_patient", type_="foreignkey")

    op.drop_table("enquiry_followup")
    op.drop_table("enquiry")
    op.drop_table("patient_allergy")
    op.drop_table("patient_guardian")
    op.drop_table("patient")
