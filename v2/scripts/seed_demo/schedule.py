"""Calendar: booking, check-in, completion, cancel, no-show, reschedule. Session visits are the only ORM insert."""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.orm import Session

from .core import IST, Ctx, call, try_call

SLOTS = [f"{h:02d}:{m:02d}" for h in range(9, 16) for m in (0, 30)]
REASONS = ["Patient asked for another day", "Patient is unwell today", "Family emergency at home", "Transport problem on the day"]


def book(ctx: Ctx, client, patient: dict, kind: str, day, staff_pool: str = "doctor", tries: int = 14) -> dict | None:
    """Try random slots until the real booking rules accept one."""
    rng = ctx.rng
    for _ in range(tries):
        d = day + timedelta(days=rng.randint(0, 3) if _ > 3 else 0)
        if d.weekday() == 6:
            d += timedelta(days=1)
        staff = rng.choice(ctx.staff[staff_pool])
        ok, data = try_call(client, "POST", "/api/appointments", {"patient_id": patient["id"], "kind": kind, "staff_id": staff["id"], "date": d.isoformat(), "start_time": rng.choice(SLOTS)})
        if ok:
            appt = {"id": data["id"], "patient": patient, "kind": kind, "date": d, "time": data.get("local_start_time", "10:00"), "staff_id": staff["id"], "status": "booked"}
            ctx.pending.append(appt)
            ctx.bump(f"booked_{kind}")
            return appt
    return None


def add_session_visit(ctx: Ctx, patient: dict, day, hour: int = 11) -> dict:
    """Therapy sessions have no booking endpoint yet (care plan module), so the visit row is inserted like the tests do."""
    from app.db.codes import CODE_PREFIXES, next_code
    from app.models.clinical import Appointment

    from sqlalchemy.exc import IntegrityError

    appt = None
    for attempt in range(40):
        therapist = ctx.rng.choice(ctx.staff["therapist"])
        h = hour + attempt // 8
        minute = ctx.rng.choice([0, 15, 30, 45])
        start = datetime.combine(day, time(min(h, 16), minute), tzinfo=IST).astimezone(timezone.utc)
        try:
            with Session(ctx.engine) as s:
                branch_id = s.scalar(text("SELECT id FROM branch LIMIT 1"))
                row = Appointment(code=next_code(s, CODE_PREFIXES["appointment"]), branch_id=branch_id, patient_id=patient["id"], kind="session", staff_id=therapist["id"],
                                  starts_at=start, ends_at=start + timedelta(minutes=45), location="opd", status="booked")
                s.add(row)
                s.commit()
                appt = {"id": row.id, "patient": patient, "kind": "session", "date": day, "time": f"{min(h, 16):02d}:{minute:02d}", "staff_id": therapist["id"], "status": "booked"}
            break
        except IntegrityError:
            continue
    if appt is None:
        return {}
    ctx.pending.append(appt)
    ctx.bump("booked_session")
    return appt


def _start_utc(appt) -> datetime:
    h, m = (int(x) for x in appt["time"].split(":"))
    return datetime.combine(appt["date"], time(h, m), tzinfo=IST).astimezone(timezone.utc)


def run_day(ctx: Ctx, client, day, is_today: bool) -> list[dict]:
    """Settle the appointments of one day. Returns the visits completed (for billing)."""
    rng = ctx.rng
    now = ctx.clock.now
    done = []
    todays = [a for a in ctx.pending if a["date"] == day and a["status"] == "booked"]
    for a in todays:
        started = _start_utc(a) <= now
        if is_today and not started:
            continue
        roll = rng.random()
        url = f"/api/appointments/{a['id']}"
        if roll < 0.70 or (is_today and roll < 0.85):
            ok, data = try_call(client, "POST", f"{url}/check-in", {})
            if not ok and data.get("error", {}).get("code") == "EPISODE_CHOICE_REQUIRED":
                ok, data = try_call(client, "POST", f"{url}/check-in", {"episode_choice": data["error"]["options"][0]["choice"]})
            if not ok:
                continue
            a["status"] = "arrived"
            ctx.bump("checked_in")
            if is_today and roll >= 0.70:
                continue  # still with the clinician today
            ok, _ = try_call(client, "POST", f"{url}/complete")
            if ok:
                a["status"] = "completed"
                a["patient"]["first_visit_done"] = True
                ctx.bump("completed")
                done.append(a)
        elif roll < 0.78:
            ok, _ = try_call(client, "POST", f"{url}/no-show", {"reason": "Patient did not arrive and could not be reached"})
            a["status"] = "no_show" if ok else a["status"]
            ctx.bump("no_show", ok)
        elif roll < 0.90:
            ok, _ = try_call(client, "POST", f"{url}/cancel", {"reason": rng.choice(REASONS)})
            a["status"] = "cancelled" if ok else a["status"]
            ctx.bump("cancelled", ok)
        elif a["kind"] != "session":
            new_day = day + timedelta(days=rng.randint(1, 4))
            if new_day.weekday() == 6:
                new_day += timedelta(days=1)
            ok, _ = try_call(client, "POST", f"{url}/reschedule", {"date": new_day.isoformat(), "start_time": rng.choice(SLOTS), "reason": rng.choice(REASONS)})
            if ok:
                a["status"] = "rescheduled"
                ctx.bump("rescheduled")
                ctx.pending.append({**a, "date": new_day, "status": "booked"})
    return done
