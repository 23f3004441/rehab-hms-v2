"""
WhatsApp confirmations: message preview (staff) and provider webhooks (Meta).
Secrets are read from server environment variables only and never returned or logged.
"""
import hmac
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from ... import messaging as WA
from ...core.security import identity
from ...models import Patient, RoleDefinition
from ...services import get_authorized_patient_ids
from ..deps import get_db

router = APIRouter(tags=["WhatsApp"])
log = logging.getLogger("hospai.whatsapp")


def _can_send(db, user) -> bool:
    if user.role in WA.SENDABLE_ROLES:
        return True
    rd = db.get(RoleDefinition, user.role)
    perms = (rd.permissions or {}) if rd else {}
    return bool((perms.get('patient_management') or {}).get('edit'))


@router.get("/notifications/preview")
def preview(patient: str, request: Request, recipient: str = 'patient', db: Session = Depends(get_db)):
    """Exact message that Send would queue now, or the reasons it cannot be sent."""
    user, _ = identity(db, request)
    if not _can_send(db, user):
        raise HTTPException(403, "Your role cannot send patient messages.")
    scope = get_authorized_patient_ids(db, user)
    if scope is not None and patient not in scope:
        raise HTTPException(403, "You are not authorised for this patient.")
    if recipient not in ('patient', 'caregiver'):
        raise HTTPException(422, "Unknown recipient.")
    p = db.get(Patient, patient)
    if p is None:
        raise HTTPException(404, "Patient not found.")
    draft = WA.build_message(db, p, recipient)
    out = draft.public()
    out.pop('snapshot', None)
    out['preview_fingerprint'] = WA.preview_fingerprint(draft)
    return out


@router.get("/whatsapp/webhook")
def verify_webhook(request: Request):
    """Meta subscription handshake: echo hub.challenge when the verify token matches."""
    q = request.query_params
    token = WA.config()['verify_token']
    if not token:
        raise HTTPException(503, "Webhook verify token is not configured.")
    if q.get('hub.mode') == 'subscribe' and hmac.compare_digest(q.get('hub.verify_token', ''), token):
        return PlainTextResponse(q.get('hub.challenge', ''))
    raise HTTPException(403, "Verification failed.")


@router.post("/whatsapp/webhook")
async def receive_webhook(request: Request):
    """Authenticated status / inbound events. Duplicates and out-of-order events are handled."""
    secret = WA.config()['app_secret']
    if not secret:
        raise HTTPException(503, "Webhook app secret is not configured.")
    raw = await request.body()
    if not WA.verify_signature(raw, request.headers.get('X-Hub-Signature-256'), secret):
        raise HTTPException(401, "Invalid signature.")
    try:
        payload = json.loads(raw.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        raise HTTPException(400, "Invalid JSON.")
    session_factory = request.app.state.sessions
    with session_factory() as db:
        counts = WA.process_webhook(db, payload)
        db.commit()
    log.info("WhatsApp webhook processed: %s", counts)   # counts only; never message content or secrets
    return {"ok": True, **counts}
