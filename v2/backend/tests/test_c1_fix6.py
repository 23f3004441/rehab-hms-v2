"""Backend tests for C-1 Fix 6 (first check-in owner_doctor creation, audit atomicity, backfill)."""
from __future__ import annotations

import shutil
from datetime import date, datetime, time, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from alembic import command
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import ensure_utc
from app.db.codes import CODE_PREFIXES, next_code
from app.db.session import create_db_engine
from app.models.clinical import Appointment, Episode, EpisodeClinician, EpisodeEvent
from app.models.enums import EpisodeClinicianRole, EpisodeStatus
from app.models.foundation import AuditLog
from app.services import episode_service
from backfill_owner_doctor import backfill_owner_doctor, main as backfill_main
from bootstrap import run_bootstrap
from create_admin import create_admin_user
from tests.conftest import CSRF_HEADERS, api_login, create_patient, make_alembic_config
from tests.test_t1_calendar_rules import _create_patient, _create_staff, _freeze_utc, _set_working_hours

IST = ZoneInfo("Asia/Kolkata")


def test_c1_fix6_checkin_creates_both_doctor_rows_audited_in_one_transaction(
    api_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    """First check-in creates assessing_doctor + owner_doctor in one transaction with audit coverage and rollback safety."""
    client, engine, _url = api_env
    mon = date(2026, 6, 8)
    _freeze_utc(monkeypatch, datetime.combine(mon, time(9, 0), tzinfo=IST).astimezone(timezone.utc))
    assert api_login(client).status_code == 200

    doc_a, _ = _create_staff(client, full_name="Dr. First Owner", username="dr_own_a", role_names=["Doctor"])
    doc_b, _ = _create_staff(client, full_name="Dr. Second Owner", username="dr_own_b", role_names=["Doctor"])
    for doc_id in (doc_a["id"], doc_b["id"]):
        _set_working_hours(
            client,
            doc_id,
            [{"weekday": 0, "start_time": "09:00", "end_time": "17:00", "valid_from": "2026-01-01"}],
        )

    # Verify rollback atomicity when audit write raises inside check-in
    pt_fail = _create_patient(client, full_name="Rollback Pt", phone="9876512901", aadhaar="2345 6789 2901")
    bk_fail = client.post(
        "/api/appointments",
        json={"patient_id": pt_fail["id"], "kind": "assessment", "staff_id": doc_a["id"], "date": mon.isoformat(), "start_time": "09:30"},
        headers=CSRF_HEADERS,
    )
    assert bk_fail.status_code == 201
    appt_fail_id = bk_fail.json()["id"]

    orig_write_audit = episode_service.write_audit

    def _boom(*_args, **_kwargs):
        raise RuntimeError("simulated audit failure")

    monkeypatch.setattr(episode_service, "write_audit", _boom)
    with pytest.raises(RuntimeError, match="simulated audit failure"):
        client.post(f"/api/appointments/{appt_fail_id}/check-in", json={}, headers=CSRF_HEADERS)
    monkeypatch.setattr(episode_service, "write_audit", orig_write_audit)

    with Session(engine) as s:
        assert s.scalar(select(Episode).where(Episode.patient_id == pt_fail["id"])) is None
        appt_fail = s.get(Appointment, appt_fail_id)
        assert appt_fail is not None and appt_fail.status == "booked"

    # Now perform real first assessment check-in
    pt = _create_patient(client, full_name="Owner Checkin Pt", phone="9876512902", aadhaar="2345 6789 2902")
    bk = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "assessment", "staff_id": doc_a["id"], "date": mon.isoformat(), "start_time": "10:30"},
        headers=CSRF_HEADERS,
    )
    assert bk.status_code == 201
    appt_id = bk.json()["id"]

    ci = client.post(f"/api/appointments/{appt_id}/check-in", json={}, headers=CSRF_HEADERS)
    assert ci.status_code == 200
    ep = ci.json()["episode"]
    assert ep is not None

    with Session(engine) as s:
        clin_rows = s.scalars(
            select(EpisodeClinician)
            .where(EpisodeClinician.episode_id == ep["id"])
            .order_by(EpisodeClinician.id.asc())
        ).all()
        assert [(r.role, r.staff_id, r.to_at) for r in clin_rows] == [
            ("assessing_doctor", doc_a["id"], None),
            ("owner_doctor", doc_a["id"], None),
        ]
        assert ensure_utc(clin_rows[0].from_at) == ensure_utc(clin_rows[1].from_at)

        audit_row = s.scalar(
            select(AuditLog).where(
                AuditLog.action == "appointment.check_in",
                AuditLog.entity_id == appt_id,
            )
        )
        assert audit_row is not None and audit_row.after_json is not None
        created_meta = audit_row.after_json.get("episode_clinicians_created", [])
        assert [(x["role"], x["staff_id"]) for x in created_meta] == [
            ("assessing_doctor", doc_a["id"]),
            ("owner_doctor", doc_a["id"]),
        ]

    # Reassign owner_doctor to doc_b, then check in doc_a on continue_open: owner_doctor must stay doc_b
    re = client.post(
        f"/api/episodes/{ep['id']}/reassign",
        json={"role": "owner_doctor", "new_staff_id": doc_b["id"], "reason": "Handover before follow-up visit."},
        headers=CSRF_HEADERS,
    )
    assert re.status_code == 200

    with Session(engine) as s:
        first_appt = s.get(Appointment, appt_id)
        assert first_appt is not None
        first_appt.status = "completed"
        s.commit()

    bk2 = client.post(
        "/api/appointments",
        json={"patient_id": pt["id"], "kind": "reconsultation", "staff_id": doc_a["id"], "date": mon.isoformat(), "start_time": "11:30"},
        headers=CSRF_HEADERS,
    )
    assert bk2.status_code == 201
    ci2 = client.post(
        f"/api/appointments/{bk2.json()['id']}/check-in",
        json={"episode_choice": "continue_open"},
        headers=CSRF_HEADERS,
    )
    assert ci2.status_code == 200
    roles_after = {c["role"]: c["staff_id"] for c in ci2.json()["episode"]["clinicians"]}
    assert roles_after == {"assessing_doctor": doc_a["id"], "owner_doctor": doc_b["id"]}


