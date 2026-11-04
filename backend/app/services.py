"""Atomic clinical and financial commands; browser state is never trusted."""
from datetime import datetime, date
import hashlib, json
from zoneinfo import ZoneInfo
from sqlalchemy import select, text, func, or_, delete
from fastapi import HTTPException
from .models import *
from .security import hasher, verify, revoke_user_sessions

def today() -> str:
    return datetime.now(ZoneInfo('Asia/Kolkata')).date().isoformat()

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
    curr = date.fromisoformat(today())
    stmt = select(WardAssignment.ward).where(
        WardAssignment.staff == actor.id,
        WardAssignment.start_date <= curr,
        or_(WardAssignment.end_date == None, WardAssignment.end_date >= curr)
    )
    return set(db.scalars(stmt))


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

def ensure_default_roles(db):
    try:
        existing = {r.id for r in db.scalars(select(RoleDefinition))}
        for r in DEFAULT_ROLES:
            if r['id'] not in existing:
                db.add(RoleDefinition(
                    id=r['id'],
                    name=r['name'],
                    description=r['description'],
                    patient_scope=r['patient_scope'],
                    permissions=r['permissions'],
                    is_system=r['is_system']
                ))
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

    if scope == 'all' or actor.role in {'admin', 'reception', 'clinical_lead', 'accounts'}:
        return None
    curr = date.fromisoformat(today())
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

