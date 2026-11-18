"""
Progress & Outcomes export — one patient, one care episode, saved records only.
"""
import csv
import io

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ...core.security import identity
from ...models import Patient, Plan, RoleDefinition
from ...services import episode_summary, get_authorized_patient_ids
from ..deps import get_db

router = APIRouter(prefix="/outcomes", tags=["Progress & Outcomes"])

CLINICAL_VIEW_ROLES = {'super_admin', 'admin', 'clinical_lead', 'therapist'}   # same as state() clinical visibility


def _fmt(entry, unit):
    if not entry:
        return ''
    if entry['status'] != 'Recorded':
        return entry['status'] + (f" ({entry['reason']})" if entry.get('reason') else '')
    v = entry['value']
    v = int(v) if v is not None and float(v).is_integer() else v
    return f"{v} {unit}".strip()


@router.get("/export.csv")
def export_episode(patient: str, plan: str, request: Request, db: Session = Depends(get_db)):
    user, _ = identity(db, request)
    role_def = db.get(RoleDefinition, user.role)
    can_export = bool(role_def and role_def.permissions and role_def.permissions.get('progress_outcomes', {}).get('export') and role_def.permissions.get('progress_outcomes', {}).get('view'))
    if not can_export and user.role not in CLINICAL_VIEW_ROLES:
        raise HTTPException(403, "Your role cannot export clinical outcomes.")
    scope = get_authorized_patient_ids(db, user)
    if scope is not None and patient not in scope:
        raise HTTPException(403, "You are not authorised for this patient.")
    pl = db.get(Plan, plan)
    pt = db.get(Patient, patient)
    if pl is None or pt is None or pl.patient != pt.id:
        raise HTTPException(404, "Care episode not found for this patient.")

    sm = episode_summary(db, pl)
    dates = [h['recorded_on'] for m in sm['measures'] for h in m['history'] if h.get('recorded_on')]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(['Progress & Outcomes export'])
    w.writerow(['Patient', pt.name, 'Patient ID', (pt.data or {}).get('patient_code') or pt.id])
    w.writerow(['Care episode', pl.plan_code or pl.id, 'Diagnosis (as recorded)', pl.diagnosis or 'Not recorded'])
    w.writerow(['Reporting period', (min(dates) + ' to ' + max(dates)) if dates else 'No observations recorded'])
    att = sm['attendance']
    w.writerow(['Sessions completed', att['completed'], 'Planned sessions', att['planned'] if att['planned'] else 'Not recorded'])
    w.writerow(['Exported by', user.name])
    w.writerow([])
    w.writerow(['Measure', 'Status', 'Unit', 'Method', 'Baseline', 'Baseline date', 'Baseline source',
                'Latest', 'Latest date', 'Change', 'Note'])
    for m in sm['measures']:
        note = {'not_recorded': 'Not recorded', 'baseline_only': 'Baseline only', 'compared': ''}[m['state']]
        if m['status'] == 'Retired':
            note = (note + '; ' if note else '') + f"Retired: {m['retired_reason']}"
        b, l = m['baseline'], m['latest']
        w.writerow([m['label'] + f" (v{m['version']})", m['status'], m['unit'], m['method'] or '',
                    _fmt(b, m['unit']), b['recorded_on'] if b else '',
                    (b['source_type'] + (' ' + (b['review_code'] or '') if b.get('review_code') else '')) if b else '',
                    _fmt(l, m['unit']), l['recorded_on'] if l else '',
                    '' if m['change'] is None else m['change'], note])
    w.writerow([])
    w.writerow(['Observation history (current and amended entries)'])
    w.writerow(['Measure', 'Date', 'Result', 'Source', 'Review status', 'Recorded by', 'Amended', 'Notes'])
    for m in sm['measures']:
        for h in m['history']:
            w.writerow([m['label'], h['recorded_on'], _fmt(h, m['unit']),
                        h['source_type'] + (' ' + h['review_code'] if h.get('review_code') else ''),
                        h.get('review_status') or ('Signed assessment' if h['source_type'] == 'assessment' else ''),
                        h.get('recorded_by_name', ''),
                        ('Superseded' + (f" — {h['amendment_reason']}" if h.get('amendment_reason') else '')) if h.get('superseded_by') else '',
                        h.get('notes', '')])
    w.writerow([])
    w.writerow(['Goals (as written in the care plan)'])
    w.writerow(['Goal', 'Status', 'Last reviewed', 'Reviewed by'])
    for g in sm['goals']:
        w.writerow([g['goal'], g['status'] if g['reviewed'] else 'Not yet reviewed',
                    g['last_review_date'] or '', g['last_reviewed_by'] or ''])
    lr = sm['last_review']
    w.writerow([])
    w.writerow(['Last review', (lr['code'] + ' ' + (lr['date'] or '') + ' by ' + (lr['by'] or '') + f" ({lr['status']})") if lr else 'None'])

    name = f"outcomes_{(pl.plan_code or pl.id)}.csv".replace(' ', '_')
    return Response(content=buf.getvalue(), media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="{name}"', 'Cache-Control': 'no-store'})
