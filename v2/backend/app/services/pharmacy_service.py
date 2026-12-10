"""Pharmacy, Stock, Batches, Suppliers, Purchase Orders, and Dispensing domain service."""
from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import status
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.config import ensure_utc, utc_now
from app.core.errors import AppError
from app.core.permissions import CurrentUser
from app.core.scope import visible_patient_filter
from app.core.validation import FieldValidationError, escape_like, validate_search_query
from app.db.codes import CODE_PREFIXES, next_code
from app.models.catalogues import InventoryItem, Supplier
from app.models.clinical import Episode
from app.models.enums import (
    AllergySeverity,
    InventoryKind,
    InvoiceSourceType,
    PrescriptionStatus,
    PurchaseOrderStatus,
    StockMovementReason,
    enum_values,
)
from app.models.foundation import Branch, Staff
from app.models.patients import Patient, PatientAllergy
from app.models.pharmacy_lab import (
    Dispense,
    GoodsReceipt,
    POLine,
    Prescription,
    PrescriptionItem,
    PurchaseOrder,
    StockBatch,
    StockMovement,
)
from app.schemas.admin import (
    InventoryItemCreateRequest,
    InventoryItemOut,
    InventoryItemUpdateRequest,
    SupplierCreateRequest,
    SupplierOut,
    SupplierUpdateRequest,
    paise_to_rupees_str,
    resolve_paise,
)
from app.schemas.patients import OptionItemOut
from app.schemas.pharmacy import (
    DispenseRecordOut,
    POCancelRequest,
    POCreateRequest,
    POLineOut,
    POReceiveRequest,
    PatientAllergyAlertOut,
    PharmacyOptionsOut,
    PrescriptionCancelRequest,
    PrescriptionCreateRequest,
    PrescriptionDispenseRequest,
    PrescriptionItemOut,
    PrescriptionOut,
    PrescriptionPageOut,
    PurchaseOrderOut,
    StockAdjustRequest,
    StockBatchOut,
    StockItemSummaryOut,
    StockMovementOut,
)
from app.services.availability import branch_today_local
from app.services.billing_interface import add_invoice_line


def _acquire_branch_lock(db: Session, branch_id: int) -> Branch | None:
    if db.bind is not None and db.bind.dialect.name == "sqlite":
        if not db.new and not db.dirty and not db.deleted:
            if db.in_transaction():
                db.rollback()
            db.execute(text("BEGIN IMMEDIATE"))
        return db.get(Branch, branch_id)
    return db.scalar(select(Branch).where(Branch.id == branch_id).with_for_update())


def _batch_on_hand_map(db: Session, batch_ids: list[int]) -> dict[int, int]:
    if not batch_ids:
        return {}
    placeholders = ", ".join(f":b_{i}" for i in range(len(batch_ids)))
    params = {f"b_{i}": bid for i, bid in enumerate(batch_ids)}
    rows = db.execute(
        text(f"SELECT batch_id, qty_on_hand FROM v_stock_on_hand WHERE batch_id IN ({placeholders})"),
        params,
    ).all()
    return {int(r[0]): int(r[1] or 0) for r in rows}


def _item_batches_with_stock(db: Session, item_ids: list[int]) -> dict[int, list[StockBatchOut]]:
    if not item_ids:
        return {}
    batches = db.scalars(
        select(StockBatch)
        .where(StockBatch.item_id.in_(item_ids))
        .order_by(StockBatch.expiry_date.is_(None).asc(), StockBatch.expiry_date.asc(), StockBatch.id.asc())
    ).all()
    qty_map = _batch_on_hand_map(db, [b.id for b in batches])
    grouped: dict[int, list[StockBatchOut]] = {}
    for b in batches:
        grouped.setdefault(b.item_id, []).append(
            StockBatchOut(
                id=b.id,
                item_id=b.item_id,
                batch_no=b.batch_no,
                expiry_date=b.expiry_date,
                cost_paise=b.cost_paise,
                cost_rupees=paise_to_rupees_str(b.cost_paise),
                qty_on_hand=qty_map.get(b.id, 0),
            )
        )
    return grouped


def _inv_out(row: InventoryItem) -> InventoryItemOut:
    return InventoryItemOut(
        id=row.id,
        code=row.code,
        branch_id=row.branch_id,
        name=row.name,
        kind=row.kind,
        unit=row.unit,
        reorder_level=row.reorder_level,
        mrp_paise=row.mrp_paise,
        mrp_rupees=paise_to_rupees_str(row.mrp_paise),
        tax_enabled=row.tax_enabled,
        tax_basis_points=row.tax_basis_points,
        requires_prescription=row.requires_prescription,
        is_active=row.is_active,
    )


def _sup_out(row: Supplier) -> SupplierOut:
    return SupplierOut(
        id=row.id,
        branch_id=row.branch_id,
        name=row.name,
        phone=row.phone,
        email=row.email,
        address=row.address,
        is_active=row.is_active,
    )


def get_pharmacy_options() -> PharmacyOptionsOut:
    def _opts(vals: tuple[str, ...]) -> list[OptionItemOut]:
        return [OptionItemOut(value=v, label=v.replace("_", " ").capitalize()) for v in vals]

    return PharmacyOptionsOut(
        inventory_kinds=_opts(enum_values(InventoryKind)),
        prescription_statuses=_opts(enum_values(PrescriptionStatus)),
        po_statuses=_opts(enum_values(PurchaseOrderStatus)),
        movement_reasons=_opts(enum_values(StockMovementReason)),
    )


