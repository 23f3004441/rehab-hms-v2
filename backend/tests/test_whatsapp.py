"""WhatsApp registration/assessment confirmations — uses a mock provider; never contacts Meta."""
import hashlib
import hmac
import json
from datetime import date, timedelta

import pytest

from app import messaging as WA
from app.core.database import factory
from app.models import Notification, Patient

from test_application import env, make_client, action, today  # noqa: F401  (env is a fixture)

SECRET = 'test-app-secret'


@pytest.fixture(autouse=True)
def wa_env(monkeypatch):
    monkeypatch.setenv('WHATSAPP_ENABLED', 'true')
    monkeypatch.setenv('WHATSAPP_PHONE_NUMBER_ID', '000000000000')
    monkeypatch.setenv('WHATSAPP_ACCESS_TOKEN', 'test-token-not-real')
    monkeypatch.setenv('WHATSAPP_APP_SECRET', SECRET)
    monkeypatch.setenv('WHATSAPP_WEBHOOK_VERIFY_TOKEN', 'verify-me')


class MockProvider:
    def __init__(self, *results):
        self.results = list(results) or [WA.SendResult('accepted', 'wamid.TEST1', 'accepted')]
        self.calls = []

    def send_template(self, to, name, language, params):
        self.calls.append({'to': to, 'name': name, 'language': language, 'params': params})
        return self.results.pop(0) if len(self.results) > 1 else self.results[0]


def tomorrow():
    return (date.fromisoformat(today()) + timedelta(days=1)).isoformat()


def register(app, **extra):
    rc, rcsrf = make_client(app, 'reception')
    body = {'name': 'Asha Menon', 'age': 29, 'phone': '9876500301', 'sex': 'Female', 'concern': 'Right shoulder pain',
            'referral_source': 'Self / Walk-in', 'privacy_consent': True, **extra}
    r = action(rc, rcsrf, 'patient', body)
    assert r.status_code == 200, r.text
    return rc, rcsrf, r.json()['id']


def grant(c, csrf, pid, recipient='patient'):
    r = action(c, csrf, 'messagingPermission', {'patient': pid, 'recipient_type': recipient, 'status': 'granted',
                                                'source': 'Verbal consent at reception'})
    assert r.status_code == 200, r.text


def preview(c, pid, recipient='patient'):
    r = c.get(f'/api/notifications/preview?patient={pid}&recipient={recipient}')
    assert r.status_code == 200, r.text
    return r.json()


def send(c, csrf, pid, recipient='patient', fp=None):
    return action(c, csrf, 'notificationSend', {'patient': pid, 'recipient_type': recipient,
                                                'preview_fingerprint': fp if fp is not None else preview(c, pid, recipient)['preview_fingerprint']})


def book(c, csrf, pid, room='Therapy 1', purpose='Initial assessment', time='10:30'):
    r = action(c, csrf, 'book', {'patient': pid, 'date': tomorrow(), 'time': time, 'duration': 45,
                                 'therapist': 'therapist', 'room': room, 'purpose': purpose})
    assert r.status_code == 200, r.text
    return r.json()['id']


def dispatch(app, provider):
    return WA.process_due(factory(app.state.engine), provider)


def notif(app, nid):
    with factory(app.state.engine)() as db:
        n = db.get(Notification, nid)
        db.expunge(n)
        return n


def signed(c, payload):
    raw = json.dumps(payload).encode()
    sig = 'sha256=' + hmac.new(SECRET.encode(), raw, hashlib.sha256).hexdigest()
    return c.post('/api/whatsapp/webhook', content=raw, headers={'X-Hub-Signature-256': sig, 'Content-Type': 'application/json'})


def status_event(mid, status, ts, errors=None):
    st = {'id': mid, 'status': status, 'timestamp': str(ts), 'recipient_id': '919876500301'}
    if errors:
        st['errors'] = errors
    return {'object': 'whatsapp_business_account', 'entry': [{'id': 'WABA', 'changes': [{'field': 'messages', 'value': {
        'messaging_product': 'whatsapp', 'metadata': {'display_phone_number': '15550000000', 'phone_number_id': '000000000000'},
        'statuses': [st]}}]}]}


