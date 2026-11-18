"""
Lab & Diagnostics Domain Services: Requests, External Referrals, Reports & Partner Labs
Rehab Hospital External Referral Architecture
"""
from datetime import datetime, timezone, date
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import select, update, desc, func
from .models import (
    DiagnosticTestCatalogue,
    ExternalDiagnosticCentre,
    DiagnosticTestRequest,
    ExternalLabReferral,
    DiagnosticReport,
    Patient,
    User,
    uid,
    now
)

DIAGNOSTIC_ACTIONS = {
    'diagnosticRequestCreate',
    'diagnosticRequestUpdate',
    'diagnosticRequestCancel',
    'diagnosticReferralCreate',
    'diagnosticReferralCancel',
    'diagnosticReportUpload',
    'diagnosticReportReview',
    'diagnosticCentreCreate',
    'diagnosticCentreUpdate',
    'diagnosticCatalogueCreate',
    'diagnosticCatalogueUpdate',
}

def require(condition: bool, message: str, status_code: int = 400):
    if not condition:
        raise HTTPException(status_code, message)

def _generate_number(db, prefix: str, model_cls, field_attr) -> str:
    """Generates sequential tracking numbers like TR-2026-0001, REF-2026-0001, RPT-2026-0001."""
    curr_year = datetime.now().strftime("%Y")
    base_prefix = f"{prefix}-{curr_year}-"
    # Find max existing matching number
    stmt = select(field_attr).where(field_attr.like(f"{base_prefix}%")).order_by(desc(field_attr)).limit(1)
    last_val = db.scalar(stmt)
    if last_val and last_val.startswith(base_prefix):
        try:
            seq = int(last_val.replace(base_prefix, "")) + 1
        except Exception:
            seq = db.query(func.count(model_cls.id)).scalar() + 1
    else:
        seq = db.query(func.count(model_cls.id)).scalar() + 1
    return f"{base_prefix}{seq:04d}"


def _get_val(obj, key, default=''):
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)

