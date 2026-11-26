"""
Central Rehabilitation Workflow Engine
Enforces canonical patient lifecycle stages, care setting transitions, and business rule invariants.

Workflow Stages:
  Registered -> Awaiting Consultation -> Consultation Scheduled -> Assessment In Progress ->
  Assessment Awaiting Approval -> Assessment Completed -> Care Plan Pending ->
  Care Plan Awaiting Approval -> [Care Pathway Decision]
    -> Inpatient: Awaiting Admission -> Active Rehabilitation (admitted)
    -> Home Visit: Home Visit Setup -> Active Rehabilitation (home service active)
    -> Assessment Only: Consultation Closure / Follow-up
  -> Clinical Review Due -> Discharge Review -> Discharge Approved -> Discharged -> Follow-up Pending -> Episode Closed
"""
from enum import Enum
from datetime import datetime, timezone
from typing import Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import select, func


class WorkflowStage(str, Enum):
    REGISTERED = "Registered"
    AWAITING_CONSULTATION = "Awaiting Consultation"
    CONSULTATION_SCHEDULED = "Consultation Scheduled"
    ASSESSMENT_IN_PROGRESS = "Assessment In Progress"
    ASSESSMENT_AWAITING_APPROVAL = "Assessment Awaiting Approval"
    ASSESSMENT_COMPLETED = "Assessment Completed"
    CARE_PLAN_PENDING = "Care Plan Pending"
    CARE_PLAN_AWAITING_APPROVAL = "Care Plan Awaiting Approval"
    AWAITING_ADMISSION = "Awaiting Admission"
    HOME_VISIT_SETUP = "Home Visit Setup"
    AWAITING_SCHEDULING = "Awaiting Scheduling"
    ACTIVE_REHABILITATION = "Active Rehabilitation"
    CLINICAL_REVIEW_DUE = "Clinical Review Due"
    ON_HOLD = "On Hold"
    DISCHARGE_REVIEW = "Discharge Review"
    DISCHARGE_APPROVED = "Discharge Approved"
    DISCHARGED = "Discharged"
    FOLLOW_UP_PENDING = "Follow-up Pending"
    EPISODE_CLOSED = "Episode Closed"


class CareSetting(str, Enum):
    OP = "OP"
    IP = "IP"
    HOME = "Home Visit"
    HOME_VISIT = "Home Visit"
    ASSESSMENT_ONLY = "Assessment Only"


def normalize_care_setting(val: Optional[str]) -> str:
    """Normalize legacy or varied care setting strings to canonical representations."""
    if not val:
        return CareSetting.OP.value
    v = str(val).strip().upper()
    if "IP" in v or "INPATIENT" in v:
        return CareSetting.IP.value
    if "HOME" in v:
        return CareSetting.HOME_VISIT.value
    return CareSetting.OP.value


