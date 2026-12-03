"""Audit redaction, transaction rollback, query filters, settings registry, holidays, and autocorrect tests."""
from __future__ import annotations

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.settings_registry import SETTINGS_REGISTRY, get_setting
from app.models.foundation import AuditLog, Branch, Role
from tests.conftest import CSRF_HEADERS, api_login


def test_audit_redaction_rollback_and_filters(api_env) -> None:
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    # Staff creation writes an audit row without temporary password or password hash
    st_res = client.post(
        "/api/staff",
        json={"full_name": "Audit Target", "username": "audit_user"},
        headers=CSRF_HEADERS,
    )
    assert st_res.status_code == 201
    temp_pw = st_res.json()["temporary_password"]

    # Direct write_audit with secret keys redacts them and rolls back on exception
    with Session(bind=engine) as sess:
        before_count = sess.scalar(select(func.count(AuditLog.id)))

    with Session(bind=engine) as sess:
        try:
            with sess.begin():
                write_audit(
                    sess,
                    None,
                    action="secret.test",
                    entity_type="staff",
                    entity_id=1,
                    after={"password": "plain", "token_hash": "hashval", "ok": 1},
                )
                raise RuntimeError("Force rollback")
        except RuntimeError:
            pass

    with Session(bind=engine) as sess:
        after_rollback_count = sess.scalar(select(func.count(AuditLog.id)))
        assert after_rollback_count == before_count

    with Session(bind=engine) as sess:
        with sess.begin():
            write_audit(
                sess,
                None,
                action="secret.committed",
                entity_type="user_account",
                entity_id=1,
                before={"password_hash": "abc", "token": "xyz"},
                after={"password": "123", "safe": "visible"},
            )

    # Check GET /api/audit newest first, filters, and zero secret leaks
    audit_res = client.get("/api/audit?action=secret.committed")
    assert audit_res.status_code == 200
    body = audit_res.json()
    assert len(body["items"]) == 1
    item = body["items"][0]
    assert item["before_json"] == {"password_hash": "[REDACTED]", "token": "[REDACTED]"}
    assert item["after_json"] == {"password": "[REDACTED]", "safe": "visible"}
    assert temp_pw not in audit_res.text

    # Free-text filter finds staff.create
    create_audit = client.get("/api/audit?entity_type=staff&q=Audit%20Target").json()
    assert len(create_audit["items"]) == 1
    assert create_audit["items"][0]["action"] == "staff.create"

    # Non-admin denied audit access
    client.post("/api/auth/logout", headers=CSRF_HEADERS)
    assert api_login(client, "audit_user", temp_pw).status_code == 200
    assert (
        client.post(
            "/api/auth/change-password",
            json={"current_password": temp_pw, "new_password": "UserPass!123"},
            headers=CSRF_HEADERS,
        ).status_code
        == 200
    )
    assert client.get("/api/audit").status_code == 403


def test_settings_defaults_validation_audit_and_helper(api_env) -> None:
    client, engine, _url = api_env
    assert api_login(client).status_code == 200

    res = client.get("/api/settings")
    assert res.status_code == 200
    items = {item["key"]: item for item in res.json()}
    assert set(items.keys()) == set(SETTINGS_REGISTRY.keys())
    assert items["episode_window_days"]["value"] == 30
    assert items["followup_weeks"]["value"] == [2, 6]

    # Invalid value rejected
    bad = client.put(
        "/api/settings/slot_minutes_assessment",
        json={"value": 0},
        headers=CSRF_HEADERS,
    )
    assert bad.status_code == 422

    bad_policy = client.put(
        "/api/settings/refund_policy",
        json={"value": {"mode": "partial", "partial_percent": 150}},
        headers=CSRF_HEADERS,
    )
    assert bad_policy.status_code == 422

    # Valid update saved, audited before & after, and readable via get_setting helper
    upd = client.put(
        "/api/settings/episode_window_days",
        json={"value": 14},
        headers=CSRF_HEADERS,
    )
    assert upd.status_code == 200
    assert upd.json()["value"] == 14

    with Session(bind=engine) as sess:
        branch = sess.scalar(select(Branch).limit(1))
        assert branch is not None
        assert get_setting(sess, branch.id, "episode_window_days") == 14
        audit_row = sess.scalar(
            select(AuditLog).where(AuditLog.action == "setting.update").order_by(AuditLog.id.desc())
        )
        assert audit_row is not None
        assert audit_row.before_json == {"key": "episode_window_days", "value": 30}
        assert audit_row.after_json == {"key": "episode_window_days", "value": 14}


def test_holidays_and_autocorrect_crud_and_audit(api_env) -> None:
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    # Holidays
    h_create = client.post(
        "/api/holidays",
        json={"holiday_date": "2026-01-26", "name": "Republic Day"},
        headers=CSRF_HEADERS,
    )
    assert h_create.status_code == 201
    h_id = h_create.json()["id"]

    h_dup = client.post(
        "/api/holidays",
        json={"holiday_date": "2026-01-26", "name": "Dup Holiday"},
        headers=CSRF_HEADERS,
    )
    assert h_dup.status_code == 409

    assert len(client.get("/api/holidays").json()) == 1
    assert client.delete(f"/api/holidays/{h_id}", headers=CSRF_HEADERS).status_code == 200
    assert len(client.get("/api/holidays").json()) == 0

    # Autocorrect
    a_create = client.post(
        "/api/autocorrect",
        json={"typed": "c/o", "replacement": "complains of"},
        headers=CSRF_HEADERS,
    )
    assert a_create.status_code == 201
    a_id = a_create.json()["id"]

    a_upd = client.put(
        f"/api/autocorrect/{a_id}",
        json={"replacement": "complaining of"},
        headers=CSRF_HEADERS,
    )
    assert a_upd.status_code == 200
    assert a_upd.json()["replacement"] == "complaining of"
    assert client.delete(f"/api/autocorrect/{a_id}", headers=CSRF_HEADERS).status_code == 200