# ------------------------------------------------------------------------------------ content
def test_registration_only_message_uses_persisted_values_and_no_placeholders(env):
    app, _ = env
    rc, rcsrf, pid = register(app)
    grant(rc, rcsrf, pid)
    pv = preview(rc, pid)
    assert pv['ok'] and pv['template_key'] == 'registration'
    assert pv['recipient']['phone'] == '+919876500301' and pv['message_type'] == 'Registration confirmation'
    text = pv['preview_text']
    assert 'Asha Menon' in text and 'Test Centre' in text and 'has not yet been confirmed' in text
    assert 'Patient ID: PT-' in text and 'Registered on:' in text
    for bad in ('undefined', 'null', 'None', '{{'):
        assert bad not in text


def test_preferred_slot_and_therapist_are_not_presented_as_confirmed(env):
    app, _ = env
    rc, rcsrf, pid = register(app, preferred_date=tomorrow(), preferred_time='Morning', preferred_therapist='therapist')
    grant(rc, rcsrf, pid)
    pv = preview(rc, pid)
    assert pv['template_key'] == 'registration'
    assert 'Therapist' not in pv['preview_text'] and 'Assessment:' not in pv['preview_text']


def test_confirmed_assessment_with_therapist_and_room(env):
    app, _ = env
    rc, rcsrf, pid = register(app)
    grant(rc, rcsrf, pid)
    book(rc, rcsrf, pid, room='Therapy 2')
    pv = preview(rc, pid)
    assert pv['template_key'] == 'assessment_full'
    assert 'Therapist: Therapist' in pv['preview_text'] and 'Room: Therapy 2' in pv['preview_text']
    assert 'Assessment:' in pv['preview_text'] and '10:30 AM' in pv['preview_text']


def test_confirmed_assessment_without_a_room_omits_the_room_line(env):
    app, _ = env
    rc, rcsrf, pid = register(app)
    grant(rc, rcsrf, pid)
    book(rc, rcsrf, pid, room='Home visit')
    pv = preview(rc, pid)
    assert pv['template_key'] == 'assessment_therapist' and 'Room:' not in pv['preview_text']


def test_therapy_session_booking_is_not_an_assessment_confirmation(env):
    app, _ = env
    rc, rcsrf, pid = register(app)
    grant(rc, rcsrf, pid)
    book(rc, rcsrf, pid, purpose='Therapy session')
    assert preview(rc, pid)['template_key'] == 'registration'


# -------------------------------------------------------------------- blocking conditions
def test_missing_permission_declined_and_revoked_block_sending(env):
    app, _ = env
    rc, rcsrf, pid = register(app)
    pv = preview(rc, pid)
    assert not pv['ok'] and pv['permission']['status'] == 'not_recorded'
    assert send(rc, rcsrf, pid).status_code == 409
    for status in ('declined', 'revoked'):
        assert action(rc, rcsrf, 'messagingPermission', {'patient': pid, 'status': status, 'source': 'Patient request by phone'}).status_code == 200
        assert preview(rc, pid)['permission']['status'] == status
        assert send(rc, rcsrf, pid).status_code == 409


def test_invalid_phone_blocks_sending(env):
    app, _ = env
    rc, rcsrf, pid = register(app)
    grant(rc, rcsrf, pid)
    with factory(app.state.engine)() as db, db.begin():
        db.get(Patient, pid).phone = '12345'
    pv = preview(rc, pid)
    assert not pv['ok'] and any('mobile number' in b for b in pv['blocking'])


def test_not_configured_shows_clear_reason_and_never_fakes_success(env, monkeypatch):
    app, _ = env
    rc, rcsrf, pid = register(app)
    grant(rc, rcsrf, pid)
    monkeypatch.setenv('WHATSAPP_ENABLED', 'false')
    pv = preview(rc, pid)
    assert not pv['ok'] and any('not configured' in b for b in pv['blocking'])
    assert send(rc, rcsrf, pid).status_code == 409


def test_clinic_phone_placeholder_blocks_sending(env):
    app, _ = env
    rc, rcsrf, pid = register(app)
    grant(rc, rcsrf, pid)
    adm, acsrf = make_client(app, 'admin')
    assert action(adm, acsrf, 'settings', {'name': 'Test Centre', 'address': 'x', 'phone': 'Configure contact number'}).status_code == 200
    assert any('contact number' in b for b in preview(rc, pid)['blocking'])