# Allowed state transitions
VALID_STAGE_TRANSITIONS = {
    WorkflowStage.REGISTERED: {
        WorkflowStage.AWAITING_CONSULTATION,
        WorkflowStage.CONSULTATION_SCHEDULED,
        WorkflowStage.ASSESSMENT_IN_PROGRESS,
    },
    WorkflowStage.AWAITING_CONSULTATION: {
        WorkflowStage.CONSULTATION_SCHEDULED,
        WorkflowStage.ASSESSMENT_IN_PROGRESS,
        WorkflowStage.ON_HOLD,
    },
    WorkflowStage.CONSULTATION_SCHEDULED: {
        WorkflowStage.ASSESSMENT_IN_PROGRESS,
        WorkflowStage.AWAITING_CONSULTATION,
        WorkflowStage.ON_HOLD,
    },
    WorkflowStage.ASSESSMENT_IN_PROGRESS: {
        WorkflowStage.ASSESSMENT_AWAITING_APPROVAL,
        WorkflowStage.ASSESSMENT_COMPLETED,
        WorkflowStage.CARE_PLAN_PENDING,
        WorkflowStage.ON_HOLD,
    },
    WorkflowStage.ASSESSMENT_AWAITING_APPROVAL: {
        WorkflowStage.ASSESSMENT_COMPLETED,
        WorkflowStage.ASSESSMENT_IN_PROGRESS,  # returned for correction
        WorkflowStage.CARE_PLAN_PENDING,
    },
    WorkflowStage.ASSESSMENT_COMPLETED: {
        WorkflowStage.CARE_PLAN_PENDING,
        WorkflowStage.CARE_PLAN_AWAITING_APPROVAL,
        WorkflowStage.DISCHARGE_REVIEW,  # assessment-only pathway
        WorkflowStage.FOLLOW_UP_PENDING,
    },
    WorkflowStage.CARE_PLAN_PENDING: {
        WorkflowStage.CARE_PLAN_AWAITING_APPROVAL,
        WorkflowStage.AWAITING_ADMISSION,
        WorkflowStage.HOME_VISIT_SETUP,
        WorkflowStage.AWAITING_SCHEDULING,
        WorkflowStage.ON_HOLD,
    },
    WorkflowStage.CARE_PLAN_AWAITING_APPROVAL: {
        WorkflowStage.CARE_PLAN_PENDING,  # rejected / returned
        WorkflowStage.AWAITING_ADMISSION,  # doctor approved IP
        WorkflowStage.HOME_VISIT_SETUP,    # doctor approved Home Visit
        WorkflowStage.AWAITING_SCHEDULING, # doctor approved OP therapy
        WorkflowStage.ACTIVE_REHABILITATION,
        WorkflowStage.DISCHARGE_REVIEW,
    },
    WorkflowStage.AWAITING_ADMISSION: {
        WorkflowStage.ACTIVE_REHABILITATION,  # admitted to bed
        WorkflowStage.CARE_PLAN_PENDING,      # plan modified
        WorkflowStage.ON_HOLD,
        WorkflowStage.HOME_VISIT_SETUP,       # pathway changed
    },
    WorkflowStage.HOME_VISIT_SETUP: {
        WorkflowStage.ACTIVE_REHABILITATION,  # home service activated
        WorkflowStage.AWAITING_SCHEDULING,
        WorkflowStage.CARE_PLAN_PENDING,
        WorkflowStage.ON_HOLD,
        WorkflowStage.AWAITING_ADMISSION,     # transferred to IP
    },
    WorkflowStage.AWAITING_SCHEDULING: {
        WorkflowStage.ACTIVE_REHABILITATION,
        WorkflowStage.AWAITING_ADMISSION,
        WorkflowStage.HOME_VISIT_SETUP,
        WorkflowStage.ON_HOLD,
    },
    WorkflowStage.ACTIVE_REHABILITATION: {
        WorkflowStage.CLINICAL_REVIEW_DUE,
        WorkflowStage.DISCHARGE_REVIEW,
        WorkflowStage.AWAITING_ADMISSION,     # step-up to IP
        WorkflowStage.HOME_VISIT_SETUP,       # step-down to Home Visit
        WorkflowStage.ON_HOLD,
    },
    WorkflowStage.CLINICAL_REVIEW_DUE: {
        WorkflowStage.ACTIVE_REHABILITATION,  # review completed, continue
        WorkflowStage.CARE_PLAN_PENDING,      # review requires plan revision
        WorkflowStage.DISCHARGE_REVIEW,       # review recommends discharge
        WorkflowStage.AWAITING_ADMISSION,     # care pathway switch
        WorkflowStage.HOME_VISIT_SETUP,
    },
    WorkflowStage.ON_HOLD: {
        WorkflowStage.AWAITING_CONSULTATION,
        WorkflowStage.ASSESSMENT_IN_PROGRESS,
        WorkflowStage.CARE_PLAN_PENDING,
        WorkflowStage.AWAITING_ADMISSION,
        WorkflowStage.HOME_VISIT_SETUP,
        WorkflowStage.ACTIVE_REHABILITATION,
        WorkflowStage.DISCHARGE_REVIEW,
        WorkflowStage.EPISODE_CLOSED,
    },
    WorkflowStage.DISCHARGE_REVIEW: {
        WorkflowStage.DISCHARGE_APPROVED,
        WorkflowStage.ACTIVE_REHABILITATION,  # discharge declined, continue treatment
        WorkflowStage.CLINICAL_REVIEW_DUE,
    },
    WorkflowStage.DISCHARGE_APPROVED: {
        WorkflowStage.DISCHARGED,
    },
    WorkflowStage.DISCHARGED: {
        WorkflowStage.FOLLOW_UP_PENDING,
        WorkflowStage.EPISODE_CLOSED,
    },
    WorkflowStage.FOLLOW_UP_PENDING: {
        WorkflowStage.EPISODE_CLOSED,
        WorkflowStage.AWAITING_CONSULTATION,  # readmission/re-evaluation
    },
    WorkflowStage.EPISODE_CLOSED: {
        WorkflowStage.REGISTERED,            # new episode start
        WorkflowStage.AWAITING_CONSULTATION,
    },
}


