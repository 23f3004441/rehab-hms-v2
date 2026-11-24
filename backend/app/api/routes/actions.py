"""
Command & Action Execution Engine (CQRS Pattern)
Routes all transactional mutations through a validated, idempotent action dispatcher.
"""
import hashlib
import json
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import ValidationError
from sqlalchemy.orm import Session

from ...core.security import identity
from ...models import Audit, Command, RoleDefinition
from ...schemas import ROLES, SCHEMAS
from ...services import apply, lock_writes
from ..deps import get_db

router = APIRouter(prefix="/actions", tags=["Command Engine"])

ACTION_PERMISSIONS = {
    'patient': ('patient_management', 'create'),
    'patientUpdate': ('patient_management', 'edit'),
    'assessment': ('clinical_assessment', 'create'),
    'plan': ('care_planning', 'create'),
    'schedulePlanSessions': ('care_planning', 'edit'),
    'discharge': ('care_planning', 'sign'),
    'assignPatient': ('patient_management', 'edit'),
    'unassignPatient': ('patient_management', 'edit'),
    'book': ('scheduling', 'create'),
    'status': ('scheduling', 'edit'),
    'complete': ('therapy_sessions', 'create'),
    'signNote': ('therapy_sessions', 'sign'),
    'amendNote': ('therapy_sessions', 'sign'),
    'review': ('progress_outcomes', 'create'),
    'messagingPermission': ('patient_management', 'edit'),
    'notificationSend': ('patient_management', 'edit'),
    'notificationRetry': ('patient_management', 'edit'),
    'notificationManual': ('patient_management', 'edit'),
    'measureTrack': ('progress_outcomes', 'edit'),
    'measureUpdate': ('progress_outcomes', 'edit'),
    'measureRetire': ('progress_outcomes', 'edit'),
    'measureReorder': ('progress_outcomes', 'edit'),
    'measureSuggestionDismiss': ('progress_outcomes', 'edit'),
    'outcomeReview': ('progress_outcomes', 'create'),
    'outcomeReviewUpdate': ('progress_outcomes', 'edit'),
    'admit': ('nursing_ward_care', 'create'),
    'bedReady': ('nursing_ward_care', 'edit'),
    'roomBedConfigure': ('nursing_ward_care', 'edit'),
    'bedAdd': ('nursing_ward_care', 'edit'),
    'bedDelete': ('nursing_ward_care', 'delete'),
    'assignWard': ('staff_security', 'edit'),
    'unassignWard': ('staff_security', 'edit'),
    'nursingObservation': ('nursing_ward_care', 'create'),
    'nursingTaskCreate': ('nursing_ward_care', 'create'),
    'nursingTaskComplete': ('nursing_ward_care', 'edit'),
    'shiftHandoverCreate': ('nursing_ward_care', 'create'),
    'shiftHandoverAck': ('nursing_ward_care', 'sign'),
    'pay': ('billing_payments', 'create'),
    'payment': ('billing_payments', 'create'),
    'closeDay': ('billing_payments', 'create'),
    'settings': ('staff_security', 'edit'),
    'autoCorrectSettingsUpdate': ('staff_security', 'edit'),
    'reopenDay': ('staff_security', 'edit'),
    'user': ('staff_security', 'create'),
    'userUpdate': ('staff_security', 'edit'),
    'userResetPassword': ('staff_security', 'edit'),
    'revokeSessions': ('staff_security', 'edit'),
    'userDelete': ('staff_security', 'delete'),
    'roleCreate': ('staff_security', 'create'),
    'roleUpdate': ('staff_security', 'edit'),
    'roleDelete': ('staff_security', 'delete'),
    'transferBed': ('nursing_ward_care', 'edit'),
    'enquiryConvert': ('patient_management', 'edit'),
    'enquiryStage': ('patient_management', 'edit'),
    'homeVisitCreate': ('care_planning', 'create'),
    'homeVisitComplete': ('therapy_sessions', 'edit'),
    'clinicalDischarge': ('care_planning', 'sign'),
    'invoiceCreate': ('billing_payments', 'create'),
    'invoicePay': ('billing_payments', 'create'),
    'inventoryItem': ('billing_payments', 'edit'),
    'inventoryUsage': ('therapy_sessions', 'edit'),
    'exercise': ('therapy_sessions', 'edit'),
    'therapyTemplateSave': ('therapy_sessions', 'create'),
    'followupAction': ('care_planning', 'edit'),
    'hrmsEmployeeCreate': ('hrms', 'create'),
    'hrmsEmployeeUpdate': ('hrms', 'edit'),
    'hrmsEmployeeStatus': ('hrms', 'edit'),
    'hrmsEmployeeDocument': ('hrms', 'edit'),
    'hrmsAttendanceMark': ('hrms', 'edit'),
    'hrmsAttendanceCheckIn': ('hrms', 'create'),
    'hrmsAttendanceCheckOut': ('hrms', 'create'),
    'hrmsLeaveRequest': ('hrms', 'create'),
    'hrmsLeaveReview': ('hrms', 'sign'),
    'hrmsShiftCreate': ('hrms', 'edit'),
    'hrmsShiftUpdate': ('hrms', 'edit'),
    'hrmsShiftDelete': ('hrms', 'edit'),
    'hrmsPayrollGenerate': ('hrms', 'sign'),
    'hrmsPayrollUpdate': ('hrms', 'edit'),
    'hrmsPayrollProcess': ('hrms', 'sign'),
    'hrmsPerformanceCreate': ('hrms', 'edit'),
    'hrmsPerformanceUpdate': ('hrms', 'edit'),
    'hrmsTrainingCreate': ('hrms', 'edit'),
    'hrmsTrainingUpdate': ('hrms', 'edit'),
    'pharmacyMedicineCreate': ('pharmacy', 'create'),
    'pharmacyMedicineUpdate': ('pharmacy', 'edit'),
    'pharmacyMedicineDelete': ('pharmacy', 'delete'),
    'pharmacySupplierCreate': ('pharmacy', 'create'),
    'pharmacySupplierUpdate': ('pharmacy', 'edit'),
    'pharmacySupplierDelete': ('pharmacy', 'delete'),
    'pharmacyPurchaseCreate': ('pharmacy', 'create'),
    'pharmacySaleCreate': ('pharmacy', 'create'),
    'pharmacyBillPay': ('pharmacy', 'create'),
    'pharmacyPrescriptionCreate': ('pharmacy', 'create'),
    'pharmacyPrescriptionDispense': ('pharmacy', 'edit'),
    'pharmacyPrescriptionCancel': ('pharmacy', 'edit'),
    'diagnosticRequestCreate': ('lab_diagnostics', 'create'),
    'diagnosticRequestUpdate': ('lab_diagnostics', 'edit'),
    'diagnosticRequestCancel': ('lab_diagnostics', 'delete'),
    'diagnosticReferralCreate': ('lab_diagnostics', 'create'),
    'diagnosticReferralCancel': ('lab_diagnostics', 'delete'),
    'diagnosticReportUpload': ('lab_diagnostics', 'create'),
    'diagnosticReportReview': ('lab_diagnostics', 'sign'),
    'diagnosticCentreCreate': ('lab_diagnostics', 'create'),
    'diagnosticCentreUpdate': ('lab_diagnostics', 'edit'),
    'diagnosticCatalogueCreate': ('lab_diagnostics', 'create'),
    'diagnosticCatalogueUpdate': ('lab_diagnostics', 'edit'),
}

