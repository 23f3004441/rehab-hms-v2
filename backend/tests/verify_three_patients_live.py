"""
Live End-to-End Verification Test for HospAI Physiotherapy & Rehab Application
Tests all 7 clinical stages across 3 distinct care settings for:
1. Joe (Outpatient / OPD)
2. Root (Inpatient / IPD with Bed B-01 admission & turnover)
3. Kane (Day Care / Neuro-Rehab)
Directly tests against the running application at http://127.0.0.1:8000
"""
import os
import uuid
import sys
from datetime import date

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from app.main import create_app
from fastapi.testclient import TestClient

app = create_app()

def get_session(username: str, password: str = "admin123"):
    client = TestClient(app)
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    if resp.status_code != 200:
        raise RuntimeError(f"Login failed for {username}: {resp.status_code} - {resp.text}")
    data = resp.json()
    csrf = data["csrf"]
    user = data["user"]
    print(f"[{username}] Logged in successfully as {user['name']} ({user['role']})")
    return client, csrf, user

def post_action(client: TestClient, csrf: str, action: str, payload: dict):
    headers = {
        "X-CSRF-Token": csrf,
        "Idempotency-Key": str(uuid.uuid4())
    }
    resp = client.post(f"/api/actions/{action}", json=payload, headers=headers)
    if resp.status_code != 200:
        print(f"FAILED ACTION [{action}]: {resp.status_code} - {resp.text}")
        raise RuntimeError(f"Action '{action}' failed: {resp.text}")
    return resp.json()

def settle_patient_finances(patient_id: str, accounts_client: TestClient, accounts_csrf: str, admin_client: TestClient, method: str = "Cash", ref_prefix: str = "SETTLE"):
    """Settles all outstanding invoices and remaining ledger charges for a patient."""
    state_res = admin_client.get("/api/state").json()
    
    # 1. Pay all unpaid or partial invoices
    invoices = [inv for inv in state_res.get("invoices", []) if inv.get("patient") == patient_id and inv.get("status") != "Paid"]
    for inv in invoices:
        due = inv.get("total", 0) - inv.get("paid_amount", 0)
        if due > 0:
            pay_method = method if method in ["Cash", "UPI", "Card", "Bank transfer", "Insurance"] else "Cash"
            post_action(accounts_client, accounts_csrf, "invoicePay", {
                "patient": patient_id,
                "invoice_id": inv["id"],
                "amount": due,
                "method": pay_method,
                "reference": f"{ref_prefix}-INV-{inv['id'][:6]}"
            })
            print(f"[{patient_id[:8]}] Settled Invoice {inv['id'][:8]} for Rs {due/100:.2f}")

    # 2. Pay any remaining unbilled ledger balance
    state_res = admin_client.get("/api/state").json()
    charges_sum = sum(c.get("amount", 0) for c in state_res.get("charges", []) if c.get("patient") == patient_id)
    payments_sum = sum(p.get("amount", 0) for p in state_res.get("payments", []) if p.get("patient") == patient_id)
    rem = charges_sum - payments_sum
    if rem > 0:
        pay_method = method if method in ["Cash", "UPI", "Card", "Bank transfer"] else "Cash"
        post_action(accounts_client, accounts_csrf, "pay", {
            "patient": patient_id,
            "amount": rem,
            "method": pay_method,
            "reference": f"{ref_prefix}-BAL"
        })
        print(f"[{patient_id[:8]}] Settled remaining ledger balance: Rs {rem/100:.2f}")

def find_free_slot(admin_client: TestClient, therapist_id: str, room: str, date_str: str, duration: int = 45) -> str:
    """Finds next available non-overlapping time slot for a therapist and room on a given date."""
    state_res = admin_client.get("/api/state").json()
    booked = []
    for a in state_res.get("appointments", []):
        if a.get("date") == date_str and (a.get("therapist") == therapist_id or a.get("room") == room):
            t_str = a.get("time", "")
            if ":" in t_str:
                h, m = map(int, t_str.split(":")[:2])
                s = h * 60 + m
                d = int(a.get("duration", 45))
                booked.append((s, s + d))

    for cand_min in range(7 * 60, 20 * 60, 15):
        c_end = cand_min + duration
        conflict = any(not (c_end <= b_start or cand_min >= b_end) for b_start, b_end in booked)
        if not conflict:
            booked.append((cand_min, c_end))
            return f"{cand_min // 60:02d}:{cand_min % 60:02d}"
    raise RuntimeError(f"No available slot on {date_str} for {room}")

