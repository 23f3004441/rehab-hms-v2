"""add_assessment_and_plan_optional_columns

Revision ID: f91b2c45d678
Revises: e8f49a21b330
Create Date: 2026-11-05 15:50:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'f91b2c45d678'
down_revision = 'e8f49a21b330'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # assessments table optional columns
    with op.batch_alter_table('assessments', schema=None) as batch_op:
        batch_op.add_column(sa.Column('assessment_code', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('status', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('diagnosis', sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column('care_setting', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('signed_by', sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column('signed_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.create_index('ix_assessments_assessment_code', ['assessment_code'], unique=False)

    # care_plans table optional columns
    with op.batch_alter_table('care_plans', schema=None) as batch_op:
        batch_op.add_column(sa.Column('plan_code', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('diagnosis', sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column('care_setting', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('total_sessions', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('sessions_done', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('version', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('approved_by', sa.String(length=100), nullable=True))
        batch_op.create_index('ix_care_plans_plan_code', ['plan_code'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('care_plans', schema=None) as batch_op:
        batch_op.drop_index('ix_care_plans_plan_code')
        batch_op.drop_column('approved_by')
        batch_op.drop_column('version')
        batch_op.drop_column('sessions_done')
        batch_op.drop_column('total_sessions')
        batch_op.drop_column('care_setting')
        batch_op.drop_column('diagnosis')
        batch_op.drop_column('plan_code')

    with op.batch_alter_table('assessments', schema=None) as batch_op:
        batch_op.drop_index('ix_assessments_assessment_code')
        batch_op.drop_column('signed_at')
        batch_op.drop_column('signed_by')
        batch_op.drop_column('care_setting')
        batch_op.drop_column('diagnosis')
        batch_op.drop_column('status')
        batch_op.drop_column('assessment_code')