# ---- Items & Suppliers ----


def list_items(db: Session, ctx: CurrentUser, *, q: str | None = None, active_only: bool = False) -> list[InventoryItemOut]:
    stmt = select(InventoryItem).where(InventoryItem.branch_id == ctx.branch_id)
    if active_only:
        stmt = stmt.where(InventoryItem.is_active.is_(True))
    clean_q = validate_search_query(q)
    if clean_q:
        like = f"%{escape_like(clean_q)}%"
        stmt = stmt.where(or_(InventoryItem.name.ilike(like, escape="\\"), InventoryItem.code.ilike(like, escape="\\")))
    return [_inv_out(r) for r in db.scalars(stmt.order_by(InventoryItem.name.asc(), InventoryItem.id.asc())).all()]


def create_item(db: Session, ctx: CurrentUser, payload: InventoryItemCreateRequest) -> InventoryItemOut:
    mrp = resolve_paise(paise=payload.mrp_paise, rupees=payload.mrp_rupees, field_label="mrp", required=False)
    row = InventoryItem(
        code=next_code(db, CODE_PREFIXES["inventory_item"]),
        branch_id=ctx.branch_id,
        name=payload.name.strip(),
        kind=payload.kind.value,
        unit=payload.unit.strip(),
        reorder_level=payload.reorder_level,
        mrp_paise=0 if mrp is None else mrp,
        tax_enabled=payload.tax_enabled,
        tax_basis_points=payload.tax_basis_points,
        requires_prescription=payload.requires_prescription,
        is_active=True,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(row)
    db.flush()
    out = _inv_out(row)
    write_audit(db, ctx, action="inventory_item.create", entity_type="inventory_item", entity_id=row.id, after=out.model_dump())
    db.commit()
    return out


def update_item(db: Session, ctx: CurrentUser, item_id: int, payload: InventoryItemUpdateRequest) -> InventoryItemOut:
    row = db.scalar(select(InventoryItem).where(InventoryItem.id == item_id, InventoryItem.branch_id == ctx.branch_id))
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "INVENTORY_ITEM_NOT_FOUND", "Inventory item not found.")
    before = _inv_out(row).model_dump()
    if payload.name is not None:
        row.name = payload.name.strip()
    if payload.kind is not None:
        row.kind = payload.kind.value
    if payload.unit is not None:
        row.unit = payload.unit.strip()
    if payload.reorder_level is not None:
        row.reorder_level = payload.reorder_level
    new_mrp = resolve_paise(paise=payload.mrp_paise, rupees=payload.mrp_rupees, field_label="mrp", required=False)
    if new_mrp is not None:
        row.mrp_paise = new_mrp
    if payload.tax_enabled is not None:
        row.tax_enabled = payload.tax_enabled
    if payload.tax_basis_points is not None:
        row.tax_basis_points = payload.tax_basis_points
    if payload.requires_prescription is not None:
        row.requires_prescription = payload.requires_prescription
    if payload.is_active is not None:
        row.is_active = payload.is_active
    row.updated_by_staff_id = ctx.staff_id
    db.flush()
    out = _inv_out(row)
    write_audit(db, ctx, action="inventory_item.update", entity_type="inventory_item", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


def deactivate_item(db: Session, ctx: CurrentUser, item_id: int) -> InventoryItemOut:
    row = db.scalar(select(InventoryItem).where(InventoryItem.id == item_id, InventoryItem.branch_id == ctx.branch_id))
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "INVENTORY_ITEM_NOT_FOUND", "Inventory item not found.")
    before = _inv_out(row).model_dump()
    row.is_active = False
    row.updated_by_staff_id = ctx.staff_id
    out = _inv_out(row)
    write_audit(db, ctx, action="inventory_item.deactivate", entity_type="inventory_item", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


def list_suppliers(db: Session, ctx: CurrentUser, *, q: str | None = None) -> list[SupplierOut]:
    stmt = select(Supplier).where(Supplier.branch_id == ctx.branch_id)
    clean_q = validate_search_query(q)
    if clean_q:
        like = f"%{escape_like(clean_q)}%"
        stmt = stmt.where(Supplier.name.ilike(like, escape="\\"))
    return [_sup_out(r) for r in db.scalars(stmt.order_by(Supplier.name.asc(), Supplier.id.asc())).all()]


def create_supplier(db: Session, ctx: CurrentUser, payload: SupplierCreateRequest) -> SupplierOut:
    row = Supplier(
        branch_id=ctx.branch_id,
        name=payload.name.strip(),
        phone=payload.phone.strip() if payload.phone else None,
        email=payload.email.strip() if payload.email else None,
        address=payload.address.strip() if payload.address else None,
        is_active=True,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(row)
    db.flush()
    out = _sup_out(row)
    write_audit(db, ctx, action="supplier.create", entity_type="supplier", entity_id=row.id, after=out.model_dump())
    db.commit()
    return out


def update_supplier(db: Session, ctx: CurrentUser, supplier_id: int, payload: SupplierUpdateRequest) -> SupplierOut:
    row = db.scalar(select(Supplier).where(Supplier.id == supplier_id, Supplier.branch_id == ctx.branch_id))
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "SUPPLIER_NOT_FOUND", "Supplier not found.")
    before = _sup_out(row).model_dump()
    if payload.name is not None:
        row.name = payload.name.strip()
    if payload.phone is not None:
        row.phone = payload.phone.strip() or None
    if payload.email is not None:
        row.email = payload.email.strip() or None
    if payload.address is not None:
        row.address = payload.address.strip() or None
    if payload.is_active is not None:
        row.is_active = payload.is_active
    row.updated_by_staff_id = ctx.staff_id
    db.flush()
    out = _sup_out(row)
    write_audit(db, ctx, action="supplier.update", entity_type="supplier", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


def deactivate_supplier(db: Session, ctx: CurrentUser, supplier_id: int) -> SupplierOut:
    row = db.scalar(select(Supplier).where(Supplier.id == supplier_id, Supplier.branch_id == ctx.branch_id))
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "SUPPLIER_NOT_FOUND", "Supplier not found.")
    before = _sup_out(row).model_dump()
    row.is_active = False
    row.updated_by_staff_id = ctx.staff_id
    out = _sup_out(row)
    write_audit(db, ctx, action="supplier.deactivate", entity_type="supplier", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


# ---- Stock & Batches ----


def list_stock_summary(
    db: Session,
    ctx: CurrentUser,
    *,
    q: str | None = None,
    low_stock_only: bool = False,
) -> list[StockItemSummaryOut]:
    stmt = select(InventoryItem).where(InventoryItem.branch_id == ctx.branch_id, InventoryItem.is_active.is_(True))
    clean_q = validate_search_query(q)
    if clean_q:
        like = f"%{escape_like(clean_q)}%"
        stmt = stmt.where(or_(InventoryItem.name.ilike(like, escape="\\"), InventoryItem.code.ilike(like, escape="\\")))
    items = db.scalars(stmt.order_by(InventoryItem.name.asc())).all()
    batch_map = _item_batches_with_stock(db, [it.id for it in items])
    out: list[StockItemSummaryOut] = []
    for it in items:
        batches = batch_map.get(it.id, [])
        qty_on_hand = sum(b.qty_on_hand for b in batches)
        is_low = qty_on_hand <= it.reorder_level
        if low_stock_only and not is_low:
            continue
        out.append(
            StockItemSummaryOut(
                item=_inv_out(it),
                qty_on_hand=qty_on_hand,
                low_stock=is_low,
                batches=batches,
            )
        )
    return out


def list_stock_movements(db: Session, ctx: CurrentUser, *, item_id: int | None = None) -> list[StockMovementOut]:
    stmt = (
        select(StockMovement, InventoryItem, StockBatch, Staff.full_name)
        .join(InventoryItem, InventoryItem.id == StockMovement.item_id)
        .join(StockBatch, StockBatch.id == StockMovement.batch_id)
        .join(Staff, Staff.id == StockMovement.by_staff_id)
        .where(InventoryItem.branch_id == ctx.branch_id)
    )
    if item_id is not None:
        stmt = stmt.where(StockMovement.item_id == item_id)
    rows = db.execute(stmt.order_by(StockMovement.id.desc()).limit(100)).all()
    return [
        StockMovementOut(
            id=sm.id,
            item_id=it.id,
            item_code=it.code,
            item_name=it.name,
            batch_id=sb.id,
            batch_no=sb.batch_no,
            qty_delta=sm.qty_delta,
            reason=StockMovementReason(sm.reason),
            ref_type=sm.ref_type,
            ref_id=sm.ref_id,
            at=ensure_utc(sm.at) or utc_now(),
            by_staff_name=st_name,
        )
        for sm, it, sb, st_name in rows
    ]


def _get_or_create_batch(
    db: Session,
    ctx: CurrentUser,
    *,
    item_id: int,
    batch_no: str,
    expiry_date: date | None,
    cost_paise: int,
    allow_create: bool,
) -> StockBatch:
    batch = db.scalar(
        select(StockBatch).where(StockBatch.item_id == item_id, StockBatch.batch_no == batch_no)
    )
    if batch is None:
        if not allow_create:
            raise AppError(
                status.HTTP_404_NOT_FOUND,
                "BATCH_NOT_FOUND",
                f"Batch {batch_no} does not exist for this item.",
            )
        batch = StockBatch(
            item_id=item_id,
            batch_no=batch_no,
            expiry_date=expiry_date,
            cost_paise=cost_paise,
            created_by_staff_id=ctx.staff_id,
            updated_by_staff_id=ctx.staff_id,
        )
        db.add(batch)
        db.flush()
    else:
        if expiry_date is not None and batch.expiry_date is None:
            batch.expiry_date = expiry_date
            batch.updated_by_staff_id = ctx.staff_id
    return batch


def adjust_stock(db: Session, ctx: CurrentUser, payload: StockAdjustRequest) -> StockMovementOut:
    _acquire_branch_lock(db, ctx.branch_id)
    item = db.scalar(
        select(InventoryItem).where(InventoryItem.id == payload.item_id, InventoryItem.branch_id == ctx.branch_id)
    )
    if item is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "INVENTORY_ITEM_NOT_FOUND", "Inventory item not found.")

    cost_paise = resolve_paise(paise=payload.cost_paise, rupees=payload.cost_rupees, field_label="Unit cost", required=False)
    batch = _get_or_create_batch(
        db,
        ctx,
        item_id=item.id,
        batch_no=payload.batch_no,
        expiry_date=payload.expiry_date,
        cost_paise=0 if cost_paise is None else cost_paise,
        allow_create=payload.qty_delta > 0,
    )

    on_hand = _batch_on_hand_map(db, [batch.id]).get(batch.id, 0)
    if on_hand + payload.qty_delta < 0:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "INSUFFICIENT_STOCK",
            f"Batch {batch.batch_no} only has {on_hand} {item.unit} on hand.",
        )

    now = utc_now()
    mv = StockMovement(
        item_id=item.id,
        batch_id=batch.id,
        qty_delta=payload.qty_delta,
        reason=payload.movement_reason.value,
        ref_type="manual_adjust",
        ref_id=batch.id,
        at=now,
        by_staff_id=ctx.staff_id,
        created_by_staff_id=ctx.staff_id,
    )
    db.add(mv)
    db.flush()

    write_audit(
        db,
        ctx,
        action="stock.adjust",
        entity_type="stock_movement",
        entity_id=mv.id,
        before={"batch_id": batch.id, "qty_on_hand": on_hand},
        after={
            "item_id": item.id,
            "batch_no": batch.batch_no,
            "qty_delta": mv.qty_delta,
            "qty_on_hand": on_hand + payload.qty_delta,
            "reason": mv.reason,
        },
        reason=payload.reason,
    )
    db.commit()
    return StockMovementOut(
        id=mv.id,
        item_id=item.id,
        item_code=item.code,
        item_name=item.name,
        batch_id=batch.id,
        batch_no=batch.batch_no,
        qty_delta=mv.qty_delta,
        reason=StockMovementReason(mv.reason),
        ref_type=mv.ref_type,
        ref_id=mv.ref_id,
        at=ensure_utc(mv.at) or now,
        by_staff_name=ctx.full_name,
    )


# ---- Purchase Orders ----


def _po_to_out(db: Session, po: PurchaseOrder) -> PurchaseOrderOut:
    sup = db.get(Supplier, po.supplier_id)
    lines = db.scalars(select(POLine).where(POLine.po_id == po.id).order_by(POLine.id.asc())).all()
    item_ids = [ln.item_id for ln in lines]
    item_map = {
        it.id: it for it in db.scalars(select(InventoryItem).where(InventoryItem.id.in_(item_ids))).all()
    } if item_ids else {}
    line_ids = [ln.id for ln in lines]
    rec_map = {
        int(r[0]): int(r[1] or 0)
        for r in db.execute(
            select(GoodsReceipt.po_line_id, func.coalesce(func.sum(GoodsReceipt.qty), 0))
            .where(GoodsReceipt.po_line_id.in_(line_ids))
            .group_by(GoodsReceipt.po_line_id)
        ).all()
    } if line_ids else {}

    line_outs: list[POLineOut] = []
    total_paise = 0
    for ln in lines:
        it = item_map[ln.item_id]
        qty_rec = rec_map.get(ln.id, 0)
        total_paise += ln.qty_ordered * ln.cost_paise
        line_outs.append(
            POLineOut(
                id=ln.id,
                item_id=ln.item_id,
                item_code=it.code,
                item_name=it.name,
                unit=it.unit,
                qty_ordered=ln.qty_ordered,
                qty_received=qty_rec,
                qty_remaining=max(0, ln.qty_ordered - qty_rec),
                cost_paise=ln.cost_paise,
                cost_rupees=paise_to_rupees_str(ln.cost_paise),
            )
        )

    return PurchaseOrderOut(
        id=po.id,
        code=po.code,
        branch_id=po.branch_id,
        supplier_id=po.supplier_id,
        supplier_name=sup.name if sup else "Supplier",
        status=PurchaseOrderStatus(po.status),
        ordered_at=ensure_utc(po.ordered_at),
        created_at=ensure_utc(po.created_at) or utc_now(),
        total_paise=total_paise,
        total_rupees=paise_to_rupees_str(total_paise),
        lines=line_outs,
    )


def list_purchase_orders(
    db: Session,
    ctx: CurrentUser,
    *,
    status_filter: PurchaseOrderStatus | None = None,
) -> list[PurchaseOrderOut]:
    stmt = select(PurchaseOrder).where(PurchaseOrder.branch_id == ctx.branch_id)
    if status_filter is not None:
        stmt = stmt.where(PurchaseOrder.status == status_filter.value)
    rows = db.scalars(stmt.order_by(PurchaseOrder.id.desc()).limit(50)).all()
    return [_po_to_out(db, po) for po in rows]


def create_purchase_order(db: Session, ctx: CurrentUser, payload: POCreateRequest) -> PurchaseOrderOut:
    sup = db.scalar(
        select(Supplier).where(
            Supplier.id == payload.supplier_id,
            Supplier.branch_id == ctx.branch_id,
            Supplier.is_active.is_(True),
        )
    )
    if sup is None:
        raise FieldValidationError({"supplier_id": "Active supplier not found in branch."})

    resolved_lines: list[tuple[int, int, int]] = []
    for idx, ln in enumerate(payload.lines):
        it = db.scalar(
            select(InventoryItem).where(
                InventoryItem.id == ln.item_id,
                InventoryItem.branch_id == ctx.branch_id,
                InventoryItem.is_active.is_(True),
            )
        )
        if it is None:
            raise FieldValidationError({f"lines.{idx}.item_id": "Active inventory item not found in branch."})
        cost = resolve_paise(paise=ln.cost_paise, rupees=ln.cost_rupees, field_label="Unit cost", required=True)
        assert cost is not None
        resolved_lines.append((it.id, ln.qty_ordered, cost))

    po = PurchaseOrder(
        code=next_code(db, CODE_PREFIXES["purchase_order"]),
        branch_id=ctx.branch_id,
        supplier_id=sup.id,
        status=PurchaseOrderStatus.DRAFT.value,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(po)
    db.flush()

    for item_id, qty_ord, cost in resolved_lines:
        db.add(
            POLine(
                po_id=po.id,
                item_id=item_id,
                qty_ordered=qty_ord,
                cost_paise=cost,
                created_by_staff_id=ctx.staff_id,
                updated_by_staff_id=ctx.staff_id,
            )
        )
    db.flush()

    out = _po_to_out(db, po)
    write_audit(db, ctx, action="purchase_order.create", entity_type="purchase_order", entity_id=po.id, after=out.model_dump())
    db.commit()
    return out


def place_purchase_order(db: Session, ctx: CurrentUser, po_id: int) -> PurchaseOrderOut:
    po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.id == po_id, PurchaseOrder.branch_id == ctx.branch_id))
    if po is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PO_NOT_FOUND", "Purchase order not found.")
    if po.status != PurchaseOrderStatus.DRAFT.value:
        raise AppError(status.HTTP_409_CONFLICT, "INVALID_STATUS", "Only draft purchase orders can be placed.")
    now = utc_now()
    before = {"status": po.status, "ordered_at": None}
    po.status = PurchaseOrderStatus.ORDERED.value
    po.ordered_at = now
    po.updated_by_staff_id = ctx.staff_id
    write_audit(
        db,
        ctx,
        action="purchase_order.order",
        entity_type="purchase_order",
        entity_id=po.id,
        before=before,
        after={"status": po.status, "ordered_at": now.isoformat()},
    )
    db.commit()
    return _po_to_out(db, po)