@router.post("/{action}")
def execute_command(action: str, body: dict, request: Request, db: Session = Depends(get_db)):
    """
    Executes a clinical or administrative command.
    Ensures idempotency, validates against schema, and performs RBAC verification.
    """
    if action not in SCHEMAS:
        raise HTTPException(404, "Unknown action.")

    try:
        payload = SCHEMAS[action].model_validate(body)
    except ValidationError as exc:
        print(f"[ACTION VALIDATION ERROR {action}]:", exc.errors())
        raise HTTPException(422, "; ".join(
            (".".join(map(str, e["loc"])) + ": " if e["loc"] else "") + e["msg"].removeprefix("Value error, ")
            for e in exc.errors()
        ))

    key = request.headers.get("Idempotency-Key", "")
    if not (16 <= len(key) <= 100):
        raise HTTPException(422, "A valid Idempotency-Key (16-100 characters) is required.")

    # Mask sensitive password fields from the request fingerprint
    safe_dump = payload.model_dump(mode="json")
    for pw in ("password", "new_password", "current_password"):
        if pw in safe_dump:
            safe_dump[pw] = "***"
    fingerprint = hashlib.sha256((action + json.dumps(safe_dump, sort_keys=True)).encode()).hexdigest()

    # Identify the signed-in user from the session cookie (CSRF-checked write)
    allow_pw_only = action in {"firstLoginPassword", "changePassword"}
    user, _ = identity(db, request, True, allow_must_change_password=allow_pw_only)

    # Permission evaluation: super_admin and admin have full unrestricted access to test and execute all actions
    has_perm = False
    if allow_pw_only or user.role in ("super_admin", "SUPER_ADMIN", "admin"):
        has_perm = True
    else:
        role_def = db.get(RoleDefinition, user.role)
        if role_def and role_def.permissions:
            req = ACTION_PERMISSIONS.get(action)
            if req:
                mod, ptype = req
                mperms = role_def.permissions.get(mod, {})
                if mperms.get("view", False):
                    if ptype in ("sign", "approve"):
                        has_perm = bool(mperms.get("sign", False) or mperms.get("approve", False))
                    elif ptype == "delete":
                        has_perm = bool(mperms.get("delete", False) or mperms.get("edit", False))
                    else:
                        has_perm = bool(mperms.get(ptype, False))
        elif action in ROLES.get(user.role, set()):
            has_perm = True

    # The identity/role lookups above already auto-began a transaction
    # (SQLAlchemy 2.x), so commit/rollback it explicitly instead of db.begin().
    if not has_perm:
        db.add(Audit(actor=user.id, action="access_denied", entity_id=action))
        db.commit()
        raise HTTPException(403, "Your role cannot perform this action.")

    try:
        lock_writes(db)
        prior = db.get(Command, key)
        if prior:
            if prior.actor != user.id or prior.digest != fingerprint:
                raise HTTPException(409, "Request key already used for another operation.")
            db.rollback()
            return prior.result

        result = apply(db, action, payload, user)
        db.add(Command(key=key, actor=user.id, digest=fingerprint, result=result))
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise

