"""Comprehensive Pharmacy and Lab module tests: items, suppliers, stock/Rule S8, POs, Rx dispense+billing, allergies, Lab orders, results/flags, referrals, and scope isolation."""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.billing import InvoiceLine
from app.models.enums import AllergySeverity
from app.models.foundation import AuditLog
from app.models.patients import PatientAllergy
from tests.conftest import CSRF_HEADERS, api_login


def _create_user_with_role(client, *, username: str, full_name: str, role_name: str):
    roles = client.get("/api/roles").json()
    role_id = next(r["id"] for r in roles if r["name"] == role_name)
    created = client.post(
        "/api/staff",
        json={"full_name": full_name, "username": username, "role_ids": [role_id]},
        headers=CSRF_HEADERS,
    )
    assert created.status_code == 201, created.text
    temp_pw = created.json()["temporary_password"]
    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
    assert api_login(client, username, temp_pw).status_code == 200
    assert (
        client.post(
            "/api/auth/change-password",
            json={"current_password": temp_pw, "new_password": "StrongPass!99"},
            headers=CSRF_HEADERS,
        ).status_code
        == 200
    )
    return created.json()["staff"]


def _register_patient(client, *, phone: str, aadhaar: str, full_name: str):
    res = client.post(
        "/api/patients",
        json={
            "full_name": full_name,
            "date_of_birth": "1990-05-15",
            "sex": "male",
            "phone": phone,
            "address_line": "42 Residency Road",
            "city": "Bengaluru",
            "id_type_value": "Aadhaar",
            "id_number": aadhaar,
        },
        headers=CSRF_HEADERS,
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_pharmacy_items_suppliers_po_stock_and_dispense_billing(api_env):
    client, engine, _url = api_env
    assert api_login(client).status_code == 200
    p1 = _register_patient(client, phone="9876543210", aadhaar="223456789012", full_name="Rohan Verma")
    p2 = _register_patient(client, phone="9876543211", aadhaar="334567890123", full_name="Unrelated Patient")

    # Add severe allergy on p1 for override check
    with Session(engine) as s:
        allergy = PatientAllergy(
            patient_id=p1["id"],
            substance="Ibuprofen NSAID",
            severity=AllergySeverity.SEVERE,
            reaction="Anaphylaxis risk",
            recorded_by_staff_id=1,
        )
        s.add(allergy)
        s.commit()

    # Unknown field rejected strictly
    bad_item = client.post(
        "/api/pharmacy/items",
        json={"name": "Paracetamol", "kind": "medicine", "unit": "tab", "mrp_rupees": "10.00", "extra_field": 1},
        headers=CSRF_HEADERS,
    )
    assert bad_item.status_code == 422

    # Create Pharmacist user, then login as Pharmacist
    pharm = _create_user_with_role(client, username="pharm_u1", full_name="Priya Pharm", role_name="Pharmacist")

    # Pharmacist CANNOT view general patient directory or unrelated patient detail
    assert client.get("/api/patients").status_code == 403
    assert client.get(f"/api/patients/{p2['id']}").status_code == 403

    # Create inventory item + supplier
    item_res = client.post(
        "/api/pharmacy/items",
        json={
            "name": "Ibuprofen 400mg",
            "kind": "medicine",
            "unit": "tablet",
            "reorder_level": 10,
            "mrp_rupees": "25.50",
            "tax_enabled": False,
            "tax_basis_points": 0,
            "requires_prescription": True,
        },
        headers=CSRF_HEADERS,
    )
    assert item_res.status_code == 201, item_res.text
    item_id = item_res.json()["id"]
    assert item_res.json()["mrp_paise"] == 2550

    sup_res = client.post(
        "/api/pharmacy/suppliers",
        json={"name": "MedLife Distributors", "phone": "08022223333", "email": "orders@medlife.example"},
        headers=CSRF_HEADERS,
    )
    assert sup_res.status_code == 201, sup_res.text
    sup_id = sup_res.json()["id"]

    # Purchase Order lifecycle: draft -> ordered -> partial receive -> full receive
    po = client.post(
        "/api/pharmacy/purchase-orders",
        json={
            "supplier_id": sup_id,
            "lines": [{"item_id": item_id, "qty_ordered": 20, "cost_rupees": "15.00"}],
        },
        headers=CSRF_HEADERS,
    )
    assert po.status_code == 201, po.text
    assert po.json()["code"].startswith("PO-")
    po_id = po.json()["id"]
    po_line_id = po.json()["lines"][0]["id"]

    ordered = client.post(f"/api/pharmacy/purchase-orders/{po_id}/order", headers=CSRF_HEADERS)
    assert ordered.status_code == 200
    assert ordered.json()["status"] == "ordered"

    expiry = (date.today() + timedelta(days=180)).isoformat()
    rec1 = client.post(
        f"/api/pharmacy/purchase-orders/{po_id}/receive",
        json={"items": [{"po_line_id": po_line_id, "qty": 12, "batch_no": "BATCH01", "expiry_date": expiry}]},
        headers=CSRF_HEADERS,
    )
    assert rec1.status_code == 200, rec1.text
    assert rec1.json()["status"] == "part_received"

    rec2 = client.post(
        f"/api/pharmacy/purchase-orders/{po_id}/receive",
        json={"items": [{"po_line_id": po_line_id, "qty": 8, "batch_no": "BATCH01", "expiry_date": expiry}]},
        headers=CSRF_HEADERS,
    )
    assert rec2.status_code == 200, rec2.text
    assert rec2.json()["status"] == "received"

    # Cancel draft PO test (10-500 char reason)
    po2 = client.post(
        "/api/pharmacy/purchase-orders",
        json={"supplier_id": sup_id, "lines": [{"item_id": item_id, "qty_ordered": 5, "cost_rupees": "15.00"}]},
        headers=CSRF_HEADERS,
    ).json()
    bad_cancel = client.post(
        f"/api/pharmacy/purchase-orders/{po2['id']}/cancel",
        json={"reason": "too short"},
        headers=CSRF_HEADERS,
    )
    assert bad_cancel.status_code == 422
    ok_cancel = client.post(
        f"/api/pharmacy/purchase-orders/{po2['id']}/cancel",
        json={"reason": "Duplicate purchase order raised by mistake during entry."},
        headers=CSRF_HEADERS,
    )
    assert ok_cancel.status_code == 200
    assert ok_cancel.json()["status"] == "cancelled"

    # Verify stock summary = 20 and Rule S8 blocks negative deduction (-25)
    stock = client.get("/api/pharmacy/stock").json()
    entry = next(s for s in stock if s["item"]["id"] == item_id)
    assert entry["qty_on_hand"] == 20
    batch_id = entry["batches"][0]["id"]

    neg_adj = client.post(
        "/api/pharmacy/stock/adjust",
        json={
            "item_id": item_id,
            "batch_no": "BATCH01",
            "qty_delta": -25,
            "movement_reason": "adjustment",
            "reason": "Testing Rule S8 non-negative stock guard on batch.",
        },
        headers=CSRF_HEADERS,
    )
    assert neg_adj.status_code == 409

    # Doctor creates prescription for p1
    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
    assert api_login(client).status_code == 200
    rx = client.post(
        "/api/pharmacy/prescriptions",
        json={
            "patient_id": p1["id"],
            "notes": "After meals",
            "items": [{"item_id": item_id, "qty": 4, "dose": "1 tab", "frequency": "BD", "duration": "2 days"}],
        },
        headers=CSRF_HEADERS,
    )
    assert rx.status_code == 201, rx.text
    rx_id = rx.json()["id"]
    rx_item_id = rx.json()["items"][0]["id"]
    assert rx.json()["code"].startswith("RX-")
    assert rx.json()["has_severe_allergy"] is True

    # Pharmacist sees p1 in prescription queue (but NOT p2)
    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
    api_login(client, "pharm_u1", "StrongPass!99")
    rx_list = client.get("/api/pharmacy/prescriptions").json()["items"]
    assert [r["patient_id"] for r in rx_list] == [p1["id"]]

    # Dispense without allergy override reason fails -> with 10+ char override reason succeeds
    blocked_disp = client.post(
        f"/api/pharmacy/prescriptions/{rx_id}/dispense",
        json={"lines": [{"prescription_item_id": rx_item_id, "batch_id": batch_id, "qty": 4}]},
        headers=CSRF_HEADERS,
    )
    assert blocked_disp.status_code in (400, 409)

    ok_disp = client.post(
        f"/api/pharmacy/prescriptions/{rx_id}/dispense",
        json={
            "lines": [{"prescription_item_id": rx_item_id, "batch_id": batch_id, "qty": 4}],
            "allergy_override_reason": "Prescribing physician confirmed tolerance with patient verbally.",
        },
        headers=CSRF_HEADERS,
    )
    assert ok_disp.status_code == 200, ok_disp.text
    assert ok_disp.json()["status"] == "dispensed"

    # Stock dropped from 20 -> 16 and patient billed 4 * 2550 = 10200 paise via add_invoice_line
    stock_after = next(s for s in client.get("/api/pharmacy/stock").json() if s["item"]["id"] == item_id)
    assert stock_after["qty_on_hand"] == 16
    with Session(engine) as s:
        pharm_line = s.scalar(
            select(InvoiceLine).where(
                InvoiceLine.source_type == "pharmacy",
                InvoiceLine.qty == 4,
                InvoiceLine.unit_price_paise == 2550,
            )
        )
        assert pharm_line is not None
        assert pharm_line.line_total_paise == 4 * 2550

        audit_count = s.scalar(select(func.count(AuditLog.id)).where(AuditLog.staff_id == pharm["id"]))
        assert audit_count and audit_count >= 5


def test_lab_orders_collect_billing_results_flags_release_and_scope(api_env):
    client, engine, _url = api_env
    assert api_login(client).status_code == 200
    p1 = _register_patient(client, phone="9811122233", aadhaar="345678901234", full_name="Lab Ordered Patient")
    p_other = _register_patient(client, phone="9811122234", aadhaar="456789012345", full_name="Other Unordered")

    # Create Lab technician user
    _create_user_with_role(client, username="lab_u1", full_name="Karan LabTech", role_name="Lab technician")

    # Lab tech CANNOT access patient directory
    assert client.get("/api/patients").status_code == 403
    assert client.get(f"/api/patients/{p_other['id']}").status_code == 403

    # Create lab test with numeric ref range (Hb 12.0 - 16.0 g/dL), price Rs. 450.00
    t_res = client.post(
        "/api/lab/tests",
        json={
            "name": "Complete Blood Count",
            "group_name": "Hematology",
            "price_rupees": "450.00",
            "parameters": [
                {"name": "Hemoglobin", "unit": "g/dL", "ref_low": "12.0", "ref_high": "16.0", "sort_order": 1},
            ],
        },
        headers=CSRF_HEADERS,
    )
    assert t_res.status_code == 201, t_res.text
    test_id = t_res.json()["id"]
    param_id = t_res.json()["parameters"][0]["id"]

    # Doctor orders test for p1
    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
    assert api_login(client).status_code == 200
    lr = client.post(
        "/api/lab/requests",
        json={"patient_id": p1["id"], "tests": [{"test_id": test_id, "is_external": False}]},
        headers=CSRF_HEADERS,
    )
    assert lr.status_code == 201, lr.text
    lr_id = lr.json()["id"]
    lrt_id = lr.json()["tests"][0]["id"]
    assert lr.json()["code"].startswith("LR-")
    assert lr.json()["status"] == "requested"

    # Lab tech logs in -> sees only p1's order -> collects sample -> bills Rs. 450.00 (45000 paise)
    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
    api_login(client, "lab_u1", "StrongPass!99")
    lr_list = client.get("/api/lab/requests").json()["items"]
    assert [r["patient_id"] for r in lr_list] == [p1["id"]]

    coll = client.post(f"/api/lab/requests/{lr_id}/collect", headers=CSRF_HEADERS)
    assert coll.status_code == 200, coll.text
    assert coll.json()["status"] == "collected"
    with Session(engine) as s:
        lab_line = s.scalar(
            select(InvoiceLine).where(
                InvoiceLine.source_type == "lab",
                InvoiceLine.source_id == lrt_id,
            )
        )
        assert lab_line is not None
        assert lab_line.line_total_paise == 45_000

    # Enter low numeric result (10.5 < 12.0) -> auto-computes flag "low"
    res_put = client.put(
        f"/api/lab/requests/{lr_id}/results",
        json={"results": [{"lab_request_test_id": lrt_id, "parameter_id": param_id, "value_numeric": "10.5"}]},
        headers=CSRF_HEADERS,
    )
    assert res_put.status_code == 200, res_put.text
    assert res_put.json()["status"] == "resulted"
    saved_res = res_put.json()["tests"][0]["results"][0]
    assert saved_res["flag_snapshot"] == "low"

    # Verify & release -> locks further edits
    rel = client.post(f"/api/lab/requests/{lr_id}/release", headers=CSRF_HEADERS)
    assert rel.status_code == 200, rel.text
    assert rel.json()["status"] == "released"

    locked = client.put(
        f"/api/lab/requests/{lr_id}/results",
        json={"results": [{"lab_request_test_id": lrt_id, "parameter_id": param_id, "value_numeric": "13.0"}]},
        headers=CSRF_HEADERS,
    )
    assert locked.status_code == 409

    # External referral flow + cancel request validation (10-500 chars)
    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
    assert api_login(client).status_code == 200
    lr2 = client.post(
        "/api/lab/requests",
        json={"patient_id": p1["id"], "tests": [{"test_id": test_id, "is_external": True}]},
        headers=CSRF_HEADERS,
    ).json()
    lrt2_id = lr2["tests"][0]["id"]

    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 200
    api_login(client, "lab_u1", "StrongPass!99")

    ref = client.post(
        f"/api/lab/requests/{lr2['id']}/external-referrals",
        json={"lab_request_test_id": lrt2_id, "external_lab_name": "Metropolis Reference Lab"},
        headers=CSRF_HEADERS,
    )
    assert ref.status_code == 201, ref.text
    ref_id = ref.json()["id"]
    assert ref.json()["status"] == "sent"

    rec = client.post(f"/api/lab/external-referrals/{ref_id}/receive", json={}, headers=CSRF_HEADERS)
    assert rec.status_code == 200
    assert rec.json()["status"] == "received"

    assert (
        client.post(f"/api/lab/requests/{lr2['id']}/cancel", json={"reason": "short"}, headers=CSRF_HEADERS).status_code
        == 422
    )
    can2 = client.post(
        f"/api/lab/requests/{lr2['id']}/cancel",
        json={"reason": "Patient declined external blood draw and asked to cancel."},
        headers=CSRF_HEADERS,
    )
    assert can2.status_code == 200
    assert can2.json()["status"] == "cancelled"