def receive_purchase_order(db: Session, ctx: CurrentUser, po_id: int, payload: POReceiveRequest) -> PurchaseOrderOut:
    _acquire_branch_lock(db, ctx.branch_id)
    po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.id == po_id, PurchaseOrder.branch_id == ctx.branch_id))
    if po is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PO_NOT_FOUND", "Purchase order not found.")
    if po.status not in (PurchaseOrderStatus.ORDERED.value, PurchaseOrderStatus.PART_RECEIVED.value):
        raise AppError(status.HTTP_409_CONFLICT, "INVALID_STATUS", "Goods can only be received on ordered purchase orders.")

    lines = {ln.id: ln for ln in db.scalars(select(POLine).where(POLine.po_id == po.id)).all()}
    rec_map = {
        int(r[0]): int(r[1] or 0)
        for r in db.execute(
            select(GoodsReceipt.po_line_id, func.coalesce(func.sum(GoodsReceipt.qty), 0))
            .where(GoodsReceipt.po_line_id.in_(list(lines.keys())))
            .group_by(GoodsReceipt.po_line_id)
        ).all()
    } if lines else {}

    now = utc_now()
    for item_in in payload.items:
        po_line = lines.get(item_in.po_line_id)
        if po_line is None:
            raise AppError(status.HTTP_404_NOT_FOUND, "PO_LINE_NOT_FOUND", f"PO line #{item_in.po_line_id} not found.")
        already = rec_map.get(po_line.id, 0)
        if already + item_in.qty > po_line.qty_ordered:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "OVER_RECEIPT",
                f"Receiving {item_in.qty} exceeds remaining quantity ({po_line.qty_ordered - already}).",
            )
        rec_map[po_line.id] = already + item_in.qty

        batch = _get_or_create_batch(
            db,
            ctx,
            item_id=po_line.item_id,
            batch_no=item_in.batch_no,
            expiry_date=item_in.expiry_date,
            cost_paise=po_line.cost_paise,
            allow_create=True,
        )
        mv = StockMovement(
            item_id=po_line.item_id,
            batch_id=batch.id,
            qty_delta=item_in.qty,
            reason=StockMovementReason.PURCHASE_RECEIPT.value,
            ref_type="purchase_order",
            ref_id=po.id,
            at=now,
            by_staff_id=ctx.staff_id,
            created_by_staff_id=ctx.staff_id,
        )
        db.add(mv)
        db.flush()

        gr = GoodsReceipt(
            po_line_id=po_line.id,
            qty=item_in.qty,
            batch_id=batch.id,
            received_at=now,
            by_staff_id=ctx.staff_id,
            stock_movement_id=mv.id,
            created_by_staff_id=ctx.staff_id,
        )
        db.add(gr)
        db.flush()

    all_done = all(rec_map.get(lid, 0) >= ln.qty_ordered for lid, ln in lines.items())
    before_status = po.status
    po.status = PurchaseOrderStatus.RECEIVED.value if all_done else PurchaseOrderStatus.PART_RECEIVED.value
    po.updated_by_staff_id = ctx.staff_id
    write_audit(
        db,
        ctx,
        action="purchase_order.receive",
        entity_type="purchase_order",
        entity_id=po.id,
        before={"status": before_status},
        after={"status": po.status, "received_lines": [{"po_line_id": i.po_line_id, "qty": i.qty, "batch_no": i.batch_no} for i in payload.items]},
    )
    db.commit()
    return _po_to_out(db, po)