def apply_diagnostic_action(db, action: str, x, data: dict, actor: User):
    """Executes validated diagnostic commands inside the transaction."""
    curr_date = datetime.now().strftime("%Y-%m-%d")

    # 1. CREATE TEST REQUEST
    if action == 'diagnosticRequestCreate':
        patient = db.get(Patient, x.patient_id)
        require(patient is not None, "Patient not found.", 404)

        req_no = _generate_number(db, "TR", DiagnosticTestRequest, DiagnosticTestRequest.request_number)
        
        # Serialize test items
        serialized_items = []
        for t in (x.tests or []):
            serialized_items.append({
                'test_code': _get_val(t, 'test_code', ''),
                'test_name': _get_val(t, 'test_name', ''),
                'category': _get_val(t, 'category', 'Blood Tests'),
                'notes': _get_val(t, 'notes', '')
            })

        req = DiagnosticTestRequest(
            request_number=req_no,
            patient_id=patient.id,
            patient_name=patient.name,
            patient_code=patient.patient_code or f"PT-{patient.id[:4]}",
            encounter_id=x.encounter_id,
            category=x.category or 'Blood Tests',
            priority=x.priority or 'Routine',
            clinical_reason=x.clinical_reason or '',
            special_instructions=x.special_instructions or '',
            requested_by=actor.id,
            requested_by_name=actor.name,
            request_date=curr_date,
            status='Requested',
            items=serialized_items,
            data={}
        )
        db.add(req)
        db.flush()

        # Optional auto referral shortcut
        if getattr(x, 'auto_referral', False) and getattr(x, 'external_lab_id', None):
            centre = db.get(ExternalDiagnosticCentre, x.external_lab_id)
            if centre:
                ref_no = _generate_number(db, "REF", ExternalLabReferral, ExternalLabReferral.referral_number)
                ref = ExternalLabReferral(
                    referral_number=ref_no,
                    request_id=req.id,
                    patient_id=patient.id,
                    patient_name=patient.name,
                    patient_code=req.patient_code,
                    external_lab_id=centre.id,
                    external_lab_name=centre.name,
                    referral_date=curr_date,
                    priority=req.priority,
                    sample_collection_mode=getattr(x, 'collection_mode', 'Centre Walk-in') or 'Centre Walk-in',
                    status='Sent',
                    tests_referred=serialized_items,
                    referral_notes=req.special_instructions,
                    referred_by=actor.id,
                    referred_by_name=actor.name,
                    data={}
                )
                db.add(ref)
                db.flush()
                req.status = 'Referred'
                req.referral_id = ref.id

        return req

    # 2. UPDATE TEST REQUEST
    elif action == 'diagnosticRequestUpdate':
        req = db.get(DiagnosticTestRequest, x.request_id)
        require(req is not None, "Test request not found.", 404)
        require(req.status not in ('Completed', 'Cancelled'), f"Cannot edit a request that is already {req.status}.", 400)

        req.priority = x.priority or req.priority
        req.clinical_reason = x.clinical_reason if x.clinical_reason is not None else req.clinical_reason
        req.special_instructions = x.special_instructions if x.special_instructions is not None else req.special_instructions
        
        if x.tests:
            serialized_items = []
            for t in x.tests:
                serialized_items.append({
                    'test_code': _get_val(t, 'test_code', ''),
                    'test_name': _get_val(t, 'test_name', ''),
                    'category': _get_val(t, 'category', 'Blood Tests'),
                    'notes': _get_val(t, 'notes', '')
                })
            req.items = serialized_items

        return req

    # 3. CANCEL TEST REQUEST
    elif action == 'diagnosticRequestCancel':
        req = db.get(DiagnosticTestRequest, x.request_id)
        require(req is not None, "Test request not found.", 404)
        require(req.status != 'Completed', "Cannot cancel an already completed test request.", 400)

        req.status = 'Cancelled'
        req.cancellation_reason = x.reason or 'Cancelled by user'
        
        # If there is a linked referral, cancel it too
        if req.referral_id:
            ref = db.get(ExternalLabReferral, req.referral_id)
            if ref and ref.status != 'Completed':
                ref.status = 'Cancelled'

        return req

    # 4. CREATE EXTERNAL LAB REFERRAL
    elif action == 'diagnosticReferralCreate':
        req = db.get(DiagnosticTestRequest, x.request_id)
        require(req is not None, "Test request not found.", 404)
        require(req.status in ('Requested', 'Referred'), f"Cannot refer request in '{req.status}' status.", 400)

        centre = db.get(ExternalDiagnosticCentre, x.external_lab_id)
        require(centre is not None, "External diagnostic centre not found.", 404)

        ref_no = _generate_number(db, "REF", ExternalLabReferral, ExternalLabReferral.referral_number)
        ref = ExternalLabReferral(
            referral_number=ref_no,
            request_id=req.id,
            patient_id=req.patient_id,
            patient_name=req.patient_name,
            patient_code=req.patient_code,
            external_lab_id=centre.id,
            external_lab_name=centre.name,
            referral_date=curr_date,
            priority=x.priority or req.priority,
            sample_collection_mode=x.sample_collection_mode or 'Centre Walk-in',
            status='Sent',
            tests_referred=req.items or [],
            referral_notes=x.referral_notes or req.special_instructions or '',
            referred_by=actor.id,
            referred_by_name=actor.name,
            data={}
        )
        db.add(ref)
        db.flush()

        req.status = 'Referred'
        req.referral_id = ref.id
        return ref

    # 5. CANCEL EXTERNAL LAB REFERRAL
    elif action == 'diagnosticReferralCancel':
        ref = db.get(ExternalLabReferral, x.referral_id)
        require(ref is not None, "Referral not found.", 404)
        require(ref.status != 'Completed', "Cannot cancel an already completed referral.", 400)

        ref.status = 'Cancelled'
        if ref.request_id:
            req = db.get(DiagnosticTestRequest, ref.request_id)
            if req and req.status == 'Referred':
                req.status = 'Requested'  # Roll back to Requested so it can be re-referred
                req.referral_id = None

        return ref

    # 6. UPLOAD LAB REPORT
    elif action == 'diagnosticReportUpload':
        patient = db.get(Patient, x.patient_id)
        require(patient is not None, "Patient not found.", 404)

        rpt_no = _generate_number(db, "RPT", DiagnosticReport, DiagnosticReport.report_number)

        # Serialize parameters if any
        param_list = []
        for p in (x.parameters or []):
            param_list.append({
                'name': _get_val(p, 'name', ''),
                'value': _get_val(p, 'value', ''),
                'unit': _get_val(p, 'unit', ''),
                'reference_range': _get_val(p, 'reference_range', ''),
                'flag': _get_val(p, 'flag', 'Normal')
            })

        lab_name = x.external_lab_name or ''
        lab_id = x.external_lab_id
        if lab_id and not lab_name:
            c = db.get(ExternalDiagnosticCentre, lab_id)
            if c:
                lab_name = c.name

        rpt = DiagnosticReport(
            report_number=rpt_no,
            request_id=x.request_id,
            referral_id=x.referral_id,
            patient_id=patient.id,
            patient_name=patient.name,
            patient_code=patient.patient_code or f"PT-{patient.id[:4]}",
            test_name=x.test_name,
            category=x.category or 'Blood Tests',
            external_lab_id=lab_id,
            external_lab_name=lab_name,
            report_date=x.report_date or curr_date,
            file_url=x.file_url or '',
            file_name=x.file_name or '',
            file_size=x.file_size or 0,
            file_type=getattr(x, 'file_type', '') or 'application/pdf',
            findings_summary=x.findings_summary or '',
            impression=x.impression or '',
            is_abnormal=bool(x.is_abnormal),
            parameters=param_list,
            status='Pending Review',
            clinical_notes='',
            data={}
        )
        db.add(rpt)
        db.flush()

        # Update linked request and referral status
        if x.request_id:
            req = db.get(DiagnosticTestRequest, x.request_id)
            if req and req.status not in ('Completed', 'Cancelled'):
                req.status = 'Report Received'
                req.report_id = rpt.id
        if x.referral_id:
            ref = db.get(ExternalLabReferral, x.referral_id)
            if ref and ref.status not in ('Completed', 'Cancelled'):
                ref.status = 'Report Received'

        return rpt

    # 7. CLINICAL REVIEW & SIGN-OFF REPORT
    elif action == 'diagnosticReportReview':
        rpt = db.get(DiagnosticReport, x.report_id)
        require(rpt is not None, "Diagnostic report not found.", 404)

        rpt.status = 'Reviewed & Completed'
        rpt.reviewed_by = actor.id
        rpt.reviewed_by_name = actor.name
        rpt.reviewed_at = now()
        rpt.clinical_notes = x.clinical_notes or ''
        rpt.follow_up_recommendation = getattr(x, 'follow_up_recommendation', '') or ''

        # Update linked request and referral status to Completed
        if rpt.request_id:
            req = db.get(DiagnosticTestRequest, rpt.request_id)
            if req and req.status != 'Cancelled':
                req.status = 'Completed'
        if rpt.referral_id:
            ref = db.get(ExternalLabReferral, rpt.referral_id)
            if ref and ref.status != 'Cancelled':
                ref.status = 'Completed'

        return rpt

    # 8. PARTNER CENTRE CREATE
    elif action == 'diagnosticCentreCreate':
        code = x.centre_code or f"LAB-{x.name[:4].upper()}"
        centre = ExternalDiagnosticCentre(
            centre_code=code,
            name=x.name,
            contact_number=x.contact_number or '',
            email=x.email or '',
            address=x.address or '',
            contact_person=x.contact_person or '',
            active=bool(x.active if x.active is not None else True),
            notes=x.notes or '',
            data={}
        )
        db.add(centre)
        db.flush()
        return centre

    # 9. PARTNER CENTRE UPDATE
    elif action == 'diagnosticCentreUpdate':
        centre = db.get(ExternalDiagnosticCentre, x.centre_id)
        require(centre is not None, "Partner centre not found.", 404)
        if x.name:
            centre.name = x.name
        if x.centre_code:
            centre.centre_code = x.centre_code
        centre.contact_number = x.contact_number if x.contact_number is not None else centre.contact_number
        centre.email = x.email if x.email is not None else centre.email
        centre.address = x.address if x.address is not None else centre.address
        centre.contact_person = x.contact_person if x.contact_person is not None else centre.contact_person
        if x.active is not None:
            centre.active = bool(x.active)
        centre.notes = x.notes if x.notes is not None else centre.notes
        return centre

    # 10. CATALOGUE CREATE
    elif action == 'diagnosticCatalogueCreate':
        code = x.test_code.upper()
        existing = db.scalar(select(DiagnosticTestCatalogue).where(DiagnosticTestCatalogue.code == code))
        require(existing is None, f"Test code {code} already exists in catalogue.", 400)
        item = DiagnosticTestCatalogue(
            code=code,
            name=x.name,
            category=x.category or 'Blood Tests',
            sample_type=x.sample_type or '',
            fasting_required=bool(x.fasting_required),
            turnaround_hours=x.turnaround_hours or 24,
            estimated_cost=x.estimated_cost or 0,
            active=bool(x.active if x.active is not None else True),
            data={}
        )
        db.add(item)
        db.flush()
        return item

    # 11. CATALOGUE UPDATE
    elif action == 'diagnosticCatalogueUpdate':
        item = db.get(DiagnosticTestCatalogue, x.item_id)
        require(item is not None, "Catalogue item not found.", 404)
        if x.name:
            item.name = x.name
        if x.category:
            item.category = x.category
        item.sample_type = x.sample_type if x.sample_type is not None else item.sample_type
        if x.fasting_required is not None:
            item.fasting_required = bool(x.fasting_required)
        if x.turnaround_hours is not None:
            item.turnaround_hours = x.turnaround_hours
        if x.estimated_cost is not None:
            item.estimated_cost = x.estimated_cost
        if x.active is not None:
            item.active = bool(x.active)
        return item

    raise HTTPException(404, "Unknown diagnostic action.")


