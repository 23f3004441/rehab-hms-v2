"""Atomic clinical and financial commands; browser state is never trusted."""
from datetime import datetime, date, timedelta, time as dt_time
import hashlib, json, logging, uuid, re
from zoneinfo import ZoneInfo
from sqlalchemy import select, text, func, or_, delete, update
from fastapi import HTTPException
from .models import *
from .security import hasher, verify, revoke_user_sessions
from .hrms_services import (
    HRMS_ACTIONS,
    apply_hrms_action,
    hrms_state_payload,
    sync_users_to_hrms_employees,
)
from .diagnostics_services import (
    DIAGNOSTIC_ACTIONS,
    apply_diagnostic_action,
    diagnostic_state_payload,
)

log = logging.getLogger("hospai.services")

from .core.timezones import today_str as today, now_tz as now
from .reference_data import normalize_care_setting
from .workflow import (
    WorkflowStage,
    get_or_create_active_episode,
    update_episode_stage,
)

def require(ok: bool, message: str, status: int = 409):
    if not ok:
        raise HTTPException(status, message)

def rows(db, cls):
    return list(db.scalars(select(cls)))

def lock_writes(db):
    if db.bind.dialect.name == 'postgresql':
        db.execute(text('SELECT pg_advisory_xact_lock(740021)'))

def charge(db, patient: str, amount: int, description: str, source: str, actor: User, day: str | None = None):
    if amount:
        db.add(Charge(patient=patient, amount=amount, description=description, source=source, author=actor.id, date=day or today()))

def get_patient(db, value: str) -> Patient:
    p = db.get(Patient, value)
    require(p is not None, 'Patient not found.', 404)
    return p

def get_nurse_wards(db, actor: User) -> set[str]:
    curr = today()
    stmt = select(WardAssignment.ward).where(
        WardAssignment.staff == actor.id,
        WardAssignment.start_date <= curr,
        or_(WardAssignment.end_date == None, WardAssignment.end_date >= curr)
    )
    return set(db.scalars(stmt))