def cancel_purchase_order(db: Session, ctx: CurrentUser, po_id: int, payload: POCancelRequest) -> PurchaseOrderOut:
    po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.id == po_id, PurchaseOrder.branch_id == ctx.branch_id))
    if po is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PO_NOT_FOUND", "Purchase order not found.")
    if po.status not in (PurchaseOrderStatus.DRAFT.value, PurchaseOrderStatus.ORDERED.value):
        raise AppError(status.HTTP_409_CONFLICT, "INVALID_STATUS", "Only draft or ordered purchase orders without receipts can be cancelled.")
    before = {"status": po.status}
    po.status = PurchaseOrderStatus.CANCELLED.value
    po.updated_by_staff_id = ctx.staff_id
    write_audit(
        db,
        ctx,
        action="purchase_order.cancel",
        entity_type="purchase_order",
        entity_id=po.id,
        before=before,
        after={"status": po.status},
        reason=payload.reason,
    )
    db.commit()
    return _po_to_out(db, po)


# ---- Prescriptions & Dispensing ----


def _prescriptions_to_out(db: Session, rxs: list[Prescription], *, include_batches: bool = False) -> list[PrescriptionOut]:
    if not rxs:
        return []
    rx_ids = [r.id for r in rxs]
    pt_ids = {r.patient_id for r in rxs}
    staff_ids = {r.prescriber_staff_id for r in rxs}

    pt_map = {p.id: p for p in db.scalars(select(Patient).where(Patient.id.in_(pt_ids))).all()}
    allergy_rows = db.scalars(
        select(PatientAllergy)
        .where(PatientAllergy.patient_id.in_(pt_ids), PatientAllergy.is_active.is_(True))
        .order_by(PatientAllergy.id.asc())
    ).all()
    allergy_map: dict[int, list[PatientAllergyAlertOut]] = {}
    severe_pts: set[int] = set()
    for a in allergy_rows:
        if a.severity == AllergySeverity.SEVERE.value:
            severe_pts.add(a.patient_id)
        allergy_map.setdefault(a.patient_id, []).append(
            PatientAllergyAlertOut(substance=a.substance, reaction=a.reaction, severity=a.severity)
        )

    rx_items = db.scalars(
        select(PrescriptionItem).where(PrescriptionItem.prescription_id.in_(rx_ids)).order_by(PrescriptionItem.id.asc())
    ).all()
    item_ids = {ri.item_id for ri in rx_items}
    inv_map = {
        it.id: it for it in db.scalars(select(InventoryItem).where(InventoryItem.id.in_(item_ids))).all()
    } if item_ids else {}
    batch_map = _item_batches_with_stock(db, list(item_ids)) if (include_batches and item_ids) else {}

    ri_ids = [ri.id for ri in rx_items]
    disp_rows = db.execute(
        select(Dispense, StockBatch.batch_no, Staff.full_name)
        .join(StockBatch, StockBatch.id == Dispense.batch_id)
        .join(Staff, Staff.id == Dispense.dispensed_by_staff_id)
        .where(Dispense.prescription_item_id.in_(ri_ids))
        .order_by(Dispense.id.asc())
    ).all() if ri_ids else []

    disp_by_ri: dict[int, list[DispenseRecordOut]] = {}
    for d, bno, st_name in disp_rows:
        disp_by_ri.setdefault(d.prescription_item_id, []).append(
            DispenseRecordOut(
                id=d.id,
                prescription_item_id=d.prescription_item_id,
                qty=d.qty,
                batch_id=d.batch_id,
                batch_no=bno,
                dispensed_by_staff_name=st_name,
                at=ensure_utc(d.at) or utc_now(),
                allergy_override_reason=d.allergy_override_reason,
            )
        )

    staff_map = {
        s.id: s.full_name for s in db.scalars(select(Staff).where(Staff.id.in_(staff_ids))).all()
    }

    items_by_rx: dict[int, list[PrescriptionItemOut]] = {}
    for ri in rx_items:
        it = inv_map[ri.item_id]
        disps = disp_by_ri.get(ri.id, [])
        q_disp = sum(d.qty for d in disps)
        avail_batches = [b for b in batch_map.get(ri.item_id, []) if b.qty_on_hand > 0]
        items_by_rx.setdefault(ri.prescription_id, []).append(
            PrescriptionItemOut(
                id=ri.id,
                item_id=ri.item_id,
                item_code=it.code,
                item_name=it.name,
                unit=it.unit,
                mrp_paise=it.mrp_paise,
                mrp_rupees=paise_to_rupees_str(it.mrp_paise),
                dose=ri.dose,
                frequency=ri.frequency,
                duration=ri.duration,
                instructions=ri.instructions,
                qty=ri.qty,
                qty_dispensed=q_disp,
                qty_remaining=max(0, ri.qty - q_disp),
                available_batches=avail_batches,
                dispenses=disps,
            )
        )

    out: list[PrescriptionOut] = []
    for r in rxs:
        pt = pt_map[r.patient_id]
        out.append(
            PrescriptionOut(
                id=r.id,
                code=r.code,
                branch_id=r.branch_id,
                patient_id=r.patient_id,
                patient_code=pt.code,
                patient_name=pt.full_name,
                episode_id=r.episode_id,
                prescriber_staff_id=r.prescriber_staff_id,
                prescriber_name=staff_map.get(r.prescriber_staff_id, "Clinician"),
                status=PrescriptionStatus(r.status),
                notes=r.notes,
                created_at=ensure_utc(r.created_at) or utc_now(),
                has_severe_allergy=r.patient_id in severe_pts,
                allergies=allergy_map.get(r.patient_id, []),
                items=items_by_rx.get(r.id, []),
            )
        )
    return out