def test_c1_fix6_backfill_owner_doctor_idempotent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Backfill script adds missing owner_doctor for pre-fix episodes and changes zero rows on re-run."""
    db_file = tmp_path / "backfill_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    cfg = make_alembic_config(db_url)
    command.upgrade(cfg, "head")
    engine = create_db_engine(db_url)

    try:
        with Session(bind=engine) as session:
            with session.begin():
                branch = run_bootstrap(session)
                adm, _u = create_admin_user(session, username="admin", password="AdminPass!123", full_name="Admin")
                pt1 = create_patient(session, branch_id=branch.id, full_name="Legacy One")
                pt2 = create_patient(session, branch_id=branch.id, full_name="Already Owned")

                now = datetime(2026, 6, 8, 4, 0, tzinfo=timezone.utc)
                ep_legacy = Episode(
                    code=next_code(session, CODE_PREFIXES["episode"]),
                    branch_id=branch.id,
                    patient_id=pt1.id,
                    episode_no=1,
                    title="Legacy Episode",
                    status=EpisodeStatus.OPEN.value,
                    opened_at=now,
                    created_by_staff_id=adm.id,
                    updated_by_staff_id=adm.id,
                )
                ep_owned = Episode(
                    code=next_code(session, CODE_PREFIXES["episode"]),
                    branch_id=branch.id,
                    patient_id=pt2.id,
                    episode_no=1,
                    title="Owned Episode",
                    status=EpisodeStatus.OPEN.value,
                    opened_at=now,
                    created_by_staff_id=adm.id,
                    updated_by_staff_id=adm.id,
                )
                session.add_all([ep_legacy, ep_owned])
                session.flush()
                session.add_all(
                    [
                        EpisodeEvent(
                            episode_id=ep_legacy.id,
                            event="opened",
                            at=now,
                            by_staff_id=adm.id,
                            created_by_staff_id=adm.id,
                        ),
                        EpisodeClinician(
                            episode_id=ep_legacy.id,
                            staff_id=adm.id,
                            role=EpisodeClinicianRole.ASSESSING_DOCTOR.value,
                            from_at=now,
                            to_at=None,
                            created_by_staff_id=adm.id,
                            updated_by_staff_id=adm.id,
                        ),
                        EpisodeClinician(
                            episode_id=ep_owned.id,
                            staff_id=adm.id,
                            role=EpisodeClinicianRole.ASSESSING_DOCTOR.value,
                            from_at=now,
                            to_at=None,
                            created_by_staff_id=adm.id,
                            updated_by_staff_id=adm.id,
                        ),
                        EpisodeClinician(
                            episode_id=ep_owned.id,
                            staff_id=adm.id,
                            role=EpisodeClinicianRole.OWNER_DOCTOR.value,
                            from_at=now,
                            to_at=None,
                            created_by_staff_id=adm.id,
                            updated_by_staff_id=adm.id,
                        ),
                    ]
                )
                ep_legacy_id = ep_legacy.id
                ep_owned_id = ep_owned.id
                adm_id = adm.id

        assert backfill_main(["--database-url", db_url]) == 0
        out1 = capsys.readouterr().out
        assert "1 episode(s)" in out1

        with Session(bind=engine) as session:
            legacy_rows = session.scalars(
                select(EpisodeClinician)
                .where(EpisodeClinician.episode_id == ep_legacy_id)
                .order_by(EpisodeClinician.id.asc())
            ).all()
            assert [(r.role, r.staff_id, r.to_at) for r in legacy_rows] == [
                ("assessing_doctor", adm_id, None),
                ("owner_doctor", adm_id, None),
            ]
            assert ensure_utc(legacy_rows[0].from_at) == ensure_utc(legacy_rows[1].from_at)

            owned_owners = session.scalars(
                select(EpisodeClinician).where(
                    EpisodeClinician.episode_id == ep_owned_id,
                    EpisodeClinician.role == EpisodeClinicianRole.OWNER_DOCTOR.value,
                )
            ).all()
            assert len(owned_owners) == 1

            assert backfill_owner_doctor(session) == 0

        assert backfill_main(["--database-url", db_url]) == 0
        out2 = capsys.readouterr().out
        assert "0 episode(s)" in out2
    finally:
        engine.dispose()
        shutil.rmtree(tmp_path, ignore_errors=True)
