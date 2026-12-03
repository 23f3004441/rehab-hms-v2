"""Verification gap tests ensuring full 1:1 coverage of every F-1 requirement."""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import LEVEL_RANK, build_user_context
from app.core.scope import visible_patient_filter
from app.db.codes import next_code
from app.main import create_app
from app.models.care_plan import SessionRecord
from app.models.clinical import Appointment, Episode
from app.models.foundation import AuditLog, Branch, Role, Staff, StaffRole, UserAccount
from app.models.inpatient import Admission, Bed, BedAssignment, StaffWard, Ward
from app.models.patients import Patient
from tests.conftest import CSRF_HEADERS, api_login, create_patient, create_staff, make_alembic_config


def test_deactivated_staff_and_inactive_account_rejected_immediately(api_env) -> None:
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    roles = {r["name"]: r["id"] for r in client.get("/api/roles").json()}
    created = client.post(
        "/api/staff",
        json={"full_name": "Reception User", "username": "rec_deact", "role_ids": [roles["Reception"]]},
        headers=CSRF_HEADERS,
    )
    assert created.status_code == 201
    st_id = created.json()["staff"]["id"]
    temp_pw = created.json()["temporary_password"]

    # Second TestClient session for rec_deact
    from app.main import create_app

    app2 = create_app(api_env[2])
    with TestClient(app2) as c_user:
        assert api_login(c_user, "rec_deact", temp_pw).status_code == 200
        assert (
            c_user.post(
                "/api/auth/change-password",
                json={"current_password": temp_pw, "new_password": "RecUser!123"},
                headers=CSRF_HEADERS,
            ).status_code
            == 200
        )
        assert c_user.get("/api/me").status_code == 200

        # Admin deactivates rec_deact -> user's existing cookie fails immediately
        deact = client.post(
            f"/api/staff/{st_id}/deactivate",
            json={"reason": "Left clinic employment"},
            headers=CSRF_HEADERS,
        )
        assert deact.status_code == 200
        assert c_user.get("/api/me").status_code == 401

    # Also verify user_account.is_active = False rejects immediately
    created2 = client.post(
        "/api/staff",
        json={"full_name": "Inactive Acct User", "username": "inact_acct", "role_ids": [roles["Reception"]]},
        headers=CSRF_HEADERS,
    )
    assert created2.status_code == 201
    st2_id = created2.json()["staff"]["id"]
    pw2 = created2.json()["temporary_password"]

    with TestClient(app2) as c_user2:
        assert api_login(c_user2, "inact_acct", pw2).status_code == 200
        assert c_user2.get("/api/me").status_code == 200
        with Session(bind=engine) as sess:
            with sess.begin():
                ua = sess.scalar(select(UserAccount).where(UserAccount.staff_id == st2_id))
                assert ua is not None
                ua.is_active = False
        r = c_user2.get("/api/me")
        assert r.status_code == 401
        assert r.json()["error"]["code"] == "ACCOUNT_INACTIVE"


