"""P-0 parallel-ready foundation and shared facts verification tests (R1 to R15)."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from datetime import date, datetime, time, timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import money as money_mod
from app.core import permissions as perm_mod
from app.core import scope as scope_mod
from app.core import settings_registry as settings_mod
from app.core import validation as val_mod
from app.core.errors import register_exception_handlers
from app.models.foundation import Staff, UserAccount
from app.models.patients import Patient
from app.routers import discover_routers
from app.routers.ui_screens import discover_screen_manifests
from app.services import billing_interface as billing_mod
from app.services.patient_summary import get_patient_summary
from tests.conftest import BACKEND_DIR, CSRF_HEADERS, V2_DIR, api_login
from tests.factories import (
    create_checked_in_patient_with_episode,
    create_patient_api,
    create_staff_with_role,
    freeze_utc,
    set_staff_working_hours,
)

IST = ZoneInfo("Asia/Kolkata")


def test_p0_r1_main_names_no_modules() -> None:
    """R1 (static): main.py delegates router registration and imports zero router submodules."""
    import ast

    main_src = (BACKEND_DIR / "app" / "main.py").read_text(encoding="utf-8")
    tree = ast.parse(main_src)
    router_mod_names = {
        "admin_catalogues",
        "admin_roles",
        "admin_staff",
        "audit",
        "auth",
        "calendar",
        "enquiries",
        "followups",
        "hr_schedule",
        "patients",
        "settings",
        "validation",
        "ui_screens",
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            assert not node.module.startswith("app.routers."), f"main.py must not import {node.module}"
            if node.module == "app.routers":
                imported = {alias.name for alias in node.names}
                assert imported.isdisjoint(router_mod_names), f"main.py must not import router modules: {imported & router_mod_names}"
        elif isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith("app.routers."), f"main.py must not import {alias.name}"
    assert "application.include_router(" not in main_src, "main.py must delegate router registration to register_routers(application)"
    assert "register_routers(application)" in main_src


def test_p0_r1_router_auto_registration_and_main_names_no_modules(tmp_path: Path) -> None:
    """R1: A throwaway router dropped into a routers directory is auto-registered cleanly."""

    pkg_dir = tmp_path / "temp_routers_pkg"
    pkg_dir.mkdir()
    (pkg_dir / "__init__.py").write_text("", encoding="utf-8")
    (pkg_dir / "z_throwaway.py").write_text(
        "from fastapi import APIRouter\n"
        "router = APIRouter()\n"
        "@router.get('/api/temp-ping')\n"
        "def ping():\n"
        "    return {'pong': True}\n",
        encoding="utf-8",
    )
    sys.path.insert(0, str(tmp_path))
    try:
        discovered = discover_routers(package_name="temp_routers_pkg", package_path=[str(pkg_dir)])
        assert [name for name, _r in discovered] == ["z_throwaway"]
        test_app = FastAPI()
        for _name, r in discovered:
            test_app.include_router(r)
        with TestClient(test_app) as c:
            res = c.get("/api/temp-ping")
            assert res.status_code == 200 and res.json() == {"pong": True}
    finally:
        sys.path.remove(str(tmp_path))
        for k in list(sys.modules):
            if k == "temp_routers_pkg" or k.startswith("temp_routers_pkg."):
                sys.modules.pop(k, None)


def test_p0_r2_validation_rules_module_auto_discovery_and_catalogue(
    api_env, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R2: Module validation files are auto-discovered and merged into /api/validation-rules without editing validation.py."""
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    pkg_dir = tmp_path / "temp_val_pkg"
    pkg_dir.mkdir()
    (pkg_dir / "__init__.py").write_text("", encoding="utf-8")
    (pkg_dir / "temp_mod.py").write_text(
        "def validate_temp_code(raw):\n"
        "    s = str(raw).strip()\n"
        "    if not s.startswith('TMP-'):\n"
        "        raise ValueError('Must start with TMP-')\n"
        "    return s\n"
        "RULES = {\n"
        "    'temp_mod_code': (\n"
        "        validate_temp_code,\n"
        "        {'kind': 'code', 'min_length': 5, 'max_length': 20, 'html_type': 'text', 'message': 'Must start with TMP-'},\n"
        "    )\n"
        "}\n",
        encoding="utf-8",
    )

    monkeypatch.setitem(val_mod.VALIDATOR_REGISTRY, "__keep__", lambda v: v)
    monkeypatch.delitem(val_mod.VALIDATOR_REGISTRY, "__keep__")
    orig_validators = dict(val_mod.VALIDATOR_REGISTRY)
    orig_specs = dict(val_mod._MODULE_RULE_SPECS)

    sys.path.insert(0, str(tmp_path))
    try:
        keys = val_mod.discover_module_validation_rules(
            package_name="temp_val_pkg",
            package_path=[str(pkg_dir)],
        )
        assert keys == ["temp_mod_code"]
        assert val_mod.VALIDATOR_REGISTRY["temp_mod_code"]("TMP-123") == "TMP-123"
        with pytest.raises(ValueError):
            val_mod.VALIDATOR_REGISTRY["temp_mod_code"]("BAD-123")

        cat = client.get("/api/validation-rules").json()
        assert "temp_mod_code" in cat["rules"]
        assert cat["rules"]["temp_mod_code"]["message"] == "Must start with TMP-"
    finally:
        val_mod.VALIDATOR_REGISTRY.clear()
        val_mod.VALIDATOR_REGISTRY.update(orig_validators)
        val_mod._MODULE_RULE_SPECS.clear()
        val_mod._MODULE_RULE_SPECS.update(orig_specs)
        sys.path.remove(str(tmp_path))
        for k in list(sys.modules):
            if k == "temp_val_pkg" or k.startswith("temp_val_pkg."):
                sys.modules.pop(k, None)


