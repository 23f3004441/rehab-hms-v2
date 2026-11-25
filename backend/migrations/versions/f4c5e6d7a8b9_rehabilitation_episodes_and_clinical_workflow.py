"""Rehabilitation Episode Entity & Clinical Workflow State Machine Schema

Introduces normalized rehabilitation_episodes table, links all clinical records
(Assessments, Care Plans, Admissions, Appointments, Notes, Home Visits, Discharges, Charges)
to their associated rehabilitation episodes, and adds independent clinical lifecycle fields
to patients.

Revision ID: f4c5e6d7a8b9
Revises: e3b5c7d9f201
Create Date: 2026-11-25
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql, sqlite

revision = 'f4c5e6d7a8b9'
down_revision = 'e3b5c7d9f201'
branch_labels = None
depends_on = None


def upgrade():
    # 1. Create rehabilitation_episodes table
    op.create_table(
        'rehabilitation_episodes',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('episode_code', sa.String(length=50), nullable=False),
        sa.Column('patient', sa.String(length=36), sa.ForeignKey('patients.id'), nullable=False),
        sa.Column('doctor', sa.String(length=36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('start_date', sa.String(length=10), nullable=False),
        sa.Column('end_date', sa.String(length=10), nullable=True),
        sa.Column('workflow_stage', sa.String(length=50), nullable=False, server_default='Awaiting Consultation'),
        sa.Column('recommended_care_setting', sa.String(length=50), nullable=True, server_default='OP'),
        sa.Column('current_care_setting', sa.String(length=50), nullable=False, server_default='OP'),
        sa.Column('status', sa.String(length=30), nullable=False, server_default='Active'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('data', sa.JSON(), nullable=False),
    )
    op.create_index('ix_rehabilitation_episodes_code', 'rehabilitation_episodes', ['episode_code'])
    op.create_index('ix_rehabilitation_episodes_patient', 'rehabilitation_episodes', ['patient'])
    op.create_index('ix_rehabilitation_episodes_stage', 'rehabilitation_episodes', ['workflow_stage'])
    op.create_index('ix_rehabilitation_episodes_setting', 'rehabilitation_episodes', ['current_care_setting'])
    op.create_index('ix_rehabilitation_episodes_status', 'rehabilitation_episodes', ['status'])

    # 2. Add independent clinical lifecycle columns to patients
    op.add_column('patients', sa.Column('current_care_setting', sa.String(length=50), nullable=True, server_default='OP'))
    op.add_column('patients', sa.Column('recommended_care_setting', sa.String(length=50), nullable=True))
    op.add_column('patients', sa.Column('clinical_stage', sa.String(length=50), nullable=True))
    op.add_column('patients', sa.Column('admission_status', sa.String(length=50), nullable=True))
    op.add_column('patients', sa.Column('care_plan_status', sa.String(length=50), nullable=True))
    op.add_column('patients', sa.Column('therapy_status', sa.String(length=50), nullable=True))
    op.add_column('patients', sa.Column('financial_status', sa.String(length=50), nullable=True))
    op.add_column('patients', sa.Column('followup_status', sa.String(length=50), nullable=True))
    op.add_column('patients', sa.Column('active_episode_id', sa.String(length=36), nullable=True))

    # 3. Add episode_id and relational columns to clinical records
    op.add_column('assessments', sa.Column('episode_id', sa.String(length=36), sa.ForeignKey('rehabilitation_episodes.id'), nullable=True))
    op.create_index('ix_assessments_episode', 'assessments', ['episode_id'])

    op.add_column('care_plans', sa.Column('episode_id', sa.String(length=36), sa.ForeignKey('rehabilitation_episodes.id'), nullable=True))
    op.add_column('care_plans', sa.Column('signed_assessment_id', sa.String(length=36), sa.ForeignKey('assessments.id'), nullable=True))
    op.add_column('care_plans', sa.Column('care_pathway', sa.String(length=50), nullable=True))
    op.create_index('ix_care_plans_episode', 'care_plans', ['episode_id'])

    op.add_column('admissions', sa.Column('episode_id', sa.String(length=36), sa.ForeignKey('rehabilitation_episodes.id'), nullable=True))
    op.add_column('admissions', sa.Column('care_plan_id', sa.String(length=36), sa.ForeignKey('care_plans.id'), nullable=True))
    op.create_index('ix_admissions_episode', 'admissions', ['episode_id'])

    op.add_column('appointments', sa.Column('episode_id', sa.String(length=36), sa.ForeignKey('rehabilitation_episodes.id'), nullable=True))
    op.add_column('appointments', sa.Column('appointment_type', sa.String(length=50), nullable=True))
    op.create_index('ix_appointments_episode', 'appointments', ['episode_id'])

    op.add_column('home_visits', sa.Column('appointment_id', sa.String(length=36), sa.ForeignKey('appointments.id'), nullable=True))
    op.add_column('home_visits', sa.Column('episode_id', sa.String(length=36), sa.ForeignKey('rehabilitation_episodes.id'), nullable=True))
    op.create_index('ix_home_visits_appointment', 'home_visits', ['appointment_id'])
    op.create_index('ix_home_visits_episode', 'home_visits', ['episode_id'])

    op.add_column('clinical_discharges', sa.Column('episode_id', sa.String(length=36), sa.ForeignKey('rehabilitation_episodes.id'), nullable=True))
    op.add_column('clinical_discharges', sa.Column('discharge_type', sa.String(length=50), nullable=True, server_default='Inpatient'))
    op.create_index('ix_clinical_discharges_episode', 'clinical_discharges', ['episode_id'])

    op.add_column('charges', sa.Column('episode_id', sa.String(length=36), sa.ForeignKey('rehabilitation_episodes.id'), nullable=True))
    op.create_index('ix_charges_episode', 'charges', ['episode_id'])


def downgrade():
    op.drop_table('rehabilitation_episodes')