def can_transition_stage(current: str, target: str) -> bool:
    """Checks whether transitioning from current stage to target stage is permitted."""
    try:
        curr_enum = WorkflowStage(current)
        tgt_enum = WorkflowStage(target)
    except ValueError:
        return True  # Allow unknown legacy values to gracefully normalize
    if curr_enum == tgt_enum:
        return True
    allowed = VALID_STAGE_TRANSITIONS.get(curr_enum, set())
    return tgt_enum in allowed


def get_or_create_active_episode(db: Session, patient_id: str, actor_id: Optional[str] = None, doctor_id: Optional[str] = None):
    """
    Retrieves the currently active RehabilitationEpisode for a patient,
    or creates an initial active episode starting at 'Awaiting Consultation'.
    """
    from .models import RehabilitationEpisode, Patient
    # Find active episode
    ep = db.scalar(
        select(RehabilitationEpisode)
        .where(
            RehabilitationEpisode.patient == patient_id,
            RehabilitationEpisode.status.in_(["Active", "On Hold"])
        )
        .order_by(RehabilitationEpisode.created_at.desc())
        .limit(1)
    )
    if ep:
        return ep

    # Generate new episode code
    ep_count = db.scalar(select(func.count(RehabilitationEpisode.id))) or 0
    ep_code = f"EP-{ep_count + 1:04d}"
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    pt = db.get(Patient, patient_id)
    doc_id = doctor_id or (pt.data.get("assigned_doctor") if pt and pt.data else None)

    ep = RehabilitationEpisode(
        patient=patient_id,
        episode_code=ep_code,
        doctor=doc_id,
        start_date=today_str,
        workflow_stage=WorkflowStage.AWAITING_CONSULTATION.value,
        recommended_care_setting=CareSetting.OP.value,
        current_care_setting=CareSetting.OP.value,
        status="Active",
        data={
            "created_by": actor_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "history": [
                {
                    "stage": WorkflowStage.AWAITING_CONSULTATION.value,
                    "care_setting": CareSetting.OP.value,
                    "at": datetime.now(timezone.utc).isoformat(),
                    "by": actor_id,
                    "reason": "Initial Registration Episode Creation"
                }
            ]
        }
    )
    db.add(ep)
    db.flush()

    if pt:
        p_dict = dict(pt.data or {})
        p_dict["active_episode_id"] = ep.id
        p_dict["active_episode_code"] = ep_code
        p_dict["workflow_stage"] = ep.workflow_stage
        p_dict["current_care_setting"] = ep.current_care_setting
        pt.data = p_dict
        if hasattr(pt, "active_episode_id"):
            pt.active_episode_id = ep.id
        if hasattr(pt, "clinical_stage"):
            pt.clinical_stage = ep.workflow_stage
        if hasattr(pt, "current_care_setting"):
            pt.current_care_setting = ep.current_care_setting

    return ep


def update_episode_stage(
    db: Session,
    episode,
    target_stage: str,
    actor_name: Optional[str] = None,
    reason: Optional[str] = None,
    recommended_care_setting: Optional[str] = None,
    current_care_setting: Optional[str] = None,
) -> None:
    """Updates the workflow stage of an episode and synchronizes the associated patient record."""
    from .models import Patient
    prev_stage = episode.workflow_stage
    episode.workflow_stage = target_stage

    if recommended_care_setting:
        episode.recommended_care_setting = recommended_care_setting
    if current_care_setting:
        episode.current_care_setting = current_care_setting

    ep_data = dict(episode.data or {})
    hist = list(ep_data.get("history") or [])
    hist.append({
        "from_stage": prev_stage,
        "to_stage": target_stage,
        "recommended_setting": episode.recommended_care_setting,
        "current_setting": episode.current_care_setting,
        "at": datetime.now(timezone.utc).isoformat(),
        "by": actor_name,
        "reason": reason or "Clinical workflow progression"
    })
    ep_data["history"] = hist
    episode.data = ep_data

    # Synchronize onto patient
    pt = db.get(Patient, episode.patient)
    if pt:
        p_dict = dict(pt.data or {})
        p_dict["workflow_stage"] = target_stage
        p_dict["current_care_setting"] = episode.current_care_setting
        p_dict["recommended_care_setting"] = episode.recommended_care_setting
        p_dict["active_episode_id"] = episode.id
        p_dict["active_episode_code"] = episode.episode_code
        pt.data = p_dict
        if hasattr(pt, "clinical_stage"):
            pt.clinical_stage = target_stage
        if hasattr(pt, "current_care_setting"):
            pt.current_care_setting = episode.current_care_setting
        if hasattr(pt, "recommended_care_setting"):
            pt.recommended_care_setting = episode.recommended_care_setting