def diagnostic_state_payload(db, actor: User) -> dict:
    """Serializes all Diagnostic domain records for client state sync."""
    # 1. Test Requests (ordered newest first)
    reqs = db.scalars(select(DiagnosticTestRequest).order_by(desc(DiagnosticTestRequest.created_at))).all()
    requests_list = []
    for r in reqs:
        requests_list.append({
            'id': r.id,
            'request_number': r.request_number,
            'patient_id': r.patient_id,
            'patient_name': r.patient_name,
            'patient_code': r.patient_code,
            'encounter_id': r.encounter_id,
            'category': r.category,
            'priority': r.priority,
            'clinical_reason': r.clinical_reason,
            'special_instructions': r.special_instructions,
            'requested_by': r.requested_by,
            'requested_by_name': r.requested_by_name,
            'request_date': r.request_date,
            'status': r.status,
            'cancellation_reason': r.cancellation_reason,
            'items': r.items or [],
            'referral_id': r.referral_id,
            'report_id': r.report_id,
            'created_at': r.created_at.isoformat() if r.created_at else None,
        })

    # 2. External Lab Referrals
    refs = db.scalars(select(ExternalLabReferral).order_by(desc(ExternalLabReferral.created_at))).all()
    referrals_list = []
    for f in refs:
        referrals_list.append({
            'id': f.id,
            'referral_number': f.referral_number,
            'request_id': f.request_id,
            'patient_id': f.patient_id,
            'patient_name': f.patient_name,
            'patient_code': f.patient_code,
            'external_lab_id': f.external_lab_id,
            'external_lab_name': f.external_lab_name,
            'referral_date': f.referral_date,
            'priority': f.priority,
            'sample_collection_mode': f.sample_collection_mode,
            'status': f.status,
            'tests_referred': f.tests_referred or [],
            'referral_notes': f.referral_notes,
            'referred_by': f.referred_by,
            'referred_by_name': f.referred_by_name,
            'created_at': f.created_at.isoformat() if f.created_at else None,
        })

    # 3. Diagnostic Reports
    rpts = db.scalars(select(DiagnosticReport).order_by(desc(DiagnosticReport.created_at))).all()
    reports_list = []
    for p in rpts:
        reports_list.append({
            'id': p.id,
            'report_number': p.report_number,
            'request_id': p.request_id,
            'referral_id': p.referral_id,
            'patient_id': p.patient_id,
            'patient_name': p.patient_name,
            'patient_code': p.patient_code,
            'test_name': p.test_name,
            'category': p.category,
            'external_lab_id': p.external_lab_id,
            'external_lab_name': p.external_lab_name,
            'report_date': p.report_date,
            'file_url': p.file_url,
            'file_name': p.file_name,
            'file_size': p.file_size,
            'file_type': p.file_type,
            'findings_summary': p.findings_summary,
            'impression': p.impression,
            'is_abnormal': p.is_abnormal,
            'parameters': p.parameters or [],
            'status': p.status,
            'reviewed_by': p.reviewed_by,
            'reviewed_by_name': p.reviewed_by_name,
            'reviewed_at': p.reviewed_at.isoformat() if p.reviewed_at else None,
            'clinical_notes': p.clinical_notes,
            'follow_up_recommendation': p.follow_up_recommendation,
            'created_at': p.created_at.isoformat() if p.created_at else None,
        })

    # 4. External Diagnostic Centres
    centres = db.scalars(select(ExternalDiagnosticCentre).order_by(ExternalDiagnosticCentre.name)).all()
    centres_list = []
    for c in centres:
        centres_list.append({
            'id': c.id,
            'centre_code': c.centre_code,
            'name': c.name,
            'contact_number': c.contact_number,
            'email': c.email,
            'address': c.address,
            'contact_person': c.contact_person,
            'active': c.active,
            'notes': c.notes,
        })

    # 5. Diagnostic Test Catalogue
    cats = db.scalars(select(DiagnosticTestCatalogue).order_by(DiagnosticTestCatalogue.category, DiagnosticTestCatalogue.name)).all()
    catalogue_list = []
    for t in cats:
        catalogue_list.append({
            'id': t.id,
            'code': t.code,
            'name': t.name,
            'category': t.category,
            'sample_type': t.sample_type,
            'fasting_required': t.fasting_required,
            'turnaround_hours': t.turnaround_hours,
            'estimated_cost': t.estimated_cost,
            'active': t.active,
        })

    # 6. Aggregated Dashboard KPI Stats
    stats = {
        'total_requests': len(requests_list),
        'pending_referrals': sum(1 for r in requests_list if r['status'] == 'Requested'),
        'referred': sum(1 for r in requests_list if r['status'] == 'Referred'),
        'reports_received': sum(1 for r in requests_list if r['status'] == 'Report Received'),
        'completed_requests': sum(1 for r in requests_list if r['status'] == 'Completed'),
        'total_referrals': len(referrals_list),
        'total_reports': len(reports_list),
        'pending_reviews': sum(1 for p in reports_list if p['status'] == 'Pending Review'),
        'completed_reports': sum(1 for p in reports_list if p['status'] == 'Reviewed & Completed'),
        'abnormal_reports': sum(1 for p in reports_list if p['is_abnormal']),
        'total_centres': len(centres_list),
        'total_catalogue_tests': len(catalogue_list),
    }

    return {
        'diagnosticRequests': requests_list,
        'diagnosticReferrals': referrals_list,
        'diagnosticReports': reports_list,
        'diagnosticCentres': centres_list,
        'diagnosticCatalogue': catalogue_list,
        'diagnosticStats': stats,
    }
