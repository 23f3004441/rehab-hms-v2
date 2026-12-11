"""DB-2B demo data: reference catalogues, equipment, HR fields and patient extras, all through the real endpoints."""
from __future__ import annotations

from datetime import timedelta

from .core import Ctx, call

BLOOD = ["A+", "B+", "O+", "O+", "AB+", "A-", "O-", "B-", "unknown"]
MARITAL = ["single", "married", "married", "married", "divorced", "widowed"]
CONDITIONS = ["Type 2 diabetes", "High blood pressure", "Asthma", "Thyroid disorder", "Old knee surgery", "Osteoporosis"]
DOCTORS = ["Dr. Demo Rao", "Dr. Sample Iyer", "Dr. Test Menon", "Dr. Model Shetty"]
CENTRES = ["City Ortho Sample Clinic", "Demo General Hospital", "Test Sports Clinic"]


def patient_extras(ctx: Ctx, seq: int) -> dict:
    """Optional fields for a registration body. About half of the patients carry each optional field."""
    rng = ctx.rng
    extras: dict = {"priority": rng.choices(["normal", "high", "urgent"], weights=[88, 9, 3])[0]}
    if rng.random() < 0.8:
        extras["blood_group"] = rng.choice(BLOOD)
    if rng.random() < 0.7:
        extras["marital_status"] = rng.choice(MARITAL)
    if rng.random() < 0.45:
        extras["email"] = f"demo.patient{seq}@example.test"
    if rng.random() < 0.35:
        extras["known_conditions"] = ", ".join(rng.sample(CONDITIONS, rng.randint(1, 2)))
    if rng.random() < 0.3:
        extras["referring_doctor"] = rng.choice(DOCTORS)
        extras["referral_centre"] = rng.choice(CENTRES)
    return extras


def create_reference(ctx: Ctx) -> None:
    admin = ctx.client("admin")
    today = ctx.today
    for name, contact, phone in (
        ("Demo Metro Diagnostics", "Anil Kumar", "9845012345"),
        ("Sample City Scan Centre", "Priya Shah", "9845012346"),
        ("Test Pathology Partners", "Rahul Verma", "9845012347"),
    ):
        call(admin, "POST", "/api/catalogues/diagnostic-centres", {"name": name, "contact_person": contact, "phone": phone, "email": "lab@example.test", "address": "12 Sample Road"})
    ex = {}
    for name, region, sets, reps in (
        ("Heel slides", "Knee", 3, 10), ("Quad sets", "Knee", 3, 15), ("Straight leg raise", "Knee", 3, 12),
        ("Pendulum swings", "Shoulder", 2, 20), ("Wall slides", "Shoulder", 3, 10), ("Cervical retraction", "Neck", 3, 10),
        ("Pelvic tilt", "Lower back", 3, 12), ("Bridging", "Lower back", 3, 10), ("Calf raises", "Ankle", 3, 15), ("Ankle alphabet", "Ankle", 2, 1),
    ):
        ex[name] = call(admin, "POST", "/api/catalogues/exercises", {"name": name, "body_region": region, "default_sets": sets, "default_reps": reps})
    call(admin, "POST", "/api/catalogues/therapy-templates", {
        "name": "Post knee replacement week 2", "body_region": "Knee", "modalities": "Ice, TENS",
        "note_text": "Pain settling, swelling reducing. Range of motion improving. Continue the home programme.",
        "exercises": [{"exercise_id": ex[n]["id"], "sets": ex[n]["default_sets"], "reps": ex[n]["default_reps"]} for n in ("Heel slides", "Quad sets", "Straight leg raise")],
    })
    call(admin, "POST", "/api/catalogues/therapy-templates", {
        "name": "Frozen shoulder early phase", "body_region": "Shoulder", "modalities": "Heat, Ultrasound",
        "note_text": "Stiffness and night pain persist. Gentle mobility work given. Avoid forced stretching.",
        "exercises": [{"exercise_id": ex[n]["id"]} for n in ("Pendulum swings", "Wall slides")],
    })
    call(admin, "POST", "/api/catalogues/therapy-templates", {
        "name": "Mechanical low back pain", "body_region": "Lower back",
        "note_text": "Pain with flexion. Core activation started. Posture advice repeated.",
        "exercises": [{"exercise_id": ex[n]["id"], "sets": 3, "reps": 10} for n in ("Pelvic tilt", "Bridging")],
    })
    for name, serial, last, nxt in (
        ("Ultrasound therapy unit", "US-1001", -170, -4), ("TENS machine", "TN-2040", -60, 9), ("Shockwave unit", "SW-3310", -30, 150),
        ("Treadmill", "TM-5521", -120, 60), ("Laser therapy unit", "LS-7710", -200, 12),
    ):
        call(admin, "POST", "/api/catalogues/inventory-items", {
            "name": name, "kind": "equipment", "unit": "nos", "serial_number": serial,
            "last_service_date": (today + timedelta(days=last)).isoformat(), "next_service_due": (today + timedelta(days=nxt)).isoformat(),
        })
    for name, group, price, sample, fasting, tat in (
        ("Fasting blood sugar", "Biochemistry", "120", "blood", True, 6), ("Vitamin D", "Biochemistry", "900", "serum", False, 48),
        ("Uric acid", "Biochemistry", "180", "serum", False, 12), ("Urine routine", "Clinical pathology", "100", "urine", False, 4),
    ):
        call(admin, "POST", "/api/catalogues/lab-tests", {"name": name, "group_name": group, "price_rupees": price, "sample_type": sample, "fasting_required": fasting, "turnaround_hours": tat})
    depts = call(admin, "GET", "/api/catalogues/db2b-options")["departments"]
    dept_id = int(depts[0]["value"]) if depts else None
    kinds = {"doctor": "consultant", "therapist": "full_time", "frontdesk": "full_time", "finance": "full_time"}
    off = {"doctor": ["sun"], "therapist": ["sun"], "frontdesk": ["sun"], "finance": ["sat", "sun"]}
    for group, people in ctx.staff.items():
        for person in people:
            call(admin, "PATCH", f"/api/staff/{person['id']}", {"department_id": dept_id, "employment_type": kinds.get(group, "full_time"), "weekly_off": off.get(group, ["sun"])})
            if group in ("therapist", "frontdesk"):
                call(admin, "PUT", f"/api/staff/{person['id']}/pay-components", {"components": [
                    {"kind": "allowance", "name": "Travel allowance", "amount_rupees": "1500"},
                    {"kind": "deduction", "name": "Provident fund", "amount_rupees": "1800"},
                ]})
    ctx.bump("db2b_reference_sets")
