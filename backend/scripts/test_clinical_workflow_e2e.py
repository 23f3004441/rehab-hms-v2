import sys
import uuid
import requests

BASE_URL = "http://localhost:8000"

class E2ETestRunner:
    def __init__(self):
        self.session = requests.Session()
        self.users = {}
        self.csrf = {}

    def login(self, username, password):
        resp = self.session.post(f"{BASE_URL}/api/auth/login", json={"username": username, "password": password})
        assert resp.status_code == 200, f"Login failed for {username}: {resp.text}"
        data = resp.json()
        self.users[username] = data.get("user")
        self.csrf[username] = data.get("csrf")
        return self.session.cookies

    def act(self, action, payload, as_user="admin"):
        # Relogin as specific user if needed
        self.login(as_user, "admin123" if as_user == "admin" else "password123")
        csrf = self.csrf.get(as_user, "")
        headers = {
            "X-CSRF-Token": csrf,
            "Idempotency-Key": f"test-idemp-{uuid.uuid4().hex}"
        }
        resp = self.session.post(f"{BASE_URL}/api/actions/{action}", json=payload, headers=headers)
        return resp

    def get_state(self):
        resp = self.session.get(f"{BASE_URL}/api/state")
        assert resp.status_code == 200
        return resp.json()

def run_tests():
    runner = E2ETestRunner()
    print("=== STARTING REHAB-HMS CLINICAL WORKFLOW E2E TESTS ===")

    # 1. Login as Admin
    runner.login("admin", "admin123")
    print("[PASS] Admin login successful")

    # Scenario A: Patient Registration (Mandatory OP)
    test_phone = f"99{uuid.uuid4().int % 100000000:08d}"
    reg_payload = {
        "name": "Devendra Verma",
        "phone": test_phone,
        "age": 52,
        "sex": "Male",
        "dob": "1974-06-15",
        "concern": "Stroke Rehabilitation MCA Infarct",
        "priority": "Routine",
        "payer_type": "Self-pay",
        "registration_fee": 500.0,
        "payment_mode": "Cash",
        "payment_option": "Paid now",
        "address": "Banjara Hills Road No 12",
        "city": "Hyderabad",
        "pincode": "500034",
        "guardian": "Sunil Verma",
        "guardian_phone": "9849011223",
        "guardian_relation": "Son",
        "referral_source": "Doctor referral",
        "referring_doctor": "Dr. Ramesh Neuro",
        "referral_center": "City Neuro Hospital"
    }
    resp = runner.act("patient", reg_payload, as_user="admin")
    assert resp.status_code == 200, f"Patient reg failed: {resp.text}"
    patient_data = resp.json()
    p_id = patient_data["id"]
    print(f"[PASS] Scenario A: Patient registered with ID: {p_id}")

    # Verify Patient is OP and Episode is created in Awaiting Consultation
    st = runner.get_state()
    p = next(x for x in st["patients"] if x["id"] == p_id)
    assert p["current_care_setting"] == "OP", f"Expected OP, got {p.get('current_care_setting')}"
    assert p["clinical_stage"] == "Awaiting Consultation", f"Expected Awaiting Consultation, got {p.get('clinical_stage')}"
    
    ep = next(x for x in st.get("episodes", []) if x.get("patient") == p_id and x.get("status") == "Active")
    assert ep["workflow_stage"] == "Awaiting Consultation", f"Expected Awaiting Consultation, got {ep.get('workflow_stage')}"
    assert ep["current_care_setting"] == "OP"
    print(f"[PASS] Scenario A: Episode verified in stage '{ep['workflow_stage']}' and care setting '{ep['current_care_setting']}'")

    # Find active clinician users
    doc = next(u for u in st["staff"] if u.get("role") in ("clinical_lead", "doctor") or "lead" in u.get("id", "").lower())
    therapist_user = next(u for u in st["staff"] if u.get("role") in ("therapist", "physiotherapist") or "therapist" in u.get("id", "").lower())

    # Scenario B: Consultation Booking (Must not create fake care plans)
    import random
    unique_day = random.randint(10, 28)
    consult_date = f"2026-12-{unique_day:02d}"

    booked_doc_intervals = []
    for a in st["appointments"]:
        if a.get("date") == consult_date and a.get("status") not in ("Cancelled", "No-show"):
            try:
                ot = int(a["time"][:2]) * 60 + int(a["time"][3:5])
                booked_doc_intervals.append((a.get("therapist"), ot, ot + 45))
            except Exception:
                pass

    consult_time = "09:00"
    for slot_m in range(9 * 60, 18 * 60, 45):
        conflict = False
        for th, s, e in booked_doc_intervals:
            if th == doc["id"] and slot_m < e and s < slot_m + 45:
                conflict = True
                break
        if not conflict:
            consult_time = f"{slot_m // 60:02d}:{slot_m % 60:02d}"
            break

    plans_before = len(st.get("plans", []))
    book_payload = {
        "patient": p_id,
        "date": consult_date,
        "time": consult_time,
        "therapist": doc["id"],
        "room": "Therapy 1 (2 Beds)",
        "service_type": "Doctor Consultation",
        "notes": "Initial assessment consultation"
    }
    resp = runner.act("book", book_payload, as_user="admin")
    assert resp.status_code == 200, f"Consultation booking failed: {resp.text}"
    appt_id = resp.json()["id"]
    print(f"[PASS] Scenario B: Consultation booked with appointment ID: {appt_id}")

    st = runner.get_state()
    plans_after = len(st.get("plans", []))
    assert plans_after == plans_before, f"Dummy care plan was created! Before: {plans_before}, After: {plans_after}"
    appt = next(x for x in st["appointments"] if x["id"] == appt_id)
    assert appt.get("plan") is None, f"Expected null plan, got {appt.get('plan')}"
    assert appt.get("appointment_type") == "consultation"
    print("[PASS] Scenario B: Verified no dummy care plan created for consultation booking")

    # Scenario C: Clinical Assessment documentation and Doctor sign-off
    ast_payload = {
        "patient": p_id,
        "assessment_type": "Initial assessment",
        "template": "Neurological",
        "status": "Signed",
        "diagnosis": "Right MCA Ischemic Stroke with Left Hemiparesis",
        "clinical_findings": "Tone +2 on Ashworth scale. Dynamic standing balance grade Fair.",
        "reported_symptoms": "Weakness in left arm and leg, difficulty ambulating.",
        "baseline_measurements": {"VAS": 3, "BBS": 20, "FIM": 54},
        "pain_score": 3,
        "precautions": "Moderate fall risk, ensure supervision during transfers.",
        "is_draft": False,
        "signed": True,
        "signed_by": "Dr. Vikram Rao, MD",
        "fee": 1000.0
    }
    resp = runner.act("assessment", ast_payload, as_user="admin")
    assert resp.status_code == 200, f"Assessment failed: {resp.text}"
    ast_id = resp.json()["id"]
    print(f"[PASS] Scenario C: Clinical assessment signed by doctor with ID: {ast_id}")

    st = runner.get_state()
    ep = next(x for x in st.get("episodes", []) if x.get("patient") == p_id and x.get("status") == "Active")
    assert ep["workflow_stage"] == "Care Plan Pending", f"Expected Care Plan Pending, got {ep.get('workflow_stage')}"
    print(f"[PASS] Scenario C: Episode stage progressed to '{ep['workflow_stage']}'")

    # Scenario D: Care Plan approval with Inpatient pathway recommendation
    plan_payload = {
        "patient": p_id,
        "assessment_id": ast_id,
        "care_pathway": "IP",
        "title": "Comprehensive Inpatient Neuro-Rehabilitation Plan",
        "status": "Active",
        "frequency": "6 days/week, twice daily",
        "total_sessions": 24,
        "duration_weeks": 4,
        "review_date": "2026-12-25",
        "goal": "Achieve independent transfers and community ambulation with stick.",
        "baseline": "BBS 20/56, FIM 54/126, Dependent transfers",
        "target": "BBS > 45/56, FIM > 90/126, Independent transfers",
        "smart_goals": [
            {"id": "G1", "category": "Bed Mobility", "text": "Independent supine to sit by Week 1", "status": "In progress"},
            {"id": "G2", "category": "Transfers", "text": "Independent sit to stand by Week 2", "status": "In progress"}
        ],
        "planned_interventions": ["Neuro-developmental Therapy", "Balance & Gait Training", "Occupational ADL Training"],
        "precautions": "Fall risk precautions, monitor BP pre and post session."
    }
    resp = runner.act("plan", plan_payload, as_user="admin")
    assert resp.status_code == 200, f"Care plan failed: {resp.text}"
    plan_id = resp.json()["id"]
    print(f"[PASS] Scenario D: Care plan approved with IP pathway ID: {plan_id}")

    st = runner.get_state()
    ep = next(x for x in st.get("episodes", []) if x.get("patient") == p_id and x.get("status") == "Active")
    assert ep["workflow_stage"] == "Awaiting Admission", f"Expected Awaiting Admission, got {ep.get('workflow_stage')}"
    assert ep.get("recommended_care_setting") == "IP"
    # Patient remains OP until actual admission
    p = next(x for x in st["patients"] if x["id"] == p_id)
    assert p["current_care_setting"] == "OP", f"Patient must remain OP until admitted, got {p['current_care_setting']}"
    print(f"[PASS] Scenario D: Patient remained OP, Episode stage advanced to '{ep['workflow_stage']}'")

    # Scenario E: Inpatient Admission to a free bed
    st = runner.get_state()
    occupied_bed_ids = {a["bed"] for a in st.get("admissions", []) if a.get("status") == "Active"}
    free_ready_bed = next((b for b in st["beds"] if b["id"] not in occupied_bed_ids and b["status"] == "Ready"), None)
    if not free_ready_bed:
        free_bed = next(b for b in st["beds"] if b["id"] not in occupied_bed_ids)
        resp = runner.act("bedReady", {"bed": free_bed["id"]}, as_user="admin")
        assert resp.status_code == 200
        target_bed_id = free_bed["id"]
    else:
        target_bed_id = free_ready_bed["id"]
    
    admit_payload = {
        "patient": p_id,
        "bed": target_bed_id,
        "start": "2026-11-25",
        "rate": 250000  # 2,500 INR in paise
    }
    resp = runner.act("admit", admit_payload, as_user="admin")
    assert resp.status_code == 200, f"Admission failed: {resp.text}"
    admit_id = resp.json()["id"]
    print(f"[PASS] Scenario E: Patient admitted to bed {target_bed_id} with admission ID: {admit_id}")

    st = runner.get_state()
    p = next(x for x in st["patients"] if x["id"] == p_id)
    assert p["current_care_setting"] == "IP", f"Expected current_care_setting IP, got {p['current_care_setting']}"
    assert p["clinical_stage"] == "Active Rehabilitation", f"Expected Active Rehabilitation, got {p['clinical_stage']}"
    
    ep = next(x for x in st.get("episodes", []) if x.get("patient") == p_id and x.get("status") == "Active")
    assert ep["workflow_stage"] == "Active Rehabilitation"
    assert ep["current_care_setting"] == "IP"
    
    active_adm = next((a for a in st["admissions"] if a.get("bed") == target_bed_id and a.get("status") == "Active"), None)
    assert active_adm is not None, f"Expected active admission for bed {target_bed_id}"
    assert active_adm["patient"] == p_id, f"Expected patient {p_id}, got {active_adm['patient']}"
    assert st["clinicalDashboard"]["beds_occupied"] >= 1
    print(f"[PASS] Scenario E: Bed {target_bed_id} has Active admission, patient care setting is IP, stage is '{p['clinical_stage']}'")

    # Scenario F: Therapy Session Scheduling & Execution with SOAP notes
    # Find a non-overlapping time slot for today
    st = runner.get_state()
    booked_intervals = []
    for a in st["appointments"]:
        if a.get("date") == "2026-11-25" and a.get("status") not in ("Cancelled", "No-show"):
            try:
                ot = int(a["time"][:2]) * 60 + int(a["time"][3:5])
                booked_intervals.append((a.get("therapist"), ot, ot + 45))
            except Exception:
                pass

    chosen_therapist = therapist_user["id"]
    chosen_time = None
    for slot_m in range(9 * 60, 22 * 60, 60):
        conflict = False
        for th, s, e in booked_intervals:
            if th == chosen_therapist and slot_m < e and s < slot_m + 45:
                conflict = True
                break
        if not conflict:
            chosen_time = f"{slot_m // 60:02d}:{slot_m % 60:02d}"
            break
    if not chosen_time:
        chosen_time = "21:00"

    therapy_book_payload = {
        "patient": p_id,
        "plan": plan_id,
        "date": "2026-11-25",
        "time": chosen_time,
        "therapist": chosen_therapist,
        "room": "Therapy 2 (2 Beds)",
        "service_type": "Neuro Rehabilitation Session"
    }
    resp = runner.act("book", therapy_book_payload, as_user="admin")
    assert resp.status_code == 200, f"Therapy booking failed: {resp.text}"
    therapy_appt_id = resp.json()["id"]
    print(f"[PASS] Scenario F: Therapy session booked with ID: {therapy_appt_id}")

    # Mark In session and Complete
    resp = runner.act("status", {"patient": p_id, "appointment": therapy_appt_id, "status": "In session"}, as_user="admin")
    assert resp.status_code == 200, f"Status update failed: {resp.text}"

    soap_payload = {
        "patient": p_id,
        "appointment": therapy_appt_id,
        "subjective": "Patient reported slight left hip fatigue but highly motivated.",
        "objective": "Trunk control exercises, dynamic sitting balance 15 mins, assisted sit-to-stand x 10 reps.",
        "treatment": "Neuro-developmental facilitation for lower limb weight-bearing.",
        "response": "Patient tolerated session well, no adverse hemodynamic changes.",
        "next": "Continue sit-to-stand with reduced assistance, initiate parallel bar standing.",
        "home": "Bed positioning and active assisted ROM exercises for left upper limb.",
        "minutes": 45,
        "fee": 150000  # 1500 INR in paise
    }
    resp = runner.act("complete", soap_payload, as_user="admin")
    assert resp.status_code == 200, f"Session completion failed: {resp.text}"
    print("[PASS] Scenario F: Therapy session completed with full SOAP documentation")

    # Verify session count incremented on plan
    st = runner.get_state()
    plan_rec = next(pl for pl in st["plans"] if pl["id"] == plan_id)
    done_count = plan_rec.get("sessions_done") or plan_rec.get("completed_sessions") or 0
    assert done_count == 1, f"Expected 1 completed session, got {done_count}"
    print(f"[PASS] Scenario F: Care plan sessions incremented to {done_count}/{plan_rec.get('total_sessions')}")

    # Scenario G: Discharge & Follow-up
    # Calculate outstanding balance for patient
    charges = [c for c in st.get("charges", []) if c.get("patient") == p_id]
    payments = [py for py in st.get("payments", []) if py.get("patient") == p_id]
    total_charged = sum(c.get("amount", 0) for c in charges)
    total_paid = sum(py.get("amount", 0) for py in payments)
    balance = total_charged - total_paid

    if balance > 0:
        pay_payload = {
            "patient": p_id,
            "amount": balance,
            "method": "Cash",
            "reference": "DISCH-SETTLE-01"
        }
        resp = runner.act("pay", pay_payload, as_user="admin")
        assert resp.status_code == 200
        print(f"[PASS] Scenario G: Settled outstanding balance of {balance/100:.2f} INR")

    disch_payload = {
        "patient": p_id,
        "admission": admit_id,
        "end": "2026-11-25",
        "summary": "Completed intensive IP rehabilitation with marked improvement in transfers and standing balance.",
        "followup": "OP Follow-up in 2 weeks for functional reassessment.",
        "outcome_measures": {"baseline_bbs": 20, "discharge_bbs": 38, "baseline_fim": 54, "discharge_fim": 82}
    }
    resp = runner.act("discharge", disch_payload, as_user="admin")
    assert resp.status_code == 200, f"Discharge failed: {resp.text}"
    print("[PASS] Scenario G: Clinical discharge executed successfully")

    st = runner.get_state()
    p = next(x for x in st["patients"] if x["id"] == p_id)
    assert p["status"] == "Discharged", f"Expected patient status Discharged, got {p.get('status')}"
    assert p["clinical_stage"] in ("Discharged", "Follow-up Pending"), f"Expected Discharged or Follow-up Pending, got {p['clinical_stage']}"
    
    ep = next(x for x in st.get("episodes", []) if x.get("patient") == p_id)
    assert ep["status"] == "Discharged"
    
    # Bed must be Cleaning
    bed = next(b for b in st["beds"] if b["id"] == target_bed_id)
    assert bed["status"] == "Cleaning", f"Expected Cleaning, got {bed['status']}"
    
    # Check follow-up appointments scheduled
    followups = [a for a in st["appointments"] if a.get("patient") == p_id and ((a.get("appointment_type") or "").lower() in ("follow_up", "followup") or "follow" in (a.get("purpose") or "").lower())]
    assert len(followups) >= 1, f"Expected at least 1 follow up appointment, got {len(followups)}"
    print(f"[PASS] Scenario G: Bed {target_bed_id} set to Cleaning, Episode discharged, {len(followups)} follow-up appointments scheduled")

    # Reset bed to ready
    resp = runner.act("bedReady", {"bed": target_bed_id}, as_user="admin")
    assert resp.status_code == 200

    # Scenario H: Security & Business Rule Validation
    # 1. Unapproved care plan cannot be used for admission
    unapproved_p_phone = f"97{uuid.uuid4().int % 100000000:08d}"
    resp = runner.act("patient", {**reg_payload, "name": "Illegal Admit Test", "phone": unapproved_p_phone}, as_user="admin")
    illegal_p_id = resp.json()["id"]
    # Try admitting without doctor approved IP plan
    resp = runner.act("admit", {"patient": illegal_p_id, "bed": "B-01", "start": "2026-11-25"}, as_user="admin")
    assert resp.status_code != 200 or "error" in resp.json(), "Admission without approved IP care plan should be rejected!"
    print("[PASS] Scenario H: Admission without approved IP care plan correctly rejected")

    print("\n=== ALL E2E CLINICAL WORKFLOW SCENARIOS PASSED WITH ZERO ERRORS ===")

if __name__ == "__main__":
    run_tests()