def test_caregiver_only_when_explicitly_permitted_and_selected(env):
    app, _ = env
    rc, rcsrf, pid = register(app, guardian='Ravi Menon', relationship='Spouse', caregiver_phone='9876500999')
    grant(rc, rcsrf, pid)
    assert preview(rc, pid)['recipient']['phone'] == '+919876500301'          # default is the patient
    assert not preview(rc, pid, 'caregiver')['ok']                            # caregiver needs its own permission
    grant(rc, rcsrf, pid, 'caregiver')
    pv = preview(rc, pid, 'caregiver')
    assert pv['ok'] and pv['recipient']['phone'] == '+919876500999' and pv['recipient']['relationship'] == 'Spouse'


# --------------------------------------------------------------------- reliability
def test_double_click_and_repeated_requests_create_one_message(env):
    app, _ = env
    rc, rcsrf, pid = register(app)
    grant(rc, rcsrf, pid)
    ids = {send(rc, rcsrf, pid).json()['id'] for _ in range(3)}
    assert len(ids) == 1
    with factory(app.state.engine)() as db:
        assert db.query(Notification).filter(Notification.patient == pid).count() == 1


def test_stale_preview_must_be_reviewed_again(env):
    app, _ = env
    rc, rcsrf, pid = register(app)
    grant(rc, rcsrf, pid)
    old_fp = preview(rc, pid)['preview_fingerprint']
    book(rc, rcsrf, pid)                                   # message content changes (now an assessment confirmation)
    r = send(rc, rcsrf, pid, fp=old_fp)
    assert r.status_code == 409 and 'Review the preview again' in r.json()['detail']


def test_accepted_is_submitted_not_delivered_and_webhooks_advance_status(env):
    app, c = env
    rc, rcsrf, pid = register(app)
    grant(rc, rcsrf, pid)
    nid = send(rc, rcsrf, pid).json()['id']
    prov = MockProvider(WA.SendResult('accepted', 'wamid.ABC', 'accepted'))
    assert dispatch(app, prov) == 1
    assert prov.calls[0]['to'] == '+919876500301' and prov.calls[0]['name'] == 'hospai_registration_confirmation'
    n = notif(app, nid)
    assert n.status == 'Submitted' and n.provider_message_id == 'wamid.ABC' and n.delivered_at is None
    # out of order: read arrives first, then a late "sent"; duplicate read is ignored
    assert signed(c, status_event('wamid.ABC', 'read', 1700000300)).status_code == 200
    assert signed(c, status_event('wamid.ABC', 'sent', 1700000100)).status_code == 200
    dup = signed(c, status_event('wamid.ABC', 'read', 1700000300)).json()
    n = notif(app, nid)
    assert n.status == 'Read' and n.sent_at is not None and n.delivered_at is None   # delivered not fabricated
    assert dup['duplicate'] == 1


def test_webhook_rejects_bad_signature_and_verifies_handshake(env):
    app, c = env
    assert c.post('/api/whatsapp/webhook', content=b'{}', headers={'X-Hub-Signature-256': 'sha256=bad'}).status_code == 401
    ok = c.get('/api/whatsapp/webhook?hub.mode=subscribe&hub.verify_token=verify-me&hub.challenge=12345')
    assert ok.status_code == 200 and ok.text == '12345'
    assert c.get('/api/whatsapp/webhook?hub.mode=subscribe&hub.verify_token=wrong&hub.challenge=1').status_code == 403


def test_transient_failure_retries_with_backoff_then_permanent_fails(env):
    app, _ = env
    rc, rcsrf, pid = register(app)
    grant(rc, rcsrf, pid)
    nid = send(rc, rcsrf, pid).json()['id']
    dispatch(app, MockProvider(WA.SendResult('transient', error='HTTP 503')))
    n = notif(app, nid)
    assert n.status == 'Queued' and n.attempts == 1 and n.next_attempt_at is not None
    assert dispatch(app, MockProvider()) == 0                                    # not due yet: backoff respected
    with factory(app.state.engine)() as db, db.begin():
        db.get(Notification, nid).next_attempt_at = None
    dispatch(app, MockProvider(WA.SendResult('permanent', error='HTTP 400 · 132001 · template not found')))
    n = notif(app, nid)
    assert n.status == 'Failed' and '132001' in n.last_error
    assert action(rc, rcsrf, 'notificationRetry', {'patient': pid, 'notification': nid}).status_code == 200
    assert notif(app, nid).status == 'Queued'


