"""WhatsApp registration/assessment confirmations: permissions, notifications, webhook log,
and an explicit appointment purpose.

Additive only. Existing appointments keep purpose = NULL and are therefore never reported as a
confirmed assessment. Legacy `reminders_opt_in` values in patient data are left untouched and are
NOT converted into messaging permissions (they carry no source, recipient or recording staff).

Revision ID: e3b5c7d9f201
Revises: d7e1a9c3b520
Create Date: 2026-11-11
"""
from alembic import op
import sqlalchemy as sa

revision = 'e3b5c7d9f201'
down_revision = 'd7e1a9c3b520'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('appointments', sa.Column('purpose', sa.String(length=30), nullable=True))

    op.create_table(
        'messaging_permissions',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('clinic', sa.String(length=50), nullable=False, server_default='default'),
        sa.Column('patient', sa.String(length=36), sa.ForeignKey('patients.id'), nullable=False),
        sa.Column('channel', sa.String(length=20), nullable=False, server_default='whatsapp'),
        sa.Column('recipient_type', sa.String(length=20), nullable=False),
        sa.Column('recipient_name', sa.String(length=200), nullable=False, server_default=''),
        sa.Column('relationship', sa.String(length=100), nullable=False, server_default=''),
        sa.Column('phone', sa.String(length=20), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('source', sa.String(length=100), nullable=False),
        sa.Column('note', sa.String(length=500), nullable=False, server_default=''),
        sa.Column('recorded_by', sa.String(length=36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('recorded_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("recipient_type IN ('patient','caregiver')", name='msg_perm_recipient'),
        sa.CheckConstraint("status IN ('granted','declined','revoked')", name='msg_perm_status'),
    )
    op.create_index('ix_messaging_permissions_patient', 'messaging_permissions', ['patient'])
    op.create_index('ix_messaging_permissions_clinic', 'messaging_permissions', ['clinic'])

    op.create_table(
        'notifications',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('clinic', sa.String(length=50), nullable=False, server_default='default'),
        sa.Column('patient', sa.String(length=36), sa.ForeignKey('patients.id'), nullable=False),
        sa.Column('appointment', sa.String(length=36), sa.ForeignKey('appointments.id'), nullable=True),
        sa.Column('channel', sa.String(length=20), nullable=False, server_default='whatsapp'),
        sa.Column('message_type', sa.String(length=50), nullable=False),
        sa.Column('template_key', sa.String(length=50), nullable=False),
        sa.Column('template_name', sa.String(length=100), nullable=False),
        sa.Column('template_language', sa.String(length=20), nullable=False),
        sa.Column('template_version', sa.String(length=20), nullable=False),
        sa.Column('recipient_type', sa.String(length=20), nullable=False),
        sa.Column('recipient_name', sa.String(length=200), nullable=False, server_default=''),
        sa.Column('relationship', sa.String(length=100), nullable=False, server_default=''),
        sa.Column('recipient_phone', sa.String(length=20), nullable=False),
        sa.Column('params', sa.JSON(), nullable=False),
        sa.Column('preview_text', sa.String(length=2000), nullable=False),
        sa.Column('snapshot', sa.JSON(), nullable=False),
        sa.Column('idempotency_key', sa.String(length=64), nullable=False, unique=True),
        sa.Column('status', sa.String(length=30), nullable=False, server_default='Queued'),
        sa.Column('provider_status', sa.String(length=50), nullable=False, server_default=''),
        sa.Column('provider_message_id', sa.String(length=128), nullable=True),
        sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('next_attempt_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_error', sa.String(length=1000), nullable=False, server_default=''),
        sa.Column('cancel_reason', sa.String(length=500), nullable=False, server_default=''),
        sa.Column('triggered_by', sa.String(length=36), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('queued_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('delivered_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('read_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('failed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('status_updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('history', sa.JSON(), nullable=False),
        sa.CheckConstraint("status IN ('Queued','Sending','Submitted','Sent','Delivered','Read','Failed','Unknown','Cancelled')",
                           name='notification_status'),
    )
    op.create_index('ix_notifications_patient', 'notifications', ['patient'])
    op.create_index('ix_notifications_clinic', 'notifications', ['clinic'])
    op.create_index('ix_notifications_status', 'notifications', ['status'])
    op.create_index('ix_notifications_next_attempt_at', 'notifications', ['next_attempt_at'])
    op.create_index('ix_notifications_provider_message_id', 'notifications', ['provider_message_id'])

    op.create_table(
        'whatsapp_webhook_events',
        sa.Column('event_key', sa.String(length=200), primary_key=True),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('provider_message_id', sa.String(length=128), nullable=True),
        sa.Column('received_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('payload', sa.JSON(), nullable=False),
    )
    op.create_index('ix_whatsapp_webhook_events_provider_message_id', 'whatsapp_webhook_events', ['provider_message_id'])


def downgrade():
    op.drop_table('whatsapp_webhook_events')
    op.drop_table('notifications')
    op.drop_table('messaging_permissions')
    op.drop_column('appointments', 'purpose')