def test_permission_ordering_same_key_multi_role_and_break_glass_denied(api_env) -> None:
    client, engine, _url = api_env
    assert LEVEL_RANK["none"] < LEVEL_RANK["view"] < LEVEL_RANK["edit"] < LEVEL_RANK["yes"]
    assert api_login(client).status_code == 200

    # Create Role A (reports=view, billing.collect=edit) and Role B (reports=edit, patients.see_all=yes)
    r_a = client.post("/api/roles", json={"name": "RoleOrderA"}, headers=CSRF_HEADERS).json()
    r_b = client.post("/api/roles", json={"name": "RoleOrderB"}, headers=CSRF_HEADERS).json()

    assert (
        client.put(
            f"/api/roles/{r_a['id']}/permissions",
            json={
                "grants": [
                    {"permission_key": "reports", "level": "view"},
                    {"permission_key": "billing.collect", "level": "edit"},
                ]
            },
            headers=CSRF_HEADERS,
        ).status_code
        == 200
    )
    assert (
        client.put(
            f"/api/roles/{r_b['id']}/permissions",
            json={
                "grants": [
                    {"permission_key": "reports", "level": "edit"},
                    {"permission_key": "patients.see_all", "level": "yes"},
                ]
            },
            headers=CSRF_HEADERS,
        ).status_code
        == 200
    )

    st_res = client.post(
        "/api/staff",
        json={"full_name": "Multi Same Key", "username": "multi_key", "role_ids": [r_a["id"], r_b["id"]]},
        headers=CSRF_HEADERS,
    )
    assert st_res.status_code == 201
    st_id = st_res.json()["staff"]["id"]
    pw = st_res.json()["temporary_password"]

    with Session(bind=engine) as sess:
        acct = sess.scalar(select(UserAccount).where(UserAccount.staff_id == st_id))
        st = sess.get(Staff, st_id)
        assert acct is not None and st is not None
        ctx = build_user_context(sess, session_id=1, account=acct, staff=st)
        # Same-key conflict: view vs edit -> highest (edit) wins
        assert ctx.permissions["reports"] == "edit"
        assert ctx.permissions["billing.collect"] == "edit"
        assert ctx.permissions["patients.see_all"] == "yes"
        assert ctx.has_permission("reports", "view") is True
        assert ctx.has_permission("reports", "edit") is True
        assert ctx.has_approval("reports") is False
        assert ctx.has_scope("patients.see_all") is True

    # User without patients.break_glass is rejected 403 on break-glass endpoint
    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
    assert api_login(client, "multi_key", pw).status_code == 200
    assert (
        client.post(
            "/api/auth/change-password",
            json={"current_password": pw, "new_password": "MultiKeyPass!1"},
            headers=CSRF_HEADERS,
        ).status_code
        == 200
    )
    bg_denied = client.post(
        "/api/patients/1/break-glass",
        json={"reason": "Emergency access attempt without scope permission"},
        headers=CSRF_HEADERS,
    )
    assert bg_denied.status_code == 403
    assert bg_denied.json()["error"]["code"] == "SCOPE_DENIED"