def test_ambiguous_timeout_becomes_unknown_and_is_not_resent_automatically(env):
    app, _ = env
    rc, rcsrf, pid = register(app)
    grant(rc, rcsrf, pid)
    nid = send(rc, rcsrf, pid).json()['id']
    prov = MockProvider(WA.SendResult('ambiguous', error='No response after sending (ReadTimeout)'))
    dispatch(app, prov)
    assert notif(app, nid).status == 'Unknown'
    assert dispatch(app, MockProvider()) == 0 and len(prov.calls) == 1             # no automatic resend
    r = action(rc, rcsrf, 'notificationRetry', {'patient': pid, 'notification': nid})
    assert r.status_code == 409 and 'Confirm' in r.json()['detail']
    assert action(rc, rcsrf, 'notificationRetry', {'patient': pid, 'notification': nid, 'confirm_possible_duplicate': True}).status_code == 200


def test_changed_appointment_cancels_outdated_confirmation_before_dispatch(env):
    app, _ = env
    rc, rcsrf, pid = register(app)
    grant(rc, rcsrf, pid)
    appt = book(rc, rcsrf, pid)
    nid = send(rc, rcsrf, pid).json()['id']
    assert action(rc, rcsrf, 'status', {'patient': pid, 'appointment': appt, 'status': 'Cancelled'}).status_code == 200
    prov = MockProvider()
    dispatch(app, prov)
    n = notif(app, nid)
    assert n.status == 'Cancelled' and 'changed or was cancelled' in n.cancel_reason and not prov.calls


def test_registration_message_cancelled_if_assessment_booked_before_dispatch(env):
    app, _ = env
    rc, rcsrf, pid = register(app)
    grant(rc, rcsrf, pid)
    nid = send(rc, rcsrf, pid).json()['id']
    book(rc, rcsrf, pid)
    dispatch(app, MockProvider())
    assert notif(app, nid).status == 'Cancelled'


def test_permission_revoked_before_dispatch_and_stop_reply(env):
    app, c = env
    rc, rcsrf, pid = register(app)
    grant(rc, rcsrf, pid)
    nid = send(rc, rcsrf, pid).json()['id']
    stop = {'object': 'whatsapp_business_account', 'entry': [{'id': 'WABA', 'changes': [{'field': 'messages', 'value': {
        'messaging_product': 'whatsapp', 'metadata': {}, 'messages': [{'from': '919876500301', 'id': 'wamid.IN1', 'timestamp': '1700000000',
                                                                        'type': 'text', 'text': {'body': 'STOP'}}]}}]}]}
    assert signed(c, stop).json()['opt_out'] == 1
    assert notif(app, nid).status == 'Cancelled'
    assert preview(rc, pid)['permission']['status'] == 'revoked'


def test_failed_webhook_after_delivered_does_not_regress(env):
    app, c = env
    rc, rcsrf, pid = register(app)
    grant(rc, rcsrf, pid)
    nid = send(rc, rcsrf, pid).json()['id']
    dispatch(app, MockProvider(WA.SendResult('accepted', 'wamid.D1', 'accepted')))
    signed(c, status_event('wamid.D1', 'delivered', 1700000200))
    signed(c, status_event('wamid.D1', 'failed', 1700000100, errors=[{'code': 131026, 'title': 'Message undeliverable'}]))
    assert notif(app, nid).status == 'Delivered'


# ------------------------------------------------------------------------ access & consent
def test_staff_permissions_and_patient_isolation(env):
    app, _ = env
    rc, rcsrf, pid = register(app)
    th, thcsrf = make_client(app, 'therapist')
    assert th.get(f'/api/notifications/preview?patient={pid}').status_code == 403
    assert action(th, thcsrf, 'notificationSend', {'patient': pid}).status_code == 403
    acc, _ = make_client(app, 'accounts')
    assert acc.get('/api/state').json()['notifications'] == []
    grant(rc, rcsrf, pid)
    send(rc, rcsrf, pid)
    assert len(rc.get('/api/state').json()['notifications']) == 1
    state = rc.get('/api/state').json()
    assert 'idempotency_key' not in state['notifications'][0] and 'access_token' not in json.dumps(state['whatsapp'])