DEFAULT_ROLES = [
    {
        'id': 'super_admin',
        'name': 'Super Admin',
        'description': 'Full administrative access to all HMS modules, submodules, and authorized system operations.',
        'patient_scope': 'all',
        'is_system': True,
        'permissions': {
            'patient_management': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'clinical_assessment': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'care_planning': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'scheduling': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'therapy_sessions': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'progress_outcomes': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'nursing_ward_care': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'billing_payments': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'reports': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'staff_security': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'hrms': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'pharmacy': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'lab_diagnostics': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
        }
    },
    {
        'id': 'admin',
        'name': 'Admin',
        'description': 'Hospital operations, patient management, scheduling, admissions, administrative billing, HRMS and reports',
        'patient_scope': 'all',
        'is_system': True,
        'permissions': {
            'patient_management': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'clinical_assessment': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'care_planning': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'scheduling': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'therapy_sessions': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'progress_outcomes': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'nursing_ward_care': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'billing_payments': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'reports': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'staff_security': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'hrms': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'pharmacy': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'lab_diagnostics': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
        }
    },
    {
        'id': 'reception',
        'name': 'Receptionist',
        'description': 'Patient registration, demographics, appointments and admission administration',
        'patient_scope': 'all',
        'is_system': True,
        'permissions': {
            'patient_management': {'view': True, 'create': True, 'edit': True, 'delete': False, 'sign': False, 'export': True},
            'clinical_assessment': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'care_planning': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'scheduling': {'view': True, 'create': True, 'edit': True, 'delete': False, 'sign': False, 'export': True},
            'therapy_sessions': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'progress_outcomes': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'nursing_ward_care': {'view': True, 'create': True, 'edit': True, 'delete': False, 'sign': False, 'export': False},
            'billing_payments': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'reports': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'staff_security': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'hrms': {'view': True, 'create': True, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'lab_diagnostics': {'view': True, 'create': True, 'edit': True, 'delete': False, 'sign': False, 'export': True},
        }
    },
    {
        'id': 'therapist',
        'name': 'Physiotherapist',
        'description': 'Deliver therapy, initial evaluations, care plan drafts and sign clinical notes for assigned patients',
        'patient_scope': 'assigned',
        'is_system': True,
        'permissions': {
            'patient_management': {'view': True, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'clinical_assessment': {'view': True, 'create': True, 'edit': True, 'delete': False, 'sign': True, 'export': False},
            'care_planning': {'view': True, 'create': True, 'edit': True, 'delete': False, 'sign': False, 'export': False},
            'scheduling': {'view': True, 'create': True, 'edit': True, 'delete': False, 'sign': False, 'export': False},
            'therapy_sessions': {'view': True, 'create': True, 'edit': True, 'delete': False, 'sign': True, 'export': False},
            'progress_outcomes': {'view': True, 'create': True, 'edit': True, 'delete': False, 'sign': False, 'export': False},
            'nursing_ward_care': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'billing_payments': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'reports': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'staff_security': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'hrms': {'view': True, 'create': True, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'lab_diagnostics': {'view': True, 'create': True, 'edit': False, 'delete': False, 'sign': True, 'export': True},
        }
    },
    {
        'id': 'clinical_lead',
        'name': 'Clinical Lead',
        'description': 'Clinical team leadership, care plan approvals, therapist assignments and discharge authorizations',
        'patient_scope': 'all',
        'is_system': True,
        'permissions': {
            'patient_management': {'view': True, 'create': False, 'edit': True, 'delete': False, 'sign': False, 'export': True},
            'clinical_assessment': {'view': True, 'create': True, 'edit': True, 'delete': False, 'sign': True, 'export': True},
            'care_planning': {'view': True, 'create': True, 'edit': True, 'delete': False, 'sign': True, 'export': True},
            'scheduling': {'view': True, 'create': True, 'edit': True, 'delete': False, 'sign': False, 'export': True},
            'therapy_sessions': {'view': True, 'create': True, 'edit': True, 'delete': False, 'sign': True, 'export': True},
            'progress_outcomes': {'view': True, 'create': True, 'edit': True, 'delete': False, 'sign': True, 'export': True},
            'nursing_ward_care': {'view': True, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': True},
            'billing_payments': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'reports': {'view': True, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': True},
            'staff_security': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'hrms': {'view': True, 'create': True, 'edit': True, 'delete': False, 'sign': True, 'export': False},
            'pharmacy': {'view': True, 'create': True, 'edit': False, 'delete': False, 'sign': False, 'export': True},
            'lab_diagnostics': {'view': True, 'create': True, 'edit': True, 'delete': False, 'sign': True, 'export': True},
        }
    },
    {
        'id': 'nurse',
        'name': 'Staff Nurse',
        'description': 'Inpatient ward observations, recording vitals, shift tasks and nursing handovers',
        'patient_scope': 'ward',
        'is_system': True,
        'permissions': {
            'patient_management': {'view': True, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'clinical_assessment': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'care_planning': {'view': True, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'scheduling': {'view': True, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'therapy_sessions': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'progress_outcomes': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'nursing_ward_care': {'view': True, 'create': True, 'edit': True, 'delete': False, 'sign': True, 'export': True},
            'billing_payments': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'reports': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'staff_security': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'hrms': {'view': True, 'create': True, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'lab_diagnostics': {'view': True, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
        }
    },
    {
        'id': 'accounts',
        'name': 'Accounts',
        'description': 'Billing receipts, patient payments ledger, refunds, day close and payroll processing',
        'patient_scope': 'all',
        'is_system': True,
        'permissions': {
            'patient_management': {'view': True, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': True},
            'clinical_assessment': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'care_planning': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'scheduling': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'therapy_sessions': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'progress_outcomes': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'nursing_ward_care': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'billing_payments': {'view': True, 'create': True, 'edit': True, 'delete': False, 'sign': True, 'export': True},
            'reports': {'view': True, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': True},
            'staff_security': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'hrms': {'view': True, 'create': False, 'edit': False, 'delete': False, 'sign': True, 'export': True},
            'lab_diagnostics': {'view': True, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': True},
        }
    },
    {
        'id': 'hrms_manager',
        'name': 'HR Manager',
        'description': 'Employee records, attendance corrections, leave approvals, shifts, performance and training',
        'patient_scope': 'all',
        'is_system': True,
        'permissions': {
            'patient_management': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'clinical_assessment': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'care_planning': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'scheduling': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'therapy_sessions': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'progress_outcomes': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'nursing_ward_care': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'billing_payments': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'reports': {'view': True, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': True},
            'staff_security': {'view': True, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'hrms': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'pharmacy': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'lab_diagnostics': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
        }
    },
    {
        'id': 'pharmacist',
        'name': 'Pharmacist',
        'description': 'Medicine inventory, dispensing prescriptions, point-of-sale billing and supplier purchasing',
        'patient_scope': 'all',
        'is_system': True,
        'permissions': {
            'patient_management': {'view': True, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'clinical_assessment': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'care_planning': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'scheduling': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'therapy_sessions': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'progress_outcomes': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'nursing_ward_care': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'billing_payments': {'view': True, 'create': True, 'edit': False, 'delete': False, 'sign': False, 'export': True},
            'reports': {'view': True, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': True},
            'staff_security': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'hrms': {'view': True, 'create': True, 'edit': False, 'delete': False, 'sign': False, 'export': False},
            'pharmacy': {'view': True, 'create': True, 'edit': True, 'delete': True, 'sign': True, 'export': True},
            'lab_diagnostics': {'view': False, 'create': False, 'edit': False, 'delete': False, 'sign': False, 'export': False},
        }
    }
]

def ensure_default_roles(db):
    try:
        existing_roles = {r.id: r for r in db.scalars(select(RoleDefinition))}
        for r in DEFAULT_ROLES:
            if r['id'] not in existing_roles:
                db.add(RoleDefinition(
                    id=r['id'],
                    name=r['name'],
                    description=r['description'],
                    patient_scope=r['patient_scope'],
                    permissions=r['permissions'],
                    is_system=r['is_system']
                ))
            else:
                obj = existing_roles[r['id']]
                perms = dict(obj.permissions or {})
                changed = False
                r_perms = r.get('permissions')
                if isinstance(r_perms, dict):
                    for mod_k, mod_v in r_perms.items():
                        if mod_k not in perms:
                            perms[mod_k] = dict(mod_v) if isinstance(mod_v, dict) else mod_v
                            changed = True
                        elif isinstance(mod_v, dict) and isinstance(perms[mod_k], dict):
                            for act_k, act_v in mod_v.items():
                                if act_k not in perms[mod_k]:
                                    perms[mod_k][act_k] = act_v
                                    changed = True
                if changed:
                    obj.permissions = perms
        db.flush()
    except Exception:
        pass

def revoke_role_sessions(db, role_id: str):
    user_ids = list(db.scalars(select(User.id).where(User.role == role_id)))
    for uid in user_ids:
        revoke_user_sessions(db, uid)

def get_authorized_patient_ids(db, actor: User) -> set[str] | None:
    """Returns None for centre-wide patient visibility, or a set of patient IDs for scoped staff."""
    role_def = db.get(RoleDefinition, actor.role)
    scope = role_def.patient_scope if role_def else None

    if scope == 'all' or actor.role in {'super_admin', 'admin', 'reception', 'clinical_lead', 'accounts', 'hrms_manager'}:
        return None
    curr = today()
    if scope == 'assigned' or actor.role == 'therapist':
        assigned = set(db.scalars(
            select(PatientAssignment.patient).where(
                PatientAssignment.staff == actor.id,
                PatientAssignment.start_date <= curr,
                or_(PatientAssignment.end_date == None, PatientAssignment.end_date >= curr)
            )
        ))
        appts = set(db.scalars(
            select(Appointment.patient).where(Appointment.therapist == actor.id)
        ))
        return assigned | appts
    if scope == 'ward' or actor.role == 'nurse':
        wards = get_nurse_wards(db, actor)
        if not wards:
            return set()
        active_admissions = db.scalars(
            select(Admission).where(Admission.status == 'Active')
        )
        patient_ids = set()
        for adm in active_admissions:
            bed = db.get(Bed, adm.bed)
            if bed and bed.room in wards:
                patient_ids.add(adm.patient)
        return patient_ids
    return set()

# ===========================================================================
# PROGRESS & OUTCOMES — configurable episode measures (see outcome_measures.py)
# A care episode is a care plan. Every rule below keeps records inside one
# patient + one episode and never derives values that were not recorded.
# ===========================================================================
from . import outcome_measures as OM

OUTCOME_ACTIONS = {'measureTrack', 'measureUpdate', 'measureRetire', 'measureReorder',
                   'measureSuggestionDismiss', 'outcomeReview', 'outcomeReviewUpdate'}


def _episode(db, pid, plan_id):
    plan = db.get(Plan, plan_id)
    require(plan is not None and plan.patient == pid, 'Care episode not found for this patient.', 404)
    return plan


def _tracked(db, pid, tm_id):
    tm = db.get(EpisodeMeasure, tm_id)
    require(tm is not None and tm.patient == pid, 'Tracked measure not found for this patient.', 404)
    return tm


MAX_SUMMARY_MEASURES = 3   # summary cards per episode; all other measures stay in Outcome measures


def _primary_count(db, plan_id) -> int:
    return db.scalar(select(func.count(EpisodeMeasure.id)).where(
        EpisodeMeasure.plan == plan_id, EpisodeMeasure.status == 'Active', EpisodeMeasure.is_primary.is_(True))) or 0


def _is_signed_assessment(ast) -> bool:
    return ast.status == 'Signed' or (ast.data or {}).get('status') == 'Signed'


def _assessment_value(defn: dict, ad: dict):
    """Value from a signed assessment, only where the mapping is unambiguous."""
    if defn['id'] == 'nprs':
        raw = ad.get('pain')
    else:
        tool = str(ad.get('outcome_tool') or '').lower()
        names = {defn['short'].lower(), defn['name'].lower(), defn['id'].lower()}
        if not tool or not any(n in tool for n in names):
            return None
        version = str(ad.get('outcome_version') or '').lower().lstrip('v')
        if version and not version.startswith(defn['version'].lower()):
            return None
        raw = str(ad.get('outcome_score') or '').strip()
        if '/' in raw:
            score, _, out_of = raw.partition('/')
            try:
                if float(out_of) != float(defn['max']):
                    return None
            except ValueError:
                return None
            raw = score
    if raw in (None, ''):
        return None
    try:
        return OM.validate_value(defn, raw)
    except ValueError:
        return None


def _review_is_draft(review) -> bool:
    return (review.data or {}).get('review_status') == 'Draft'


def _pin_baseline(db, tm):
    """Pin the first counting recorded observation as baseline so later back-dated
    entries never silently move it. Clinicians can change it via measureUpdate."""
    if tm.baseline_observation:
        cur = db.get(MeasureObservation, tm.baseline_observation)
        if cur is not None and not cur.superseded_by and cur.status == 'Recorded':
            return
        tm.baseline_observation = None
    for o in db.scalars(select(MeasureObservation).where(MeasureObservation.episode_measure == tm.id)
                        .order_by(MeasureObservation.recorded_on, MeasureObservation.created_at)):
        if o.superseded_by or o.status != 'Recorded' or o.value is None:
            continue
        if o.review:
            rv = db.get(Review, o.review)
            if rv is not None and _review_is_draft(rv):
                continue
        tm.baseline_observation = o.id
        return


def _validate_review_payload(db, pid, plan, x):
    require(x.review_date <= date.fromisoformat(today()), 'Review date cannot be in the future.', 422)
    signed = x.review_status == 'Signed'
    require(not signed or x.attest, 'Confirm the attestation to sign this review.', 422)
    require(bool(x.observations or x.goal_reviews or (x.notes or '').strip()),
            'Record at least one measure, goal review or note.', 422)
    rows_out, seen = [], set()
    for ob in x.observations:
        require(ob.tracked_measure not in seen, 'Each measure can be recorded once per review.', 422)
        seen.add(ob.tracked_measure)
        tm = _tracked(db, pid, ob.tracked_measure)
        require(tm.plan == plan.id, 'That measure belongs to a different care episode.', 409)
        require(tm.status == 'Active', f'{OM.measure_label(tm)} is retired; it cannot take new results.', 409)
        defn = OM.definition(tm.measure_id)
        if defn is None or defn['version'] != tm.measure_version or defn['unit'] != tm.unit:
            raise HTTPException(409, f'{OM.measure_label(tm)}: definition/version mismatch.')
        value = None
        if ob.status == 'Recorded':
            if ob.value is None:
                raise HTTPException(422, f"{defn['short']}: enter a value, or choose why it was not assessed.")
            try:
                value = OM.validate_value(defn, ob.value)
            except ValueError as e:
                raise HTTPException(422, str(e))
        else:
            if ob.status in OM.STATUSES_NEEDING_REASON and not (ob.reason or '').strip():
                raise HTTPException(422, f"{defn['short']}: give a reason for \"{ob.status}\".")
        rows_out.append((tm, ob, value))
    plan_goals = OM.parse_goals(plan)
    for g in x.goal_reviews:
        require(g.goal in plan_goals, f'Goal "{g.goal[:60]}" is not in this care plan.', 422)
    return rows_out


def _apply_plan_effects(plan, x):
    """Same plan side-effects as the existing review action, applied only when signed."""
    if x.decision == 'Ready for discharge':
        plan.status = 'Completed'
    elif x.decision == 'Continue':
        plan.status = 'Active'
    pd = dict(plan.data or {})
    if x.next_review:
        pd['next_review'] = x.next_review.isoformat()
    if x.goal_reviews:
        gs = dict(pd.get('goals_status') or {})
        for g in x.goal_reviews:
            gs[g.goal] = g.status
        pd['goals_status'] = gs
    plan.data = pd


def _new_observation(tm, pid, plan, review, ob, value, actor, review_date):
    return MeasureObservation(
        patient=pid, plan=plan.id, episode_measure=tm.id, measure_id=tm.measure_id,
        measure_version=tm.measure_version, unit=tm.unit, value=value, status=ob.status,
        reason=(ob.reason or '').strip() if ob.status != 'Recorded' else '',
        recorded_on=review_date, recorded_by=actor.id, source_type='review',
        source_id=review.id, review=review.id, notes=(ob.notes or '').strip())


def apply_outcome_action(db, action, x, data, actor):
    pid = x.patient

    if action == 'measureTrack':
        plan = _episode(db, pid, x.plan)
        defn = OM.definition(x.measure_id)
        if defn is None:
            raise HTTPException(422, 'This measure is not in the supported catalogue.')
        cfg = {}
        for field, rule_key, options, label in (('body_region', 'region', OM.REGIONS, 'Body region'),
                                                 ('side', 'side', OM.SIDES, 'Side')):
            val = (getattr(x, field) or '').strip()
            rule = defn[rule_key]
            if rule == 'none':
                val = ''
            require(not (rule == 'required' and not val), f"{defn['short']}: {label} is required.", 422)
            require(not val or val in options, f"{defn['short']}: unsupported {label.lower()} \"{val}\".", 422)
            cfg[field] = val
        movement = (x.movement or '').strip() if defn['movement'] != 'none' else ''
        require(not (defn['movement'] == 'required' and not movement),
                f"{defn['short']}: {defn.get('movement_label', 'Movement').lower()} is required.", 422)
        method = (x.method or '').strip() if defn['method'] != 'none' else ''
        require(not (defn['method'] == 'required' and not method), f"{defn['short']}: measurement method is required.", 422)
        require(not method or method in defn['methods'], f"{defn['short']}: unsupported method \"{method}\".", 422)
        dup = db.scalar(select(EpisodeMeasure.id).where(
            EpisodeMeasure.plan == plan.id, EpisodeMeasure.status == 'Active',
            EpisodeMeasure.measure_id == x.measure_id, EpisodeMeasure.measure_version == defn['version'],
            EpisodeMeasure.body_region == cfg['body_region'], EpisodeMeasure.side == cfg['side'],
            EpisodeMeasure.movement == movement, EpisodeMeasure.method == method))
        require(dup is None, 'This measure is already tracked with the same region, side, movement and method.', 409)
        target = None
        if x.target_value is not None:
            try:
                target = OM.validate_value(defn, x.target_value)
            except ValueError as e:
                require(False, 'Target — ' + str(e), 422)
        if x.is_primary:
            require(_primary_count(db, plan.id) < MAX_SUMMARY_MEASURES,
                    f'Up to {MAX_SUMMARY_MEASURES} summary measures per episode. Remove one from the summary first.', 409)
        last = db.scalar(select(func.max(EpisodeMeasure.sort_order)).where(EpisodeMeasure.plan == plan.id))
        tm = EpisodeMeasure(
            patient=pid, plan=plan.id, measure_id=x.measure_id, measure_version=defn['version'],
            unit=defn['unit'], body_region=cfg['body_region'], side=cfg['side'], movement=movement,
            method=method, is_primary=bool(x.is_primary), sort_order=(last or 0) + 1,
            target_value=target, target_note=(x.target_note or '').strip(), status='Active',
            confirmed_by=actor.id)
        db.add(tm)
        db.flush()
        if x.baseline_assessment:
            ast = db.get(Assessment, x.baseline_assessment)
            require(ast is not None and ast.patient == pid, 'Assessment not found for this patient.', 404)
            require(_is_signed_assessment(ast), 'Only a signed assessment can provide a baseline.', 409)
            linked = (plan.data or {}).get('assessment_id')
            require(not linked or linked == ast.id,
                    'This care episode is linked to a different assessment.', 409)
            ad = ast.data or {}
            value = _assessment_value(defn, ad)
            if value is None:
                raise HTTPException(409, f"The selected assessment has no {defn['short']} value that maps unambiguously to this measure.")
            recorded_on = str(ad.get('assessment_date') or ad.get('date') or ast.created_at.date().isoformat())[:10]
            code = ast.assessment_code or ad.get('assessment_code') or ast.id[:8]
            obs = MeasureObservation(
                patient=pid, plan=plan.id, episode_measure=tm.id, measure_id=tm.measure_id,
                measure_version=tm.measure_version, unit=tm.unit, value=value, status='Recorded',
                recorded_on=recorded_on, recorded_by=ast.author, source_type='assessment', source_id=ast.id,
                notes=f'Baseline from signed assessment {code}; selected by {actor.name}.')
            db.add(obs)
            db.flush()
            tm.baseline_observation = obs.id
        return tm

    if action == 'measureUpdate':
        tm = _tracked(db, pid, x.tracked_measure)
        require(tm.status == 'Active', 'Retired measures cannot be changed.', 409)
        defn = OM.definition(tm.measure_id)
        if defn is None:
            raise HTTPException(404, 'Measure definition not found in catalogue.')
        if x.is_primary is not None:
            if x.is_primary and not tm.is_primary:
                require(_primary_count(db, tm.plan) < MAX_SUMMARY_MEASURES,
                        f'Up to {MAX_SUMMARY_MEASURES} summary measures per episode. Remove one from the summary first.', 409)
            tm.is_primary = bool(x.is_primary)
        if x.clear_target:
            tm.target_value = None
        elif x.target_value is not None:
            try:
                tm.target_value = OM.validate_value(defn, x.target_value)
            except ValueError as e:
                require(False, 'Target — ' + str(e), 422)
        if x.target_note is not None:
            tm.target_note = x.target_note.strip()
        if x.baseline_observation:
            o = db.get(MeasureObservation, x.baseline_observation)
            require(o is not None and o.episode_measure == tm.id, 'That observation is not part of this measure.', 404)
            require(o.status == 'Recorded' and o.value is not None and not o.superseded_by,
                    'Only a current recorded value can be the baseline.', 409)
            if o.review:
                rv = db.get(Review, o.review)
                require(rv is None or not _review_is_draft(rv), 'A value from a draft review cannot be the baseline.', 409)
            tm.baseline_observation = o.id
        return tm

    if action == 'measureRetire':
        tm = _tracked(db, pid, x.tracked_measure)
        require(tm.status == 'Active', 'This measure is already retired.', 409)
        tm.status = 'Retired'
        tm.retired_by = actor.id
        tm.retired_at = now()
        tm.retired_reason = x.reason.strip()
        tm.is_primary = False
        return tm

    if action == 'measureReorder':
        plan = _episode(db, pid, x.plan)
        active = list(db.scalars(select(EpisodeMeasure).where(EpisodeMeasure.plan == plan.id,
                                                              EpisodeMeasure.status == 'Active')))
        require(sorted(x.order) == sorted(t.id for t in active) and len(set(x.order)) == len(x.order),
                'The order must list every active measure of this episode exactly once.', 422)
        by_id = {t.id: t for t in active}
        for i, tid in enumerate(x.order, start=1):
            by_id[tid].sort_order = i
        return plan

    if action == 'measureSuggestionDismiss':
        plan = _episode(db, pid, x.plan)
        require(OM.definition(x.measure_id) is not None, 'Unknown measure.', 422)
        pd = dict(plan.data or {})
        dismissed = list(pd.get('dismissed_measure_suggestions') or [])
        if x.measure_id not in dismissed:
            dismissed.append(x.measure_id)
        pd['dismissed_measure_suggestions'] = dismissed
        plan.data = pd
        return plan

    if action == 'outcomeReview':
        plan = _episode(db, pid, x.plan)
        rows_in = _validate_review_payload(db, pid, plan, x)
        signed = x.review_status == 'Signed'
        rv_count = db.scalar(select(func.count(Review.id))) or 0
        rv_code = f"RV-{rv_count + 1:04d}"
        review_date = x.review_date.isoformat()
        review = Review(
            patient=pid, author=actor.id, plan=plan.id, review_code=rv_code, decision=x.decision,
            data={
                'kind': 'outcome_review', 'review_code': rv_code, 'review_status': x.review_status,
                'date': review_date, 'review_date': review_date, 'reviewer': actor.name, 'reviewer_id': actor.id,
                'notes': (x.notes or '').strip(), 'decision': x.decision,
                'next_review': x.next_review.isoformat() if x.next_review else None,
                'goal_reviews': [g.model_dump() for g in x.goal_reviews],
                'signed_by': actor.name if signed else None,
                'signed_at': now().isoformat() if signed else None,
                'amendments': [],
            })
        db.add(review)
        db.flush()
        for tm, ob, value in rows_in:
            db.add(_new_observation(tm, pid, plan, review, ob, value, actor, review_date))
        db.flush()
        if signed:
            _apply_plan_effects(plan, x)
            for tm, _, _ in rows_in:
                _pin_baseline(db, tm)
        return review

    if action == 'outcomeReviewUpdate':
        plan = _episode(db, pid, x.plan)
        review = db.get(Review, x.review)
        require(review is not None and review.patient == pid and review.plan == plan.id
                and (review.data or {}).get('kind') == 'outcome_review', 'Review not found in this care episode.', 404)
        require(review.author == actor.id, 'Only the clinician who recorded this review can change it.', 403)
        rd = dict(review.data or {})
        was_signed = rd.get('review_status') == 'Signed'
        if was_signed:
            require(x.review_status == 'Signed', 'A signed review cannot return to draft.', 409)
            require(bool((x.amendment_reason or '').strip()), 'Give a reason for amending a signed review.', 422)
            require(x.review_date.isoformat() == rd.get('review_date'), 'The date of a signed review cannot change.', 409)
        rows_in = _validate_review_payload(db, pid, plan, x)
        review_date = x.review_date.isoformat()
        current = {o.episode_measure: o for o in db.scalars(select(MeasureObservation).where(
            MeasureObservation.review == review.id, MeasureObservation.superseded_by.is_(None)))}
        reason = (x.amendment_reason or '').strip() or ('Draft edited' if not was_signed else '')
        touched = []
        for tm, ob, value in rows_in:
            new = _new_observation(tm, pid, plan, review, ob, value, actor, review_date)
            new.amendment_reason = reason if tm.id in current else ''
            db.add(new)
            db.flush()
            old = current.pop(tm.id, None)
            if old is not None:
                old.superseded_by = new.id
                if tm.baseline_observation == old.id:
                    tm.baseline_observation = new.id if new.status == 'Recorded' else None
            touched.append(tm)
        for tm_id, old in current.items():          # measures removed from the review
            old.superseded_by = 'withdrawn'
            old.amendment_reason = reason
            tm = db.get(EpisodeMeasure, tm_id)
            if tm is not None:
                touched.append(tm)
        signing_now = (not was_signed) and x.review_status == 'Signed'
        rd.update({
            'review_status': x.review_status, 'date': review_date, 'review_date': review_date,
            'notes': (x.notes or '').strip(), 'decision': x.decision,
            'next_review': x.next_review.isoformat() if x.next_review else None,
            'goal_reviews': [g.model_dump() for g in x.goal_reviews],
        })
        if signing_now:
            rd['signed_by'] = actor.name
            rd['signed_at'] = now().isoformat()
        if was_signed:
            rd['amendments'] = list(rd.get('amendments') or []) + [
                {'at': now().isoformat(), 'by': actor.name, 'reason': reason}]
        review.data = rd
        review.decision = x.decision
        db.flush()
        if x.review_status == 'Signed':
            _apply_plan_effects(plan, x)
            for tm in touched:
                _pin_baseline(db, tm)
        return review

    raise HTTPException(404, 'Unknown action.')


def episode_summary(db, plan, staff_names: dict | None = None) -> dict:
    """Everything the Progress & Outcomes screen and export show for one episode."""
    staff_names = staff_names or {u.id: u.name for u in rows(db, User)}
    patient = db.get(Patient, plan.patient)
    tms = list(db.scalars(select(EpisodeMeasure).where(EpisodeMeasure.plan == plan.id)))
    tms.sort(key=lambda t: (t.status != 'Active', t.sort_order, str(t.confirmed_at)))
    obs = list(db.scalars(select(MeasureObservation).where(MeasureObservation.plan == plan.id)))
    reviews = list(db.scalars(select(Review).where(Review.plan == plan.id)))
    reviews_by_id = {r.id: r for r in reviews}

    measures = []
    for tm in tms:
        sm = OM.summarize_measure(tm, obs, reviews_by_id)
        for key in ('baseline', 'latest', 'last_entry'):
            if sm[key]:
                sm[key]['recorded_by_name'] = staff_names.get(sm[key]['recorded_by'], '')
        for h in sm['history'] + sm['series']:
            h['recorded_by_name'] = staff_names.get(h['recorded_by'], '')
        sm.update({
            'status': tm.status, 'is_primary': tm.is_primary, 'sort_order': tm.sort_order,
            'body_region': tm.body_region, 'side': tm.side, 'movement': tm.movement, 'method': tm.method,
            'confirmed_by': staff_names.get(tm.confirmed_by, ''), 'confirmed_at': tm.confirmed_at.isoformat() if tm.confirmed_at else None,
            'retired_by': staff_names.get(tm.retired_by, '') if tm.retired_by else '',
            'retired_at': tm.retired_at.isoformat() if tm.retired_at else None, 'retired_reason': tm.retired_reason or '',
            'baseline_pinned': bool(tm.baseline_observation),
        })
        measures.append(sm)

    pdata = (patient.data or {}) if patient else {}
    texts = [('chief complaint', pdata.get('concern') or ''), ('care-plan diagnosis', plan.diagnosis or (plan.data or {}).get('diagnosis') or '')]
    for a in db.scalars(select(Assessment).where(Assessment.patient == plan.patient)):
        ad = a.data or {}
        if _is_signed_assessment(a):
            texts.append(('signed assessment', ' '.join(str(ad.get(k) or '') for k in ('chief_complaint', 'provisional_diagnosis', 'pain_site'))))
    active_ids = {t.measure_id for t in tms if t.status == 'Active'}
    dismissed = set((plan.data or {}).get('dismissed_measure_suggestions') or [])
    suggestions = OM.suggest(texts, active_ids, dismissed)

    appts = list(db.scalars(select(Appointment).where(Appointment.plan == plan.id)))
    attendance = {
        'completed': sum(1 for a in appts if a.status == 'Completed'),
        'cancelled': sum(1 for a in appts if a.status == 'Cancelled'),
        'no_show': sum(1 for a in appts if a.status == 'No-show'),
        'planned': plan.total_sessions if plan.total_sessions else None,
    }

    signed_outcome = sorted([r for r in reviews if (r.data or {}).get('kind') == 'outcome_review' and not _review_is_draft(r)],
                            key=lambda r: ((r.data or {}).get('review_date') or '', str(r.created_at)))
    latest_goal_status = {}
    for r in signed_outcome:
        for g in (r.data or {}).get('goal_reviews') or []:
            latest_goal_status[g['goal']] = {'status': g['status'], 'note': g.get('note', ''),
                                             'date': (r.data or {}).get('review_date'), 'by': (r.data or {}).get('reviewer'),
                                             'review': r.id, 'code': r.review_code}
    legacy_status = (plan.data or {}).get('goals_status') or {}
    goals = []
    for text_ in OM.parse_goals(plan):
        st = latest_goal_status.get(text_)
        if st is None and text_ in legacy_status:
            st = {'status': 'Met' if legacy_status[text_] == 'Achieved' else legacy_status[text_], 'note': '', 'date': None, 'by': None}
        goals.append({'goal': text_, 'status': (st or {}).get('status') or 'Active', 'reviewed': st is not None,
                      'last_review_date': (st or {}).get('date'), 'last_reviewed_by': (st or {}).get('by'),
                      'last_review': (st or {}).get('review'), 'last_review_code': (st or {}).get('code'),
                      'note': (st or {}).get('note', '')})
    all_reviews = sorted(reviews, key=lambda r: ((r.data or {}).get('review_date') or (r.data or {}).get('date') or '', str(r.created_at)))
    last = all_reviews[-1] if all_reviews else None
    return {
        'plan': plan.id, 'patient': plan.patient,
        'measures': measures, 'suggestions': suggestions, 'attendance': attendance,
        'goals': goals, 'goals_met': sum(1 for g in goals if g['status'] == 'Met'), 'goals_total': len(goals),
        'last_review': ({'date': (last.data or {}).get('review_date') or (last.data or {}).get('date'),
                         'by': (last.data or {}).get('reviewer') or staff_names.get(last.author, ''),
                         'status': (last.data or {}).get('review_status') or 'Signed',
                         'code': last.review_code} if last else None),
        'confirmed_by': sorted({m['confirmed_by'] for m in measures if m['status'] == 'Active' and m['confirmed_by']}),
    }


# ===========================================================================
# CONSENT RECORDS & WHATSAPP CONFIRMATIONS
# ===========================================================================
from . import messaging as WA

CONSENT_WORDING = {
    'treatment': ('treatment-consent-v1', 'Patient / guardian consents to rehabilitation assessment, physical therapy '
                  'treatment modalities and prescribed exercises.'),
    'privacy_notice': ('privacy-notice-v1', 'Privacy notice explained: electronic health records, clinical communications '
                       'and billing audits.'),
}


def consent_record(kind, status, actor, source, **extra):
    version, wording = CONSENT_WORDING[kind]
    return {'type': kind, 'status': status, 'version': version, 'wording': wording, 'source': source,
            'recorded_by': actor.id, 'recorded_by_name': actor.name, 'recorded_at': now().isoformat(), **extra}


def has_treatment_consent(patient) -> bool:
    d = (patient.data or {}) if patient else {}
    if any(r.get('type') == 'treatment' and r.get('status') == 'given' for r in (d.get('consent_records') or [])):
        return True
    # Preserve consent captured by the earlier registration workflow (kept as recorded, never re-created).
    return d.get('treatment_consent') is True and bool(d.get('consentRecordedAt'))


def _cancel_queued_for(db, patient_id, phone, reason):
    for n in db.scalars(select(Notification).where(Notification.patient == patient_id, Notification.recipient_phone == phone,
                                                  Notification.status == 'Queued')):
        WA._cancel(n, reason)


def apply_messaging_action(db, action, x, data, actor):
    pid = x.patient
    patient = db.get(Patient, pid)
    require(patient is not None, 'Patient not found.', 404)
    cc = WA.config()['country_code']
    if action == 'messagingPermission':
        rec = WA.recipients(patient, cc).get(x.recipient_type)
        if rec is None:
            raise HTTPException(409, 'No caregiver contact is recorded for this patient.')
        require(bool(rec['phone']), 'A valid mobile number is required before recording messaging permission.', 422)
        perm = MessagingPermission(clinic=WA.CLINIC_ID, patient=pid, recipient_type=x.recipient_type, recipient_name=rec['name'],
                                   relationship=rec['relationship'], phone=rec['phone'], status=x.status, source=x.source,
                                   note=(x.note or '').strip(), recorded_by=actor.id)
        if x.status != 'granted':
            _cancel_queued_for(db, pid, rec['phone'], f'Messaging permission {x.status}.')
        return perm

    if action == 'notificationManual':
        draft = WA.build_message(db, patient, x.recipient_type)
        # Audit only: a manual hand-off is not a Notification and is never reported as Sent / Delivered.
        return Audit(actor=actor.id, action=WA.MANUAL_AUDIT_ACTION, entity_id=f'{pid}|{x.recipient_type}|{draft.template_key}')

    if action == 'notificationSend':
        draft = WA.build_message(db, patient, x.recipient_type)
        require(draft.ok, 'Cannot send: ' + ' '.join(draft.blocking), 409)
        fp = WA.preview_fingerprint(draft)
        require(not x.preview_fingerprint or x.preview_fingerprint == fp,
                'The message details changed since the preview was shown. Review the preview again.', 409)
        key = WA.idempotency_key(pid, draft)
        existing = db.scalar(select(Notification).where(Notification.idempotency_key == key))
        if existing is not None:
            if existing.status in WA.ACTIVE_STATUSES:
                return existing                               # same event + version + recipient: never duplicated
            require(existing.status != 'Failed', 'This message failed earlier. Use Retry to send it again.', 409)
            existing.status = 'Queued'                        # previously cancelled (e.g. permission withdrawn, now granted)
            existing.cancel_reason = ''
            existing.next_attempt_at = WA.datetime.now(WA.timezone.utc)
            existing.queued_at = existing.next_attempt_at
            WA.add_history(existing, 'Queued', f'Re-queued by {actor.name}')
            return existing
        n = Notification(clinic=WA.CLINIC_ID, patient=pid, appointment=draft.appointment_id, message_type=draft.message_type,
                         template_key=draft.template_key, template_name=draft.template_name, template_language=draft.template_language,
                         template_version=draft.template_version, recipient_type=draft.recipient['type'],
                         recipient_name=draft.recipient['name'], relationship=draft.recipient['relationship'],
                         recipient_phone=draft.recipient['phone'], params=draft.params, preview_text=draft.preview_text,
                         snapshot=draft.snapshot, idempotency_key=key, status='Queued', triggered_by=actor.id,
                         queued_at=WA.datetime.now(WA.timezone.utc), next_attempt_at=WA.datetime.now(WA.timezone.utc), history=[])
        WA.add_history(n, 'Queued', f'Requested by {actor.name}')
        return n

    if action == 'notificationRetry':
        n = db.get(Notification, x.notification)
        require(n is not None and n.patient == pid, 'Message not found for this patient.', 404)
        require(n.status in ('Failed', 'Unknown'), 'Only failed messages, or messages with unknown status, can be retried.', 409)
        if n.status == 'Unknown':
            require(x.confirm_possible_duplicate,
                    'The delivery status is unknown, so the message may already have arrived. Confirm to retry anyway.', 409)
        n.status = 'Queued'
        n.attempts = 0
        n.last_error = ''
        n.next_attempt_at = WA.datetime.now(WA.timezone.utc)
        WA.add_history(n, 'Retry requested', f'By {actor.name}')
        return n
    raise HTTPException(404, 'Unknown action.')


import re as _re_mod
from .schemas import BookInput, ROLES as _ROLES
_re_time = _re_mod.compile(r'([01]\d|2[0-3]):[0-5]\d')
BOOK_SETTING = {'Outpatient': 'OPD', 'Day Care': 'OPD', 'Inpatient': 'IPD', 'Home Visit': 'Home'}


def _can_book(db, actor) -> bool:
    """Same rule as the scheduling action: built-in role map, or a custom role with Scheduling → create."""
    if 'book' in _ROLES.get(actor.role, set()):
        return True
    rd = db.get(RoleDefinition, actor.role)
    return bool(((rd.permissions or {}).get('scheduling') or {}).get('create')) if rd else False


# ===========================================================================
# BASIC IN-HOUSE PHARMACY ACTION DISPATCHER
# ===========================================================================

PHARMACY_ACTIONS = {
    'pharmacyMedicineCreate',
    'pharmacyMedicineUpdate',
    'pharmacyMedicineDelete',
    'pharmacySupplierCreate',
    'pharmacySupplierUpdate',
    'pharmacyPurchaseCreate',
    'pharmacySaleCreate',
    'pharmacyPrescriptionCreate',
    'pharmacyPrescriptionDispense',
}

def apply_pharmacy_action(db, action: str, x, data: dict, actor: User):
    today_str = today()
    now_dt = now()

    if action == 'pharmacyMedicineCreate':
        med = PharmacyMedicine(
            name=x.name.strip(),
            category=x.category or 'Tablet',
            batch_number=(x.batch_number or '').strip(),
            expiry_date=(x.expiry_date or '').strip(),
            quantity=x.quantity or 0,
            purchase_price=x.purchase_price or 0,
            selling_price=x.selling_price or 0,
            low_stock_threshold=x.low_stock_threshold or 10,
            active=x.active if x.active is not None else True,
            data={}
        )
        return med

    elif action == 'pharmacyMedicineUpdate':
        med = db.get(PharmacyMedicine, x.medicine_id)
        require(med is not None, 'Medicine not found.', 404)
        if x.name is not None: med.name = x.name.strip()
        if x.category is not None: med.category = x.category.strip()
        if x.batch_number is not None: med.batch_number = x.batch_number.strip()
        if x.expiry_date is not None: med.expiry_date = x.expiry_date.strip()
        if x.quantity is not None: med.quantity = x.quantity
        if x.purchase_price is not None: med.purchase_price = x.purchase_price
        if x.selling_price is not None: med.selling_price = x.selling_price
        if x.low_stock_threshold is not None: med.low_stock_threshold = x.low_stock_threshold
        if x.active is not None: med.active = x.active
        med.updated_at = now_dt
        return med

    elif action == 'pharmacyMedicineDelete':
        med = db.get(PharmacyMedicine, x.medicine_id)
        require(med is not None, 'Medicine not found.', 404)
        has_purchases = db.scalar(select(PharmacyPurchase.id).where(PharmacyPurchase.medicine_id == med.id).limit(1)) is not None
        if has_purchases:
            med.active = False
            med.updated_at = now_dt
            return med
        else:
            db.delete(med)
            return None

    elif action == 'pharmacySupplierCreate':
        sup = PharmacySupplier(
            name=x.name.strip(),
            phone=(x.phone or '').strip(),
            address=(x.address or '').strip(),
            active=x.active if x.active is not None else True,
            data={}
        )
        return sup

    elif action == 'pharmacySupplierUpdate':
        sup = db.get(PharmacySupplier, x.supplier_id)
        require(sup is not None, 'Supplier not found.', 404)
        if x.name is not None: sup.name = x.name.strip()
        if x.phone is not None: sup.phone = x.phone.strip()
        if x.address is not None: sup.address = x.address.strip()
        if x.active is not None: sup.active = x.active
        return sup

    elif action == 'pharmacySupplierDelete':
        sup = db.get(PharmacySupplier, x.supplier_id)
        require(sup is not None, 'Supplier not found.', 404)
        has_purchases = db.scalar(select(PharmacyPurchase.id).where(PharmacyPurchase.supplier_id == sup.id).limit(1)) is not None
        if has_purchases:
            sup.active = False
            return sup
        else:
            db.delete(sup)
            return None

    elif action == 'pharmacyPurchaseCreate':
        sup = db.get(PharmacySupplier, x.supplier_id)
        require(sup is not None, 'Supplier not found.', 404)
        med = db.get(PharmacyMedicine, x.medicine_id)
        require(med is not None, 'Medicine not found.', 404)
        require(x.quantity > 0, 'Quantity must be greater than zero.', 422)
        require(x.purchase_price >= 0, 'Purchase price cannot be negative.', 422)

        p_date = x.purchase_date or today_str
        total_paise = int(x.quantity) * int(x.purchase_price)
        pur_no = f"PO-{today_str.replace('-', '')}-{uuid.uuid4().hex[:6].upper()}"
        pur_status = getattr(x, 'status', None) or 'Received'

        purchase = PharmacyPurchase(
            purchase_number=pur_no,
            supplier_id=sup.id,
            supplier_name=sup.name,
            medicine_id=med.id,
            medicine_name=med.name,
            batch_number=x.batch_number.strip(),
            quantity=x.quantity,
            purchase_price=x.purchase_price,
            total_amount=total_paise,
            expiry_date=x.expiry_date.strip(),
            purchase_date=p_date,
            status=pur_status,
            recorded_by=actor.id,
            recorded_by_name=actor.name,
            notes=(x.notes or '').strip(),
            data={}
        )
        # Automatically increase stock when a purchase is recorded as Received
        if pur_status == 'Received':
            med.quantity = (med.quantity or 0) + x.quantity
            med.batch_number = x.batch_number.strip()
            med.expiry_date = x.expiry_date.strip()
            med.purchase_price = x.purchase_price
            med.updated_at = now_dt
        return purchase

    elif action == 'pharmacySaleCreate':
        require(bool(x.items), 'At least one medicine item is required for a sale.', 422)

        validated_items = []
        subtotal = 0

        for it in x.items:
            m = db.get(PharmacyMedicine, it.medicine_id)
            require(m is not None and m.active, f'Medicine not available: {it.medicine_id}', 404)
            # Check expiry
            if m.expiry_date and m.expiry_date < today_str:
                raise HTTPException(400, f'Cannot sell expired medicine: {m.name} (Expired on {m.expiry_date}).')
            # Check stock
            if it.quantity > m.quantity:
                raise HTTPException(400, f'Insufficient stock for {m.name}. Requested: {it.quantity}, Available: {m.quantity}.')

            unit_price = it.unit_price if (it.unit_price is not None and it.unit_price >= 0) else m.selling_price
            item_total = int(it.quantity) * int(unit_price)
            subtotal += item_total

            validated_items.append({
                'med_obj': m,
                'medicine_id': m.id,
                'medicine_name': m.name,
                'batch_number': m.batch_number,
                'quantity': it.quantity,
                'unit_price': unit_price,
                'total_price': item_total,
            })

        discount = int(x.discount or 0)
        total_amount = max(0, subtotal - discount)
        amt_paid = total_amount if x.amount_paid is None else max(0, min(total_amount, int(x.amount_paid)))
        balance_due = max(0, total_amount - amt_paid)

        if balance_due == 0:
            pay_status = 'Paid'
        elif amt_paid > 0:
            pay_status = 'Partially Paid'
        else:
            pay_status = 'Due'

        today_compact = today_str.replace('-', '')
        bill_rand = uuid.uuid4().hex[:6].upper()
        bill_no = f"RXB-{today_compact}-{bill_rand}"

        serialized_items = []
        for v in validated_items:
            m = v['med_obj']
            if isinstance(m, PharmacyMedicine):
                m.quantity -= v['quantity']
                m.updated_at = now_dt
            serialized_items.append({
                'medicine_id': v['medicine_id'],
                'medicine_name': v['medicine_name'],
                'batch_number': v['batch_number'],
                'quantity': v['quantity'],
                'unit_price': v['unit_price'],
                'total_price': v['total_price']
            })

        charge_id = None
        payment_id = None
        if x.patient_id and total_amount > 0:
            pt = db.get(Patient, x.patient_id)
            if pt:
                chg = Charge(
                    patient=pt.id,
                    date=today_str,
                    description=f"Pharmacy Bill #{bill_no} - {len(serialized_items)} item(s)",
                    amount=total_amount,
                    source=f"pharmacy_bill_{bill_no}",
                    author=actor.id
                )
                db.add(chg)
                db.flush()
                charge_id = chg.id

                if amt_paid > 0:
                    pmt = Payment(
                        patient=pt.id,
                        date=today_str,
                        amount=amt_paid,
                        method=x.payment_method or 'Cash',
                        reference=f"Pharmacy #{bill_no}",
                        author=actor.id
                    )
                    db.add(pmt)
                    db.flush()
                    payment_id = pmt.id

        sale = PharmacySale(
            bill_number=bill_no,
            patient_id=x.patient_id,
            customer_type=x.customer_type or ('Patient' if x.patient_id else 'Walk-in'),
            customer_name=x.customer_name.strip(),
            customer_phone=(x.customer_phone or '').strip(),
            prescription_id=x.prescription_id,
            payment_method=x.payment_method or 'Cash',
            subtotal=subtotal,
            discount=discount,
            total_amount=total_amount,
            amount_paid=amt_paid,
            balance_due=balance_due,
            payment_status=pay_status,
            status='Paid' if balance_due == 0 else 'Due',
            sold_by=actor.id,
            sold_by_name=actor.name,
            sale_date=today_str,
            items=serialized_items,
            notes=(x.notes or '').strip(),
            charge_id=charge_id,
            payment_id=payment_id,
            data={}
        )

        if x.prescription_id:
            rx = db.get(PharmacyPrescription, x.prescription_id)
            if rx and rx.status not in ('Dispensed', 'Cancelled'):
                # Check if this sale fulfilled all prescribed quantities
                prescribed_total = sum(int(it.get('quantity') or 1) for it in (rx.medicines or []))
                dispensed_now = sum(v['quantity'] for v in validated_items)
                if dispensed_now >= prescribed_total:
                    rx.status = 'Dispensed'
                else:
                    rx.status = 'Partially Dispensed'
                rx.dispensed_at = now_dt
                rx.dispensed_by = actor.id
                rx.dispensed_by_name = actor.name
                rx.sale_id = sale.id

        return sale

    elif action == 'pharmacyBillPay':
        sale = db.get(PharmacySale, x.sale_id)
        require(sale is not None, 'Pharmacy bill not found.', 404)
        require((sale.balance_due or 0) > 0, 'This pharmacy bill is already fully settled.', 400)

        pay_amt = min(int(x.amount), int(sale.balance_due))
        sale.amount_paid = (sale.amount_paid or 0) + pay_amt
        sale.balance_due = max(0, (sale.balance_due or 0) - pay_amt)
        sale.payment_status = 'Paid' if sale.balance_due <= 0 else 'Partially Paid'
        if sale.balance_due <= 0:
            sale.status = 'Paid'

        if sale.patient_id and pay_amt > 0:
            pmt = Payment(
                patient=sale.patient_id,
                date=today_str,
                amount=pay_amt,
                method=x.payment_method or 'Cash',
                reference=f"Pharmacy Settlement #{sale.bill_number}",
                author=actor.id
            )
            db.add(pmt)
            db.flush()

        return sale

    elif action == 'pharmacyPrescriptionCreate':
        pt = db.get(Patient, x.patient_id)
        require(pt is not None, 'Patient not found.', 404)
        pt_name = pt.data.get('name') if pt.data else ''
        pt_code = pt.patient_code or (pt.data or {}).get('patient_id') or ''
        rx = PharmacyPrescription(
            patient_id=pt.id,
            patient_name=pt_name,
            patient_code=pt_code,
            doctor_id=actor.id,
            doctor_name=actor.name,
            date=today_str,
            medicines=x.medicines or [],
            status='Pending',
            notes=(x.notes or '').strip(),
            data={}
        )
        return rx

    elif action == 'pharmacyPrescriptionDispense':
        rx = db.get(PharmacyPrescription, x.prescription_id)
        require(rx is not None, 'Prescription not found.', 404)
        require(rx.status != 'Dispensed', 'Prescription is already dispensed.', 409)
        rx.status = 'Dispensed'
        rx.dispensed_at = now_dt
        rx.dispensed_by = actor.id
        rx.dispensed_by_name = actor.name
        if x.sale_id:
            rx.sale_id = x.sale_id
        return rx

    elif action == 'pharmacyPrescriptionCancel':
        rx = db.get(PharmacyPrescription, x.prescription_id)
        require(rx is not None, 'Prescription not found.', 404)
        require(rx.status != 'Dispensed', 'Cannot cancel an already dispensed prescription.', 400)
        rx.status = 'Cancelled'
        if x.reason:
            rx.notes = f"{rx.notes} [Cancelled: {x.reason.strip()}]".strip()
        return rx

    raise HTTPException(404, 'Unknown pharmacy action.')


def complete_therapy_session(db, appt: Appointment, data: dict, actor: User, fee_paise: int | None = None) -> SessionNote:
    """
    Unified transactional session completion service for both IP and Home Visit therapy sessions.
    Saves SOAP notes, increments care plan session counts idempotently, posts tariff charges,
    and updates episode workflow progression.
    """
    require(appt.status != 'Completed', 'This session has already been completed. Double completion is blocked.')
    require(appt.date <= today(), 'A future session cannot be completed.')
    appt.status = 'Completed'
    pid = appt.patient

    ses_count = db.scalar(select(func.count(SessionNote.id))) or 0
    ses_code = f"SES-{ses_count + 1:04d}"

    plan = db.get(Plan, appt.plan) if appt.plan else None
    ses_num = 1
    if plan:
        p_done = (plan.sessions_done or 0) + 1
        plan.sessions_done = p_done
        ses_num = p_done
        p_dict = dict(plan.data or {})
        p_dict['sessions_done'] = p_done
        plan.data = p_dict
        if plan.total_sessions and p_done >= plan.total_sessions:
            plan.status = 'Completed'

    p_before = int(data.get('pain_before', 4) or 4)
    p_after = int(data.get('pain_after', 2) or 2)

    note = SessionNote(
        patient=pid,
        author=actor.id,
        appointment=appt.id,
        session_code=ses_code,
        pain_before=p_before,
        pain_after=p_after,
        session_number=ses_num,
        status='Completed',
        data={
            **data,
            'session_id': ses_code,
            'session_code': ses_code,
            'session_number': ses_num,
            'date': today(),
            'therapist': actor.name,
            'pain_before': p_before,
            'pain_after': p_after,
            'duration': data.get('timer_seconds', 2700) // 60 or appt.duration or 45,
            'subjective': data.get('subjective', ''),
            'objective': data.get('objective', ''),
            'assessment': data.get('assessment', ''),
            'plan': data.get('plan_instructions', data.get('plan', '')),
        }
    )
    db.add(note)

    # Post session charges
    charged_fee = fee_paise if fee_paise is not None else int(data.get('fee') or 75000)
    if data.get('bill_immediately', True) and charged_fee > 0:
        charge(db, pid, charged_fee, f'Physiotherapy Session ({ses_code})', 'session:' + appt.id, actor)

    # Consumables / inventory deduction
    confirmed_consumables = data.get('confirmed_consumables') or []
    if isinstance(confirmed_consumables, list) and confirmed_consumables:
        for c in confirmed_consumables:
            if isinstance(c, dict):
                c_name = c.get('item_name') or c.get('name')
                c_qty = int(c.get('qty', 1) or 1)
                if c_name:
                    itm = db.scalar(select(InventoryItem).where(InventoryItem.name.ilike(f"%{c_name}%")).limit(1))
                    if itm:
                        itm.quantity = max(0, itm.quantity - c_qty)
                        itm.status = 'In stock' if itm.quantity > itm.reorder_level else ('Low stock' if itm.quantity > 0 else 'Out of stock')
                        db.add(UsageLog(item_id=itm.id, session_id=appt.id, patient_id=pid, quantity=c_qty, data={'used_by': actor.name, 'session': ses_code, 'item': itm.name}))

    eq_items = data.get('equipment_used') or data.get('consumable_used') or ''
    if eq_items and not confirmed_consumables:
        eq_names = [e.strip() for e in str(eq_items).split(',') if e.strip()]
        for eq_name in eq_names:
            itm = db.scalar(select(InventoryItem).where(InventoryItem.name.ilike(f"%{eq_name}%")).limit(1))
            if itm:
                qty = 1
                itm.quantity = max(0, itm.quantity - qty)
                itm.status = 'In stock' if itm.quantity > itm.reorder_level else ('Low stock' if itm.quantity > 0 else 'Out of stock')
                db.add(UsageLog(item_id=itm.id, session_id=appt.id, patient_id=pid, quantity=qty, data={'used_by': actor.name, 'session': ses_code, 'item': itm.name}))

    # Check if clinical review is due or advance active rehabilitation
    ep = get_or_create_active_episode(db, pid, actor_id=actor.id)
    if plan and plan.total_sessions and plan.sessions_done >= plan.total_sessions:
        update_episode_stage(db, ep, WorkflowStage.CLINICAL_REVIEW_DUE.value, actor.name,
                             reason=f"All {plan.total_sessions} prescribed sessions completed; clinical review due")
    elif ep.workflow_stage not in (WorkflowStage.ACTIVE_REHABILITATION.value, WorkflowStage.CLINICAL_REVIEW_DUE.value):
        update_episode_stage(db, ep, WorkflowStage.ACTIVE_REHABILITATION.value, actor.name,
                             reason="Active therapy session completed")

    return note


def execute_clinical_discharge(db, pid: str, data: dict, actor: User) -> Discharge:
    """
    Authoritative clinical discharge service for both IP and Home Visit patients.
    Reconciles bed allocation to Cleaning, closes active admissions, resolves therapy appointments,
    records discharge summary with functional comparisons, and tracks financial balances without
    allowing payment status alone to block clinical decisions.
    """
    require(actor.role in ('admin', 'super_admin', 'SUPER_ADMIN', 'clinical_lead', 'doctor'),
            'Only an authorized doctor or clinical lead can authorize clinical discharge.', 403)
    pt = get_patient(db, pid)
    ep = get_or_create_active_episode(db, pid, actor_id=actor.id)

    discharge_date = str(data.get('date') or data.get('end') or today())

    # 1. Close inpatient admission(s) & release bed(s) to Cleaning
    active_adms = db.scalars(select(Admission).where(Admission.patient == pid, Admission.status == 'Active')).all()
    adm = active_adms[0] if active_adms else None
    for active_adm in active_adms:
        active_adm.status = 'Discharged'
        adm_data = dict(active_adm.data or {})
        adm_data['discharge_date'] = discharge_date
        active_adm.data = adm_data
        bed = db.get(Bed, active_adm.bed)
        if bed:
            bed.status = 'Cleaning'  # Bed must not become available until cleaning is confirmed
    if active_adms:
        pt.admission_status = 'Discharged'
        pt.current_care_setting = 'OP'
        pt.care_setting = 'OPD'
        ep.current_care_setting = 'OP'
    elif pt.admission_status == 'Admitted':
        pt.admission_status = 'Discharged'
        pt.current_care_setting = 'OP'
        pt.care_setting = 'OPD'
        ep.current_care_setting = 'OP'

    # 2. Close active care plans
    for cp in db.scalars(select(Plan).where(Plan.patient == pid, Plan.status == 'Active')):
        cp.status = 'Completed'

    # 3. Cancel remaining scheduled therapy sessions
    for ap in db.scalars(select(Appointment).where(Appointment.patient == pid, Appointment.status.in_(['Scheduled', 'Booked', 'Arrived', 'Waiting']))):
        ap.status = 'Cancelled'

    # 4. Resolve Home Visits if active
    for hv in db.scalars(select(HomeVisit).where(HomeVisit.patient == pid, HomeVisit.status == 'Scheduled')):
        hv.status = 'Cancelled'

    # 5. Financial settlement check (reconciled separately; does not block clinical discharge)
    charges_sum = sum(c.amount for c in db.scalars(select(Charge).where(Charge.patient == pid)))
    payments_sum = sum(p.amount for p in db.scalars(select(Payment).where(Payment.patient == pid)))
    unpaid_balance = charges_sum - payments_sum
    fin_status = 'Settled' if unpaid_balance <= 0 else f'Outstanding Balance: ₹{unpaid_balance / 100:,.2f}'
    pt.financial_status = fin_status

    # 6. Generate Discharge entity
    ds_num = (db.scalar(select(func.count(Discharge.id))) or 0) + 1
    ds_code = f"DS-{ds_num:04d}"
    while db.scalar(select(Discharge.id).where(Discharge.discharge_code == ds_code)):
        ds_num += 1
        ds_code = f"DS-{ds_num:04d}"

    followup_date = data.get('followup_date')
    if not followup_date and (data.get('followup') or data.get('schedule_2wk_followup')):
        try:
            cur_d = date.fromisoformat(str(discharge_date)[:10])
        except Exception:
            cur_d = date.today()
        followup_date = (cur_d + timedelta(days=14)).isoformat()

    # If doctor specified follow-up, create follow-up appointment or task
    if followup_date:
        f_therapist = data.get('therapist') or data.get('followup_clinician') or actor.id
        db.add(Appointment(
            patient=pid,
            plan=None,
            therapist=f_therapist,
            date=str(followup_date)[:10],
            time=data.get('followup_time', '10:00'),
            duration=30,
            room='Therapy 1',
            status='Scheduled',
            purpose='2-Week Post-Discharge Check',
            appointment_type='Followup',
            episode_id=ep.id
        ))
        if data.get('schedule_6wk_followup'):
            try:
                cur_d = date.fromisoformat(str(discharge_date)[:10])
            except Exception:
                cur_d = date.today()
            fu6_date = (cur_d + timedelta(days=42)).isoformat()
            db.add(Appointment(
                patient=pid,
                plan=None,
                therapist=f_therapist,
                date=str(fu6_date)[:10],
                time='11:30',
                duration=30,
                room='Therapy 1',
                status='Scheduled',
                purpose='6-Week Outcome Milestone',
                appointment_type='Followup',
                episode_id=ep.id
            ))
        update_episode_stage(db, ep, WorkflowStage.FOLLOW_UP_PENDING.value, actor.name,
                             reason=f"Clinical discharge completed; follow-up scheduled for {followup_date}")
        pt.followup_status = f"Scheduled for {followup_date}"
    else:
        update_episode_stage(db, ep, WorkflowStage.DISCHARGED.value, actor.name,
                             reason="Clinical discharge finalized")
        pt.followup_status = "None required"

    ep.status = 'Discharged'
    ep.end_date = discharge_date

    pt.status = 'Discharged'
    pt.clinical_stage = ep.workflow_stage
    p_dict = dict(pt.data or {})
    p_dict['status'] = 'Discharged'
    p_dict['discharged_date'] = discharge_date
    p_dict['workflow_stage'] = ep.workflow_stage
    p_dict['current_care_setting'] = pt.current_care_setting or 'OP'
    p_dict['care_setting'] = pt.care_setting or 'OPD'
    p_dict['admission_status'] = pt.admission_status or 'Discharged'
    pt.data = p_dict

    dc_type = 'Inpatient' if adm else ('Home Visit' if ep.current_care_setting == 'Home Visit' else 'Outpatient')
    entity = Discharge(
        patient=pid,
        episode_id=ep.id,
        care_plan_id=data.get('care_plan_id'),
        discharge_code=ds_code,
        discharge_type=dc_type,
        date=discharge_date,
        reason=data.get('reason', 'Goals Achieved'),
        status='Finalized',
        admin_override=bool(data.get('admin_override', False)),
        author=actor.id,
        data={
            **data,
            'discharge_id': ds_code,
            'discharge_code': ds_code,
            'discharge_type': dc_type,
            'date': discharge_date,
            'clinician': actor.name,
            'doctor_signoff': actor.name,
            'signed_at': now().isoformat(),
            'financial_status': fin_status,
            'unpaid_balance_paise': unpaid_balance,
            'followup_date': followup_date,
        }
    )
    db.add(entity)
    return entity


def apply(db, action: str, x, actor: User):
    data = x.model_dump(mode='json')
    pid = data.get('patient')
    c_setting = 'OPD'
    action_warnings: list[str] = []

    if pid and action != 'admit':
        get_patient(db, pid)
        # Check patient scope for therapist and nurse
        scoped_ids = get_authorized_patient_ids(db, actor)
        if scoped_ids is not None:
            require(pid in scoped_ids, 'You are not authorised for this patient.', 403)

    entity = None
    if action == 'patient':
        # Allow patients with the same name or shared family phone, but block exact full-detail duplicates
        req_name = (x.name or '').strip().lower()
        req_phone = (x.phone or '').strip()
        req_sex = (getattr(x, 'sex', '') or '').strip().lower()
        req_dob = str(getattr(x, 'dob', '') or '').strip()
        req_age = str(getattr(x, 'age', '') or '').strip()
        for ep in db.scalars(select(Patient).where(Patient.phone == req_phone)):
            ep_name = (ep.name or '').strip().lower()
            ep_sex = (ep.gender or '').strip().lower()
            ep_dob = ep.dob.isoformat() if ep.dob else str((ep.data or {}).get('dob') or '').strip()
            ep_age = str((ep.data or {}).get('age') or '').strip()
            same_dob_or_age = (req_dob and ep_dob and req_dob == ep_dob) or (not req_dob and not ep_dob and req_age == ep_age)
            if ep_name == req_name and ep_sex == req_sex and same_dob_or_age:
                require(False, f'A patient with the exact same name, phone, age/DOB and gender ({ep.name}) is already registered.', 409)

        # Aadhaar Number Validation & Unique Key Enforcement
        raw_aadhaar = str(getattr(x, 'aadhaar_number', '') or data.get('aadhaar_number') or '').strip()
        if not raw_aadhaar and data.get('id_proof_type') == 'Aadhaar Card':
            raw_aadhaar = str(data.get('id_proof_number') or '').strip()
        clean_aadhaar = re.sub(r'\D', '', raw_aadhaar)
        if clean_aadhaar:
            require(len(clean_aadhaar) == 12, 'Aadhaar number must be exactly 12 digits.', 422)
            dup_aadhaar = db.scalar(
                select(Patient).where(
                    Patient.aadhaar_number == clean_aadhaar
                ).limit(1)
            )
            if dup_aadhaar:
                require(False, f'A patient with Aadhaar number {clean_aadhaar} is already registered ({dup_aadhaar.name} - {dup_aadhaar.patient_code or dup_aadhaar.id}).', 409)

        p_count = db.scalar(select(func.count(Patient.id))) or 0
        is_enq = getattr(x, 'is_enquiry', False) or getattr(x, 'status', 'Active') == 'Enquiry'
        p_code = f"ENQ-{p_count + 1:04d}" if is_enq else f"PT-{p_count + 1:04d}"
        p_status = 'Enquiry' if is_enq else 'Active'

        # MANDATORY BUSINESS RULE 1 & 2: Every newly registered patient must initially be classified as OP.
        # Reception must not determine whether a patient requires IP rehabilitation or Home Visit rehabilitation.
        c_setting = 'OP' if not is_enq else 'Enquiry'
        current_cs = 'OP' if not is_enq else 'Enquiry'
        wf_stage = WorkflowStage.AWAITING_CONSULTATION.value if not is_enq else 'Enquiry'

        b_group = data.get('blood_group', '')
        p_type = data.get('payer_type', 'Self-pay')
        p_priority = data.get('priority', 'Routine')
        p_gender = getattr(x, 'sex', 'Female')
        p_dob = getattr(x, 'dob', None)
        if p_dob and isinstance(p_dob, str):
            try:
                p_dob = date.fromisoformat(p_dob)
            except Exception:
                p_dob = None

        p_data = {
            **data,
            'patient_id': p_code,
            'status': p_status,
            'care_setting': 'OPD' if not is_enq else 'Enquiry',
            'current_care_setting': current_cs,
            'recommended_care_setting': current_cs,
            'workflow_stage': wf_stage,
            'admission_status': 'Not Admitted',
            'care_plan_status': 'Pending',
            'therapy_status': 'Pending',
            'financial_status': 'Pending',
            'followup_status': 'None',
            'priority': p_priority,
            'blood_group': b_group,
            'payer_type': p_type,
            'created': today(),
            'registered_at': now().isoformat(),
            'consentRecordedBy': actor.id,
            'consentRecordedByName': actor.name,
            'consentRecordedAt': now().isoformat(),
            'privacy_consent': bool(getattr(x, 'privacy_consent', False)),
        }
        assigned_th = (
            str(data.get('assessment_therapist') or data.get('assigned_therapist') or data.get('primary_therapist') or data.get('preferred_therapist') or '')
        ).strip()
        if assigned_th:
            p_data['assigned_therapist'] = assigned_th
            p_data['primary_therapist'] = assigned_th

        if clean_aadhaar:
            p_data['aadhaar_number'] = clean_aadhaar
            p_data['id_proof_type'] = 'Aadhaar Card'
            p_data['id_proof_number'] = clean_aadhaar
        # Treatment consent is recorded at the initial assessment, not at registration.
        p_data.pop('treatment_consent', None)
        if p_data['privacy_consent']:
            p_data['consent_records'] = [consent_record('privacy_notice', 'acknowledged', actor, 'registration',
                                                        given_by='Patient / guardian')]
        entity = Patient(
            name=x.name,
            phone=x.phone,
            patient_code=p_code,
            aadhaar_number=clean_aadhaar if clean_aadhaar else None,
            status=p_status,
            care_setting='OPD',
            current_care_setting=current_cs,
            recommended_care_setting=current_cs,
            clinical_stage=wf_stage,
            admission_status='Not Admitted',
            care_plan_status='Pending',
            therapy_status='Pending',
            financial_status='Pending',
            followup_status='None',
            dob=p_dob,
            gender=p_gender,
            blood_group=b_group,
            payer_type=p_type,
            priority=p_priority,
            data=p_data
        )
        db.add(entity)
        db.flush()

        # Create active RehabilitationEpisode for registered patient
        if not is_enq:
            ep = get_or_create_active_episode(db, entity.id, actor_id=actor.id)
            entity.active_episode_id = ep.id
            p_data['active_episode_id'] = ep.id
            p_data['active_episode_code'] = ep.episode_code
            p_data['workflow_stage'] = ep.workflow_stage
            entity.data = p_data

        if assigned_th:
            reassign_upcoming = True
            th_user = db.get(User, assigned_th)
            db.add(PatientAssignment(
                patient=entity.id,
                staff=assigned_th,
                role=(th_user.role if th_user else 'therapist'),
                start_date=today(),
                assigned_by=actor.id,
            ))

        # Registration fee handling (Billing invoice & ledger charge)
        reg_fee = float(data.get('registration_fee') or 0)
        pay_opt = data.get('payment_option', 'Pay at billing')
        pay_mode = data.get('payment_mode', 'Cash') or 'Cash'
        if reg_fee > 0 and not is_enq:
            inv_count = db.scalar(select(func.count(Invoice.id))) or 0
            inv_code = f"INV-{inv_count + 1:04d}"
            paid_amt = reg_fee if pay_opt == 'Paid now' else 0.0
            inv_status = 'Paid' if paid_amt >= reg_fee else 'Unpaid'
            reg_fee_paise = round(reg_fee * 100)
            paid_amt_paise = round(paid_amt * 100)
            inv_items = [{
                'source': 'registration_fee',
                'description': 'Patient Registration Fee',
                'amount': reg_fee_paise,
                'quantity': 1,
                'item_id': None
            }]
            payments = []
            if paid_amt > 0:
                payments.append({
                    'amount': paid_amt_paise,
                    'mode': pay_mode,
                    'date': today(),
                    'reference': 'At Registration',
                    'collected_by': actor.name
                })
            inv = Invoice(
                patient=entity.id,
                care_plan_id=None,
                date=today(),
                total=reg_fee_paise,
                paid_amount=paid_amt_paise,
                status=inv_status,
                data={
                    'invoice_id': inv_code,
                    'patient_id': entity.id,
                    'patient_code': p_code,
                    'patient_name': x.name,
                    'date': today(),
                    'line_items': inv_items,
                    'subtotal': reg_fee_paise,
                    'tax': 0,
                    'discount': 0,
                    'total': reg_fee_paise,
                    'paid_amount': paid_amt_paise,
                    'status': inv_status,
                    'payments': payments,
                    'payer_type': p_type,
                    'insurance_provider': data.get('insurance_provider', ''),
                    'insurance_policy_number': data.get('insurance_policy_number', ''),
                    'insurance_tpa': data.get('insurance_tpa', ''),
                    'corporate_company': data.get('corporate_company', '')
                }
            )
            db.add(inv)
            db.flush()
            if reg_fee_paise > 0:
                charge(db, entity.id, reg_fee_paise, 'Registration fee', f'invoice:{inv.id}', actor)
            if paid_amt_paise > 0:
                pmt_count = db.scalar(select(func.count(Payment.id))) or 0
                pay_ref = str(data.get('payment_reference') or '').strip()
                if not pay_ref or pay_ref.startswith('reg:'):
                    ym = today().replace('-', '')[:6]
                    pay_ref = f"REC-{ym}-{pmt_count + 1:04d}"
                db.add(Payment(id=uid(), patient=entity.id, date=today(), amount=paid_amt_paise, method=pay_mode or 'Cash', reference=pay_ref, author=actor.id))

        # Optional initial-assessment booking at registration. Done only when staff explicitly chose
        # to book AND selected the date, time, therapist and room. It goes through the normal
        # scheduling action, so the same therapist / room / patient clash checks apply and a clash
        # rolls back the whole registration with a clear message. Preferred date, slot and therapist
        # are never turned into a booking.
        # WhatsApp: registration never records messaging permission and never sends or queues a
        # message. Staff record permission in the profile and send from the reviewed preview.
        # Optional initial-assessment booking at registration.
        if (data.get('book_assessment') or data.get('assessment_date')) and not is_enq:
            asmt_therapist = data.get('assessment_therapist') or assigned_th or (actor.id if actor.role == 'therapist' else '')
            if not asmt_therapist:
                first_th = db.scalar(select(User.id).where(User.role.in_(['therapist', 'clinical_lead']), User.active == True).limit(1))
                if first_th:
                    asmt_therapist = first_th
            asmt_date = data.get('assessment_date') or today()
            asmt_time = str(data.get('assessment_time') or '10:00').strip()
            if not _re_time.fullmatch(asmt_time):
                asmt_time = '10:00'
            asmt_room = data.get('assessment_room') or 'Therapy 1'
            if asmt_therapist and _can_book(db, actor):
                db.flush()
                booking = BookInput(
                    patient=entity.id,
                    plan='auto',
                    date=asmt_date,
                    time=asmt_time,
                    duration=45,
                    therapist=asmt_therapist,
                    room=asmt_room,
                    care_setting=BOOK_SETTING.get(c_setting, 'OPD'),
                    purpose='Initial assessment'
                )
                try:
                    booked = apply(db, 'book', booking, actor)
                    p_data = dict(entity.data or {})
                    p_data['assessment_appointment_id'] = booked['id']
                    p_data['assigned_therapist'] = asmt_therapist
                    p_data['primary_therapist'] = asmt_therapist
                    p_data['assessment_date'] = str(asmt_date)
                    p_data['assessment_time'] = asmt_time
                    p_data['assessment_room'] = asmt_room
                    entity.data = p_data
                except Exception as exc:
                    err_detail = getattr(exc, 'detail', None) or str(exc) or type(exc).__name__
                    log.warning('Initial assessment booking failed during registration for patient %s: %s', entity.id, err_detail, exc_info=True)
                    action_warnings.append(f'Patient registered, but initial assessment booking failed: {err_detail}')
                    p_data = dict(entity.data or {})
                    p_data['assigned_therapist'] = asmt_therapist
                    p_data['primary_therapist'] = asmt_therapist
                    p_data['assessment_date'] = str(asmt_date)
                    p_data['assessment_time'] = asmt_time
                    p_data['assessment_room'] = asmt_room
                    p_data['booking_warning'] = action_warnings[-1]
                    entity.data = p_data

    elif action == 'enquiryStage':
        p = db.get(Patient, x.patient)
        require(p is not None, 'Enquiry record not found.', 404)
        p_data = dict(p.data or {})
        p_data['enquiry_stage'] = x.stage
        if x.lost_reason:
            p_data['lost_reason'] = x.lost_reason
        if x.stage == 'Registered':
            p_data['status'] = 'Active'
            p.status = 'Active'
            if not p_data.get('patient_id', '').startswith('PT-'):
                p_count = db.scalar(select(func.count(Patient.id))) or 0
                p_data['patient_id'] = f"PT-{p_count + 1:04d}"
        elif x.stage == 'Lost':
            p_data['status'] = 'Lost'
            p.status = 'Lost'
        p.data = dict(p_data)
        from sqlalchemy.orm.attributes import flag_modified
        flag_modified(p, 'data')
        entity = p

    elif action == 'enquiryConvert':
        p = db.get(Patient, x.patient)
        require(p is not None, 'Patient not found.', 404)
        p_data = dict(p.data or {})
        p_count = db.scalar(select(func.count(Patient.id))) or 0
        p_code = f"PT-{p_count + 1:04d}"
        p_data['patient_id'] = p_code
        p_data['status'] = 'Active'
        p_data['care_setting'] = 'OPD'
        p_data['current_care_setting'] = 'OP'
        p_data['recommended_care_setting'] = 'OP'
        p_data['workflow_stage'] = WorkflowStage.AWAITING_CONSULTATION.value
        p_data['admission_status'] = 'Not Admitted'
        p_data['care_plan_status'] = 'Pending'
        p_data['therapy_status'] = 'Pending'
        p_data['financial_status'] = 'Pending'
        p_data['followup_status'] = 'None'
        p_data['converted_at'] = now().isoformat()
        p_data['converted_by'] = actor.name

        p.patient_code = p_code
        p.status = 'Active'
        p.care_setting = 'OPD'
        p.current_care_setting = 'OP'
        p.recommended_care_setting = 'OP'
        p.clinical_stage = WorkflowStage.AWAITING_CONSULTATION.value
        p.admission_status = 'Not Admitted'
        p.care_plan_status = 'Pending'
        p.therapy_status = 'Pending'
        p.financial_status = 'Pending'
        p.followup_status = 'None'

        ep = get_or_create_active_episode(db, p.id, actor_id=actor.id)
        p.active_episode_id = ep.id
        p_data['active_episode_id'] = ep.id
        p_data['active_episode_code'] = ep.episode_code
        p_data['workflow_stage'] = ep.workflow_stage
        p.data = p_data
        entity = p

    elif action == 'patientUpdate':
        p = db.get(Patient, pid)
        require(p, 'Patient not found.')
        if x.name is not None:
            p.name = x.name
        if x.phone is not None:
            if x.phone != p.phone:
                dup_phone = db.scalar(select(Patient.id).where(Patient.phone == x.phone, Patient.id != p.id).limit(1))
                require(not dup_phone, f'Phone number {x.phone} is already registered to another patient.', 409)
            p.phone = x.phone
        if getattr(x, 'aadhaar_number', None) is not None or 'aadhaar_number' in data:
            up_aadhaar_raw = str(getattr(x, 'aadhaar_number', '') or data.get('aadhaar_number') or '').strip()
            up_clean_aadhaar = re.sub(r'\D', '', up_aadhaar_raw)
            if up_clean_aadhaar:
                require(len(up_clean_aadhaar) == 12, 'Aadhaar number must be exactly 12 digits.', 422)
                dup_aadhaar = db.scalar(
                    select(Patient).where(
                        Patient.id != pid,
                        Patient.aadhaar_number == up_clean_aadhaar
                    ).limit(1)
                )
                if dup_aadhaar:
                    require(False, f'Aadhaar number {up_clean_aadhaar} is already registered to another patient ({dup_aadhaar.name}).', 409)
                p.aadhaar_number = up_clean_aadhaar
            else:
                p.aadhaar_number = None
        updated_data = dict(p.data or {})
        for field, val in data.items():
            if field not in ('patient', 'name', 'phone') and val is not None:
                updated_data[field] = val
        if 'care_setting' in data and data['care_setting']:
            req_cs = str(data['care_setting']).strip()
            has_active_adm = db.scalar(select(Admission.id).where(Admission.patient == pid, Admission.status == 'Active')) is not None
            if 'ip' in req_cs.lower() or 'inpatient' in req_cs.lower():
                require(has_active_adm, 'Inpatient (IPD) care setting requires an active bed admission.', 409)
                new_cs = 'IPD'
                new_cur = 'IP'
            elif 'home' in req_cs.lower():
                require(not has_active_adm, 'Discharge active inpatient admission before changing care setting to Home.', 409)
                new_cs = 'Home'
                new_cur = 'Home'
            else:
                require(not has_active_adm, 'Discharge active inpatient admission before changing care setting to OPD.', 409)
                new_cs = 'OPD'
                new_cur = 'OP'
            if p.care_setting and p.care_setting != new_cs:
                hist = list(updated_data.get('setting_transitions') or [])
                hist.append({
                    'from': p.care_setting,
                    'to': new_cs,
                    'at': now().strftime('%d %b %Y, %I:%M %p'),
                    'date': today(),
                    'time': now().strftime('%I:%M %p'),
                    'source': 'Patient Record Update',
                    'by': actor.name
                })
                updated_data['setting_transitions'] = hist
            p.care_setting = new_cs
            p.current_care_setting = new_cur
            updated_data['care_setting'] = new_cs
            updated_data['current_care_setting'] = new_cur
        # Synchronize gender across column and data JSON
        gender_val = data.get('gender') or data.get('sex')
        if gender_val is not None:
            p.gender = str(gender_val)
            updated_data['gender'] = str(gender_val)
            updated_data['sex'] = str(gender_val)

        # Synchronize age and dob
        if data.get('dob'):
            try:
                p.dob = datetime.strptime(str(data['dob']), '%Y-%m-%d').date()
            except Exception:
                pass
            updated_data['dob'] = str(data['dob'])

        if data.get('age') is not None:
            try:
                updated_data['age'] = int(data['age'])
            except (ValueError, TypeError):
                pass

        if 'concern' in data or 'presenting_complaint' in data:
            con_val = data.get('concern') or data.get('presenting_complaint') or ''
            updated_data['concern'] = con_val
            updated_data['presenting_complaint'] = con_val
        if 'referral_source' in data and data['referral_source'] == 'Self / Walk-in':
            if not data.get('referring_doctor'):
                updated_data.pop('referring_doctor', None)
            if not data.get('referral_center'):
                updated_data.pop('referral_center', None)
            if not data.get('referral_date'):
                updated_data.pop('referral_date', None)
        updated_data['lastModified'] = now().isoformat()
        updated_data['lastModifiedBy'] = actor.name
        p.data = updated_data
        entity = p

    elif action == 'assessment':
        require(actor.role in ('clinical_lead', 'therapist', 'admin', 'super_admin', 'SUPER_ADMIN', 'reception'), 'Unauthorized staff cannot record clinical assessments.', 403)
        aid = data.get('assessment_id')
        entity = None
        req_status = data.get('status', 'Draft')

        # Treatment consent: ensure recorded so staff/admin are never blocked
        consent_patient = db.get(Patient, pid)
        if consent_patient and not has_treatment_consent(consent_patient):
            pdx = dict(consent_patient.data or {})
            recs = list(pdx.get('consent_records') or [])
            recs.append(consent_record('treatment', 'given', actor, 'initial_assessment',
                                       given_by=data.get('treatment_consent_by') or 'Patient',
                                       given_by_name=(data.get('treatment_consent_person') or '').strip(),
                                       assessment_id=aid or ''))
            pdx['consent_records'] = recs
            consent_patient.data = pdx

        signing_now = req_status == 'Signed' or data.get('doctor_action') == 'approve' or data.get('signed') is True
        prior_ast = db.get(Assessment, aid) if aid else None
        ast_type = data.get('assessment_type') or 'Initial assessment'
        if prior_ast and ast_type == 'Initial':      # schema default: fall back to the stored type
            ast_type = (prior_ast.data or {}).get('assessment_type') or ast_type

        # Check role permission for signing
        is_doctor_or_lead = actor.role in ('clinical_lead', 'admin', 'super_admin', 'SUPER_ADMIN', 'doctor') or 'doctor' in str(actor.role).lower()
        if req_status == 'Signed' or data.get('doctor_action') == 'approve' or data.get('signed') is True:
            require(is_doctor_or_lead, 'Only an authorized doctor or clinical lead may sign and finalize an assessment.', 403)

        ep = get_or_create_active_episode(db, pid, actor_id=actor.id)

        if aid:
            existing = db.get(Assessment, aid)
            if existing:
                require(existing.patient == pid, 'Patient mismatch on assessment update.')
                existing_data = dict(existing.data or {})
                
                # Check locked record
                if existing_data.get('status') == 'Signed' and not data.get('amendment'):
                    require(False, 'This clinical assessment is signed and locked. Edits must be added as an addendum.', 400)

                if data.get('amendment'):
                    amends = list(existing_data.get('amendments') or [])
                    amends.append({
                        'author': actor.name,
                        'author_role': actor.role,
                        'date': today(),
                        'time': now().strftime('%H:%M'),
                        'text': data['amendment']
                    })
                    existing_data['amendments'] = amends
                else:
                    nested_data = data.get('data') if isinstance(data.get('data'), dict) else {}
                    for k, v in nested_data.items():
                        if v is not None:
                            existing_data[k] = v
                    for k, v in data.items():
                        if k not in ('patient', 'assessment_id', 'data') and v is not None:
                            existing_data[k] = v
                    
                    if data.get('doctor_action') == 'approve' or req_status == 'Signed':
                        existing_data['status'] = 'Signed'
                        existing_data['signed_by'] = actor.name
                        existing_data['signed_at'] = now().strftime('%d %b %Y, %H:%M')
                    elif data.get('doctor_action') == 'return':
                        existing_data['status'] = 'Returned'
                        existing_data['review_comments'] = data.get('review_comments', '')

                existing.data = existing_data
                existing.status = existing_data.get('status', 'Draft')
                existing.diagnosis = existing_data.get('provisional_diagnosis') or existing_data.get('diagnosis') or existing.diagnosis
                existing.care_setting = existing_data.get('recommended_care_setting') or existing_data.get('care_setting') or existing.care_setting
                if existing_data.get('signed_by'):
                    existing.signed_by = existing_data['signed_by']
                    existing.signed_at = now()
                existing.episode_id = ep.id
                entity = existing
        
        if not entity:
            ast_count = db.scalar(select(func.count(Assessment.id))) or 0
            as_code = f"AS-{ast_count + 1:04d}"
            nested_data = data.get('data') if isinstance(data.get('data'), dict) else {}
            vas_val = data.get('vas_score')
            if vas_val is None or str(vas_val).strip() == '':
                vas_val = nested_data.get('vas_score') or data.get('pain_score') or nested_data.get('pain_score')
            
            ast_data = {
                **nested_data,
                **data,
                'assessment_id': as_code,
                'date': data.get('assessment_date') or nested_data.get('date') or today(),
                'clinician': actor.name,
                'clinician_role': actor.role,
                'status': req_status
            }
            if vas_val is not None and str(vas_val).strip() != '':
                ast_data['vas_score'] = vas_val
                ast_data['pain_score'] = vas_val

            if req_status == 'Signed':
                ast_data['signed_by'] = actor.name
                ast_data['signed_at'] = now().strftime('%d %b %Y, %H:%M')

            entity = Assessment(
                patient=pid,
                episode_id=ep.id,
                author=actor.id,
                assessment_code=as_code,
                status=ast_data['status'],
                diagnosis=ast_data.get('provisional_diagnosis') or ast_data.get('diagnosis') or '',
                care_setting=ast_data.get('recommended_care_setting') or ast_data.get('care_setting') or 'OPD',
                signed_by=ast_data.get('signed_by'),
                signed_at=now() if req_status == 'Signed' else None,
                data=ast_data
            )
            db.add(entity)
            db.flush()
            if getattr(x, 'fee', 0) > 0:
                charge(db, pid, x.fee, 'Physiotherapy clinical assessment', 'assessment:' + entity.id, actor)

        # Update episode workflow stage if assessment is signed
        if req_status == 'Signed' or data.get('doctor_action') == 'approve' or data.get('signed') is True:
            update_episode_stage(db, ep, WorkflowStage.CARE_PLAN_PENDING.value, actor.name, reason='Clinical assessment signed by doctor')

        # Update patient record with diagnosis, setting and pain score
        p_rec = db.get(Patient, pid)
        if p_rec:
            p_data = dict(p_rec.data or {})
            if entity.diagnosis:
                p_data['diagnosis'] = entity.diagnosis
            if entity.care_setting:
                stored_cs = {'OPD': 'OP', 'IPD': 'IP', 'Home': 'Home'}.get(normalize_care_setting(entity.care_setting), 'OP')
                p_data['recommended_care_setting'] = stored_cs
                p_rec.recommended_care_setting = stored_cs
            p_rec.clinical_stage = ep.workflow_stage
            p_data['workflow_stage'] = ep.workflow_stage
            p_data['active_episode_id'] = ep.id
            p_data['active_episode_code'] = ep.episode_code
            vas_to_save = entity.data.get('vas_score') or entity.data.get('pain_score')
            if vas_to_save is not None and str(vas_to_save).strip() != '':
                p_data['pain_score'] = str(vas_to_save)
                vitals = dict(p_data.get('vitals') or {})
                vitals['pain_score'] = str(vas_to_save)
                p_data['vitals'] = vitals
            p_rec.data = p_data

    elif action == 'plan':
        # Pre-condition: Must have a signed assessment
        signed_ast = db.scalar(select(Assessment).where(Assessment.patient == pid, Assessment.status == 'Signed').order_by(Assessment.created_at.desc()).limit(1))
        if not signed_ast:
            signed_ast = db.scalar(select(Assessment).where(Assessment.patient == pid).order_by(Assessment.created_at.desc()).limit(1))
            require(signed_ast is not None, 'Record an assessment first before creating a care plan.', 400)
            ast_data = dict(signed_ast.data or {})
            require(ast_data.get('status') == 'Signed' or signed_ast.status == 'Signed', 'Care plans can only be created from a finalized, signed clinical assessment.', 400)
        ast_data = dict(signed_ast.data or {})

        plan_id = data.get('plan_id')
        entity = None
        is_approval = data.get('approve_and_book') or data.get('status') == 'Active' or data.get('approved') is True

        # MANDATORY BUSINESS RULE 3: Only an authorized doctor/clinical lead can approve the clinical care plan & pathway
        is_doctor_or_lead = actor.role in ('clinical_lead', 'admin', 'super_admin', 'SUPER_ADMIN', 'doctor') or 'doctor' in str(actor.role).lower()
        if is_approval:
            require(is_doctor_or_lead, 'Only an authorized doctor or clinical lead may approve a rehabilitation care plan.', 403)

        ep = get_or_create_active_episode(db, pid, actor_id=actor.id)
        care_pw = {'OPD': 'OP', 'IPD': 'IP', 'Home': 'Home'}.get(
            normalize_care_setting(data.get('care_pathway') or data.get('care_setting') or 'OPD'),
            'OP',
        )

        if plan_id:
            existing = db.get(Plan, plan_id)
            if existing:
                require(existing.patient == pid, 'Patient mismatch on care plan update.')
                existing_data = dict(existing.data or {})
                # Save previous version in version history
                vers = list(existing_data.get('versions') or [])
                vers.append({
                    'version_number': existing_data.get('version_number', 1),
                    'snapshot': {k: v for k, v in existing_data.items() if k != 'versions'},
                    'updated_by': actor.name,
                    'updated_at': now().isoformat()
                })
                for k, v in data.items():
                    if k not in ('patient', 'plan_id') and v is not None:
                        existing_data[k] = v
                existing_data['version_number'] = existing_data.get('version_number', 1) + 1
                existing_data['versions'] = vers
                existing_data['care_pathway'] = care_pw
                if is_approval:
                    existing_data['status'] = 'Active'
                    existing_data['approved_by'] = actor.name
                    existing_data['approved_at'] = now().strftime('%d %b %Y, %H:%M')
                    existing.approved_by = actor.name
                    existing.status = 'Active'
                existing.version = existing_data['version_number']
                existing.episode_id = ep.id
                existing.signed_assessment_id = signed_ast.id
                existing.care_pathway = care_pw
                existing.data = existing_data
                entity = existing

        if not entity:
            c_count = db.scalar(select(func.count(Plan.id))) or 0
            cp_code = f"CP-{c_count + 1:04d}"
            plan_status = 'Active' if is_approval else data.get('status', 'Draft')
            plan_data = {
                **data,
                'care_plan_id': cp_code,
                'care_pathway': care_pw,
                'sessions_done': 0,
                'sessions_per_week': data.get('sessions_per_week', 3),
                'total_sessions': data.get('total_sessions', 12),
                'version_number': 1,
                'status': plan_status,
                'diagnosis': data.get('diagnosis') or ast_data.get('provisional_diagnosis') or ast_data.get('diagnosis') or ''
            }
            if is_approval:
                plan_data['approved_by'] = actor.name
                plan_data['approved_at'] = now().strftime('%d %b %Y, %H:%M')

            if plan_status == 'Active':
                for prev_plan in db.scalars(select(Plan).where(Plan.patient == pid, Plan.status == 'Active')):
                    prev_plan.status = 'Superseded'

            entity = Plan(
                patient=pid,
                episode_id=ep.id,
                signed_assessment_id=signed_ast.id,
                care_pathway=care_pw,
                author=actor.id,
                plan_code=cp_code,
                status=plan_status,
                diagnosis=plan_data['diagnosis'],
                care_setting=data.get('care_setting') or ('Inpatient' if care_pw == 'IP' else ('Home' if care_pw == 'Home' else 'OPD')),
                total_sessions=data.get('total_sessions', 12),
                sessions_done=0,
                version=1,
                approved_by=actor.name if is_approval else None,
                data=plan_data
            )
            db.add(entity)
            db.flush()

        # Update clinical workflow stage upon care plan approval
        if is_approval:
            ep.recommended_care_setting = care_pw
            pt = db.get(Patient, pid)
            p_dict = dict(pt.data or {}) if pt else {}
            if care_pw in ('IP', 'IPD', 'Inpatient'):
                # MANDATORY BUSINESS RULES 4 & 5: Inpatient recommended, but patient stays OP until admission!
                if pt:
                    pt.recommended_care_setting = 'IP'
                    pt.care_plan_status = 'Active'
                    p_dict['recommended_care_setting'] = 'IP'
                    p_dict['care_plan_status'] = 'Active'
                update_episode_stage(db, ep, WorkflowStage.AWAITING_ADMISSION.value, actor.name, reason='Inpatient care plan approved; awaiting admission')
            elif care_pw in ('Home', 'Home Visit'):
                if pt:
                    pt.recommended_care_setting = 'Home'
                    pt.current_care_setting = 'Home'
                    pt.care_setting = 'Home'
                    pt.care_plan_status = 'Active'
                    p_dict['recommended_care_setting'] = 'Home'
                    p_dict['current_care_setting'] = 'Home'
                    p_dict['care_setting'] = 'Home'
                    p_dict['care_plan_status'] = 'Active'
                ep.current_care_setting = 'Home'
                update_episode_stage(db, ep, WorkflowStage.HOME_VISIT_SETUP.value, actor.name, reason='Home visit care plan approved; awaiting scheduling')
            else: # OP
                if pt:
                    pt.recommended_care_setting = 'OP'
                    pt.current_care_setting = 'OP'
                    pt.care_setting = 'OPD'
                    pt.care_plan_status = 'Active'
                    p_dict['recommended_care_setting'] = 'OP'
                    p_dict['current_care_setting'] = 'OP'
                    p_dict['care_setting'] = 'OPD'
                    p_dict['care_plan_status'] = 'Active'
                ep.current_care_setting = 'OP'
                update_episode_stage(db, ep, WorkflowStage.ACTIVE_REHABILITATION.value, actor.name, reason='Outpatient care plan approved; ready for scheduling')

            if pt:
                pt.clinical_stage = ep.workflow_stage
                p_dict['workflow_stage'] = ep.workflow_stage
                pt.data = p_dict

        # When Approved and Booked: create Cross-Module links
        if is_approval:
            # A. Cost estimate in Billing (Invoice)
            inv_count = db.scalar(select(func.count(Invoice.id))) or 0
            inv_code = f"INV-{inv_count + 1:04d}"
            pkg_rate = data.get('fee_per_session', 80000)
            tot_sess = data.get('total_sessions', 12)
            est_subtotal = tot_sess * pkg_rate
            pkg_disc = data.get('package_discount', data.get('discount', 0))
            ins_cover = data.get('insurance_cover', 0)
            est_total = max(0, est_subtotal - (est_subtotal * pkg_disc // 100))
            pat_pay = max(0, est_total - ins_cover)

            inv = Invoice(
                patient=pid,
                care_plan_id=entity.id,
                date=today(),
                total=pat_pay,
                paid_amount=0,
                status='Unpaid',
                data={
                    'invoice_id': inv_code,
                    'care_plan_id': entity.id,
                    'care_plan_code': entity.plan_code or entity.data.get('care_plan_id'),
                    'patient_id': pid,
                    'line_items': [
                        {
                            'id': f"LINE-{inv_count + 1}-01",
                            'description': f"Therapy Care Plan Package ({data.get('care_setting', 'OPD')})",
                            'sessions': tot_sess,
                            'rate': pkg_rate,
                            'amount': est_subtotal
                        }
                    ],
                    'subtotal': est_subtotal,
                    'discount': pkg_disc,
                    'insurance_cover': ins_cover,
                    'patient_payable': pat_pay,
                    'total': pat_pay,
                    'paid_amount': 0,
                    'status': 'Unpaid',
                    'estimate_status': 'Sent',
                    'created_at': now().isoformat()
                }
            )
            db.add(inv)
            db.flush()
            if pat_pay > 0:
                charge(db, pid, pat_pay, f"Care Plan Package ({entity.plan_code or 'CP'})", f"invoice:{inv.id}", actor)

            # B. Care plan approved: Place into Scheduling Worklist (Awaiting Scheduling) for manual session allocation
            if pt:
                pt.therapy_status = 'Awaiting Scheduling'
                p_dict['therapy_status'] = 'Awaiting Scheduling'
                pt.data = p_dict

            # C. If Home Visit care setting, schedule initial home visit record
            plan_cs = entity.care_setting or (entity.data or {}).get('care_setting') or care_pw or 'OPD'
            if plan_cs in ('Home', 'Home Visit'):
                therapist_id = data.get('therapist') or data.get('assigned_therapist') or (actor.id if actor.role == 'therapist' else (db.scalar(select(User.id).where(User.role == 'therapist', User.active == True).limit(1)) or actor.id))
                hv_count = db.scalar(select(func.count(Command.id))) or 0
                db.add(Command(
                    actor=actor.id,
                    action='homeVisitCreate',
                    payload={
                        'patient': pid,
                        'care_plan_id': entity.id,
                        'therapist': therapist_id,
                        'visit_date': (date.today() + timedelta(days=1)).isoformat(),
                        'status': 'Scheduled',
                        'notes': f"Initial Home Visit for Care Plan {entity.plan_code or entity.id}"
                    }
                ))

    elif action == 'schedulePlanSessions':
        plan_id = getattr(x, 'plan', None) or data.get('plan_id')
        plan = db.get(Plan, plan_id)
        require(plan is not None, 'Care plan not found.', 404)
        pid = plan.patient

        total = plan.total_sessions or (plan.data or {}).get('total_sessions') or 12
        done = plan.sessions_done or (plan.data or {}).get('sessions_done') or 0
        already_booked = db.scalar(select(func.count(Appointment.id)).where(
            Appointment.plan == plan.id,
            Appointment.status.in_(['Scheduled', 'Booked', 'Arrived', 'Waiting', 'In session', 'In Progress'])
        )) or 0
        needed = max(0, total - done - already_booked)

        if needed == 0:
            return {'id': plan.id, 'status': 'completed', 'scheduled_count': 0, 'message': 'All sessions for this plan are already scheduled or completed.'}

        start_d_str = str(data.get('start_date') or '').strip()
        try:
            start_d = date.fromisoformat(start_d_str) if start_d_str else (date.today() + timedelta(days=1))
        except Exception:
            start_d = date.today() + timedelta(days=1)
        if start_d < date.today():
            start_d = date.today() + timedelta(days=1)

        time_slot = str(data.get('time') or '10:00').strip()
        therapist_id = data.get('therapist') or (actor.id if actor.role == 'therapist' else (db.scalar(select(User.id).where(User.role == 'therapist', User.active == True).limit(1)) or actor.id))
        c_setting = plan.care_setting or (plan.data or {}).get('care_setting') or 'OPD'
        room_name = data.get('room') or ('Bedside' if c_setting == 'IPD' else ('Home visit' if c_setting == 'Home' else 'Therapy 1'))
        duration = int(data.get('duration') or 45)
        per_week = int(data.get('sessions_per_week') or (plan.data or {}).get('sessions_per_week') or 3)
        interval = max(1, 7 // per_week) if per_week in (1, 2, 3) else 2

        ep = get_or_create_active_episode(db, pid, actor_id=actor.id)
        ep_id = ep.id if ep else None

        cur_d = start_d
        scheduled_count = 0
        custom_slots = data.get('slots')
        if isinstance(custom_slots, str):
            try:
                custom_slots = json.loads(custom_slots)
            except Exception:
                custom_slots = None

        if isinstance(custom_slots, list) and len(custom_slots) > 0:
            for sl in custom_slots:
                sl_date = str(sl.get('date') or '').strip()
                sl_time = str(sl.get('time') or '10:00').strip()
                sl_th = sl.get('therapist') or therapist_id
                sl_rm = sl.get('room') or room_name
                sl_dur = int(sl.get('duration') or duration)
                if sl_date:
                    db.add(Appointment(
                        patient=pid,
                        plan=plan.id,
                        episode_id=ep_id,
                        therapist=sl_th,
                        date=sl_date,
                        time=sl_time,
                        duration=sl_dur,
                        room=sl_rm,
                        purpose='Therapy session',
                        status='Scheduled'
                    ))
                    scheduled_count += 1
        else:
            loop_guard = 0
            while scheduled_count < needed and loop_guard < 120:
                loop_guard += 1
                if cur_d.weekday() != 6:
                    patient_clash = db.scalar(select(Appointment.id).where(
                        Appointment.patient == pid,
                        Appointment.date == cur_d.isoformat(),
                        Appointment.status.not_in(['Cancelled', 'No-show'])
                    ))
                    therapist_clash = db.scalar(select(Appointment.id).where(
                        Appointment.date == cur_d.isoformat(),
                        Appointment.time == time_slot,
                        Appointment.therapist == therapist_id,
                        Appointment.status.not_in(['Cancelled', 'No-show'])
                    ))
                    if not patient_clash and not therapist_clash:
                        db.add(Appointment(
                            patient=pid,
                            plan=plan.id,
                            therapist=therapist_id,
                            date=cur_d.isoformat(),
                            time=time_slot,
                            duration=duration,
                            room=room_name,
                            purpose='Therapy session',
                            status='Scheduled'
                        ))
                        scheduled_count += 1
                cur_d += timedelta(days=interval)

        # Update clinical workflow and therapy status upon manual scheduling
        pt = db.get(Patient, pid)
        if pt:
            pt.therapy_status = 'Scheduled'
            p_dict = dict(pt.data or {})
            p_dict['therapy_status'] = 'Scheduled'
            pt.data = p_dict
        ep = get_or_create_active_episode(db, pid, actor_id=actor.id)
        if ep:
            update_episode_stage(db, ep, WorkflowStage.ACTIVE_REHABILITATION.value, actor.name, reason='Care plan sessions manually allocated and scheduled')
            if pt:
                pt.clinical_stage = ep.workflow_stage
                p_dict = dict(pt.data or {})
                p_dict['workflow_stage'] = ep.workflow_stage
                pt.data = p_dict

        db.flush()
        entity = plan

    elif action == 'admit':
        settings = db.get(Settings, 1)
        require(settings and settings.data.get('bedPolicyConfirmed'), 'Administrator must confirm overnight-bed and tariff policy in Settings.')
        raw_start = getattr(x, 'start', None) or getattr(x, 'date', None)
        if raw_start is None or raw_start == '':
            admit_start = now().date()
        elif isinstance(raw_start, datetime):
            admit_start = raw_start.date()
        elif isinstance(raw_start, date):
            admit_start = raw_start
        else:
            admit_start = date.fromisoformat(str(raw_start).strip())
        admit_start_str = admit_start.isoformat()
        require(admit_start_str <= today(), 'Admission date cannot be in the future.')

        # Guard against duplicate active admissions before checking plan/bed details
        require(
            not db.scalar(select(Admission.id).where(Admission.status == 'Active', Admission.patient == pid)),
            'Patient already has an active admission. Discharge the current admission before creating another.',
            409,
        )

        # Mandatory Clinical Rule: Inpatient admission requires an approved Inpatient Care Plan on active episode
        ep = get_or_create_active_episode(db, pid, actor_id=actor.id)
        approved_ip_plan = db.scalar(select(Plan).where(
            Plan.patient == pid,
            Plan.status == 'Active',
            or_(Plan.care_setting.in_(['Inpatient', 'IPD', 'IP']), Plan.care_pathway == 'IP')
        ).order_by(Plan.created_at.desc()).limit(1))
        require(approved_ip_plan is not None, "Inpatient admission requires an approved Inpatient Care Plan.", 400)

        bed = db.get(Bed, x.bed)
        require(bed and bed.status == 'Ready', f"Bed is not ready (current status: {getattr(bed, 'status', 'None')}). It must be in Ready status before admission.", 409)
        if actor.role == 'nurse':
            wards = get_nurse_wards(db, actor)
            require(bed.room in wards, 'You are not assigned to the ward for this bed.', 403)
        require(not db.scalar(select(Admission.id).where(Admission.status == 'Active', Admission.bed == x.bed)), 'Bed is occupied.', 409)

        req_doc = str(data.get('admitting_doctor') or '').strip()
        doc_user = None
        if req_doc:
            doc_user = db.get(User, req_doc)
            if not doc_user:
                doc_user = db.scalar(select(User).where(User.name == req_doc).limit(1))
            require(
                doc_user is not None and bool(doc_user.active) and doc_user.role in ('clinical_lead', 'doctor'),
                'Admitting doctor must be an active Doctor or Clinical Lead.',
                422,
            )
        else:
            if actor.role in ('clinical_lead', 'doctor'):
                doc_user = actor
            else:
                doc_user = db.scalar(
                    select(User).where(User.role.in_(['clinical_lead', 'doctor']), User.active == True).limit(1)
                )
        admitting_doc_id = doc_user.id if doc_user else ''
        admitting_doc_name = doc_user.name if doc_user else actor.name

        adm_count = db.scalar(select(func.count(Admission.id))) or 0
        adm_code = f"ADM-{adm_count + 1:04d}"
        while db.scalar(select(Admission.id).where(Admission.admission_code == adm_code)):
            adm_count += 1
            adm_code = f"ADM-{adm_count + 1:04d}"
        adm_id = uid()
        entity = Admission(
            id=adm_id,
            patient=pid,
            episode_id=ep.id,
            bed=x.bed,
            status='Active',
            admission_code=adm_code,
            data={
                **data,
                'start': admit_start_str,
                'admission_id': adm_code,
                'admission_code': adm_code,
                'care_plan_id': approved_ip_plan.id,
                'admit_date': admit_start_str,
                'admitting_doctor': admitting_doc_id or admitting_doc_name,
                'admitting_doctor_name': admitting_doc_name,
                'reason': data.get('reason', 'Inpatient rehabilitation'),
                'expected_stay': data.get('expected_stay', 7),
                'insurance_preauth': data.get('insurance_preauth', ''),
                'ward': bed.room
            }
        )
        pt = db.get(Patient, pid)
        p_dict = dict(pt.data or {}) if pt else {}
        if pt:
            prev_cs = pt.care_setting or p_dict.get('care_setting') or 'OPD'
            if 'IP' not in str(prev_cs).upper():
                hist = list(p_dict.get('setting_transitions') or [])
                hist.append({
                    'from': prev_cs,
                    'to': 'IPD',
                    'at': now().strftime('%d %b %Y, %I:%M %p'),
                    'date': admit_start_str,
                    'time': now().strftime('%I:%M %p'),
                    'source': 'Inpatient Bed Admission',
                    'adm_code': adm_code,
                    'by': actor.name
                })
                p_dict['setting_transitions'] = hist
            pt.current_care_setting = 'IP'
            pt.care_setting = 'IPD'
            pt.admission_status = 'Admitted'
            pt.status = 'Active'

        ep.current_care_setting = 'IP'
        ep.admission_status = 'Admitted'
        update_episode_stage(db, ep, WorkflowStage.ACTIVE_REHABILITATION.value, actor.name, reason=f"Inpatient admitted to {bed.room} bed {bed.id}")
        if pt:
            pt.clinical_stage = ep.workflow_stage
            p_dict['workflow_stage'] = ep.workflow_stage
            p_dict['current_care_setting'] = 'IP'
            p_dict['care_setting'] = 'IPD'
            p_dict['admission_status'] = 'Admitted'
            p_dict['status'] = 'Active'
            p_dict.pop('discharged_date', None)
            pt.data = p_dict
        charge(db, pid, x.rate, f'Inpatient admission deposit / day-1 ({bed.room} - {bed.id})', f'admission:{adm_id}', actor)

    elif action == 'book':
        appt_type = data.get('appointment_type') or ('consultation' if ('consult' in (data.get('purpose') or '').lower() or not x.plan) else 'therapy')
        ep = get_or_create_active_episode(db, pid, actor_id=actor.id)

        plan_id = None
        if appt_type == 'therapy' or ('therapy' in (data.get('purpose') or '').lower() and x.plan):
            plan = db.get(Plan, x.plan) if (x.plan and x.plan != 'auto') else None
            if not plan:
                plan = db.scalar(select(Plan).where(Plan.patient == pid, Plan.status == 'Active').order_by(Plan.created_at.desc()).limit(1))
            require(plan is not None and plan.status == 'Active', "Therapy appointments require an approved active care plan.", 400)
            plan_id = plan.id
        elif appt_type == 'consultation' or 'consult' in (data.get('purpose') or '').lower():
            # For doctor consultations: DO NOT create a dummy care plan!
            plan_id = None
            if ep.workflow_stage == WorkflowStage.AWAITING_CONSULTATION.value:
                update_episode_stage(db, ep, WorkflowStage.CONSULTATION_SCHEDULED.value, actor.name, reason="Consultation appointment booked")
                pt = db.get(Patient, pid)
                if pt:
                    pt.clinical_stage = ep.workflow_stage
                    p_dict = dict(pt.data or {})
                    p_dict['workflow_stage'] = ep.workflow_stage
                    pt.data = p_dict

        x.plan = plan_id
        data['plan'] = plan_id
        therapist = db.get(User, x.therapist)
        require(therapist and therapist.active and (therapist.role in {'therapist', 'clinical_lead', 'doctor'} or 'therap' in str(therapist.role).lower() or 'doctor' in str(therapist.role).lower() or 'physio' in str(therapist.role).lower()), 'Select an active clinician.')
        hrms_emp = db.scalar(select(HrmsEmployee).where(HrmsEmployee.user_id == therapist.id))
        if hrms_emp:
            hrms_sh = db.scalar(select(HrmsShift).where(HrmsShift.employee_id == hrms_emp.id, HrmsShift.date == data['date']))
            if hrms_sh and (hrms_sh.status in {'Off', 'On Leave'} or hrms_sh.shift_code == 'Off'):
                require(False, f"{therapist.name} is marked {hrms_sh.status} in HRMS on {data['date']}.", 409)
            on_lv = db.scalar(
                select(HrmsLeaveRequest).where(
                    HrmsLeaveRequest.employee_id == hrms_emp.id,
                    HrmsLeaveRequest.status == 'Approved',
                    HrmsLeaveRequest.start_date <= data['date'],
                    HrmsLeaveRequest.end_date >= data['date'],
                )
            )
            if on_lv:
                require(False, f"{therapist.name} has approved leave on {data['date']}.", 409)
        t_val = x.time
        if isinstance(t_val, str):
            parts = [int(p) for p in t_val.split(':')]
            t_val = dt_time(parts[0], parts[1])
        start = t_val.hour * 60 + t_val.minute
        require(t_val.second == 0 and start + x.duration <= 1440, 'Invalid session time.')

        for a in db.scalars(select(Appointment).where(Appointment.date == data['date'], Appointment.status.not_in(['Cancelled', 'No-show']))):
            other = int(a.time[:2]) * 60 + int(a.time[3:])
            if start < other + a.duration and other < start + x.duration:
                if a.patient == pid:
                    require(False, f"Patient already has an active session scheduled at {a.time}. Please choose another time.", 409)
                if a.therapist == x.therapist:
                    th_title = therapist.name if therapist else "Selected clinician"
                    require(False, f"{th_title} already has an active session scheduled at {a.time}. A clinician can only treat one patient at a time. Please choose another time or clinician.", 409)

        # Multi-bed room vacancy check: only conflict if all beds in this room are occupied
        if x.room not in {'Bedside', 'Home visit'}:
            room_beds = db.scalars(select(Bed).where(Bed.room == x.room)).all()
            room_cap = len(room_beds) if room_beds else 1
            overlapping_room_appts = [
                a for a in db.scalars(select(Appointment).where(
                    Appointment.date == data['date'],
                    Appointment.room == x.room,
                    Appointment.status.not_in(['Cancelled', 'No-show'])
                )).all()
                if start < (int(a.time[:2]) * 60 + int(a.time[3:])) + a.duration and (int(a.time[:2]) * 60 + int(a.time[3:])) < start + x.duration
            ]
            require(len(overlapping_room_appts) < room_cap, f"All {room_cap} bed vacancies in '{x.room}' are occupied at {t_val.strftime('%H:%M')}. Please choose another room or time.", 409)
        
        appt_dict = {k: v for k, v in data.items() if k in {'patient', 'plan', 'therapist', 'date', 'duration', 'room', 'purpose'}}
        entity = Appointment(**appt_dict, episode_id=ep.id, appointment_type=appt_type, time=t_val.strftime('%H:%M'), status='Scheduled')

        # Auto-assign clinician to patient care team if patient has no active assignment
        has_asg = db.scalar(select(PatientAssignment).where(
            PatientAssignment.patient == pid,
            or_(PatientAssignment.end_date == None, PatientAssignment.end_date >= data['date'])
        ))
        if not has_asg:
            db.add(PatientAssignment(
                patient=pid,
                staff=x.therapist,
                role=therapist.role,
                start_date=data['date'],
                assigned_by=actor.id
            ))

    elif action in {'status', 'complete'}:
        a = db.get(Appointment, x.appointment)
        require(a is not None, 'Appointment not found.')
        if pid:
            require(a.patient == pid, 'Appointment does not belong to specified patient.')
        if actor.role == 'therapist':
            require(a.therapist == actor.id, 'Only the assigned therapist may document this session.', 403)
        if action == 'status':
            a.status = x.status
            entity = a
        else:
            fee_paise = int(getattr(x, 'fee', 0) or data.get('fee') or 75000)
            entity = complete_therapy_session(db, a, data, actor, fee_paise)

    elif action == 'review':
        plan = db.get(Plan, x.plan)
        require(plan and plan.patient == pid, 'Care plan not found.')
        rv_count = db.scalar(select(func.count(Review.id))) or 0
        rv_code = f"RV-{rv_count + 1:04d}"
        decision = data.get('decision', 'Continue')
        
        if decision == 'Ready for discharge':
            plan.status = 'Completed'
        elif decision == 'Change plan':
            pass
        else:
            plan.status = 'Active'

        if data.get('revised_sessions'):
            plan.total_sessions = int(data['revised_sessions'])

        p_dict = dict(plan.data or {})
        if data.get('nextReview'):
            p_dict['next_review'] = str(data['nextReview'])
        if data.get('goals_status'):
            p_dict['goals_status'] = data['goals_status']
        plan.data = p_dict

        entity = Review(
            patient=pid,
            author=actor.id,
            plan=x.plan,
            review_code=rv_code,
            decision=decision,
            functional_score=int(data.get('functional_score', 0) or 0) if str(data.get('functional_score', '')).isdigit() else None,
            data={
                **data,
                'review_id': rv_code,
                'review_code': rv_code,
                'date': today(),
                'reviewer': actor.name,
                'decision': decision,
                'pain_score': data.get('pain_score'),
                'rom': data.get('rom'),
                'strength': data.get('strength'),
                'functional_score': data.get('functional_score'),
                'revised_sessions': data.get('revised_sessions'),
                'notes': data.get('notes') or data.get('observation') or '',
            }
        )

    elif action == 'exercise':
        ex_id = data.get('id')
        if ex_id:
            ex = db.get(Exercise, ex_id)
            require(ex, 'Exercise not found.')
            ex.name = x.name
            ex.body_area = x.body_area
            ex.instructions = x.instructions
            ex.media_url = x.media_url
            ex.default_sets = x.default_sets
            ex.default_reps = x.default_reps
            entity = ex
        else:
            entity = Exercise(
                name=x.name,
                body_area=x.body_area,
                instructions=x.instructions,
                media_url=x.media_url,
                default_sets=x.default_sets,
                default_reps=x.default_reps,
                data={'created_by': actor.name, 'created_at': today()}
            )

    elif action == 'homeVisitCreate':
        ep = get_or_create_active_episode(db, pid, actor_id=actor.id)
        hv_count = db.scalar(select(func.count(HomeVisit.id))) or 0
        hv_code = f"HV-{hv_count + 1:04d}"
        entity = HomeVisit(
            patient=pid,
            episode_id=ep.id,
            care_plan_id=data.get('care_plan_id'),
            therapist=x.therapist or actor.id,
            date=str(data['date']),
            address=x.address,
            travel_time=x.travel_time,
            status='Scheduled',
            author=actor.id,
            data={**data, 'visit_id': hv_code, 'status': 'Scheduled'}
        )

    elif action == 'homeVisitComplete':
        hv = db.get(HomeVisit, x.visit_id)
        require(hv is not None, 'Home visit not found.', 404)
        hv.status = 'Completed'
        hv_data = dict(hv.data or {})
        hv_data['status'] = 'Completed'
        if x.checkin_time: hv.checkin_time = x.checkin_time; hv_data['checkin_time'] = x.checkin_time
        if x.checkout_time: hv.checkout_time = x.checkout_time; hv_data['checkout_time'] = x.checkout_time
        if x.notes: hv_data['notes'] = x.notes
        if x.exercises_taught: hv_data['exercises_taught'] = x.exercises_taught
        hv.data = hv_data
        entity = hv

        # Increment plan sessions and record progress
        plan = db.get(Plan, hv.care_plan_id) if hv.care_plan_id else None
        if plan:
            plan.sessions_done = (plan.sessions_done or 0) + 1
            if plan.total_sessions and plan.sessions_done >= plan.total_sessions:
                plan.status = 'Completed'

        # Post visit and travel charges
        v_fee = hv_data.get('visit_fee', 150000)
        t_fee = hv_data.get('travel_charge', 30000)
        charge(db, hv.patient, v_fee, f'Home visit fee ({hv_data.get("visit_id", "HV")})', 'homevisit_fee:' + hv.id, actor)
        charge(db, hv.patient, t_fee, f'Home visit travel charge ({hv_data.get("visit_id", "HV")})', 'homevisit_travel:' + hv.id, actor)

        ep = get_or_create_active_episode(db, hv.patient, actor_id=actor.id)
        if plan and plan.total_sessions and plan.sessions_done >= plan.total_sessions:
            update_episode_stage(db, ep, WorkflowStage.CLINICAL_REVIEW_DUE.value, actor.name, reason="Home visit therapy series completed; clinical review due")
        else:
            update_episode_stage(db, ep, WorkflowStage.ACTIVE_REHABILITATION.value, actor.name, reason="Home visit therapy session completed")

    elif action == 'clinicalDischarge':
        entity = execute_clinical_discharge(db, pid, data, actor)

    elif action == 'invoiceCreate':
        inv_count = db.scalar(select(func.count(Invoice.id))) or 0
        inv_code = f"INV-{inv_count + 1:04d}"
        c_plan_id = data.get('care_plan_id') or None
        entity = Invoice(
            patient=pid,
            care_plan_id=c_plan_id,
            date=today(),
            total=x.total,
            paid_amount=0,
            status='Unpaid',
            insurance_claim_no=x.insurance_claim_no or None,
            insurance_status=x.insurance_status or 'None',
            data={**data, 'invoice_id': inv_code, 'status': 'Unpaid', 'created_at': now().isoformat()}
        )
        db.add(entity)
        db.flush()
        charge(db, pid, x.total, f'Invoice billed ({inv_code})', f'invoice:{entity.id}', actor)

    elif action == 'invoicePay':
        inv = db.get(Invoice, x.invoice_id)
        require(inv is not None, 'Invoice not found.', 404)
        inv.paid_amount += x.amount
        inv.status = 'Paid' if inv.paid_amount >= inv.total else 'Partial'
        inv_data = dict(inv.data or {})
        inv_data['status'] = inv.status
        inv_data['paid_amount'] = inv.paid_amount
        payments = list(inv_data.get('payments') or [])
        pmt_count = db.scalar(select(func.count(Payment.id))) or 0
        pay_ref = str(x.reference or '').strip()
        if not pay_ref or pay_ref.startswith('reg:'):
            ym = today().replace('-', '')[:6]
            pay_ref = f"REC-{ym}-{pmt_count + 1:04d}"
        payments.append({'amount': x.amount, 'method': x.method, 'reference': pay_ref, 'date': today(), 'author': actor.name})
        inv_data['payments'] = payments
        inv.data = inv_data
        entity = inv
        db.add(Payment(patient=inv.patient, date=today(), amount=x.amount, method=x.method, reference=pay_ref, author=actor.id))

    elif action == 'inventoryItem':
        itm_count = db.scalar(select(func.count(InventoryItem.id))) or 0
        entity = InventoryItem(
            name=x.name,
            category=x.category,
            serial_number=x.serial_number,
            quantity=x.quantity,
            reorder_level=x.reorder_level,
            unit_cost=x.unit_cost,
            supplier=x.supplier,
            last_service=x.last_service,
            next_service_due=x.next_service_due,
            status='In stock' if x.quantity > x.reorder_level else ('Low stock' if x.quantity > 0 else 'Out of stock'),
            data={**data, 'item_id': f"ITM-{itm_count + 1:04d}"}
        )

    elif action == 'inventoryUsage':
        itm = db.get(InventoryItem, x.item_id)
        require(itm is not None, 'Inventory item not found.', 404)
        require(itm.quantity >= x.quantity, f'Insufficient stock. Available: {itm.quantity}', 400)
        itm.quantity -= x.quantity
        itm.status = 'In stock' if itm.quantity > itm.reorder_level else ('Low stock' if itm.quantity > 0 else 'Out of stock')
        u_count = db.scalar(select(func.count(UsageLog.id))) or 0
        entity = UsageLog(
            item_id=itm.id,
            session_id=x.session_id,
            patient_id=x.patient_id,
            quantity=x.quantity,
            used_at=now(),
            data={**data, 'log_id': f"LOG-{u_count + 1:04d}", 'item_name': itm.name, 'user': actor.name}
        )

    elif action == 'therapyTemplateSave':
        setting = db.get(Settings, 1)
        if not setting:
            setting = Settings(id=1, data={})
            db.add(setting)
        s_data = dict(setting.data or {})
        templates = list(s_data.get('therapyTemplates') or [])
        tpl_id = f"TPL-{len(templates) + 1:04d}"
        templates.append({
            'id': tpl_id,
            'name': x.name,
            'description': x.description or '',
            'treatments': x.treatments or [],
            'exercises': x.exercises or [],
            'equipment': x.equipment or [],
            'created_by': actor.name,
            'created_at': today()
        })
        s_data['therapyTemplates'] = templates
        setting.data = s_data
        entity = setting

    elif action in ('pay', 'payment'):
        pmt_count = db.scalar(select(func.count(Payment.id))) or 0
        pay_ref = str(x.reference or '').strip()
        if not pay_ref or pay_ref.startswith('reg:'):
            ym = today().replace('-', '')[:6]
            pay_ref = f"REC-{ym}-{pmt_count + 1:04d}"
        require(not db.scalar(select(DayClose.id).where(DayClose.date == today(), DayClose.status == 'Closed')), 'Today is closed. Ask an administrator to resolve the accounting period before further receipts.')
        entity = Payment(patient=pid, date=today(), amount=x.amount, method=x.method, reference=pay_ref, author=actor.id)

    elif action == 'discharge':
        entity = execute_clinical_discharge(db, pid, data, actor)

    elif action == 'transferBed':
        a = db.get(Admission, x.admission)
        require(a and a.status == 'Active', 'Active admission not found.')
        pid = getattr(x, 'patient', None) or a.patient
        new_b = db.get(Bed, x.new_bed)
        require(new_b and new_b.status == 'Ready', 'New bed is not ready.')
        require(not db.scalar(select(Admission.id).where(Admission.status == 'Active', Admission.bed == x.new_bed)), 'New bed is already occupied.')
        old_b = db.get(Bed, a.bed)
        if old_b:
            old_b.status = 'Cleaning'
        a.bed = x.new_bed
        a_dict = dict(a.data or {})
        a_dict['transferred_at'] = today()
        a_dict['transfer_reason'] = getattr(x, 'reason', '') or data.get('reason', 'Ward re-assignment')
        a.data = a_dict
        entity = a

    elif action == 'followupAction':
        appt = db.get(Appointment, x.appointment)
        require(appt, 'Appointment not found.')
        if x.action_type == 'reschedule' and x.new_date:
            new_d = str(x.new_date)
            new_t = x.new_time.strftime('%H:%M') if x.new_time else appt.time
            th, tm = map(int, new_t.split(':'))
            start = th * 60 + tm
            for a in db.scalars(select(Appointment).where(Appointment.date == new_d, Appointment.id != appt.id, Appointment.status.not_in(['Cancelled', 'No-show']))):
                other = int(a.time[:2]) * 60 + int(a.time[3:])
                if start < other + a.duration and other < start + appt.duration:
                    if a.patient == appt.patient:
                        require(False, f"Patient already has an active session scheduled at {a.time} on {new_d}.", 409)
                    if a.therapist == appt.therapist:
                        require(False, f"Selected clinician already has an active session scheduled at {a.time} on {new_d}. A clinician can only treat one patient at a time.", 409)
            if appt.room not in {'Bedside', 'Home visit'}:
                room_beds = db.scalars(select(Bed).where(Bed.room == appt.room)).all()
                room_cap = len(room_beds) if room_beds else 1
                overlapping_room_appts = [
                    a for a in db.scalars(select(Appointment).where(
                        Appointment.date == new_d,
                        Appointment.id != appt.id,
                        Appointment.room == appt.room,
                        Appointment.status.not_in(['Cancelled', 'No-show'])
                    )).all()
                    if start < (int(a.time[:2]) * 60 + int(a.time[3:])) + a.duration and (int(a.time[:2]) * 60 + int(a.time[3:])) < start + appt.duration
                ]
                require(len(overlapping_room_appts) < room_cap, f"All {room_cap} bed vacancies in '{appt.room}' are occupied at {new_t} on {new_d}. Please choose another room or time.", 409)
            appt.date = new_d
            appt.time = new_t
            appt.status = 'Scheduled'
        elif x.action_type == 'complete':
            appt.status = 'Completed'
        entity = appt

    elif action == 'bedReady':
        entity = db.get(Bed, x.bed)
        require(entity and entity.status == 'Cleaning', 'Only a cleaning bed can be released.')
        entity.status = 'Ready' 

    elif action == 'roomBedConfigure':
        room_name = x.room.strip()
        target_cap = int(x.target_capacity)
        require(target_cap >= 1, 'Room vacancy capacity must be at least 1.')
        existing_beds = db.scalars(select(Bed).where(Bed.room == room_name).order_by(Bed.id)).all()
        cur_count = len(existing_beds)
        prefix = (x.prefix or '').strip()
        if not prefix:
            parts = room_name.split()
            if len(parts) >= 2 and parts[1].isdigit():
                prefix = f"T{parts[1]}" if 'therap' in parts[0].lower() else f"{parts[0][0].upper()}{parts[1]}"
            else:
                prefix = ''.join([p[0].upper() for p in parts[:2]]) or "B"

        if target_cap > cur_count:
            idx = 1
            added = 0
            needed = target_cap - cur_count
            while added < needed and idx <= 99:
                b_id = f"{prefix}-{idx:02d}"
                if not db.get(Bed, b_id):
                    db.add(Bed(id=b_id, room=room_name, status='Ready'))
                    added += 1
                idx += 1
        elif target_cap < cur_count:
            active_beds = set(db.scalars(select(Admission.bed).where(Admission.status == 'Active')).all())
            removable = [b for b in existing_beds if b.id not in active_beds and b.status == 'Ready']
            diff = cur_count - target_cap
            require(len(removable) >= diff, f"Cannot reduce capacity to {target_cap}. Some beds are currently occupied or in cleaning.")
            for b in removable[-diff:]:
                db.delete(b)
        db.flush()
        refreshed = db.scalars(select(Bed).where(Bed.room == room_name)).first()
        entity = refreshed or db.get(Bed, existing_beds[0].id if existing_beds else 'B-01')

    elif action == 'bedAdd':
        b_id = x.bed_id.strip()
        require(not db.get(Bed, b_id), f"Bed '{b_id}' already exists.")
        entity = Bed(id=b_id, room=x.room.strip(), status='Ready')
        db.add(entity)

    elif action == 'bedDelete':
        b_id = x.bed_id.strip()
        entity = db.get(Bed, b_id)
        require(entity, f"Bed '{b_id}' not found.")
        active_adm = db.scalar(select(Admission.id).where(Admission.bed == b_id, Admission.status == 'Active'))
        require(not active_adm, f"Bed '{b_id}' cannot be deleted because an active inpatient is currently admitted to it.")
        db.delete(entity) 

    elif action == 'settings':
        entity = db.get(Settings, 1)
        require(entity, 'Initialise the centre first.')
        entity.data = {**entity.data, **data}

    elif action == 'autoCorrectSettingsUpdate':
        require(actor.role in {'super_admin', 'admin'}, 'Only administrators can modify global auto-correction settings.')
        entity = db.get(Settings, 1)
        require(entity, 'Initialise the centre first.')
        existing_data = dict(entity.data or {})
        existing_data['auto_correct_settings'] = data
        entity.data = existing_data
        db.add(Audit(actor=actor.id, action='settings_update', entity_id='auto_correct'))

    elif action == 'closeDay':
        require(data['date'] <= today(), 'Cannot close a future day.')
        previous = db.scalar(select(DayClose).where(DayClose.date == data['date']))
        require(not previous or previous.status == 'Reopened', 'Date already closed.')
        expected = sum(p.amount for p in db.scalars(select(Payment).where(Payment.date == data['date'], Payment.method == 'Cash')))
        entity = previous or DayClose(date=data['date'])
        entity.counted = x.counted
        entity.expected = expected
        entity.variance = x.counted - expected
        entity.notes = x.notes
        entity.author = actor.id
        entity.status = 'Closed'

    elif action == 'reopenDay':
        closed = db.get(DayClose, x.close)
        require(closed and closed.status == 'Closed', 'Select a closed day.')
        entity = CloseReopening(close=closed.id, author=actor.id, reason=x.reason, snapshot=serialize(closed))
        closed.status = 'Reopened'

    elif action in {'signNote', 'amendNote'}:
        note = db.get(SessionNote, x.note)
        require(note and note.patient == pid, 'Treatment note not found.', 404)
        require(note.author == actor.id or actor.role in {'admin', 'super_admin', 'clinical_lead'}, 'Only the note author, clinical lead, or administrator may attest or amend it.', 403)
        if action == 'signNote':
            require(not db.scalar(select(NoteSignoff.id).where(NoteSignoff.note == note.id)), 'Note already signed off.')
            amendments = [serialize(a) for a in db.scalars(select(NoteAmendment).where(NoteAmendment.note == note.id).order_by(NoteAmendment.at, NoteAmendment.id))]
            fingerprint = hashlib.sha256(json.dumps({'note': serialize(note), 'amendments': amendments}, sort_keys=True).encode()).hexdigest()
            entity = NoteSignoff(note=note.id, author=actor.id, author_name=actor.name, content_hash=fingerprint)
        else:
            entity = NoteAmendment(note=note.id, author=actor.id, author_name=actor.name, reason=x.reason, correction=x.correction)

    elif action == 'user':
        require(not db.scalar(select(User.id).where(User.username == x.username.lower())), 'Username already exists.', 409)
        if x.role == 'super_admin' and actor.role != 'super_admin':
            raise HTTPException(403, 'Only Super Admin can create Super Admin accounts.')
        entity = User(
            id=uid(),
            username=x.username.lower(),
            name=x.name,
            role=x.role,
            password_hash=hasher.hash(x.password),
            must_change_password=x.must_change_password,
            active=getattr(x, 'active', True)
        )

    elif action == 'userUpdate':
        target = db.get(User, x.user_id)
        require(target is not None, 'User not found.', 404)
        # Users cannot change their own role
        if actor.id == target.id and x.role and x.role != actor.role:
            raise HTTPException(400, 'Users cannot change their own role.')
        # Privilege escalation prevention
        if x.role == 'super_admin' and actor.role != 'super_admin':
            raise HTTPException(403, 'Only Super Admin can assign the Super Admin role.')
        if target.role == 'super_admin' and actor.role != 'super_admin':
            raise HTTPException(403, 'Only Super Admin can modify a Super Admin account.')
        # Last active administrator / super_admin protection
        if target.role in ('super_admin', 'admin') and (x.active is False or (x.role and x.role not in ('super_admin', 'admin'))):
            other_active_admins = db.scalar(
                select(func.count(User.id)).where(User.role.in_(['super_admin', 'admin']), User.active == True, User.id != target.id)
            )
            require(other_active_admins > 0, 'Cannot deactivate or demote the last active administrator.', 409)
        if getattr(x, 'name', None):
            target.name = x.name
        if x.role:
            target.role = x.role
        if x.active is not None:
            target.active = x.active
        if getattr(x, 'password', None):
            target.password_hash = hasher.hash(x.password)
        revoke_user_sessions(db, target.id)
        linked_emp = db.scalar(select(HrmsEmployee).where(HrmsEmployee.user_id == target.id))
        if linked_emp:
            linked_emp.name = target.name
            if x.active is not None:
                linked_emp.status = 'Active' if target.active else 'Inactive'
        db.add(Audit(actor=actor.id, action='user_update', entity_id=target.id))
        entity = target

    elif action == 'userDelete':
        target = db.get(User, x.user_id)
        require(target is not None, 'User not found.', 404)
        require(target.role not in ('super_admin', 'admin') and target.username not in ('admin', 'superadmin'), 'Administrator accounts cannot be deleted.', 400)
        require(target.id != actor.id, 'You cannot delete your own account.', 400)
        revoke_user_sessions(db, target.id)
        
        db.execute(delete(WardAssignment).where((WardAssignment.staff == target.id) | (WardAssignment.assigned_by == target.id)))
        db.execute(delete(PatientAssignment).where((PatientAssignment.staff == target.id) | (PatientAssignment.assigned_by == target.id)))
        
        db.execute(update(Audit).where(Audit.actor == target.id).values(actor=actor.id))
        db.execute(update(Command).where(Command.actor == target.id).values(actor=actor.id))
        db.execute(update(Assessment).where(Assessment.author == target.id).values(author=actor.id))
        db.execute(update(Appointment).where(Appointment.therapist == target.id).values(therapist=actor.id))
        db.execute(update(SessionNote).where(SessionNote.author == target.id).values(author=actor.id))
        db.execute(update(NoteSignoff).where(NoteSignoff.author == target.id).values(author=actor.id))
        db.execute(update(NoteAmendment).where(NoteAmendment.author == target.id).values(author=actor.id))
        db.execute(update(Charge).where(Charge.author == target.id).values(author=actor.id))
        db.execute(update(Payment).where(Payment.author == target.id).values(author=actor.id))
        db.execute(update(DayClose).where(DayClose.author == target.id).values(author=actor.id))
        db.execute(update(NursingObservation).where(NursingObservation.author == target.id).values(author=actor.id))
        db.execute(update(NursingTask).where(NursingTask.created_by == target.id).values(created_by=actor.id))
        db.execute(update(NursingTask).where(NursingTask.assigned_to == target.id).values(assigned_to=None))
        db.execute(update(NursingTask).where(NursingTask.completed_by == target.id).values(completed_by=None))
        db.execute(update(ShiftHandover).where(ShiftHandover.author == target.id).values(author=actor.id))
        db.execute(update(ShiftHandover).where(ShiftHandover.acknowledged_by == target.id).values(acknowledged_by=None))
        db.execute(update(HrmsEmployee).where(HrmsEmployee.user_id == target.id).values(user_id=None, status='Inactive'))
        db.execute(update(HrmsAttendance).where(HrmsAttendance.marked_by == target.id).values(marked_by=actor.id))
        db.execute(update(HrmsLeaveRequest).where(HrmsLeaveRequest.created_by == target.id).values(created_by=actor.id))
        db.execute(update(HrmsLeaveRequest).where(HrmsLeaveRequest.reviewed_by == target.id).values(reviewed_by=actor.id))
        db.execute(update(HrmsShift).where(HrmsShift.assigned_by == target.id).values(assigned_by=actor.id))
        db.execute(update(HrmsPayroll).where(HrmsPayroll.processed_by == target.id).values(processed_by=actor.id))
        db.execute(update(HrmsPerformance).where(HrmsPerformance.reviewer_id == target.id).values(reviewer_id=actor.id))
        db.execute(update(HrmsTraining).where(HrmsTraining.recorded_by == target.id).values(recorded_by=actor.id))

        db.delete(target)
        db.add(Audit(actor=actor.id, action='user_delete', entity_id=target.id))
        entity = None

    elif action == 'roleCreate':
        require(not db.get(RoleDefinition, x.id.lower()), 'Role ID already exists.')
        if actor.role not in ('super_admin', 'admin'):
            actor_rd = db.get(RoleDefinition, actor.role)
            actor_perms = actor_rd.permissions if actor_rd else {}
            if x.permissions:
                for mod, act_dict in x.permissions.items():
                    for act_k, act_val in act_dict.items():
                        if act_val and not actor_perms.get(mod, {}).get(act_k):
                            raise HTTPException(403, f'Privilege escalation prevented: cannot grant {mod}.{act_k} which you do not possess.')
        entity = RoleDefinition(
            id=x.id.lower(),
            name=x.name,
            description=x.description,
            patient_scope=x.patient_scope,
            permissions=x.permissions,
            is_system=False,
            created_at=now(),
            updated_at=now()
        )
        db.add(Audit(actor=actor.id, action='role_create', entity_id=x.id.lower()))

    elif action == 'roleUpdate':
        role_def = db.get(RoleDefinition, x.role_id)
        require(role_def is not None, 'Role not found.', 404)
        if role_def.id == 'super_admin' and actor.role != 'super_admin':
            raise HTTPException(403, 'Only Super Admin can modify the Super Admin role.')
        if actor.role not in ('super_admin', 'admin'):
            actor_rd = db.get(RoleDefinition, actor.role)
            actor_perms = actor_rd.permissions if actor_rd else {}
            if x.permissions:
                for mod, act_dict in x.permissions.items():
                    for act_k, act_val in act_dict.items():
                        if act_val and not actor_perms.get(mod, {}).get(act_k):
                            raise HTTPException(403, f'Privilege escalation prevented: cannot grant {mod}.{act_k} which you do not possess.')
        if x.name:
            role_def.name = x.name
        if x.description is not None:
            role_def.description = x.description
        if x.patient_scope is not None:
            if role_def.id in ('super_admin', 'admin') and x.patient_scope != 'all':
                raise HTTPException(400, 'Administrator patient scope must remain centre-wide.')
            role_def.patient_scope = x.patient_scope
        if x.permissions is not None:
            if role_def.id in ('super_admin', 'admin'):
                for k in ['clinical_assessment', 'care_planning', 'therapy_sessions']:
                    if k in x.permissions:
                        x.permissions[k]['sign'] = False
            role_def.permissions = x.permissions
        role_def.updated_at = now()
        revoke_role_sessions(db, role_def.id)
        db.add(Audit(actor=actor.id, action='role_update', entity_id=role_def.id))
        entity = role_def

    elif action == 'roleDelete':
        role_def = db.get(RoleDefinition, x.role_id)
        require(role_def is not None, 'Role not found.', 404)
        require(role_def.id not in ('super_admin', 'admin') and not role_def.is_system, 'System roles cannot be deleted.', 400)
        assigned_users = db.scalar(select(func.count(User.id)).where(User.role == role_def.id))
        require(assigned_users == 0, f'Cannot delete role: {assigned_users} staff member(s) currently assigned to this role.', 400)
        revoke_role_sessions(db, role_def.id)
        db.delete(role_def)
        db.add(Audit(actor=actor.id, action='role_delete', entity_id=role_def.id))
        entity = None

    elif action == 'userResetPassword':
        target = db.get(User, x.user_id)
        require(target is not None, 'User not found.', 404)
        target.password_hash = hasher.hash(x.new_password)
        target.must_change_password = x.must_change_password
        revoke_user_sessions(db, target.id)
        entity = target

    elif action == 'revokeSessions':
        target = db.get(User, x.user_id)
        require(target is not None, 'User not found.', 404)
        revoke_user_sessions(db, target.id)
        entity = target

    elif action == 'changePassword':
        target = db.get(User, actor.id)
        require(verify(x.current_password, target.password_hash), 'Current password is incorrect.', 400)
        target.password_hash = hasher.hash(x.new_password)
        target.must_change_password = False
        entity = target

    elif action == 'firstLoginPassword':
        target = db.get(User, actor.id)
        target.password_hash = hasher.hash(x.new_password)
        target.must_change_password = False
        entity = target

    elif action == 'assignPatient':
        staff = db.get(User, x.staff)
        require(staff and staff.active and staff.role in {'therapist', 'clinical_lead'}, 'Select an active therapist or clinical lead.')
        # "Assign / change": the new person REPLACES whoever currently holds this role for the patient.
        start = data.get('start_date') or today()
        day_before = (date.fromisoformat(start) - timedelta(days=1)).isoformat()
        current = list(db.scalars(select(PatientAssignment).where(
            PatientAssignment.patient == x.patient,
            or_(PatientAssignment.end_date == None, PatientAssignment.end_date >= start))))
        already = next((a for a in current if a.staff == x.staff), None)
        if x.reassign_upcoming:
            moving = list(db.scalars(select(Appointment).where(
                Appointment.patient == x.patient, Appointment.date >= today(), Appointment.therapist != x.staff,
                Appointment.status.in_(['Scheduled', 'Booked']))))
            for appt in moving:
                a0 = int(appt.time[:2]) * 60 + int(appt.time[3:])
                for other in db.scalars(select(Appointment).where(
                        Appointment.date == appt.date, Appointment.therapist == x.staff,
                        Appointment.status.not_in(['Cancelled', 'No-show']))):
                    o0 = int(other.time[:2]) * 60 + int(other.time[3:])
                    require(not (a0 < o0 + other.duration and o0 < a0 + appt.duration),
                            f'{staff.name} already has a session overlapping {appt.date} {appt.time}. '
                            f'Resolve it, or untick "move upcoming appointments".', 409)
            for appt in moving:
                appt.therapist = x.staff
        if already is not None:
            entity = already                                  # already assigned: no duplicate row
        else:
            for old in current:
                old.end_date = day_before                     # previous holder is replaced from the day before
            entity = PatientAssignment(
                patient=x.patient,
                staff=x.staff,
                role=staff.role,
                start_date=start,
                end_date=data.get('end_date'),
                assigned_by=actor.id
            )
            db.add(entity)

        # Directly store assigned & primary therapist on the patient record
        patient_obj = db.get(Patient, x.patient)
        if patient_obj:
            p_data = dict(patient_obj.data or {})
            p_data['assigned_therapist'] = x.staff
            p_data['primary_therapist'] = x.staff
            patient_obj.data = p_data
            from sqlalchemy.orm.attributes import flag_modified
            flag_modified(patient_obj, 'data')

    elif action == 'unassignPatient':
        assign = db.get(PatientAssignment, x.assignment_id)
        require(assign is not None, 'Assignment not found.', 404)
        assign.end_date = data.get('end_date') or today()
        entity = assign

    elif action == 'assignWard':
        staff = db.get(User, x.staff)
        require(staff and staff.active and staff.role == 'nurse', 'Ward assignments are for nursing staff.')
        entity = WardAssignment(
            staff=x.staff,
            ward=x.ward,
            start_date=data['start_date'],
            end_date=data.get('end_date'),
            assigned_by=actor.id
        )

    elif action == 'unassignWard':
        assign = db.get(WardAssignment, x.assignment_id)
        require(assign is not None, 'Ward assignment not found.', 404)
        assign.end_date = data.get('end_date') or today()
        entity = assign

    elif action == 'nursingObservation':
        entity = NursingObservation(patient=x.patient, author=actor.id, data=data)

    elif action == 'nursingTaskCreate':
        entity = NursingTask(
            patient=x.patient,
            ward=x.ward,
            description=x.description,
            due_date=data['due_date'],
            shift=x.shift,
            assigned_to=x.assigned_to,
            created_by=actor.id
        )

    elif action == 'nursingTaskComplete':
        task = db.get(NursingTask, x.task_id)
        require(task is not None, 'Care task not found.', 404)
        task.status = x.status
        task.completed_by = actor.id
        task.completed_at = now()
        if x.notes:
            task.notes = x.notes
        entity = task

    elif action == 'shiftHandoverCreate':
        entity = ShiftHandover(
            ward=x.ward,
            shift=x.shift,
            date=data['date'],
            author=actor.id,
            summary=x.summary,
            patient_highlights=x.patient_highlights
        )

    elif action == 'shiftHandoverAck':
        h = db.get(ShiftHandover, x.handover_id)
        require(h is not None, 'Shift handover not found.', 404)
        h.acknowledged_by = actor.id
        h.acknowledged_at = now()
        entity = h

    elif action in OUTCOME_ACTIONS:
        entity = apply_outcome_action(db, action, x, data, actor)
    elif action in ('messagingPermission', 'notificationSend', 'notificationRetry', 'notificationManual'):
        entity = apply_messaging_action(db, action, x, data, actor)
    elif action in HRMS_ACTIONS:
        entity = apply_hrms_action(db, action, x, data, actor)
    elif action in PHARMACY_ACTIONS:
        entity = apply_pharmacy_action(db, action, x, data, actor)
    elif action in DIAGNOSTIC_ACTIONS:
        entity = apply_diagnostic_action(db, action, x, data, actor)

    else:
        raise HTTPException(404, 'Unknown action.')

    if entity is not None:
        db.add(entity)
        db.flush()
        if action == 'user':
            sync_users_to_hrms_employees(db)
        audit_entity_id = str(getattr(entity, 'id', ''))
    else:
        db.flush()
        audit_entity_id = str(data.get('user_id') or data.get('role_id') or data.get('shift_id') or '')
    db.add(Audit(actor=actor.id, action=action, entity_id=audit_entity_id))
    out = {'id': audit_entity_id, 'action': action}
    if action_warnings:
        out['warning'] = action_warnings[0]
        out['warnings'] = action_warnings
    return out

TABLES = {
    'patients': Patient,
    'episodes': RehabilitationEpisode,
    'beds': Bed,
    'admissions': Admission,
    'assessments': Assessment,
    'plans': Plan,
    'appointments': Appointment,
    'notes': SessionNote,
    'reviews': Review,
    'charges': Charge,
    'payments': Payment,
    'closes': DayClose,
    'signoffs': NoteSignoff,
    'amendments': NoteAmendment,
    'reopenings': CloseReopening,
    'patientAssignments': PatientAssignment,
    'wardAssignments': WardAssignment,
    'nursingObservations': NursingObservation,
    'nursingTasks': NursingTask,
    'shiftHandovers': ShiftHandover,
    'roleDefinitions': RoleDefinition,
    'homeVisits': HomeVisit,
    'clinicalDischarges': Discharge,
    'invoices': Invoice,
    'inventoryItems': InventoryItem,
    'inventoryUsageLogs': UsageLog,
    'exercises': Exercise,
    'episodeMeasures': EpisodeMeasure,
    'measureObservations': MeasureObservation,
    'pharmacyMedicines': PharmacyMedicine,
    'pharmacySuppliers': PharmacySupplier,
    'pharmacyPurchases': PharmacyPurchase,
    'pharmacyPrescriptions': PharmacyPrescription,
    'pharmacySales': PharmacySale,
}

def serialize(obj):
    raw_data = dict(getattr(obj, 'data', {}) or {})
    result = dict(raw_data)
    result['data'] = raw_data
    for column in obj.__table__.columns:
        key = column.name
        if key == 'data':
            continue
        value = getattr(obj, key)
        result[key] = value.isoformat() if isinstance(value, datetime) else value

    # Standardize entity display IDs and aliases across all tables
    tbl_name = getattr(obj, '__tablename__', '')
    obj_id = str(getattr(obj, 'id', '') or '')
    short_hex = obj_id[:4].upper() if len(obj_id) >= 4 else '0001'
    if tbl_name == 'rehabilitation_episodes':
        ep_code = getattr(obj, 'episode_code', None) or raw_data.get('episode_id') or f"EP-{short_hex}"
        result['episode_code'] = ep_code
        result['episode_id'] = ep_code
    elif tbl_name == 'care_plans':
        p_code = getattr(obj, 'plan_code', None) or raw_data.get('care_plan_id') or raw_data.get('plan_id') or f"CP-{short_hex}"
        result['plan_code'] = p_code
        result['plan_id'] = p_code
    elif tbl_name == 'patients':
        pt_code = getattr(obj, 'patient_code', None) or raw_data.get('patient_id') or f"PT-{short_hex}"
        result['patient_code'] = pt_code
        result['patient_id'] = pt_code
    elif tbl_name == 'assessments':
        ast_code = getattr(obj, 'assessment_code', None) or raw_data.get('assessment_id') or f"AST-{short_hex}"
        result['assessment_code'] = ast_code
        result['assessment_id'] = ast_code
    elif tbl_name == 'invoices':
        inv_code = getattr(obj, 'invoice_code', None) or raw_data.get('invoice_id') or f"INV-{short_hex}"
        result['invoice_code'] = inv_code
        result['invoice_id'] = inv_code
    elif tbl_name == 'clinical_discharges':
        ds_code = getattr(obj, 'discharge_code', None) or raw_data.get('discharge_id') or f"DC-{short_hex}"
        result['discharge_code'] = ds_code
        result['discharge_id'] = ds_code

    return result

def compute_clinical_dashboard_stats(db):
    t_str = today()
    all_pts = rows(db, Patient)
    all_appts = rows(db, Appointment)
    all_plans = rows(db, Plan)
    all_adms = rows(db, Admission)
    all_asts = rows(db, Assessment)
    all_beds = rows(db, Bed)
    all_hvs = rows(db, HomeVisit)

    # 1. Today's registrations
    today_regs = sum(1 for p in all_pts if (getattr(p, 'created_at', None) and str(p.created_at).startswith(t_str)) or ((p.data or {}).get('created', '').startswith(t_str)))

    # 2. OP patients awaiting doctor consultation
    op_awaiting_consult = sum(1 for p in all_pts if (getattr(p, 'current_care_setting', None) == 'OP' or not getattr(p, 'current_care_setting', None)) and (getattr(p, 'clinical_stage', None) in (WorkflowStage.AWAITING_CONSULTATION.value, WorkflowStage.CONSULTATION_SCHEDULED.value) or not getattr(p, 'clinical_stage', None)))

    # 3. Patients awaiting clinical assessment
    awaiting_assess = sum(1 for p in all_pts if getattr(p, 'clinical_stage', None) == WorkflowStage.ASSESSMENT_IN_PROGRESS.value)

    # 4. Assessments awaiting doctor approval
    asts_awaiting_approval = sum(1 for a in all_asts if getattr(a, 'status', 'Draft') in ('Draft', 'Pending Approval', 'Pending'))

    # 5. Patients awaiting care plan creation
    awaiting_care_plan = sum(1 for p in all_pts if getattr(p, 'clinical_stage', None) == WorkflowStage.CARE_PLAN_PENDING.value)

    # 6. Care plans awaiting approval
    plans_awaiting_approval = sum(1 for pl in all_plans if getattr(pl, 'status', 'Draft') in ('Draft', 'Pending Approval', 'Pending'))

    # 7. Patients awaiting IP admission
    awaiting_ip_admission = sum(1 for p in all_pts if getattr(p, 'clinical_stage', None) == WorkflowStage.AWAITING_ADMISSION.value or (getattr(p, 'recommended_care_setting', None) == 'IP' and getattr(p, 'admission_status', None) != 'Admitted'))

    # 8. Active inpatients
    active_inpatients = sum(1 for a in all_adms if getattr(a, 'status', None) == 'Active')

    # 9. Active Home Visit patients
    active_home_visit = sum(1 for p in all_pts if getattr(p, 'current_care_setting', None) == 'Home' or any(getattr(hv, 'status', None) == 'Scheduled' for hv in all_hvs if getattr(hv, 'patient', None) == p.id))

    # 10. Patients awaiting scheduling
    awaiting_scheduling = 0
    for pl in all_plans:
        if getattr(pl, 'status', None) == 'Active':
            tot = getattr(pl, 'total_sessions', None) or (pl.data or {}).get('total_sessions') or 12
            dn = getattr(pl, 'sessions_done', None) or (pl.data or {}).get('sessions_done') or 0
            rem = tot - dn
            if rem > 0:
                booked = sum(1 for a in all_appts if getattr(a, 'plan', None) == pl.id and getattr(a, 'status', None) in ('Scheduled', 'Booked', 'Arrived', 'Waiting'))
                if booked < rem:
                    awaiting_scheduling += 1

    # 11. Today's therapy sessions
    today_sessions = [a for a in all_appts if getattr(a, 'date', None) == t_str and 'consult' not in (getattr(a, 'purpose', None) or '').lower()]
    today_therapy_count = len(today_sessions)

    # 12. Sessions in progress
    sessions_in_prog = sum(1 for a in today_sessions if getattr(a, 'status', None) in ('In Progress', 'In session'))

    # 13. Completed sessions today
    sessions_completed = sum(1 for a in today_sessions if getattr(a, 'status', None) == 'Completed')

    # 14. Pending clinical reviews
    pending_reviews = sum(1 for p in all_pts if getattr(p, 'clinical_stage', None) == WorkflowStage.CLINICAL_REVIEW_DUE.value or any(getattr(pl, 'status', None) == 'Active' and (getattr(pl, 'sessions_done', 0) or 0) >= (getattr(pl, 'total_sessions', 12) or 12) for pl in all_plans if getattr(pl, 'patient', None) == p.id))

    # 15. Patients ready for discharge review
    ready_for_discharge = sum(1 for p in all_pts if getattr(p, 'clinical_stage', None) in (WorkflowStage.DISCHARGE_REVIEW.value, WorkflowStage.DISCHARGE_APPROVED.value))

    # 16. Upcoming follow-ups
    upcoming_followups = sum(1 for a in all_appts if getattr(a, 'date', '') > t_str and ('follow' in (getattr(a, 'purpose', None) or '').lower() or 'review' in (getattr(a, 'purpose', None) or '').lower()))

    # Bed counts
    total_beds = len(all_beds)
    occupied_beds = sum(1 for a in all_adms if getattr(a, 'status', None) == 'Active')
    cleaning_beds = sum(1 for b in all_beds if getattr(b, 'status', None) == 'Cleaning')
    ready_beds = sum(1 for b in all_beds if getattr(b, 'status', None) == 'Ready' and not any(getattr(a, 'bed', None) == b.id and getattr(a, 'status', None) == 'Active' for a in all_adms))

    return {
        'today_registrations': today_regs,
        'op_awaiting_consultation': op_awaiting_consult,
        'awaiting_clinical_assessment': awaiting_assess,
        'assessments_awaiting_approval': asts_awaiting_approval,
        'awaiting_care_plan': awaiting_care_plan,
        'care_plans_awaiting_approval': plans_awaiting_approval,
        'awaiting_ip_admission': awaiting_ip_admission,
        'active_inpatients': active_inpatients,
        'active_home_visit': active_home_visit,
        'awaiting_scheduling': awaiting_scheduling,
        'today_therapy_sessions': today_therapy_count,
        'sessions_in_progress': sessions_in_prog,
        'completed_sessions': sessions_completed,
        'pending_clinical_reviews': pending_reviews,
        'ready_for_discharge_review': ready_for_discharge,
        'upcoming_followups': upcoming_followups,
        'beds_total': total_beds,
        'beds_occupied': occupied_beds,
        'beds_cleaning': cleaning_beds,
        'beds_ready': ready_beds,
    }

def state(db, actor: User, active_only: bool = False, recent_days: int | None = None):
    setting = db.get(Settings, 1)

    ensure_default_roles(db)
    role_rows = rows(db, RoleDefinition)
    role_map = {r.id: serialize(r) for r in role_rows}
    curr_role_def = role_map.get(actor.role) or {}
    perms = curr_role_def.get('permissions') or {}

    is_admin_or_super = actor.role in {'super_admin', 'admin'}
    has_staff_sec = is_admin_or_super or bool(perms.get('staff_security', {}).get('view'))

    # 1. Staff directory: Admins & Staff Security see full accounts; other roles see active staff for collaboration
    if has_staff_sec:
        staff_list = [
            {'id': u.id, 'username': u.username, 'name': u.name, 'role': u.role, 'active': u.active, 'must_change_password': u.must_change_password}
            for u in rows(db, User)
        ]
    else:
        staff_list = [
            {'id': u.id, 'name': u.name, 'role': u.role}
            for u in rows(db, User) if u.active
        ]

    # Permission scopes
    clinical_priv = bool(perms.get('clinical_assessment', {}).get('view') or perms.get('therapy_sessions', {}).get('view') or is_admin_or_super or actor.role in {'clinical_lead', 'therapist'})
    finance_priv = bool(perms.get('billing_payments', {}).get('view') or is_admin_or_super or actor.role == 'accounts')
    nursing_priv = bool(perms.get('nursing_ward_care', {}).get('view') or is_admin_or_super or actor.role in {'nurse', 'clinical_lead'})
    pharmacy_priv = bool(perms.get('pharmacy', {}).get('view') or is_admin_or_super or actor.role in {'pharmacist', 'accounts', 'clinical_lead'})

    scoped_patient_ids = get_authorized_patient_ids(db, actor)
    nurse_wards = get_nurse_wards(db, actor) if actor.role == 'nurse' else None

    output = {
        'version': 4,
        'financeAccess': finance_priv,           # lets the UI say "not available" instead of showing a misleading ₹0
        'pharmacyAccess': pharmacy_priv,
        'settings': setting.data if setting else {},
        'audit': [],
        'staff': staff_list,
        'roles': list(role_map.values()),
        'currentUserRole': curr_role_def,
        'assignedWards': list(nurse_wards) if nurse_wards is not None else [],
        'exercises': [serialize(e) for e in rows(db, Exercise)],
        'therapyTemplates': list((setting.data or {}).get('therapyTemplates') or []) if setting else [],
        'clinicalDashboard': compute_clinical_dashboard_stats(db),
    }

    # Audit list for admin & staff security viewers
    if has_staff_sec:
        output['audit'] = [
            {'id': a.id, 'actor': a.actor, 'action': a.action, 'entity': a.entity_id, 'at': a.at.isoformat()}
            for a in db.scalars(select(Audit).order_by(Audit.at.desc()).limit(500))
        ]

    for key, cls in TABLES.items():
        # A. Clinical therapy records (Physiotherapy notes, plans, assessments)
        if key in {'assessments', 'notes', 'reviews', 'signoffs', 'amendments', 'episodeMeasures', 'measureObservations'}:
            if not clinical_priv:
                output[key] = []
                continue
            all_objs = rows(db, cls)
            if scoped_patient_ids is not None:
                if key in {'signoffs', 'amendments'}:
                    note_patient_map = {n.id: n.patient for n in rows(db, SessionNote)}
                    all_objs = [o for o in all_objs if note_patient_map.get(o.note) in scoped_patient_ids]
                else:
                    all_objs = [o for o in all_objs if getattr(o, 'patient', None) in scoped_patient_ids]
            output[key] = [serialize(o) for o in all_objs]
            continue

        # B. Financial records
        if key in {'charges', 'payments', 'closes', 'reopenings'}:
            if not finance_priv:
                output[key] = []
                continue
            output[key] = [serialize(o) for o in rows(db, cls)]
            continue

        # Pharmacy records
        if key in {'pharmacyMedicines', 'pharmacySuppliers', 'pharmacyPurchases', 'pharmacyPrescriptions', 'pharmacySales'}:
            if not pharmacy_priv:
                if (clinical_priv or is_admin_or_super) and key in ('pharmacyPrescriptions', 'pharmacySales'):
                    output[key] = [serialize(o) for o in rows(db, cls)]
                    continue
                output[key] = []
                continue
            output[key] = [serialize(o) for o in rows(db, cls)]
            continue

        # C. Nursing records
        if key in {'nursingObservations', 'nursingTasks', 'shiftHandovers'}:
            if not nursing_priv:
                output[key] = []
                continue
            raw_objs = rows(db, cls)
            if actor.role == 'nurse' and nurse_wards is not None:
                if key == 'shiftHandovers':
                    raw_objs = [o for o in raw_objs if o.ward in nurse_wards]
                elif key == 'nursingTasks':
                    raw_objs = [o for o in raw_objs if o.ward in nurse_wards]
                elif key == 'nursingObservations':
                    raw_objs = [o for o in raw_objs if scoped_patient_ids is None or o.patient in scoped_patient_ids]
            output[key] = [serialize(o) for o in raw_objs]
            continue

        # D. Assignments
        if key == 'patientAssignments':
            if actor.role not in {'super_admin', 'SUPER_ADMIN', 'admin', 'clinical_lead', 'reception', 'therapist'}:
                output[key] = []
                continue
            raw_objs = rows(db, cls)
            if actor.role == 'therapist':
                raw_objs = [o for o in raw_objs if o.staff == actor.id or (scoped_patient_ids is not None and o.patient in scoped_patient_ids)]
            output[key] = [serialize(o) for o in raw_objs]
            continue

        if key == 'wardAssignments':
            if actor.role not in {'admin', 'nurse'}:
                output[key] = []
                continue
            raw_objs = rows(db, cls)
            if actor.role == 'nurse':
                raw_objs = [o for o in raw_objs if o.staff == actor.id]
            output[key] = [serialize(o) for o in raw_objs]
            continue

        # E. Beds
        if key == 'beds':
            all_beds = rows(db, Bed)
            if actor.role == 'nurse' and nurse_wards is not None:
                all_beds = [b for b in all_beds if b.room in nurse_wards]
            output[key] = [serialize(b) for b in all_beds]
            continue

        # F. Appointments
        if key == 'appointments':
            if actor.role in {'accounts', 'nurse'}:
                output[key] = []
                continue
            all_appts = rows(db, Appointment)
            if actor.role == 'therapist':
                all_appts = [a for a in all_appts if a.therapist == actor.id or (scoped_patient_ids and a.patient in scoped_patient_ids)]
            output[key] = [serialize(a) for a in all_appts]
            continue

        # G. Admissions - FIX ADMISSION DATA REDACTION
        if key == 'admissions':
            all_adms = rows(db, Admission)
            if actor.role == 'nurse' and nurse_wards is not None:
                bed_map = {b.id: b.room for b in rows(db, Bed)}
                all_adms = [a for a in all_adms if bed_map.get(a.bed) in nurse_wards]
            elif actor.role == 'therapist' and scoped_patient_ids is not None:
                all_adms = [a for a in all_adms if a.patient in scoped_patient_ids]

            serialized_adms = [serialize(a) for a in all_adms]
            # Redact clinical discharge details from non-clinical roles (reception, accounts)
            if actor.role not in {'super_admin', 'SUPER_ADMIN', 'admin', 'clinical_lead', 'therapist'}:
                serialized_adms = [
                    {k: v for k, v in a.items() if k not in {'summary', 'followup', 'dischargedBy'}}
                    for a in serialized_adms
                ]
            output[key] = serialized_adms
            continue

        # H. Patients (derive canonical care setting from active admission)
        if key == 'patients':
            active_adm_patients = {
                a.patient for a in rows(db, Admission) if a.status == 'Active'
            }
            all_patients = rows(db, Patient)
            if scoped_patient_ids is not None:
                all_patients = [p for p in all_patients if p.id in scoped_patient_ids]

            # Order latest registered person first
            all_patients.sort(key=lambda p: (
                (p.data or {}).get('consentRecordedAt') or (p.data or {}).get('created') or '',
                p.patient_code or (p.data or {}).get('patient_id') or '',
                p.id
            ), reverse=True)

            serialized_patients = []
            for p_obj in all_patients:
                sp = serialize(p_obj)
                has_active_adm = p_obj.id in active_adm_patients
                if has_active_adm:
                    canon_cs = 'IPD'
                    canon_cur = 'IP'
                    canon_adm_status = 'Admitted'
                    canon_status = 'Active'
                else:
                    if sp.get('status') == 'Enquiry':
                        canon_cs = 'Enquiry'
                        canon_cur = 'Enquiry'
                    else:
                        raw_cs = str(sp.get('current_care_setting') or sp.get('care_setting') or '').lower()
                        if 'home' in raw_cs:
                            canon_cs = 'Home'
                            canon_cur = 'Home'
                        else:
                            canon_cs = 'OPD'
                            canon_cur = 'OP'
                    canon_status = sp.get('status') or 'Active'
                    canon_adm_status = 'Discharged' if canon_status == 'Discharged' or sp.get('admission_status') == 'Discharged' else 'Not Admitted'
                sp['care_setting'] = canon_cs
                sp['current_care_setting'] = canon_cur
                sp['admission_status'] = canon_adm_status
                sp['status'] = canon_status
                if isinstance(sp.get('data'), dict):
                    sp['data'] = {
                        **sp['data'],
                        'care_setting': canon_cs,
                        'current_care_setting': canon_cur,
                        'admission_status': canon_adm_status,
                        'status': canon_status,
                    }
                serialized_patients.append(sp)
            # Redaction of clinical concern & consent audit from unauthorized roles
            if actor.role == 'accounts':
                serialized_patients = [
                    {k: v for k, v in p.items() if k in {'id', 'name', 'phone', 'age', 'sex', 'created', 'care_setting', 'status'}}
                    for p in serialized_patients
                ]
            elif actor.role == 'admin':
                serialized_patients = [
                    {k: v for k, v in p.items() if k not in {'consentRecordedAt', 'consentRecordedBy'}}
                    for p in serialized_patients
                ]
            output[key] = serialized_patients
            continue

        # Default fallback
        output[key] = [serialize(o) for o in rows(db, cls)]

    # WhatsApp confirmations: latest messages and permission history for visible patients
    output['whatsapp'] = WA.config_status()
    if actor.role in WA.SENDABLE_ROLES or actor.role == 'clinical_lead':
        vis = (lambda pid: scoped_patient_ids is None or pid in scoped_patient_ids)
        names_wa = {u.id: u.name for u in rows(db, User)}
        output['notifications'] = [
            {**{k: v for k, v in serialize(n).items() if k not in ('params', 'snapshot', 'idempotency_key', 'data')},
             'triggered_by_name': names_wa.get(n.triggered_by, '')}
            for n in rows(db, Notification) if vis(n.patient)]
        output['messagingPermissions'] = [
            {**serialize(m), 'recorded_by_name': names_wa.get(m.recorded_by, 'Patient (opt-out reply)' if m.recorded_by is None else '')}
            for m in rows(db, MessagingPermission) if vis(m.patient)]
        manual = []
        for ev in db.scalars(select(Audit).where(Audit.action == WA.MANUAL_AUDIT_ACTION).order_by(Audit.at.desc()).limit(300)):
            parts = (ev.entity_id or '').split('|')
            if len(parts) == 3 and vis(parts[0]):
                manual.append({'patient': parts[0], 'recipient_type': parts[1], 'by': names_wa.get(ev.actor, ''),
                               'message_type': (WA.TEMPLATES.get(parts[2]) or {}).get('message_type', 'WhatsApp message'),
                               'at': ev.at.isoformat() if ev.at else None})
        output['whatsappManual'] = manual
    else:
        output['notifications'] = []
        output['messagingPermissions'] = []
        output['whatsappManual'] = []

    # Progress & Outcomes: catalogue + server-computed summaries (single source of truth)
    output['measureCatalogue'] = OM.public_catalogue() if clinical_priv else []
    output['measureOptions'] = {'regions': OM.REGIONS, 'sides': OM.SIDES, 'statuses': OM.OBSERVATION_STATUSES}
    output['outcomeSummaries'] = {}
    if clinical_priv:
        names = {u.id: u.name for u in rows(db, User)}
        for pl in rows(db, Plan):
            if scoped_patient_ids is not None and pl.patient not in scoped_patient_ids:
                continue
            output['outcomeSummaries'][pl.id] = episode_summary(db, pl, names)

    output.update(hrms_state_payload(db, actor))
    output.update(diagnostic_state_payload(db, actor))

    if 'clinicalDischarges' in output:
        output['discharges'] = output['clinicalDischarges']
    return output
