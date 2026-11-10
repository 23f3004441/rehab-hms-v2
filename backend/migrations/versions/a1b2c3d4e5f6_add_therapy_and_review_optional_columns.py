"""add therapy and review optional columns and exercises table

Revision ID: a1b2c3d4e5f6
Revises: f91b2c45d678
Create Date: 2026-11-05 16:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, None] = 'f91b2c45d678'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    # 1. Update session_notes table
    sn_cols = [c['name'] for c in insp.get_columns('session_notes')]
    with op.batch_alter_table('session_notes', schema=None) as batch_op:
        if 'session_code' not in sn_cols:
            batch_op.add_column(sa.Column('session_code', sa.String(length=50), nullable=True))
        if 'pain_before' not in sn_cols:
            batch_op.add_column(sa.Column('pain_before', sa.Integer(), nullable=True))
        if 'pain_after' not in sn_cols:
            batch_op.add_column(sa.Column('pain_after', sa.Integer(), nullable=True))
        if 'session_number' not in sn_cols:
            batch_op.add_column(sa.Column('session_number', sa.Integer(), nullable=True))
        if 'status' not in sn_cols:
            batch_op.add_column(sa.Column('status', sa.String(length=30), nullable=True))

    # 2. Update progress_reviews table
    pr_cols = [c['name'] for c in insp.get_columns('progress_reviews')]
    with op.batch_alter_table('progress_reviews', schema=None) as batch_op:
        if 'review_code' not in pr_cols:
            batch_op.add_column(sa.Column('review_code', sa.String(length=50), nullable=True))
        if 'decision' not in pr_cols:
            batch_op.add_column(sa.Column('decision', sa.String(length=50), nullable=True))
        if 'functional_score' not in pr_cols:
            batch_op.add_column(sa.Column('functional_score', sa.Integer(), nullable=True))

    # 3. Create exercises table if not exists
    if not insp.has_table('exercises'):
        op.create_table(
            'exercises',
            sa.Column('id', sa.String(length=36), primary_key=True),
            sa.Column('name', sa.String(length=200), nullable=False, index=True),
            sa.Column('body_area', sa.String(length=100), nullable=False, index=True),
            sa.Column('instructions', sa.String(length=2000), nullable=True),
            sa.Column('media_url', sa.String(length=500), nullable=True),
            sa.Column('default_sets', sa.Integer(), nullable=True, default=3),
            sa.Column('default_reps', sa.String(length=50), nullable=True, default='10-12'),
            sa.Column('data', sa.JSON(), nullable=True)
        )


def downgrade() -> None:
    op.drop_table('exercises')
    with op.batch_alter_table('progress_reviews', schema=None) as batch_op:
        batch_op.drop_column('functional_score')
        batch_op.drop_column('decision')
        batch_op.drop_column('review_code')

    with op.batch_alter_table('session_notes', schema=None) as batch_op:
        batch_op.drop_column('status')
        batch_op.drop_column('session_number')
        batch_op.drop_column('pain_after')
        batch_op.drop_column('pain_before')
        batch_op.drop_column('session_code')

