"""
Database Migration & Clinical Workflow Backfill Reconciliation Script
Safely reconciles existing database records with normalized RehabilitationEpisode architecture.
Preserves all historical patient identities, assessments, care plans, admissions, notes, and billing.
"""
import os
import sys
from datetime import datetime, timezone

# Ensure backend directory is in python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import select, text, func
from app.core.database import make_engine, factory, init_db
from app.models import (
    Base, Patient, Bed, Admission, Assessment, Plan,
    Appointment, SessionNote, Review, Charge, HomeVisit,
    Discharge, RehabilitationEpisode
)
from app.workflow import WorkflowStage, CareSetting, normalize_care_setting


def run_migration():
    print("=" * 70)
    print("REHAB HMS — CLINICAL WORKFLOW MIGRATION & RECONCILIATION")
    print("=" * 70)

    db_url = os.environ.get("DATABASE_URL", "sqlite:///restore.db")
    print(f"Connecting to database: {db_url}")
    engine = make_engine(db_url)

    # 1. Run standard auto-initialization (creates tables and missing columns)
    print("1. Running database schema table & column auto-synchronization...")
    init_db(engine)
    print("   ✓ Schema tables and columns verified.")

    SessionMaker = factory(engine)
    with SessionMaker() as db, db.begin():
        # 2. Inspect existing records
        patients = db.scalars(select(Patient)).all()
        plans = db.scalars(select(Plan)).all()
        assessments = db.scalars(select(Assessment)).all()
        admissions = db.scalars(select(Admission)).all()
        appointments = db.scalars(select(Appointment)).all()
        home_visits = db.scalars(select(HomeVisit)).all()
        discharges = db.scalars(select(Discharge)).all()
        charges = db.scalars(select(Charge)).all()

        print(f"2. Inspecting existing records:")
        print(f"   - Patients: {len(patients)}")
        print(f"   - Assessments: {len(assessments)}")
        print(f"   - Care Plans: {len(plans)}")
        print(f"   - Admissions: {len(admissions)}")
        print(f"   - Appointments: {len(appointments)}")
        print(f"   - Home Visits: {len(home_visits)}")
        print(f"   - Discharges: {len(discharges)}")
        print(f"   - Charges: {len(charges)}")

        reconciled_patients = 0
        created_episodes = 0

        # 3. Reconcile each patient with a normalized RehabilitationEpisode
        for pt in patients:
            p_data = dict(pt.data or {})
            existing_ep = db.scalar(
                select(RehabilitationEpisode)
                .where(RehabilitationEpisode.patient == pt.id)
                .order_by(RehabilitationEpisode.created_at.desc())
                .limit(1)
            )

            # Determine patient's clinical situation
            pt_admissions = [a for a in admissions if a.patient == pt.id and a.status == "Active"]
            pt_plans = [pl for pl in plans if pl.patient == pt.id]
            pt_active_plans = [pl for pl in pt_plans if pl.status == "Active"]
            pt_assessments = [ast for ast in assessments if ast.patient == pt.id]
            pt_discharges = [dc for dc in discharges if dc.patient == pt.id]

            # Determine care setting
            current_cs = CareSetting.OP.value
            if pt_admissions:
                current_cs = CareSetting.IP.value
            elif any("HOME" in str(pl.care_setting or "").upper() for pl in pt_active_plans):
                current_cs = CareSetting.HOME_VISIT.value
            elif "IP" in str(pt.care_setting or "").upper():
                current_cs = CareSetting.IP.value

            # Determine workflow stage
            wf_stage = WorkflowStage.AWAITING_CONSULTATION.value
            ep_status = "Active"

            if pt_discharges:
                wf_stage = WorkflowStage.DISCHARGED.value
                ep_status = "Discharged"
            elif pt_admissions:
                wf_stage = WorkflowStage.ACTIVE_REHABILITATION.value
            elif pt_active_plans:
                act_pl = pt_active_plans[0]
                if act_pl.sessions_done and act_pl.total_sessions and act_pl.sessions_done >= act_pl.total_sessions:
                    wf_stage = WorkflowStage.CLINICAL_REVIEW_DUE.value
                elif act_pl.sessions_done and act_pl.sessions_done > 0:
                    wf_stage = WorkflowStage.ACTIVE_REHABILITATION.value
                elif "IP" in str(act_pl.care_setting or "").upper():
                    wf_stage = WorkflowStage.AWAITING_ADMISSION.value
                elif "HOME" in str(act_pl.care_setting or "").upper():
                    wf_stage = WorkflowStage.HOME_VISIT_SETUP.value
                else:
                    wf_stage = WorkflowStage.AWAITING_SCHEDULING.value
            elif pt_assessments:
                signed_asts = [a for a in pt_assessments if a.status == "Signed" or (a.data or {}).get("status") == "Signed"]
                if signed_asts:
                    wf_stage = WorkflowStage.CARE_PLAN_PENDING.value
                else:
                    wf_stage = WorkflowStage.ASSESSMENT_IN_PROGRESS.value

            if not existing_ep:
                ep_count = db.scalar(select(func.count(RehabilitationEpisode.id))) or 0
                ep_code = f"EP-{ep_count + 1:04d}"
                start_d = str(p_data.get("created") or p_data.get("registered_at") or datetime.now(timezone.utc).strftime("%Y-%m-%d"))[:10]

                existing_ep = RehabilitationEpisode(
                    patient=pt.id,
                    episode_code=ep_code,
                    doctor=p_data.get("assigned_doctor"),
                    start_date=start_d,
                    workflow_stage=wf_stage,
                    recommended_care_setting=current_cs,
                    current_care_setting=current_cs,
                    status=ep_status,
                    data={
                        "created_by": "migration_script",
                        "created_at": datetime.now(timezone.utc).isoformat(),
                        "migration_note": f"Reconciled from legacy patient record ({pt.patient_code or pt.id})",
                        "history": [
                            {
                                "stage": wf_stage,
                                "care_setting": current_cs,
                                "at": datetime.now(timezone.utc).isoformat(),
                                "reason": "Legacy database reconciliation"
                            }
                        ]
                    }
                )
                db.add(existing_ep)
                db.flush()
                created_episodes += 1

            # Update patient independent fields
            pt.current_care_setting = current_cs
            pt.recommended_care_setting = current_cs
            pt.clinical_stage = wf_stage
            pt.admission_status = "Admitted" if pt_admissions else ("Discharged" if pt_discharges else "Not Admitted")
            pt.care_plan_status = "Active" if pt_active_plans else ("Pending" if pt_assessments else "None")
            pt.active_episode_id = existing_ep.id

            p_data["active_episode_id"] = existing_ep.id
            p_data["active_episode_code"] = existing_ep.episode_code
            p_data["workflow_stage"] = wf_stage
            p_data["current_care_setting"] = current_cs
            p_data["admission_status"] = pt.admission_status
            p_data["care_plan_status"] = pt.care_plan_status
            pt.data = p_data

            # 4. Link child records to episode
            for ast in pt_assessments:
                if not getattr(ast, "episode_id", None):
                    ast.episode_id = existing_ep.id

            for pl in pt_plans:
                if not getattr(pl, "episode_id", None):
                    pl.episode_id = existing_ep.id
                if not getattr(pl, "care_pathway", None):
                    pl.care_pathway = "Inpatient" if "IP" in str(pl.care_setting or "").upper() else ("Home Visit" if "HOME" in str(pl.care_setting or "").upper() else "Outpatient")

            for adm in pt_admissions:
                if not getattr(adm, "episode_id", None):
                    adm.episode_id = existing_ep.id

            for appt in appointments:
                if appt.patient == pt.id and not getattr(appt, "episode_id", None):
                    appt.episode_id = existing_ep.id
                    if not getattr(appt, "appointment_type", None):
                        p_low = (appt.purpose or '').lower()
                    appt.appointment_type = "Consultation" if ("assessment" in p_low or "consultation" in p_low) else "Therapy"

            for hv in home_visits:
                if hv.patient == pt.id and not getattr(hv, "episode_id", None):
                    hv.episode_id = existing_ep.id

            for dc in pt_discharges:
                if not getattr(dc, "episode_id", None):
                    dc.episode_id = existing_ep.id

            for chg in charges:
                if chg.patient == pt.id and not getattr(chg, "episode_id", None):
                    chg.episode_id = existing_ep.id

            reconciled_patients += 1

        print(f"3. Migration results:")
        print(f"   - Reconciled patients: {reconciled_patients}")
        print(f"   - Created episodes: {created_episodes}")
        print("=" * 70)
        print("MIGRATION & RECONCILIATION COMPLETED SUCCESSFULLY.")
        print("=" * 70)


if __name__ == "__main__":
    run_migration()
