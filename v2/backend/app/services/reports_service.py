"""Home KPI tiles and Branch Reports service."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy import exists, func, select, text
from sqlalchemy.orm import Session

from app.core.permissions import CurrentUser
from app.core.settings_registry import get_setting
from app.core.validation import FieldValidationError
from app.models.billing import Invoice, Payment, Refund
from app.models.care_plan import DuesWaiver, Followup
from app.models.catalogues import InventoryItem
from app.models.clinical import Appointment, Episode
from app.models.enums import (
    AppointmentKind,
    AppointmentStatus,
    AttendanceStatus,
    ExternalReferralStatus,
    FollowupStatus,
    InvoiceStatus,
    LabFlag,
    LabRequestStatus,
    LeaveRequestStatus,
    PatientStatus,
    PayrollRunStatus,
    PaymentKind,
    PaymentStatus,
    PayslipStatus,
    PrescriptionStatus,
    PurchaseOrderStatus,
    StaffStatus,
    enum_values,
)
from app.models.foundation import Staff, StaffBranch
from app.models.patients import Patient
from app.models.pharmacy_lab import (
    Dispense,
    ExternalReferral,
    LabRequest,
    LabRequestTest,
    LabResult,
    POLine,
    Prescription,
    PurchaseOrder,
    StockBatch,
)
from app.models.staff_ops import Attendance, LeaveRequest, PayrollRun, Payslip
from app.schemas.admin import paise_to_rupees_str
from app.schemas.hr_reports import (
    ClinicianWorkloadOut,
    CountBucketOut,
    HomeSummaryOut,
    HomeTileOut,
    LabHrReportOut,
    OperationsReportOut,
    PharmacyExpiringBatchOut,
    PharmacyReportOut,
    PharmacyStockItemReportOut,
    ReportModeBreakdownOut,
    RevenueReportOut,
)
from app.services.availability import branch_today_local
from app.services.billing_service import signed_paise_to_rupees_str
from app.services.hr_ops_service import _attendance_out


def _utc_bounds(d_from: date, d_to: date, tz_name: str) -> tuple[datetime, datetime]:
    tz = ZoneInfo(tz_name)
    start = datetime.combine(d_from, time.min, tzinfo=tz).astimezone(timezone.utc)
    end = (datetime.combine(d_to, time.min, tzinfo=tz) + timedelta(days=1)).astimezone(timezone.utc)
    return start, end


def _validate_range(date_from: date | None, date_to: date | None, tz_name: str) -> tuple[date, date]:
    today = branch_today_local(tz_name)
    d_to = date_to or today
    d_from = date_from or (d_to - timedelta(days=29))
    if d_to < d_from:
        raise FieldValidationError({"date_to": "End date must be on or after start date."})
    if (d_to - d_from).days > 366:
        raise FieldValidationError({"date_to": "Report range cannot exceed 366 days."})
    return d_from, d_to


def get_home_summary(db: Session, ctx: CurrentUser) -> HomeSummaryOut:
    today = branch_today_local(ctx.branch_timezone)
    day_start, day_end = _utc_bounds(today, today, ctx.branch_timezone)

    st = db.get(Staff, ctx.staff_id)
    assert st is not None
    my_att = db.scalar(
        select(Attendance).where(Attendance.staff_id == ctx.staff_id, Attendance.attendance_date == today)
    )
    my_pending_leaves = int(
        db.scalar(
            select(func.count(LeaveRequest.id)).where(
                LeaveRequest.staff_id == ctx.staff_id,
                LeaveRequest.status == LeaveRequestStatus.REQUESTED.value,
            )
        )
        or 0
    )

    tiles: list[HomeTileOut] = []

    if ctx.has_permission("calendar.book", "view"):
        appts_today = int(
            db.scalar(
                select(func.count(Appointment.id)).where(
                    Appointment.branch_id == ctx.branch_id,
                    Appointment.starts_at >= day_start,
                    Appointment.starts_at < day_end,
                    Appointment.status != AppointmentStatus.CANCELLED.value,
                )
            )
            or 0
        )
        arrived_today = int(
            db.scalar(
                select(func.count(Appointment.id)).where(
                    Appointment.branch_id == ctx.branch_id,
                    Appointment.starts_at >= day_start,
                    Appointment.starts_at < day_end,
                    Appointment.status == AppointmentStatus.ARRIVED.value,
                )
            )
            or 0
        )
        due_followups = int(
            db.scalar(
                select(func.count(Followup.id))
                .join(Episode, Episode.id == Followup.episode_id)
                .where(
                    Episode.branch_id == ctx.branch_id,
                    Followup.status == FollowupStatus.DUE.value,
                    Followup.due_on <= today,
                )
            )
            or 0
        )
        tiles.append(
            HomeTileOut(
                id="appts_today",
                label="Today's appointments",
                value=str(appts_today),
                subtitle=f"{arrived_today} checked in / waiting",
                nav_view="calendar",
                tone="soft",
            )
        )
        tiles.append(
            HomeTileOut(
                id="followups_due",
                label="Follow-ups due",
                value=str(due_followups),
                subtitle="Due today or overdue",
                nav_view="calendar",
                nav_tab="Follow-ups due",
                tone="notice" if due_followups > 0 else "default",
            )
        )

    if ctx.has_permission("patients.list", "view"):
        active_pts = int(
            db.scalar(
                select(func.count(Patient.id)).where(
                    Patient.home_branch_id == ctx.branch_id,
                    Patient.status == PatientStatus.ACTIVE.value,
                )
            )
            or 0
        )
        flag_days = int(get_setting(db, ctx.branch_id, "unattended_registration_flag_days"))
        cutoff = datetime.now(timezone.utc) - timedelta(days=flag_days)
        unbooked = int(
            db.scalar(
                select(func.count(Patient.id)).where(
                    Patient.home_branch_id == ctx.branch_id,
                    Patient.status == PatientStatus.ACTIVE.value,
                    Patient.registered_at <= cutoff,
                    ~exists(select(Appointment.id).where(Appointment.patient_id == Patient.id)),
                    ~exists(select(Episode.id).where(Episode.patient_id == Patient.id)),
                )
            )
            or 0
        )
        tiles.append(
            HomeTileOut(
                id="active_patients",
                label="Active patients",
                value=str(active_pts),
                subtitle=f"{unbooked} unattended > {flag_days}d",
                nav_view="patients",
                tone="default",
            )
        )

    if ctx.has_permission("billing.collect", "view"):
        total_dues = int(
            db.execute(
                text(
                    """
                    SELECT COALESCE(SUM(vpb.dues_paise), 0)
                    FROM v_patient_balance vpb
                    JOIN patient p ON p.id = vpb.patient_id
                    WHERE p.home_branch_id = :bid
                    """
                ),
                {"bid": ctx.branch_id},
            ).scalar_one()
            or 0
        )
        today_coll = int(
            db.scalar(
                select(func.coalesce(func.sum(Payment.amount_paise), 0)).where(
                    Payment.branch_id == ctx.branch_id,
                    Payment.business_date == today,
                    Payment.status == PaymentStatus.VALID.value,
                )
            )
            or 0
        )
        tiles.append(
            HomeTileOut(
                id="billing_dues",
                label="Patient dues",
                value=f"Rs. {paise_to_rupees_str(total_dues)}",
                subtitle=f"Collected today: Rs. {paise_to_rupees_str(today_coll)}",
                nav_view="billing",
                nav_tab="Patient Dues",
                tone="notice" if total_dues > 0 else "success",
            )
        )

    if ctx.has_permission("pharmacy", "view"):
        pending_rx = int(
            db.scalar(
                select(func.count(Prescription.id)).where(
                    Prescription.branch_id == ctx.branch_id,
                    Prescription.status.in_([PrescriptionStatus.PENDING.value, PrescriptionStatus.PART_DISPENSED.value]),
                )
            )
            or 0
        )
        low_stock = int(
            db.execute(
                text(
                    """
                    SELECT COUNT(*) FROM (
                        SELECT ii.id, ii.reorder_level, COALESCE(SUM(v.qty_on_hand), 0) AS qty
                        FROM inventory_item ii
                        LEFT JOIN stock_batch sb ON sb.item_id = ii.id
                        LEFT JOIN v_stock_on_hand v ON v.batch_id = sb.id
                        WHERE ii.branch_id = :bid AND ii.is_active = 1
                        GROUP BY ii.id, ii.reorder_level
                        HAVING COALESCE(SUM(v.qty_on_hand), 0) <= ii.reorder_level
                    ) sub
                    """
                ),
                {"bid": ctx.branch_id},
            ).scalar_one()
            or 0
        )
        tiles.append(
            HomeTileOut(
                id="pharmacy_queue",
                label="Pharmacy queue",
                value=str(pending_rx),
                subtitle=f"{low_stock} low-stock items",
                nav_view="pharmacy",
                tone="notice" if low_stock > 0 or pending_rx > 0 else "default",
            )
        )

    if ctx.has_permission("lab", "view"):
        open_lab = int(
            db.scalar(
                select(func.count(LabRequest.id)).where(
                    LabRequest.branch_id == ctx.branch_id,
                    LabRequest.status.in_(
                        [LabRequestStatus.REQUESTED.value, LabRequestStatus.COLLECTED.value, LabRequestStatus.RESULTED.value]
                    ),
                )
            )
            or 0
        )
        awaiting_rel = int(
            db.scalar(
                select(func.count(LabRequest.id)).where(
                    LabRequest.branch_id == ctx.branch_id,
                    LabRequest.status == LabRequestStatus.RESULTED.value,
                )
            )
            or 0
        )
        tiles.append(
            HomeTileOut(
                id="lab_orders",
                label="Open lab orders",
                value=str(open_lab),
                subtitle=f"{awaiting_rel} awaiting release",
                nav_view="lab",
                tone="soft",
            )
        )

    if ctx.has_permission("admin", "view"):
        pending_leaves = int(
            db.scalar(
                select(func.count(LeaveRequest.id))
                .join(StaffBranch, StaffBranch.staff_id == LeaveRequest.staff_id)
                .where(
                    StaffBranch.branch_id == ctx.branch_id,
                    LeaveRequest.status == LeaveRequestStatus.REQUESTED.value,
                )
            )
            or 0
        )
        tiles.append(
            HomeTileOut(
                id="hr_leave_approvals",
                label="Leave requests",
                value=str(pending_leaves),
                subtitle="Pending admin review",
                nav_view="admin",
                nav_tab="Time and pay",
                tone="notice" if pending_leaves > 0 else "default",
            )
        )

    return HomeSummaryOut(
        today=today,
        branch_name=ctx.branch_name,
        my_attendance=_attendance_out(st, my_att, today),
        my_pending_leave_count=my_pending_leaves,
        tiles=tiles,
    )


def get_revenue_report(
    db: Session,
    ctx: CurrentUser,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
) -> RevenueReportOut:
    d_from, d_to = _validate_range(date_from, date_to, ctx.branch_timezone)
    start_utc, end_utc = _utc_bounds(d_from, d_to, ctx.branch_timezone)

    total_invoiced = int(
        db.execute(
            text(
                """
                SELECT COALESCE(SUM(vib.total_paise), 0)
                FROM invoice i
                JOIN v_invoice_balance vib ON vib.invoice_id = i.id
                WHERE i.branch_id = :bid AND i.status = 'issued'
                  AND i.issued_at >= :s AND i.issued_at < :e
                """
            ),
            {"bid": ctx.branch_id, "s": start_utc, "e": end_utc},
        ).scalar_one()
        or 0
    )

    payments = db.scalars(
        select(Payment).where(
            Payment.branch_id == ctx.branch_id,
            Payment.status == PaymentStatus.VALID.value,
            Payment.business_date >= d_from,
            Payment.business_date <= d_to,
        )
    ).all()
    refunds = db.scalars(
        select(Refund).where(
            Refund.branch_id == ctx.branch_id,
            Refund.refunded_at >= start_utc,
            Refund.refunded_at < end_utc,
        )
    ).all()

    buckets: dict[str, dict[str, int]] = {}
    for p in payments:
        b = buckets.setdefault(p.method_value, {"coll": 0, "ref": 0, "cnt": 0})
        b["coll"] += p.amount_paise
        b["cnt"] += 1
    for r in refunds:
        b = buckets.setdefault(r.method_value, {"coll": 0, "ref": 0, "cnt": 0})
        b["ref"] += r.amount_paise
        b["cnt"] += 1

    total_coll = sum(p.amount_paise for p in payments)
    total_adv = sum(p.amount_paise for p in payments if p.kind == PaymentKind.ADVANCE_DEPOSIT.value)
    total_ref = sum(r.amount_paise for r in refunds)
    net_coll = total_coll - total_ref

    bal_row = db.execute(
        text(
            """
            SELECT COALESCE(SUM(vpb.dues_paise), 0), COALESCE(SUM(vpb.advance_held_paise), 0)
            FROM v_patient_balance vpb
            JOIN patient p ON p.id = vpb.patient_id
            WHERE p.home_branch_id = :bid
            """
        ),
        {"bid": ctx.branch_id},
    ).one()
    dues_p = int(bal_row[0] or 0)
    adv_held_p = int(bal_row[1] or 0)

    waived_p = int(
        db.scalar(
            select(func.coalesce(func.sum(DuesWaiver.amount_paise), 0))
            .join(Episode, Episode.id == DuesWaiver.episode_id)
            .where(
                Episode.branch_id == ctx.branch_id,
                DuesWaiver.at >= start_utc,
                DuesWaiver.at < end_utc,
            )
        )
        or 0
    )

    by_mode = [
        ReportModeBreakdownOut(
            method_value=mode,
            collected_paise=b["coll"],
            collected_rupees=paise_to_rupees_str(b["coll"]),
            refunded_paise=b["ref"],
            refunded_rupees=paise_to_rupees_str(b["ref"]),
            net_paise=b["coll"] - b["ref"],
            net_rupees=signed_paise_to_rupees_str(b["coll"] - b["ref"]),
            tx_count=b["cnt"],
        )
        for mode, b in sorted(buckets.items())
    ]

    return RevenueReportOut(
        date_from=d_from,
        date_to=d_to,
        total_invoiced_paise=total_invoiced,
        total_invoiced_rupees=paise_to_rupees_str(total_invoiced),
        total_collected_paise=total_coll,
        total_collected_rupees=paise_to_rupees_str(total_coll),
        total_advance_paise=total_adv,
        total_advance_rupees=paise_to_rupees_str(total_adv),
        total_refunded_paise=total_ref,
        total_refunded_rupees=paise_to_rupees_str(total_ref),
        net_collected_paise=net_coll,
        net_collected_rupees=signed_paise_to_rupees_str(net_coll),
        outstanding_dues_paise=dues_p,
        outstanding_dues_rupees=paise_to_rupees_str(dues_p),
        advance_held_paise=adv_held_p,
        advance_held_rupees=paise_to_rupees_str(adv_held_p),
        waived_paise=waived_p,
        waived_rupees=paise_to_rupees_str(waived_p),
        by_mode=by_mode,
    )


def get_operations_report(
    db: Session,
    ctx: CurrentUser,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
) -> OperationsReportOut:
    d_from, d_to = _validate_range(date_from, date_to, ctx.branch_timezone)
    start_utc, end_utc = _utc_bounds(d_from, d_to, ctx.branch_timezone)

    new_pts = int(
        db.scalar(
            select(func.count(Patient.id)).where(
                Patient.home_branch_id == ctx.branch_id,
                Patient.registered_at >= start_utc,
                Patient.registered_at < end_utc,
            )
        )
        or 0
    )
    eps_opened = int(
        db.scalar(
            select(func.count(Episode.id)).where(
                Episode.branch_id == ctx.branch_id,
                Episode.opened_at >= start_utc,
                Episode.opened_at < end_utc,
            )
        )
        or 0
    )
    appts = db.scalars(
        select(Appointment).where(
            Appointment.branch_id == ctx.branch_id,
            Appointment.starts_at >= start_utc,
            Appointment.starts_at < end_utc,
        )
    ).all()

    status_counts = {s: 0 for s in enum_values(AppointmentStatus)}
    kind_counts = {k: 0 for k in enum_values(AppointmentKind)}
    staff_stats: dict[int, dict[str, int]] = {}
    for a in appts:
        status_counts[a.status] = status_counts.get(a.status, 0) + 1
        kind_counts[a.kind] = kind_counts.get(a.kind, 0) + 1
        st = staff_stats.setdefault(a.staff_id, {"total": 0, "done": 0, "ns": 0})
        if a.status != AppointmentStatus.CANCELLED.value:
            st["total"] += 1
        if a.status == AppointmentStatus.COMPLETED.value:
            st["done"] += 1
        if a.status == AppointmentStatus.NO_SHOW.value:
            st["ns"] += 1

    staff_map = (
        {s.id: s.full_name for s in db.scalars(select(Staff).where(Staff.id.in_(list(staff_stats.keys())))).all()}
        if staff_stats
        else {}
    )
    workload = [
        ClinicianWorkloadOut(
            staff_id=sid,
            staff_name=staff_map.get(sid, "Clinician"),
            total_appointments=d["total"],
            completed_count=d["done"],
            no_show_count=d["ns"],
        )
        for sid, d in sorted(staff_stats.items(), key=lambda kv: kv[1]["total"], reverse=True)
    ]

    fu_due = int(
        db.scalar(
            select(func.count(Followup.id))
            .join(Episode, Episode.id == Followup.episode_id)
            .where(
                Episode.branch_id == ctx.branch_id,
                Followup.status == FollowupStatus.DUE.value,
                Followup.due_on >= d_from,
                Followup.due_on <= d_to,
            )
        )
        or 0
    )
    fu_done = int(
        db.scalar(
            select(func.count(Followup.id))
            .join(Episode, Episode.id == Followup.episode_id)
            .where(
                Episode.branch_id == ctx.branch_id,
                Followup.status == FollowupStatus.DONE.value,
                Followup.due_on >= d_from,
                Followup.due_on <= d_to,
            )
        )
        or 0
    )

    return OperationsReportOut(
        date_from=d_from,
        date_to=d_to,
        new_patients_count=new_pts,
        episodes_opened_count=eps_opened,
        total_appointments=len(appts),
        followups_due=fu_due,
        followups_done=fu_done,
        appointments_by_status=[
            CountBucketOut(key=k, label=k.replace("_", " ").capitalize(), count=v)
            for k, v in status_counts.items()
        ],
        appointments_by_kind=[
            CountBucketOut(key=k, label=k.replace("_", " ").capitalize(), count=v)
            for k, v in kind_counts.items()
        ],
        clinician_workload=workload,
    )


def get_pharmacy_report(
    db: Session,
    ctx: CurrentUser,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
) -> PharmacyReportOut:
    d_from, d_to = _validate_range(date_from, date_to, ctx.branch_timezone)
    start_utc, end_utc = _utc_bounds(d_from, d_to, ctx.branch_timezone)
    today = branch_today_local(ctx.branch_timezone)
    expiry_horizon = today + timedelta(days=90)

    items = db.scalars(
        select(InventoryItem)
        .where(InventoryItem.branch_id == ctx.branch_id, InventoryItem.is_active.is_(True))
        .order_by(InventoryItem.name.asc())
    ).all()
    item_ids = [it.id for it in items]
    batches = (
        db.scalars(select(StockBatch).where(StockBatch.item_id.in_(item_ids))).all()
        if item_ids
        else []
    )
    batch_qty: dict[int, int] = {}
    if batches:
        rows = db.execute(text("SELECT batch_id, qty_on_hand FROM v_stock_on_hand")).all()
        batch_qty = {int(r[0]): int(r[1] or 0) for r in rows}

    item_qty: dict[int, int] = {}
    item_val: dict[int, int] = {}
    expiring: list[PharmacyExpiringBatchOut] = []
    item_by_id = {it.id: it for it in items}
    for b in batches:
        q = max(0, batch_qty.get(b.id, 0))
        item_qty[b.item_id] = item_qty.get(b.item_id, 0) + q
        item_val[b.item_id] = item_val.get(b.item_id, 0) + (q * b.cost_paise)
        if q > 0 and b.expiry_date is not None and b.expiry_date <= expiry_horizon:
            it = item_by_id[b.item_id]
            expiring.append(
                PharmacyExpiringBatchOut(
                    item_code=it.code,
                    item_name=it.name,
                    batch_no=b.batch_no,
                    expiry_date=b.expiry_date,
                    qty_on_hand=q,
                )
            )

    item_outs = [
        PharmacyStockItemReportOut(
            item_code=it.code,
            item_name=it.name,
            kind=it.kind,
            unit=it.unit,
            qty_on_hand=item_qty.get(it.id, 0),
            reorder_level=it.reorder_level,
            low_stock=item_qty.get(it.id, 0) <= it.reorder_level,
            stock_value_paise=item_val.get(it.id, 0),
            stock_value_rupees=paise_to_rupees_str(item_val.get(it.id, 0)),
        )
        for it in items
    ]
    total_val = sum(x.stock_value_paise for x in item_outs)
    low_cnt = sum(1 for x in item_outs if x.low_stock)

    rx_total = int(
        db.scalar(
            select(func.count(Prescription.id)).where(
                Prescription.branch_id == ctx.branch_id,
                Prescription.created_at >= start_utc,
                Prescription.created_at < end_utc,
            )
        )
        or 0
    )
    rx_disp = int(
        db.scalar(
            select(func.count(Prescription.id)).where(
                Prescription.branch_id == ctx.branch_id,
                Prescription.status == PrescriptionStatus.DISPENSED.value,
                Prescription.created_at >= start_utc,
                Prescription.created_at < end_utc,
            )
        )
        or 0
    )
    disp_units = int(
        db.scalar(
            select(func.coalesce(func.sum(Dispense.qty), 0))
            .join(StockBatch, StockBatch.id == Dispense.batch_id)
            .join(InventoryItem, InventoryItem.id == StockBatch.item_id)
            .where(
                InventoryItem.branch_id == ctx.branch_id,
                Dispense.at >= start_utc,
                Dispense.at < end_utc,
            )
        )
        or 0
    )

    po_rows = db.scalars(
        select(PurchaseOrder).where(
            PurchaseOrder.branch_id == ctx.branch_id,
            PurchaseOrder.created_at >= start_utc,
            PurchaseOrder.created_at < end_utc,
            PurchaseOrder.status != PurchaseOrderStatus.CANCELLED.value,
        )
    ).all()
    po_ids = [p.id for p in po_rows]
    po_val = 0
    if po_ids:
        po_lines = db.scalars(select(POLine).where(POLine.po_id.in_(po_ids))).all()
        po_val = sum(ln.qty_ordered * ln.cost_paise for ln in po_lines)

    return PharmacyReportOut(
        date_from=d_from,
        date_to=d_to,
        total_active_items=len(items),
        low_stock_count=low_cnt,
        total_stock_value_paise=total_val,
        total_stock_value_rupees=paise_to_rupees_str(total_val),
        prescriptions_total=rx_total,
        prescriptions_dispensed=rx_disp,
        dispense_units_total=disp_units,
        po_total_count=len(po_rows),
        po_ordered_value_paise=po_val,
        po_ordered_value_rupees=paise_to_rupees_str(po_val),
        items=item_outs,
        expiring_batches=sorted(expiring, key=lambda e: e.expiry_date),
    )


def get_lab_hr_report(
    db: Session,
    ctx: CurrentUser,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
) -> LabHrReportOut:
    d_from, d_to = _validate_range(date_from, date_to, ctx.branch_timezone)
    start_utc, end_utc = _utc_bounds(d_from, d_to, ctx.branch_timezone)

    lab_reqs = db.scalars(
        select(LabRequest).where(
            LabRequest.branch_id == ctx.branch_id,
            LabRequest.created_at >= start_utc,
            LabRequest.created_at < end_utc,
        )
    ).all()
    lab_status = {s: 0 for s in enum_values(LabRequestStatus)}
    for r in lab_reqs:
        lab_status[r.status] = lab_status.get(r.status, 0) + 1

    ext_sent = int(
        db.scalar(
            select(func.count(ExternalReferral.id))
            .join(LabRequestTest, LabRequestTest.id == ExternalReferral.lab_request_test_id)
            .join(LabRequest, LabRequest.id == LabRequestTest.request_id)
            .where(
                LabRequest.branch_id == ctx.branch_id,
                ExternalReferral.sent_at >= start_utc,
                ExternalReferral.sent_at < end_utc,
            )
        )
        or 0
    )
    ext_recv = int(
        db.scalar(
            select(func.count(ExternalReferral.id))
            .join(LabRequestTest, LabRequestTest.id == ExternalReferral.lab_request_test_id)
            .join(LabRequest, LabRequest.id == LabRequestTest.request_id)
            .where(
                LabRequest.branch_id == ctx.branch_id,
                ExternalReferral.status == ExternalReferralStatus.RECEIVED.value,
                ExternalReferral.sent_at >= start_utc,
                ExternalReferral.sent_at < end_utc,
            )
        )
        or 0
    )
    abn_cnt = int(
        db.scalar(
            select(func.count(LabResult.id))
            .join(LabRequestTest, LabRequestTest.id == LabResult.lab_request_test_id)
            .join(LabRequest, LabRequest.id == LabRequestTest.request_id)
            .where(
                LabRequest.branch_id == ctx.branch_id,
                LabResult.flag_snapshot.in_([LabFlag.LOW.value, LabFlag.HIGH.value, LabFlag.ABNORMAL.value]),
                LabResult.created_at >= start_utc,
                LabResult.created_at < end_utc,
            )
        )
        or 0
    )

    branch_staff_ids = list(
        db.scalars(select(StaffBranch.staff_id).where(StaffBranch.branch_id == ctx.branch_id)).all()
    )
    att_counts = {s: 0 for s in enum_values(AttendanceStatus)}
    leave_counts = {s: 0 for s in enum_values(LeaveRequestStatus)}
    if branch_staff_ids:
        for att in db.scalars(
            select(Attendance).where(
                Attendance.staff_id.in_(branch_staff_ids),
                Attendance.attendance_date >= d_from,
                Attendance.attendance_date <= d_to,
            )
        ).all():
            att_counts[att.status] = att_counts.get(att.status, 0) + 1
        for lv in db.scalars(
            select(LeaveRequest).where(
                LeaveRequest.staff_id.in_(branch_staff_ids),
                LeaveRequest.from_date <= d_to,
                LeaveRequest.to_date >= d_from,
            )
        ).all():
            leave_counts[lv.status] = leave_counts.get(lv.status, 0) + 1

    latest_run = db.scalar(
        select(PayrollRun)
        .where(PayrollRun.branch_id == ctx.branch_id)
        .order_by(PayrollRun.month.desc(), PayrollRun.id.desc())
        .limit(1)
    )
    latest_net = 0
    latest_paid = 0
    latest_staff = 0
    if latest_run is not None:
        slips = db.scalars(select(Payslip).where(Payslip.run_id == latest_run.id)).all()
        latest_staff = len(slips)
        latest_net = sum(s.net_paise for s in slips)
        latest_paid = sum(1 for s in slips if s.status == PayslipStatus.PAID.value)

    return LabHrReportOut(
        date_from=d_from,
        date_to=d_to,
        lab_requests_total=len(lab_reqs),
        lab_requests_by_status=[
            CountBucketOut(key=k, label=k.replace("_", " ").capitalize(), count=v)
            for k, v in lab_status.items()
        ],
        external_referrals_sent=ext_sent,
        external_referrals_received=ext_recv,
        abnormal_results_count=abn_cnt,
        attendance_by_status=[
            CountBucketOut(key=k, label=k.replace("_", " ").capitalize(), count=v)
            for k, v in att_counts.items()
        ],
        leave_requests_by_status=[
            CountBucketOut(key=k, label=k.replace("_", " ").capitalize(), count=v)
            for k, v in leave_counts.items()
        ],
        latest_payroll_month=latest_run.month if latest_run else None,
        latest_payroll_net_paise=latest_net,
        latest_payroll_net_rupees=paise_to_rupees_str(latest_net),
        latest_payroll_paid_count=latest_paid,
        latest_payroll_staff_count=latest_staff,
    )
