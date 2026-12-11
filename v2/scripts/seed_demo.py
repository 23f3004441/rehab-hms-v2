#!/usr/bin/env python
"""Demo data generator: fills an empty database by calling the real app endpoints in process.

Usage (from v2/):  python scripts/seed_demo.py --size small
The default database is v2/hospai_v2_demo.db. The real database v2/hospai_v2.db is never touched.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent))
from seed_demo.core import ADMIN_PASSWORD, ADMIN_USER, BACKEND_DIR, IST, V2_DIR, Clock, Ctx, SeedError  # noqa: E402

DEMO_DB = V2_DIR / "hospai_v2_demo.db"
REAL_DB = V2_DIR / "hospai_v2.db"
README = V2_DIR / "docs" / "DEMO_DATA_README.md"
MARK_A, MARK_B = "<!-- DEMO-LOGINS-START -->", "<!-- DEMO-LOGINS-END -->"


def prepare_database(db_path: Path) -> str:
    """Create the schema with Alembic and run the bootstrap plus the demo admin on an empty file."""
    from alembic import command
    from alembic.config import Config
    from sqlalchemy.orm import Session

    import app.models  # noqa: F401
    from app.db.session import create_db_engine
    from bootstrap import run_bootstrap
    from create_admin import create_admin_user

    url = f"sqlite:///{db_path.as_posix()}"
    os.environ["DATABASE_URL"] = url
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    engine = create_db_engine(url)
    try:
        with Session(bind=engine) as sess, sess.begin():
            run_bootstrap(sess)
            create_admin_user(sess, username=ADMIN_USER, password=ADMIN_PASSWORD, full_name="Demo Administrator")
    finally:
        engine.dispose()
    return url


def patient_count(db_path: Path) -> int:
    import sqlite3

    if not db_path.exists():
        return 0
    con = sqlite3.connect(db_path)
    try:
        return con.execute("SELECT COUNT(*) FROM patient").fetchone()[0]
    except sqlite3.Error:
        return 0
    finally:
        con.close()


def write_logins(ctx: Ctx, path: Path) -> None:
    rows = [(role, u, p) for role, (u, p) in ctx.logins.items() if role not in ("frontdesk",)]
    lines = [MARK_A, "", "| Role | Username | Password |", "|---|---|---|"]
    names = {"admin": "Admin", "finance": "Finance Manager", "frontdesk1": "Front desk", "frontdesk2": "Front desk"}
    for role, user, pw in rows:
        label = names.get(role, role.rstrip("0123456789").capitalize())
        lines.append(f"| {label} | {user} | {pw} |")
    lines += ["", MARK_B]
    block = "\n".join(lines)
    if path.exists():
        text = path.read_text(encoding="utf-8")
        if MARK_A in text and MARK_B in text:
            head, rest = text.split(MARK_A, 1)
            _, tail = rest.split(MARK_B, 1)
            path.write_text(head + block + tail, encoding="utf-8")


def save_state(ctx: Ctx, path: Path) -> None:
    keep = {"logins": ctx.logins, "staff": ctx.staff, "services": ctx.services, "packages": ctx.packages, "corporates": ctx.corporates}
    path.write_text(json.dumps(keep), encoding="utf-8")


def load_state(ctx: Ctx, path: Path, db_path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    ctx.logins = {k: tuple(v) for k, v in data["logins"].items()}
    ctx.staff, ctx.services, ctx.packages, ctx.corporates = data["staff"], data["services"], data["packages"], data["corporates"]
    ctx.clients["admin"] = TestClient(ctx.app)
    ctx.login_all(("admin",))
    ctx.stats["patients_made"] = patient_count(db_path)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Fill a database with demo data through the real endpoints.")
    ap.add_argument("--size", choices=["small", "medium", "large"], default="small")
    ap.add_argument("--seed", type=int, default=20260101)
    ap.add_argument("--db", default=str(DEMO_DB))
    ap.add_argument("--append", action="store_true", help="add to a database that already has patients")
    ap.add_argument("--no-readme", action="store_true", help="do not rewrite the logins block in the README")
    args = ap.parse_args(argv)
    db_path = Path(args.db).resolve()
    if db_path == REAL_DB.resolve():
        print("Refusing to seed v2/hospai_v2.db. Pick another file with --db.")
        return 2
    if patient_count(db_path) > 0 and not args.append:
        print(f"{db_path} already has patients. Delete it and run again, or pass --append.")
        return 2
    state_file = Path(str(db_path) + ".state.json")
    if args.append and not (db_path.exists() and state_file.exists()):
        print("--append needs an existing demo database created by this script (with its .state.json file).")
        return 2
    started = time.time()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists() and not args.append:
        db_path.unlink()
    # Demo accounts use a cheap password hash so that daily sign-ins during history building stay fast.
    from argon2 import PasswordHasher

    import app.core.security as security

    security._PH = PasswordHasher(time_cost=1, memory_cost=64, parallelism=1)
    url = f"sqlite:///{db_path.as_posix()}" if args.append else prepare_database(db_path)
    os.environ["DATABASE_URL"] = url
    from app.main import create_app
    from seed_demo import audit, db2b_flow, setup, sim

    app = create_app(url)
    ctx = None
    with TestClient(app) as anon:
        clock = Clock()
        ctx = Ctx(app=app, engine=app.state.engine, rng=random.Random(args.seed + (patient_count(db_path) if args.append else 0)), clock=clock, today=datetime.now(IST).date(), anon=anon)
        history = sim.SIZES[args.size]["weeks"] * 7 + (0 if args.size == "small" else 90)
        try:
            if args.append:
                load_state(ctx, state_file, db_path)
            else:
                setup.create_people(ctx, history)
                setup.create_catalogue(ctx)
                setup.create_corporates(ctx)
                db2b_flow.create_reference(ctx)
                save_state(ctx, state_file)
            sim.run(ctx, args.size)
        except SeedError as exc:
            print(f"FAILED while seeding: {exc}")
            clock.set_real()
            return 1
        clock.set_real()
        results, counts = audit.run_audit(app.state.engine)
    seconds = time.time() - started
    print("\nAUDIT")
    failed = 0
    for label, ok, detail in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {label}" + ("" if ok else f"  ({detail})"))
        failed += 0 if ok else 1
    print("\nCOUNTS")
    for k, v in counts.items():
        print(f"  {k}: {v}")
    print("\nACTIVITY")
    for k, v in sorted(ctx.stats.items()):
        print(f"  {k}: {v}")
    print("\nDEMO LOGINS (demo only)")
    for role, (u, p) in ctx.logins.items():
        if role != "frontdesk":
            print(f"  {u} / {p}")
    if not args.no_readme:
        write_logins(ctx, README)
    print(f"\nDatabase: {db_path}\nFinished in {seconds:.1f} seconds")
    print(f"Start the app on it:  set DATABASE_URL=sqlite:///{db_path.as_posix()}&& cd backend&& python -m uvicorn app.main:create_app --factory --port 8010")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
