"""
End-to-End Automated Verification Test Suite for HospAI Rehab-HMS
Covers Scenarios A through J across all 7 Clinical Stages:
1. Patient Registration & Document AI Intake
2. Clinical Assessment
3. Care Planning
4. Scheduling
5. Therapy Sessions & SOAP Notes
6. Billing, Invoices & Payments
7. Progress, Outcomes & Clinical Discharge
Plus Role Permissions & Security Checks.
"""
import uuid
from datetime import date, datetime
from zoneinfo import ZoneInfo
from sqlalchemy import select
from pydantic import BaseModel
from typing import Optional

from app.core.database import make_engine, factory, init_db
from app.core.doc_extractor import extract_structured_document, classify_document_type
from app.models import (
    Base, User, Patient, Assessment, Plan, Appointment,
    SessionNote, Bed, Admission, Invoice, Charge, Payment, DayClose, Audit, Discharge
)
from app.services import apply, today

class CommandModel(BaseModel):
    patient: Optional[str] = None
    name: Optional[str] = None
    phone: Optional[str] = None
    age: Optional[int] = None
    sex: Optional[str] = None
    dob: Optional[str] = None
    concern: Optional[str] = None
    care_setting: Optional[str] = 'Outpatient'
    priority: Optional[str] = 'Routine'
    payer_type: Optional[str] = 'Self-pay'
    registration_fee: Optional[float] = 500.0
    payment_mode: Optional[str] = 'Cash'
    payment_option: Optional[str] = 'Paid now'
    consent: Optional[bool] = True
    treatment_consent: Optional[bool] = True
    privacy_consent: Optional[bool] = True
    referral_source: Optional[str] = 'Neurologist'
    referring_doctor: Optional[str] = 'Dr. K. Sharma'
    referral_center: Optional[str] = 'Apex Specialty Hospital'
    address: Optional[str] = 'Plot 104, Jubilee Enclave'
    city: Optional[str] = 'Hyderabad'
    pincode: Optional[str] = '500081'
    guardian: Optional[str] = 'Vikas Sharma'
    known_conditions: Optional[list] = ['Hypertension']
    confirm_duplicate: Optional[bool] = True

class GenericPayload(BaseModel):
    model_config = {'extra': 'allow'}


def test_scenario_a_document_ai_assisted_extraction():
    doc_sample = """
    APEX NEURO & REHABILITATION INSTITUTE
    EPABX: 040-27891234 / 9849099999 (Reception)
    DISCHARGE SUMMARY & REFERRAL
    Patient Name: Mr. Devendra Verma       Age/Sex: 58 Years / Male
    UHID: APX-2026-9081                    DOB: 12-08-1968
    Address: Flat 301, Lakeview Towers, Madhapur, Hyderabad - 500081
    Mobile: 9811223344
    Attendant: S/o Amit Verma
    Primary Diagnosis: Acute Left Middle Cerebral Artery (MCA) Ischemic Stroke with Right Dense Hemiparesis
    Secondary Diagnosis: Essential Hypertension
    Treating Neurologist: Dr. S. K. Nambiar, MD, DM
    Referred for: Early intensive neuro-rehabilitation and gait training
    Pain Score (VAS): 4/10
    """
    extracted = extract_structured_document(doc_sample)
    assert extracted["document_type"] == "Discharge Summary"
    assert extracted["fields"]["name"]["value"] == "Devendra Verma"
    assert extracted["fields"]["age"]["value"] == 58
    assert extracted["fields"]["sex"]["value"] == "Male"
    assert extracted["fields"]["phone"]["value"] == "9811223344"
    assert "9849099999" not in str(extracted["fields"]["phone"]["value"])
    assert "Left Middle Cerebral Artery" in extracted["fields"]["concern"]["value"]
    assert extracted["fields"]["referring_doctor"]["value"] == "Dr. S. K. Nambiar"
    assert extracted["fields"]["referral_center"]["value"] == "Apex Neuro & Rehabilitation Institute"
    assert extracted["fields"]["guardian"]["value"] == "Amit Verma"
    assert extracted["fields"]["pain_score"]["value"] == 4