def test_treatment_consent_moved_to_initial_assessment(env):
    app, _ = env
    rc, rcsrf, pid = register(app)
    with factory(app.state.engine)() as db:
        d = db.get(Patient, pid).data
    assert 'treatment_consent' not in d and d['privacy_consent'] is True and d['registered_at']
    lead, lcsrf = make_client(app, 'clinical_lead')
    r = action(lead, lcsrf, 'assessment', {'patient': pid, 'status': 'Signed', 'history': 'h'})
    assert r.status_code == 409 and 'treatment consent' in r.json()['detail']
    assert action(lead, lcsrf, 'assessment', {'patient': pid, 'status': 'Draft', 'history': 'h'}).status_code == 200   # drafts allowed
    r = action(lead, lcsrf, 'assessment', {'patient': pid, 'status': 'Signed', 'history': 'h', 'treatment_consent_given': True,
                                           'treatment_consent_by': 'Patient'})
    assert r.status_code == 200, r.text
    with factory(app.state.engine)() as db:
        recs = db.get(Patient, pid).data['consent_records']
    t = [x for x in recs if x['type'] == 'treatment']
    assert t and t[0]['version'] == 'treatment-consent-v1' and t[0]['recorded_by'] == 'clinical_lead' and t[0]['given_by'] == 'Patient'


def test_registration_never_manufactures_consent(env):
    app, _ = env
    rc, rcsrf = make_client(app, 'reception')
    r = action(rc, rcsrf, 'patient', {'name': 'No Consent', 'age': 30, 'phone': '9876500888', 'sex': 'Male',
                                      'concern': 'Neck pain', 'referral_source': 'Self / Walk-in'})
    assert r.status_code == 200
    with factory(app.state.engine)() as db:
        d = db.get(Patient, r.json()['id']).data
    assert d['privacy_consent'] is False and 'consent_records' not in d and 'treatment_consent' not in d


# ------------------------------------------------------------------ registration: no opt-in, no auto-send,
# explicit-only assessment booking through the normal scheduling checks
def _rows(app, model, **flt):
    from sqlalchemy import select
    with factory(app.state.engine)() as db:
        q = select(model)
        for k, v in flt.items():
            q = q.where(getattr(model, k) == v)
        return list(db.scalars(q))


def test_registration_ignores_whatsapp_opt_in_and_never_queues(env):
    from app.models import MessagingPermission
    app, _ = env
    _, _, pid = register(app, whatsapp_opt_in=True, book_assessment=True, assessment_date=tomorrow(),
                         assessment_time='11:00', assessment_therapist='therapist', assessment_room='Therapy 2')
    assert _rows(app, MessagingPermission, patient=pid) == []      # no permission manufactured
    assert _rows(app, Notification, patient=pid) == []             # nothing queued without staff review


def test_registration_booking_requires_every_explicit_choice(env):
    from app.models import Appointment
    app, _ = env
    rc, rcsrf = make_client(app, 'reception')
    base = {'name': 'Ravi Teja', 'age': 33, 'phone': '9876500401', 'sex': 'Male', 'concern': 'Knee pain',
            'referral_source': 'Self / Walk-in', 'privacy_consent': True,
            'preferred_time': 'Morning', 'preferred_therapist': 'therapist', 'book_assessment': True}
    r = action(rc, rcsrf, 'patient', base)                         # preferences only: must not become a booking
    assert r.status_code == 422 and 'select the date, time, therapist, room' in r.text
    r = action(rc, rcsrf, 'patient', {**base, 'assessment_date': tomorrow(), 'assessment_time': 'Morning',
                                      'assessment_therapist': 'therapist', 'assessment_room': 'Therapy 1'})
    assert r.status_code == 422 and 'assessment_time' in r.text      # a part of day is not a clock time
    assert _rows(app, Patient, phone='9876500401') == []           # rejected registrations leave nothing behind


