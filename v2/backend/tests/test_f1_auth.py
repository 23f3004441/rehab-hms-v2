"""Foundation F-1 authentication, cookie flags, CSRF, lockout, and session lifecycle tests."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import SESSION_COOKIE_NAME, utc_now
from app.models.enums import StaffStatus
from app.models.foundation import AuthSession, Staff, UserAccount
from tests.conftest import CSRF_HEADERS, api_login


def test_login_success_case_insensitive_and_cookie_flags(api_env) -> None:
    client, _engine, _url = api_env
    res = client.post(
        "/api/auth/login",
        json={"username": "ADMIN", "password": "AdminPass!123"},
        headers=CSRF_HEADERS,
    )
    assert res.status_code == 200
    body = res.json()
    assert body["username"] == "admin"
    assert "Admin" in [r["name"] for r in body["roles"]]
    assert "Admin" in body["menu"]

    set_cookie = res.headers.get("set-cookie", "")
    assert f"{SESSION_COOKIE_NAME}=" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "SameSite=lax" in set_cookie or "SameSite=Lax" in set_cookie


def test_login_unknown_user_and_wrong_password_identical_message(api_env) -> None:
    client, _engine, _url = api_env
    unknown = api_login(client, "does_not_exist", "WrongPass!123")
    wrong_pw = api_login(client, "admin", "WrongPass!123")

    assert unknown.status_code == 401
    assert wrong_pw.status_code == 401
    assert unknown.json() == wrong_pw.json()
    assert unknown.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_login_lockout_after_5_failures_and_expiry(api_env) -> None:
    client, engine, _url = api_env
    for _ in range(5):
        r = api_login(client, "admin", "BadPassword")
        assert r.status_code == 401

    # 6th attempt must fail even with the correct password
    locked = api_login(client, "admin", "AdminPass!123")
    assert locked.status_code == 403
    assert locked.json()["error"]["code"] == "ACCOUNT_LOCKED"

    # Simulate lockout expiration in DB
    with Session(bind=engine) as sess:
        with sess.begin():
            acct = sess.scalar(select(UserAccount).where(UserAccount.username == "admin"))
            assert acct is not None
            acct.locked_until = utc_now() - timedelta(seconds=1)

    ok = api_login(client, "admin", "AdminPass!123")
    assert ok.status_code == 200
    with Session(bind=engine) as sess:
        acct = sess.scalar(select(UserAccount).where(UserAccount.username == "admin"))
        assert acct is not None
        assert acct.failed_attempts == 0
        assert acct.locked_until is None


def test_csrf_rejection_rules(api_env) -> None:
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    # Missing X-Requested-With
    r1 = client.post("/api/auth/logout", headers={"Origin": "http://testserver"})
    assert r1.status_code == 403
    assert r1.json()["error"]["code"] == "CSRF_FAILED"

    # Wrong X-Requested-With
    r2 = client.post("/api/auth/logout", headers={"X-Requested-With": "other", "Origin": "http://testserver"})
    assert r2.status_code == 403

    # Missing Origin and Referer
    r3 = client.post("/api/auth/logout", headers={"X-Requested-With": "hospai"})
    assert r3.status_code == 403

    # Cross-origin Origin
    r4 = client.post(
        "/api/auth/logout",
        headers={"X-Requested-With": "hospai", "Origin": "https://evil.example"},
    )
    assert r4.status_code == 403


def test_must_change_password_gate_and_change_rules(api_env) -> None:
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200

    created = client.post(
        "/api/staff",
        json={"full_name": "Nurse Maya", "username": "maya", "role_ids": []},
        headers=CSRF_HEADERS,
    )
    assert created.status_code == 201
    temp_pw = created.json()["temporary_password"]

    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
    login_maya = api_login(client, "maya", temp_pw)
    assert login_maya.status_code == 200
    assert login_maya.json()["must_change_password"] is True
    assert login_maya.json()["menu"] == []

    # Blocked from normal APIs until password changed
    blocked = client.get("/api/settings")
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "PASSWORD_CHANGE_REQUIRED"

    # Rejects short or username-matching password
    short = client.post(
        "/api/auth/change-password",
        json={"current_password": temp_pw, "new_password": "short"},
        headers=CSRF_HEADERS,
    )
    assert short.status_code == 422

    same_user = client.post(
        "/api/auth/change-password",
        json={"current_password": temp_pw, "new_password": "maya1234"[:4] if False else "MayaMaya"[:4]},
        headers=CSRF_HEADERS,
    )
    assert same_user.status_code == 422

    same_exact = client.post(
        "/api/auth/change-password",
        json={"current_password": temp_pw, "new_password": "maya"},
        headers=CSRF_HEADERS,
    )
    assert same_exact.status_code == 422

    # Wrong current password
    wrong_cur = client.post(
        "/api/auth/change-password",
        json={"current_password": "WrongOldPassword", "new_password": "StrongNewPassword1"},
        headers=CSRF_HEADERS,
    )
    assert wrong_cur.status_code == 401

    # Valid change clears gate
    changed = client.post(
        "/api/auth/change-password",
        json={"current_password": temp_pw, "new_password": "StrongNewPassword1"},
        headers=CSRF_HEADERS,
    )
    assert changed.status_code == 200
    assert changed.json()["must_change_password"] is False
    assert changed.json()["menu"] == ["Home"]


def test_session_logout_logout_all_expired_and_deactivated_user(api_env) -> None:
    client, engine, _url = api_env
    assert api_login(client).status_code == 200
    assert client.get("/api/me").status_code == 200

    # Logout revokes current session
    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
    assert client.get("/api/me").status_code == 401

    # Login again twice -> logout-all revokes all sessions
    assert api_login(client).status_code == 200
    tok1 = client.cookies.get(SESSION_COOKIE_NAME)
    assert api_login(client).status_code == 200
    tok2 = client.cookies.get(SESSION_COOKIE_NAME)
    assert tok1 and tok2 and tok1 != tok2

    assert client.post("/api/auth/logout-all", headers=CSRF_HEADERS).status_code == 200
    client.cookies.clear()
    assert client.get("/api/me", headers={"Cookie": f"{SESSION_COOKIE_NAME}={tok1}"}).status_code == 401
    assert client.get("/api/me", headers={"Cookie": f"{SESSION_COOKIE_NAME}={tok2}"}).status_code == 401

    # Expired session rejected
    assert api_login(client).status_code == 200
    with Session(bind=engine) as sess:
        with sess.begin():
            for s in sess.scalars(select(AuthSession).where(AuthSession.revoked_at.is_(None))).all():
                s.issued_at = utc_now() - timedelta(hours=13)
                s.expires_at = utc_now() - timedelta(minutes=1)
    exp = client.get("/api/me")
    assert exp.status_code == 401
    assert exp.json()["error"]["code"] == "SESSION_EXPIRED"

    # Deactivated user rejected immediately even with active session
    assert api_login(client).status_code == 200
    with Session(bind=engine) as sess:
        with sess.begin():
            st = sess.scalar(select(Staff).where(Staff.full_name == "System Admin"))
            assert st is not None
            st.status = StaffStatus.INACTIVE.value
    deact = client.get("/api/me")
    assert deact.status_code == 401
    assert deact.json()["error"]["code"] == "STAFF_INACTIVE"
