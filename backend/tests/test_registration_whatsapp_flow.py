"""Registration → assessment booking → WhatsApp confirmation, end to end.

Rules under test: registration never grants messaging permission and never sends or queues a message;
an assessment is booked only from explicit date / time / therapist / room choices; staff record
permission, review the preview, and click Send."""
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


def test_registration_booking_then_staff_reviewed_send(env):
    from sqlalchemy import select
    app, _ = env
    rc, rcsrf = make_client(app, 'reception')
    body = {'name': 'Pooja Sharma', 'age': 32, 'phone': '9876500444', 'sex': 'Female', 'concern': 'Cervical radiculopathy',
            'referral_source': 'Self / Walk-in', 'privacy_consent': True,
            'whatsapp_opt_in': True,                      # a stale client flag: must be ignored
            'book_assessment': True, 'assessment_date': tomorrow(), 'assessment_time': '11:00',
            'assessment_therapist': 'therapist', 'assessment_room': 'Therapy 2'}
    resp = action(rc, rcsrf, 'patient', body)
    assert resp.status_code == 200, resp.text
    pid = resp.json()['id']

    with factory(app.state.engine)() as db:
        assert db.scalar(select(MessagingPermission).where(MessagingPermission.patient == pid)) is None
        assert db.scalar(select(Notification).where(Notification.patient == pid)) is None      # no auto-send
        appt = db.scalar(select(Appointment).where(Appointment.patient == pid, Appointment.purpose == 'Initial assessment'))
        assert (appt.status, appt.date, appt.time, appt.therapist, appt.room) ==             ('Scheduled', tomorrow(), '11:00', 'therapist', 'Therapy 2')

    pv = rc.get(f'/api/notifications/preview?patient={pid}&recipient=patient').json()
    assert pv['ok'] is False and pv['permission']['status'] == 'not_recorded'
    assert pv['template_key'] == 'assessment_full'

    grant = action(rc, rcsrf, 'messagingPermission', {'patient': pid, 'recipient_type': 'patient', 'status': 'granted',
                                                      'source': 'Verbal consent at reception'})
    assert grant.status_code == 200, grant.text
    pv = rc.get(f'/api/notifications/preview?patient={pid}&recipient=patient').json()
    assert pv['ok'] is True and pv['recipient']['phone'] == '+919876500444'
    for expected in ('Pooja Sharma', 'Assessment:', '11:00 AM', 'Therapist: Therapist', 'Room: Therapy 2',
                     'Please be ready for your assessment at the scheduled time'):
        assert expected in pv['preview_text'], expected

    sent = action(rc, rcsrf, 'notificationSend', {'patient': pid, 'recipient_type': 'patient',
                                                  'preview_fingerprint': pv['preview_fingerprint']})
    assert sent.status_code == 200, sent.text
    with factory(app.state.engine)() as db:
        n = db.scalar(select(Notification).where(Notification.patient == pid))
        assert n.status == 'Queued' and n.template_key == 'assessment_full' and n.triggered_by == 'reception'


def test_registration_without_booking_sends_nothing_and_blocks_preview(env):
    from sqlalchemy import select
    app, _ = env
    rc, rcsrf = make_client(app, 'reception')
    body = {'name': 'Rahul Verma', 'age': 40, 'phone': '9876500555', 'sex': 'Male', 'concern': 'Knee osteoarthritis',
            'referral_source': 'Self / Walk-in', 'privacy_consent': True, 'whatsapp_opt_in': False}
    resp = action(rc, rcsrf, 'patient', body)
    assert resp.status_code == 200, resp.text
    pid = resp.json()['id']
    with factory(app.state.engine)() as db:
        assert db.scalar(select(MessagingPermission).where(MessagingPermission.patient == pid)) is None
        assert db.scalar(select(Notification).where(Notification.patient == pid)) is None
        assert db.scalar(select(Appointment).where(Appointment.patient == pid)) is None
    pv = rc.get(f'/api/notifications/preview?patient={pid}&recipient=patient').json()
    assert pv['ok'] is False and pv['permission']['status'] == 'not_recorded'
    assert pv['template_key'] == 'registration' and 'not yet been confirmed' in pv['preview_text']


def test_booking_at_registration_without_therapist_or_room_is_rejected(env):
    from sqlalchemy import select
    app, _ = env
    rc, rcsrf = make_client(app, 'reception')
    body = {'name': 'Rahul Verma', 'age': 40, 'phone': '9876500556', 'sex': 'Male', 'concern': 'Knee osteoarthritis',
            'referral_source': 'Self / Walk-in', 'privacy_consent': True,
            'book_assessment': True, 'assessment_date': tomorrow(), 'assessment_time': '14:00'}
    resp = action(rc, rcsrf, 'patient', body)
    assert resp.status_code == 422 and 'therapist, room' in resp.text      # nothing is guessed or defaulted
    with factory(app.state.engine)() as db:
        assert db.scalar(select(Patient).where(Patient.phone == '9876500556')) is None
