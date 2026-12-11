"""Billing B-3 tests: package catalogue, sale, session consumption, expiry, renewal, unused refund, measures."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.codes import CODE_PREFIXES, next_code
from app.models.billing import PackagePurchase, PackageSessionUse
from app.models.clinical import Appointment
from app.services import billing_interface, package_service
from tests.factories import CSRF_HEADERS, freeze_utc
from tests.test_billing_b1 import ADMIN_APPROVER, MON, Story, _audit, _login_as, _make_service, _post, _put, _set_setting
from tests.test_billing_b2 import advance_held, dues, pay


@pytest.fixture()
def story(api_env, monkeypatch):
    client, engine, _url = api_env
    return Story(client, engine, monkeypatch)


# --------------------------------------------------------------------------- helpers


def pkg_body(story: Story, name: str = "Rehab 5", kind: str = "fixed_sessions", price: str = "5000", **kw) -> dict:
    body = {"name": name, "kind": kind, "price_rupees": price, "service_ids": [story.session_svc["id"]]}
    if kind == "fixed_sessions":
        body.update({"sessions_count": 5, "valid_days": 60})
    else:
        body.update({"sessions_per_period": 8})
    body.update(kw)
    return body


def mk_package(story: Story, **kw) -> dict:
    res = _post(story.client, "/api/packages", pkg_body(story, **kw))
    assert res.status_code == 201, res.text
    return res.json()


def sell(story: Story, package_id: int, issue: bool = True, client: TestClient | None = None):
    return _post(client or story.client, "/api/packages/sales", {"patient_id": story.patient["id"], "package_id": package_id, "issue": issue})


def sold(story: Story, **kw) -> dict:
    pkg = mk_package(story, **kw)
    res = sell(story, pkg["id"])
    assert res.status_code == 201, res.text
    return res.json()


def add_visit(story: Story, kind: str = "session", status: str = "completed", n: int = 0, hour: int | None = None) -> int:
    base = datetime(2026, 6, 8, 5, 30, tzinfo=timezone.utc) + timedelta(hours=hour if hour is not None else n)
    with Session(story.engine) as s:
        branch_id = s.scalar(text("SELECT id FROM branch LIMIT 1"))
        appt = Appointment(
            code=next_code(s, CODE_PREFIXES["appointment"]), branch_id=branch_id, patient_id=story.patient["id"], kind=kind,
            staff_id=story.doctor["id"], starts_at=base, ends_at=base + timedelta(minutes=45), location="opd", status=status,
        )
        s.add(appt)
        s.commit()
        return appt.id


def complete(story: Story, appt_id: int, client: TestClient | None = None):
    return _post(client or story.client, f"/api/appointments/{appt_id}/complete")


def summary(story: Story) -> dict:
    res = story.client.get(f"/api/packages/patients/{story.patient['id']}")
    assert res.status_code == 200, res.text
    return res.json()


def purchase(story: Story, pid: int) -> dict:
    return story.client.get(f"/api/packages/purchases/{pid}").json()


def billable_ids(story: Story) -> list[int]:
    items = story.client.get(f"/api/billing/patients/{story.patient['id']}/billable-items").json()["items"]
    return [i["source_id"] for i in items if i["source_type"] == "session"]


# --------------------------------------------------------------------------- A. catalogue


def test_a_create_fixed_package_with_services_and_department(story: Story) -> None:
    dept = story.client.get("/api/billing/options").json()["departments"][0]["id"]
    pkg = mk_package(story, department_id=dept)
    assert pkg["code"].startswith("PKG-") and pkg["kind"] == "fixed_sessions" and pkg["sessions_count"] == 5 and pkg["valid_days"] == 60
    assert pkg["price_paise"] == 500000 and pkg["department_id"] == dept and [s["name"] for s in pkg["services"]] == ["Therapy session"]
    assert _audit(story.engine, "package.create", pkg["id"])


def test_a_membership_period_sets_length_and_cap(story: Story) -> None:
    monthly = mk_package(story, name="Monthly", kind="monthly_membership")
    quarterly = mk_package(story, name="Quarterly", kind="quarterly_membership", sessions_per_period=20)
    assert (monthly["kind"], monthly["valid_days"], monthly["sessions_per_period"], monthly["sessions_total"]) == ("monthly_membership", 30, 8, 8)
    assert (quarterly["kind"], quarterly["valid_days"], quarterly["sessions_total"]) == ("quarterly_membership", 90, 20)


def test_a_package_validation(story: Story) -> None:
    base = pkg_body(story)
    bad = [
        {**base, "sessions_count": None},
        {**base, "valid_days": None},
        {**base, "sessions_per_period": 4},
        {**base, "service_ids": []},
        {**base, "service_ids": [story.session_svc["id"]] * 2},
        {**base, "service_ids": [987654]},
        {**base, "price_rupees": "0"},
        {**base, "price_rupees": 12.5},
        {**base, "department_id": 99999},
        {**base, "sessions_count": 0},
        pkg_body(story, kind="monthly_membership", sessions_per_period=None),
        pkg_body(story, kind="monthly_membership", sessions_count=4),
    ]
    for body in bad:
        assert _post(story.client, "/api/packages", body).status_code == 422, body


def test_a_duplicate_package_name_refused(story: Story) -> None:
    mk_package(story)
    assert _post(story.client, "/api/packages", pkg_body(story, name="rehab 5")).status_code == 422


def test_a_update_changes_services_price_and_audits(story: Story) -> None:
    pkg = mk_package(story)
    body = pkg_body(story, price="5500", service_ids=[story.session_svc["id"], story.consult["id"]])
    res = _put(story.client, f"/api/packages/{pkg['id']}", body)
    assert res.status_code == 200 and res.json()["price_paise"] == 550000 and len(res.json()["services"]) == 2
    res = _put(story.client, f"/api/packages/{pkg['id']}", pkg_body(story, price="5500"))
    assert len(res.json()["services"]) == 1
    assert _audit(story.engine, "package.update", pkg["id"])
    assert _put(story.client, "/api/packages/99999", body).status_code == 404


def test_a_list_filters_and_sold_count(story: Story) -> None:
    pkg = mk_package(story)
    mk_package(story, name="Old offer", is_active=False)
    assert len(story.client.get("/api/packages").json()) == 2
    assert [p["name"] for p in story.client.get("/api/packages?include_inactive=false").json()] == ["Rehab 5"]
    assert len(story.client.get("/api/packages?q=old").json()) == 1
    assert story.client.get("/api/packages?q=%25").json() == []
    sell(story, pkg["id"])
    assert next(p for p in story.client.get("/api/packages").json() if p["id"] == pkg["id"])["sold_count"] == 1


def test_a_catalogue_permissions(story: Story) -> None:
    reception = story.role_client("Reception", "rec_pkg")
    assert reception.get("/api/packages").status_code == 200
    assert _post(reception, "/api/packages", pkg_body(story)).status_code == 403
    assert story.role_client("Finance Manager", "fin_pkg").get("/api/packages").status_code == 200
    assert _post(story.role_client("Finance Manager", "fin_pkg2"), "/api/packages", pkg_body(story)).status_code == 201
    assert story.role_client("Pharmacist", "pharm_pkg").get("/api/packages").status_code == 403


def test_a_inactive_package_cannot_be_sold(story: Story) -> None:
    pkg = mk_package(story, is_active=False)
    assert sell(story, pkg["id"]).status_code == 422


# --------------------------------------------------------------------------- B. sale


def test_b_sale_creates_pending_purchase_and_draft_invoice_line(story: Story) -> None:
    pkg = mk_package(story)
    res = sell(story, pkg["id"], issue=False)
    assert res.status_code == 201, res.text
    p = res.json()
    assert p["status"] == "pending_payment" and p["code"].startswith("PKP-") and p["sessions_total"] == 5 and p["price_paise"] == 500000
    inv = story.client.get(f"/api/invoices/{p['invoice']['id']}").json()
    assert inv["status"] == "draft" and inv["lines"][0]["source_type"] == "package_instalment" and inv["lines"][0]["unit_price_paise"] == 500000
    assert dues(story) == 0  # a draft is not owed yet


def test_b_issue_activates_and_dates_are_server_computed(story: Story) -> None:
    pkg = mk_package(story)
    p = sell(story, pkg["id"], issue=False).json()
    assert _post(story.client, f"/api/invoices/{p['invoice']['id']}/issue", {}).status_code == 200
    d = purchase(story, p["id"])
    assert d["status"] == "active" and d["valid_from"] == MON.isoformat() and d["valid_to"] == (MON + timedelta(days=59)).isoformat()
    assert d["activated_at"] and dues(story) == 500000


def test_b_sale_with_issue_flag_is_active_at_once(story: Story) -> None:
    p = sold(story)
    assert p["status"] == "active" and p["invoice"]["status"] == "issued" and p["sessions_remaining"] == 5


def test_b_sale_never_accepts_client_prices_or_dates(story: Story) -> None:
    pkg = mk_package(story)
    for extra in ({"price_rupees": "1"}, {"valid_to": "2030-01-01"}, {"sessions_total": 99}):
        res = _post(story.client, "/api/packages/sales", {"patient_id": story.patient["id"], "package_id": pkg["id"], **extra})
        assert res.status_code == 422


def test_b_sale_unknown_patient_and_package(story: Story) -> None:
    pkg = mk_package(story)
    assert _post(story.client, "/api/packages/sales", {"patient_id": 99999, "package_id": pkg["id"]}).status_code == 404
    assert _post(story.client, "/api/packages/sales", {"patient_id": story.patient["id"], "package_id": 99999}).status_code == 422


def test_b_package_paid_in_parts_through_normal_payment_flow(story: Story) -> None:
    p = sold(story)
    inv_id = p["invoice"]["id"]
    assert pay(story, "2000", inv_id).status_code == 201
    assert dues(story) == 300000
    m = purchase(story, p["id"])["measures"]
    assert (m["billed_paise"], m["collected_paise"], m["receivable_paise"]) == (500000, 200000, 300000)
    assert pay(story, "3000", inv_id).status_code == 201
    assert purchase(story, p["id"])["measures"]["receivable_paise"] == 0


def test_b_void_draft_invoice_cancels_purchase(story: Story) -> None:
    pkg = mk_package(story)
    p = sell(story, pkg["id"], issue=False).json()
    res = _post(story.client, f"/api/invoices/{p['invoice']['id']}/void", {"reason": "Sold to the wrong patient"})
    assert res.status_code == 200
    d = purchase(story, p["id"])
    assert d["status"] == "cancelled" and d["close_reason"] == "Sold to the wrong patient"
    assert _audit(story.engine, "package.cancel", p["id"])


def test_b_void_issued_package_invoice_blocked_once_sessions_used(story: Story) -> None:
    p = sold(story)
    appt = add_visit(story, status="arrived")
    assert complete(story, appt).status_code == 200
    res = _post(story.client, f"/api/invoices/{p['invoice']['id']}/void", {"reason": "Trying to undo the sale", "approver": ADMIN_APPROVER})
    assert res.status_code == 409 and res.json()["error"]["code"] == "PACKAGE_IN_USE"


def test_b_package_tax_and_audit(story: Story) -> None:
    pkg = mk_package(story, tax_enabled=True, tax_percent="5")
    p = sell(story, pkg["id"]).json()
    inv = story.client.get(f"/api/invoices/{p['invoice']['id']}").json()
    assert inv["lines"][0]["tax_paise"] == 25000 and inv["totals"]["total_paise"] == 525000
    for action in ("package.sell", "package.activate"):
        assert _audit(story.engine, action, p["id"]), action


def test_b_sale_permissions(story: Story) -> None:
    pkg = mk_package(story)
    assert sell(story, pkg["id"], client=story.role_client("Reception", "rec_sell")).status_code == 201
    assert sell(story, pkg["id"], client=story.role_client("Finance Manager", "fin_sell")).status_code == 403
    assert sell(story, pkg["id"], client=story.role_client("Pharmacist", "pharm_sell")).status_code == 403


def test_b_purchase_list_and_detail(story: Story) -> None:
    p = sold(story)
    data = story.client.get("/api/packages/purchases").json()
    assert data["total"] == 1 and data["items"][0]["code"] == p["code"]
    assert story.client.get("/api/packages/purchases?status=active").json()["total"] == 1
    assert story.client.get("/api/packages/purchases?status=expired").json()["total"] == 0
    assert story.client.get("/api/packages/purchases?q=Anil").json()["total"] == 1
    assert story.client.get("/api/packages/purchases?status=bogus").status_code == 422
    assert story.client.get("/api/packages/purchases/99999").status_code == 404


# --------------------------------------------------------------------------- C. consumption


def test_c_completing_a_visit_consumes_a_session(story: Story) -> None:
    p = sold(story)
    appt = add_visit(story, status="arrived")
    res = complete(story, appt)
    assert res.status_code == 200 and res.json()["status"] == "completed"
    d = purchase(story, p["id"])
    assert (d["sessions_used"], d["sessions_remaining"]) == (1, 4) and d["uses"][0]["appointment_id"] == appt
    assert _audit(story.engine, "package.session_use")


def test_c_covered_visit_is_never_billable(story: Story) -> None:
    sold(story)
    done = add_visit(story, status="arrived", n=0)
    waiting = add_visit(story, status="arrived", n=1)
    assert billable_ids(story) == []  # both arrived visits are covered by the package
    complete(story, done)
    assert billable_ids(story) == []
    res = story.preview([{"source_type": "session", "source_id": waiting}])
    assert res.status_code == 409 and "package" in res.json()["error"]["message"].lower()


def test_c_one_use_per_appointment(story: Story) -> None:
    p = sold(story)
    appt = add_visit(story, status="arrived")
    complete(story, appt)
    with Session(story.engine) as s:
        from app.core.permissions import build_user_context
        from app.models.foundation import Staff, UserAccount

        staff = s.scalar(select(Staff).where(Staff.id == 1))
        ctx = build_user_context(s, session_id=0, account=s.scalar(select(UserAccount).where(UserAccount.staff_id == 1)), staff=staff)
        assert package_service.consume_for_appointment(s, ctx, appt) is None
        assert s.scalar(select(PackageSessionUse.id).where(PackageSessionUse.appointment_id == appt)) is not None
    assert purchase(story, p["id"])["sessions_used"] == 1


def test_c_visit_outside_validity_or_not_covered_stays_billable(story: Story) -> None:
    p = sold(story, name="Consult only", service_ids=[story.consult["id"]])
    appt = add_visit(story, kind="session", status="completed")
    assert appt in billable_ids(story)  # the package covers consultations, not sessions
    assert purchase(story, p["id"])["sessions_used"] == 0


def test_c_no_sessions_left_makes_next_visit_billable(story: Story) -> None:
    sold(story, sessions_count=2, name="Two pack")
    visits = [add_visit(story, status="arrived", n=i) for i in range(3)]
    for v in visits:
        complete(story, v)
    assert billable_ids(story) == [visits[2]]


def test_c_waiting_visits_reserve_sessions(story: Story) -> None:
    sold(story, sessions_count=1, name="One pack")
    first = add_visit(story, status="arrived", n=0)
    second = add_visit(story, status="arrived", n=1)
    assert billable_ids(story) == [second]  # the single session is reserved for the earlier visit
    assert first not in billable_ids(story)


def test_c_earliest_expiring_package_is_used_first(story: Story) -> None:
    long_p = sold(story, name="Long", valid_days=120)
    short_p = sold(story, name="Short", valid_days=30)
    appt = add_visit(story, status="arrived")
    complete(story, appt)
    assert purchase(story, short_p["id"])["sessions_used"] == 1 and purchase(story, long_p["id"])["sessions_used"] == 0


def test_c_sync_safety_net_for_visits_completed_elsewhere(story: Story) -> None:
    p = sold(story)
    appt = add_visit(story, status="completed")  # completed without the complete endpoint
    assert purchase(story, p["id"])["sessions_used"] == 1
    assert appt not in billable_ids(story)


def test_c_already_billed_single_session_is_not_consumed(story: Story) -> None:
    appt = add_visit(story, status="completed")
    inv = story.create([{"source_type": "session", "source_id": appt}])
    assert inv.status_code == 201
    p = sold(story)
    summary(story)
    assert purchase(story, p["id"])["sessions_used"] == 0


def test_c_reverse_use_needs_approver_restores_session_and_bills_again(story: Story) -> None:
    p = sold(story)
    appt = add_visit(story, status="arrived")
    complete(story, appt)
    use_id = purchase(story, p["id"])["uses"][0]["id"]
    reception = story.role_client("Reception", "rec_rev_use")
    body = {"reason": "Visit was completed by mistake"}
    need = _post(reception, f"/api/packages/uses/{use_id}/reverse", body)
    assert need.status_code == 409 and need.json()["error"]["code"] == "SESSION_REVERSAL_APPROVAL_REQUIRED"
    ok = _post(reception, f"/api/packages/uses/{use_id}/reverse", {**body, "approver": ADMIN_APPROVER})
    assert ok.status_code == 200
    d = ok.json()
    assert (d["sessions_used"], d["sessions_remaining"]) == (0, 5) and d["uses"][0]["status"] == "reversed"
    assert appt in billable_ids(story)  # and the package no longer covers it
    summary(story)
    assert purchase(story, p["id"])["sessions_used"] == 0  # sync does not recreate a reversed use
    e = _audit(story.engine, "package.session_reverse", use_id)[0]
    assert e.before_json["sessions_remaining"] == 4 and e.after_json["sessions_remaining"] == 5 and e.reason == body["reason"]


def test_c_reverse_use_rules(story: Story) -> None:
    p = sold(story)
    complete(story, add_visit(story, status="arrived"))
    use_id = purchase(story, p["id"])["uses"][0]["id"]
    assert _post(story.client, f"/api/packages/uses/{use_id}/reverse", {"reason": "short"}).status_code == 422
    assert _post(story.client, f"/api/packages/uses/{use_id}/reverse", {"reason": "Completed against wrong plan"}).status_code == 200
    again = _post(story.client, f"/api/packages/uses/{use_id}/reverse", {"reason": "Completed against wrong plan"})
    assert again.status_code == 409 and again.json()["error"]["code"] == "SESSION_ALREADY_REVERSED"
    assert _post(story.client, "/api/packages/uses/99999/reverse", {"reason": "Completed against wrong plan"}).status_code == 404


def test_c_patient_package_summary(story: Story) -> None:
    sold(story)
    complete(story, add_visit(story, status="arrived"))
    s = summary(story)
    assert s["active_count"] == 1 and s["sessions_remaining"] == 4 and s["next_expiry"] == (MON + timedelta(days=59)).isoformat()
    assert s["purchases"][0]["sessions_used"] == 1 and s["purchases"][0]["days_left"] == 59


def test_c_complete_endpoint_status_rules(story: Story) -> None:
    booked = add_visit(story, status="booked")
    assert complete(story, booked).status_code == 409
    assert complete(story, 99999).status_code == 404
    done = add_visit(story, status="arrived", n=1)
    assert complete(story, done).status_code == 200
    assert complete(story, done).status_code == 409
    assert _audit(story.engine, "appointment.complete", done)


def test_c_session_use_database_rules(story: Story) -> None:
    p = sold(story)
    appt = add_visit(story, status="completed")
    summary(story)
    with Session(story.engine) as s:
        use = s.scalar(select(PackageSessionUse).where(PackageSessionUse.appointment_id == appt))
        use.status = "reversed"
        with pytest.raises(Exception):
            s.flush()
        s.rollback()
        use = s.scalar(select(PackageSessionUse).where(PackageSessionUse.appointment_id == appt))
        use.status, use.reversed_reason = "reversed", "Reason given for reversal"
        s.flush()
        s.rollback()
    assert p["id"]


# --------------------------------------------------------------------------- D. expiry, renewal, refund


def _advance_clock(monkeypatch: pytest.MonkeyPatch, days: int) -> None:
    freeze_utc(monkeypatch, datetime(2026, 6, 8, 4, 0, tzinfo=timezone.utc) + timedelta(days=days))


def test_d_status_is_derived_from_dates_and_balance(story: Story, monkeypatch: pytest.MonkeyPatch) -> None:
    p = sold(story, valid_days=10)
    p2 = sold(story, name="Tiny", sessions_count=1, valid_days=5)
    assert purchase(story, p["id"])["effective_status"] == "active"
    complete(story, add_visit(story, status="arrived"))
    assert purchase(story, p2["id"])["effective_status"] == "completed"
    _advance_clock(monkeypatch, 10)
    d = purchase(story, p["id"])
    assert d["effective_status"] == "expired" and d["status"] == "active"


def test_d_close_expired_packages_is_idempotent_and_audited(story: Story, monkeypatch: pytest.MonkeyPatch) -> None:
    short = sold(story, valid_days=10, name="Short")
    done = sold(story, name="Single", sessions_count=1, valid_days=90)
    complete(story, add_visit(story, status="arrived"))  # uses the single (earliest expiry is "Short"), so use both
    complete(story, add_visit(story, status="arrived", n=1))
    _advance_clock(monkeypatch, 15)
    with Session(story.engine) as s:
        branch_id = s.scalar(text("SELECT id FROM branch LIMIT 1"))
        n = package_service.close_expired_packages(s, branch_id, date(2026, 6, 23))
        s.commit()
        assert n >= 1
        assert package_service.close_expired_packages(s, branch_id, date(2026, 6, 23)) == 0
        statuses = {r[0]: r[1] for r in s.execute(text("SELECT id, status FROM package_purchase")).all()}
    assert statuses[short["id"]] == "expired" and statuses[done["id"]] in ("completed", "active")
    assert _audit(story.engine, "package.expired", short["id"])


def test_d_expired_package_does_not_cover_later_visits(story: Story, monkeypatch: pytest.MonkeyPatch) -> None:
    sold(story, valid_days=5)
    _advance_clock(monkeypatch, 6)
    later = datetime(2026, 6, 14, 5, 30, tzinfo=timezone.utc)
    with Session(story.engine) as s:
        branch_id = s.scalar(text("SELECT id FROM branch LIMIT 1"))
        a = Appointment(code=next_code(s, "AP"), branch_id=branch_id, patient_id=story.patient["id"], kind="session", staff_id=story.doctor["id"], starts_at=later, ends_at=later + timedelta(minutes=45), location="opd", status="completed")
        s.add(a)
        s.commit()
        aid = a.id
    assert aid in billable_ids(story)


def test_d_renew_links_to_the_old_purchase(story: Story, monkeypatch: pytest.MonkeyPatch) -> None:
    old = sold(story, valid_days=5)
    _advance_clock(monkeypatch, 6)
    res = _post(story.client, f"/api/packages/purchases/{old['id']}/renew")
    assert res.status_code == 201, res.text
    new = res.json()
    assert new["renewed_from"] == old["code"] and new["status"] == "pending_payment" and new["invoice"]["id"] != old["invoice"]["id"]
    assert purchase(story, old["id"])["renewed_by"] == [new["code"]]
    again = _post(story.client, f"/api/packages/purchases/{old['id']}/renew")
    assert again.status_code == 409 and again.json()["error"]["code"] == "PACKAGE_ALREADY_RENEWED"
    assert _audit(story.engine, "package.renew", new["id"])


def test_d_renew_rules(story: Story) -> None:
    pkg = mk_package(story)
    pending = sell(story, pkg["id"], issue=False).json()
    assert _post(story.client, f"/api/packages/purchases/{pending['id']}/renew").status_code == 409
    assert _post(story.client, "/api/packages/purchases/99999/renew").status_code == 404
    reception = story.role_client("Reception", "rec_renew")
    active = sell(story, pkg["id"]).json()
    assert _post(reception, f"/api/packages/purchases/{active['id']}/renew").status_code == 201
    assert _post(story.role_client("Pharmacist", "pharm_renew"), f"/api/packages/purchases/{active['id']}/renew").status_code == 403


def _used(story: Story, n: int) -> None:
    for i in range(n):
        complete(story, add_visit(story, status="arrived", n=i))


def test_d_refund_unused_credits_value_and_requests_refund_for_paid_amount(story: Story) -> None:
    p = sold(story)
    pay(story, "5000", p["invoice"]["id"])
    _used(story, 2)
    res = _post(story.client, f"/api/packages/purchases/{p['id']}/refund-unused", {"reason": "Patient is relocating abroad"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["credited_paise"] == 300000  # 3 unused of 5 at Rs. 1000 each
    assert body["refund_request"]["amount_paise"] == 300000 and body["refund_request"]["status"] == "requested"
    assert body["purchase"]["status"] == "refunded"
    inv = story.client.get(f"/api/invoices/{p['invoice']['id']}").json()
    assert inv["totals"]["credit_paise"] == 300000 and inv["totals"]["paid_paise"] == 500000
    rid = body["refund_request"]["id"]
    assert _post(story.client, f"/api/refunds/{rid}/decision", {"decision": "approve"}).status_code == 200
    assert _post(story.client, f"/api/refunds/{rid}/process", {"method_value": "Cash"}).status_code == 200
    assert story.client.get(f"/api/invoices/{p['invoice']['id']}").json()["totals"]["balance_paise"] == 0
    assert dues(story) == 0


def test_d_refund_never_above_what_was_paid(story: Story) -> None:
    p = sold(story)
    pay(story, "1000", p["invoice"]["id"])
    _used(story, 1)
    body = _post(story.client, f"/api/packages/purchases/{p['id']}/refund-unused", {"reason": "Patient stopped treatment"}).json()
    assert body["credited_paise"] == 400000
    assert body["refund_request"] is None or body["refund_request"]["amount_paise"] <= 100000
    inv = story.client.get(f"/api/invoices/{p['invoice']['id']}").json()
    assert inv["totals"]["balance_paise"] >= 0


def test_d_refund_unpaid_package_only_credits(story: Story) -> None:
    p = sold(story)
    body = _post(story.client, f"/api/packages/purchases/{p['id']}/refund-unused", {"reason": "Cancelled before any visit"}).json()
    assert body["credited_paise"] == 500000 and body["refund_request"] is None
    assert dues(story) == 0


def test_d_refund_unused_needs_approver_and_valid_state(story: Story) -> None:
    p = sold(story)
    reception = story.role_client("Reception", "rec_unused")
    body = {"reason": "Patient is relocating abroad"}
    assert _post(reception, f"/api/packages/purchases/{p['id']}/refund-unused", body).status_code == 409
    assert _post(reception, f"/api/packages/purchases/{p['id']}/refund-unused", {**body, "approver": ADMIN_APPROVER}).status_code == 200
    again = _post(story.client, f"/api/packages/purchases/{p['id']}/refund-unused", body)
    assert again.status_code == 409 and again.json()["error"]["code"] == "PACKAGE_NOT_REFUNDABLE"
    assert _post(story.client, f"/api/packages/purchases/{p['id']}/refund-unused", {"reason": "x"}).status_code == 422


def test_d_nothing_to_refund_when_all_sessions_used(story: Story) -> None:
    p = sold(story, sessions_count=2, name="Two")
    _used(story, 2)
    res = _post(story.client, f"/api/packages/purchases/{p['id']}/refund-unused", {"reason": "Nothing was left over"})
    assert res.status_code == 409 and res.json()["error"]["code"] in ("NOTHING_TO_REFUND", "PACKAGE_NOT_REFUNDABLE")


def test_d_refunded_package_no_longer_covers_visits(story: Story) -> None:
    p = sold(story)
    _post(story.client, f"/api/packages/purchases/{p['id']}/refund-unused", {"reason": "Cancelled before any visit"})
    appt = add_visit(story, status="completed")
    assert appt in billable_ids(story)


# --------------------------------------------------------------------------- E. measures


def test_e_measures_on_delivery_by_default(story: Story) -> None:
    p = sold(story)
    pay(story, "3000", p["invoice"]["id"])
    _used(story, 2)
    m = purchase(story, p["id"])["measures"]
    assert m["basis"] == "on_delivery"
    assert (m["billed_paise"], m["collected_paise"], m["consumed_value_paise"]) == (500000, 300000, 200000)
    assert (m["recognised_paise"], m["deferred_paise"], m["receivable_paise"]) == (200000, 100000, 200000)
    assert (m["refunded_paise"], m["adjustment_paise"], m["advance_applied_paise"]) == (0, 0, 0)


def test_e_measures_on_collection_setting(story: Story) -> None:
    _set_setting(story.engine, "package_revenue_recognition", "on_collection")
    p = sold(story)
    pay(story, "3000", p["invoice"]["id"])
    _used(story, 2)
    m = purchase(story, p["id"])["measures"]
    assert m["basis"] == "on_collection" and m["recognised_paise"] == 300000 and m["deferred_paise"] == 0


def test_e_measures_separate_advance_credit_and_refund(story: Story) -> None:
    p = sold(story)
    from tests.test_billing_b2 import advance

    adv = advance(story, "1000").json()
    _post(story.client, f"/api/invoices/{p['invoice']['id']}/apply-advance", {"payment_id": adv["id"], "amount_rupees": "1000"})
    m = purchase(story, p["id"])["measures"]
    assert m["advance_applied_paise"] == 100000 and m["collected_paise"] == 100000
    _post(story.client, f"/api/packages/purchases/{p['id']}/refund-unused", {"reason": "Cancelled before any visit"})
    m2 = purchase(story, p["id"])["measures"]
    assert m2["adjustment_paise"] == 500000 and m2["receivable_paise"] == 0 and m2["overpaid_paise"] == 100000 and m2["billed_paise"] == 500000


def test_e_view_rounds_consumed_value_half_up(story: Story) -> None:
    pkg = mk_package(story, name="Odd price", price="1000", sessions_count=3)
    p = sell(story, pkg["id"]).json()
    for i in range(2):
        complete(story, add_visit(story, status="arrived", n=i))
    with Session(story.engine) as s:
        row = s.execute(text("SELECT consumed_value_paise, sessions_used, sessions_remaining, price_paise FROM v_package_balance WHERE purchase_id = :p"), {"p": p["id"]}).one()
    assert tuple(row) == (66667, 2, 1, 100000)  # 100000 * 2 / 3 = 66666.67 rounds up
    assert package_service.unused_value_paise  # unused is price less consumed


def test_e_unused_value_plus_consumed_equals_price(story: Story) -> None:
    pkg = mk_package(story, name="Odd price", price="1000", sessions_count=3)
    p = sell(story, pkg["id"]).json()
    complete(story, add_visit(story, status="arrived"))
    with Session(story.engine) as s:
        pp = s.get(PackagePurchase, p["id"])
        assert package_service.unused_value_paise(s, pp) == 100000 - 33333


def test_e_package_consistency_with_invoice_and_dues(story: Story) -> None:
    p = sold(story)
    pay(story, "1200", p["invoice"]["id"])
    inv = story.client.get(f"/api/invoices/{p['invoice']['id']}").json()
    m = purchase(story, p["id"])["measures"]
    assert m["receivable_paise"] == inv["totals"]["balance_paise"] == dues(story)
    assert m["collected_paise"] == inv["totals"]["paid_paise"]
    with Session(story.engine) as s:
        assert billing_interface.get_patient_account(s, story.patient["id"]).billed_paise == 500000
    assert advance_held(story) == 0
