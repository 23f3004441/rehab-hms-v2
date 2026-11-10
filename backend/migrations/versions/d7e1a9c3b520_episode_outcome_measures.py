"""episode outcome measures: configurable tracked measures and observations

Additive only. Existing progress_reviews rows are left untouched: their free-text
pain/ROM/strength fields cannot be mapped to a measure, body region, side and
method without guessing, so they are shown as legacy reviews in the UI instead
of being converted.

Revision ID: d7e1a9c3b520
Revises: b2c3d4e5f6a1
Create Date: 2026-11-10
"""
from alembic import op
import sqlalchemy as sa

revision = 'd7e1a9c3b520'
down_revision = 'b2c3d4e5f6a1'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'episode_measures',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('patient', sa.String(length=36), sa.ForeignKey('patients.id'), nullable=False),
        sa.Column('plan', sa.String(length=36), sa.ForeignKey('care_plans.id'), nullable=False),
        sa.Column('measure_id', sa.String(length=50), nullable=False),
        sa.Column('measure_version', sa.String(length=20), nullable=False),
        sa.Column('unit', sa.String(length=20), nullable=False),
        sa.Column('body_region', sa.String(length=50), nullable=False, server_default=''),
        sa.Column('side', sa.String(length=20), nullable=False, server_default=''),
        sa.Column('movement', sa.String(length=100), nullable=False, server_default=''),
        sa.Column('method', sa.String(length=100), nullable=False, server_default=''),
        sa.Column('is_primary', sa.Boolean(), nullable=False, server_default=sa.text('false')),
        sa.Column('sort_order', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('target_value', sa.Float(), nullable=True),
        sa.Column('target_note', sa.String(length=500), nullable=False, server_default=''),
        sa.Column('status', sa.String(length=20), nullable=False, server_default='Active'),
        sa.Column('baseline_observation', sa.String(length=36), nullable=True),
        sa.Column('confirmed_by', sa.String(length=36), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('confirmed_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('retired_by', sa.String(length=36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('retired_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('retired_reason', sa.String(length=500), nullable=False, server_default=''),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint("status IN ('Active','Retired')", name='episode_measure_status'),
    )
    op.create_index('ix_episode_measures_patient', 'episode_measures', ['patient'])
    op.create_index('ix_episode_measures_plan', 'episode_measures', ['plan'])

    op.create_table(
        'measure_observations',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('patient', sa.String(length=36), sa.ForeignKey('patients.id'), nullable=False),
        sa.Column('plan', sa.String(length=36), sa.ForeignKey('care_plans.id'), nullable=False),
        sa.Column('episode_measure', sa.String(length=36), sa.ForeignKey('episode_measures.id'), nullable=False),
        sa.Column('measure_id', sa.String(length=50), nullable=False),
        sa.Column('measure_version', sa.String(length=20), nullable=False),
        sa.Column('unit', sa.String(length=20), nullable=False),
        sa.Column('value', sa.Float(), nullable=True),
        sa.Column('status', sa.String(length=30), nullable=False, server_default='Recorded'),
        sa.Column('reason', sa.String(length=500), nullable=False, server_default=''),
        sa.Column('recorded_on', sa.String(length=10), nullable=False),
        sa.Column('recorded_by', sa.String(length=36), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('source_type', sa.String(length=20), nullable=False),
        sa.Column('source_id', sa.String(length=36), nullable=True),
        sa.Column('review', sa.String(length=36), sa.ForeignKey('progress_reviews.id'), nullable=True),
        sa.Column('notes', sa.String(length=2000), nullable=False, server_default=''),
        sa.Column('superseded_by', sa.String(length=36), nullable=True),
        sa.Column('amendment_reason', sa.String(length=1000), nullable=False, server_default=''),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint("status IN ('Recorded','Not recorded','Not applicable','Unable to assess','Declined')", name='measure_observation_status'),
        sa.CheckConstraint("source_type IN ('assessment','review','manual')", name='measure_observation_source'),
    )
    op.create_index('ix_measure_observations_patient', 'measure_observations', ['patient'])
    op.create_index('ix_measure_observations_plan', 'measure_observations', ['plan'])
    op.create_index('ix_measure_observations_episode_measure', 'measure_observations', ['episode_measure'])
    op.create_index('ix_measure_observations_recorded_on', 'measure_observations', ['recorded_on'])
    op.create_index('ix_measure_observations_review', 'measure_observations', ['review'])


def downgrade():
    op.drop_table('measure_observations')
    op.drop_table('episode_measures')