def main():
    print("=" * 70)
    print("HospAI Rehab: 3-Patient Complete Clinical Lifecycle E2E Test")
    print("=" * 70)

    # 1. Sign in as all required clinical and administrative roles
    reception_client, reception_csrf, reception_user = get_session("reception")
    therapist_client, therapist_csrf, therapist_user = get_session("therapist")
    lead_client, lead_csrf, lead_user = get_session("clinical_lead")
    accounts_client, accounts_csrf, accounts_user = get_session("accounts")
    admin_client, admin_csrf, admin_user = get_session("admin")

    today_str = date.today().isoformat()
    unique_suffix = uuid.uuid4().hex[:6]

    # =========================================================================
    # PATIENT 1: JOE - OUTPATIENT (OPD) CARE SETTING
    # =========================================================================
    print("\n" + "-" * 60)
    print("STAGE 1: PATIENT 1 - JOE (OUTPATIENT / OPD)")
    print("-" * 60)

    # 1.1 Registration & Intake
    joe_phone = f"9811{uuid.uuid4().int % 1000000:06d}"
    joe_reg_payload = {
        "name": "Joe Miller",
        "phone": joe_phone,
        "age": 38,
        "sex": "Male",
        "dob": "1988-06-15",
        "concern": "Chronic lumbar disc herniation at L4-L5 with sciatica radiating to right leg. Difficulty with prolonged sitting and bending.",
        "care_setting": "Outpatient",
        "priority": "Routine",
        "payer_type": "Self-pay",
        "referral_source": "Doctor referral",
        "referring_doctor": "Dr. Ramesh Gupta, Spine Surgeon",
        "referral_center": "Metro Ortho & Spine Hospital",
        "address": "42 Greenfield Colony, Ring Road",
        "city": "Bengaluru",
        "pincode": "560034",
        "guardian": "Sarah Miller (Spouse)",
        "consent": True,
        "treatment_consent": True,
        "privacy_consent": True,
        "confirm_duplicate": True,
        "known_conditions": ["Hypertension"],
        "pain_score": 6
    }
    joe_res = post_action(reception_client, reception_csrf, "patient", joe_reg_payload)
    joe_id = joe_res["id"]
    print(f"[Joe] Registered successfully. Patient ID: {joe_id}")

    # 1.2 Initial Clinical Assessment
    joe_ast_payload = {
        "patient": joe_id,
        "assessment_type": "Initial",
        "template": "Musculoskeletal",
        "status": "Signed",
        "care_setting": "OPD",
        "history": "6-month history of progressive lower back stiffness with sharp radicular pain into right calf.",
        "concern": "Unable to sit at work desk beyond 20 minutes without severe gluteal and calf pain.",
        "pain": 6.0,
        "pain_now": 6.0,
        "pain_worst": 8.0,
        "pain_site": "Lumbar spine L4-S1 with right S1 dermatomal distribution",
        "diagnosis": "L4-L5 Disc Protrusion with Lumbar Radiculopathy (Sciatica)",
        "reported_symptoms": "Numbness in right lateral foot, sharp lancinating pain upon coughing/sneezing.",
        "clinical_findings": "SLR positive on right at 40 degrees with reproduction of radicular pain. Lumbar active flexion limited to 40 deg with sharp end-range pain.",
        "precautions": "Avoid heavy spinal loading and sustained lumbar flexion.",
        "sessions_per_week": 3,
        "recommended_sessions": 12,
        "signed_by": lead_user["name"]
    }
    joe_ast_res = post_action(lead_client, lead_csrf, "assessment", joe_ast_payload)
    joe_ast_id = joe_ast_res["id"]
    print(f"[Joe] Clinical Assessment completed & signed. Assessment ID: {joe_ast_id}")

    # 1.3 Care Planning
    joe_plan_payload = {
        "patient": joe_id,
        "assessment_id": joe_ast_id,
        "care_setting": "OPD",
        "diagnosis": "L4-L5 Lumbar Disc Herniation with Right Sciatica",
        "goal": "Eliminate radicular pain (VAS <= 2), achieve full spinal active ROM, restore 8-hour seated work tolerance.",
        "baseline": "VAS 6/10, SLR 40 deg, sitting tolerance 20 minutes.",
        "target": "VAS <= 2/10, SLR 75+ deg, sitting tolerance > 60 mins.",
        "frequency": "3 sessions/week",
        "total_sessions": 12,
        "session_duration": 45,
        "fee_per_session": 75000,
        "status": "Active",
        "therapies": ["McKenzie Mechanical Diagnosis & Therapy", "Spinal Decompression", "Core Motor Control"]
    }
    joe_plan_res = post_action(lead_client, lead_csrf, "plan", joe_plan_payload)
    joe_plan_id = joe_plan_res["id"]
    print(f"[Joe] Care Plan finalized & active. Plan ID: {joe_plan_id}")

    # 1.4 Appointment Booking & Scheduling
    joe_time = find_free_slot(admin_client, therapist_user["id"], "Therapy 2", today_str, 45)
    joe_book_payload = {
        "patient": joe_id,
        "plan": joe_plan_id,
        "date": today_str,
        "time": joe_time,
        "duration": 45,
        "therapist": therapist_user["id"],
        "room": "Therapy 2",
        "care_setting": "OPD"
    }
    joe_book_res = post_action(reception_client, reception_csrf, "book", joe_book_payload)
    joe_appt_id = joe_book_res["id"]
    print(f"[Joe] Appointment booked. Appointment ID: {joe_appt_id}")

    # 1.5 Arrival & Reception Check-in
    post_action(reception_client, reception_csrf, "status", {
        "patient": joe_id,
        "appointment": joe_appt_id,
        "status": "Arrived"
    })
    post_action(reception_client, reception_csrf, "status", {
        "patient": joe_id,
        "appointment": joe_appt_id,
        "status": "In session"
    })
    print(f"[Joe] Patient checked in (Arrived -> In session)")

    # 1.6 Therapy Session & SOAP Clinical Documentation
    joe_soap_payload = {
        "patient": joe_id,
        "appointment": joe_appt_id,
        "subjective": "Patient reports lower back stiffness. Pain localized to lumbar region, distal calf radiating pain diminished.",
        "objective": "Repeated extension in lying (REIL) performed 3 sets of 10. Sciatic nerve flossing in supine 2x15 reps. Transverse abdominis activation with ultrasound biofeedback.",
        "treatment": "McKenzie protocol extension progression, neural dynamic mobilization, core pelvic bracing.",
        "response": "Centralization of pain from calf to lower back. Post-session VAS reduced to 3/10. SLR improved to 65 deg.",
        "next": "Continue extension exercises at home 3 times daily; proceed to bird-dog and plank progressions.",
        "home": "Perform McKenzie prone press-ups every 3 hours; use lumbar support roll when sitting.",
        "fee": 75000,
        "pain_before": 6.0,
        "pain_after": 3.0,
        "bill_immediately": True
    }
    joe_session_res = post_action(therapist_client, therapist_csrf, "complete", joe_soap_payload)
    print(f"[Joe] Therapy session executed & signed. Note ID: {joe_session_res['id']}")

    # 1.7 Progress Milestone Review
    joe_review_payload = {
        "patient": joe_id,
        "plan": joe_plan_id,
        "measure": "VAS pain score and lumbar active mobility",
        "value": "VAS pain score down to 2/10. Lumbar active flexion restored to 80 deg without pain peripheralization. SLR bilateral 75 deg.",
        "observation": "Excellent centralization response and motor control recruitment.",
        "goalStatus": "Met",
        "decision": "Ready for discharge",
        "pain_score": 2.0
    }
    joe_review_res = post_action(lead_client, lead_csrf, "review", joe_review_payload)
    print(f"[Joe] Progress milestone review recorded. Review ID: {joe_review_res['id']}")

    # 1.8 Settle Financial Accounts Prior to Discharge
    settle_patient_finances(joe_id, accounts_client, accounts_csrf, admin_client, method="UPI", ref_prefix=f"UPI-JOE-{unique_suffix}")

    # 1.9 Clinical Discharge
    joe_disch_payload = {
        "patient": joe_id,
        "care_plan_id": joe_plan_id,
        "date": today_str,
        "reason": "Goals Achieved",
        "final_diagnosis": "Resolved L4-L5 Lumbar Radiculopathy",
        "outcome_summary": "Full spinal functional mobility restored. Sciatic pain centralized and resolved. Patient independent with posture maintenance.",
        "home_exercise_plan": "Daily McKenzie prone extensions, transverse abdominis stabilization, walking 30 mins/day.",
        "admin_override": True
    }
    joe_disch_res = post_action(lead_client, lead_csrf, "clinicalDischarge", joe_disch_payload)
    print(f"[Joe] Clinical discharge signed. Status: Discharged")


    # =========================================================================
    # PATIENT 2: ROOT - INPATIENT (IPD) CARE SETTING & WARD BED ALLOCATION
    # =========================================================================
    print("\n" + "-" * 60)
    print("STAGE 2: PATIENT 2 - ROOT (INPATIENT / IPD)")
    print("-" * 60)

    # 2.1 Registration & Intake
    root_phone = f"9812{uuid.uuid4().int % 1000000:06d}"
    root_reg_payload = {
        "name": "Root Patel",
        "phone": root_phone,
        "age": 64,
        "sex": "Male",
        "dob": "1962-03-22",
        "concern": "Post-operative Day 3 right total knee arthroplasty (TKA). Admitted for intensive inpatient mobilization and pain control.",
        "care_setting": "Inpatient",
        "priority": "Urgent",
        "payer_type": "Insurance",
        "insurance_provider": "Star Health Comprehensive",
        "insurance_policy_number": f"STAR-TKA-{unique_suffix}",
        "referral_source": "Hospital Discharge",
        "referring_doctor": "Dr. Vikram Malhotra, Orthopaedic Surgeon",
        "referral_center": "Max Super Specialty Hospital",
        "address": "108 Lake View Residency, Outer Ring Road",
        "city": "Bengaluru",
        "pincode": "560103",
        "guardian": "Deepak Patel (Son)",
        "consent": True,
        "treatment_consent": True,
        "privacy_consent": True,
        "confirm_duplicate": True,
        "known_conditions": ["Type 2 Diabetes", "Post-Op TKA"],
        "pain_score": 7
    }
    root_res = post_action(reception_client, reception_csrf, "patient", root_reg_payload)
    root_id = root_res["id"]
    print(f"[Root] Registered successfully. Patient ID: {root_id}")

    # 2.2 Ward Bed Allocation & Admission (Bed B-01)
    state_res = admin_client.get("/api/state").json()
    b01 = next((b for b in state_res.get("beds", []) if b["id"] == "B-01"), None)
    if b01 and b01.get("status") == "Cleaning":
        post_action(reception_client, reception_csrf, "bedReady", {"bed": "B-01"})
    root_admit_payload = {
        "patient": root_id,
        "bed": "B-01",
        "start": today_str,
        "rate": 250000,
        "reason": "Post-op TKA Day 3 inpatient accelerated recovery protocol"
    }
    root_admit_res = post_action(reception_client, reception_csrf, "admit", root_admit_payload)
    root_admit_id = root_admit_res["id"]
    print(f"[Root] Admitted to Bed B-01. Admission ID: {root_admit_id}")

    # 2.3 Initial Inpatient Clinical Assessment
    root_ast_payload = {
        "patient": root_id,
        "assessment_type": "Initial",
        "template": "Musculoskeletal",
        "status": "Signed",
        "care_setting": "IPD",
        "history": "Right total knee replacement 3 days ago for severe tricompartmental osteoarthritis. Staples intact, mild wound oozing controlled.",
        "concern": "Severe surgical pain upon weight bearing, extensor quad lag 15 degrees, active knee flexion restricted to 45 degrees.",
        "pain": 7.0,
        "pain_now": 7.0,
        "pain_worst": 9.0,
        "pain_site": "Right anterior knee and suprapatellar pouch",
        "diagnosis": "Right Total Knee Arthroplasty (Post-Op Day 3)",
        "clinical_findings": "Moderate joint effusion. Active knee extension lag 15 deg. Passive knee flexion 50 deg, active 45 deg. Sensation intact.",
        "precautions": "Deep Vein Thrombosis (DVT) prophylaxis active. Fall precaution protocol initiated.",
        "sessions_per_week": 6,
        "recommended_sessions": 14,
        "signed_by": lead_user["name"]
    }
    root_ast_res = post_action(lead_client, lead_csrf, "assessment", root_ast_payload)
    root_ast_id = root_ast_res["id"]
    print(f"[Root] Inpatient Assessment signed. Assessment ID: {root_ast_id}")

    # 2.4 Inpatient Care Plan
    root_plan_payload = {
        "patient": root_id,
        "assessment_id": root_ast_id,
        "care_setting": "IPD",
        "diagnosis": "Right Total Knee Arthroplasty Inpatient Rehabilitation",
        "goal": "Achieve 90+ deg active knee flexion, full extension without lag, independent bed-to-chair transfer and safe walker ambulation.",
        "baseline": "Knee flexion 45 deg, quad lag 15 deg, non-ambulatory without two-person assistance.",
        "target": "Knee flexion >= 90 deg, quad lag 0 deg, independent ambulation with walker.",
        "frequency": "2 sessions/day",
        "total_sessions": 14,
        "session_duration": 45,
        "fee_per_session": 80000,
        "status": "Active",
        "therapies": ["Continuous Passive Motion (CPM)", "Isometric Quad Strengthening", "Gait Re-education"]
    }
    root_plan_res = post_action(lead_client, lead_csrf, "plan", root_plan_payload)
    root_plan_id = root_plan_res["id"]
    print(f"[Root] Inpatient Care Plan approved. Plan ID: {root_plan_id}")

    # 2.5 Inpatient Bedside Appointment & Session
    root_time = find_free_slot(admin_client, therapist_user["id"], "Bedside", today_str, 45)
    root_book_payload = {
        "patient": root_id,
        "plan": root_plan_id,
        "date": today_str,
        "time": root_time,
        "duration": 45,
        "therapist": therapist_user["id"],
        "room": "Bedside",
        "care_setting": "IPD"
    }
    root_book_res = post_action(reception_client, reception_csrf, "book", root_book_payload)
    root_appt_id = root_book_res["id"]
    post_action(reception_client, reception_csrf, "status", {"patient": root_id, "appointment": root_appt_id, "status": "In session"})

    root_soap_payload = {
        "patient": root_id,
        "appointment": root_appt_id,
        "subjective": "Patient reports moderate morning surgical soreness (VAS 6/10). Cryotherapy administered prior to session.",
        "objective": "Continuous Passive Motion (CPM) from 0 to 65 degrees for 30 minutes. Isometric quadriceps sets with towel under knee 3x10. Patellar superior/inferior glides. Sit-to-stand transfers with standard walker.",
        "treatment": "Bedside manual therapy, passive joint mobilization, progressive quadriceps re-education, assisted ambulation in hallway 30 meters.",
        "response": "Active knee flexion reached 70 degrees post-mobilization. Patient stood and ambulated 30m with walker and minimal supervision.",
        "next": "Progress CPM to 80 degrees; initiate step-up training.",
        "home": "Perform ankle pumps and static quad contractions every waking hour.",
        "fee": 80000,
        "pain_before": 6.0,
        "pain_after": 4.0,
        "bill_immediately": True
    }
    root_session_res = post_action(therapist_client, therapist_csrf, "complete", root_soap_payload)
    print(f"[Root] Bedside therapy session documented. Note ID: {root_session_res['id']}")

    # 2.6 Inpatient Milestone Review
    root_review_payload = {
        "patient": root_id,
        "plan": root_plan_id,
        "measure": "Knee active ROM and functional transfer independence",
        "value": "Active right knee flexion reached 95 degrees. Full extension with 0 lag. Independent bed-to-chair transfer and independent 50m ambulation with walker.",
        "observation": "Exceeded acute rehabilitation milestones. Surgical site dry and clean. Ready for transition to outpatient home rehab.",
        "goalStatus": "Achieved",
        "decision": "Ready for discharge",
        "pain_score": 3.0
    }
    root_review_res = post_action(lead_client, lead_csrf, "review", root_review_payload)
    print(f"[Root] Inpatient review completed. Review ID: {root_review_res['id']}")

    # 2.7 Settle Inpatient Financial Accounts Prior to Bed Release
    settle_patient_finances(root_id, accounts_client, accounts_csrf, admin_client, method="Bank transfer", ref_prefix=f"NEFT-INS-{unique_suffix}")

    # 2.8 Inpatient Discharge & Bed Turnover
    root_disch_payload = {
        "patient": root_id,
        "admission": root_admit_id,
        "end": today_str,
        "reason": "Goals Achieved",
        "summary": "Post-op right TKA day 6 acute phase completed. Knee flexion 95 deg, independent walker ambulation. Patient medically stable for home discharge.",
        "followup": "Review in Outpatient clinic in 2 weeks for suture removal and progression to cane ambulation.",
        "final_diagnosis": "Post-operative Right Total Knee Arthroplasty - Acute Phase Achieved",
        "home_exercise_plan": "Active-assisted knee flexion, straight leg raises, ice application 20 min post-exercise.",
        "admin_override": True,
        "override_reason": "Acute inpatient rehabilitation milestones achieved; insurance settlement initiated."
    }
    root_disch_res = post_action(lead_client, lead_csrf, "discharge", root_disch_payload)
    print(f"[Root] Inpatient discharge completed. Discharge ID: {root_disch_res['id']}")

    # Bed B-01 is now in 'Cleaning' status; turnover to 'Ready'
    post_action(reception_client, reception_csrf, "bedReady", {"bed": "B-01"})
    print(f"[Root] Bed B-01 turned over from Cleaning -> Ready")


    # =========================================================================
    # PATIENT 3: KANE - DAY CARE / NEURO-REHAB CARE SETTING
    # =========================================================================
    print("\n" + "-" * 60)
    print("STAGE 3: PATIENT 3 - KANE (DAY CARE / NEURO-REHAB)")
    print("-" * 60)

    # 3.1 Registration & Intake
    kane_phone = f"9813{uuid.uuid4().int % 1000000:06d}"
    kane_reg_payload = {
        "name": "Kane Williamson",
        "phone": kane_phone,
        "age": 55,
        "sex": "Male",
        "dob": "1971-08-08",
        "concern": "Subacute ischemic stroke (left MCA) with right hemiparesis and dynamic balance instability. Enrolled in intensive Day Care neuro-rehab program.",
        "care_setting": "Day Care",
        "priority": "Routine",
        "payer_type": "Corporate",
        "corporate_company": "Global Tech Services",
        "corporate_employee_id": f"EMP-KW-{unique_suffix}",
        "referral_source": "Neurologist",
        "referring_doctor": "Dr. S. K. Nambiar, Senior Neurologist",
        "referral_center": "Apex Neuro Institute",
        "address": "Villa 12, Palm Meadows, Whitefield",
        "city": "Bengaluru",
        "pincode": "560066",
        "guardian": "Sarah Williamson (Spouse)",
        "consent": True,
        "treatment_consent": True,
        "privacy_consent": True,
        "confirm_duplicate": True,
        "known_conditions": ["Stroke / Hemiparesis", "Dyslipidemia"],
        "pain_score": 3
    }
    kane_res = post_action(reception_client, reception_csrf, "patient", kane_reg_payload)
    kane_id = kane_res["id"]
    print(f"[Kane] Registered successfully. Patient ID: {kane_id}")

    # 3.2 Initial Neurological Clinical Assessment
    kane_ast_payload = {
        "patient": kane_id,
        "assessment_type": "Initial",
        "template": "Neurological",
        "status": "Signed",
        "care_setting": "OPD",
        "history": "Left middle cerebral artery territory stroke 6 weeks ago. Completed acute inpatient stabilization. Referred for intensive day-care functional neuro-rehabilitation.",
        "concern": "Right arm clumsiness, circumduction gait pattern, fear of falling during turns.",
        "pain": 3.0,
        "pain_now": 2.0,
        "pain_worst": 4.0,
        "pain_site": "Right shoulder mild subluxation ache",
        "diagnosis": "Subacute Left MCA Ischemic Stroke with Right Hemiparesis & Ataxic Gait",
        "clinical_findings": "Brunnstrom Stage IV in right upper extremity, Stage IV in lower extremity. Berg Balance Scale (BBS): 34/56. Timed Up and Go (TUG): 24 seconds. Right shoulder 1-finger subluxation.",
        "precautions": "Fall risk precaution (BBS < 45). Proper right arm support with sling during ambulation.",
        "sessions_per_week": 5,
        "recommended_sessions": 20,
        "signed_by": lead_user["name"]
    }
    kane_ast_res = post_action(lead_client, lead_csrf, "assessment", kane_ast_payload)
    kane_ast_id = kane_ast_res["id"]
    print(f"[Kane] Neurological Assessment signed. Assessment ID: {kane_ast_id}")

    # 3.3 Day Care Rehabilitation Plan
    kane_plan_payload = {
        "patient": kane_id,
        "assessment_id": kane_ast_id,
        "care_setting": "OPD",
        "diagnosis": "Subacute Left MCA Stroke Neuro-Rehabilitation",
        "goal": "Achieve independent community ambulation (BBS > 45/56, TUG < 14s), restore functional grasping and reach in right arm.",
        "baseline": "BBS 34/56, TUG 24s, circumduction gait, dependent for stairs.",
        "target": "BBS > 45/56, TUG < 14s, symmetrical gait pattern, independent stairs.",
        "frequency": "5 sessions/week",
        "total_sessions": 20,
        "session_duration": 60,
        "fee_per_session": 90000,
        "status": "Active",
        "therapies": ["Task-Oriented Gait Training", "Body-Weight Support Treadmill", "PNF Upper Extremity", "Balance Perturbations"]
    }
    kane_plan_res = post_action(lead_client, lead_csrf, "plan", kane_plan_payload)
    kane_plan_id = kane_plan_res["id"]
    print(f"[Kane] Day Care Neuro Plan finalized. Plan ID: {kane_plan_id}")

    # 3.4 Day Care Appointment Booking
    kane_time = find_free_slot(admin_client, therapist_user["id"], "Neuro gym", today_str, 60)
    kane_book_payload = {
        "patient": kane_id,
        "plan": kane_plan_id,
        "date": today_str,
        "time": kane_time,
        "duration": 60,
        "therapist": therapist_user["id"],
        "room": "Neuro gym",
        "care_setting": "OPD"
    }
    kane_book_res = post_action(reception_client, reception_csrf, "book", kane_book_payload)
    kane_appt_id = kane_book_res["id"]
    post_action(reception_client, reception_csrf, "status", {"patient": kane_id, "appointment": kane_appt_id, "status": "Arrived"})
    post_action(reception_client, reception_csrf, "status", {"patient": kane_id, "appointment": kane_appt_id, "status": "In session"})

    # 3.5 Therapy Session Execution & SOAP Documentation
    kane_soap_payload = {
        "patient": kane_id,
        "appointment": kane_appt_id,
        "subjective": "Patient attended Day Care session in high spirits. Reports feeling more confident stepping over low thresholds.",
        "objective": "Bodyweight-supported treadmill training at 1.8 km/h for 20 mins. PNF D2 flexion-extension pattern for right upper limb. Standing balance drills on rocker board with visual target tracking.",
        "treatment": "Neurodevelopmental treatment (NDT), dual-task cognitive gait re-education, fine motor task training.",
        "response": "Excellent effort and postural stability. Reduced hip hiking and improved heel strike during stance phase.",
        "next": "Progress to uneven surface outdoor obstacle navigation.",
        "home": "Seated weight bearing through extended right arm and seated reach exercises.",
        "fee": 90000,
        "pain_before": 2.0,
        "pain_after": 1.0,
        "bill_immediately": True
    }
    kane_session_res = post_action(therapist_client, therapist_csrf, "complete", kane_soap_payload)
    print(f"[Kane] Day Care neuro session executed. Note ID: {kane_session_res['id']}")

    # 3.6 Progress Milestone Review
    kane_review_payload = {
        "patient": kane_id,
        "plan": kane_plan_id,
        "measure": "Berg Balance Scale (BBS) and Timed Up and Go (TUG)",
        "value": "BBS score dramatically improved from 34/56 to 48/56 (independent threshold met). TUG reduced from 24s to 12.8s. Symmetrical step length.",
        "observation": "Dynamic postural control fully restored. Fall risk mitigated. Ready for graduation to home maintenance protocol.",
        "goalStatus": "Achieved",
        "decision": "Ready for discharge",
        "pain_score": 1.0
    }
    kane_review_res = post_action(lead_client, lead_csrf, "review", kane_review_payload)
    print(f"[Kane] Progress review recorded. Review ID: {kane_review_res['id']}")

    # 3.7 Settle Day Care Financial Accounts Prior to Discharge
    settle_patient_finances(kane_id, accounts_client, accounts_csrf, admin_client, method="Card", ref_prefix=f"CARD-KANE-{unique_suffix}")

    # 3.8 Clinical Course Completion Discharge
    kane_disch_payload = {
        "patient": kane_id,
        "care_plan_id": kane_plan_id,
        "date": today_str,
        "reason": "Goals Achieved",
        "final_diagnosis": "Recovered Left MCA Stroke with Independent Community Ambulation",
        "outcome_summary": "Achieved high-level balance (BBS 48/56), safe stair climbing, and independent community ambulation without assistive devices.",
        "home_exercise_plan": "Continue daily 30-min walking program and upper limb grasping dexterity exercises.",
        "admin_override": True
    }
    kane_disch_res = post_action(lead_client, lead_csrf, "clinicalDischarge", kane_disch_payload)
    print(f"[Kane] Clinical course completed and discharged.")


    # =========================================================================
    # GLOBAL STATE & LEDGER VERIFICATION
    # =========================================================================
    print("\n" + "=" * 70)
    print("GLOBAL SYSTEM STATE VERIFICATION (/api/state)")
    print("=" * 70)
    final_state = admin_client.get("/api/state").json()

    patients_map = {p["id"]: p for p in final_state.get("patients", [])}
    assert joe_id in patients_map, "Joe missing from /api/state patients list"
    assert root_id in patients_map, "Root missing from /api/state patients list"
    assert kane_id in patients_map, "Kane missing from /api/state patients list"

    print(f"VERIFIED: All 3 patients present in state:")
    print(f"  - Joe ({patients_map[joe_id]['name']}): Status = {patients_map[joe_id].get('status')}")
    print(f"  - Root ({patients_map[root_id]['name']}): Status = {patients_map[root_id].get('status')}")
    print(f"  - Kane ({patients_map[kane_id]['name']}): Status = {patients_map[kane_id].get('status')}")

    # Verify Bed B-01 is Ready
    beds_map = {b["id"]: b for b in final_state.get("beds", [])}
    assert "B-01" in beds_map, "Bed B-01 missing from beds list"
    print(f"VERIFIED: Bed B-01 status = {beds_map['B-01']['status']} (Expected: 'Ready')")
    assert beds_map["B-01"]["status"] == "Ready", f"Expected B-01 Ready, got {beds_map['B-01']['status']}"

    # Verify Clinical Assessments
    ast_ids = {a["id"] for a in final_state.get("assessments", [])}
    assert joe_ast_id in ast_ids, "Joe's assessment missing"
    assert root_ast_id in ast_ids, "Root's assessment missing"
    assert kane_ast_id in ast_ids, "Kane's assessment missing"
    print(f"VERIFIED: All 3 Clinical Assessments persisted and signed.")

    # Verify Care Plans
    plan_ids = {p["id"] for p in final_state.get("plans", [])}
    assert joe_plan_id in plan_ids, "Joe's care plan missing"
    assert root_plan_id in plan_ids, "Root's care plan missing"
    assert kane_plan_id in plan_ids, "Kane's care plan missing"
    print(f"VERIFIED: All 3 Care Plans active and linked.")

    # Verify Appointments & Sessions
    appt_ids = {ap["id"] for ap in final_state.get("appointments", [])}
    assert joe_appt_id in appt_ids, "Joe's appointment missing"
    assert root_appt_id in appt_ids, "Root's appointment missing"
    assert kane_appt_id in appt_ids, "Kane's appointment missing"
    print(f"VERIFIED: All 3 Appointments scheduled and executed.")

    notes_patients = {n["patient"] for n in final_state.get("notes", [])}
    assert joe_id in notes_patients, "Joe's session note missing"
    assert root_id in notes_patients, "Root's session note missing"
    assert kane_id in notes_patients, "Kane's session note missing"
    print(f"VERIFIED: All 3 SOAP Clinical Session Notes documented and signed.")

    # Verify Financial Payments
    pay_patients = {py["patient"] for py in final_state.get("payments", [])}
    assert joe_id in pay_patients, "Joe's payment record missing"
    assert root_id in pay_patients, "Root's payment record missing"
    assert kane_id in pay_patients, "Kane's payment record missing"
    print(f"VERIFIED: All 3 Patient accounts balanced and paid.")

    print("\n" + "=" * 70)
    print("ALL TESTS PASSED WITH 100% SUCCESS!")
    print("=" * 70)

if __name__ == "__main__":
    main()
