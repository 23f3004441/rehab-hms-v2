"""Patients: realistic fake registrations and registration fee outcomes, all through the real endpoints."""
from __future__ import annotations

from datetime import timedelta

from .core import ADMIN_PASSWORD, ADMIN_USER, Ctx, call, try_call
from . import db2b_flow
from .setup import person_name

_D = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5], [2, 3, 4, 0, 1, 7, 8, 9, 5, 6], [3, 4, 0, 1, 2, 8, 9, 5, 6, 7], [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
      [5, 9, 8, 7, 6, 0, 4, 3, 2, 1], [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3], [8, 7, 6, 5, 9, 3, 2, 1, 0, 4], [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]]
_P = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4], [5, 8, 0, 3, 7, 9, 6, 1, 4, 2], [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
      [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1], [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8]]
_INV = [0, 4, 3, 2, 1, 5, 6, 7, 8, 9]
CITIES = [("Bengaluru", "Karnataka", "5600"), ("Mysuru", "Karnataka", "5700"), ("Chennai", "Tamil Nadu", "6000"), ("Pune", "Maharashtra", "4110"), ("Kochi", "Kerala", "6820")]
STREETS = ["Sample Road", "Demo Layout", "Test Colony", "Model Street", "Example Nagar"]


def aadhaar(rng) -> str:
    base = str(rng.randint(2, 9)) + "".join(str(rng.randint(0, 9)) for _ in range(10))
    c = 0
    for i, ch in enumerate(reversed(base)):
        c = _D[c][_P[(i + 1) % 8][int(ch)]]
    full = base + str(_INV[c])
    return f"{full[:4]} {full[4:8]} {full[8:]}"


def _method(ctx: Ctx) -> tuple[str, str | None]:
    m = ctx.rng.choice(["Cash", "Cash", "UPI", "UPI", "Card"])
    return m, (None if m == "Cash" else f"DEMO{ctx.rng.randint(100000, 999999)}")


def register_patient(ctx: Ctx, day, client, minor: bool = False) -> dict:
    rng = ctx.rng
    city, state, pin = rng.choice(CITIES)
    age = rng.randint(5, 16) if minor else rng.choice([rng.randint(19, 45), rng.randint(40, 78), rng.randint(25, 60)])
    dob = day - timedelta(days=age * 365 + rng.randint(5, 300))
    seq = ctx.stats.get("patients_made", 0) + 1
    body = {
        "full_name": person_name(rng), "date_of_birth": dob.isoformat(), "sex": rng.choice(["male", "female"]),
        "phone": f"9000{seq // 1000:03d}{seq % 1000:03d}"[:10], "address_line": f"{rng.randint(1, 98)} {rng.choice(STREETS)}",
        "city": city, "state": state, "pincode": f"{pin}{rng.randint(10, 99)}",
        "referral_source_value": rng.choice(ctx.options["referral_sources"])["value"] if ctx.options["referral_sources"] else None,
    }
    body.update(db2b_flow.patient_extras(ctx, seq))
    if minor:
        body["no_id_basis"] = None
        body["id_type_value"], body["id_number"] = "Aadhaar", aadhaar(rng)
        body["guardians"] = [{"name": person_name(rng), "phone": f"9100{seq // 1000:03d}{seq % 1000:03d}"[:10], "relationship_value": ctx.options["guardian_relationships"][0]["value"], "is_primary": True}]
    else:
        body["id_type_value"], body["id_number"] = "Aadhaar", aadhaar(rng)
    ok, data = try_call(client, "POST", "/api/patients", body)
    if not ok:
        ok, data = try_call(client, "POST", "/api/patients", {**body, "confirm_not_duplicate": True})
    if not ok:
        return {}
    ctx.bump("patients_made")
    patient = {"id": data["id"], "code": data["code"], "name": data["full_name"], "corporate_id": None, "package": None, "first_visit_done": False, "invoices": []}
    ctx.patients.append(patient)
    return patient


def registration_fee_outcome(ctx: Ctx, patient: dict, client) -> str:
    """Collected now, billed to account, waived (with approver) or left unresolved, spread by the random source."""
    roll = ctx.rng.random()
    url = f"/api/billing/patients/{patient['id']}/registration-fee"
    if roll < 0.45:
        method, ref = _method(ctx)
        call(client, "POST", url, {"action": "collect", "payment": {"method_value": method, "reference": ref}})
        ctx.bump("fee_collected")
        return "collected"
    if roll < 0.70:
        call(client, "POST", url, {"action": "bill"})
        ctx.bump("fee_billed")
        return "billed"
    if roll < 0.85:
        approver = {"username": ADMIN_USER, "password": ADMIN_PASSWORD}
        call(client, "POST", url, {"action": "waive", "waiver": {"reason_value": "Staff concession", "note": "Demo waiver", "approver": approver}})
        ctx.bump("fee_waived")
        return "waived"
    ctx.bump("fee_unresolved")
    return "unresolved"
