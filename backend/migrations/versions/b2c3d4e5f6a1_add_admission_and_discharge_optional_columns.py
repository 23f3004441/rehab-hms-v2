"""add admission_code and discharge_code optional columns

Revision ID: b2c3d4e5f6a1
Revises: a1b2c3d4e5f6
Create Date: 2026-11-05 17:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b2c3d4e5f6a1'
down_revision: Union[str, None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    adm_cols = [c['name'] for c in insp.get_columns('admissions')]
    if 'admission_code' not in adm_cols:
        with op.batch_alter_table('admissions', schema=None) as batch_op:
            batch_op.add_column(sa.Column('admission_code', sa.String(length=50), nullable=True))

    dis_cols = [c['name'] for c in insp.get_columns('clinical_discharges')]
    if 'discharge_code' not in dis_cols:
        with op.batch_alter_table('clinical_discharges', schema=None) as batch_op:
            batch_op.add_column(sa.Column('discharge_code', sa.String(length=50), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('clinical_discharges', schema=None) as batch_op:
        batch_op.drop_column('discharge_code')

    with op.batch_alter_table('admissions', schema=None) as batch_op:
        batch_op.drop_column('admission_code')

