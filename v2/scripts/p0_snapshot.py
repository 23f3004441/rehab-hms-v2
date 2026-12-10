"""Capture and diff P-0 verification snapshots (routes, validation rules, settings, permissions, error codes, screens)."""
from __future__ import annotations

import argparse
import ast
import inspect
import json
import os
import re
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

V2_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = V2_DIR / "backend"
SCRIPTS_DIR = V2_DIR / "scripts"
SNAPSHOT_DIR = V2_DIR / "docs" / "p0_snapshots"

for _p in (str(BACKEND_DIR), str(SCRIPTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _extract_route_permission(route: APIRoute) -> str:
    """Inspect FastAPI route dependencies to derive the canonical permission string."""
    perms: list[str] = []
    for dep in route.dependant.dependencies:
        call = dep.call
        if call is None:
            continue
        name = getattr(call, "__name__", "")
        qual = getattr(call, "__qualname__", "")
        if "require_permission" in qual:
            cv = inspect.getclosurevars(call)
            key = cv.nonlocals.get("key")
            min_level = cv.nonlocals.get("min_level", "view")
            perms.append(f"{key}:{min_level}")
        elif "require_approval" in qual:
            cv = inspect.getclosurevars(call)
            perms.append(f"approval:{cv.nonlocals.get('key')}")
        elif "require_scope" in qual:
            cv = inspect.getclosurevars(call)
            perms.append(f"scope:{cv.nonlocals.get('key')}")
        elif name == "_require_patient_access":
            perms.append("patients.list|patients.register:view")
        elif name == "get_current_user_allow_pw_change":
            perms.append("auth:allow_pw_change")
        elif name == "get_current_user":
            perms.append("auth:active")
    if not perms:
        return "public"
    # Prefer explicit RBAC/scope/approval over generic auth markers
    specific = [p for p in perms if not p.startswith("auth:")]
    return ",".join(sorted(set(specific or perms)))


def _iter_api_routes(routes: list[Any]) -> list[APIRoute]:
    out: list[APIRoute] = []
    for r in routes:
        if isinstance(r, APIRoute):
            out.append(r)
        elif hasattr(r, "original_router") and hasattr(r.original_router, "routes"):
            out.extend(_iter_api_routes(list(r.original_router.routes)))
        elif hasattr(r, "routes"):
            out.extend(_iter_api_routes(list(r.routes)))
    return out


def _collect_routes_and_validation() -> tuple[list[dict[str, str]], dict[str, Any]]:
    """Spin up an isolated Alembic-migrated app to capture routes and /api/validation-rules."""
    from app.db.session import create_db_engine
    from app.main import create_app
    from app.routers import validation as val_router
    from bootstrap import run_bootstrap
    from create_admin import create_admin_user

    tmp_dir = Path(tempfile.mkdtemp(prefix="p0_snap_"))
    try:
        db_file = tmp_dir / "snap.db"
        db_url = f"sqlite:///{db_file.as_posix()}"
        prev_env = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = db_url
        try:
            cfg = Config(str(BACKEND_DIR / "alembic.ini"))
            cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
            cfg.set_main_option("sqlalchemy.url", db_url)
            command.upgrade(cfg, "head")
            engine = create_db_engine(db_url)
            try:
                with Session(bind=engine) as sess:
                    with sess.begin():
                        run_bootstrap(sess)
                        create_admin_user(
                            sess,
                            username="admin",
                            password="AdminPass!123",
                            full_name="System Admin",
                        )
            finally:
                engine.dispose()

            # Freeze utc_now for deterministic date bounds in /api/validation-rules
            orig_utc_now = val_router.utc_now
            val_router.utc_now = lambda: datetime(2026, 12, 10, 6, 0, 0, tzinfo=timezone.utc)
            try:
                application = create_app(db_url)
                routes: list[dict[str, str]] = []
                for r in _iter_api_routes(list(application.routes)):
                    perm = _extract_route_permission(r)
                    for method in sorted(m for m in (r.methods or set()) if m != "HEAD"):
                        routes.append({"method": method, "path": r.path, "permission": perm})
                routes.sort(key=lambda x: (x["path"], x["method"]))

                with TestClient(application) as client:
                    hdrs = {"X-Requested-With": "hospai", "Origin": "http://testserver"}
                    lg = client.post(
                        "/api/auth/login",
                        json={"username": "admin", "password": "AdminPass!123"},
                        headers=hdrs,
                    )
                    assert lg.status_code == 200, lg.text
                    vr = client.get("/api/validation-rules")
                    assert vr.status_code == 200, vr.text
                    validation_json = vr.json()
            finally:
                val_router.utc_now = orig_utc_now
        finally:
            if prev_env is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = prev_env
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    return routes, validation_json


def _collect_settings_defaults() -> list[dict[str, Any]]:
    from app.core.settings_registry import SETTINGS_REGISTRY

    items = [
        {
            "key": d.key,
            "value_type": d.value_type,
            "label": d.label,
            "group": d.group,
            "default": d.default,
            "description": d.description,
        }
        for d in SETTINGS_REGISTRY.values()
    ]
    items.sort(key=lambda x: x["key"])
    return items


def _collect_permissions() -> list[dict[str, str]]:
    from bootstrap import PERMISSION_CATALOGUE

    items = [
        {
            "key": key,
            "area": area,
            "label": label,
            "kind": kind,
            "max_level": max_level,
        }
        for key, area, label, kind, max_level in PERMISSION_CATALOGUE
    ]
    items.sort(key=lambda x: x["key"])
    return items


def _collect_error_codes() -> list[str]:
    codes: set[str] = {"VALIDATION_ERROR", "PAYLOAD_TOO_LARGE", "INVALID_CONTENT_LENGTH"}
    app_dir = BACKEND_DIR / "app"
    for py_path in sorted(app_dir.rglob("*.py")):
        tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                fn_name = ""
                if isinstance(node.func, ast.Name):
                    fn_name = node.func.id
                elif isinstance(node.func, ast.Attribute):
                    fn_name = node.func.attr
                if fn_name in {"AppError", "error_response"} and len(node.args) >= 2:
                    arg = node.args[1]
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        codes.add(arg.value)
                    for kw in node.keywords:
                        if kw.arg == "code" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                            codes.add(kw.value.value)
    return sorted(codes)


def _collect_frontend_screens() -> dict[str, Any]:
    """Extract sidebar menu entries and routes from screenMeta (after P-0) or shell.js (before P-0)."""
    screens_dir = V2_DIR / "frontend" / "js" / "screens"
    meta_entries: list[dict[str, Any]] = []

    for js_file in sorted(screens_dir.glob("*.js")):
        text = js_file.read_text(encoding="utf-8")
        m = re.search(r"export\s+const\s+screenMeta\s*=\s*(\{[\s\S]*?\n\});", text)
        if m:
            # Parse simple JS object literal via JSON after quoting unquoted keys if needed
            raw_obj = m.group(1)
            json_like = re.sub(r"(\{|,|\n)\s*([A-Za-z_][A-Za-z0-9_]*)\s*:", r'\1 "\2":', raw_obj)
            json_like = re.sub(r",\s*(\}|\])", r"\1", json_like)
            meta = json.loads(json_like)
            meta_entries.append(
                {
                    "id": meta["id"],
                    "sidebar_group": meta["sidebarGroup"],
                    "label": meta.get("label") or meta["sidebarGroup"],
                    "route": meta.get("route"),
                    "permission": meta.get("permission"),
                    "module": f"screens/{js_file.name}",
                }
            )

    if meta_entries:
        from app.core.permissions import MENU_ORDER

        menus = list(MENU_ORDER)
        # Include placeholders for fixed sidebar groups that have no dedicated screenMeta yet
        covered_groups = {e["sidebar_group"] for e in meta_entries if e.get("route") or e["id"] == e["sidebar_group"]}
        for g in MENU_ORDER:
            if g not in covered_groups:
                meta_entries.append(
                    {
                        "id": g,
                        "sidebar_group": g,
                        "label": g,
                        "route": None,
                        "permission": None,
                        "module": "screens/placeholder.js",
                    }
                )
        meta_entries.sort(key=lambda x: (x["sidebar_group"], x.get("route") or "", x["id"]))
        return {"menus": menus, "screens": meta_entries}

    # Before P-0 fallback: read shell.js SCREEN_REGISTRY and hash routes
    shell_text = (V2_DIR / "frontend" / "js" / "shell.js").read_text(encoding="utf-8")
    reg_m = re.search(r"const\s+SCREEN_REGISTRY\s*=\s*\{([\s\S]*?)\};", shell_text)
    menus = re.findall(r"^\s*([A-Za-z0-9_]+)\s*:", reg_m.group(1), flags=re.MULTILINE) if reg_m else []

    entries = [
        {"id": "Home", "sidebar_group": "Home", "label": "Home", "route": None, "permission": None, "module": "screens/home.js"},
        {"id": "Patients", "sidebar_group": "Patients", "label": "Patients", "route": "#/patients", "permission": "patients.list", "module": "screens/patients.js"},
        {"id": "PatientRegister", "sidebar_group": "Patients", "label": "Register patient", "route": "#/patients/register", "permission": "patients.register", "module": "screens/patient_register.js"},
        {"id": "PatientRecord", "sidebar_group": "Patients", "label": "Patient record", "route": "#/patients/:id", "permission": "patients.list", "module": "screens/patient_record.js"},
        {"id": "Calendar", "sidebar_group": "Calendar", "label": "Calendar", "route": "#/calendar", "permission": "calendar.book", "module": "screens/calendar.js"},
        {"id": "Inpatient", "sidebar_group": "Inpatient", "label": "Inpatient", "route": None, "permission": None, "module": "screens/placeholder.js"},
        {"id": "Billing", "sidebar_group": "Billing", "label": "Billing", "route": None, "permission": None, "module": "screens/placeholder.js"},
        {"id": "Pharmacy", "sidebar_group": "Pharmacy", "label": "Pharmacy", "route": None, "permission": None, "module": "screens/placeholder.js"},
        {"id": "Lab", "sidebar_group": "Lab", "label": "Lab", "route": None, "permission": None, "module": "screens/placeholder.js"},
        {"id": "Reports", "sidebar_group": "Reports", "label": "Reports", "route": None, "permission": None, "module": "screens/placeholder.js"},
        {"id": "Admin", "sidebar_group": "Admin", "label": "Admin", "route": None, "permission": "admin", "module": "screens/admin.js"},
    ]
    entries.sort(key=lambda x: (x["sidebar_group"], x.get("route") or "", x["id"]))
    return {"menus": menus, "screens": entries}


def collect_all() -> dict[str, Any]:
    routes, validation_rules = _collect_routes_and_validation()
    return {
        "routes.json": routes,
        "validation_rules.json": validation_rules,
        "settings_defaults.json": _collect_settings_defaults(),
        "permission_catalogue.json": _collect_permissions(),
        "error_codes.json": _collect_error_codes(),
        "frontend_screens.json": _collect_frontend_screens(),
    }


def write_snapshots(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    data = collect_all()
    for fname, payload in data.items():
        (out_dir / fname).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote {len(data)} snapshot files to {out_dir}")


def _describe_diff(name: str, before: Any, after: Any) -> list[str]:
    if before == after:
        return []
    lines: list[str] = [f"DIFF in {name}:"]
    if isinstance(before, list) and isinstance(after, list):
        b_strs = [json.dumps(x, sort_keys=True) for x in before]
        a_strs = [json.dumps(x, sort_keys=True) for x in after]
        b_set = set(b_strs)
        a_set = set(a_strs)
        for item in sorted(b_set - a_set):
            lines.append(f"  - REMOVED: {item}")
        for item in sorted(a_set - b_set):
            lines.append(f"  + ADDED:   {item}")
    elif isinstance(before, dict) and isinstance(after, dict):
        all_keys = sorted(set(before.keys()) | set(after.keys()))
        for k in all_keys:
            if k not in before:
                lines.append(f"  + ADDED key {k!r}: {after[k]}")
            elif k not in after:
                lines.append(f"  - REMOVED key {k!r}")
            elif before[k] != after[k]:
                if isinstance(before[k], dict) and isinstance(after[k], dict):
                    sub_keys = sorted(set(before[k].keys()) | set(after[k].keys()))
                    for sk in sub_keys:
                        if before[k].get(sk) != after[k].get(sk):
                            lines.append(f"  ~ CHANGED {k}.{sk}: before={before[k].get(sk)} after={after[k].get(sk)}")
                elif isinstance(before[k], list) and isinstance(after[k], list):
                    b_s = {json.dumps(x, sort_keys=True) for x in before[k]}
                    a_s = {json.dumps(x, sort_keys=True) for x in after[k]}
                    for item in sorted(b_s - a_s):
                        lines.append(f"  - REMOVED {k}: {item}")
                    for item in sorted(a_s - b_s):
                        lines.append(f"  + ADDED {k}:   {item}")
                else:
                    lines.append(f"  ~ CHANGED {k}: before={before[k]} after={after[k]}")
    else:
        lines.append(f"  before={before} after={after}")
    return lines


def diff_snapshots(snap_dir: Path) -> int:
    current = collect_all()
    diffs: list[str] = []
    for fname, after_val in current.items():
        snap_file = snap_dir / fname
        if not snap_file.exists():
            diffs.append(f"MISSING baseline snapshot: {snap_file}")
            continue
        before_val = json.loads(snap_file.read_text(encoding="utf-8"))
        file_diffs = _describe_diff(fname, before_val, after_val)
        if file_diffs:
            diffs.extend(file_diffs)
        else:
            print(f"IDENTICAL: {fname}")
    if diffs:
        print("\n".join(diffs))
        return 1
    print("ALL SNAPSHOTS IDENTICAL.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Capture or diff P-0 verification snapshots.")
    parser.add_argument("--diff", action="store_true", help="Compare live state against saved snapshots.")
    parser.add_argument("--dir", type=Path, default=SNAPSHOT_DIR, help="Snapshot directory.")
    args = parser.parse_args()

    if args.diff:
        return diff_snapshots(args.dir)
    write_snapshots(args.dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