def test_scenarios_b_through_j_full_clinical_workflow(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'e2e_test.sqlite'}")
    Base.metadata.create_all(engine)
    init_db(engine)
    SessionLocal = factory(engine)

    with SessionLocal() as db:
        # 1. Initialize Users
        for role in ['admin', 'clinical_lead', 'therapist', 'nurse', 'accounts', 'reception']:
            u = db.get(User, role)
            if not u:
                db.add(User(id=role, username=role, name=role.title(), role=role, password_hash='dummy', active=True))
        db.commit()

        admin = db.get(User, 'admin')
        therapist = db.get(User, 'therapist')
        reception = db.get(User, 'reception')
        lead = db.get(User, 'clinical_lead')

        # Scenario B: Patient Registration & Intake
        p_phone = f"98{uuid.uuid4().int % 100000000:08d}"
        cmd_patient = CommandModel(
            name="Synthetic Test Patient",
            phone=p_phone,
            age=45,
            sex="Male",
            dob="1981-05-14",
            concern="Post-Stroke Right Hemiparesis & Mobility Deficit",
            care_setting="Inpatient",
            priority="Urgent",
            payer_type="Insurance",
            registration_fee=500.0,
            payment_mode="Cash",
            payment_option="Paid now"
        )
        patient_res = apply(db, "patient", cmd_patient, reception)
        db.commit()
        p_id = patient_res['id']
        patient_entity = db.get(Patient, p_id)
        assert patient_entity.patient_code.startswith("PT-")
        assert patient_entity.data.get("consentRecordedBy") == reception.id

        # Scenario C: Clinical Baseline Assessment
        cmd_ast = GenericPayload(
            patient=p_id,
            assessment_type="Initial assessment",
            template="Neurological",
            status="Signed",
            diagnosis="Post-Stroke Right Hemiparesis",
            clinical_findings="Reduced right upper extremity strength. Dynamic balance deficit.",
            reported_symptoms="Weakness in right side.",
            baseline_measurements={"VAS": 4, "BBS": 18, "FIM": 52},
            pain_score=4,
            precautions="High fall risk.",
            is_draft=False,
            signed=True,
            signed_by=lead.id,
            fee=800.0,
            # Treatment consent is captured at the initial assessment (no longer at registration).
            treatment_consent_given=True,
            treatment_consent_by="Patient"
        )
        ast_res = apply(db, "assessment", cmd_ast, lead)
        db.commit()
        ast_id = ast_res['id']
        ast_entity = db.get(Assessment, ast_id)
        assert ast_entity.patient == p_id
        assert ast_entity.status == "Signed"

        # Scenario D: Care Planning & SMART Goals
        cmd_plan = GenericPayload(
            patient=p_id,
            assessment_id=ast_id,
            title="Comprehensive Neuro-Rehab Stroke Care Plan",
            status="Active",
            frequency="5 sessions/week",
            total_sessions=20,
            duration_weeks=4,
            review_date=today(),
            goal="Achieve independent ambulation.",
            baseline="FAC Level 1. BBS 18/56.",
            target="FAC Level 3. BBS > 40/56.",
            smart_goals=[
                {"id": "G1", "category": "Mobility", "text": "Independent rolling by Day 7", "status": "In progress"}
            ],
            planned_interventions=["PNF Gait Training"],
            precautions="High fall risk."
        )
        plan_res = apply(db, "plan", cmd_plan, lead)
        db.commit()
        plan_id = plan_res['id']
        plan_entity = db.get(Plan, plan_id)
        assert plan_entity.status == "Active"

        # Scenario E: Scheduling & Appointment Booking
        cmd_book = GenericPayload(
            patient=p_id,
            plan=plan_id,
            date=today(),
            time="10:00",
            duration=45,
            therapist=therapist.id,
            room="Rehab Gym 1",
            care_setting="Inpatient",
            service_type="Neuro Rehabilitation Session"
        )
        appt_res = apply(db, "book", cmd_book, reception)
        db.commit()
        appt_id = appt_res['id']
        appt_entity = db.get(Appointment, appt_id)
        assert appt_entity.status == "Scheduled"

        # Scenario F: Session Execution & SOAP Notes
        apply(db, "status", GenericPayload(appointment=appt_id, status="Arrived"), reception)
        apply(db, "status", GenericPayload(appointment=appt_id, status="In Session"), therapist)
        cmd_soap = GenericPayload(
            patient=p_id,
            appointment=appt_id,
            subjective="Patient feeling well.",
            objective="Completed 20 mins PNF.",
            treatment="Gait re-education.",
            response="Tolerated well.",
            next="Progress to parallel bars.",
            home="Positioning guide.",
            minutes=45,
            fee=60000
        )
        soap_res = apply(db, "complete", cmd_soap, therapist)
        db.commit()
        appt_entity = db.get(Appointment, appt_id)
        assert appt_entity.status == "Completed"

        # Scenario G: Inpatient Admission
        bed = db.get(Bed, "B-01")
        if bed.status != "Ready":
            bed.status = "Ready"
            db.commit()
        cmd_admit = GenericPayload(patient=p_id, bed="B-01", start=today(), rate=150000)
        admit_res = apply(db, "admit", cmd_admit, reception)
        db.commit()
        admit_id = admit_res['id']
        active_adm = db.scalar(select(Admission).where(Admission.bed == "B-01", Admission.status == "Active"))
        assert active_adm is not None

        # Scenario H: Financial Ledger & Payment
        charges = db.scalars(select(Charge).where(Charge.patient == p_id)).all()
        total_charges = sum(c.amount for c in charges)
        assert total_charges > 0
        cmd_pay = GenericPayload(patient=p_id, amount=total_charges, method="Cash", reference="RCPT-01")
        pay_res = apply(db, "pay", cmd_pay, admin)
        db.commit()
        assert pay_res['id'] is not None

        # Scenario I: Outcomes & Clinical Discharge
        cmd_disch = GenericPayload(
            patient=p_id,
            admission=admit_id,
            end=today(),
            summary="Patient recovered.",
            followup="Follow up in 2 weeks.",
            outcome_measures={"baseline_bbs": 18, "discharge_bbs": 42}
        )
        disch_res = apply(db, "discharge", cmd_disch, lead)
        db.commit()
        bed = db.get(Bed, "B-01")
        assert bed.status == "Cleaning"
        apply(db, "bedReady", GenericPayload(bed="B-01"), reception)
        db.commit()
        bed = db.get(Bed, "B-01")
        assert bed.status == "Ready"

        # Scenario J: Security Boundary Check
        sec_violation = False
        try:
            apply(db, "assessment", GenericPayload(patient=p_id, diagnosis="Illegal", signed=True), reception)
            sec_violation = True
        except Exception:
            pass
        assert not sec_violation, "Security boundary violation: Reception signed assessment"