def test_registration_booking_uses_explicit_values_and_clash_checks(env):
    from app.models import Appointment
    app, _ = env
    _, _, pid = register(app, preferred_time='Evening', book_assessment=True, assessment_date=tomorrow(),
                         assessment_time='11:00', assessment_therapist='therapist', assessment_room='Therapy 2')
    (appt,) = _rows(app, Appointment, patient=pid)
    assert (appt.purpose, appt.time, appt.therapist, appt.room, appt.status) == \
        ('Initial assessment', '11:00', 'therapist', 'Therapy 2', 'Scheduled')
    rc, rcsrf = make_client(app, 'reception')
    r = action(rc, rcsrf, 'patient', {'name': 'Second Patient', 'age': 40, 'phone': '9876500402', 'sex': 'Female',
                                      'concern': 'Back pain', 'referral_source': 'Self / Walk-in', 'privacy_consent': True,
                                      'book_assessment': True, 'assessment_date': tomorrow(), 'assessment_time': '11:15',
                                      'assessment_therapist': 'therapist', 'assessment_room': 'Therapy 1'})
    assert r.status_code == 409 and 'overlapping' in r.text        # same therapist, overlapping slot
    assert _rows(app, Patient, phone='9876500402') == []           # whole registration rolled back
    assert preview(rc, pid)['template_key'] == 'assessment_full'   # message reflects the real booking


def test_registration_without_booking_creates_no_appointment(env):
    from app.models import Appointment
    app, _ = env
    _, _, pid = register(app, preferred_time='Morning', preferred_therapist='therapist', preferred_date=tomorrow())
    assert _rows(app, Appointment, patient=pid) == []


# ------------------------------------------------------------------ manual "Open in WhatsApp" hand-off
def manual(c, csrf, pid, recipient='patient', fp=None):
    return action(c, csrf, 'notificationManual', {'patient': pid, 'recipient_type': recipient,
                                                  'preview_fingerprint': fp if fp is not None else preview(c, pid, recipient)['preview_fingerprint']})


def test_manual_handoff_works_without_cloud_api_and_is_never_recorded_as_sent(env, monkeypatch):
    from app.models import Audit
    monkeypatch.setenv('WHATSAPP_ENABLED', 'false')                 # Cloud API not configured
    app, _ = env
    rc, rcsrf, pid = register(app)
    pv = preview(rc, pid)
    assert pv['ok'] is False and pv['manual_ok'] is False           # permission still required
    assert 'WhatsApp is not configured on the server.' in pv['blocking']
    assert 'WhatsApp is not configured on the server.' not in pv['manual_blocking']
    assert manual(rc, rcsrf, pid).status_code == 409                # blocked until permission is recorded
    grant(rc, rcsrf, pid)
    pv = preview(rc, pid)
    assert pv['ok'] is False and pv['manual_ok'] is True and pv['manual_blocking'] == []
    assert pv['preview_text'].startswith('Hello Asha Menon,')
    assert manual(rc, rcsrf, pid).status_code == 200
    assert _rows(app, Notification, patient=pid) == []              # not a notification: never Sent / Delivered
    ev = [a for a in _rows(app, Audit) if a.action == 'whatsapp_manual_opened']
    assert len(ev) == 1 and ev[0].actor == 'reception' and ev[0].entity_id == f'{pid}|patient|registration'
    st = rc.get('/api/state').json()
    assert [(m['patient'], m['message_type'], m['by']) for m in st['whatsappManual']] == [(pid, 'Registration confirmation', 'Reception')]
    assert st['notifications'] == []
    assert send(rc, rcsrf, pid).status_code == 409                  # the tracked API path stays blocked


def test_manual_handoff_rules(env, monkeypatch):
    monkeypatch.setenv('WHATSAPP_ENABLED', 'false')
    app, _ = env
    rc, rcsrf, pid = register(app)
    grant(rc, rcsrf, pid)
    assert manual(rc, rcsrf, pid, fp='stale-fingerprint').status_code == 409      # changed since preview
    assert manual(rc, rcsrf, pid, recipient='caregiver').status_code == 409       # no caregiver on record
    tc, tcsrf = make_client(app, 'therapist')
    assert manual(tc, tcsrf, pid, fp='x').status_code == 403                      # therapists cannot send
    wa_cfg_missing = [b for b in preview(rc, pid)['manual_blocking']]
    assert wa_cfg_missing == []


