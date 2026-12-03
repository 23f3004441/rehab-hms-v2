"""Permission engine, menu calculation, role lock, scope helper, and break-glass tests."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import build_user_context
from app.core.scope import visible_patient_filter
from app.db.codes import next_code
from app.models.care_plan import SessionRecord
from app.models.clinical import Appointment, Episode, EpisodeClinician, Vitals
from app.models.foundation import AuditLog, Branch, Permission, Role, RolePermission, Staff, StaffRole, UserAccount
from app.models.inpatient import Admission, Bed, BedAssignment, StaffWard, Ward
from app.models.patients import Patient
from tests.conftest import CSRF_HEADERS, api_login, create_branch, create_patient, create_staff


def _create_user_with_roles(
    client,
    *,
    username: str,
    full_name: str,
    role_names: list[str],
):
    roles_res = client.get("/api/roles")
    assert roles_res.status_code == 200
    role_map = {r["name"]: r["id"] for r in roles_res.json()}
    res = client.post(
        "/api/staff",
        json={
            "full_name": full_name,
            "username": username,
            "role_ids": [role_map[n] for n in role_names],
        },
        headers=CSRF_HEADERS,
    )
    assert res.status_code == 201
    return res.json()["staff"], res.json()["temporary_password"]


def test_menu_computation_per_default_role_and_403_no_leak(api_env) -> None:
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    expected_menus = {
        "Admin": ["Home", "Patients", "Calendar", "Inpatient", "Billing", "Pharmacy", "Lab", "Reports", "Admin"],
        "Doctor": ["Home", "Patients", "Calendar", "Pharmacy", "Lab"],
        "Therapist": ["Home", "Patients"],
        "Nurse": ["Home", "Patients", "Calendar", "Inpatient"],
        "Reception": ["Home", "Patients", "Calendar", "Inpatient", "Billing"],
        "Pharmacist": ["Home", "Pharmacy"],
        "Lab technician": ["Home", "Lab"],
    }

    for idx, (role_name, expected) in enumerate(expected_menus.items()):
        assert api_login(client).status_code == 200
        staff_out, temp_pw = _create_user_with_roles(
            client,
            username=f"user_role_{idx}",
            full_name=f"Role User {chr(65 + idx)}",
            role_names=[role_name],
        )
        assert staff_out["id"] > 0
        assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
        assert api_login(client, f"user_role_{idx}", temp_pw).status_code == 200
        changed = client.post(
            "/api/auth/change-password",
            json={"current_password": temp_pw, "new_password": f"Password!{idx}"},
            headers=CSRF_HEADERS,
        )
        assert changed.status_code == 200
        assert changed.json()["menu"] == expected

        if role_name != "Admin":
            denied = client.get("/api/settings")
            assert denied.status_code == 403
            assert denied.json()["error"]["code"] == "PERMISSION_DENIED"
            assert "episode_window_days" not in denied.text


def test_permission_hierarchy_inactive_role_and_admin_lock(api_env) -> None:
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    # Admin role permissions cannot be edited or role deactivated
    roles = client.get("/api/roles").json()
    admin_role = next(r for r in roles if r["name"] == "Admin")
    edit_admin = client.put(
        f"/api/roles/{admin_role['id']}/permissions",
        json={"grants": [{"permission_key": "admin", "level": "view"}]},
        headers=CSRF_HEADERS,
    )
    assert edit_admin.status_code == 409
    assert edit_admin.json()["error"]["code"] == "ADMIN_ROLE_LOCKED"

    # Custom role + Doctor -> highest level wins; deactivating custom role removes its grant
    custom = client.post("/api/roles", json={"name": "ViewerPlus", "description": "Reports viewer"}, headers=CSRF_HEADERS)
    assert custom.status_code == 201
    custom_id = custom.json()["id"]
    put_perm = client.put(
        f"/api/roles/{custom_id}/permissions",
        json={
            "grants": [
                {"permission_key": "reports", "level": "edit"},
                {"permission_key": "admin", "level": "view"},
            ]
        },
        headers=CSRF_HEADERS,
    )
    assert put_perm.status_code == 200

    doctor_staff, temp_pw = _create_user_with_roles(
        client,
        username="dr_multi",
        full_name="Dr Multi Role",
        role_names=["Doctor", "ViewerPlus"],
    )

    with Session(bind=engine) as sess:
        acct = sess.scalar(select(UserAccount).where(UserAccount.staff_id == doctor_staff["id"]))
        st = sess.get(Staff, doctor_staff["id"])
        assert acct is not None and st is not None
        ctx = build_user_context(sess, session_id=1, account=acct, staff=st)
        # Doctor gives assessment=edit, ViewerPlus gives reports=edit & admin=view
        assert ctx.permissions["assessment"] == "edit"
        assert ctx.permissions["reports"] == "edit"
        assert ctx.permissions["admin"] == "view"

    # Cannot deactivate a role while staff are assigned to it
    deact_busy = client.post(f"/api/roles/{custom_id}/deactivate", headers=CSRF_HEADERS)
    assert deact_busy.status_code == 409
    assert deact_busy.json()["error"]["code"] == "ROLE_HAS_STAFF"

    # Deactivate role directly via DB -> inactive role grants nothing
    with Session(bind=engine) as sess:
        with sess.begin():
            r_obj = sess.get(Role, custom_id)
            assert r_obj is not None
            r_obj.is_active = False

        acct = sess.scalar(select(UserAccount).where(UserAccount.staff_id == doctor_staff["id"]))
        st = sess.get(Staff, doctor_staff["id"])
        assert acct is not None and st is not None
        ctx2 = build_user_context(sess, session_id=1, account=acct, staff=st)
        assert "reports" not in ctx2.permissions
        assert "admin" not in ctx2.permissions
        assert ctx2.permissions["assessment"] == "edit"


def _build_scope_fixture(sess: Session):
    now = datetime.now(timezone.utc)
    branch = sess.scalar(select(Branch).limit(1))
    assert branch is not None
    admin_st = create_staff(sess, "Admin Helper")

    doc = create_staff(sess, "Dr Scope")
    ther = create_staff(sess, "Therapist Scope")
    nurse = create_staff(sess, "Nurse Scope")
    recep = create_staff(sess, "Reception Scope")
    pharm = create_staff(sess, "Pharmacist Scope")
    labt = create_staff(sess, "Lab Tech Scope")
    multi = create_staff(sess, "Dr Therapist Scope")
    see_all_st = create_staff(sess, "Director Scope")

    # 6 distinct patients:
    p_doc = create_patient(sess, branch.id, admin_st.id, full_name="Patient Doctor")
    p_doc_expired = create_patient(sess, branch.id, admin_st.id, full_name="Patient Doctor Expired")
    p_ther_appt = create_patient(sess, branch.id, admin_st.id, full_name="Patient Therapist Appt")
    p_ther_clin = create_patient(sess, branch.id, admin_st.id, full_name="Patient Therapist Clin")
    p_nurse_ward = create_patient(sess, branch.id, admin_st.id, full_name="Patient Nurse Ward")
    p_nurse_vitals = create_patient(sess, branch.id, admin_st.id, full_name="Patient Nurse Vitals")
    p_other = create_patient(sess, branch.id, admin_st.id, full_name="Patient Unassigned")

    # Episodes
    ep_doc = Episode(code=next_code(sess, "EP"), branch_id=branch.id, patient_id=p_doc.id, episode_no=1, title="Doc")
    ep_doc_exp = Episode(code=next_code(sess, "EP"), branch_id=branch.id, patient_id=p_doc_expired.id, episode_no=1, title="Exp")
    ep_ther_c = Episode(code=next_code(sess, "EP"), branch_id=branch.id, patient_id=p_ther_clin.id, episode_no=1, title="TC")
    ep_nurse_w = Episode(code=next_code(sess, "EP"), branch_id=branch.id, patient_id=p_nurse_ward.id, episode_no=1, title="NW")
    ep_other = Episode(code=next_code(sess, "EP"), branch_id=branch.id, patient_id=p_other.id, episode_no=1, title="Other")
    sess.add_all([ep_doc, ep_doc_exp, ep_ther_c, ep_nurse_w, ep_other])
    sess.flush()

    sess.add_all(
        [
            EpisodeClinician(episode_id=ep_doc.id, staff_id=doc.id, role="assessing_doctor", from_at=now - timedelta(days=1)),
            EpisodeClinician(episode_id=ep_doc_exp.id, staff_id=doc.id, role="owner_doctor", from_at=now - timedelta(days=10), to_at=now - timedelta(days=1)),
            EpisodeClinician(episode_id=ep_ther_c.id, staff_id=ther.id, role="treating_therapist", from_at=now - timedelta(days=1)),
            EpisodeClinician(episode_id=ep_doc.id, staff_id=multi.id, role="owner_doctor", from_at=now - timedelta(days=1)),
            EpisodeClinician(episode_id=ep_ther_c.id, staff_id=multi.id, role="treating_therapist", from_at=now - timedelta(days=1)),
            # Note: treating_therapist row on p_ther_clin does NOT grant Doctor scope
            EpisodeClinician(episode_id=ep_ther_c.id, staff_id=doc.id, role="treating_therapist", from_at=now - timedelta(days=1)),
        ]
    )

    # Therapist session appointment
    sess.add(
        Appointment(
            code=next_code(sess, "AP"),
            branch_id=branch.id,
            patient_id=p_ther_appt.id,
            kind="session",
            staff_id=ther.id,
            starts_at=now + timedelta(hours=1),
            ends_at=now + timedelta(hours=2),
            location="opd",
            status="booked",
        )
    )
    # Nurse vitals appointment + ward admission
    sess.add(
        Appointment(
            code=next_code(sess, "AP"),
            branch_id=branch.id,
            patient_id=p_nurse_vitals.id,
            kind="assessment",
            staff_id=nurse.id,
            starts_at=now + timedelta(hours=3),
            ends_at=now + timedelta(hours=4),
            location="opd",
            status="booked",
        )
    )

    ward = Ward(branch_id=branch.id, name="Neuro Ward", ward_type_value="General", is_active=True)
    sess.add(ward)
    sess.flush()
    bed = Bed(ward_id=ward.id, code="N-01", housekeeping_status="ready", is_active=True)
    sess.add(bed)
    sess.flush()
    adm = Admission(
        code=next_code(sess, "ADM"),
        branch_id=branch.id,
        patient_id=p_nurse_ward.id,
        episode_id=ep_nurse_w.id,
        ordered_by_staff_id=doc.id,
        admitted_at=now - timedelta(days=2),
        admitted_by_staff_id=admin_st.id,
        status="active",
    )
    sess.add(adm)
    sess.flush()
    sess.add(BedAssignment(admission_id=adm.id, bed_id=bed.id, from_at=now - timedelta(days=2), by_staff_id=admin_st.id))
    sess.add(StaffWard(staff_id=nurse.id, ward_id=ward.id, from_date=date.today() - timedelta(days=5)))

    roles_by_name = {r.name: r for r in sess.scalars(select(Role)).all()}
    see_all_role = Role(name="DirectorSeeAll", description="Custom see_all", is_system=False, is_active=True)
    sess.add(see_all_role)
    sess.flush()
    perm_see_all = sess.scalar(select(Permission).where(Permission.key == "patients.see_all"))
    assert perm_see_all is not None
    sess.add(RolePermission(role_id=see_all_role.id, permission_id=perm_see_all.id, level="yes"))

    def _acct(st: Staff, uname: str, rnames: list[str]) -> UserAccount:
        ua = UserAccount(staff_id=st.id, username=uname, password_hash="x", is_active=True, must_change_password=False)
        sess.add(ua)
        sess.flush()
        for rn in rnames:
            r = roles_by_name[rn] if rn in roles_by_name else see_all_role
            sess.add(StaffRole(staff_id=st.id, role_id=r.id))
        return ua

    accts = {
        "doctor": (_acct(doc, "sc_doc", ["Doctor"]), doc),
        "therapist": (_acct(ther, "sc_ther", ["Therapist"]), ther),
        "nurse": (_acct(nurse, "sc_nurse", ["Nurse"]), nurse),
        "reception": (_acct(recep, "sc_recep", ["Reception"]), recep),
        "pharmacist": (_acct(pharm, "sc_pharm", ["Pharmacist"]), pharm),
        "lab": (_acct(labt, "sc_lab", ["Lab technician"]), labt),
        "multi": (_acct(multi, "sc_multi", ["Doctor", "Therapist"]), multi),
        "see_all": (_acct(see_all_st, "sc_dir", ["DirectorSeeAll"]), see_all_st),
    }
    sess.flush()
    return accts, {
        "doc": p_doc.id,
        "doc_exp": p_doc_expired.id,
        "ther_appt": p_ther_appt.id,
        "ther_clin": p_ther_clin.id,
        "nurse_ward": p_nurse_ward.id,
        "nurse_vitals": p_nurse_vitals.id,
        "other": p_other.id,
    }


def test_scope_helper_rules_a_to_g_and_union(db_session: Session) -> None:
    from bootstrap import run_bootstrap

    run_bootstrap(db_session)
    accts, pids = _build_scope_fixture(db_session)
    all_pids = set(pids.values())

    def _visible(key: str) -> set[int]:
        acct, st = accts[key]
        ctx = build_user_context(db_session, session_id=1, account=acct, staff=st)
        return set(db_session.scalars(select(Patient.id).where(visible_patient_filter(ctx))).all())

    assert _visible("see_all") == all_pids
    assert _visible("reception") == all_pids
    assert _visible("doctor") == {pids["doc"]}
    assert _visible("therapist") == {pids["ther_appt"], pids["ther_clin"]}
    assert _visible("nurse") == {pids["nurse_ward"], pids["nurse_vitals"]}
    assert _visible("pharmacist") == set()
    assert _visible("lab") == set()
    assert _visible("multi") == {pids["doc"], pids["ther_clin"]}


def test_break_glass_endpoint_audit_single_patient_and_30min_expiry(api_env) -> None:
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    # Create a custom role with Doctor + patients.break_glass
    bg_role = client.post("/api/roles", json={"name": "BreakGlassRole"}, headers=CSRF_HEADERS).json()
    client.put(
        f"/api/roles/{bg_role['id']}/permissions",
        json={"grants": [{"permission_key": "patients.break_glass", "level": "yes"}]},
        headers=CSRF_HEADERS,
    )
    doc_staff, temp_pw = _create_user_with_roles(
        client,
        username="dr_bg",
        full_name="Dr Break Glass",
        role_names=["Doctor", "BreakGlassRole"],
    )

    with Session(bind=engine) as sess:
        with sess.begin():
            branch = sess.scalar(select(Branch).limit(1))
            assert branch is not None
            p1 = create_patient(sess, branch.id, doc_staff["id"], full_name="Emergency Patient 1")
            p2 = create_patient(sess, branch.id, doc_staff["id"], full_name="Emergency Patient 2")
            p1_id, p2_id = p1.id, p2.id

    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
    assert api_login(client, "dr_bg", temp_pw).status_code == 200
    assert (
        client.post(
            "/api/auth/change-password",
            json={"current_password": temp_pw, "new_password": "BgPassword!1"},
            headers=CSRF_HEADERS,
        ).status_code
        == 200
    )

    # Short reason rejected
    bad_bg = client.post(
        f"/api/patients/{p1_id}/break-glass",
        json={"reason": "too short"},
        headers=CSRF_HEADERS,
    )
    assert bad_bg.status_code == 422

    # Valid reason grants access ONLY to p1
    ok_bg = client.post(
        f"/api/patients/{p1_id}/break-glass",
        json={"reason": "Patient collapsed in reception emergency bay"},
        headers=CSRF_HEADERS,
    )
    assert ok_bg.status_code == 200
    assert ok_bg.json()["patient_id"] == p1_id

    with Session(bind=engine) as sess:
        acct = sess.scalar(select(UserAccount).where(UserAccount.staff_id == doc_staff["id"]))
        st = sess.get(Staff, doc_staff["id"])
        assert acct is not None and st is not None
        ctx = build_user_context(sess, session_id=1, account=acct, staff=st)
        visible = set(sess.scalars(select(Patient.id).where(visible_patient_filter(ctx))).all())
        assert visible == {p1_id}
        assert p2_id not in visible

        # Verify break_glass audit row was written
        audit_row = sess.scalar(
            select(AuditLog).where(
                AuditLog.action == "break_glass",
                AuditLog.staff_id == doc_staff["id"],
                AuditLog.patient_id == p1_id,
            )
        )
        assert audit_row is not None

        # Simulate 31 minutes later by inserting a standalone AuditLog row 31 minutes ago for p2.
        # (audit_log triggers forbid updating existing rows.)
    with Session(bind=engine) as sess2:
        with sess2.begin():
            sess2.add(
                AuditLog(
                    at=datetime.now(timezone.utc) - timedelta(minutes=31),
                    staff_id=doc_staff["id"],
                    user_account_id=acct.id,
                    branch_id=ctx.branch_id,
                    action="break_glass",
                    entity_type="patient",
                    entity_id=p2_id,
                    patient_id=p2_id,
                    reason="Expired break-glass check",
                )
            )
    with Session(bind=engine) as sess3:
        acct3 = sess3.scalar(select(UserAccount).where(UserAccount.staff_id == doc_staff["id"]))
        st3 = sess3.get(Staff, doc_staff["id"])
        assert acct3 is not None and st3 is not None
        ctx3 = build_user_context(sess3, session_id=1, account=acct3, staff=st3)
        visible_after_expiry_check = set(sess3.scalars(select(Patient.id).where(visible_patient_filter(ctx3))).all())
        assert visible_after_expiry_check == {p1_id}