def test_every_admin_mutation_writes_exact_single_audit_row(api_env) -> None:
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    roles = {r["name"]: r["id"] for r in client.get("/api/roles").json()}
    branches = client.get("/api/branches").json()

    def _audit_count() -> int:
        with Session(bind=engine) as sess:
            return int(sess.scalar(select(func.count(AuditLog.id))) or 0)

    def _latest_audit() -> AuditLog:
        with Session(bind=engine) as sess:
            row = sess.scalar(select(AuditLog).order_by(AuditLog.id.desc()).limit(1))
            assert row is not None
            return row

    def _assert_one_audit(action: str, resp, *, expect_before: bool = False, expect_after: bool = True):
        before_cnt = _assert_one_audit.prev
        after_cnt = _audit_count()
        assert resp.status_code in (200, 201), resp.text
        assert after_cnt == before_cnt + 1, f"Expected 1 audit row for {action}, got {after_cnt - before_cnt}"
        row = _latest_audit()
        assert row.action == action
        if expect_before:
            assert row.before_json is not None
        if expect_after:
            assert row.after_json is not None
        _assert_one_audit.prev = after_cnt
        return resp.json()

    _assert_one_audit.prev = _audit_count()

    # Staff mutations
    st_c = _assert_one_audit(
        "staff.create",
        client.post("/api/staff", json={"full_name": "Audit Staff", "username": "aud_st", "role_ids": [roles["Nurse"]]}, headers=CSRF_HEADERS),
    )
    st_id = st_c["staff"]["id"]
    _assert_one_audit("staff.update", client.patch(f"/api/staff/{st_id}", json={"designation": "Senior Nurse"}, headers=CSRF_HEADERS), expect_before=True)
    _assert_one_audit("staff.assign_roles", client.put(f"/api/staff/{st_id}/roles", json={"role_ids": [roles["Therapist"]]}, headers=CSRF_HEADERS), expect_before=True)
    _assert_one_audit("staff.assign_branches", client.put(f"/api/staff/{st_id}/branches", json={"branch_ids": [branches[0]["id"]]}, headers=CSRF_HEADERS), expect_before=True)
    _assert_one_audit("staff.reset_password", client.post(f"/api/staff/{st_id}/reset-password", headers=CSRF_HEADERS))
    _assert_one_audit("staff.deactivate", client.post(f"/api/staff/{st_id}/deactivate", json={"reason": "End of contract"}, headers=CSRF_HEADERS), expect_before=True)
    _assert_one_audit("staff.reactivate", client.post(f"/api/staff/{st_id}/reactivate", json={"reason": "Rehired"}, headers=CSRF_HEADERS), expect_before=True)

    # Role mutations
    role_c = _assert_one_audit("role.create", client.post("/api/roles", json={"name": "AudRole", "description": "D1"}, headers=CSRF_HEADERS))
    role_id = role_c["id"]
    _assert_one_audit("role.update", client.patch(f"/api/roles/{role_id}", json={"name": "AudRole2", "description": "D2"}, headers=CSRF_HEADERS), expect_before=True)
    _assert_one_audit("role.permissions_update", client.put(f"/api/roles/{role_id}/permissions", json={"grants": [{"permission_key": "reports", "level": "view"}]}, headers=CSRF_HEADERS), expect_before=True)
    _assert_one_audit("role.deactivate", client.post(f"/api/roles/{role_id}/deactivate", headers=CSRF_HEADERS), expect_before=True)
    _assert_one_audit("role.reactivate", client.post(f"/api/roles/{role_id}/reactivate", headers=CSRF_HEADERS), expect_before=True)

    # Settings, holiday, autocorrect mutations
    _assert_one_audit("setting.update", client.put("/api/settings/noshow_limit", json={"value": 4}, headers=CSRF_HEADERS), expect_before=True)
    hol_c = _assert_one_audit("holiday.create", client.post("/api/holidays", json={"holiday_date": "2026-08-15", "name": "Independence Day"}, headers=CSRF_HEADERS))
    _assert_one_audit("holiday.delete", client.delete(f"/api/holidays/{hol_c['id']}", headers=CSRF_HEADERS), expect_before=True, expect_after=False)
    ac_c = _assert_one_audit("autocorrect.create", client.post("/api/autocorrect", json={"typed": "rx", "replacement": "prescription"}, headers=CSRF_HEADERS))
    _assert_one_audit("autocorrect.update", client.put(f"/api/autocorrect/{ac_c['id']}", json={"replacement": "prescription plan"}, headers=CSRF_HEADERS), expect_before=True)
    _assert_one_audit("autocorrect.delete", client.delete(f"/api/autocorrect/{ac_c['id']}", headers=CSRF_HEADERS), expect_before=True, expect_after=False)

    # Catalogue mutations
    pkg = _assert_one_audit("package.create", client.post("/api/catalogues/packages", json={"name": "P1", "sessions_count": 5, "valid_days": 30, "price_rupees": "1000.00"}, headers=CSRF_HEADERS))
    _assert_one_audit("package.update", client.put(f"/api/catalogues/packages/{pkg['id']}", json={"price_rupees": "1200.00"}, headers=CSRF_HEADERS), expect_before=True)
    _assert_one_audit("package.deactivate", client.post(f"/api/catalogues/packages/{pkg['id']}/deactivate", headers=CSRF_HEADERS), expect_before=True)


