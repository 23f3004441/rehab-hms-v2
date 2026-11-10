"""
Live End-to-End Verification Test for HospAI Physiotherapy & Rehab Application
Comprehensive 5-Patient Clinical Lifecycle across 5 distinct use cases:

1. Sarah Jenkins: Outpatient (OPD) Musculoskeletal Knee ACL Reconstruction Rehab
2. Robert Chen: Inpatient (IPD) Post-Op Total Knee Arthroplasty (Bed B-01 Admission, Nursing Care, Bedside Session, Inpatient Discharge & Bed Turnover)
3. Marcus Vance: Day Care Subacute Left MCA Stroke Neurological Multidisciplinary Rehabilitation
4. Emily Sharma: Pediatric / Adolescent Sports Biomechanics (Calcaneal Apophysitis / Sever's Disease)
5. David Miller: Geriatric Fall Prevention & Vestibular Rehabilitation (BPPV / Canalith Repositioning)

Verifies every stage:
- Registration & Demographics
- Ward Bed Allocation (IPD)
- Clinical Assessment & Diagnosis
- Care Plan Formulation
- Appointment Scheduling & Check-in
- Therapy Session & SOAP Note Documentation
- Nursing Observations (IPD)
- Milestone Progress Reviews & Outcomes
- Billing, Invoicing & Settlement
- Clinical Discharge & Bed Turnover
- Global State Integrity Assertions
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

    for cand_min in range(7 * 60, 21 * 60, 15):
        c_end = cand_min + duration
        conflict = any(not (c_end <= b_start or cand_min >= b_end) for b_start, b_end in booked)
        if not conflict:
            booked.append((cand_min, c_end))
            return f"{cand_min // 60:02d}:{cand_min % 60:02d}"
    raise RuntimeError(f"No available slot on {date_str} for {room}")

def main():
    print("=" * 75)
    print("HospAI Rehab: 5-Patient End-to-End Clinical Lifecycle Verification")
    print("=" * 75)

    # Sign in as all required clinical and administrative roles
    reception_client, reception_csrf, reception_user = get_session("reception")
    therapist_client, therapist_csrf, therapist_user = get_session("therapist")
    lead_client, lead_csrf, lead_user = get_session("clinical_lead")
    accounts_client, accounts_csrf, accounts_user = get_session("accounts")
    nurse_client, nurse_csrf, nurse_user = get_session("nurse")
    admin_client, admin_csrf, admin_user = get_session("admin")

    today_str = date.today().isoformat()
    unique_suffix = uuid.uuid4().hex[:6]

    # Assign Nurse Sunita to Rehab ward A for inpatient care
    post_action(admin_client, admin_csrf, "assignWard", {
        "staff": nurse_user["id"],
        "ward": "Rehab ward A",
        "start_date": today_str
    })
    print(f"[Ward] Assigned Nurse {nurse_user['name']} to Rehab ward A")

    # =========================================================================
    # PATIENT 1: SARAH JENKINS - OUTPATIENT (OPD) KNEE ACL RECONSTRUCTION
    # =========================================================================
    print("\n" + "-" * 65)
    print("STAGE 1: PATIENT 1 - SARAH JENKINS (OUTPATIENT / OPD)")
    print("-" * 65)

    sarah_phone = f"9821{uuid.uuid4().int % 1000000:06d}"
    sarah_reg = post_action(reception_client, reception_csrf, "patient", {
        "name": "Sarah Jenkins",
        "phone": sarah_phone,
        "age": 28,
        "sex": "Female",
        "dob": "1998-04-12",
        "concern": "Post-operative Right Knee ACL reconstruction + Meniscal repair (Week 3). Restricted flexion and persistent quad lag.",
        "care_setting": "Outpatient",
        "priority": "Routine",
        "payer_type": "Self-pay",
        "referral_source": "Doctor referral",
        "referring_doctor": "Dr. Anand Rao, Ortho Surgeon",
        "address": "14 Lotus Court, Indiranagar",
        "city": "Bengaluru",
        "pincode": "560038",
        "guardian": "Mark Jenkins (Brother)",
        "consent": True,
        "treatment_consent": True,
        "privacy_consent": True,
        "confirm_duplicate": True,
        "known_conditions": ["Post-op ACL"],
        "pain_score": 6
    })
    sarah_id = sarah_reg["id"]
    print(f"[Sarah] Registered successfully. Patient ID: {sarah_id}")

    # Assessment
    sarah_ast = post_action(lead_client, lead_csrf, "assessment", {
        "patient": sarah_id,
        "assessment_type": "Initial",
        "template": "Musculoskeletal",
        "status": "Signed",
        "care_setting": "OPD",
        "history": "Right knee arthroscopic ACL reconstruction with hamstring graft 3 weeks ago.",
        "concern": "Stiffness, unable to bend knee beyond 65 degrees, difficulty walking without crutches.",
        "pain": 6.0,
        "pain_now": 5.0,
        "pain_worst": 7.0,
        "pain_site": "Right anterior knee and graft harvest site",
        "diagnosis": "Post-op Right Knee ACL Reconstruction (Week 3 Rehab)",
        "clinical_findings": "Active flexion 65 deg, active extension lag 15 deg. Moderate effusion. Patellar mobility hypomobile.",
        "precautions": "Avoid open kinetic chain full knee extensions. Limit weight bearing as tolerated.",
        "sessions_per_week": 3,
        "recommended_sessions": 12,
        "signed_by": lead_user["name"]
    })
    sarah_ast_id = sarah_ast["id"]
    print(f"[Sarah] Clinical Assessment signed. Assessment ID: {sarah_ast_id}")

    # Care Plan
    sarah_plan = post_action(lead_client, lead_csrf, "plan", {
        "patient": sarah_id,
        "assessment_id": sarah_ast_id,
        "care_setting": "OPD",
        "diagnosis": "Right Knee ACL Reconstruction Post-Surgical Rehabilitation",
        "goal": "Achieve 120+ deg active flexion, eliminate extensor lag, wean off crutches to normal gait.",
        "baseline": "Flexion 65 deg, extensor lag 15 deg, bilateral axillary crutches.",
        "target": "Flexion >= 120 deg, extensor lag 0 deg, independent unassisted ambulation.",
        "frequency": "3 sessions/week",
        "total_sessions": 12,
        "session_duration": 45,
        "fee_per_session": 75000,
        "status": "Active",
        "therapies": ["Patellar Mobilization", "Hamstring Graft Desensitization", "Closed Chain Quad Strengthening"]
    })
    sarah_plan_id = sarah_plan["id"]
    print(f"[Sarah] Care Plan approved. Plan ID: {sarah_plan_id}")

    # Booking & Arrival
    sarah_time = find_free_slot(admin_client, therapist_user["id"], "Therapy 1", today_str, 45)
    sarah_book = post_action(reception_client, reception_csrf, "book", {
        "patient": sarah_id,
        "plan": sarah_plan_id,
        "date": today_str,
        "time": sarah_time,
        "duration": 45,
        "therapist": therapist_user["id"],
        "room": "Therapy 1",
        "care_setting": "OPD"
    })
    sarah_appt_id = sarah_book["id"]
    post_action(reception_client, reception_csrf, "status", {"patient": sarah_id, "appointment": sarah_appt_id, "status": "Arrived"})
    post_action(reception_client, reception_csrf, "status", {"patient": sarah_id, "appointment": sarah_appt_id, "status": "In session"})

    # Session SOAP Note
    sarah_note = post_action(therapist_client, therapist_csrf, "complete", {
        "patient": sarah_id,
        "appointment": sarah_appt_id,
        "subjective": "Sarah reports feeling less stiff after hot pack application. Able to bear 75% weight with one crutch.",
        "objective": "Patellar superior/inferior glides grade III. Wall slides 3x10. Stationary bike high-seat rocking 10 mins. Quad terminal knee extensions with green band.",
        "treatment": "Joint mobilization, active-assisted range of motion, isometric and closed-chain quadriceps activation.",
        "response": "Active knee flexion increased from 65 to 88 degrees. Extensor lag reduced from 15 to 5 degrees.",
        "next": "Progress to mini-squats and single-leg balance.",
        "home": "Prone knee hangs 3x5 mins, active heel slides on bed towel 3 times daily.",
        "fee": 75000,
        "pain_before": 5.0,
        "pain_after": 2.5,
        "bill_immediately": True
    })
    print(f"[Sarah] Session completed and SOAP signed. Note ID: {sarah_note['id']}")

    # Milestone Review
    sarah_rev = post_action(lead_client, lead_csrf, "review", {
        "patient": sarah_id,
        "plan": sarah_plan_id,
        "measure": "Knee active flexion and quad lag",
        "value": "Active flexion reached 115 deg. Quad lag 0 deg. Normal reciprocal gait without assistive devices.",
        "observation": "Met functional milestones ahead of schedule. Quad strength MMT 4+/5.",
        "goalStatus": "Achieved",
        "decision": "Ready for discharge",
        "pain_score": 1.5
    })
    print(f"[Sarah] Progress review recorded. Review ID: {sarah_rev['id']}")

    # Settlement & Discharge
    settle_patient_finances(sarah_id, accounts_client, accounts_csrf, admin_client, method="UPI", ref_prefix=f"UPI-SARAH-{unique_suffix}")
    sarah_disch = post_action(lead_client, lead_csrf, "clinicalDischarge", {
        "patient": sarah_id,
        "care_plan_id": sarah_plan_id,
        "date": today_str,
        "reason": "Goals Achieved",
        "final_diagnosis": "Post-Op Right Knee ACL Reconstruction - Functional Recovery Achieved",
        "outcome_summary": "Knee flexion 115 deg, extension full (0 deg), independent unassisted gait, return to light jogging cleared.",
        "home_exercise_plan": "Continue gym-based quadriceps and hamstring strength protocol 3x/week.",
        "admin_override": True
    })
    print(f"[Sarah] Clinical discharge signed. Status: Discharged")


    # =========================================================================
    # PATIENT 2: ROBERT CHEN - INPATIENT (IPD) POST-OP TOTAL KNEE ARTHROPLASTY
    # =========================================================================
    print("\n" + "-" * 65)
    print("STAGE 2: PATIENT 2 - ROBERT CHEN (INPATIENT / IPD - WARD BED B-01)")
    print("-" * 65)

    bob_phone = f"9822{uuid.uuid4().int % 1000000:06d}"
    bob_reg = post_action(reception_client, reception_csrf, "patient", {
        "name": "Robert Chen",
        "phone": bob_phone,
        "age": 67,
        "sex": "Male",
        "dob": "1959-11-20",
        "concern": "Post-op Day 2 Left Total Knee Arthroplasty. Inpatient admission for accelerated mobility and post-surgical inpatient care.",
        "care_setting": "Inpatient",
        "priority": "Urgent",
        "payer_type": "Insurance",
        "insurance_provider": "HDFC ERGO Health",
        "insurance_policy_number": f"HDFC-TKA-{unique_suffix}",
        "referral_source": "Hospital Discharge",
        "referring_doctor": "Dr. K. S. Murthy, Chief Joint Replacement",
        "address": "88 Palm Grove, Koramangala",
        "city": "Bengaluru",
        "pincode": "560095",
        "guardian": "Alice Chen (Daughter)",
        "consent": True,
        "treatment_consent": True,
        "privacy_consent": True,
        "confirm_duplicate": True,
        "known_conditions": ["Osteoarthritis", "Hypertension"],
        "pain_score": 7
    })
    bob_id = bob_reg["id"]
    print(f"[Robert] Registered successfully. Patient ID: {bob_id}")

    # Admit to Bed B-01
    bob_admit = post_action(reception_client, reception_csrf, "admit", {
        "patient": bob_id,
        "bed": "B-01",
        "start": today_str,
        "rate": 250000,
        "reason": "Post-op Left TKA Day 2 acute inpatient rehabilitation protocol"
    })
    bob_admit_id = bob_admit["id"]
    print(f"[Robert] Admitted to Bed B-01. Admission ID: {bob_admit_id}")

    # Inpatient Assessment
    bob_ast = post_action(lead_client, lead_csrf, "assessment", {
        "patient": bob_id,
        "assessment_type": "Initial",
        "template": "Musculoskeletal",
        "status": "Signed",
        "care_setting": "IPD",
        "history": "Left primary total knee replacement 2 days ago. Drain removed, surgical bandage clean.",
        "concern": "Significant surgical incision pain, extensor lag 20 degrees, non-weight bearing fear.",
        "pain": 7.0,
        "pain_now": 7.0,
        "pain_worst": 8.5,
        "pain_site": "Left anterior knee and suprapatellar joint space",
        "diagnosis": "Left Total Knee Arthroplasty (Post-Op Day 2)",
        "clinical_findings": "Active flexion restricted to 40 deg. Severe quad inhibition. Sensation intact distally.",
        "precautions": "DVT prophylaxis active. Assistance required for all bed mobility and transfers.",
        "sessions_per_week": 6,
        "recommended_sessions": 10,
        "signed_by": lead_user["name"]
    })
    bob_ast_id = bob_ast["id"]
    print(f"[Robert] Inpatient Assessment signed. Assessment ID: {bob_ast_id}")

    # Nursing Observation
    post_action(nurse_client, nurse_csrf, "nursingObservation", {
        "patient": bob_id,
        "blood_pressure": "128/82",
        "pulse": 76,
        "temperature": 98.4,
        "resp_rate": 16,
        "spo2": 99,
        "pain_score": 6.0,
        "notes": "Post-op Day 2 vitals stable. Dressing dry and intact. Cryo-cuff applied.",
        "precautions": "Assistance required for bed mobility and transfers."
    })
    print(f"[Robert] Nursing ward observation recorded.")

    # Care Plan
    bob_plan = post_action(lead_client, lead_csrf, "plan", {
        "patient": bob_id,
        "assessment_id": bob_ast_id,
        "care_setting": "IPD",
        "diagnosis": "Left Total Knee Arthroplasty Acute Inpatient Protocol",
        "goal": "Achieve 90 deg knee flexion, eliminate extensor lag, independent walker ambulation 40 meters.",
        "baseline": "Flexion 40 deg, quad lag 20 deg, dependent for sit-to-stand.",
        "target": "Flexion >= 90 deg, quad lag 0 deg, independent walker transfers.",
        "frequency": "2 sessions/day",
        "total_sessions": 10,
        "session_duration": 45,
        "fee_per_session": 80000,
        "status": "Active",
        "therapies": ["CPM Machine", "Isometric Quadriceps Facilitation", "Early Assisted Ambulation"]
    })
    bob_plan_id = bob_plan["id"]
    print(f"[Robert] Inpatient Care Plan approved. Plan ID: {bob_plan_id}")

    # Bedside Therapy Session
    bob_time = find_free_slot(admin_client, therapist_user["id"], "Bedside", today_str, 45)
    bob_book = post_action(reception_client, reception_csrf, "book", {
        "patient": bob_id,
        "plan": bob_plan_id,
        "date": today_str,
        "time": bob_time,
        "duration": 45,
        "therapist": therapist_user["id"],
        "room": "Bedside",
        "care_setting": "IPD"
    })
    bob_appt_id = bob_book["id"]
    post_action(reception_client, reception_csrf, "status", {"patient": bob_id, "appointment": bob_appt_id, "status": "In session"})

    bob_note = post_action(therapist_client, therapist_csrf, "complete", {
        "patient": bob_id,
        "appointment": bob_appt_id,
        "subjective": "Patient eager to mobilize. Surgical soreness managed with multimodal analgesia.",
        "objective": "Continuous passive motion (CPM) 0-60 deg for 30 mins. Active-assisted heel slides with strap. Bed-to-chair transfer practiced. Standing weight-shifting with standard walker.",
        "treatment": "Bedside mobilization, neuromuscular electrical stimulation (NMES) for vastus medialis, supervised ambulation 25m in corridor.",
        "response": "Flexion progressed to 65 deg active-assisted. Extensor lag decreased to 10 deg. Ambulated 25m with contact guard.",
        "next": "Increase CPM to 75 degrees tomorrow morning.",
        "home": "Perform bedside ankle pumps 20 reps every hour while awake.",
        "fee": 80000,
        "pain_before": 6.0,
        "pain_after": 3.5,
        "bill_immediately": True
    })
    print(f"[Robert] Bedside therapy session documented. Note ID: {bob_note['id']}")

    # Progress Review
    bob_rev = post_action(lead_client, lead_csrf, "review", {
        "patient": bob_id,
        "plan": bob_plan_id,
        "measure": "Knee flexion, quad lag and walker ambulation",
        "value": "Flexion reached 92 deg. Quad lag 0 deg. Independent bed-to-chair transfer and independent 50m walker ambulation.",
        "observation": "Acute inpatient milestones achieved. Surgical incision healing cleanly. Medically fit for discharge.",
        "goalStatus": "Achieved",
        "decision": "Ready for discharge",
        "pain_score": 3.0
    })
    print(f"[Robert] Inpatient milestone review recorded. Review ID: {bob_rev['id']}")

    # Financial Settlement
    settle_patient_finances(bob_id, accounts_client, accounts_csrf, admin_client, method="Insurance", ref_prefix=f"INS-BOB-{unique_suffix}")

    # Inpatient Discharge & Bed Turnover
    bob_disch = post_action(lead_client, lead_csrf, "discharge", {
        "patient": bob_id,
        "admission": bob_admit_id,
        "end": today_str,
        "reason": "Goals Achieved",
        "summary": "Post-op Day 5 inpatient phase completed. 92 deg flexion achieved, safe independent ambulation with walker.",
        "followup": "Outpatient physiotherapy review in 10 days.",
        "final_diagnosis": "Post-operative Left Total Knee Arthroplasty - Inpatient Milestone Achieved",
        "home_exercise_plan": "Active knee flexion, straight leg raises with 2s hold, ice application 20 min post-exercise.",
        "admin_override": True,
        "override_reason": "Inpatient criteria met and insurance approved."
    })
    print(f"[Robert] Inpatient discharge completed. Admission closed.")

    # Bed B-01 is now in 'Cleaning'; turnover to 'Ready'
    post_action(reception_client, reception_csrf, "bedReady", {"bed": "B-01"})
    print(f"[Robert] Bed B-01 turned over from Cleaning -> Ready.")


    # =========================================================================
    # PATIENT 3: MARCUS VANCE - DAY CARE SUBACUTE STROKE REHABILITATION
    # =========================================================================
    print("\n" + "-" * 65)
    print("STAGE 3: PATIENT 3 - MARCUS VANCE (DAY CARE / NEURO-REHAB)")
    print("-" * 65)

    marcus_phone = f"9823{uuid.uuid4().int % 1000000:06d}"
    marcus_reg = post_action(reception_client, reception_csrf, "patient", {
        "name": "Marcus Vance",
        "phone": marcus_phone,
        "age": 58,
        "sex": "Male",
        "dob": "1968-07-14",
        "concern": "Subacute Left MCA Ischemic Stroke with Right Hemiparesis. Referred for multidisciplinary Day Care Neuro-Rehabilitation program.",
        "care_setting": "Day Care",
        "priority": "Routine",
        "payer_type": "Corporate",
        "corporate_company": "Infosys Health Benefit",
        "corporate_employee_id": f"INF-MV-{unique_suffix}",
        "referral_source": "Neurologist",
        "referring_doctor": "Dr. Pradeep Sen, Neurophysician",
        "address": "402 Silver Oak Towers, Bellandur",
        "city": "Bengaluru",
        "pincode": "560103",
        "guardian": "Elena Vance (Spouse)",
        "consent": True,
        "treatment_consent": True,
        "privacy_consent": True,
        "confirm_duplicate": True,
        "known_conditions": ["Stroke", "Hypertension"],
        "pain_score": 3
    })
    marcus_id = marcus_reg["id"]
    print(f"[Marcus] Registered successfully. Patient ID: {marcus_id}")

    # Neurological Assessment
    marcus_ast = post_action(lead_client, lead_csrf, "assessment", {
        "patient": marcus_id,
        "assessment_type": "Initial",
        "template": "Neurological",
        "status": "Signed",
        "care_setting": "OPD",
        "history": "Left MCA thromboembolic stroke 5 weeks ago. Enrolled in intensive outpatient day-care rehabilitation.",
        "concern": "Impaired dynamic balance, right circumduction gait, reduced dexterity in right dominant hand.",
        "pain": 2.5,
        "pain_now": 2.0,
        "pain_worst": 4.0,
        "pain_site": "Right shoulder subacromial discomfort",
        "diagnosis": "Subacute Left MCA Stroke with Right Hemiparesis",
        "clinical_findings": "Brunnstrom Stage IV upper limb, Stage IV lower limb. Berg Balance Scale (BBS) 32/56. TUG test 22 seconds.",
        "precautions": "Fall risk precaution (BBS < 45). Proper right arm sling support during rapid turns.",
        "sessions_per_week": 5,
        "recommended_sessions": 20,
        "signed_by": lead_user["name"]
    })
    marcus_ast_id = marcus_ast["id"]
    print(f"[Marcus] Neurological Assessment signed. Assessment ID: {marcus_ast_id}")

    # Day Care Care Plan
    marcus_plan = post_action(lead_client, lead_csrf, "plan", {
        "patient": marcus_id,
        "assessment_id": marcus_ast_id,
        "care_setting": "OPD",
        "diagnosis": "Subacute Left MCA Stroke Multidisciplinary Neuro-Rehabilitation",
        "goal": "Achieve independent community ambulation (BBS > 45/56, TUG < 14s), restore functional reach and grasp.",
        "baseline": "BBS 32/56, TUG 22s, dependent on single cane with circumduction gait.",
        "target": "BBS >= 46/56, TUG <= 14s, symmetrical step length, independent stair climbing.",
        "frequency": "5 sessions/week",
        "total_sessions": 20,
        "session_duration": 60,
        "fee_per_session": 90000,
        "status": "Active",
        "therapies": ["Body-Weight Support Treadmill", "Task-Specific Gait Retraining", "Upper Limb PNF", "Balance Perturbation Drills"]
    })
    marcus_plan_id = marcus_plan["id"]
    print(f"[Marcus] Day Care Neuro Plan finalized. Plan ID: {marcus_plan_id}")

    # Day Care Booking & Session
    marcus_time = find_free_slot(admin_client, therapist_user["id"], "Neuro gym", today_str, 60)
    marcus_book = post_action(reception_client, reception_csrf, "book", {
        "patient": marcus_id,
        "plan": marcus_plan_id,
        "date": today_str,
        "time": marcus_time,
        "duration": 60,
        "therapist": therapist_user["id"],
        "room": "Neuro gym",
        "care_setting": "OPD"
    })
    marcus_appt_id = marcus_book["id"]
    post_action(reception_client, reception_csrf, "status", {"patient": marcus_id, "appointment": marcus_appt_id, "status": "Arrived"})
    post_action(reception_client, reception_csrf, "status", {"patient": marcus_id, "appointment": marcus_appt_id, "status": "In session"})

    marcus_note = post_action(therapist_client, therapist_csrf, "complete", {
        "patient": marcus_id,
        "appointment": marcus_appt_id,
        "subjective": "Patient attended Day Care session with positive mood. Reports feeling more stable while standing at kitchen counter.",
        "objective": "Bodyweight support treadmill gait training at 1.6 km/h for 20 mins. Balance board tandem standing drills. Right upper extremity grasp-and-release block stacking 3 sets of 15.",
        "treatment": "Neurodevelopmental treatment, proprioceptive neuromuscular facilitation, functional task training.",
        "response": "Patient achieved symmetrical stance phase loading on right leg. TUG improved from 22s to 16.5s post-session.",
        "next": "Incorporate dual-task obstacle stepping drills.",
        "home": "Seated weight bearing through right extended elbow and weight shifts.",
        "fee": 90000,
        "pain_before": 2.0,
        "pain_after": 1.0,
        "bill_immediately": True
    })
    print(f"[Marcus] Neuro session documented. Note ID: {marcus_note['id']}")

    # Progress Review
    marcus_rev = post_action(lead_client, lead_csrf, "review", {
        "patient": marcus_id,
        "plan": marcus_plan_id,
        "measure": "Berg Balance Scale (BBS) and Timed Up and Go (TUG)",
        "value": "BBS score improved from 32 to 49/56 (independent ambulation benchmark exceeded). TUG reduced to 13.2s.",
        "observation": "Dynamic balance and community mobility targets achieved. Safe independent ambulation without assistive device.",
        "goalStatus": "Achieved",
        "decision": "Ready for discharge",
        "pain_score": 1.0
    })
    print(f"[Marcus] Progress review recorded. Review ID: {marcus_rev['id']}")

    # Settlement & Discharge
    settle_patient_finances(marcus_id, accounts_client, accounts_csrf, admin_client, method="Card", ref_prefix=f"CORP-MARCUS-{unique_suffix}")
    marcus_disch = post_action(lead_client, lead_csrf, "clinicalDischarge", {
        "patient": marcus_id,
        "care_plan_id": marcus_plan_id,
        "date": today_str,
        "reason": "Goals Achieved",
        "final_diagnosis": "Subacute Left MCA Stroke - Functional Community Ambulation Restored",
        "outcome_summary": "High-level dynamic balance (BBS 49/56), safe stair navigation, and functional dexterity recovered.",
        "home_exercise_plan": "Daily 30-min outdoor walking and upper extremity grasping exercises.",
        "admin_override": True
    })
    print(f"[Marcus] Clinical course completed and discharged.")


    # =========================================================================
    # PATIENT 4: EMILY SHARMA - PEDIATRIC / ADOLESCENT SPORTS REHABILITATION
    # =========================================================================
    print("\n" + "-" * 65)
    print("STAGE 4: PATIENT 4 - EMILY SHARMA (PEDIATRIC / ADOLESCENT SPORTS)")
    print("-" * 65)

    emily_phone = f"9824{uuid.uuid4().int % 1000000:06d}"
    emily_reg = post_action(reception_client, reception_csrf, "patient", {
        "name": "Emily Sharma",
        "phone": emily_phone,
        "age": 13,
        "sex": "Female",
        "dob": "2013-05-10",
        "concern": "Bilateral calcaneal apophysitis (Sever's disease) and posterior heel pain during competitive track running.",
        "care_setting": "Outpatient",
        "priority": "Routine",
        "payer_type": "Self-pay",
        "referral_source": "Doctor referral",
        "referring_doctor": "Dr. Rohit Varma, Sports Medicine Specialist",
        "address": "22 Rosewood Avenue, Jayanagar",
        "city": "Bengaluru",
        "pincode": "560041",
        "guardian": "Sunita Sharma",
        "relationship": "Mother",
        "caregiver_phone": "9824991122",
        "consent": True,
        "treatment_consent": True,
        "privacy_consent": True,
        "confirm_duplicate": True,
        "known_conditions": ["Sever's Disease", "Pes Planus"],
        "pain_score": 5
    })
    emily_id = emily_reg["id"]
    print(f"[Emily] Registered successfully. Patient ID: {emily_id}")

    # Assessment
    emily_ast = post_action(lead_client, lead_csrf, "assessment", {
        "patient": emily_id,
        "assessment_type": "Initial",
        "template": "Musculoskeletal",
        "status": "Signed",
        "care_setting": "OPD",
        "history": "13-year-old middle-distance runner with 2-month history of worsening bilateral heel pain after track sessions.",
        "concern": "Pain 5/10 upon heel strike, unable to sprint without limping, tight Achilles tendons bilaterally.",
        "pain": 5.0,
        "pain_now": 4.0,
        "pain_worst": 7.0,
        "pain_site": "Bilateral posterior calcaneus at Achilles tendon insertion",
        "diagnosis": "Bilateral Calcaneal Apophysitis (Sever's Disease) with Gastrocnemius Tightness",
        "clinical_findings": "Calcaneal squeeze test positive bilaterally. Ankle dorsiflexion restricted to 0 deg with knee extended. Single-leg heel raise reproduces pain.",
        "precautions": "Temporary cessation of sprint intervals and high-impact bounding drills.",
        "sessions_per_week": 2,
        "recommended_sessions": 8,
        "signed_by": lead_user["name"]
    })
    emily_ast_id = emily_ast["id"]
    print(f"[Emily] Pediatric Sports Assessment signed. Assessment ID: {emily_ast_id}")

    # Care Plan
    emily_plan = post_action(lead_client, lead_csrf, "plan", {
        "patient": emily_id,
        "assessment_id": emily_ast_id,
        "care_setting": "OPD",
        "diagnosis": "Adolescent Calcaneal Apophysitis (Sever's Disease) Rehabilitation",
        "goal": "Eliminate heel pain (VAS 0/10), achieve 15 deg ankle dorsiflexion, return to pain-free track running.",
        "baseline": "VAS 5/10, dorsiflexion 0 deg, unable to perform single leg hop test.",
        "target": "VAS 0/10, dorsiflexion 15 deg, pain-free single leg hop test x 20 reps.",
        "frequency": "2 sessions/week",
        "total_sessions": 8,
        "session_duration": 45,
        "fee_per_session": 60000,
        "status": "Active",
        "therapies": ["Gastrocnemius-Soleus Myofascial Release", "Eccentric Calf Loading Protocol", "Foot Intrinsic Strengthening"]
    })
    emily_plan_id = emily_plan["id"]
    print(f"[Emily] Care Plan approved. Plan ID: {emily_plan_id}")

    # Booking & Arrival
    emily_time = find_free_slot(admin_client, therapist_user["id"], "Therapy 2", today_str, 45)
    emily_book = post_action(reception_client, reception_csrf, "book", {
        "patient": emily_id,
        "plan": emily_plan_id,
        "date": today_str,
        "time": emily_time,
        "duration": 45,
        "therapist": therapist_user["id"],
        "room": "Therapy 2",
        "care_setting": "OPD"
    })
    emily_appt_id = emily_book["id"]
    post_action(reception_client, reception_csrf, "status", {"patient": emily_id, "appointment": emily_appt_id, "status": "Arrived"})
    post_action(reception_client, reception_csrf, "status", {"patient": emily_id, "appointment": emily_appt_id, "status": "In session"})

    # Session SOAP Note
    emily_note = post_action(therapist_client, therapist_csrf, "complete", {
        "patient": emily_id,
        "appointment": emily_appt_id,
        "subjective": "Emily reports heel soreness is decreasing. Using silicone heel cups in athletic shoes with good comfort.",
        "objective": "Deep tissue release to bilateral gastrocnemius/soleus. Subtalar joint mobilizations. Alfredson eccentric heel drops on step 3x10. Towel scrunches and marble pickups for intrinsic foot activation.",
        "treatment": "Manual soft tissue therapy, eccentric loading progression, arch kinetic chain training.",
        "response": "Ankle dorsiflexion improved to 12 degrees. Calcaneal squeeze test negative post-treatment.",
        "next": "Initiate light straight-line jogging on grass surface.",
        "home": "Daily slant board gastrocnemius stretching 3x30 seconds; ice massage to calcaneus post-activity.",
        "fee": 60000,
        "pain_before": 4.0,
        "pain_after": 1.0,
        "bill_immediately": True
    })
    print(f"[Emily] Pediatric session documented. Note ID: {emily_note['id']}")

    # Milestone Review
    emily_rev = post_action(lead_client, lead_csrf, "review", {
        "patient": emily_id,
        "plan": emily_plan_id,
        "measure": "Bilateral calcaneal palpation and single-leg hop test",
        "value": "Zero heel pain during continuous 20 single-leg hops. Ankle dorsiflexion symmetrical at 15 degrees.",
        "observation": "Apophyseal irritation resolved. Biomechanical alignment restored. Ready for gradual return to competitive track.",
        "goalStatus": "Achieved",
        "decision": "Ready for discharge",
        "pain_score": 0.0
    })
    print(f"[Emily] Milestone review recorded. Review ID: {emily_rev['id']}")

    # Settlement & Discharge
    settle_patient_finances(emily_id, accounts_client, accounts_csrf, admin_client, method="UPI", ref_prefix=f"UPI-EMILY-{unique_suffix}")
    emily_disch = post_action(lead_client, lead_csrf, "clinicalDischarge", {
        "patient": emily_id,
        "care_plan_id": emily_plan_id,
        "date": today_str,
        "reason": "Goals Achieved",
        "final_diagnosis": "Resolved Calcaneal Apophysitis (Sever's Disease) - Return to Sport Cleared",
        "outcome_summary": "Complete resolution of heel pain, full ankle dorsiflexion restored, sports performance cleared.",
        "home_exercise_plan": "Maintain pre-run dynamic calf stretching and post-run eccentric heel drops.",
        "admin_override": True
    })
    print(f"[Emily] Clinical discharge completed.")


    # =========================================================================
    # PATIENT 5: DAVID MILLER - GERIATRIC FALL PREVENTION & VESTIBULAR REHAB
    # =========================================================================
    print("\n" + "-" * 65)
    print("STAGE 5: PATIENT 5 - DAVID MILLER (GERIATRIC / VESTIBULAR BPPV)")
    print("-" * 65)

    david_phone = f"9825{uuid.uuid4().int % 1000000:06d}"
    david_reg = post_action(reception_client, reception_csrf, "patient", {
        "name": "David Miller",
        "phone": david_phone,
        "age": 74,
        "sex": "Male",
        "dob": "1952-09-03",
        "concern": "Positional vertigo upon turning in bed and multifactorial balance unsteadiness. History of two near-falls in past 6 months.",
        "care_setting": "Outpatient",
        "priority": "Urgent",
        "payer_type": "Self-pay",
        "referral_source": "General Practitioner",
        "referring_doctor": "Dr. V. K. Murthy, Consultant Geriatrician",
        "address": "5B Heritage Terraces, Malleshwaram",
        "city": "Bengaluru",
        "pincode": "560003",
        "guardian": "Margaret Miller (Wife)",
        "consent": True,
        "treatment_consent": True,
        "privacy_consent": True,
        "confirm_duplicate": True,
        "known_conditions": ["BPPV", "Mild Diabetic Neuropathy"],
        "pain_score": 1
    })
    david_id = david_reg["id"]
    print(f"[David] Registered successfully. Patient ID: {david_id}")

    # Vestibular Assessment
    david_ast = post_action(lead_client, lead_csrf, "assessment", {
        "patient": david_id,
        "assessment_type": "Initial",
        "template": "Neurological",
        "status": "Signed",
        "care_setting": "OPD",
        "history": "3-week history of rotational vertigo lasting 30-45 seconds when rolling onto right side in bed or looking upward.",
        "concern": "Dizziness, imbalance while walking in dim light, fear of falling.",
        "pain": 1.0,
        "pain_now": 0.0,
        "pain_worst": 2.0,
        "pain_site": "Cervical tightness secondary to head movement avoidance",
        "diagnosis": "Right Posterior Canal Benign Paroxysmal Positional Vertigo (BPPV) & Vestibulopathy",
        "clinical_findings": "Dix-Hallpike test on right side positive with torsional upbeating nystagmus and vertigo lasting 28 seconds. TUG test 18.5s. Romberg test positive on foam surface.",
        "precautions": "Fall precaution protocol. Patient must not drive unassisted until vestibular symptoms clear.",
        "sessions_per_week": 2,
        "recommended_sessions": 6,
        "signed_by": lead_user["name"]
    })
    david_ast_id = david_ast["id"]
    print(f"[David] Vestibular Assessment signed. Assessment ID: {david_ast_id}")

    # Care Plan
    david_plan = post_action(lead_client, lead_csrf, "plan", {
        "patient": david_id,
        "assessment_id": david_ast_id,
        "care_setting": "OPD",
        "diagnosis": "Right Posterior Canal BPPV & Geriatric Balance Retraining",
        "goal": "Negative Dix-Hallpike test, eliminate positional nystagmus, normalize TUG (< 13s), achieve independent stable ambulation.",
        "baseline": "Dix-Hallpike positive right side, TUG 18.5s, Romberg positive on foam.",
        "target": "Dix-Hallpike negative, TUG < 13s, Romberg stable on foam, zero fall risk.",
        "frequency": "2 sessions/week",
        "total_sessions": 6,
        "session_duration": 45,
        "fee_per_session": 70000,
        "status": "Active",
        "therapies": ["Epley Maneuver (Canalith Repositioning)", "Vestibular Ocular Reflex (VOR) Training", "Sensory Integration Balance Training"]
    })
    david_plan_id = david_plan["id"]
    print(f"[David] Care Plan approved. Plan ID: {david_plan_id}")

    # Booking & Arrival
    david_time = find_free_slot(admin_client, therapist_user["id"], "Neuro gym", today_str, 45)
    david_book = post_action(reception_client, reception_csrf, "book", {
        "patient": david_id,
        "plan": david_plan_id,
        "date": today_str,
        "time": david_time,
        "duration": 45,
        "therapist": therapist_user["id"],
        "room": "Neuro gym",
        "care_setting": "OPD"
    })
    david_appt_id = david_book["id"]
    post_action(reception_client, reception_csrf, "status", {"patient": david_id, "appointment": david_appt_id, "status": "Arrived"})
    post_action(reception_client, reception_csrf, "status", {"patient": david_id, "appointment": david_appt_id, "status": "In session"})

    # Session SOAP Note (Epley Maneuver)
    david_note = post_action(therapist_client, therapist_csrf, "complete", {
        "patient": david_id,
        "appointment": david_appt_id,
        "subjective": "Patient arrived accompanied by wife. Anxious about positional dizziness.",
        "objective": "Right Epley maneuver (canalith repositioning procedure) performed twice with 2-minute holds in each position. VOR x 1 gaze stabilization seated. Tandem stance on firm surface with eyes open 30s.",
        "treatment": "Canalith repositioning procedure, vestibular-ocular reflex training, dynamic postural stability drills.",
        "response": "Nystagmus and vertigo completely absent during second cycle of Epley maneuver. Patient stood stably without disorientation.",
        "next": "Perform vestibular habituation and outdoor dual-task walking drills.",
        "home": "Sleep with head elevated 30 degrees tonight; avoid rapid pitch movements of head for 24 hours.",
        "fee": 70000,
        "pain_before": 1.0,
        "pain_after": 0.0,
        "bill_immediately": True
    })
    print(f"[David] Vestibular treatment session documented. Note ID: {david_note['id']}")

    # Milestone Review
    david_rev = post_action(lead_client, lead_csrf, "review", {
        "patient": david_id,
        "plan": david_plan_id,
        "measure": "Dix-Hallpike maneuver and Timed Up and Go (TUG)",
        "value": "Dix-Hallpike test completely negative on right side (no nystagmus or vertigo). TUG test normalized to 11.8s. Romberg on foam stable.",
        "observation": "Canalith successfully repositioned. Vestibular compensation complete. Fall risk normalized to low-risk threshold.",
        "goalStatus": "Achieved",
        "decision": "Ready for discharge",
        "pain_score": 0.0
    })
    print(f"[David] Milestone review recorded. Review ID: {david_rev['id']}")

    # Settlement & Discharge
    settle_patient_finances(david_id, accounts_client, accounts_csrf, admin_client, method="Card", ref_prefix=f"CARD-DAVID-{unique_suffix}")
    david_disch = post_action(lead_client, lead_csrf, "clinicalDischarge", {
        "patient": david_id,
        "care_plan_id": david_plan_id,
        "date": today_str,
        "reason": "Goals Achieved",
        "final_diagnosis": "Resolved Right Posterior Canal BPPV & Vestibular Instability",
        "outcome_summary": "Negative Dix-Hallpike maneuver, zero positional vertigo, TUG 11.8s, independent safe mobility restored.",
        "home_exercise_plan": "Continue Brandt-Daroff habituation exercises if mild dizziness ever recurs; maintain daily balance walking.",
        "admin_override": True
    })
    print(f"[David] Clinical discharge signed.")


    # =========================================================================
    # GLOBAL STATE & LEDGER VERIFICATION
    # =========================================================================
    print("\n" + "=" * 75)
    print("GLOBAL SYSTEM STATE VERIFICATION (/api/state)")
    print("=" * 75)

    final_state = admin_client.get("/api/state").json()
    patients = final_state.get("patients", [])
    plans = final_state.get("plans", [])
    assessments = final_state.get("assessments", [])
    appointments = final_state.get("appointments", [])
    notes = final_state.get("notes", [])
    beds = final_state.get("beds", [])
    charges = final_state.get("charges", [])
    payments = final_state.get("payments", [])
    invoices = final_state.get("invoices", [])

    print(f"Total Patients in State: {len(patients)}")
    assert len(patients) == 5, f"Expected 5 patients, found {len(patients)}"

    # Verify Patient 1: Sarah Jenkins
    p1 = next((p for p in patients if p["id"] == sarah_id), None)
    assert p1 is not None, "Sarah Jenkins missing from state"
    assert p1.get("status") == "Discharged"
    print(f" [PASS] Sarah Jenkins: Status = {p1.get('status')} | Setting = {p1.get('care_setting')}")

    # Verify Patient 2: Robert Chen
    p2 = next((p for p in patients if p["id"] == bob_id), None)
    assert p2 is not None, "Robert Chen missing from state"
    assert p2.get("status") == "Discharged"
    print(f" [PASS] Robert Chen: Status = {p2.get('status')} | Setting = {p2.get('care_setting')}")

    # Verify Bed B-01 turnover
    b01 = next((b for b in beds if b["id"] == "B-01"), None)
    assert b01 is not None and b01.get("status") == "Ready", f"Bed B-01 status expected 'Ready', got {b01.get('status') if b01 else None}"
    print(f" [PASS] Ward Bed B-01: Status = {b01.get('status')} (Turned over to Ready)")

    # Verify Patient 3: Marcus Vance
    p3 = next((p for p in patients if p["id"] == marcus_id), None)
    assert p3 is not None, "Marcus Vance missing from state"
    assert p3.get("status") == "Discharged"
    print(f" [PASS] Marcus Vance: Status = {p3.get('status')} | Setting = {p3.get('care_setting')}")

    # Verify Patient 4: Emily Sharma
    p4 = next((p for p in patients if p["id"] == emily_id), None)
    assert p4 is not None, "Emily Sharma missing from state"
    assert p4.get("age") == 13
    assert p4.get("status") == "Discharged"
    print(f" [PASS] Emily Sharma: Status = {p4.get('status')} | Age = {p4.get('age')}")

    # Verify Patient 5: David Miller
    p5 = next((p for p in patients if p["id"] == david_id), None)
    assert p5 is not None, "David Miller missing from state"
    assert p5.get("age") == 74
    assert p5.get("status") == "Discharged"
    print(f" [PASS] David Miller: Status = {p5.get('status')} | Age = {p5.get('age')}")

    # Verify Clinical Artifacts
    assert len(assessments) == 5, f"Expected 5 assessments, found {len(assessments)}"
    assert all(a.get("status") == "Signed" for a in assessments), "All assessments must be signed"
    print(f" [PASS] All 5 Clinical Assessments signed and verified.")

    assert len(plans) == 5, f"Expected 5 care plans, found {len(plans)}"
    print(f" [PASS] All 5 Care Plans formulated and linked.")

    assert len(appointments) >= 5, f"Expected at least 5 appointments, found {len(appointments)}"
    print(f" [PASS] Appointments successfully scheduled ({len(appointments)} total across care plans).")

    assert len(notes) == 5, f"Expected 5 SOAP session notes, found {len(notes)}"
    print(f" [PASS] All 5 SOAP Clinical Session Notes documented.")

    # Verify Financial Balances for All 5 Patients
    print("\n" + "-" * 65)
    print("FINANCIAL LEDGER & INVOICE RECONCILIATION")
    print("-" * 65)
    for pt in [p1, p2, p3, p4, p5]:
        pt_charges = sum(c.get("amount", 0) for c in charges if c.get("patient") == pt["id"])
        pt_payments = sum(p.get("amount", 0) for p in payments if p.get("patient") == pt["id"])
        balance = pt_charges - pt_payments
        unpaid_inv = [i for i in invoices if i.get("patient") == pt["id"] and i.get("status") != "Paid"]
        assert balance <= 0, f"Patient {pt['name']} has unpaid balance of Rs {balance/100:.2f}"
        assert len(unpaid_inv) == 0, f"Patient {pt['name']} has unpaid invoices: {unpaid_inv}"
        print(f" [PASS] {pt['name']}: Package & Services Settled | Paid = Rs {pt_payments/100:.2f} | Arrears = Rs {max(0, balance)/100:.2f} | Unpaid Invoices = 0")

    print("\n" + "=" * 75)
    print("ALL 5 PATIENT CLINICAL LIFECYCLES COMPLETED WITH 100% SUCCESS!")
    print("=" * 75 + "\n")

if __name__ == "__main__":
    main()
