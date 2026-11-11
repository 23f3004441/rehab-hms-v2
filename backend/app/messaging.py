"""
WhatsApp registration / assessment confirmations (WhatsApp Business Platform Cloud API).

Principles
- Message content comes only from persisted records and deterministic, pre-approved templates.
  Nothing is inferred: a preferred slot is not an appointment, a preferred therapist is not an
  assigned therapist, and registration time is not appointment time.
- Sending is staff-initiated and asynchronous: an action queues a Notification after the
  triggering record is committed; a background dispatcher submits it to the provider.
- Statuses move forward only on provider evidence. "Submitted" means the API accepted the
  request; Sent/Delivered/Read come only from authenticated webhooks.
- An ambiguous failure (request may have reached the provider) becomes "Unknown" and is never
  re-sent automatically.
- Secrets live only in server environment variables and are never logged or returned.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import threading
import time as _time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select

from .models import (Appointment, MessagingPermission, Notification, Patient, Settings, User,
                     WhatsAppWebhookEvent)

log = logging.getLogger("hospai.whatsapp")

CLINIC_ID = 'default'                       # single-clinic deployment; column kept for tenant scoping
PLACEHOLDER_VALUES = {'', 'configure contact number', 'configure centre address'}
MOBILE_IN = re.compile(r'^[6-9]\d{9}$')
SENDABLE_ROLES = {'admin', 'reception', 'clinical_lead'}
NOT_CONFIGURED_MSG = 'WhatsApp is not configured on the server.'
MANUAL_AUDIT_ACTION = 'whatsapp_manual_opened'
ACTIVE_STATUSES = {'Queued', 'Sending', 'Submitted', 'Sent', 'Delivered', 'Read', 'Unknown'}
RANK = {'Submitted': 1, 'Sent': 2, 'Delivered': 3, 'Read': 4}
BACKOFF_SECONDS = [30, 120, 600, 1800]      # bounded: at most len(BACKOFF)+1 attempts for transient errors
MAX_ATTEMPTS = len(BACKOFF_SECONDS) + 1
OPT_OUT_WORDS = {'stop', 'unsubscribe', 'stop all', 'opt out', 'optout', 'cancel'}

PERMISSION_SOURCES = ('Verbal consent at reception', 'Written consent form', 'Patient request by phone',
                      'Patient profile update', 'Patient opt-out (STOP reply)')


# --------------------------------------------------------------------------------------- config
def config() -> dict:
    """Read live so tests and deployments can change the environment without code changes."""
    return {
        'enabled': os.getenv('WHATSAPP_ENABLED', 'false').lower() in ('1', 'true', 'yes'),
        'api_version': os.getenv('WHATSAPP_API_VERSION', 'v24.0'),
        'graph_base': os.getenv('WHATSAPP_GRAPH_BASE_URL', 'https://graph.facebook.com').rstrip('/'),
        'phone_number_id': os.getenv('WHATSAPP_PHONE_NUMBER_ID', ''),
        'access_token': os.getenv('WHATSAPP_ACCESS_TOKEN', ''),
        'app_secret': os.getenv('WHATSAPP_APP_SECRET', ''),
        'verify_token': os.getenv('WHATSAPP_WEBHOOK_VERIFY_TOKEN', ''),
        'language': os.getenv('WHATSAPP_TEMPLATE_LANGUAGE', 'en'),
        'country_code': os.getenv('WHATSAPP_DEFAULT_COUNTRY_CODE', '91'),
        'timezone': os.getenv('CLINIC_TIMEZONE', 'Asia/Kolkata'),
    }


def config_status() -> dict:
    """Public, secret-free configuration status for the UI."""
    c = config()
    missing = []
    if not c['enabled']:
        missing.append('WHATSAPP_ENABLED')
    for k, env in (('phone_number_id', 'WHATSAPP_PHONE_NUMBER_ID'), ('access_token', 'WHATSAPP_ACCESS_TOKEN')):
        if not c[k]:
            missing.append(env)
    webhook_missing = [env for k, env in (('app_secret', 'WHATSAPP_APP_SECRET'), ('verify_token', 'WHATSAPP_WEBHOOK_VERIFY_TOKEN')) if not c[k]]
    return {'configured': not missing, 'missing': missing, 'webhook_configured': not webhook_missing,
            'webhook_missing': webhook_missing, 'api_version': c['api_version'], 'language': c['language'],
            'timezone': c['timezone']}


# ------------------------------------------------------------------------------------ templates
# Approved utility templates. Names, language and parameter order must match what is approved in
# WhatsApp Manager (see docs/WHATSAPP.md). Text is reproduced here only for the staff preview.
TEMPLATES: dict[str, dict] = {
    'registration': {
        'name': 'hospai_registration_confirmation', 'version': '1', 'message_type': 'Registration confirmation',
        'params': ['patient_name', 'clinic_name', 'patient_id', 'registration_date', 'registration_time', 'clinic_phone'],
        'body': ('Hello {{1}},\nYour registration at {{2}} is complete.\n\nPatient ID: {{3}}\n'
                 'Registered on: {{4}} at {{5}}\n\nYour assessment appointment has not yet been confirmed.\n'
                 'For assistance, contact {{6}}.'),
    },
    'assessment_full': {
        'name': 'hospai_assessment_confirmation_full', 'version': '1', 'message_type': 'Registration & assessment confirmation',
        'params': ['patient_name', 'clinic_name', 'patient_id', 'appointment_date', 'appointment_time',
                   'assigned_therapist', 'assigned_room', 'clinic_phone'],
        'body': ('Hello {{1}},\nYour registration at {{2}} is complete.\n\nPatient ID: {{3}}\n'
                 'Assessment: {{4}} at {{5}}\nTherapist: {{6}}\nRoom: {{7}}\n\n'
                 'Please be ready for your assessment at the scheduled time.\nFor assistance, contact {{8}}.'),
    },
    'assessment_therapist': {
        'name': 'hospai_assessment_confirmation_therapist', 'version': '1', 'message_type': 'Registration & assessment confirmation',
        'params': ['patient_name', 'clinic_name', 'patient_id', 'appointment_date', 'appointment_time',
                   'assigned_therapist', 'clinic_phone'],
        'body': ('Hello {{1}},\nYour registration at {{2}} is complete.\n\nPatient ID: {{3}}\n'
                 'Assessment: {{4}} at {{5}}\nTherapist: {{6}}\n\n'
                 'Please be ready for your assessment at the scheduled time.\nFor assistance, contact {{7}}.'),
    },
    'assessment_room': {
        'name': 'hospai_assessment_confirmation_room', 'version': '1', 'message_type': 'Registration & assessment confirmation',
        'params': ['patient_name', 'clinic_name', 'patient_id', 'appointment_date', 'appointment_time',
                   'assigned_room', 'clinic_phone'],
        'body': ('Hello {{1}},\nYour registration at {{2}} is complete.\n\nPatient ID: {{3}}\n'
                 'Assessment: {{4}} at {{5}}\nRoom: {{6}}\n\n'
                 'Please be ready for your assessment at the scheduled time.\nFor assistance, contact {{7}}.'),
    },
    'assessment_basic': {
        'name': 'hospai_assessment_confirmation_basic', 'version': '1', 'message_type': 'Registration & assessment confirmation',
        'params': ['patient_name', 'clinic_name', 'patient_id', 'appointment_date', 'appointment_time', 'clinic_phone'],
        'body': ('Hello {{1}},\nYour registration at {{2}} is complete.\n\nPatient ID: {{3}}\n'
                 'Assessment: {{4}} at {{5}}\n\n'
                 'Please be ready for your assessment at the scheduled time.\nFor assistance, contact {{6}}.'),
    },
}


def template_name(key: str) -> str:
    """Approved template name; overridable per deployment, e.g. WHATSAPP_TEMPLATE_REGISTRATION."""
    return os.getenv(f'WHATSAPP_TEMPLATE_{key.upper()}', TEMPLATES[key]['name'])


def render_preview(key: str, params: list[str]) -> str:
    body = TEMPLATES[key]['body']
    for i, value in enumerate(params, start=1):
        body = body.replace('{{%d}}' % i, value)
    return body


# ---------------------------------------------------------------------------------- formatting
def to_e164(raw: str, country_code: str) -> str | None:
    digits = re.sub(r'\D', '', str(raw or ''))
    if MOBILE_IN.match(digits) and country_code == '91':
        return '+91' + digits
    if digits.startswith(country_code) and MOBILE_IN.match(digits[len(country_code):]):
        return '+' + digits
    return None


def _local(dt: datetime, tz: str) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(ZoneInfo(tz))


def fmt_date(d) -> str:
    return d.strftime('%d %b %Y').lstrip('0')


def fmt_time(t) -> str:
    return t.strftime('%I:%M %p').lstrip('0')


def _usable(value) -> bool:
    return bool(value) and str(value).strip().lower() not in PLACEHOLDER_VALUES and str(value).strip().lower() not in ('none', 'null', 'undefined')


# ------------------------------------------------------------------------------- permissions
def current_permission(db, patient_id: str, recipient_type: str, phone: str | None) -> MessagingPermission | None:
    if not phone:
        return None
    rows = list(db.scalars(select(MessagingPermission).where(
        MessagingPermission.patient == patient_id, MessagingPermission.recipient_type == recipient_type,
        MessagingPermission.phone == phone, MessagingPermission.channel == 'whatsapp')))
    rows.sort(key=lambda r: (r.recorded_at or datetime.min.replace(tzinfo=timezone.utc)))
    return rows[-1] if rows else None


def permission_dict(perm: MessagingPermission | None, names: dict) -> dict:
    if not perm:
        return {'status': 'not_recorded'}
    return {'status': perm.status, 'source': perm.source, 'recorded_at': perm.recorded_at.isoformat() if perm.recorded_at else None,
            'recorded_by': names.get(perm.recorded_by, 'Patient (opt-out reply)' if perm.recorded_by is None else ''),
            'phone': perm.phone, 'note': perm.note}


# --------------------------------------------------------------------------- recipients & facts
def recipients(patient: Patient, country_code: str) -> dict:
    d = patient.data or {}
    out = {'patient': {'type': 'patient', 'name': patient.name, 'relationship': 'Patient',
                       'phone': to_e164(patient.phone, country_code), 'raw_phone': patient.phone}}
    cg_phone = to_e164(d.get('caregiver_phone', ''), country_code)
    cg_name = (d.get('guardian_name') or (d.get('guardian') or '').split('(')[0]).strip()
    if d.get('caregiver_phone'):
        out['caregiver'] = {'type': 'caregiver', 'name': cg_name, 'relationship': d.get('relationship') or 'Caregiver',
                            'phone': cg_phone, 'raw_phone': d.get('caregiver_phone')}
    return out


def confirmed_assessment(db, patient_id: str, tz: str) -> Appointment | None:
    """Earliest upcoming appointment explicitly booked as an initial assessment."""
    now_local = datetime.now(ZoneInfo(tz))
    best = None
    for a in db.scalars(select(Appointment).where(Appointment.patient == patient_id, Appointment.purpose == 'Initial assessment',
                                                  Appointment.status.in_(['Scheduled', 'Booked']))):
        try:
            start = datetime.fromisoformat(f'{a.date}T{a.time}').replace(tzinfo=ZoneInfo(tz))
        except ValueError:
            continue
        if start < now_local:
            continue
        if best is None or start < best[0]:
            best = (start, a)
    return best[1] if best else None


def appointment_fingerprint(a: Appointment | None) -> str:
    if a is None:
        return 'none'
    return hashlib.sha256(json.dumps([a.id, a.date, a.time, a.therapist, a.room, a.status, a.purpose]).encode()).hexdigest()[:16]


@dataclass
class Draft:
    ok: bool
    blocking: list[str] = field(default_factory=list)
    patient: dict = field(default_factory=dict)
    recipient: dict = field(default_factory=dict)
    recipients_available: list[dict] = field(default_factory=list)
    permission: dict = field(default_factory=dict)
    template_key: str = ''
    template_name: str = ''
    template_language: str = ''
    template_version: str = ''
    message_type: str = ''
    params: list[str] = field(default_factory=list)
    preview_text: str = ''
    appointment_id: str | None = None
    snapshot: dict = field(default_factory=dict)
    config: dict = field(default_factory=dict)
    # Manual "Open in WhatsApp" hand-off: everything must be valid except that the Cloud API need not be configured.
    manual_ok: bool = False
    manual_blocking: list[str] = field(default_factory=list)

    def public(self) -> dict:
        return {k: v for k, v in self.__dict__.items()}


def build_message(db, patient: Patient, recipient_type: str = 'patient') -> Draft:
    """Assemble the exact message from persisted records, or say why it cannot be sent."""
    c = config()
    cfg = config_status()
    names = {u.id: u.name for u in db.scalars(select(User))}
    d = patient.data or {}
    settings = db.get(Settings, 1)
    sdata = (settings.data if settings else {}) or {}
    blocking: list[str] = []

    rec_all = recipients(patient, c['country_code'])
    rec = rec_all.get(recipient_type)
    available = []
    for r in rec_all.values():
        perm = current_permission(db, patient.id, r['type'], r['phone'])
        available.append({**r, 'permission': permission_dict(perm, names)['status']})
    if rec is None:
        blocking.append('No caregiver contact is recorded for this patient.' if recipient_type == 'caregiver' else 'Unknown recipient.')
        rec = {'type': recipient_type, 'name': '', 'relationship': '', 'phone': None, 'raw_phone': ''}
    if not rec['phone']:
        blocking.append(f"The {'caregiver' if recipient_type == 'caregiver' else 'patient'} mobile number is missing or not a valid mobile number.")
    perm = current_permission(db, patient.id, recipient_type, rec['phone'])
    pdict = permission_dict(perm, names)
    if pdict['status'] != 'granted':
        blocking.append({'not_recorded': 'WhatsApp messaging permission has not been recorded for this recipient.',
                         'declined': 'The recipient declined WhatsApp messages.',
                         'revoked': 'The recipient withdrew WhatsApp messaging permission.'}[pdict['status']])
    if not cfg['configured']:
        blocking.append(NOT_CONFIGURED_MSG)

    clinic_name = sdata.get('name', '')
    clinic_phone = sdata.get('phone', '')
    if not _usable(clinic_name):
        blocking.append('Clinic name is not configured (Settings).')
    if not _usable(clinic_phone):
        blocking.append('Clinic contact number is not configured (Settings).')
    patient_code = patient.patient_code or d.get('patient_id') or ''
    if not _usable(patient_code):
        blocking.append('Patient ID is missing.')

    reg_raw = d.get('registered_at') or d.get('consentRecordedAt')
    reg_local = None
    if reg_raw:
        try:
            reg_local = _local(datetime.fromisoformat(str(reg_raw)), c['timezone'])
        except ValueError:
            reg_local = None
    appt = confirmed_assessment(db, patient.id, c['timezone'])
    therapist = None
    room = None
    if appt:
        u = db.get(User, appt.therapist) if appt.therapist else None
        therapist = u.name if (u and u.active and _usable(u.name)) else None
        room = appt.room if (_usable(appt.room) and appt.room != 'Home visit') else None
        appt_dt = datetime.fromisoformat(f'{appt.date}T{appt.time}')
        key = 'assessment_full' if therapist and room else 'assessment_therapist' if therapist else 'assessment_room' if room else 'assessment_basic'
        values = {'patient_name': patient.name, 'clinic_name': clinic_name, 'patient_id': patient_code,
                  'appointment_date': fmt_date(appt_dt), 'appointment_time': fmt_time(appt_dt),
                  'assigned_therapist': therapist or '', 'assigned_room': room or '', 'clinic_phone': clinic_phone}
    else:
        key = 'registration'
        if reg_local is None:
            blocking.append('The registration time is not recorded for this patient.')
        values = {'patient_name': patient.name, 'clinic_name': clinic_name, 'patient_id': patient_code,
                  'registration_date': fmt_date(reg_local) if reg_local else '',
                  'registration_time': fmt_time(reg_local) if reg_local else '', 'clinic_phone': clinic_phone}

    tpl = TEMPLATES[key]
    params = [str(values[p]).strip() for p in tpl['params']]
    value_missing = any(not _usable(v) for v in params)
    if value_missing and not blocking:
        blocking.append('A required message value is missing.')     # never send empty placeholders
    manual_blocking = [b for b in blocking if b != NOT_CONFIGURED_MSG]
    if value_missing and 'A required message value is missing.' not in manual_blocking:
        manual_blocking.append('A required message value is missing.')
    snapshot = {'appointment': appt.id if appt else None, 'appointment_fingerprint': appointment_fingerprint(appt),
                'registered_at': str(reg_raw or ''), 'recipient_phone': rec['phone'], 'values': values}
    return Draft(
        ok=not blocking, blocking=blocking,
        patient={'id': patient.id, 'name': patient.name, 'patient_code': patient_code},
        recipient={k: rec[k] for k in ('type', 'name', 'relationship', 'phone')},
        recipients_available=[{k: r[k] for k in ('type', 'name', 'relationship', 'phone', 'permission')} for r in available],
        permission=pdict, template_key=key, template_name=template_name(key), template_language=c['language'],
        template_version=tpl['version'], message_type=tpl['message_type'], params=params,
        preview_text=render_preview(key, [v or '—' for v in params]), appointment_id=appt.id if appt else None,
        snapshot=snapshot, config=cfg, manual_ok=not manual_blocking, manual_blocking=manual_blocking)


def preview_fingerprint(draft: Draft) -> str:
    """Identifies the exact message a staff member reviewed (template, values, recipient)."""
    return hashlib.sha256('|'.join([draft.template_key] + draft.params + [str(draft.recipient.get('phone'))]).encode()).hexdigest()[:16]


def idempotency_key(patient_id: str, draft: Draft) -> str:
    raw = '|'.join([CLINIC_ID, patient_id, draft.template_key, draft.template_version, str(draft.recipient.get('phone')),
                    str(draft.snapshot.get('appointment')), draft.snapshot.get('appointment_fingerprint', ''),
                    draft.snapshot.get('registered_at', '')])
    return hashlib.sha256(raw.encode()).hexdigest()


def add_history(n: Notification, event: str, detail: str = '', at: datetime | None = None):
    h = list(n.history or [])
    h.append({'at': (at or datetime.now(timezone.utc)).isoformat(), 'event': event, 'detail': detail[:300]})
    n.history = h


# ------------------------------------------------------------------------------------ provider
@dataclass
class SendResult:
    kind: str                     # accepted | transient | permanent | ambiguous
    message_id: str = ''
    provider_status: str = ''
    error: str = ''


class CloudApiProvider:
    """WhatsApp Business Platform Cloud API: POST /{version}/{phone-number-id}/messages."""

    def __init__(self, cfg: dict | None = None):
        self.cfg = cfg or config()

    def send_template(self, to_e164: str, name: str, language: str, params: list[str]) -> SendResult:
        import httpx
        url = f"{self.cfg['graph_base']}/{self.cfg['api_version']}/{self.cfg['phone_number_id']}/messages"
        body = {'messaging_product': 'whatsapp', 'recipient_type': 'individual', 'to': to_e164, 'type': 'template',
                'template': {'name': name, 'language': {'code': language},
                             'components': [{'type': 'body', 'parameters': [{'type': 'text', 'text': p} for p in params]}]}}
        headers = {'Authorization': f"Bearer {self.cfg['access_token']}", 'Content-Type': 'application/json'}
        try:
            r = httpx.post(url, json=body, headers=headers, timeout=httpx.Timeout(15.0, connect=5.0))
        except (httpx.ConnectError, httpx.ConnectTimeout) as e:      # request never reached the provider
            return SendResult('transient', error=f'Connection failed: {type(e).__name__}')
        except (httpx.ReadTimeout, httpx.WriteTimeout, httpx.RemoteProtocolError, httpx.ReadError) as e:
            return SendResult('ambiguous', error=f'No response after sending ({type(e).__name__}); the provider may have accepted it.')
        except httpx.HTTPError as e:
            return SendResult('ambiguous', error=f'Transport error ({type(e).__name__}).')
        try:
            data = r.json()
        except ValueError:
            data = {}
        if r.status_code == 200 and data.get('messages'):
            m = data['messages'][0]
            return SendResult('accepted', message_id=m.get('id', ''), provider_status=m.get('message_status', 'accepted'))
        err = (data.get('error') or {}) if isinstance(data, dict) else {}
        detail = f"HTTP {r.status_code}" + (f" · {err.get('code')}" if err.get('code') else '') + (f" · {err.get('message')}" if err.get('message') else '')
        if r.status_code == 429 or r.status_code >= 500:
            return SendResult('transient', error=detail)
        return SendResult('permanent', error=detail)


# ---------------------------------------------------------------------------------- dispatcher
def _cancel(n: Notification, reason: str):
    n.status = 'Cancelled'
    n.cancel_reason = reason
    n.next_attempt_at = None
    n.status_updated_at = datetime.now(timezone.utc)
    add_history(n, 'Cancelled', reason)


def dispatch_one(db, n: Notification, provider) -> None:
    """Re-check facts, then submit. Caller commits."""
    patient = db.get(Patient, n.patient)
    if patient is None:
        return _cancel(n, 'Patient record no longer exists.')
    current = build_message(db, patient, n.recipient_type)
    if current.permission.get('status') != 'granted' or current.recipient.get('phone') != n.recipient_phone:
        return _cancel(n, 'Messaging permission is no longer granted for this recipient.')
    if n.appointment:
        a = db.get(Appointment, n.appointment)
        if a is None or appointment_fingerprint(a) != (n.snapshot or {}).get('appointment_fingerprint') or a.status not in ('Scheduled', 'Booked'):
            return _cancel(n, 'The assessment appointment changed or was cancelled before sending. Send a new confirmation.')
    elif current.appointment_id:
        return _cancel(n, 'An assessment was booked before sending. Send the updated details instead.')
    if not config_status()['configured']:
        n.status = 'Failed'
        n.failed_at = datetime.now(timezone.utc)
        n.last_error = 'WhatsApp is not configured on the server.'
        add_history(n, 'Failed', n.last_error)
        return
    n.attempts = (n.attempts or 0) + 1
    res: SendResult = provider.send_template(n.recipient_phone, n.template_name, n.template_language, list(n.params))
    now_ = datetime.now(timezone.utc)
    if res.kind == 'accepted':
        n.status = 'Submitted'
        n.provider_message_id = res.message_id
        n.provider_status = res.provider_status
        n.submitted_at = now_
        n.next_attempt_at = None
        n.last_error = ''
        add_history(n, 'Submitted', f'Provider accepted ({res.provider_status})')
    elif res.kind == 'transient' and n.attempts < MAX_ATTEMPTS:
        n.status = 'Queued'
        n.next_attempt_at = now_ + timedelta(seconds=BACKOFF_SECONDS[n.attempts - 1])
        n.last_error = res.error
        add_history(n, 'Retry scheduled', res.error)
    elif res.kind == 'ambiguous':
        n.status = 'Unknown'
        n.next_attempt_at = None
        n.last_error = res.error
        add_history(n, 'Delivery status unknown', res.error)
    else:
        n.status = 'Failed'
        n.failed_at = now_
        n.next_attempt_at = None
        n.last_error = res.error
        add_history(n, 'Failed', res.error)
    n.status_updated_at = now_


def process_due(session_factory, provider, limit: int = 20) -> int:
    """Claim and dispatch due notifications. Each one runs in its own transaction."""
    handled = 0
    with session_factory() as db:
        now_ = datetime.now(timezone.utc)
        due = [n.id for n in db.scalars(select(Notification).where(Notification.status == 'Queued').limit(200))
               if n.next_attempt_at is None or (n.next_attempt_at if n.next_attempt_at.tzinfo else n.next_attempt_at.replace(tzinfo=timezone.utc)) <= now_][:limit]
    for nid in due:
        with session_factory() as db:
            # Claim: only one worker may move Queued -> Sending.
            claimed = db.query(Notification).filter(Notification.id == nid, Notification.status == 'Queued').update(
                {'status': 'Sending'}, synchronize_session=False)
            db.commit()
            if not claimed:
                continue
            n = db.get(Notification, nid)
            try:
                dispatch_one(db, n, provider)
            except Exception as e:                      # never leave a row stuck in Sending
                log.exception('WhatsApp dispatch error for notification %s', nid)
                n.status = 'Unknown'
                n.last_error = f'Internal dispatch error: {type(e).__name__}'
                add_history(n, 'Delivery status unknown', n.last_error)
            db.commit()
            handled += 1
    return handled


class Dispatcher:
    """Background loop. Provider downtime never blocks registration."""

    def __init__(self, session_factory, provider_factory=CloudApiProvider, interval: float = 3.0):
        self.session_factory, self.provider_factory, self.interval = session_factory, provider_factory, interval
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        self._recover_stuck()
        self._thread = threading.Thread(target=self._run, name='whatsapp-dispatcher', daemon=True)
        self._thread.start()

    def _recover_stuck(self):
        # A crash mid-send leaves rows in Sending: the provider may have accepted them -> Unknown.
        with self.session_factory() as db:
            for n in db.scalars(select(Notification).where(Notification.status == 'Sending')):
                n.status = 'Unknown'
                n.last_error = 'Server restarted while sending; the provider may have accepted the message.'
                add_history(n, 'Delivery status unknown', n.last_error)
            db.commit()

    def _run(self):
        while not self._stop.is_set():
            try:
                if config_status()['configured']:
                    process_due(self.session_factory, self.provider_factory())
            except Exception:
                log.exception('WhatsApp dispatcher loop error')
            self._stop.wait(self.interval)

    def stop(self):
        self._stop.set()


# ------------------------------------------------------------------------------------ webhooks
def verify_signature(raw_body: bytes, header: str | None, app_secret: str) -> bool:
    if not app_secret or not header or not header.startswith('sha256='):
        return False
    expected = hmac.new(app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.split('=', 1)[1])


def _ts(value) -> datetime:
    try:
        return datetime.fromtimestamp(int(value), tz=timezone.utc)
    except (TypeError, ValueError):
        return datetime.now(timezone.utc)


def apply_status(db, st: dict) -> str:
    """Apply one status object. Returns 'duplicate' | 'unmatched' | 'applied'."""
    mid, status, ts = st.get('id'), (st.get('status') or '').lower(), str(st.get('timestamp', ''))
    key = f'status:{mid}:{status}:{ts}'
    if db.get(WhatsAppWebhookEvent, key):
        return 'duplicate'
    db.add(WhatsAppWebhookEvent(event_key=key, kind='status', provider_message_id=mid, payload=st))
    n = db.scalar(select(Notification).where(Notification.provider_message_id == mid)) if mid else None
    if n is None:
        return 'unmatched'
    at = _ts(ts)
    mapped = {'sent': 'Sent', 'delivered': 'Delivered', 'read': 'Read'}.get(status)
    if mapped:
        col = {'Sent': 'sent_at', 'Delivered': 'delivered_at', 'Read': 'read_at'}[mapped]
        if getattr(n, col) is None:
            setattr(n, col, at)                     # actual event time; missing steps are not fabricated
        if n.status in ('Unknown', 'Failed', 'Submitted', 'Queued', 'Sending') or RANK.get(mapped, 0) > RANK.get(n.status, 0):
            if not (n.status == 'Failed' and RANK.get(mapped, 0) <= RANK['Sent']):
                n.status = mapped
        add_history(n, f'Webhook: {status}', '', at)
    elif status == 'failed':
        errs = st.get('errors') or [{}]
        e = errs[0] or {}
        detail = ' · '.join(str(x) for x in [e.get('code'), e.get('title') or e.get('message'), (e.get('error_data') or {}).get('details')] if x)
        n.failed_at = n.failed_at or at
        n.last_error = detail or 'Provider reported failure.'
        if n.status not in ('Delivered', 'Read'):
            n.status = 'Failed'
        add_history(n, 'Webhook: failed', n.last_error, at)
    else:
        add_history(n, f'Webhook: {status}', 'Ignored status', at)
    n.status_updated_at = datetime.now(timezone.utc)
    return 'applied'


def apply_inbound(db, msg: dict) -> str:
    """A text reply such as STOP withdraws permission for that number and cancels pending sends."""
    mid = msg.get('id')
    key = f'inbound:{mid}'
    if not mid or db.get(WhatsAppWebhookEvent, key):
        return 'duplicate'
    db.add(WhatsAppWebhookEvent(event_key=key, kind='inbound', provider_message_id=mid,
                                payload={'from': msg.get('from'), 'type': msg.get('type'), 'timestamp': msg.get('timestamp')}))
    text = ((msg.get('text') or {}).get('body') or '').strip().lower()
    if text not in OPT_OUT_WORDS:
        return 'ignored'
    phone = '+' + re.sub(r'\D', '', str(msg.get('from', '')))
    granted = [p for p in db.scalars(select(MessagingPermission).where(MessagingPermission.phone == phone))]
    latest: dict = {}
    for p in sorted(granted, key=lambda r: r.recorded_at):
        latest[(p.patient, p.recipient_type)] = p
    for (pid, rtype), p in latest.items():
        if p.status == 'granted':
            # Dated at processing time so it always supersedes the grants that exist now;
            # the provider's own message time is kept in the note.
            db.add(MessagingPermission(patient=pid, recipient_type=rtype, recipient_name=p.recipient_name, relationship=p.relationship,
                                       phone=phone, status='revoked', source='Patient opt-out (STOP reply)',
                                       note=f'Inbound reply "{text}" at {_ts(msg.get("timestamp")).isoformat()}',
                                       recorded_by=None, recorded_at=datetime.now(timezone.utc)))
    for n in db.scalars(select(Notification).where(Notification.recipient_phone == phone, Notification.status == 'Queued')):
        _cancel(n, 'Recipient opted out (STOP reply).')
    return 'opt_out'


def process_webhook(db, payload: dict) -> dict:
    counts = {'applied': 0, 'duplicate': 0, 'unmatched': 0, 'opt_out': 0, 'ignored': 0}
    for entry in payload.get('entry') or []:
        for change in entry.get('changes') or []:
            value = change.get('value') or {}
            for st in sorted(value.get('statuses') or [], key=lambda s: int(s.get('timestamp') or 0)):
                counts[apply_status(db, st)] += 1
            for msg in value.get('messages') or []:
                result = apply_inbound(db, msg)
                counts[result] = counts.get(result, 0) + 1
    return counts