def apply(db, action: str, x, actor: User):
    data = x.model_dump(mode='json')
    pid = data.get('patient')

    if pid:
        get_patient(db, pid)
        # Check patient scope for therapist and nurse
        scoped_ids = get_authorized_patient_ids(db, actor)
        if scoped_ids is not None:
            require(pid in scoped_ids, 'You are not authorised for this patient.', 403)

    entity = None
    if action == 'patient':
        entity = Patient(
            name=x.name,
            phone=x.phone,
            data={**data, 'created': today(), 'consentRecordedBy': actor.id, 'consentRecordedAt': now().isoformat()}
        )

    elif action == 'patientUpdate':
        p = db.get(Patient, pid)
        require(p, 'Patient not found.')
        if x.name is not None:
            p.name = x.name
        if x.phone is not None:
            p.phone = x.phone
        updated_data = dict(p.data or {})
        for field, val in data.items():
            if field not in ('patient', 'name', 'phone') and val is not None:
                updated_data[field] = val
        if updated_data.get('referral_source') == 'Self / Walk-in':
            # A walk-in has no referrer; drop stale referral details.
            for field in ('referring_doctor', 'referral_center', 'referral_date'):
                updated_data.pop(field, None)
        updated_data['lastModified'] = now().isoformat()
        updated_data['lastModifiedBy'] = actor.name
        p.data = updated_data
        entity = p

    elif action == 'assessment':
        aid = data.get('assessment_id')
        entity = None
        if aid:
            existing = db.get(Assessment, aid)
            if existing:
                require(existing.patient == pid, 'Patient mismatch on assessment update.')
                existing_data = dict(existing.data or {})
                if data.get('amendment'):
                    amends = list(existing_data.get('amendments') or [])
                    amends.append({
                        'author': actor.name,
                        'date': today(),
                        'time': now().strftime('%H:%M'),
                        'text': data['amendment']
                    })
                    existing_data['amendments'] = amends
                else:
                    for k, v in data.items():
                        if k not in ('patient', 'assessment_id') and v is not None:
                            existing_data[k] = v
                    if data.get('status') == 'Signed':
                        existing_data['signed_by'] = actor.name
                        existing_data['signed_at'] = now().strftime('%d %b %Y, %H:%M')
                existing.data = existing_data
                entity = existing
        if not entity:
            ast_data = {**data, 'date': data.get('assessment_date') or today(), 'clinician': actor.name}
            if data.get('status') == 'Signed':
                ast_data['signed_by'] = actor.name
                ast_data['signed_at'] = now().strftime('%d %b %Y, %H:%M')
            entity = Assessment(patient=pid, author=actor.id, data=ast_data)
            db.add(entity)
            db.flush()
            if x.fee > 0:
                charge(db, pid, x.fee, 'Physiotherapy assessment', 'assessment:' + entity.id, actor)

    elif action == 'plan':
        require(db.scalar(select(Assessment.id).where(Assessment.patient == pid).limit(1)), 'Record an assessment first.')
        require(data['review'] >= today(), 'Review date cannot be in the past.')
        entity = Plan(patient=pid, author=actor.id, data=data, status='Active')

    elif action == 'admit':
        settings = db.get(Settings, 1)
        require(settings and settings.data.get('bedPolicyConfirmed'), 'Administrator must confirm overnight-bed and tariff policy in Settings.')
        require(data['start'] <= today(), 'Admission date cannot be in the future.')
        bed = db.get(Bed, x.bed)
        require(bed and bed.status == 'Ready', 'Bed is not ready.')
        require(not db.scalar(select(Admission.id).where(Admission.status == 'Active', Admission.bed == x.bed)), 'Bed is occupied.')
        require(not db.scalar(select(Admission.id).where(Admission.status == 'Active', Admission.patient == pid)), 'Patient has an active admission.')
        entity = Admission(patient=pid, bed=x.bed, status='Active', data=data)

    elif action == 'book':
        plan = db.get(Plan, x.plan)
        require(plan and plan.patient == pid and plan.status == 'Active', 'Select an active plan for this patient.')
        therapist = db.get(User, x.therapist)
        require(therapist and therapist.active and therapist.role in {'therapist', 'clinical_lead'}, 'Select an active therapist.')
        start = x.time.hour * 60 + x.time.minute
        require(x.time.second == 0 and start + x.duration <= 1440, 'Invalid session time.')
        for a in db.scalars(select(Appointment).where(Appointment.date == data['date'], Appointment.status.not_in(['Cancelled', 'No-show']))):
            other = int(a.time[:2]) * 60 + int(a.time[3:])
            if a.patient == pid or a.therapist == x.therapist or a.room == x.room:
                require(not (start < other + a.duration and other < start + x.duration), 'Patient, therapist or room has an overlapping session.')
        entity = Appointment(**{**data, 'time': x.time.strftime('%H:%M')}, status='Scheduled')

    elif action in {'status', 'complete'}:
        a = db.get(Appointment, x.appointment)
        require(a and a.patient == pid and a.status in {'Scheduled', 'Arrived'}, 'Session is unavailable or already completed.')
        if actor.role == 'therapist':
            require(a.therapist == actor.id, 'Only the assigned therapist may document this session.', 403)
        if action == 'status':
            a.status = x.status
            entity = a
        else:
            require(a.date <= today(), 'A future session cannot be completed.')
            a.status = 'Completed'
            entity = SessionNote(patient=pid, author=actor.id, appointment=a.id, data={**data, 'date': today(), 'therapist': actor.name})
            charge(db, pid, x.fee, 'Physiotherapy session', 'session:' + a.id, actor)

    elif action == 'review':
        plan = db.get(Plan, x.plan)
        require(plan and plan.patient == pid, 'Care plan not found.')
        require(data['nextReview'] >= today(), 'Next review cannot be in the past.')
        plan.status = x.goalStatus
        plan.data = {**plan.data, 'review': data['nextReview']}
        entity = Review(patient=pid, author=actor.id, plan=x.plan, data={**data, 'date': today()})

    elif action == 'pay':
        require(x.method == 'Cash' or x.reference, 'Transaction reference is required.', 422)
        require(not db.scalar(select(DayClose.id).where(DayClose.date == today(), DayClose.status == 'Closed')), 'Today is closed. Ask an administrator to resolve the accounting period before further receipts.')
        entity = Payment(patient=pid, date=today(), amount=x.amount, method=x.method, reference=x.reference, author=actor.id)

    elif action == 'discharge':
        a = db.get(Admission, x.admission)
        require(a and a.patient == pid and a.status == 'Active', 'Active admission not found.')
        require(a.data['start'] <= data['end'] <= today(), 'Invalid discharge date.')
        require(not db.scalar(select(Appointment.id).where(Appointment.patient == pid, Appointment.status.in_(['Scheduled', 'Arrived']))), 'Resolve open appointments before discharge.')
        days = max(1, (x.end - date.fromisoformat(a.data['start'])).days)
        a.status = 'Discharged'
        a.data = {**a.data, **data, 'days': days, 'dischargedBy': actor.id}
        db.get(Bed, a.bed).status = 'Cleaning'
        charge(db, pid, days * a.data['rate'], f'Bed charges • {days} day(s)', 'admission:' + a.id, actor, data['end'])
        entity = a

    elif action == 'bedReady':
        entity = db.get(Bed, x.bed)
        require(entity and entity.status == 'Cleaning', 'Only a cleaning bed can be released.')
        entity.status = 'Ready'

    elif action == 'settings':
        entity = db.get(Settings, 1)
        require(entity, 'Initialise the centre first.')
        entity.data = {**entity.data, **data}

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
        require(note.author == actor.id, 'Only the original note author may attest or amend it.', 403)
        if action == 'signNote':
            require(not db.scalar(select(NoteSignoff.id).where(NoteSignoff.note == note.id)), 'Note already signed off.')
            amendments = [serialize(a) for a in db.scalars(select(NoteAmendment).where(NoteAmendment.note == note.id).order_by(NoteAmendment.at, NoteAmendment.id))]
            fingerprint = hashlib.sha256(json.dumps({'note': serialize(note), 'amendments': amendments}, sort_keys=True).encode()).hexdigest()
            entity = NoteSignoff(note=note.id, author=actor.id, author_name=actor.name, content_hash=fingerprint)
        else:
            entity = NoteAmendment(note=note.id, author=actor.id, author_name=actor.name, reason=x.reason, correction=x.correction)

    elif action == 'user':
        require(not db.scalar(select(User.id).where(User.username == x.username.lower())), 'Username already exists.')
        entity = User(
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
        # Last active administrator protection
        if target.role == 'admin' and (x.active is False or (x.role and x.role != 'admin')):
            other_active_admins = db.scalar(
                select(func.count(User.id)).where(User.role == 'admin', User.active == True, User.id != target.id)
            )
            require(other_active_admins > 0, 'Cannot deactivate or demote the last active administrator.', 409)
        if getattr(x, 'name', None):
            target.name = x.name
        if x.role:
            target.role = x.role
        if x.active is not None:
            target.active = x.active
        revoke_user_sessions(db, target.id)
        entity = target

    elif action == 'roleCreate':
        require(not db.get(RoleDefinition, x.id.lower()), 'Role ID already exists.')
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

    elif action == 'roleUpdate':
        role_def = db.get(RoleDefinition, x.role_id)
        require(role_def is not None, 'Role not found.', 404)
        if x.name:
            role_def.name = x.name
        if x.description is not None:
            role_def.description = x.description
        if x.patient_scope is not None:
            if role_def.id == 'admin' and x.patient_scope != 'all':
                raise HTTPException(400, 'Admin patient scope must remain centre-wide.')
            role_def.patient_scope = x.patient_scope
        if x.permissions is not None:
            if role_def.id == 'admin':
                for k in ['clinical_assessment', 'care_planning', 'therapy_sessions']:
                    if k in x.permissions:
                        x.permissions[k]['sign'] = False
            role_def.permissions = x.permissions
        role_def.updated_at = now()
        revoke_role_sessions(db, role_def.id)
        entity = role_def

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
        entity = PatientAssignment(
            patient=x.patient,
            staff=x.staff,
            role=x.role,
            start_date=data['start_date'],
            end_date=data.get('end_date'),
            assigned_by=actor.id
        )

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

    else:
        raise HTTPException(404, 'Unknown action.')

    db.add(entity)
    db.flush()
    # Mask secrets in audit logs
    audit_entity_id = str(getattr(entity, 'id', ''))
    db.add(Audit(actor=actor.id, action=action, entity_id=audit_entity_id))
    return {'id': audit_entity_id, 'action': action}

TABLES = {
    'patients': Patient,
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
}

def serialize(obj):
    result = dict(getattr(obj, 'data', {}) or {})
    for column in obj.__table__.columns:
        key = column.name
        if key == 'data':
            continue
        value = getattr(obj, key)
        result[key] = value.isoformat() if isinstance(value, datetime) else value
    return result

def state(db, actor: User):
    setting = db.get(Settings, 1)

    # 1. Staff directory: Admins see full accounts; other roles see active staff for collaboration
    if actor.role == 'admin':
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
    clinical_priv = actor.role in {'clinical_lead', 'therapist'}
    finance_priv = actor.role in {'admin', 'accounts'}
    nursing_priv = actor.role in {'nurse', 'admin', 'clinical_lead'}

    scoped_patient_ids = get_authorized_patient_ids(db, actor)
    nurse_wards = get_nurse_wards(db, actor) if actor.role == 'nurse' else None

    ensure_default_roles(db)
    role_rows = rows(db, RoleDefinition)
    role_map = {r.id: serialize(r) for r in role_rows}

    output = {
        'version': 4,
        'settings': setting.data if setting else {},
        'audit': [],
        'staff': staff_list,
        'roles': list(role_map.values()),
        'currentUserRole': role_map.get(actor.role),
        'assignedWards': list(nurse_wards) if nurse_wards is not None else [],
    }

    # Audit list for admin
    if actor.role == 'admin':
        output['audit'] = [
            {'id': a.id, 'actor': a.actor, 'action': a.action, 'entity': a.entity_id, 'at': a.at.isoformat()}
            for a in db.scalars(select(Audit).order_by(Audit.at.desc()).limit(500))
        ]

    for key, cls in TABLES.items():
        # A. Clinical therapy records (Physiotherapy notes, plans, assessments)
        if key in {'assessments', 'notes', 'reviews', 'signoffs', 'amendments'}:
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
                    raw_objs = [o for o in raw_objs if o.patient in scoped_patient_ids]
            output[key] = [serialize(o) for o in raw_objs]
            continue

        # D. Assignments
        if key == 'patientAssignments':
            if actor.role not in {'admin', 'clinical_lead', 'therapist'}:
                output[key] = []
                continue
            raw_objs = rows(db, cls)
            if actor.role == 'therapist':
                raw_objs = [o for o in raw_objs if o.staff == actor.id or (scoped_patient_ids and o.patient in scoped_patient_ids)]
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
            # Redact clinical discharge details from non-clinical roles (admin, reception, accounts)
            if actor.role not in {'clinical_lead', 'therapist'}:
                serialized_adms = [
                    {k: v for k, v in a.items() if k not in {'summary', 'followup', 'dischargedBy'}}
                    for a in serialized_adms
                ]
            output[key] = serialized_adms
            continue

        # H. Patients
        if key == 'patients':
            all_patients = rows(db, Patient)
            if scoped_patient_ids is not None:
                all_patients = [p for p in all_patients if p.id in scoped_patient_ids]

            serialized_patients = [serialize(p) for p in all_patients]
            # Redaction of clinical concern & consent audit from unauthorized roles
            if actor.role == 'accounts':
                serialized_patients = [
                    {k: v for k, v in p.items() if k in {'id', 'name', 'phone', 'age', 'sex', 'created'}}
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

    return output