def list_prescriptions(
    db: Session,
    ctx: CurrentUser,
    *,
    q: str | None = None,
    status_filter: PrescriptionStatus | None = None,
    patient_id: int | None = None,
    page: int = 1,
    page_size: int = 25,
) -> PrescriptionPageOut:
    stmt = select(Prescription).where(Prescription.branch_id == ctx.branch_id)
    if status_filter is not None:
        stmt = stmt.where(Prescription.status == status_filter.value)
    if patient_id is not None:
        stmt = stmt.where(Prescription.patient_id == patient_id)
    clean_q = validate_search_query(q)
    if clean_q:
        like = f"%{escape_like(clean_q)}%"
        stmt = stmt.join(Patient, Patient.id == Prescription.patient_id).where(
            or_(
                Prescription.code.ilike(like, escape="\\"),
                Patient.full_name.ilike(like, escape="\\"),
                Patient.code.ilike(like, escape="\\"),
            )
        )
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(
        stmt.order_by(Prescription.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PrescriptionPageOut(
        items=_prescriptions_to_out(db, rows, include_batches=False),
        total=total,
        page=page,
        page_size=page_size,
    )


def get_prescription_detail(db: Session, ctx: CurrentUser, rx_id: int) -> PrescriptionOut:
    rx = db.scalar(select(Prescription).where(Prescription.id == rx_id, Prescription.branch_id == ctx.branch_id))
    if rx is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PRESCRIPTION_NOT_FOUND", "Prescription not found.")
    return _prescriptions_to_out(db, [rx], include_batches=True)[0]


def create_prescription(db: Session, ctx: CurrentUser, payload: PrescriptionCreateRequest) -> PrescriptionOut:
    pt = db.scalar(select(Patient).where(Patient.id == payload.patient_id, Patient.home_branch_id == ctx.branch_id))
    if pt is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PATIENT_NOT_FOUND", "Patient not found.")

    if not (ctx.is_admin or ctx.has_permission("pharmacy", "edit")):
        visible = db.scalar(select(Patient.id).where(Patient.id == pt.id, visible_patient_filter(ctx)))
        if visible is None:
            raise AppError(status.HTTP_403_FORBIDDEN, "OUT_OF_SCOPE", "Patient is outside your scope.")

    if payload.episode_id is not None:
        ep = db.scalar(select(Episode).where(Episode.id == payload.episode_id, Episode.branch_id == ctx.branch_id))
        if ep is None or ep.patient_id != pt.id:
            raise FieldValidationError({"episode_id": "Episode not found for this patient."})

    for idx, item_in in enumerate(payload.items):
        it = db.scalar(
            select(InventoryItem).where(
                InventoryItem.id == item_in.item_id,
                InventoryItem.branch_id == ctx.branch_id,
                InventoryItem.is_active.is_(True),
            )
        )
        if it is None:
            raise FieldValidationError({f"items.{idx}.item_id": "Active inventory item not found in branch."})

    rx = Prescription(
        code=next_code(db, CODE_PREFIXES["prescription"]),
        branch_id=ctx.branch_id,
        patient_id=pt.id,
        episode_id=payload.episode_id,
        prescriber_staff_id=ctx.staff_id,
        status=PrescriptionStatus.PENDING.value,
        notes=payload.notes,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(rx)
    db.flush()

    for item_in in payload.items:
        db.add(
            PrescriptionItem(
                prescription_id=rx.id,
                item_id=item_in.item_id,
                dose=item_in.dose,
                frequency=item_in.frequency,
                duration=item_in.duration,
                instructions=item_in.instructions,
                qty=item_in.qty,
                created_by_staff_id=ctx.staff_id,
                updated_by_staff_id=ctx.staff_id,
            )
        )
    db.flush()

    out = _prescriptions_to_out(db, [rx], include_batches=True)[0]
    write_audit(
        db,
        ctx,
        action="prescription.create",
        entity_type="prescription",
        entity_id=rx.id,
        after={"code": rx.code, "patient_id": rx.patient_id, "item_count": len(payload.items)},
        patient_id=rx.patient_id,
        episode_id=rx.episode_id,
    )
    db.commit()
    return out


def dispense_prescription(
    db: Session,
    ctx: CurrentUser,
    rx_id: int,
    payload: PrescriptionDispenseRequest,
) -> PrescriptionOut:
    _acquire_branch_lock(db, ctx.branch_id)
    rx = db.scalar(select(Prescription).where(Prescription.id == rx_id, Prescription.branch_id == ctx.branch_id))
    if rx is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PRESCRIPTION_NOT_FOUND", "Prescription not found.")
    if rx.status not in (PrescriptionStatus.PENDING.value, PrescriptionStatus.PART_DISPENSED.value):
        raise AppError(status.HTTP_409_CONFLICT, "INVALID_STATUS", "Prescription is already dispensed or cancelled.")

    has_severe_allergy = (
        db.scalar(
            select(PatientAllergy.id).where(
                PatientAllergy.patient_id == rx.patient_id,
                PatientAllergy.is_active.is_(True),
                PatientAllergy.severity == AllergySeverity.SEVERE.value,
            ).limit(1)
        )
        is not None
    )
    if has_severe_allergy and not payload.allergy_override_reason:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "ALLERGY_OVERRIDE_REQUIRED",
            "Patient has a severe allergy recorded. Provide an override reason (10 to 500 characters) to dispense.",
        )

    rx_items = {
        ri.id: ri
        for ri in db.scalars(select(PrescriptionItem).where(PrescriptionItem.prescription_id == rx.id)).all()
    }
    disp_totals = {
        int(r[0]): int(r[1] or 0)
        for r in db.execute(
            select(Dispense.prescription_item_id, func.coalesce(func.sum(Dispense.qty), 0))
            .where(Dispense.prescription_item_id.in_(list(rx_items.keys())))
            .group_by(Dispense.prescription_item_id)
        ).all()
    } if rx_items else {}

    local_today = branch_today_local(ctx.branch_timezone)
    now = utc_now()
    batch_ids = list({ln.batch_id for ln in payload.lines})
    batches = {
        b.id: b for b in db.scalars(select(StockBatch).where(StockBatch.id.in_(batch_ids))).all()
    }
    on_hand_map = _batch_on_hand_map(db, batch_ids)

    for ln in payload.lines:
        ri = rx_items.get(ln.prescription_item_id)
        if ri is None:
            raise AppError(status.HTTP_404_NOT_FOUND, "PRESCRIPTION_ITEM_NOT_FOUND", "Prescription item not found.")
        already = disp_totals.get(ri.id, 0)
        if already + ln.qty > ri.qty:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "OVER_DISPENSE",
                f"Cannot dispense {ln.qty}; only {ri.qty - already} remaining on prescription.",
            )
        batch = batches.get(ln.batch_id)
        if batch is None or batch.item_id != ri.item_id:
            raise AppError(status.HTTP_404_NOT_FOUND, "BATCH_NOT_FOUND", "Selected batch does not match item.")
        if batch.expiry_date is not None and batch.expiry_date < local_today:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "BATCH_EXPIRED",
                f"Batch {batch.batch_no} expired on {batch.expiry_date.isoformat()}.",
            )
        avail = on_hand_map.get(batch.id, 0)
        if avail < ln.qty:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "INSUFFICIENT_STOCK",
                f"Batch {batch.batch_no} has only {avail} on hand.",
            )
        disp_totals[ri.id] = already + ln.qty
        on_hand_map[batch.id] = avail - ln.qty

        inv_item = db.get(InventoryItem, ri.item_id)
        assert inv_item is not None

        mv = StockMovement(
            item_id=ri.item_id,
            batch_id=batch.id,
            qty_delta=-ln.qty,
            reason=StockMovementReason.DISPENSE.value,
            ref_type="prescription",
            ref_id=rx.id,
            at=now,
            by_staff_id=ctx.staff_id,
            created_by_staff_id=ctx.staff_id,
        )
        db.add(mv)
        db.flush()

        disp = Dispense(
            prescription_item_id=ri.id,
            qty=ln.qty,
            batch_id=batch.id,
            stock_movement_id=mv.id,
            dispensed_by_staff_id=ctx.staff_id,
            at=now,
            allergy_override_reason=payload.allergy_override_reason,
            created_by_staff_id=ctx.staff_id,
        )
        db.add(disp)
        db.flush()

        add_invoice_line(
            db,
            ctx,
            patient_id=rx.patient_id,
            episode_id=rx.episode_id,
            source_type=InvoiceSourceType.PHARMACY.value,
            source_id=disp.id,
            description=f"{inv_item.name} (Batch {batch.batch_no})",
            qty=ln.qty,
            unit_price_paise=inv_item.mrp_paise,
            tax_basis_points=inv_item.tax_basis_points if inv_item.tax_enabled else 0,
        )

    all_done = all(disp_totals.get(rid, 0) >= ri.qty for rid, ri in rx_items.items())
    before_status = rx.status
    rx.status = PrescriptionStatus.DISPENSED.value if all_done else PrescriptionStatus.PART_DISPENSED.value
    rx.updated_by_staff_id = ctx.staff_id

    write_audit(
        db,
        ctx,
        action="prescription.dispense",
        entity_type="prescription",
        entity_id=rx.id,
        before={"status": before_status},
        after={"status": rx.status, "lines": [{"item_id": l.prescription_item_id, "batch_id": l.batch_id, "qty": l.qty} for l in payload.lines]},
        patient_id=rx.patient_id,
        episode_id=rx.episode_id,
        reason=payload.allergy_override_reason,
    )
    db.commit()
    return get_prescription_detail(db, ctx, rx.id)


def cancel_prescription(
    db: Session,
    ctx: CurrentUser,
    rx_id: int,
    payload: PrescriptionCancelRequest,
) -> PrescriptionOut:
    rx = db.scalar(select(Prescription).where(Prescription.id == rx_id, Prescription.branch_id == ctx.branch_id))
    if rx is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PRESCRIPTION_NOT_FOUND", "Prescription not found.")
    if rx.status != PrescriptionStatus.PENDING.value:
        raise AppError(status.HTTP_409_CONFLICT, "INVALID_STATUS", "Only pending prescriptions with no dispenses can be cancelled.")
    before = {"status": rx.status}
    rx.status = PrescriptionStatus.CANCELLED.value
    rx.updated_by_staff_id = ctx.staff_id
    write_audit(
        db,
        ctx,
        action="prescription.cancel",
        entity_type="prescription",
        entity_id=rx.id,
        before=before,
        after={"status": rx.status},
        patient_id=rx.patient_id,
        episode_id=rx.episode_id,
        reason=payload.reason,
    )
    db.commit()
    return get_prescription_detail(db, ctx, rx.id)
