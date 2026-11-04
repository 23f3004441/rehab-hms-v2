"""configurable_roles_and_permissions
Revision: c72a81f3d456
Revises: b4129e1f5820
Create Date: 2026-11-03 11:15:00.000000
"""
from datetime import datetime, timezone
import json
from alembic import op
import sqlalchemy as sa

revision = 'c72a81f3d456'
down_revision = 'b4129e1f5820'
branch_labels = None
depends_on = None

DEFAULT_ROLES = [
    {
        'id': 'admin',
        'name': 'Administrator',
        'description': 'Full centre administration, user management and system configuration',
        'patient_scope': 'all',
        'is_system': True,
        'permissions': {
            'patient_management': {'view': True, 'create': True, 'edit': True, 'sign': False, 'export': True},
            'clinical_assessment': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'care_planning': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'scheduling': {'view': True, 'create': True, 'edit': True, 'sign': False, 'export': True},
            'therapy_sessions': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'progress_outcomes': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'nursing_ward_care': {'view': True, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'billing_payments': {'view': True, 'create': False, 'edit': False, 'sign': False, 'export': True},
            'reports': {'view': True, 'create': False, 'edit': False, 'sign': False, 'export': True},
            'staff_security': {'view': True, 'create': True, 'edit': True, 'sign': False, 'export': True},
        }
    },
    {
        'id': 'reception',
        'name': 'Reception',
        'description': 'Patient registration, demographic updates, appointments and admissions',
        'patient_scope': 'all',
        'is_system': True,
        'permissions': {
            'patient_management': {'view': True, 'create': True, 'edit': True, 'sign': False, 'export': True},
            'clinical_assessment': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'care_planning': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'scheduling': {'view': True, 'create': True, 'edit': True, 'sign': False, 'export': True},
            'therapy_sessions': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'progress_outcomes': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'nursing_ward_care': {'view': True, 'create': True, 'edit': True, 'sign': False, 'export': False},
            'billing_payments': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'reports': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'staff_security': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
        }
    },
    {
        'id': 'clinical_lead',
        'name': 'Clinical Lead',
        'description': 'Clinical leadership, initial physical assessments, treatment plans, reviews and therapist assignments',
        'patient_scope': 'all',
        'is_system': True,
        'permissions': {
            'patient_management': {'view': True, 'create': False, 'edit': True, 'sign': False, 'export': True},
            'clinical_assessment': {'view': True, 'create': True, 'edit': True, 'sign': True, 'export': True},
            'care_planning': {'view': True, 'create': True, 'edit': True, 'sign': True, 'export': True},
            'scheduling': {'view': True, 'create': True, 'edit': True, 'sign': False, 'export': True},
            'therapy_sessions': {'view': True, 'create': True, 'edit': True, 'sign': True, 'export': True},
            'progress_outcomes': {'view': True, 'create': True, 'edit': True, 'sign': False, 'export': True},
            'nursing_ward_care': {'view': True, 'create': False, 'edit': False, 'sign': False, 'export': True},
            'billing_payments': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'reports': {'view': True, 'create': False, 'edit': False, 'sign': False, 'export': True},
            'staff_security': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
        }
    },
    {
        'id': 'therapist',
        'name': 'Therapist',
        'description': 'Deliver therapy and document assigned patient care',
        'patient_scope': 'assigned',
        'is_system': True,
        'permissions': {
            'patient_management': {'view': True, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'clinical_assessment': {'view': True, 'create': True, 'edit': True, 'sign': True, 'export': False},
            'care_planning': {'view': True, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'scheduling': {'view': True, 'create': True, 'edit': True, 'sign': False, 'export': False},
            'therapy_sessions': {'view': True, 'create': True, 'edit': True, 'sign': True, 'export': False},
            'progress_outcomes': {'view': True, 'create': True, 'edit': True, 'sign': False, 'export': False},
            'nursing_ward_care': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'billing_payments': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'reports': {'view': True, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'staff_security': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
        }
    },
    {
        'id': 'nurse',
        'name': 'Nurse',
        'description': 'Inpatient ward observations, recording vitals, shift tasks and nursing handovers',
        'patient_scope': 'ward',
        'is_system': True,
        'permissions': {
            'patient_management': {'view': True, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'clinical_assessment': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'care_planning': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'scheduling': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'therapy_sessions': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'progress_outcomes': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'nursing_ward_care': {'view': True, 'create': True, 'edit': True, 'sign': True, 'export': True},
            'billing_payments': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'reports': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'staff_security': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
        }
    },
    {
        'id': 'accounts',
        'name': 'Accounts',
        'description': 'Billing receipts, patient payments ledger and day close reconciliation',
        'patient_scope': 'all',
        'is_system': True,
        'permissions': {
            'patient_management': {'view': True, 'create': False, 'edit': False, 'sign': False, 'export': True},
            'clinical_assessment': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'care_planning': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'scheduling': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'therapy_sessions': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'progress_outcomes': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'nursing_ward_care': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'billing_payments': {'view': True, 'create': True, 'edit': True, 'sign': False, 'export': True},
            'reports': {'view': True, 'create': False, 'edit': False, 'sign': False, 'export': True},
            'staff_security': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
        }
    }
]

def upgrade():
    # 1. Create role_definitions table
    role_def_table = op.create_table(
        'role_definitions',
        sa.Column('id', sa.String(length=50), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('description', sa.String(length=500), server_default='', nullable=False),
        sa.Column('patient_scope', sa.String(length=50), server_default='assigned', nullable=False),
        sa.Column('permissions', sa.JSON(), nullable=False),
        sa.Column('is_system', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )

    # 2. Relax check constraint on users.role if postgresql
    bind = op.get_bind()
    if bind.dialect.name == 'postgresql':
        # The initial migration created an unnamed CHECK, which PostgreSQL names
        # 'users_role_check'. A failed DROP aborts the whole transaction on
        # PostgreSQL (try/except cannot recover it), so use IF EXISTS for both names.
        op.execute('ALTER TABLE users DROP CONSTRAINT IF EXISTS valid_user_roles')
        op.execute('ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_check')

    # 3. Seed default roles into role_definitions
    now_ts = datetime.now(timezone.utc)
    for r in DEFAULT_ROLES:
        op.execute(
            role_def_table.insert().values(
                id=r['id'],
                name=r['name'],
                description=r['description'],
                patient_scope=r['patient_scope'],
                permissions=r['permissions'],
                is_system=r['is_system'],
                created_at=now_ts,
                updated_at=now_ts
            )
        )

def downgrade():
    op.drop_table('role_definitions')