def test_catalogue_full_edit_deactivate_and_no_hard_delete_405(api_env) -> None:
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    # Packages create -> edit -> deactivate -> DELETE 405
    pkg = client.post("/api/catalogues/packages", json={"name": "PkgA", "sessions_count": 6, "valid_days": 45, "price_rupees": "499.50"}, headers=CSRF_HEADERS).json()
    assert pkg["price_paise"] == 49950
    pkg_u = client.put(f"/api/catalogues/packages/{pkg['id']}", json={"name": "PkgA2"}, headers=CSRF_HEADERS)
    assert pkg_u.status_code == 200 and pkg_u.json()["name"] == "PkgA2"
    assert client.post(f"/api/catalogues/packages/{pkg['id']}/deactivate", headers=CSRF_HEADERS).json()["is_active"] is False

    # Exercises create -> edit -> deactivate
    ex = client.post("/api/catalogues/exercises", json={"name": "SLR", "body_region": "Knee"}, headers=CSRF_HEADERS).json()
    assert client.put(f"/api/catalogues/exercises/{ex['id']}", json={"body_region": "Hip"}, headers=CSRF_HEADERS).json()["body_region"] == "Hip"
    assert client.post(f"/api/catalogues/exercises/{ex['id']}/deactivate", headers=CSRF_HEADERS).json()["is_active"] is False

    # Inventory create -> edit -> deactivate
    inv = client.post("/api/catalogues/inventory-items", json={"name": "Ice Pack", "kind": "supply", "unit": "pc", "mrp_rupees": "150.00"}, headers=CSRF_HEADERS).json()
    assert client.put(f"/api/catalogues/inventory-items/{inv['id']}", json={"mrp_rupees": "175.00"}, headers=CSRF_HEADERS).json()["mrp_paise"] == 17500
    assert client.post(f"/api/catalogues/inventory-items/{inv['id']}/deactivate", headers=CSRF_HEADERS).json()["is_active"] is False

    # Suppliers create -> edit -> deactivate
    sup = client.post("/api/catalogues/suppliers", json={"name": "MedCorp"}, headers=CSRF_HEADERS).json()
    assert client.put(f"/api/catalogues/suppliers/{sup['id']}", json={"phone": "9876543210"}, headers=CSRF_HEADERS).json()["phone"] == "9876543210"
    assert client.post(f"/api/catalogues/suppliers/{sup['id']}/deactivate", headers=CSRF_HEADERS).json()["is_active"] is False

    # Lab tests create -> edit -> deactivate
    lab = client.post("/api/catalogues/lab-tests", json={"name": "ESR", "price_rupees": "200.00", "parameters": [{"name": "ESR 1hr", "unit": "mm/hr", "sort_order": 1}]}, headers=CSRF_HEADERS).json()
    assert client.put(f"/api/catalogues/lab-tests/{lab['id']}", json={"price_rupees": "220.00"}, headers=CSRF_HEADERS).json()["price_paise"] == 22000
    assert client.post(f"/api/catalogues/lab-tests/{lab['id']}/deactivate", headers=CSRF_HEADERS).json()["is_active"] is False

    # Diagnoses, Outcome Measures, Vital Ranges, Ref Items
    diag = client.post("/api/catalogues/diagnoses", json={"name": "ACL Tear"}, headers=CSRF_HEADERS).json()
    assert client.put(f"/api/catalogues/diagnoses/{diag['id']}", json={"body_region": "Knee"}, headers=CSRF_HEADERS).json()["body_region"] == "Knee"
    assert client.post(f"/api/catalogues/diagnoses/{diag['id']}/deactivate", headers=CSRF_HEADERS).json()["is_active"] is False

    meas = client.post("/api/catalogues/outcome-measures", json={"code": "vas", "name": "VAS", "direction": "lower_better"}, headers=CSRF_HEADERS).json()
    assert client.put(f"/api/catalogues/outcome-measures/{meas['id']}", json={"unit": "cm"}, headers=CSRF_HEADERS).json()["unit"] == "cm"
    assert client.post(f"/api/catalogues/outcome-measures/{meas['id']}/deactivate", headers=CSRF_HEADERS).json()["is_active"] is False

    vr = client.post("/api/catalogues/vital-ranges", json={"vital_key": "pulse", "low": "60", "high": "100"}, headers=CSRF_HEADERS).json()
    assert Decimal(client.put(f"/api/catalogues/vital-ranges/{vr['id']}", json={"high": "105"}, headers=CSRF_HEADERS).json()["high"]) == Decimal("105")

    ref = client.post("/api/catalogues/ref-items", json={"list_key": "insurance_provider", "value": "NewIndia", "label": "New India"}, headers=CSRF_HEADERS).json()
    assert client.put(f"/api/catalogues/ref-items/{ref['id']}", json={"label": "New India Assurance"}, headers=CSRF_HEADERS).json()["label"] == "New India Assurance"
    assert client.post(f"/api/catalogues/ref-items/{ref['id']}/deactivate", headers=CSRF_HEADERS).json()["is_active"] is False

    # Confirm hard DELETE does not exist on catalogues, staff, or roles
    for path in (
        f"/api/catalogues/packages/{pkg['id']}",
        f"/api/catalogues/exercises/{ex['id']}",
        f"/api/catalogues/inventory-items/{inv['id']}",
        f"/api/catalogues/suppliers/{sup['id']}",
        f"/api/catalogues/lab-tests/{lab['id']}",
        f"/api/catalogues/diagnoses/{diag['id']}",
        f"/api/catalogues/outcome-measures/{meas['id']}",
        f"/api/catalogues/vital-ranges/{vr['id']}",
        f"/api/catalogues/ref-items/{ref['id']}",
        "/api/staff/1",
        "/api/roles/1",
    ):
        assert client.delete(path, headers=CSRF_HEADERS).status_code == 405


