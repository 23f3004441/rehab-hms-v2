"""The day-by-day simulation: the clock moves through history and each day the front desk, doctors and billing act."""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from . import billing_flow as bf
from . import finance_flow as ff
from . import patients as pt
from . import schedule as sch
from .core import IST, Ctx, call, try_call
from .setup import link_corporate

SIZES = {"small": {"patients": 25, "weeks": 2}, "medium": {"patients": 80, "weeks": 6}, "large": {"patients": 250, "weeks": 12}}
DAILY = ("frontdesk1", "frontdesk2", "finance", "admin")


def _open_morning(ctx: Ctx, day, is_today: bool) -> None:
    real = datetime.now(timezone.utc)
    if is_today:
        morning = datetime(day.year, day.month, day.day, 8, 30, tzinfo=IST).astimezone(timezone.utc)
        if real < morning:
            ctx.clock.set_real()
            return
    ctx.clock.set_local(day, 8, 30)


def _desk(ctx: Ctx, n: int):
    return ctx.client("frontdesk1" if n % 2 == 0 else "frontdesk2")


def _event(ctx: Ctx, event: str, desk, fin, day, start) -> None:
    rng = ctx.rng
    admin = ctx.client("admin")
    if event == "advance":
        for p in rng.sample(ctx.patients, k=min(2, len(ctx.patients))):
            bf.advance_deposit(ctx, desk, p, rng.choice([100000, 150000, 200000]))
    elif event == "refund":
        for rec, plan in zip(ctx.advances, ("processed", "approved", "pending", "pending")):
            bf.refund_advance(ctx, desk, admin, rec, plan)
    elif event == "waive":
        bf.waive_some(ctx, fin, day, 2)
    elif event == "followup":
        bf.followups(ctx, fin, day, 4)
    elif event == "consolidate_a" and ctx.corporates:
        bf.consolidate(ctx, admin, ctx.corporates[0]["id"], start, day, pay_part=True)


def run(ctx: Ctx, size: str) -> None:
    cfg = SIZES[size]
    rng = ctx.rng
    ctx.options = call(ctx.client("admin"), "GET", "/api/patients/options")
    ff.setup_categories(ctx)
    diff_done = False
    main_days = cfg["weeks"] * 7
    light_days = 0 if size == "small" else 90 - main_days
    start = ctx.today - timedelta(days=main_days + light_days)
    light_patients = max(0, light_days // 2)
    work_days = max(1, sum(1 for i in range(main_days + 1) if (ctx.today - timedelta(days=main_days - i)).weekday() != 6))
    per_day = max(0.5, (cfg["patients"] - light_patients) / work_days)
    total_days = main_days + light_days
    owed = 0.0
    package_plan = max(3, cfg["patients"] // 7)
    sold = 0
    marks = [(int(total_days * f), name) for f, name in ((0.35, "advance"), (0.55, "advance"), (0.65, "refund"), (0.78, "waive"), (0.85, "followup"), (0.80, "consolidate_a"), (0.92, "waive"))]
    fired: set = set()
    for i in range(total_days + 1):
        day = start + timedelta(days=i)
        is_today = day == ctx.today
        light = i < light_days
        if day.weekday() == 6 and not is_today:
            continue
        _open_morning(ctx, day, is_today)
        ctx.login_all(DAILY)
        desk, fin = _desk(ctx, i), ctx.client("finance")
        # 1. new patients
        owed += per_day if not light else 0.0
        todo = 1 if (light and i % 2 == 0) else (int(owed) if not light else 0)
        owed -= int(owed) if not light else 0
        for _ in range(todo):
            p = pt.register_patient(ctx, day, desk, minor=rng.random() < 0.06)
            if not p:
                continue
            pt.registration_fee_outcome(ctx, p, desk)
            if ctx.corporates and rng.random() < 0.30:
                acct = rng.choice(ctx.corporates)
                link_corporate(ctx, acct["id"], p["id"])
                p["corporate_id"] = acct["id"]
            sch.book(ctx, desk, p, "assessment", day, tries=4 if light else 14)
        # 2. returning patients and package sessions
        if not light:
            ready = [p for p in ctx.patients if p["first_visit_done"] and not any(a["patient"] is p and a["status"] == "booked" and a["date"] >= day for a in ctx.pending)]
            rng.shuffle(ready)
            for p in ready[: max(1, math.ceil(len(ready) * 0.14))]:
                sch.book(ctx, desk, p, "reconsultation", day + timedelta(days=1), tries=10)
            if sold < package_plan and ready and i > light_days + 3 and rng.random() < 0.5:
                buyer = next((p for p in ready if p["package"] is None and not p["corporate_id"]), None)
                if buyer:
                    starter = sold == 0
                    pkg = ctx.packages[0] if starter else rng.choice(ctx.packages)
                    mode = "full" if starter else rng.choice(["full", "full", "part", "none"])
                    sale = bf.sell_package(ctx, desk, buyer, pkg, day, mode)
                    if sale:
                        sold += 1
                        n_sessions = 2 if starter else rng.randint(1, max(1, pkg["sessions_count"] - 1))
                        gap = 1
                        for k in range(n_sessions):
                            gap += rng.randint(1, 3)
                            d = day + timedelta(days=gap)
                            d += timedelta(days=1) if d.weekday() == 6 else timedelta(0)
                            sch.add_session_visit(ctx, buyer, d, hour=rng.choice([10, 11, 14, 15]))
        # 3. the working part of the day
        if is_today:
            ctx.clock.set_real()
        else:
            ctx.clock.set_local(day, 18, 0)
        ctx.login_all(DAILY)
        desk, fin = _desk(ctx, i), ctx.client("finance")
        for appt in sch.run_day(ctx, desk, day, is_today):
            bf.bill_visit(ctx, desk, appt, day, old=light)
        bf.settle_due(ctx, desk, day)
        for idx, event in [m for m in marks if m[0] <= i and m not in fired]:
            fired.add((idx, event))
            _event(ctx, event, desk, fin, day, start)
        ff.expense_day(ctx, fin, day, light)
        ff.pay_due_expenses(ctx, fin, day)
        if not light and not is_today and day < ctx.today - timedelta(days=1) and i % 2 == 0:
            want_diff = (not diff_done) and i >= int(total_days * 0.6)
            if ff.close_day_end(ctx, fin, day, small_difference=want_diff) and want_diff and ctx.stats.get("days_closed_with_difference", 0) > 0:
                diff_done = True
    # final touches on the last day (the clock is real now)
    ctx.clock.set_real()
    ctx.login_all(DAILY)
    fin, desk = ctx.client("finance"), ctx.client("frontdesk1")
    bf.followups(ctx, fin, ctx.today, 3, due_today=3)
    for k, acct in enumerate(ctx.corporates):
        bf.consolidate(ctx, ctx.client("admin"), acct["id"], start, ctx.today, pay_part=False)
    ready = [p for p in ctx.patients if p["first_visit_done"]]
    rng.shuffle(ready)
    for p in ready[:6]:
        sch.book(ctx, desk, p, "reconsultation", ctx.today + timedelta(days=1), tries=10)
