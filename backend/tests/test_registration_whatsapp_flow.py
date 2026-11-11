"""Integration tests for WhatsApp registration & initial assessment confirmation flow."""
from datetime import date, timedelta
import pytest
from app import messaging as WA
from app.core.database import factory
from app.models import Appointment, MessagingPermission, Notification, Patient
from test_application import env, make_client, action, today

SECRET = 'test-app-secret'


@pytest.fixture(autouse=True)
def wa_env(monkeypatch):
    monkeypatch.setenv('WHATSAPP_ENABLED', 'true')
    monkeypatch.setenv('WHATSAPP_PHONE_NUMBER_ID', '000000000000')
    monkeypatch.setenv('WHATSAPP_ACCESS_TOKEN', 'test-token-not-real')
    monkeypatch.setenv('WHATSAPP_APP_SECRET', SECRET)
    monkeypatch.setenv('WHATSAPP_WEBHOOK_VERIFY_TOKEN', 'verify-me')


def tomorrow():
    return (date.fromisoformat(today()) + timedelta(days=1)).isoformat()


def test_registration_with_whatsapp_opt_in_and_booked_assessment(env):
    """When a patient registers with WhatsApp opt-in and initial assessment booked:
    - MessagingPermission is automatically granted.
    - An Appointment for 'Initial assessment' is scheduled.
    - WhatsApp preview immediately renders 'assessment_full' with therapist, date, time, and room.
    - Notification is auto-queued in the database for background dispatch.
    """
    app, _ = env
    rc, rcsrf = make_client(app, 'reception')

    body = {
        'name': 'Pooja Sharma',
        'age': 32,
        'phone': '9876500444',
        'sex': 'Female',
        'concern': 'Cervical radiculopathy',
        'referral_source': 'Self / Walk-in',
        'privacy_consent': True,
        'whatsapp_opt_in': True,
        'book_assessment': True,
        'assessment_date': tomorrow(),
        'assessment_time': '11:00',
        'assessment_therapist': 'therapist',
        'assessment_room': 'Therapy 2'
    }

    resp = action(rc, rcsrf, 'patient', body)
    assert resp.status_code == 200, resp.text
    pid = resp.json()['id']

    with factory(app.state.engine)() as db:
        # 1. Verify MessagingPermission
        perm = db.scalar(
            WA.select(MessagingPermission).where(
                MessagingPermission.patient == pid,
                MessagingPermission.recipient_type == 'patient'
            )
        )
        assert perm is not None
        assert perm.status == 'granted'
        assert perm.phone == '+919876500444'

        # 2. Verify Initial Assessment Appointment
        appt = db.scalar(
            WA.select(Appointment).where(
                Appointment.patient == pid,
                Appointment.purpose == 'Initial assessment'
            )
        )
        assert appt is not None
        assert appt.status == 'Scheduled'
        assert appt.date == tomorrow()
        assert appt.time == '11:00'
        assert appt.therapist == 'therapist'
        assert appt.room == 'Therapy 2'

        # 3. Verify Auto-queued Notification
        notif = db.scalar(
            WA.select(Notification).where(
                Notification.patient == pid,
                Notification.status == 'Queued'
            )
        )
        assert notif is not None
        assert notif.template_key == 'assessment_full'
        assert notif.recipient_phone == '+919876500444'
        assert 'Pooja Sharma' in notif.preview_text
        assert 'Assessment:' in notif.preview_text
        assert '11:00 AM' in notif.preview_text
        assert 'Therapist: Therapist' in notif.preview_text
        assert 'Room: Therapy 2' in notif.preview_text
        assert 'Please be ready for your assessment at the scheduled time' in notif.preview_text

    # 4. Verify preview endpoint returns assessment_full
    pv_resp = rc.get(f'/api/notifications/preview?patient={pid}&recipient=patient')
    assert pv_resp.status_code == 200, pv_resp.text
    pv = pv_resp.json()
    assert pv['ok'] is True
    assert pv['template_key'] == 'assessment_full'
    assert 'Therapist: Therapist' in pv['preview_text']
    assert 'Room: Therapy 2' in pv['preview_text']
    assert '11:00 AM' in pv['preview_text']


def test_registration_without_whatsapp_opt_in_does_not_grant_permission(env):
    """When a patient registers without WhatsApp opt-in:
    - MessagingPermission is NOT granted.
    - No notification is queued.
    """
    app, _ = env
    rc, rcsrf = make_client(app, 'reception')

    body = {
        'name': 'Rahul Verma',
        'age': 40,
        'phone': '9876500555',
        'sex': 'Male',
        'concern': 'Knee osteoarthritis',
        'referral_source': 'Self / Walk-in',
        'privacy_consent': True,
        'whatsapp_opt_in': False,
        'book_assessment': True,
        'assessment_date': tomorrow(),
        'assessment_time': '14:00'
    }

    resp = action(rc, rcsrf, 'patient', body)
    assert resp.status_code == 200, resp.text
    pid = resp.json()['id']

    with factory(app.state.engine)() as db:
        perm = db.scalar(
            WA.select(MessagingPermission).where(
                MessagingPermission.patient == pid,
                MessagingPermission.recipient_type == 'patient'
            )
        )
        assert perm is None

        notif = db.scalar(
            WA.select(Notification).where(Notification.patient == pid)
        )
        assert notif is None

    # Preview should report permission missing
    pv_resp = rc.get(f'/api/notifications/preview?patient={pid}&recipient=patient')
    assert pv_resp.status_code == 200
    pv = pv_resp.json()
    assert pv['ok'] is False
    assert pv['permission']['status'] == 'not_recorded'
