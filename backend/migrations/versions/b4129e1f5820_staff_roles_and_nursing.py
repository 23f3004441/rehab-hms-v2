"""staff_roles_and_nursing
Revision: b4129e1f5820
Revises: 62179d911092
Create Date: 2026-11-02 07:23:00.000000
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'b4129e1f5820'
down_revision = '62179d911092'
branch_labels = None
depends_on = None

def upgrade():
    # 1. Add must_change_password column to users
    op.add_column('users', sa.Column('must_change_password', sa.Boolean(), server_default=sa.text('false'), nullable=False))

    # 2. Create patient_assignments
    op.create_table('patient_assignments',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('patient', sa.String(length=36), nullable=False),
        sa.Column('staff', sa.String(length=36), nullable=False),
        sa.Column('role', sa.String(length=30), nullable=False),
        sa.Column('start_date', sa.String(length=10), nullable=False),
        sa.Column('end_date', sa.String(length=10), nullable=True),
        sa.Column('assigned_by', sa.String(length=36), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['assigned_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['patient'], ['patients.id'], ),
        sa.ForeignKeyConstraint(['staff'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_patient_assignments_patient'), 'patient_assignments', ['patient'], unique=False)
    op.create_index(op.f('ix_patient_assignments_staff'), 'patient_assignments', ['staff'], unique=False)
    op.create_index(op.f('ix_patient_assignments_start_date'), 'patient_assignments', ['start_date'], unique=False)

    # 3. Create ward_assignments
    op.create_table('ward_assignments',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('staff', sa.String(length=36), nullable=False),
        sa.Column('ward', sa.String(length=100), nullable=False),
        sa.Column('start_date', sa.String(length=10), nullable=False),
        sa.Column('end_date', sa.String(length=10), nullable=True),
        sa.Column('assigned_by', sa.String(length=36), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['assigned_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['staff'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_ward_assignments_staff'), 'ward_assignments', ['staff'], unique=False)
    op.create_index(op.f('ix_ward_assignments_start_date'), 'ward_assignments', ['start_date'], unique=False)
    op.create_index(op.f('ix_ward_assignments_ward'), 'ward_assignments', ['ward'], unique=False)

    # 4. Create nursing_observations
    op.create_table('nursing_observations',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('patient', sa.String(length=36), nullable=False),
        sa.Column('author', sa.String(length=36), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('data', sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(['author'], ['users.id'], ),
        sa.ForeignKeyConstraint(['patient'], ['patients.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_nursing_observations_patient'), 'nursing_observations', ['patient'], unique=False)

    # 5. Create nursing_tasks
    op.create_table('nursing_tasks',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('patient', sa.String(length=36), nullable=False),
        sa.Column('ward', sa.String(length=100), nullable=False),
        sa.Column('description', sa.String(length=500), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('due_date', sa.String(length=10), nullable=False),
        sa.Column('shift', sa.String(length=20), nullable=False),
        sa.Column('assigned_to', sa.String(length=36), nullable=True),
        sa.Column('created_by', sa.String(length=36), nullable=False),
        sa.Column('completed_by', sa.String(length=36), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('notes', sa.String(length=2000), nullable=False),
        sa.CheckConstraint("status IN ('Pending','Completed','Cancelled')"),
        sa.ForeignKeyConstraint(['assigned_to'], ['users.id'], ),
        sa.ForeignKeyConstraint(['completed_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['patient'], ['patients.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_nursing_tasks_due_date'), 'nursing_tasks', ['due_date'], unique=False)
    op.create_index(op.f('ix_nursing_tasks_patient'), 'nursing_tasks', ['patient'], unique=False)
    op.create_index(op.f('ix_nursing_tasks_ward'), 'nursing_tasks', ['ward'], unique=False)

    # 6. Create shift_handovers
    op.create_table('shift_handovers',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('ward', sa.String(length=100), nullable=False),
        sa.Column('shift', sa.String(length=20), nullable=False),
        sa.Column('date', sa.String(length=10), nullable=False),
        sa.Column('author', sa.String(length=36), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('summary', sa.String(length=5000), nullable=False),
        sa.Column('patient_highlights', sa.JSON(), nullable=False),
        sa.Column('acknowledged_by', sa.String(length=36), nullable=True),
        sa.Column('acknowledged_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['acknowledged_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['author'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_shift_handovers_date'), 'shift_handovers', ['date'], unique=False)
    op.create_index(op.f('ix_shift_handovers_ward'), 'shift_handovers', ['ward'], unique=False)


def downgrade():
    op.drop_table('shift_handovers')
    op.drop_table('nursing_tasks')
    op.drop_table('nursing_observations')
    op.drop_table('ward_assignments')
    op.drop_table('patient_assignments')
    op.drop_column('users', 'must_change_password')