def test_manual_handoff_blocked_for_clinic_placeholders(env, monkeypatch):
    from app.models import Settings
    monkeypatch.setenv('WHATSAPP_ENABLED', 'false')
    app, _ = env
    rc, rcsrf, pid = register(app)
    grant(rc, rcsrf, pid)
    with factory(app.state.engine)() as db, db.begin():
        db.get(Settings, 1).data = {'name': 'Test Centre', 'address': 'x', 'phone': 'Configure contact number', 'bedPolicyConfirmed': True}
    pv = preview(rc, pid)
    assert pv['manual_ok'] is False and any('contact number' in b for b in pv['manual_blocking'])    # never send placeholder text
    assert manual(rc, rcsrf, pid, fp=pv['preview_fingerprint']).status_code == 409


# ------------------------------------------------------------------ assign / change therapist (care team)
def _assign(c, csrf, pid, staff, **extra):
    return action(c, csrf, 'assignPatient', {'patient': pid, 'staff': staff, 'role': 'therapist', 'start_date': today(), **extra})


def test_assign_change_replaces_the_previous_therapist(env):
    from app.models import PatientAssignment, User
    app, _ = env
    with factory(app.state.engine)() as db, db.begin():
        db.add(User(id='ther2', username='ther2', name='Second Therapist', role='therapist', password_hash=db.get(User, 'therapist').password_hash, active=True))
    _, _, pid = register(app)
    lc, lcsrf = make_client(app, 'clinical_lead')
    assert _assign(lc, lcsrf, pid, 'therapist').status_code == 200
    assert _assign(lc, lcsrf, pid, 'therapist').status_code == 200                 # same person again: no duplicate row
    assert len(_rows(app, PatientAssignment, patient=pid)) == 1
    assert _assign(lc, lcsrf, pid, 'ther2').status_code == 200                     # change
    active = [a.staff for a in _rows(app, PatientAssignment, patient=pid) if a.end_date is None or a.end_date >= today()]
    assert active == ['ther2']                                                     # the first therapist is replaced
    t1, _ = make_client(app, 'therapist')
    assert pid not in [p['id'] for p in t1.get('/api/state').json()['patients']]   # and loses access
    t2, _ = make_client(app, 'therapist')
    st = lc.get('/api/state').json()
    assert [a['staff'] for a in st['patientAssignments'] if a['patient'] == pid and (a['end_date'] is None or a['end_date'] >= today())] == ['ther2']


def test_assign_change_can_move_upcoming_appointments_with_clash_check(env):
    from app.models import Appointment, User
    app, _ = env
    with factory(app.state.engine)() as db, db.begin():
        db.add(User(id='ther2', username='ther2', name='Second Therapist', role='therapist', password_hash=db.get(User, 'therapist').password_hash, active=True))
    rc, rcsrf, pid = register(app)
    appt_id = book(rc, rcsrf, pid, purpose='Initial assessment', time='10:30')
    lc, lcsrf = make_client(app, 'clinical_lead')
    assert _assign(lc, lcsrf, pid, 'ther2').status_code == 200
    assert next(a for a in _rows(app, Appointment, patient=pid)).therapist == 'therapist'          # not moved unless asked
    assert _assign(lc, lcsrf, pid, 'ther2', reassign_upcoming=True).status_code == 200
    assert next(a for a in _rows(app, Appointment, patient=pid)).therapist == 'ther2'              # moved on request
    _, _, pid2 = register(app, phone='9876500777', name='Another Patient')                         # ther2 busy at 10:30 -> clash
    book(rc, rcsrf, pid2, room='Therapy 2', purpose='Therapy session', time='10:45')
    r = _assign(lc, lcsrf, pid2, 'ther2', reassign_upcoming=True)
    assert r.status_code == 409 and 'overlapping' in r.text
    assert next(a for a in _rows(app, Appointment, patient=pid2)).therapist == 'therapist'         # nothing half-moved


def test_state_tells_the_ui_who_can_see_billing(env):
    app, _ = env
    for role, expected in (('admin', True), ('accounts', True), ('clinical_lead', False), ('reception', False), ('therapist', False)):
        c, _ = make_client(app, role)
        assert c.get('/api/state').json()['financeAccess'] is expected, role
