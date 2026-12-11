"""Demo set-up through real endpoints: staff and logins, working hours, service prices, packages, corporate accounts."""
from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient

from .core import ADMIN_PASSWORD, ADMIN_USER, HEADERS, Ctx, call

FIRST = ["Aarav", "Ananya", "Vihaan", "Diya", "Arjun", "Meera", "Kabir", "Isha", "Rohan", "Kavya", "Dev", "Nisha", "Sanjay", "Lata", "Imran", "Farah", "Joseph", "Mary", "Harpreet", "Gurpreet", "Suresh", "Divya", "Manoj", "Pooja", "Ravi", "Sneha", "Ajay", "Rekha"]
LAST = ["Sharma", "Iyer", "Nair", "Reddy", "Patel", "Khan", "Das", "Menon", "Gupta", "Singh", "Joshi", "Pillai", "Verma", "Bose", "Kulkarni", "Shetty", "Mehta", "Rao", "Thomas", "Fernandes"]


def person_name(rng) -> str:
    return f"{rng.choice(FIRST)} {rng.choice(LAST)}"


def _make_staff(ctx: Ctx, admin: TestClient, roles: dict, name: str, username: str, role: str, password: str) -> dict:
    out = call(admin, "POST", "/api/staff", {"full_name": name, "username": username, "role_ids": [roles[role]]})
    temp = out["temporary_password"]
    sub = TestClient(ctx.app)
    call(sub, "POST", "/api/auth/login", {"username": username, "password": temp})
    call(sub, "POST", "/api/auth/change-password", {"current_password": temp, "new_password": password})
    return out["staff"]


def create_people(ctx: Ctx, history_days: int) -> None:
    admin = TestClient(ctx.app)
    call(admin, "POST", "/api/auth/login", {"username": ADMIN_USER, "password": ADMIN_PASSWORD})
    ctx.clients["admin"] = admin
    ctx.logins["admin"] = (ADMIN_USER, ADMIN_PASSWORD)
    roles = {r["name"]: r["id"] for r in call(admin, "GET", "/api/roles")}
    valid_from = (ctx.today - timedelta(days=history_days + 120)).isoformat()
    hours = [{"weekday": d, "start_time": "09:00", "end_time": "17:00", "valid_from": valid_from} for d in range(6)]

    def pw(tag: str) -> str:
        return f"Demo{tag}{ctx.rng.randint(1000, 9999)}!"

    plan = [
        ("finance", "Finance Manager", 1, "Finance Manager"),
        ("frontdesk", "Reception", 2, "Front desk"),
        ("doctor", "Doctor", 3, "Doctor"),
        ("therapist", "Therapist", 4, "Therapist"),
    ]
    for group, role, count, label in plan:
        ctx.staff[group] = []
        for i in range(1, count + 1):
            name = ("Dr. " if group == "doctor" else "") + person_name(ctx.rng)
            username = f"{group}{i}" if count > 1 else group
            password = pw(group[:3].capitalize())
            staff = _make_staff(ctx, admin, roles, name, username, role, password)
            ctx.staff[group].append(staff)
            ctx.logins[f"{group}{i}" if count > 1 else group] = (username, password)
            if group in ("doctor", "therapist"):
                call(admin, "PUT", f"/api/staff/{staff['id']}/working-hours", {"rows": hours})
    ctx.logins["frontdesk"] = ctx.logins["frontdesk1"]
    ctx.clients["frontdesk"] = TestClient(ctx.app)
    call(admin, "PUT", "/api/settings/discount_approval_threshold_percent", {"value": 10})


def create_catalogue(ctx: Ctx) -> None:
    admin = ctx.client("admin")
    spec = [
        ("consult", "Physiotherapy consultation", "consultation", "per_visit", "800", {"category_value": "Consultation"}),
        ("followup", "Follow-up consultation", "follow_up", "per_visit", "500", {"category_value": "Consultation"}),
        ("session", "Therapy session", "session", "per_session", "700", {"category_value": "Physiotherapy", "session_minutes": 45}),
        ("home", "Home visit travel charge", "home_visit_travel", "flat", "400", {"category_value": "Physiotherapy"}),
        ("registration", "Registration fee", "registration", "one_time", "200", {"category_value": "Consultation"}),
    ]
    for key, name, kind, pricing, price, extra in spec:
        ctx.services[key] = call(admin, "POST", "/api/billing/services", {"name": name, "kind": kind, "pricing": pricing, "price_rupees": price, **extra})
    sid = ctx.services["session"]["id"]
    for name, count, days, price in (("Rehab starter 3", 3, 45, "1800"), ("Rehab 5", 5, 60, "3000"), ("Rehab 10", 10, 120, "5500")):
        ctx.packages.append(call(admin, "POST", "/api/packages", {"name": name, "kind": "fixed_sessions", "price_rupees": price, "service_ids": [sid], "sessions_count": count, "valid_days": days}))


def create_corporates(ctx: Ctx) -> None:
    admin = ctx.client("admin")
    for name, credit, discount in (("Zenith Demo Works Ltd", 30, 0.85), ("Orchid Sample Textiles Pvt Ltd", 15, 0.9)):
        acct = call(admin, "POST", "/api/corporate/accounts", {"name": name, "credit_period_days": credit, "contact_person": "Demo Contact"})
        for key, base in (("consult", 800), ("session", 700)):
            call(admin, "POST", f"/api/corporate/accounts/{acct['id']}/rates", {"service_item_id": ctx.services[key]["id"], "price_rupees": str(int(base * discount)), "effective_from": (ctx.today - timedelta(days=400)).isoformat()})
        ctx.corporates.append(acct)


def link_corporate(ctx: Ctx, account_id: int, patient_id: int) -> None:
    res = ctx.client("admin").put(f"/api/corporate/accounts/{account_id}/patients/{patient_id}", headers=HEADERS)
    if res.status_code != 200:
        raise RuntimeError(f"link corporate: {res.status_code} {res.text[:200]}")
