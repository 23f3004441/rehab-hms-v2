"""Atomic clinical and financial commands; browser state is never trusted."""
from datetime import datetime, date, timedelta, time as dt_time
import hashlib, json
from zoneinfo import ZoneInfo
from sqlalchemy import select, text, func, or_, delete, update
from fastapi import HTTPException
from .models import *
from .security import hasher, verify, revoke_user_sessions

def today() -> str:
    return datetime.now(ZoneInfo('Asia/Kolkata')).date().isoformat()

def now() -> datetime:
    return datetime.now(ZoneInfo('Asia/Kolkata'))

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
        'name': 'Admin',
        'description': 'Full centre administration, user management and system configuration',
        'patient_scope': 'all',
        'is_system': True,
        'permissions': {
            'patient_management': {'view': True, 'create': True, 'edit': True, 'sign': True, 'export': True},
            'clinical_assessment': {'view': True, 'create': True, 'edit': True, 'sign': True, 'export': True},
            'care_planning': {'view': True, 'create': True, 'edit': True, 'sign': True, 'export': True},
            'scheduling': {'view': True, 'create': True, 'edit': True, 'sign': True, 'export': True},
            'therapy_sessions': {'view': True, 'create': True, 'edit': True, 'sign': True, 'export': True},
            'progress_outcomes': {'view': True, 'create': True, 'edit': True, 'sign': True, 'export': True},
            'nursing_ward_care': {'view': True, 'create': True, 'edit': True, 'sign': True, 'export': True},
            'billing_payments': {'view': True, 'create': True, 'edit': True, 'sign': True, 'export': True},
            'reports': {'view': True, 'create': True, 'edit': True, 'sign': True, 'export': True},
            'reports_analytics': {'view': True, 'create': True, 'edit': True, 'sign': True, 'export': True},
            'discharge_followup': {'view': True, 'create': True, 'edit': True, 'sign': True, 'export': True},
            'equipment_inventory': {'view': True, 'create': True, 'edit': True, 'sign': True, 'export': True},
            'staff_security': {'view': True, 'create': True, 'edit': True, 'sign': True, 'export': True},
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

    if pid and action != 'admit':
        get_patient(db, pid)
        # Check patient scope for therapist and nurse
        scoped_ids = get_authorized_patient_ids(db, actor)
        if scoped_ids is not None:
            require(pid in scoped_ids, 'You are not authorised for this patient.', 403)

    entity = None
    if action == 'patient':
        # Block duplicate phone numbers unless explicitly confirmed by user
        confirm_dup = getattr(x, 'confirm_duplicate', False) or data.get('confirm_duplicate', False)
        if not confirm_dup:
            dup_phone = db.scalar(select(Patient.id).where(Patient.phone == x.phone).limit(1))
            require(not dup_phone, f'Phone number {x.phone} is already registered to another patient.', 409)
        p_count = db.scalar(select(func.count(Patient.id))) or 0
        is_enq = getattr(x, 'is_enquiry', False) or getattr(x, 'status', 'Active') == 'Enquiry'
        p_code = f"ENQ-{p_count + 1:04d}" if is_enq else f"PT-{p_count + 1:04d}"
        p_status = 'Enquiry' if is_enq else 'Active'
        c_setting = data.get('care_setting', 'Outpatient')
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
            'care_setting': c_setting,
            'priority': p_priority,
            'blood_group': b_group,
            'payer_type': p_type,
            'created': today(),
            'consentRecordedBy': actor.id,
            'consentRecordedByName': actor.name,
            'consentRecordedAt': now().isoformat(),
            'treatment_consent': getattr(x, 'treatment_consent', True),
            'privacy_consent': getattr(x, 'privacy_consent', True)
        }
        entity = Patient(
            name=x.name,
            phone=x.phone,
            patient_code=p_code,
            status=p_status,
            care_setting=c_setting,
            dob=p_dob,
            gender=p_gender,
            blood_group=b_group,
            payer_type=p_type,
            priority=p_priority,
            data=p_data
        )
        db.add(entity)
        db.flush()

        # Registration fee handling (Billing invoice & ledger charge)
        reg_fee = float(data.get('registration_fee') or 0)
        pay_opt = data.get('payment_option', 'Pay at billing')
        pay_mode = data.get('payment_mode', 'Cash') or 'Cash'
        if reg_fee > 0 and not is_enq:
            inv_count = db.scalar(select(func.count(Invoice.id))) or 0
            inv_code = f"INV-{inv_count + 1:04d}"
            paid_amt = reg_fee if pay_opt == 'Paid now' else 0.0
            inv_status = 'Paid' if paid_amt >= reg_fee else 'Unpaid'
            inv_items = [{
                'source': 'registration_fee',
                'description': 'Patient Registration Fee',
                'amount': reg_fee,
                'quantity': 1,
                'item_id': None
            }]
            payments = []
            if paid_amt > 0:
                payments.append({
                    'amount': paid_amt,
                    'mode': pay_mode,
                    'date': today(),
                    'reference': 'At Registration',
                    'collected_by': actor.name
                })
            inv = Invoice(
                patient=entity.id,
                care_plan_id=None,
                date=today(),
                total=reg_fee,
                paid_amount=paid_amt,
                status=inv_status,
                data={
                    'invoice_id': inv_code,
                    'patient_id': entity.id,
                    'patient_code': p_code,
                    'patient_name': x.name,
                    'date': today(),
                    'line_items': inv_items,
                    'subtotal': reg_fee,
                    'tax': 0,
                    'discount': 0,
                    'total': reg_fee,
                    'paid_amount': paid_amt,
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
            if reg_fee > 0:
                charge(db, entity.id, int(round(reg_fee * 100)), 'Registration fee', f'reg_fee:{entity.id}', actor)
            if paid_amt > 0:
                db.add(Payment(id=uid(), patient=entity.id, date=today(), amount=int(round(paid_amt * 100)), method=pay_mode or 'Cash', reference=f'reg:{entity.id}', author=actor.id))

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
        p_data['patient_id'] = f"PT-{p_count + 1:04d}"
        p_data['status'] = 'Active'
        p_data['converted_at'] = now().isoformat()
        p_data['converted_by'] = actor.name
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
        updated_data = dict(p.data or {})
        for field, val in data.items():
            if field not in ('patient', 'name', 'phone') and val is not None:
                updated_data[field] = val
        if updated_data.get('referral_source') == 'Self / Walk-in':
            for field in ('referring_doctor', 'referral_center', 'referral_date'):
                updated_data.pop(field, None)
        updated_data['lastModified'] = now().isoformat()
        updated_data['lastModifiedBy'] = actor.name
        p.data = updated_data
        entity = p

    elif action == 'assessment':
        require(actor.role in ('clinical_lead', 'therapist', 'admin'), 'Reception or unauthorized staff cannot record clinical assessments.', 403)
        aid = data.get('assessment_id')
        entity = None
        req_status = data.get('status', 'Draft')

        # Check role permission for signing
        if req_status == 'Signed' or data.get('doctor_action') == 'approve' or data.get('signed') is True:
            require(actor.role in ('clinical_lead', 'admin'), 'Only a doctor or clinical lead may sign and finalize an assessment.', 403)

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
                    for k, v in data.items():
                        if k not in ('patient', 'assessment_id') and v is not None:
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
                entity = existing
        
        if not entity:
            ast_count = db.scalar(select(func.count(Assessment.id))) or 0
            as_code = f"AS-{ast_count + 1:04d}"
            ast_data = {
                **data,
                'assessment_id': as_code,
                'date': data.get('assessment_date') or today(),
                'clinician': actor.name,
                'clinician_role': actor.role,
                'status': req_status
            }
            if req_status == 'Signed':
                ast_data['signed_by'] = actor.name
                ast_data['signed_at'] = now().strftime('%d %b %Y, %H:%M')

            entity = Assessment(
                patient=pid,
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

        # Update patient record with diagnosis and setting
        p_rec = db.get(Patient, pid)
        if p_rec:
            p_data = dict(p_rec.data or {})
            if entity.diagnosis:
                p_data['diagnosis'] = entity.diagnosis
            if entity.care_setting:
                p_data['care_setting'] = entity.care_setting
                p_rec.care_setting = entity.care_setting
            p_rec.data = p_data

    elif action == 'plan':
        # Pre-condition: Must have a signed assessment
        signed_ast = db.scalar(select(Assessment).where(Assessment.patient == pid).order_by(Assessment.created_at.desc()).limit(1))
        require(signed_ast is not None, 'Record an assessment first before creating a care plan.', 400)
        ast_data = dict(signed_ast.data or {})
        require(ast_data.get('status') == 'Signed' or signed_ast.status == 'Signed', 'Care plans can only be created from a finalized, signed clinical assessment.', 400)

        plan_id = data.get('plan_id')
        entity = None
        is_approval = data.get('approve_and_book') or data.get('status') == 'Active'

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
                if is_approval:
                    existing_data['status'] = 'Active'
                    existing_data['approved_by'] = actor.name
                    existing_data['approved_at'] = now().strftime('%d %b %Y, %H:%M')
                    existing.approved_by = actor.name
                    existing.status = 'Active'
                existing.version = existing_data['version_number']
                existing.data = existing_data
                entity = existing

        if not entity:
            c_count = db.scalar(select(func.count(Plan.id))) or 0
            cp_code = f"CP-{c_count + 1:04d}"
            plan_status = 'Active' if is_approval else data.get('status', 'Draft')
            plan_data = {
                **data,
                'care_plan_id': cp_code,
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

            entity = Plan(
                patient=pid,
                author=actor.id,
                plan_code=cp_code,
                status=plan_status,
                diagnosis=plan_data['diagnosis'],
                care_setting=data.get('care_setting', 'OPD'),
                total_sessions=data.get('total_sessions', 12),
                sessions_done=0,
                version=1,
                approved_by=actor.name if is_approval else None,
                data=plan_data
            )
            db.add(entity)
            db.flush()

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

            # B. Automatically create appointment series in Scheduling
            per_week = data.get('sessions_per_week', 3)
            c_setting = data.get('care_setting', 'OPD')
            cur_date = date.today() + timedelta(days=1)
            sessions_scheduled = 0
            therapist_id = actor.id if actor.role == 'therapist' else (db.scalar(select(User.id).where(User.role == 'therapist', User.active == True).limit(1)) or actor.id)
            while sessions_scheduled < tot_sess:
                if cur_date.weekday() != 6:  # Skip Sunday
                    room_name = 'Bedside' if c_setting == 'IPD' else ('Home visit' if c_setting == 'Home' else 'Therapy 1')
                    new_appt = Appointment(
                        patient=pid,
                        plan=entity.id,
                        therapist=therapist_id,
                        date=cur_date.isoformat(),
                        time="10:00",
                        duration=data.get('session_duration', 45),
                        room=room_name,
                        status='Scheduled'
                    )
                    db.add(new_appt)
                    sessions_scheduled += 1
                    cur_date += timedelta(days=(7 // per_week) if per_week > 0 else 2)
                else:
                    cur_date += timedelta(days=1)

            # C. If Home Visit care setting, schedule initial home visit record
            if c_setting == 'Home':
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

    elif action == 'admit':
        settings = db.get(Settings, 1)
        require(settings and settings.data.get('bedPolicyConfirmed'), 'Administrator must confirm overnight-bed and tariff policy in Settings.')
        require(data['start'] <= today(), 'Admission date cannot be in the future.')
        bed = db.get(Bed, x.bed)
        require(bed and bed.status == 'Ready', 'Bed is not ready.')
        if actor.role == 'nurse':
            wards = get_nurse_wards(db, actor)
            require(bed.room in wards, 'You are not assigned to the ward for this bed.', 403)
        require(not db.scalar(select(Admission.id).where(Admission.status == 'Active', Admission.bed == x.bed)), 'Bed is occupied.')
        require(not db.scalar(select(Admission.id).where(Admission.status == 'Active', Admission.patient == pid)), 'Patient has an active admission.')
        adm_count = db.scalar(select(func.count(Admission.id))) or 0
        adm_code = f"ADM-{adm_count + 1:04d}"
        entity = Admission(patient=pid, bed=x.bed, status='Active', admission_code=adm_code, data={
            **data,
            'admission_id': adm_code,
            'admission_code': adm_code,
            'admit_date': str(data['start']),
            'admitting_doctor': data.get('admitting_doctor') or actor.name,
            'reason': data.get('reason', 'Inpatient rehabilitation'),
            'expected_stay': data.get('expected_stay', 7),
            'insurance_preauth': data.get('insurance_preauth', ''),
            'ward': bed.room
        })
        pt = db.get(Patient, pid)
        if pt:
            pt.care_setting = 'IPD'
            pt.status = 'Active'
            p_dict = dict(pt.data or {})
            p_dict['care_setting'] = 'IPD'
            pt.data = p_dict
        charge(db, pid, x.rate, f'Inpatient admission deposit / day-1 ({bed.room} - {bed.id})', 'admission:' + x.bed, actor)

    elif action == 'book':
        plan = db.get(Plan, x.plan) if (x.plan and x.plan != 'auto') else None
        if not plan:
            plan = db.scalar(select(Plan).where(Plan.patient == pid, Plan.status == 'Active').limit(1))
        if not plan:
            cp_count = db.scalar(select(func.count(Plan.id))) or 0
            cp_code = f"CP-{cp_count + 1:04d}"
            plan = Plan(
                patient=pid,
                author=actor.id,
                plan_code=cp_code,
                status='Active',
                diagnosis='Initial Clinical Assessment & Rehabilitation',
                care_setting=data.get('care_setting', 'OPD'),
                total_sessions=4,
                sessions_done=0,
                version=1,
                approved_by=actor.name if actor.role in {'clinical_lead', 'admin'} else None,
                data={
                    'plan_id': cp_code,
                    'setting': data.get('care_setting', 'OPD'),
                    'goal': 'Initial Clinical Assessment & Rehabilitation',
                    'target_date': today(),
                    'therapies': ['Physiotherapy Assessment'],
                    'sessions_per_week': 2,
                    'total_sessions': 4,
                    'session_duration': 45,
                    'fee_per_session': 1000,
                    'estimated_total': 4000
                }
            )
            db.add(plan)
            db.flush()
        x.plan = plan.id
        data['plan'] = plan.id
        therapist = db.get(User, x.therapist)
        require(therapist and therapist.active and therapist.role in {'therapist', 'clinical_lead'}, 'Select an active therapist.')
        t_val = x.time
        if isinstance(t_val, str):
            parts = [int(p) for p in t_val.split(':')]
            t_val = dt_time(parts[0], parts[1])
        start = t_val.hour * 60 + t_val.minute
        require(t_val.second == 0 and start + x.duration <= 1440, 'Invalid session time.')
        for a in db.scalars(select(Appointment).where(Appointment.date == data['date'], Appointment.status.not_in(['Cancelled', 'No-show']))):
            other = int(a.time[:2]) * 60 + int(a.time[3:])
            if a.patient == pid or a.therapist == x.therapist or a.room == x.room:
                require(not (start < other + a.duration and other < start + x.duration), 'Patient, therapist or room has an overlapping session.')
        appt_dict = {k: v for k, v in data.items() if k in {'patient', 'plan', 'therapist', 'date', 'duration', 'room'}}
        entity = Appointment(**appt_dict, time=t_val.strftime('%H:%M'), status='Scheduled')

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
            require(a.status != 'Completed', 'This session has already been completed. Double completion is blocked.')
            require(a.date <= today(), 'A future session cannot be completed.')
            a.status = 'Completed'
            ses_count = db.scalar(select(func.count(SessionNote.id))) or 0
            ses_code = f"SES-{ses_count + 1:04d}"
            
            # Increment sessions done on care plan
            plan = db.get(Plan, a.plan)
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

            entity = SessionNote(
                patient=pid,
                author=actor.id,
                appointment=a.id,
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
                    'duration': data.get('timer_seconds', 2700) // 60 or 45,
                }
            )

            # Bill session charge automatically
            fee_paise = int(x.fee or 75000)
            if data.get('bill_immediately', True):
                charge(db, pid, fee_paise, f'Physiotherapy Session ({ses_code})', 'session:' + a.id, actor)

            # Deduct stock for all equipment / consumables used
            eq_items = data.get('equipment_used') or data.get('consumable_used') or ''
            if eq_items:
                eq_names = [e.strip() for e in str(eq_items).split(',') if e.strip()]
                for eq_name in eq_names:
                    itm = db.scalar(select(InventoryItem).where(InventoryItem.name.ilike(f"%{eq_name}%")).limit(1))
                    if itm:
                        qty = 1
                        itm.quantity = max(0, itm.quantity - qty)
                        itm.status = 'In stock' if itm.quantity > itm.reorder_level else ('Low stock' if itm.quantity > 0 else 'Out of stock')
                        db.add(UsageLog(item_id=itm.id, session_id=a.id, patient_id=pid, quantity=qty, data={'used_by': actor.name, 'session': ses_code, 'item': itm.name}))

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
        hv_count = db.scalar(select(func.count(HomeVisit.id))) or 0
        hv_code = f"HV-{hv_count + 1:04d}"
        entity = HomeVisit(
            patient=pid,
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
        # Automatic Link 8: Invoice line for visit fee and travel charge, recorded in Progress
        v_fee = hv_data.get('visit_fee', 150000)
        t_fee = hv_data.get('travel_charge', 30000)
        charge(db, hv.patient, v_fee, f'Home visit fee ({hv_data.get("visit_id", "HV")})', 'homevisit_fee:' + hv.id, actor)
        charge(db, hv.patient, t_fee, f'Home visit travel charge ({hv_data.get("visit_id", "HV")})', 'homevisit_travel:' + hv.id, actor)

    elif action == 'clinicalDischarge':
        # Automatic Link 9:
        # A. Block if invoice is unpaid unless admin override
        unpaid = db.scalars(select(Invoice).where(Invoice.patient == pid, Invoice.status != 'Paid')).all()
        if unpaid and not x.admin_override:
            raise HTTPException(400, "Cannot discharge patient with outstanding unpaid balance without administrator override.")

        # B. If inpatient bed admission, mark cleaning then ready
        adm = db.scalar(select(Admission).where(Admission.patient == pid, Admission.status == 'Active').limit(1))
        if adm:
            adm.status = 'Discharged'
            bed = db.get(Bed, adm.bed)
            if bed:
                bed.status = 'Cleaning'

        # C. Set patient status to Discharged
        p = db.get(Patient, pid)
        if p:
            p_data = dict(p.data or {})
            p_data['status'] = 'Discharged'
            p.data = p_data

        # D. Automatically create 2-week and 6-week follow-up appointments
        f_therapist = data.get('therapist')
        if not f_therapist and data.get('care_plan_id'):
            c_plan = db.get(Plan, data['care_plan_id'])
            if c_plan and c_plan.data:
                f_therapist = c_plan.data.get('therapist')
        if not f_therapist:
            t_user = db.scalar(select(User.id).where(User.role == 'therapist', User.active == True).limit(1))
            f_therapist = t_user or actor.id

        d2 = (date.today() + timedelta(days=14)).isoformat()
        d6 = (date.today() + timedelta(days=42)).isoformat()
        a2 = Appointment(
            patient=pid,
            plan=data.get('care_plan_id') or '',
            therapist=f_therapist,
            date=d2,
            time="10:00",
            duration=30,
            room='Therapy 1',
            status='Booked'
        )
        db.add(a2)
        db.flush()
        a6 = Appointment(
            patient=pid,
            plan=data.get('care_plan_id') or '',
            therapist=f_therapist,
            date=d6,
            time="10:00",
            duration=30,
            room='Therapy 1',
            status='Booked'
        )
        db.add(a6)

        ds_count = db.scalar(select(func.count(Discharge.id))) or 0
        ds_code = f"DS-{ds_count + 1:04d}"
        entity = Discharge(
            patient=pid,
            care_plan_id=data.get('care_plan_id'),
            date=str(data['date']),
            reason=x.reason,
            status='Finalized',
            admin_override=x.admin_override,
            author=actor.id,
            data={**data, 'discharge_id': ds_code, 'followup_2w': d2, 'followup_6w': d6, 'clinician': actor.name}
        )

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
        payments.append({'amount': x.amount, 'method': x.method, 'reference': x.reference, 'date': today(), 'author': actor.name})
        inv_data['payments'] = payments
        inv.data = inv_data
        entity = inv
        db.add(Payment(patient=inv.patient, date=today(), amount=x.amount, method=x.method, reference=x.reference, author=actor.id))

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

    elif action == 'pay':
        require(x.method == 'Cash' or x.reference, 'Transaction reference is required.', 422)
        require(not db.scalar(select(DayClose.id).where(DayClose.date == today(), DayClose.status == 'Closed')), 'Today is closed. Ask an administrator to resolve the accounting period before further receipts.')
        entity = Payment(patient=pid, date=today(), amount=x.amount, method=x.method, reference=x.reference, author=actor.id)

    elif action == 'discharge':
        # Check outstanding billing balance
        charges_sum = sum(c.amount for c in db.scalars(select(Charge).where(Charge.patient == pid)))
        payments_sum = sum(p.amount for p in db.scalars(select(Payment).where(Payment.patient == pid)))
        unpaid_balance = charges_sum - payments_sum

        if unpaid_balance > 0:
            if not data.get('admin_override'):
                bal_inr = unpaid_balance / 100
                require(False, f"Discharge blocked: Patient has an unpaid invoice balance of ₹{bal_inr:,.0f}. Settle balance in Billing or have an Administrator enter an override.")
            else:
                require(actor.role == 'admin', "Only an Administrator can authorize a discharge override with unpaid balance.", 403)
                require(data.get('override_reason'), "Administrator override reason is required.")

        ds_count = db.scalar(select(func.count(Discharge.id))) or 0
        ds_code = f"DS-{ds_count + 1:04d}"
        end_d = date.fromisoformat(str(x.end)) if isinstance(x.end, str) else (x.end or date.today())

        # 1. Update patient status to Discharged
        pt = db.get(Patient, pid)
        if pt:
            pt.status = 'Discharged'
            p_dict = dict(pt.data or {})
            p_dict['status'] = 'Discharged'
            p_dict['discharged_date'] = end_d.isoformat()
            pt.data = p_dict

        # 2. Release active inpatient stay if applicable
        a = db.get(Admission, x.admission) if x.admission else db.scalar(select(Admission).where(Admission.patient == pid, Admission.status == 'Active').limit(1))
        if a and a.status == 'Active':
            start_d = date.fromisoformat(str(a.data.get('start', today())))
            days = max(1, (end_d - start_d).days)
            a.status = 'Discharged'
            a.data = {**a.data, 'discharge_date': end_d.isoformat(), 'days': days, 'dischargedBy': actor.id}
            b_obj = db.get(Bed, a.bed)
            if b_obj:
                b_obj.status = 'Cleaning'
            charge(db, pid, days * (a.data.get('rate') or 250000), f'Inpatient stay charges • {days} day(s)', 'admission:' + a.id, actor, end_d.isoformat())

        # 3. Create clinical discharge summary record
        entity = Discharge(
            patient=pid,
            author=actor.id,
            discharge_code=ds_code,
            date=end_d.isoformat(),
            reason=data.get('reason', 'Goals met'),
            status='Finalized',
            admin_override=bool(data.get('admin_override', False)),
            data={
                **data,
                'discharge_id': ds_code,
                'discharge_code': ds_code,
                'discharged_by': actor.name,
                'final_diagnosis': data.get('final_diagnosis', ''),
                'summary': data.get('summary', 'Patient met functional rehab goals successfully.'),
                'home_exercise_plan': data.get('home_exercise_plan', 'McKenzie extensions and bridging 2x daily.'),
                'precautions': data.get('precautions', 'Avoid lifting >10kg; maintain ergonomic posture.'),
                'medicines': data.get('medicines', 'As prescribed by physician.'),
                'red_flags': data.get('red_flags', 'Report immediately if numbness, bladder changes, or acute pain recur.'),
                'admin_override': bool(data.get('admin_override', False)),
                'override_reason': data.get('override_reason', '')
            }
        )

        # 4. Schedule 2-Week and 6-Week Follow-Up Appointments
        active_plan = db.scalar(select(Plan).where(Plan.patient == pid).order_by(Plan.created_at.desc()).limit(1))
        plan_id = active_plan.id if active_plan else ''
        therapist_id = actor.id

        if data.get('schedule_2wk_followup', True):
            two_wk_date = (end_d + timedelta(days=14)).isoformat()
            db.add(Appointment(
                patient=pid,
                plan=plan_id,
                therapist=therapist_id,
                date=two_wk_date,
                time='10:00',
                duration=30,
                room='Therapy 1',
                status='Scheduled'
            ))

        if data.get('schedule_6wk_followup', True):
            six_wk_date = (end_d + timedelta(days=42)).isoformat()
            db.add(Appointment(
                patient=pid,
                plan=plan_id,
                therapist=therapist_id,
                date=six_wk_date,
                time='10:30',
                duration=30,
                room='Therapy 1',
                status='Scheduled'
            ))

    elif action == 'transferBed':
        a = db.get(Admission, x.admission)
        require(a and a.status == 'Active', 'Active admission not found.')
        new_b = db.get(Bed, x.new_bed)
        require(new_b and new_b.status == 'Ready', 'New bed is not ready.')
        require(not db.scalar(select(Admission.id).where(Admission.status == 'Active', Admission.bed == x.new_bed)), 'New bed is already occupied.')
        old_b = db.get(Bed, a.bed)
        if old_b:
            old_b.status = 'Cleaning'
        a.bed = x.new_bed
        a_dict = dict(a.data or {})
        a_dict['transferred_at'] = today()
        a_dict['transfer_reason'] = data.get('reason', 'Ward re-assignment')
        a.data = a_dict
        entity = a

    elif action == 'followupAction':
        appt = db.get(Appointment, x.appointment)
        require(appt, 'Appointment not found.')
        if x.action_type == 'reschedule' and x.new_date:
            appt.date = str(x.new_date)
            appt.status = 'Scheduled'
        elif x.action_type == 'complete':
            appt.status = 'Completed'
        entity = appt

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
        if getattr(x, 'password', None):
            target.password_hash = hasher.hash(x.password)
        revoke_user_sessions(db, target.id)
        entity = target

    elif action == 'userDelete':
        target = db.get(User, x.user_id)
        require(target is not None, 'User not found.', 404)
        require(target.role != 'admin' and target.username != 'admin', 'The Admin account cannot be deleted.', 400)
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

        db.delete(target)
        entity = None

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

    elif action == 'roleDelete':
        role_def = db.get(RoleDefinition, x.role_id)
        require(role_def is not None, 'Role not found.', 404)
        require(role_def.id != 'admin' and not role_def.is_system, 'The Admin role cannot be deleted.', 400)
        assigned_users = db.scalar(select(func.count(User.id)).where(User.role == role_def.id))
        require(assigned_users == 0, f'Cannot delete role: {assigned_users} staff member(s) currently assigned to this role.', 400)
        revoke_role_sessions(db, role_def.id)
        db.delete(role_def)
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

    if entity is not None:
        db.add(entity)
        db.flush()
        audit_entity_id = str(getattr(entity, 'id', ''))
    else:
        db.flush()
        audit_entity_id = str(data.get('user_id') or data.get('role_id') or '')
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
    'homeVisits': HomeVisit,
    'clinicalDischarges': Discharge,
    'invoices': Invoice,
    'inventoryItems': InventoryItem,
    'inventoryUsageLogs': UsageLog,
    'exercises': Exercise,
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
    clinical_priv = actor.role in {'admin', 'clinical_lead', 'therapist'}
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
        'exercises': [serialize(e) for e in rows(db, Exercise)],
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

            # Order latest registered person first
            all_patients.sort(key=lambda p: (
                (p.data or {}).get('consentRecordedAt') or (p.data or {}).get('created') or '',
                p.patient_code or (p.data or {}).get('patient_id') or '',
                p.id
            ), reverse=True)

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
