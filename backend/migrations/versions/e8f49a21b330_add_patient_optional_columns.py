"""add_patient_optional_columns

Revision ID: e8f49a21b330
Revises: c72a81f3d456
Create Date: 2026-11-05 15:30:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'e8f49a21b330'
down_revision = 'c72a81f3d456'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Optional extended columns on patients table
    with op.batch_alter_table('patients', schema=None) as batch_op:
        batch_op.add_column(sa.Column('patient_code', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('status', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('care_setting', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('dob', sa.Date(), nullable=True))
        batch_op.add_column(sa.Column('gender', sa.String(length=30), nullable=True))
        batch_op.add_column(sa.Column('blood_group', sa.String(length=10), nullable=True))
        batch_op.add_column(sa.Column('payer_type', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('priority', sa.String(length=30), nullable=True))
        batch_op.create_index('ix_patients_patient_code', ['patient_code'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('patients', schema=None) as batch_op:
        batch_op.drop_index('ix_patients_patient_code')
        batch_op.drop_column('priority')
        batch_op.drop_column('payer_type')
        batch_op.drop_column('blood_group')
        batch_op.drop_column('gender')
        batch_op.drop_column('dob')
        batch_op.drop_column('care_setting')
        batch_op.drop_column('status')
        batch_op.drop_column('patient_code')

