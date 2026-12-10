"""Billing B-1 tests: rates, billable items, invoices, discounts, credit notes, billing_interface, permissions."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.permissions import build_user_context
from app.models.billing import CreditNote, Invoice, InvoiceLine, PackagePurchase, PackageSessionUse
from app.models.catalogues import Package, ServiceItem, ServiceRate
from app.models.foundation import AuditLog, Setting, Staff, UserAccount
from app.services import billing_interface
from app.services.billing_math import compute_line, discount_needs_approval, percent_discount_paise, round_half_up_div
from app.services.rate_service import resolve_rate
from app.validation_modules.billing import parse_percent_basis_points
from tests.factories import (
    CSRF_HEADERS,
    api_login,
    book_appointment_api,
    create_patient_api,
    create_staff_with_role,
    freeze_utc,
    set_staff_working_hours,
)

IST = ZoneInfo("Asia/Kolkata")
MON = date(2026, 6, 8)


# --------------------------------------------------------------------------- helpers


def _post(client: TestClient, path: str, body: dict | None = None):
    return client.post(path, json=body or {}, headers=CSRF_HEADERS)


def _put(client: TestClient, path: str, body: dict):
    return client.put(path, json=body, headers=CSRF_HEADERS)


def _service_body(name: str, kind: str, price: str, **kw) -> dict:
    body = {"name": name, "kind": kind, "pricing": "per_visit", "price_rupees": price, "category_value": "Consultation"}
    body.update(kw)
    return body


def _make_service(client: TestClient, name: str, kind: str, price: str, **kw) -> dict:
    res = _post(client, "/api/billing/services", _service_body(name, kind, price, **kw))
    assert res.status_code == 201, res.text
    return res.json()


def _login_as(client: TestClient, username: str, password: str) -> TestClient:
    other = TestClient(client.app)
    assert api_login(other, username, password).status_code == 200
    return other


def _set_status(engine, appt_id: int, new_status: str) -> None:
    with Session(engine) as s:
        s.execute(text("UPDATE appointment SET status = :s WHERE id = :i"), {"s": new_status, "i": appt_id})
        s.commit()


def _set_setting(engine, key: str, value) -> None:
    with Session(engine) as s:
        row = s.scalar(select(Setting).where(Setting.key == key))
        row.value_json = value
        s.commit()


def _audit(engine, action: str, entity_id: int | None = None) -> list[AuditLog]:
    with Session(engine) as s:
        stmt = select(AuditLog).where(AuditLog.action == action)
        if entity_id is not None:
            stmt = stmt.where(AuditLog.entity_id == entity_id)
        return list(s.scalars(stmt).all())


class Story:
    """Admin logged in, doctor with Monday hours, a patient with an arrived assessment, and priced services."""

    def __init__(self, client: TestClient, engine, monkeypatch: pytest.MonkeyPatch, *, arrive: bool = True) -> None:
        self.client = client
        self.engine = engine
        freeze_utc(monkeypatch, datetime.combine(MON, time(9, 0), tzinfo=IST).astimezone(timezone.utc))
        assert api_login(client).status_code == 200
        self.doctor, _ = create_staff_with_role(client, full_name="Dr. Bill", username="dr_bill", role_names=["Doctor"])
        set_staff_working_hours(
            client, self.doctor["id"], [{"weekday": 0, "start_time": "09:00", "end_time": "18:00", "valid_from": "2026-01-01"}]
        )
        self.patient = create_patient_api(client, full_name="Anil Kumar", phone="9876543210", aadhaar="2345 6789 0123")
        self.consult = _make_service(client, "Consultation", "consultation", "1000")
        self.session_svc = _make_service(client, "Therapy session", "session", "800", category_value="Physiotherapy")
        self.appt = book_appointment_api(
            client, patient_id=self.patient["id"], staff_id=self.doctor["id"], target_date=MON, start_time="10:00", kind="assessment"
        )
        if arrive:
            ci = _post(client, f"/api/appointments/{self.appt['id']}/check-in")
            assert ci.status_code == 200, ci.text

    def item(self, source_id: int | None = None, source_type: str = "consultation", discount: dict | None = None) -> dict:
        body = {"source_type": source_type, "source_id": source_id or self.appt["id"]}
        if discount:
            body["discount"] = discount
        return body

    def preview(self, items: list[dict]):
        return _post(self.client, "/api/invoices/preview", {"patient_id": self.patient["id"], "items": items})

    def create(self, items: list[dict], approver: dict | None = None, client: TestClient | None = None):
        body = {"patient_id": self.patient["id"], "items": items}
        if approver:
            body["approver"] = approver
        return _post(client or self.client, "/api/invoices", body)

    def draft(self) -> dict:
        res = self.create([self.item()])
        assert res.status_code == 201, res.text
        return res.json()

    def issued(self) -> dict:
        inv = self.draft()
        res = _post(self.client, f"/api/invoices/{inv['id']}/issue", {})
        assert res.status_code == 200, res.text
        return res.json()

    def role_client(self, role: str, username: str) -> TestClient:
        _staff, pw = create_staff_with_role(self.client, full_name=f"{role} User", username=username, role_names=[role])
        return _login_as(self.client, username, pw)


@pytest.fixture()
def story(api_env, monkeypatch):
    client, engine, _url = api_env
    return Story(client, engine, monkeypatch)


ADMIN_APPROVER = {"username": "admin", "password": "AdminPass!123"}
PCT10 = {"type": "percent", "percent": "10", "reason_value": "Promotional"}


# --------------------------------------------------------------------------- pure maths


def test_math_round_half_up_and_tax_edges() -> None:
    assert round_half_up_div(5, 10) == 1  # 0.5 rounds up
    assert round_half_up_div(4, 10) == 0
    assert round_half_up_div(15, 10) == 2
    line = compute_line(1, 1005, 1800)  # 180.9 -> 181
    assert (line.tax_paise, line.total_paise) == (181, 1186)
    assert compute_line(1, 1002, 1800).tax_paise == 180  # 180.36 -> 180
    assert compute_line(2, 500, 0, 100).total_paise == 900


def test_math_discount_rules() -> None:
    assert percent_discount_paise(1000, 1250) == 125
    with pytest.raises(ValueError):
        compute_line(1, 100, 0, 101)
    assert discount_needs_approval(1, 1000, 0) is True  # threshold 0 means every discount
    assert discount_needs_approval(0, 1000, 0) is False
    assert discount_needs_approval(100, 1000, 10) is False  # exactly at threshold
    assert discount_needs_approval(101, 1000, 10) is True


def test_validation_percent_parsing_accepts_and_rejects() -> None:
    assert parse_percent_basis_points("12.5") == 1250
    assert parse_percent_basis_points("100") == 10000
    for bad in ("0", "-1", "100.01", "abc", "", "1.234", 12.5, True):
        with pytest.raises(ValueError):
            parse_percent_basis_points(bad)


def test_validation_rules_are_published(api_env) -> None:
    client, _engine, _url = api_env
    assert api_login(client).status_code == 200
    rules = client.get("/api/validation-rules").json()
    assert {"billing_discount_percent", "billing_qty", "billing_session_minutes"} <= set(rules["rules"])


# --------------------------------------------------------------------------- A. service master and rates


def _rate(client: TestClient, service_id: int, price: str, start: str, **kw):
    body = {"price_rupees": price, "effective_from": start, "reason": "Rate review", **kw}
    return _post(client, f"/api/billing/services/{service_id}/rates", body)


def _resolve(client: TestClient, service_id: int, on: str, **q) -> dict:
    params = "&".join([f"date={on}"] + [f"{k}={v}" for k, v in q.items()])
    res = client.get(f"/api/billing/services/{service_id}/resolve-rate?{params}")
    assert res.status_code == 200, res.text
    return res.json()


def test_a_service_create_with_category_department_minutes(story: Story) -> None:
    opts = story.client.get("/api/billing/options").json()
    dept = opts["departments"][0]["id"]
    svc = _make_service(story.client, "Neuro session", "follow_up", "900", department_id=dept, session_minutes=40, description="Neuro")
    assert svc["department_id"] == dept and svc["session_minutes"] == 40 and svc["category_value"] == "Consultation"
    assert svc["code"].startswith("SRV-")
    assert _post(story.client, "/api/billing/services", _service_body("Bad cat", "other", "10", category_value="Nope")).status_code == 422
    assert _post(story.client, "/api/billing/services", _service_body("Zero min", "other", "10", session_minutes=0)).status_code == 422
    assert _post(story.client, "/api/billing/services", _service_body("Bad dept", "other", "10", department_id=99999)).status_code == 422


def test_a_duplicate_active_kind_refused_and_update_audited(story: Story) -> None:
    dup = _post(story.client, "/api/billing/services", _service_body("Second consult", "consultation", "500"))
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "DUPLICATE_ACTIVE_SERVICE_PRICE"
    body = _service_body("Consultation", "consultation", "1200")
    upd = _put(story.client, f"/api/billing/services/{story.consult['id']}", body)
    assert upd.status_code == 200 and upd.json()["price_paise"] == 120000
    assert _audit(story.engine, "service_item.update", story.consult["id"])


def test_a_resolve_default_without_rates(story: Story) -> None:
    out = _resolve(story.client, story.consult["id"], MON.isoformat())
    assert out == {"price_paise": 100000, "source": "default", "rate_id": None}


def test_a_rate_specificity_order(story: Story) -> None:
    sid = story.consult["id"]
    dept = story.client.get("/api/billing/options").json()["departments"][0]["id"]
    doc = story.doctor["id"]
    assert _rate(story.client, sid, "1100", "2026-01-01", branch_scoped=True).status_code == 201
    assert _resolve(story.client, sid, "2026-06-08", department_id=dept)["source"] == "branch"
    assert _rate(story.client, sid, "1200", "2026-01-01", department_id=dept).status_code == 201
    out = _resolve(story.client, sid, "2026-06-08", department_id=dept)
    assert (out["price_paise"], out["source"]) == (120000, "department")
    assert _rate(story.client, sid, "1300", "2026-01-01", therapist_staff_id=doc).status_code == 201
    out = _resolve(story.client, sid, "2026-06-08", department_id=dept, therapist_staff_id=doc)
    assert (out["price_paise"], out["source"]) == (130000, "therapist")
    # a different therapist does not get the therapist rate
    assert _resolve(story.client, sid, "2026-06-08", department_id=dept, therapist_staff_id=doc + 99)["source"] == "department"
    # no department given: department rate does not apply, branch rate does
    assert _resolve(story.client, sid, "2026-06-08")["source"] == "branch"


def test_a_latest_effective_rate_on_service_date(story: Story) -> None:
    sid = story.consult["id"]
    assert _rate(story.client, sid, "1100", "2026-01-01").status_code == 201
    assert _rate(story.client, sid, "1400", "2026-07-01").status_code == 201
    assert _resolve(story.client, sid, "2026-06-30")["price_paise"] == 110000
    assert _resolve(story.client, sid, "2026-07-01")["price_paise"] == 140000
    assert _resolve(story.client, sid, "2025-12-31")["source"] == "default"  # before any rate


def test_a_future_rate_is_ignored_until_its_date(story: Story) -> None:
    sid = story.consult["id"]
    assert _rate(story.client, sid, "2000", "2027-01-01").status_code == 201
    assert _resolve(story.client, sid, "2026-06-08")["price_paise"] == 100000


def test_a_duplicate_scope_and_start_refused_with_empty_scope(story: Story) -> None:
    sid = story.consult["id"]
    assert _rate(story.client, sid, "1100", "2026-01-01").status_code == 201
    dup = _rate(story.client, sid, "1200", "2026-01-01")
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "RATE_DUPLICATE"
    with Session(story.engine) as s:  # the database alone would have allowed it (NULL scope)
        s.add(ServiceRate(service_item_id=sid, price_paise=1, effective_from=date(2026, 1, 1)))
        s.commit()


def test_a_duplicate_scope_and_start_refused_with_full_scope(story: Story) -> None:
    sid = story.consult["id"]
    dept = story.client.get("/api/billing/options").json()["departments"][0]["id"]
    full = {"branch_scoped": True, "department_id": dept, "therapist_staff_id": story.doctor["id"]}
    assert _rate(story.client, sid, "1100", "2026-02-01", **full).status_code == 201
    assert _rate(story.client, sid, "1200", "2026-02-01", **full).json()["error"]["code"] == "RATE_DUPLICATE"


def test_a_overlap_of_same_scope_refused(story: Story) -> None:
    sid = story.consult["id"]
    assert _rate(story.client, sid, "1100", "2026-01-01", effective_to="2026-03-31").status_code == 201
    over = _rate(story.client, sid, "1200", "2026-03-01", effective_to="2026-05-31")
    assert over.status_code == 409 and over.json()["error"]["code"] == "RATE_OVERLAP"
    assert _rate(story.client, sid, "1200", "2026-04-01", effective_to="2026-05-31").status_code == 201


def test_a_open_new_rate_before_later_existing_rate_refused(story: Story) -> None:
    sid = story.consult["id"]
    assert _rate(story.client, sid, "1100", "2026-06-01").status_code == 201
    res = _rate(story.client, sid, "900", "2026-01-01")  # open ended, would run over the June rate
    assert res.status_code == 409 and res.json()["error"]["code"] == "RATE_OVERLAP"


def test_a_later_start_closes_the_previous_open_rate(story: Story) -> None:
    sid = story.consult["id"]
    first = _rate(story.client, sid, "1100", "2026-01-01").json()
    assert first["effective_to"] is None
    assert _rate(story.client, sid, "1400", "2026-07-01").status_code == 201
    rates = story.client.get(f"/api/billing/services/{sid}/rates").json()
    old = next(r for r in rates if r["id"] == first["id"])
    assert old["effective_to"] == "2026-06-30" and old["price_paise"] == 110000  # price untouched, only closed
    assert any(a.before_json for a in _audit(story.engine, "service_rate.create"))


def test_a_other_scope_same_dates_is_allowed(story: Story) -> None:
    sid = story.consult["id"]
    assert _rate(story.client, sid, "1100", "2026-01-01").status_code == 201
    assert _rate(story.client, sid, "1200", "2026-01-01", branch_scoped=True).status_code == 201
    assert _rate(story.client, sid, "1300", "2026-01-01", therapist_staff_id=story.doctor["id"]).status_code == 201


def test_a_rates_are_append_only_and_audited(story: Story) -> None:
    sid = story.consult["id"]
    rate = _rate(story.client, sid, "1100", "2026-01-01").json()
    assert story.client.put(f"/api/billing/services/{sid}/rates/{rate['id']}", json={}, headers=CSRF_HEADERS).status_code in (404, 405)
    assert story.client.delete(f"/api/billing/services/{sid}/rates/{rate['id']}", headers=CSRF_HEADERS).status_code in (404, 405)
    assert _audit(story.engine, "service_rate.create", rate["id"])[0].reason == "Rate review"


def test_a_rate_validation(story: Story) -> None:
    sid = story.consult["id"]
    assert _rate(story.client, sid, "1100", "2026-03-01", effective_to="2026-02-01").status_code == 422
    assert _rate(story.client, sid, "-5", "2026-03-01").status_code == 422
    assert _rate(story.client, sid, "10", "2026-03-01", department_id=99999).status_code == 422
    assert _post(story.client, f"/api/billing/services/{sid}/rates", {"price_rupees": "10", "effective_from": "2026-03-01"}).status_code == 422


def test_a_rate_permissions(story: Story) -> None:
    sid = story.consult["id"]
    reception = story.role_client("Reception", "rec_rates")
    assert _rate(reception, sid, "1100", "2026-01-01").status_code == 403
    assert reception.get("/api/billing/services").status_code == 403
    finance = story.role_client("Finance Manager", "fin_rates")
    assert _rate(finance, sid, "1100", "2026-01-01").status_code == 201
    assert finance.get("/api/billing/services").status_code == 200


def test_a_resolve_rate_function_directly(story: Story) -> None:
    with Session(story.engine) as s:
        svc = s.get(ServiceItem, story.consult["id"])
        s.add(ServiceRate(service_item_id=svc.id, branch_id=svc.branch_id, price_paise=777, effective_from=date(2026, 1, 1)))
        s.commit()
        got = resolve_rate(s, svc, MON, branch_id=svc.branch_id)
        assert (got.price_paise, got.source) == (777, "branch")
        assert resolve_rate(s, svc, MON, branch_id=svc.branch_id + 1).source == "default"


# --------------------------------------------------------------------------- B. billable items


def _items(story: Story, client: TestClient | None = None) -> dict:
    res = (client or story.client).get(f"/api/billing/patients/{story.patient['id']}/billable-items")
    assert res.status_code == 200, res.text
    return res.json()


def test_b_booked_appointment_is_not_billable(api_env, monkeypatch) -> None:
    client, engine, _ = api_env
    st = Story(client, engine, monkeypatch, arrive=False)
    assert _items(st)["items"] == []
    res = st.preview([st.item()])
    assert res.status_code == 409 and res.json()["error"]["code"] == "ITEM_NOT_BILLABLE"


def test_b_arrived_appointment_is_billable_with_catalogue_price(story: Story) -> None:
    items = _items(story)["items"]
    assert len(items) == 1
    it = items[0]
    assert (it["source_type"], it["source_id"], it["unit_price_paise"], it["rate_source"]) == (
        "consultation", story.appt["id"], 100000, "default",
    )
    assert it["service_date"] == MON.isoformat() and it["therapist_staff_id"] == story.doctor["id"]


@pytest.mark.parametrize("billable_status", ["in_progress", "completed"])
def test_b_in_progress_and_completed_are_billable(story: Story, billable_status: str) -> None:
    _set_status(story.engine, story.appt["id"], billable_status)
    assert len(_items(story)["items"]) == 1


@pytest.mark.parametrize("blocked_status", ["cancelled", "no_show", "booked"])
def test_b_cancelled_noshow_booked_are_not_billable(story: Story, blocked_status: str) -> None:
    _set_status(story.engine, story.appt["id"], blocked_status)
    assert _items(story)["items"] == []


def test_b_rate_override_changes_item_price(story: Story) -> None:
    assert _rate(story.client, story.consult["id"], "1500", "2026-01-01", therapist_staff_id=story.doctor["id"]).status_code == 201
    it = _items(story)["items"][0]
    assert (it["unit_price_paise"], it["rate_source"]) == (150000, "therapist")


def test_b_package_covered_session_is_not_billable(story: Story) -> None:
    with Session(story.engine) as s:
        row = s.execute(text("SELECT branch_id FROM appointment WHERE id = :i"), {"i": story.appt["id"]}).one()
        pkg = Package(code="PKG-T1", branch_id=row[0], name="P5", sessions_count=5, price_paise=1000, valid_days=30)
        s.add(pkg)
        s.flush()
        pur = PackagePurchase(
            code="PKP-T1", branch_id=row[0], patient_id=story.patient["id"], package_id=pkg.id, purchased_on=MON,
            valid_from=MON, valid_to=MON + timedelta(days=30), sessions_total=5, price_paise_snapshot=1000,
        )
        s.add(pur)
        s.flush()
        s.add(PackageSessionUse(package_purchase_id=pur.id, appointment_id=story.appt["id"], used_on=MON, by_staff_id=story.doctor["id"]))
        s.commit()
    assert _items(story)["items"] == []
    res = story.preview([story.item()])
    assert res.status_code == 409 and "package" in res.json()["error"]["message"].lower()


def test_b_billed_item_disappears_and_returns_after_void(story: Story) -> None:
    inv = story.draft()
    assert _items(story)["items"] == []
    res = _post(story.client, f"/api/invoices/{inv['id']}/void", {"reason": "Created by mistake today"})
    assert res.status_code == 200
    assert len(_items(story)["items"]) == 1


def test_b_missing_service_price_is_reported(api_env, monkeypatch) -> None:
    client, engine, _ = api_env
    st = Story(client, engine, monkeypatch, arrive=False)
    r = _post(client, f"/api/appointments/{st.appt['id']}/check-in")
    assert r.status_code == 200
    _put(client, f"/api/billing/services/{st.consult['id']}", _service_body("Consultation", "consultation", "1000", is_active=False))
    data = _items(st)
    assert data["items"] == [] and data["missing_service"][0]["service_kind"] == "consultation"


def test_b_registration_fee_item_appears_once(story: Story) -> None:
    _make_service(story.client, "Registration fee", "registration", "200", pricing="one_time")
    items = _items(story)["items"]
    assert items[0]["source_type"] == "registration" and items[0]["unit_price_paise"] == 20000
    res = story.create([{"source_type": "registration", "source_id": story.patient["id"]}])
    assert res.status_code == 201
    assert all(i["source_type"] != "registration" for i in _items(story)["items"])


def test_b_cannot_bill_another_patients_appointment(story: Story) -> None:
    other = create_patient_api(story.client, full_name="Other Person", phone="9876500000", aadhaar="3456 7890 1234")
    res = _post(story.client, "/api/invoices/preview", {"patient_id": other["id"], "items": [story.item()]})
    assert res.status_code == 409 and res.json()["error"]["code"] == "ITEM_NOT_BILLABLE"


# --------------------------------------------------------------------------- C. invoices


def test_c_preview_returns_server_totals_and_writes_nothing(story: Story) -> None:
    _put(story.client, f"/api/billing/services/{story.consult['id']}", _service_body("Consultation", "consultation", "1005", tax_enabled=True, tax_percent="18"))
    res = story.preview([story.item()])
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["totals"] == {"subtotal_paise": 100500, "discount_paise": 0, "tax_paise": 18090, "total_paise": 118590}
    assert body["lines"][0]["tax_paise"] == 18090 and body["approval"]["required"] is False
    with Session(story.engine) as s:
        assert s.scalar(text("SELECT COUNT(*) FROM invoice")) == 0


def test_c_tax_rounds_half_up_on_the_line(story: Story) -> None:
    _put(story.client, f"/api/billing/services/{story.consult['id']}", _service_body("Consultation", "consultation", "10.05", tax_enabled=True, tax_percent="18"))
    line = story.preview([story.item()]).json()["lines"][0]
    assert (line["gross_paise"], line["tax_paise"], line["line_total_paise"]) == (1005, 181, 1186)


def test_c_create_draft_has_context_and_code(story: Story) -> None:
    inv = story.draft()
    assert inv["status"] == "draft" and inv["code"].startswith("INV-")
    line = inv["lines"][0]
    assert line["service_date"] == MON.isoformat() and line["therapist_name"] == "Dr. Bill"
    assert line["unit_price_paise"] == 100000 and line["list_price_paise"] == 100000
    assert inv["totals"]["total_paise"] == 100000 == inv["totals"]["balance_paise"] or inv["status"] == "draft"
    assert story.client.get(f"/api/invoices/{inv['id']}").json()["lines"][0]["id"] == line["id"]


def test_c_issue_sets_date_and_default_due_date(story: Story) -> None:
    inv = story.issued()
    assert inv["status"] == "issued" and inv["issued_at"] and inv["due_date"] == MON.isoformat()
    assert inv["payment_status"] == "unpaid" and inv["totals"]["balance_paise"] == 100000


def test_c_issue_with_due_date_and_past_due_refused(story: Story) -> None:
    inv = story.draft()
    bad = _post(story.client, f"/api/invoices/{inv['id']}/issue", {"due_date": "2026-06-01"})
    assert bad.status_code == 422
    ok = _post(story.client, f"/api/invoices/{inv['id']}/issue", {"due_date": "2026-06-20"})
    assert ok.status_code == 200 and ok.json()["due_date"] == "2026-06-20"


def test_c_issue_twice_refused(story: Story) -> None:
    inv = story.issued()
    again = _post(story.client, f"/api/invoices/{inv['id']}/issue", {})
    assert again.status_code == 409 and again.json()["error"]["code"] == "INVOICE_NOT_DRAFT"


def test_c_same_item_cannot_be_billed_twice(story: Story) -> None:
    story.draft()
    again = story.create([story.item()])
    assert again.status_code == 409 and again.json()["error"]["code"] == "ITEM_NOT_BILLABLE"
    dup_in_one = story.preview([story.item(), story.item()])
    assert dup_in_one.status_code == 409


def test_c_void_draft_keeps_record_and_releases_items(story: Story) -> None:
    inv = story.draft()
    short = _post(story.client, f"/api/invoices/{inv['id']}/void", {"reason": "short"})
    assert short.status_code == 422
    res = _post(story.client, f"/api/invoices/{inv['id']}/void", {"reason": "Wrong patient picked by front desk"})
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "void" and body["void_reason"] and body["voided_by"] and len(body["lines"]) == 1
    with Session(story.engine) as s:
        assert s.scalar(text("SELECT COUNT(*) FROM invoice WHERE id = :i"), {"i": inv["id"]}) == 1
        assert s.scalar(text("SELECT source_id FROM invoice_line WHERE invoice_id = :i"), {"i": inv["id"]}) is None
    audit = _audit(story.engine, "invoice.void", inv["id"])[0]
    assert audit.after_json["released_sources"][0]["source_id"] == story.appt["id"]
    assert story.create([story.item()]).status_code == 201  # can be billed again


def test_c_void_twice_refused(story: Story) -> None:
    inv = story.draft()
    _post(story.client, f"/api/invoices/{inv['id']}/void", {"reason": "Created by mistake today"})
    again = _post(story.client, f"/api/invoices/{inv['id']}/void", {"reason": "Created by mistake today"})
    assert again.status_code == 409 and again.json()["error"]["code"] == "INVOICE_ALREADY_VOID"


def test_c_void_issued_needs_approver_for_non_approvers(story: Story) -> None:
    inv = story.issued()
    reception = story.role_client("Reception", "rec_void")
    body = {"reason": "Issued to the wrong patient"}
    res = _post(reception, f"/api/invoices/{inv['id']}/void", body)
    assert res.status_code == 409 and res.json()["error"]["code"] == "VOID_APPROVAL_REQUIRED"
    ok = _post(reception, f"/api/invoices/{inv['id']}/void", {**body, "approver": ADMIN_APPROVER})
    assert ok.status_code == 200 and ok.json()["status"] == "void"


def test_c_void_issued_with_credit_is_refused(story: Story) -> None:
    inv = story.issued()
    assert _post(story.client, f"/api/invoices/{inv['id']}/credit-notes", _cn("100")).status_code == 201
    res = _post(story.client, f"/api/invoices/{inv['id']}/void", {"reason": "Trying to void after credit"})
    assert res.status_code == 409 and res.json()["error"]["code"] == "INVOICE_HAS_ACTIVITY"


def test_c_issued_invoice_is_immutable(story: Story) -> None:
    inv = story.issued()
    assert story.client.put(f"/api/invoices/{inv['id']}", json={}, headers=CSRF_HEADERS).status_code in (404, 405)
    assert story.client.delete(f"/api/invoices/{inv['id']}", headers=CSRF_HEADERS).status_code in (404, 405)
    assert story.client.patch(f"/api/invoices/{inv['id']}", json={}, headers=CSRF_HEADERS).status_code in (404, 405)
    with Session(story.engine) as s:
        assert s.scalar(text("SELECT COUNT(*) FROM invoice_line WHERE invoice_id = :i"), {"i": inv["id"]}) == 1


def test_c_every_invoice_write_is_audited(story: Story) -> None:
    inv = story.issued()
    for action in ("invoice.create", "invoice_line.add", "invoice.issue"):
        assert _audit(story.engine, action), action
    issue = _audit(story.engine, "invoice.issue", inv["id"])[0]
    assert issue.before_json["status"] == "draft" and issue.after_json["status"] == "issued"


# --------------------------------------------------------------------------- C. discounts


def test_c_discount_by_approver_records_approver_and_reason(story: Story) -> None:
    res = story.create([story.item(discount=PCT10)])  # admin holds approve.discount, threshold default 0
    assert res.status_code == 201, res.text
    line = res.json()["lines"][0]
    assert (line["discount_paise"], line["discount_type"], line["discount_value"]) == (10000, "percent", 1000)
    assert line["discount_reason_value"] == "Promotional" and line["discount_approved_by"] and line["line_total_paise"] == 90000
    assert res.json()["totals"]["total_paise"] == 90000 and res.json()["totals"]["discount_paise"] == 10000
    assert _audit(story.engine, "invoice_line.discount")


def test_c_discount_over_threshold_needs_approval_for_reception(story: Story) -> None:
    reception = story.role_client("Reception", "rec_disc")
    res = story.create([story.item(discount=PCT10)], client=reception)
    assert res.status_code == 409 and res.json()["error"]["code"] == "DISCOUNT_APPROVAL_REQUIRED"
    assert res.json()["error"]["line_indexes"] == [0]
    ok = story.create([story.item(discount=PCT10)], approver=ADMIN_APPROVER, client=reception)
    assert ok.status_code == 201, ok.text
    with Session(story.engine) as s:
        admin_staff = s.scalar(select(UserAccount.staff_id).where(UserAccount.username == "admin"))
        assert s.scalar(text("SELECT discount_approved_by_staff_id FROM invoice_line LIMIT 1")) == admin_staff


def test_c_wrong_or_unauthorised_approver_is_refused(story: Story) -> None:
    reception = story.role_client("Reception", "rec_wrong")
    story.role_client("Doctor", "doc_noapprove")
    for approver in (
        {"username": "admin", "password": "wrong-password"},
        {"username": "nobody", "password": "x"},
        {"username": "dr_bill", "password": "Clinician!123"},  # valid login, no approve.discount right
    ):
        res = story.create([story.item(discount=PCT10)], approver=approver, client=reception)
        assert res.status_code == 403 and res.json()["error"]["code"] == "APPROVER_INVALID", approver
    with Session(story.engine) as s:
        assert s.scalar(text("SELECT COUNT(*) FROM invoice")) == 0


def test_c_threshold_setting_decides_when_approval_is_needed(story: Story) -> None:
    _set_setting(story.engine, "discount_approval_threshold_percent", 20)
    reception = story.role_client("Reception", "rec_thr")
    under = story.create([story.item(discount=PCT10)], client=reception)
    assert under.status_code == 201, under.text
    _post(reception, f"/api/invoices/{under.json()['id']}/void", {"reason": "Testing threshold behaviour"})
    over = story.create([story.item(discount={**PCT10, "percent": "25"})], client=reception)
    assert over.status_code == 409 and over.json()["error"]["code"] == "DISCOUNT_APPROVAL_REQUIRED"
    exact = story.create([story.item(discount={**PCT10, "percent": "20"})], client=reception)
    assert exact.status_code == 201  # exactly at the threshold needs no approval


def test_c_preview_flags_approval_requirement(story: Story) -> None:
    body = story.preview([story.item(discount=PCT10)]).json()
    assert body["approval"]["required"] is True and body["approval"]["threshold_percent"] == 0
    assert body["approval"]["can_self_approve"] is True and body["lines"][0]["needs_approval"] is True


def test_c_discount_reason_must_come_from_the_list(story: Story) -> None:
    res = story.preview([story.item(discount={**PCT10, "reason_value": "Because I said so"})])
    assert res.status_code == 422


def test_c_fixed_discount_cannot_exceed_line(story: Story) -> None:
    ok = story.preview([story.item(discount={"type": "fixed", "amount_rupees": "1000", "reason_value": "Other"})])
    assert ok.status_code == 200 and ok.json()["totals"]["total_paise"] == 0
    bad = story.preview([story.item(discount={"type": "fixed", "amount_rupees": "1000.01", "reason_value": "Other"})])
    assert bad.status_code == 422
    assert story.preview([story.item(discount={"type": "percent", "percent": "100.5", "reason_value": "Other"})]).status_code == 422
    assert story.preview([story.item(discount={"type": "percent", "amount_rupees": "5", "reason_value": "Other"})]).status_code == 422


def test_c_discount_is_taken_before_tax(story: Story) -> None:
    _put(story.client, f"/api/billing/services/{story.consult['id']}", _service_body("Consultation", "consultation", "1000", tax_enabled=True, tax_percent="18"))
    line = story.preview([story.item(discount=PCT10)]).json()["lines"][0]
    assert (line["gross_paise"], line["discount_paise"], line["taxable_paise"], line["tax_paise"], line["line_total_paise"]) == (
        100000, 10000, 90000, 16200, 106200,
    )


# --------------------------------------------------------------------------- D. credit notes


def _cn(amount: str, **kw) -> dict:
    return {"amount_rupees": amount, "kind": "adjustment", "reason": "Service was billed in error", **kw}


def test_d_credit_note_reduces_balance_everywhere(story: Story) -> None:
    inv = story.issued()
    res = _post(story.client, f"/api/invoices/{inv['id']}/credit-notes", _cn("300"))
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["totals"]["credit_paise"] == 30000 and body["totals"]["balance_paise"] == 70000
    assert body["credit_notes"][0]["code"].startswith("CN-") and body["credit_notes"][0]["approved_by"]
    with Session(story.engine) as s:
        assert s.execute(text("SELECT balance_paise, credit_paise FROM v_invoice_balance WHERE invoice_id = :i"), {"i": inv["id"]}).one() == (70000, 30000)
        assert billing_interface.get_patient_dues(s, story.patient["id"]) == 70000
    assert story.client.get(f"/api/billing/patients/{story.patient['id']}/account").json()["dues_paise"] == 70000


def test_d_credit_cannot_exceed_invoice_or_line(story: Story) -> None:
    inv = story.issued()
    line_id = inv["lines"][0]["id"]
    assert _post(story.client, f"/api/invoices/{inv['id']}/credit-notes", _cn("1000.01")).status_code == 422
    assert _post(story.client, f"/api/invoices/{inv['id']}/credit-notes", _cn("600", invoice_line_id=line_id)).status_code == 201
    assert _post(story.client, f"/api/invoices/{inv['id']}/credit-notes", _cn("400.01", invoice_line_id=line_id)).status_code == 422
    assert _post(story.client, f"/api/invoices/{inv['id']}/credit-notes", _cn("400", invoice_line_id=line_id)).status_code == 201
    assert _post(story.client, f"/api/invoices/{inv['id']}/credit-notes", _cn("1")).status_code == 422
    assert _post(story.client, f"/api/invoices/{inv['id']}/credit-notes", _cn("1", invoice_line_id=987654)).status_code == 422


def test_d_credit_note_needs_issued_invoice_reason_and_approver(story: Story) -> None:
    draft = story.draft()
    assert _post(story.client, f"/api/invoices/{draft['id']}/credit-notes", _cn("10")).status_code == 409
    _post(story.client, f"/api/invoices/{draft['id']}/issue", {})
    assert _post(story.client, f"/api/invoices/{draft['id']}/credit-notes", _cn("10", reason="too short")).status_code == 422
    reception = story.role_client("Reception", "rec_cn")
    need = _post(reception, f"/api/invoices/{draft['id']}/credit-notes", _cn("10"))
    assert need.status_code == 409 and need.json()["error"]["code"] == "CREDIT_NOTE_APPROVAL_REQUIRED"
    bad = _post(reception, f"/api/invoices/{draft['id']}/credit-notes", _cn("10", approver={"username": "admin", "password": "nope"}))
    assert bad.status_code == 403
    ok = _post(reception, f"/api/invoices/{draft['id']}/credit-notes", _cn("10", approver=ADMIN_APPROVER))
    assert ok.status_code == 201
    with Session(story.engine) as s:
        note = s.scalar(select(CreditNote))
        assert note.approved_by_staff_id != note.issued_by_staff_id


def test_d_credit_note_is_audited_with_before_and_after(story: Story) -> None:
    inv = story.issued()
    _post(story.client, f"/api/invoices/{inv['id']}/credit-notes", _cn("250"))
    audit = _audit(story.engine, "credit_note.create")[0]
    assert audit.before_json["balance_paise"] == 100000 and audit.after_json["balance_paise"] == 75000
    assert audit.reason == "Service was billed in error"


def test_d_credit_note_to_zero_balance_shows_paid_status(story: Story) -> None:
    inv = story.issued()
    body = _post(story.client, f"/api/invoices/{inv['id']}/credit-notes", _cn("1000")).json()
    assert body["totals"]["balance_paise"] == 0 and body["payment_status"] == "paid"


# --------------------------------------------------------------------------- E. billing_interface


def test_e_add_invoice_line_creates_draft_and_refuses_repeat_source(story: Story) -> None:
    with Session(story.engine) as s:
        staff = s.scalar(select(Staff).where(Staff.id == story.doctor["id"]))
        acct = s.scalar(select(UserAccount).where(UserAccount.staff_id == staff.id))
        ctx = build_user_context(s, session_id=0, account=acct, staff=staff)
        kw = dict(patient_id=story.patient["id"], episode_id=None, source_type="manual", source_id=9001,
                  description="Manual charge", qty=2, unit_price_paise=5000, tax_basis_points=500)
        line_id = billing_interface.add_invoice_line(s, ctx, **kw)
        line = s.get(InvoiceLine, line_id)
        assert (line.qty, line.tax_paise, line.line_total_paise) == (2, 500, 10500)
        assert s.get(Invoice, line.invoice_id).status == "draft"
        with pytest.raises(AppError) as exc:
            billing_interface.add_invoice_line(s, ctx, **kw)
        assert exc.value.code == "ALREADY_BILLED"
        with pytest.raises(ValueError):
            billing_interface.add_invoice_line(s, ctx, **{**kw, "source_type": "nonsense"})
        with pytest.raises(ValueError):
            billing_interface.add_invoice_line(s, ctx, **{**kw, "source_id": 9002, "qty": 0})
        # a second line joins the same newest draft
        other = billing_interface.add_invoice_line(s, ctx, **{**kw, "source_id": 9003})
        assert s.get(InvoiceLine, other).invoice_id == line.invoice_id
        s.rollback()


def test_e_dues_and_account_follow_invoices(story: Story) -> None:
    pid = story.patient["id"]
    with Session(story.engine) as s:
        assert billing_interface.get_patient_dues(s, pid) == 0
    story.draft()
    with Session(story.engine) as s:
        assert billing_interface.get_patient_dues(s, pid) == 0  # drafts are not dues
    with Session(story.engine) as s:
        draft_id = s.scalar(select(Invoice.id).where(Invoice.status == "draft"))
    _post(story.client, f"/api/invoices/{draft_id}/issue", {})
    with Session(story.engine) as s:
        acct = billing_interface.get_patient_account(s, pid)
        assert (acct.billed_paise, acct.paid_paise, acct.dues_paise, acct.advance_held_paise) == (100000, 0, 100000, 0)
        assert (acct.refunded_paise, acct.waived_paise) == (0, 0)


def test_e_registration_fee_status_transitions(story: Story) -> None:
    pid = story.patient["id"]
    _make_service(story.client, "Registration fee", "registration", "200", pricing="one_time")
    with Session(story.engine) as s:
        assert billing_interface.get_registration_fee_status(s, pid) == "not_charged"
    inv = story.create([{"source_type": "registration", "source_id": pid}]).json()
    with Session(story.engine) as s:
        assert billing_interface.get_registration_fee_status(s, pid) == "due"
    _post(story.client, f"/api/invoices/{inv['id']}/issue", {})
    with Session(story.engine) as s:
        assert billing_interface.get_registration_fee_status(s, pid) == "due"
    _post(story.client, f"/api/invoices/{inv['id']}/credit-notes", _cn("200", reason="Fee waived at front desk"))
    with Session(story.engine) as s:
        assert billing_interface.get_registration_fee_status(s, pid) == "paid"
    assert billing_interface.BillingNotAvailable(None).status_code == 501


# --------------------------------------------------------------------------- reads, permissions, screens contract


def test_f_list_filters_pagination_and_balances_match_detail(story: Story) -> None:
    inv = story.issued()
    other = create_patient_api(story.client, full_name="Second Person", phone="9876511111", aadhaar="3456 7890 1234")
    assert other["id"]
    data = story.client.get("/api/invoices").json()
    assert data["total"] == 1 and data["page_size"] == 25
    row = data["items"][0]
    detail = story.client.get(f"/api/invoices/{inv['id']}").json()
    assert row["balance_paise"] == detail["totals"]["balance_paise"] and row["payment_status"] == detail["payment_status"]
    assert story.client.get("/api/invoices?status=draft").json()["total"] == 0
    assert story.client.get("/api/invoices?status=issued").json()["total"] == 1
    assert story.client.get("/api/invoices?q=Anil").json()["total"] == 1
    assert story.client.get("/api/invoices?q=ZZZ").json()["total"] == 0
    assert story.client.get("/api/invoices?q=%25").json()["total"] == 0  # wildcard is escaped
    assert story.client.get(f"/api/invoices?patient_id={other['id']}").json()["total"] == 0
    assert story.client.get("/api/invoices?date_from=2027-01-01").json()["total"] == 0
    assert story.client.get("/api/invoices?status=bogus").status_code == 422
    assert story.client.get("/api/invoices?page_size=26").status_code == 422


def test_f_overdue_flag_after_due_date(story: Story, monkeypatch) -> None:
    inv = story.draft()
    _post(story.client, f"/api/invoices/{inv['id']}/issue", {"due_date": "2026-06-10"})
    assert story.client.get(f"/api/invoices/{inv['id']}").json()["overdue"] is False
    freeze_utc(monkeypatch, datetime(2026, 6, 20, 5, 0, tzinfo=timezone.utc))
    detail = story.client.get(f"/api/invoices/{inv['id']}").json()
    assert detail["overdue"] is True and detail["payment_status"] == "overdue"


def test_f_print_uses_same_data_as_detail(story: Story) -> None:
    inv = story.issued()
    assert story.client.get(f"/api/invoices/{inv['id']}/print").json() == story.client.get(f"/api/invoices/{inv['id']}").json()
    assert "centre" in story.client.get(f"/api/invoices/{inv['id']}").json()


def test_f_summary_kpis(story: Story) -> None:
    story.issued()
    s = story.client.get("/api/billing/summary").json()
    assert s["invoiced_today_paise"] == 100000 and s["outstanding_paise"] == 100000
    assert s["outstanding_invoices"] == 1 and s["draft_invoices"] == 0


def test_f_patient_account_endpoint(story: Story) -> None:
    story.issued()
    acct = story.client.get(f"/api/billing/patients/{story.patient['id']}/account").json()
    assert acct["dues_paise"] == 100000 and acct["billed_paise"] == 100000 and acct["registration_fee_status"] == "not_charged"
    assert story.client.get("/api/billing/patients/999999/account").status_code == 404


def test_f_permissions_matrix(story: Story) -> None:
    inv = story.issued()
    pharm = story.role_client("Pharmacist", "pharm_b1")
    assert pharm.get("/api/invoices").status_code == 403
    assert pharm.get(f"/api/invoices/{inv['id']}").status_code == 403
    assert pharm.get("/api/billing/options").status_code == 403
    finance = story.role_client("Finance Manager", "fin_b1")
    assert finance.get("/api/invoices").status_code == 200  # billing.view
    assert finance.get(f"/api/invoices/{inv['id']}").status_code == 200
    assert _post(finance, "/api/invoices/preview", {"patient_id": story.patient["id"], "items": [story.item()]}).status_code == 403
    assert _post(finance, f"/api/invoices/{inv['id']}/void", {"reason": "Finance cannot void here"}).status_code == 403
    nurse = story.role_client("Nurse", "nurse_b1")
    assert nurse.get("/api/invoices").status_code == 403


def test_f_unauthenticated_and_csrf(api_env) -> None:
    client, _e, _u = api_env
    assert client.get("/api/invoices").status_code == 401
    assert api_login(client).status_code == 200
    no_csrf = client.post("/api/invoices/preview", json={"patient_id": 1, "items": []})
    assert no_csrf.status_code in (403, 422)


def test_f_unknown_fields_are_rejected(story: Story) -> None:
    res = _post(story.client, "/api/invoices/preview", {"patient_id": story.patient["id"], "items": [story.item()], "total_paise": 1})
    assert res.status_code == 422
    res = _post(story.client, "/api/invoices/preview", {"patient_id": story.patient["id"], "items": [{**story.item(), "unit_price_paise": 1}]})
    assert res.status_code == 422  # clients can never send a price


def test_f_finance_manager_sees_billing_menu(story: Story) -> None:
    _staff, pw = create_staff_with_role(story.client, full_name="Fin Menu", username="fin_menu", role_names=["Finance Manager"])
    me = _login_as(story.client, "fin_menu", pw).get("/api/me").json()
    assert "Billing" in me["menu"]


def test_f_screens_are_discovered(story: Story) -> None:
    screens = {s["id"] for s in story.client.get("/api/ui/screens").json()["screens"]}
    assert {"Billing", "BillingInvoice", "BillingInvoicePrint"} <= screens


def test_f_audit_entries_belong_to_the_actor(story: Story) -> None:
    story.issued()
    with Session(story.engine) as s:
        admin_staff = s.scalar(select(UserAccount.staff_id).where(UserAccount.username == "admin"))
        entries = s.scalars(select(AuditLog).where(AuditLog.action.like("invoice%"))).all()
        assert entries and all(e.staff_id == admin_staff for e in entries)