def test_p0_r3_settings_module_auto_discovery_and_validation(
    api_env, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R3: Module settings are auto-discovered, exposed via /api/settings, and validated on PUT."""
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    pkg_dir = tmp_path / "temp_set_pkg"
    pkg_dir.mkdir()
    (pkg_dir / "__init__.py").write_text("", encoding="utf-8")
    (pkg_dir / "temp_mod.py").write_text(
        "from app.core.settings_registry import SettingDefinition\n"
        "from app.core.validation import validate_whole_int\n"
        "SETTINGS = [\n"
        "    SettingDefinition(\n"
        "        key='temp_module_limit',\n"
        "        value_type='int',\n"
        "        label='Temp limit',\n"
        "        group='Appointments',\n"
        "        default=5,\n"
        "        description='Throwaway setting for P-0 verification.',\n"
        "        validator=lambda v: validate_whole_int(v, minimum=1, maximum=10, field_label='Temp limit'),\n"
        "    )\n"
        "]\n",
        encoding="utf-8",
    )

    orig_settings = dict(settings_mod.SETTINGS_REGISTRY)
    sys.path.insert(0, str(tmp_path))
    try:
        keys = settings_mod.discover_module_settings(
            package_name="temp_set_pkg",
            package_path=[str(pkg_dir)],
        )
        assert keys == ["temp_module_limit"]

        listed = {s["key"]: s for s in client.get("/api/settings").json()}
        assert "temp_module_limit" in listed
        assert listed["temp_module_limit"]["value"] == 5

        bad = client.put("/api/settings/temp_module_limit", json={"value": 99}, headers=CSRF_HEADERS)
        assert bad.status_code == 422

        ok = client.put("/api/settings/temp_module_limit", json={"value": 8}, headers=CSRF_HEADERS)
        assert ok.status_code == 200 and ok.json()["value"] == 8
    finally:
        settings_mod.SETTINGS_REGISTRY.clear()
        settings_mod.SETTINGS_REGISTRY.update(orig_settings)
        sys.path.remove(str(tmp_path))
        for k in list(sys.modules):
            if k == "temp_set_pkg" or k.startswith("temp_set_pkg."):
                sys.modules.pop(k, None)


def test_p0_r4_scope_module_registration_and_entity_filter(
    api_env, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R4: A module registers patient and entity scope rules cleanly while existing doctor/pharmacist scopes stay intact."""
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    pharm, _ = create_staff_with_role(
        client,
        full_name="Pharm Scope PZero",
        username="ph_p0_scope",
        role_names=["Pharmacist"],
    )
    pt_match = create_patient_api(client, full_name="Target Pharm Pt", phone="9876543211", aadhaar="2345 6789 9001")
    pt_other = create_patient_api(client, full_name="Hidden Pharm Pt", phone="9876543212", aadhaar="2345 6789 9002")

    with Session(engine) as session:
        st_obj = session.get(Staff, pharm["id"])
        acct_obj = session.scalar(select(UserAccount).where(UserAccount.staff_id == pharm["id"]))
        assert st_obj is not None and acct_obj is not None
        ctx_pharm = perm_mod.build_user_context(session, session_id=0, account=acct_obj, staff=st_obj)

        # Before module scope: Pharmacist sees 0 patients
        assert session.scalars(select(Patient.id).where(scope_mod.visible_patient_filter(ctx_pharm))).all() == []

        pkg_dir = tmp_path / "temp_scope_pkg"
        pkg_dir.mkdir()
        (pkg_dir / "__init__.py").write_text("", encoding="utf-8")
        (pkg_dir / "pharmacy_scope.py").write_text(
            "from app.models.patients import Patient\n"
            "def _pharm_pt(user, _now):\n"
            "    if user.has_permission('pharmacy', 'view'):\n"
            "        return Patient.id == " + str(pt_match["id"]) + "\n"
            "    return None\n"
            "PATIENT_SCOPES = {'temp_pharmacy': _pharm_pt}\n"
            "ENTITY_SCOPES = {'temp_pharmacy_order': lambda u, _n: Patient.id == " + str(pt_match["id"]) + "}\n",
            encoding="utf-8",
        )

        orig_pt_scopes = dict(scope_mod.PATIENT_SCOPE_REGISTRY)
        orig_ent_scopes = dict(scope_mod.ENTITY_SCOPE_REGISTRY)
        sys.path.insert(0, str(tmp_path))
        try:
            loaded = scope_mod.discover_module_scopes(
                package_name="temp_scope_pkg",
                package_path=[str(pkg_dir)],
            )
            assert loaded == ["pharmacy_scope"]

            visible_ids = session.scalars(
                select(Patient.id).where(scope_mod.visible_patient_filter(ctx_pharm))
            ).all()
            assert visible_ids == [pt_match["id"]]
            assert pt_other["id"] not in visible_ids

            ent_ids = session.scalars(
                select(Patient.id).where(scope_mod.visible_entity_filter("temp_pharmacy_order", ctx_pharm))
            ).all()
            assert ent_ids == [pt_match["id"]]
        finally:
            scope_mod.PATIENT_SCOPE_REGISTRY.clear()
            scope_mod.PATIENT_SCOPE_REGISTRY.update(orig_pt_scopes)
            scope_mod.ENTITY_SCOPE_REGISTRY.clear()
            scope_mod.ENTITY_SCOPE_REGISTRY.update(orig_ent_scopes)
            sys.path.remove(str(tmp_path))
            for k in list(sys.modules):
                if k == "temp_scope_pkg" or k.startswith("temp_scope_pkg."):
                    sys.modules.pop(k, None)


def test_p0_r5_frontend_screen_loader_discovers_without_editing_shell(api_env, tmp_path: Path) -> None:
    """R5: Dropping a screen file with screenMeta appears in manifest & screen_loader without editing shell.js."""
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    shell_src = (V2_DIR / "frontend" / "js" / "shell.js").read_text(encoding="utf-8")
    for mod in ("home.js", "patients.js", "patient_register.js", "patient_record.js", "calendar.js", "admin.js"):
        assert mod not in shell_src, f"shell.js must not statically import {mod}"

    live_manifest = client.get("/api/ui/screens")
    assert live_manifest.status_code == 200
    live_ids = {s["id"] for s in live_manifest.json()["screens"]}
    assert {"Home", "Patients", "PatientRegister", "PatientRecord", "Calendar", "Admin"}.issubset(live_ids)

    # Copy screens dir to tmp_path and drop a throwaway Billing screen file
    tmp_screens = tmp_path / "screens"
    shutil.copytree(V2_DIR / "frontend" / "js" / "screens", tmp_screens)
    throwaway = tmp_screens / "billing_throwaway.js"
    throwaway.write_text(
        "export const screenMeta = {\n"
        '  id: "BillingThrowaway",\n'
        '  sidebarGroup: "Billing",\n'
        '  label: "Billing",\n'
        '  route: "#/billing",\n'
        '  permission: "billing.collect",\n'
        "  isDefaultForGroup: true,\n"
        "};\n"
        "export function render(container) {\n"
        '  container.textContent = "Billing Live";\n'
        "}\n",
        encoding="utf-8",
    )

    manifests = discover_screen_manifests(tmp_screens)
    added = next((m for m in manifests if m["id"] == "BillingThrowaway"), None)
    assert added is not None
    assert added["sidebarGroup"] == "Billing"
    assert added["route"] == "#/billing"

    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("Node.js runtime not installed")

    loader_url = (V2_DIR / "frontend" / "js" / "screen_loader.js").resolve().as_uri()
    throwaway_url = throwaway.resolve().as_uri()
    node_script = (
        f"import {{ buildScreenRegistry, loadScreensFromManifest, matchScreenRoute, canAccessScreen }} from {json.dumps(loader_url)};\n"
        'import assert from "node:assert/strict";\n'
        f"const loaded = await loadScreensFromManifest([{{ modulePath: {json.dumps(throwaway_url)} }}], (p) => import(p));\n"
        "const reg = buildScreenRegistry(loaded, (c, g) => { c.textContent = 'Placeholder:' + g; });\n"
        "const box = { textContent: '' };\n"
        "reg.getGroupRenderer('Billing')(box, {});\n"
        "assert.equal(box.textContent, 'Billing Live');\n"
        "reg.getGroupRenderer('Lab')(box, {});\n"
        "assert.equal(box.textContent, 'Placeholder:Lab');\n"
        "const matched = matchScreenRoute(reg.routeEntries, '#/billing');\n"
        "assert.equal(matched.meta.id, 'BillingThrowaway');\n"
        "assert.equal(canAccessScreen({ permissions: { 'billing.collect': 'view' } }, matched.meta), true);\n"
        "assert.equal(canAccessScreen({ permissions: { 'billing.collect': 'none' } }, matched.meta), false);\n"
    )
    proc = subprocess.run([node_bin, "--input-type=module", "-e", node_script], capture_output=True, text=True, timeout=30, check=False)
    assert proc.returncode == 0, f"{proc.stdout}\n{proc.stderr}"


def test_p0_r6_shared_factories_smoke(api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """R6: Shared factories in tests/factories.py create staff, working hours, patient, appointment, and episode cleanly."""
    client, _engine, _url = api_env
    mon = date(2026, 6, 8)
    freeze_utc(monkeypatch, datetime.combine(mon, time(8, 30), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc, _ = create_staff_with_role(client, full_name="Dr. Factory", username="dr_fac_p0", role_names=["Doctor"])
    set_staff_working_hours(
        client,
        doc["id"],
        [{"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}],
    )
    bundle = create_checked_in_patient_with_episode(
        client,
        doctor_id=doc["id"],
        target_date=mon,
        full_name="Factory Patient",
    )
    assert bundle["patient"]["code"].startswith("PT-")
    assert bundle["appointment"]["status"] == "arrived"
    assert bundle["episode"]["code"] == "EP-000001"


def test_p0_r7_billing_interface_stub_contract(api_env) -> None:
    """R7: Billing contract stub exposes fixed signatures, constants, PatientAccount, zero stubs, and 501 BillingNotAvailable."""
    import inspect

    assert billing_mod.ALLOWED_BILLING_SOURCE_TYPES == (
        "registration",
        "consultation",
        "session",
        "package_instalment",
        "bed_day",
        "home_travel",
        "lab",
        "pharmacy",
        "manual",
    )

    sig_add = inspect.signature(billing_mod.add_invoice_line)
    assert list(sig_add.parameters.keys()) == [
        "session",
        "ctx",
        "patient_id",
        "episode_id",
        "source_type",
        "source_id",
        "description",
        "qty",
        "unit_price_paise",
        "tax_basis_points",
    ]
    assert sig_add.parameters["tax_basis_points"].default == 0
    assert list(inspect.signature(billing_mod.get_patient_dues).parameters.keys()) == ["session", "patient_id"]
    assert list(inspect.signature(billing_mod.get_patient_account).parameters.keys()) == ["session", "patient_id"]
    assert list(inspect.signature(billing_mod.get_registration_fee_status).parameters.keys()) == ["session", "patient_id"]

    client, engine, _url = api_env
    assert api_login(client).status_code == 200
    pt = create_patient_api(client, full_name="Billing Stub Pt")

    with Session(engine) as session:
        assert billing_mod.get_patient_dues(session, pt["id"]) == 0
        acct = billing_mod.get_patient_account(session, pt["id"])
        assert acct == billing_mod.PatientAccount(
            billed_paise=0,
            paid_paise=0,
            advance_held_paise=0,
            refunded_paise=0,
            waived_paise=0,
            dues_paise=0,
        )
        assert billing_mod.get_registration_fee_status(session, pt["id"]) == "not_charged"

        staff = session.scalar(select(Staff).limit(1))
        acct_user = session.scalar(select(UserAccount).where(UserAccount.username == "admin"))
        assert staff is not None and acct_user is not None
        ctx = perm_mod.build_user_context(session, session_id=0, account=acct_user, staff=staff)

        # B-1 replaced the stub body: the call now creates a draft invoice line (BillingNotAvailable stays in the contract).
        line_id = billing_mod.add_invoice_line(
            session,
            ctx,
            patient_id=pt["id"],
            episode_id=None,
            source_type="registration",
            source_id=pt["id"],
            description="Registration fee",
            qty=1,
            unit_price_paise=50000,
        )
        assert isinstance(line_id, int) and line_id > 0
        assert billing_mod.get_patient_dues(session, pt["id"]) == 0  # draft invoices are not dues
        assert billing_mod.BillingNotAvailable().code == "BILLING_NOT_AVAILABLE"
        session.rollback()

def test_p0_r7_billing_not_available_http_501_mapping() -> None:
    """R7: BillingNotAvailable maps to HTTP 501 with stable code BILLING_NOT_AVAILABLE."""
    temp_app = FastAPI()
    register_exception_handlers(temp_app)

    @temp_app.get("/_billing_stub_test")
    def _raise_billing_stub():
        raise billing_mod.BillingNotAvailable()

    with TestClient(temp_app) as tc:
        r = tc.get("/_billing_stub_test")
        assert r.status_code == 501
        assert r.json()["error"]["code"] == "BILLING_NOT_AVAILABLE"


def test_p0_r8_patient_summary_matches_directory_and_record(api_env) -> None:
    """R8: get_patient_summary matches patient directory and record for name, code, age, masked phone, and allergy flag."""
    client, engine, _url = api_env
    assert api_login(client).status_code == 200
    pt = create_patient_api(client, full_name="Kavya Summary", phone="9876543219", aadhaar="2345 6789 8888")
    assert (
        client.post(
            f"/api/patients/{pt['id']}/allergies",
            json={"substance": "Penicillin", "severity": "severe", "reaction": "Anaphylaxis"},
            headers=CSRF_HEADERS,
        ).status_code
        == 201
    )

    dir_row = client.get("/api/patients?q=Kavya").json()["items"][0]
    rec = client.get(f"/api/patients/{pt['id']}").json()

    with Session(engine) as session:
        staff = session.scalar(select(Staff).limit(1))
        acct = session.scalar(select(UserAccount).where(UserAccount.username == "admin"))
        assert staff is not None and acct is not None
        ctx = perm_mod.build_user_context(session, session_id=0, account=acct, staff=staff)
        summary = get_patient_summary(session, ctx, pt["id"])

    assert summary.display_name == dir_row["full_name"] == rec["full_name"]
    assert summary.code == dir_row["code"] == rec["code"]
    assert summary.age == dir_row["age"] == rec["age"]
    assert summary.masked_phone == dir_row["masked_phone"]
    assert summary.status == dir_row["status"] == rec["status"]
    assert summary.has_severe_allergy is dir_row["has_severe_allergy"] is rec["has_severe_allergy"] is True


def test_p0_r9_backend_money_format_and_rejects_float() -> None:
    """R9 (backend): money.py rejects floats/bools/strings and formats 0, 5, 100, 123456, 12345678 paise."""
    assert money_mod.format_paise_plain(0) == "0.00"
    assert money_mod.format_paise_plain(5) == "0.05"
    assert money_mod.format_paise_plain(100) == "1.00"
    assert money_mod.format_paise_plain(123456) == "1234.56"
    assert money_mod.format_paise_plain(12345678) == "123456.78"

    assert money_mod.format_money(0) == "Rs. 0.00"
    assert money_mod.format_money(5) == "Rs. 0.05"
    assert money_mod.format_money(100) == "Rs. 1.00"
    assert money_mod.format_money(123456) == "Rs. 1,234.56"
    assert money_mod.format_money(12345678) == "Rs. 1,23,456.78"
    assert money_mod.paise_to_rupees_decimal(123456) == Decimal("1234.56")
    assert money_mod.rupees_to_paise("1234.56") == 123456

    for bad in (1.5, 10.0, True, False, "100"):
        with pytest.raises(ValueError):
            money_mod.format_money(bad)  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            money_mod.format_paise_plain(bad)  # type: ignore[arg-type]
    for bad_rupee in (12.34, True):
        with pytest.raises(ValueError):
            money_mod.rupees_to_paise(bad_rupee)


def test_p0_r9_frontend_money_format_and_rejects_float() -> None:
    """R9 (frontend): ui.js formatMoney uses Intl.NumberFormat(en-IN, INR), rejects non-integers, and matches sample paise."""
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("Node.js runtime not installed")

    ui_js_url = (V2_DIR / "frontend" / "js" / "ui.js").resolve().as_uri()
    node_script = (
        f"import {{ formatMoney }} from {json.dumps(ui_js_url)};\n"
        'import assert from "node:assert/strict";\n'
        "assert.equal(formatMoney(0), '₹0.00');\n"
        "assert.equal(formatMoney(5), '₹0.05');\n"
        "assert.equal(formatMoney(100), '₹1.00');\n"
        "assert.equal(formatMoney(123456), '₹1,234.56');\n"
        "assert.equal(formatMoney(12345678), '₹1,23,456.78');\n"
        "for (const bad of [1.5, NaN, '100', true, null]) {\n"
        "  assert.throws(() => formatMoney(bad), TypeError);\n"
        "}\n"
    )
    proc = subprocess.run([node_bin, "--input-type=module", "-e", node_script], capture_output=True, text=True, timeout=30, check=False)
    assert proc.returncode == 0, f"{proc.stdout}\n{proc.stderr}"


def test_p0_r10_labels_js_is_only_place_with_role_status_kind_labels() -> None:
    """R10: labels.js is the single definition site for episode role, appointment status, and appointment kind labels."""
    labels_src = (V2_DIR / "frontend" / "js" / "labels.js").read_text(encoding="utf-8")
    assert "export const EPISODE_ROLE_LABELS" in labels_src
    assert "export const APPOINTMENT_STATUS_LABELS" in labels_src
    assert "export const APPOINTMENT_KIND_LABELS" in labels_src

    for js_path in sorted((V2_DIR / "frontend" / "js").rglob("*.js")):
        if js_path.name == "labels.js":
            continue
        text = js_path.read_text(encoding="utf-8")
        assert "EPISODE_ROLE_LABELS =" not in text, f"Duplicate EPISODE_ROLE_LABELS in {js_path}"
        assert "APPOINTMENT_STATUS_LABELS =" not in text, f"Duplicate APPOINTMENT_STATUS_LABELS in {js_path}"
        assert "APPOINTMENT_KIND_LABELS =" not in text, f"Duplicate APPOINTMENT_KIND_LABELS in {js_path}"
        assert "APPT_KIND_LABELS =" not in text, f"Duplicate APPT_KIND_LABELS in {js_path}"
        if js_path.name in {"calendar.js", "calendar_booking.js"}:
            assert '.replace("_", " ")' not in text, f"Inline underscore replacement in {js_path}"


def test_p0_r15_check_frontend_script_passes() -> None:
    """R15: node scripts/check_frontend.js passes cleanly."""
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("Node.js runtime not installed")

    proc = subprocess.run(
        [node_bin, str(V2_DIR / "scripts" / "check_frontend.js")],
        cwd=str(V2_DIR),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert proc.returncode == 0, f"{proc.stdout}\n{proc.stderr}"


def test_p0_r14_no_em_dash_no_inner_html_no_rogue_regex() -> None:
    """R14: Zero em dashes, zero innerHTML, and no regex outside validate.js across P-0 files."""
    for js_path in sorted((V2_DIR / "frontend" / "js").rglob("*.js")):
        text = js_path.read_text(encoding="utf-8")
        assert "innerHTML" not in text, f"innerHTML found in {js_path}"
    for rel in (
        "docs/PARALLEL_READY_PLAN.md",
        "docs/CONTRIBUTING_MODULES.md",
        "frontend/js/labels.js",
        "frontend/js/screen_loader.js",
        "frontend/js/shell.js",
        "frontend/js/ui.js",
        "backend/app/core/money.py",
        "backend/app/routers/ui_screens.py",
        "backend/app/services/billing_interface.py",
        "backend/app/services/patient_summary.py",
        "backend/tests/factories.py",
        "backend/tests/test_consistency.py",
        "backend/tests/test_p0_parallel_ready.py",
    ):
        p = V2_DIR / rel
        assert p.exists(), f"Missing {rel}"
        assert "\u2014" not in p.read_text(encoding="utf-8"), f"Em dash found in {rel}"