def test_scope_session_record_nurse_exclusions_and_admin_all(db_session: Session) -> None:
    from bootstrap import run_bootstrap

    run_bootstrap(db_session)
    now = datetime.now(timezone.utc)
    branch = db_session.scalar(select(Branch).limit(1))
    assert branch is not None

    helper = create_staff(db_session, "Helper")
    admin_st = create_staff(db_session, "Admin User")
    ther = create_staff(db_session, "Therapist Session")
    nurse = create_staff(db_session, "Nurse Excl")

    p_sess = create_patient(db_session, branch.id, helper.id, full_name="Therapist SessionRow")
    p_discharged = create_patient(db_session, branch.id, helper.id, full_name="Discharged IPD")
    p_old_ward = create_patient(db_session, branch.id, helper.id, full_name="Expired StaffWard")

    ep1 = Episode(code=next_code(db_session, "EP"), branch_id=branch.id, patient_id=p_sess.id, episode_no=1, title="E1")
    ep2 = Episode(code=next_code(db_session, "EP"), branch_id=branch.id, patient_id=p_discharged.id, episode_no=1, title="E2")
    ep3 = Episode(code=next_code(db_session, "EP"), branch_id=branch.id, patient_id=p_old_ward.id, episode_no=1, title="E3")
    db_session.add_all([ep1, ep2, ep3])
    db_session.flush()

    ap = Appointment(
        code=next_code(db_session, "AP"),
        branch_id=branch.id,
        patient_id=p_sess.id,
        episode_id=ep1.id,
        kind="session",
        staff_id=helper.id,  # appointment assigned to someone else, session row assigned to `ther`
        starts_at=now,
        ends_at=now + timedelta(minutes=45),
        location="opd",
        status="completed",
    )
    db_session.add(ap)
    db_session.flush()
    db_session.add(
        SessionRecord(
            code=next_code(db_session, "SE"),
            appointment_id=ap.id,
            episode_id=ep1.id,
            session_no=1,
            therapist_staff_id=ther.id,
            status="draft",
        )
    )

    w_cur = Ward(branch_id=branch.id, name="Cur", ward_type_value="General", is_active=True)
    w_old = Ward(branch_id=branch.id, name="Old", ward_type_value="General", is_active=True)
    db_session.add_all([w_cur, w_old])
    db_session.flush()
    b_cur = Bed(ward_id=w_cur.id, code="C1", housekeeping_status="ready", is_active=True)
    b_old = Bed(ward_id=w_old.id, code="O1", housekeeping_status="ready", is_active=True)
    db_session.add_all([b_cur, b_old])
    db_session.flush()

    adm_dis = Admission(code=next_code(db_session, "ADM"), branch_id=branch.id, patient_id=p_discharged.id, episode_id=ep2.id, ordered_by_staff_id=helper.id, admitted_at=now - timedelta(days=3), admitted_by_staff_id=helper.id, status="discharged", discharged_at=now)
    adm_old = Admission(code=next_code(db_session, "ADM"), branch_id=branch.id, patient_id=p_old_ward.id, episode_id=ep3.id, ordered_by_staff_id=helper.id, admitted_at=now - timedelta(days=1), admitted_by_staff_id=helper.id, status="active")
    db_session.add_all([adm_dis, adm_old])
    db_session.flush()
    db_session.add_all(
        [
            BedAssignment(admission_id=adm_dis.id, bed_id=b_cur.id, from_at=now - timedelta(days=3), by_staff_id=helper.id),
            BedAssignment(admission_id=adm_old.id, bed_id=b_old.id, from_at=now - timedelta(days=1), by_staff_id=helper.id),
            StaffWard(staff_id=nurse.id, ward_id=w_cur.id, from_date=date.today() - timedelta(days=2)),
            StaffWard(staff_id=nurse.id, ward_id=w_old.id, from_date=date.today() - timedelta(days=10), to_date=date.today() - timedelta(days=1)),
        ]
    )

    roles = {r.name: r for r in db_session.scalars(select(Role)).all()}
    ua_adm = UserAccount(staff_id=admin_st.id, username="adm_sc", password_hash="x", is_active=True, must_change_password=False)
    ua_th = UserAccount(staff_id=ther.id, username="th_sc", password_hash="x", is_active=True, must_change_password=False)
    ua_nu = UserAccount(staff_id=nurse.id, username="nu_sc", password_hash="x", is_active=True, must_change_password=False)
    db_session.add_all([ua_adm, ua_th, ua_nu])
    db_session.flush()
    db_session.add_all(
        [
            StaffRole(staff_id=admin_st.id, role_id=roles["Admin"].id),
            StaffRole(staff_id=ther.id, role_id=roles["Therapist"].id),
            StaffRole(staff_id=nurse.id, role_id=roles["Nurse"].id),
        ]
    )
    db_session.flush()

    ctx_adm = build_user_context(db_session, session_id=1, account=ua_adm, staff=admin_st)
    ctx_th = build_user_context(db_session, session_id=1, account=ua_th, staff=ther)
    ctx_nu = build_user_context(db_session, session_id=1, account=ua_nu, staff=nurse)

    assert set(db_session.scalars(select(Patient.id).where(visible_patient_filter(ctx_adm))).all()) == {p_sess.id, p_discharged.id, p_old_ward.id}
    assert set(db_session.scalars(select(Patient.id).where(visible_patient_filter(ctx_th))).all()) == {p_sess.id}
    assert set(db_session.scalars(select(Patient.id).where(visible_patient_filter(ctx_nu))).all()) == set()


def test_startup_refuses_behind_head_0001_explicitly(tmp_path: Path) -> None:
    behind_db = tmp_path / "behind_0001.db"
    url = f"sqlite:///{behind_db.as_posix()}"
    prev = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    try:
        cfg = make_alembic_config(url)
        command.upgrade(cfg, "0001_foundation")
    finally:
        if prev is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev

    app = create_app(url)
    with pytest.raises(RuntimeError, match="0001_foundation"):
        with TestClient(app):
            pass
