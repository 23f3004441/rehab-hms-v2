"""Pharmacy API router: items, suppliers, stock & batches, purchase orders, prescriptions & dispensing."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.permissions import CurrentUser, require_permission
from app.core.security import enforce_csrf
from app.core.validation import MAX_POSITIVE_ID
from app.db.deps import get_db
from app.models.enums import PurchaseOrderStatus, PrescriptionStatus
from app.schemas.admin import (
    InventoryItemCreateRequest,
    InventoryItemOut,
    InventoryItemUpdateRequest,
    SupplierCreateRequest,
    SupplierOut,
    SupplierUpdateRequest,
)
from app.schemas.pharmacy import (
    POCancelRequest,
    POCreateRequest,
    POReceiveRequest,
    PharmacyOptionsOut,
    PrescriptionCancelRequest,
    PrescriptionCreateRequest,
    PrescriptionDispenseRequest,
    PrescriptionOut,
    PrescriptionPageOut,
    PurchaseOrderOut,
    StockAdjustRequest,
    StockItemSummaryOut,
    StockMovementOut,
)
from app.services import pharmacy_service

router = APIRouter(prefix="/api/pharmacy", dependencies=[Depends(enforce_csrf)])
PositiveId = Annotated[int, Path(ge=1, le=MAX_POSITIVE_ID)]


def _require_prescribe(ctx: CurrentUser = Depends(require_permission("pharmacy", "view"))) -> CurrentUser:
    # Actually prescribers (Doctor/Admin) may not have pharmacy=edit; check separately
    return ctx


def _require_prescriber_perm(ctx: CurrentUser = Depends(require_permission("patients.list", "view"))) -> CurrentUser:
    if not (
        ctx.has_permission("pharmacy", "edit")
        or ctx.has_permission("assessment", "edit")
        or ctx.has_permission("careplan.clinical", "edit")
    ):
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "PERMISSION_DENIED",
            "Missing permission to prescribe.",
        )
    return ctx


@router.get("/options", response_model=PharmacyOptionsOut)
def api_pharmacy_options(
    _ctx: CurrentUser = Depends(require_permission("pharmacy", "view")),
) -> PharmacyOptionsOut:
    return pharmacy_service.get_pharmacy_options()


@router.get("/items", response_model=list[InventoryItemOut])
def api_list_items(
    q: str | None = Query(default=None, max_length=100),
    active_only: bool = Query(default=False),
    ctx: CurrentUser = Depends(require_permission("pharmacy", "view")),
    db: Session = Depends(get_db),
) -> list[InventoryItemOut]:
    return pharmacy_service.list_items(db, ctx, q=q, active_only=active_only)


@router.post("/items", response_model=InventoryItemOut, status_code=status.HTTP_201_CREATED)
def api_create_item(
    payload: InventoryItemCreateRequest,
    ctx: CurrentUser = Depends(require_permission("pharmacy", "edit")),
    db: Session = Depends(get_db),
) -> InventoryItemOut:
    return pharmacy_service.create_item(db, ctx, payload)


@router.put("/items/{item_id}", response_model=InventoryItemOut)
def api_update_item(
    item_id: PositiveId,
    payload: InventoryItemUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("pharmacy", "edit")),
    db: Session = Depends(get_db),
) -> InventoryItemOut:
    return pharmacy_service.update_item(db, ctx, item_id, payload)


@router.post("/items/{item_id}/deactivate", response_model=InventoryItemOut)
def api_deactivate_item(
    item_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("pharmacy", "edit")),
    db: Session = Depends(get_db),
) -> InventoryItemOut:
    return pharmacy_service.deactivate_item(db, ctx, item_id)


@router.get("/suppliers", response_model=list[SupplierOut])
def api_list_suppliers(
    q: str | None = Query(default=None, max_length=100),
    ctx: CurrentUser = Depends(require_permission("pharmacy", "view")),
    db: Session = Depends(get_db),
) -> list[SupplierOut]:
    return pharmacy_service.list_suppliers(db, ctx, q=q)


@router.post("/suppliers", response_model=SupplierOut, status_code=status.HTTP_201_CREATED)
def api_create_supplier(
    payload: SupplierCreateRequest,
    ctx: CurrentUser = Depends(require_permission("pharmacy", "edit")),
    db: Session = Depends(get_db),
) -> SupplierOut:
    return pharmacy_service.create_supplier(db, ctx, payload)


@router.put("/suppliers/{supplier_id}", response_model=SupplierOut)
def api_update_supplier(
    supplier_id: PositiveId,
    payload: SupplierUpdateRequest,
    ctx: CurrentUser = Depends(require_permission("pharmacy", "edit")),
    db: Session = Depends(get_db),
) -> SupplierOut:
    return pharmacy_service.update_supplier(db, ctx, supplier_id, payload)


@router.post("/suppliers/{supplier_id}/deactivate", response_model=SupplierOut)
def api_deactivate_supplier(
    supplier_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("pharmacy", "edit")),
    db: Session = Depends(get_db),
) -> SupplierOut:
    return pharmacy_service.deactivate_supplier(db, ctx, supplier_id)


@router.get("/stock", response_model=list[StockItemSummaryOut])
def api_list_stock(
    q: str | None = Query(default=None, max_length=100),
    low_stock_only: bool = Query(default=False),
    ctx: CurrentUser = Depends(require_permission("pharmacy", "view")),
    db: Session = Depends(get_db),
) -> list[StockItemSummaryOut]:
    return pharmacy_service.list_stock_summary(db, ctx, q=q, low_stock_only=low_stock_only)


@router.get("/stock/movements", response_model=list[StockMovementOut])
def api_list_movements(
    item_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    ctx: CurrentUser = Depends(require_permission("pharmacy", "view")),
    db: Session = Depends(get_db),
) -> list[StockMovementOut]:
    return pharmacy_service.list_stock_movements(db, ctx, item_id=item_id)


@router.post("/stock/adjust", response_model=StockMovementOut, status_code=status.HTTP_201_CREATED)
def api_adjust_stock(
    payload: StockAdjustRequest,
    ctx: CurrentUser = Depends(require_permission("pharmacy", "edit")),
    db: Session = Depends(get_db),
) -> StockMovementOut:
    return pharmacy_service.adjust_stock(db, ctx, payload)


@router.get("/purchase-orders", response_model=list[PurchaseOrderOut])
def api_list_pos(
    status_filter: PurchaseOrderStatus | None = Query(default=None, alias="status"),
    ctx: CurrentUser = Depends(require_permission("pharmacy", "view")),
    db: Session = Depends(get_db),
) -> list[PurchaseOrderOut]:
    return pharmacy_service.list_purchase_orders(db, ctx, status_filter=status_filter)


@router.post("/purchase-orders", response_model=PurchaseOrderOut, status_code=status.HTTP_201_CREATED)
def api_create_po(
    payload: POCreateRequest,
    ctx: CurrentUser = Depends(require_permission("pharmacy", "edit")),
    db: Session = Depends(get_db),
) -> PurchaseOrderOut:
    return pharmacy_service.create_purchase_order(db, ctx, payload)


@router.post("/purchase-orders/{po_id}/order", response_model=PurchaseOrderOut)
def api_place_po(
    po_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("pharmacy", "edit")),
    db: Session = Depends(get_db),
) -> PurchaseOrderOut:
    return pharmacy_service.place_purchase_order(db, ctx, po_id)


@router.post("/purchase-orders/{po_id}/receive", response_model=PurchaseOrderOut)
def api_receive_po(
    po_id: PositiveId,
    payload: POReceiveRequest,
    ctx: CurrentUser = Depends(require_permission("pharmacy", "edit")),
    db: Session = Depends(get_db),
) -> PurchaseOrderOut:
    return pharmacy_service.receive_purchase_order(db, ctx, po_id, payload)


@router.post("/purchase-orders/{po_id}/cancel", response_model=PurchaseOrderOut)
def api_cancel_po(
    po_id: PositiveId,
    payload: POCancelRequest,
    ctx: CurrentUser = Depends(require_permission("pharmacy", "edit")),
    db: Session = Depends(get_db),
) -> PurchaseOrderOut:
    return pharmacy_service.cancel_purchase_order(db, ctx, po_id, payload)


@router.get("/prescriptions", response_model=PrescriptionPageOut)
def api_list_prescriptions(
    q: str | None = Query(default=None, max_length=100),
    status_filter: PrescriptionStatus | None = Query(default=None, alias="status"),
    patient_id: int | None = Query(default=None, ge=1, le=MAX_POSITIVE_ID),
    page: int = Query(default=1, ge=1, le=1_000_000),
    page_size: int = Query(default=25, ge=1, le=25),
    ctx: CurrentUser = Depends(require_permission("pharmacy", "view")),
    db: Session = Depends(get_db),
) -> PrescriptionPageOut:
    return pharmacy_service.list_prescriptions(
        db,
        ctx,
        q=q,
        status_filter=status_filter,
        patient_id=patient_id,
        page=page,
        page_size=page_size,
    )


@router.get("/prescriptions/{rx_id}", response_model=PrescriptionOut)
def api_get_prescription(
    rx_id: PositiveId,
    ctx: CurrentUser = Depends(require_permission("pharmacy", "view")),
    db: Session = Depends(get_db),
) -> PrescriptionOut:
    return pharmacy_service.get_prescription_detail(db, ctx, rx_id)


@router.post("/prescriptions", response_model=PrescriptionOut, status_code=status.HTTP_201_CREATED)
def api_create_prescription(
    payload: PrescriptionCreateRequest,
    ctx: CurrentUser = Depends(_require_prescriber_perm),
    db: Session = Depends(get_db),
) -> PrescriptionOut:
    return pharmacy_service.create_prescription(db, ctx, payload)


@router.post("/prescriptions/{rx_id}/dispense", response_model=PrescriptionOut)
def api_dispense_prescription(
    rx_id: PositiveId,
    payload: PrescriptionDispenseRequest,
    ctx: CurrentUser = Depends(require_permission("pharmacy", "edit")),
    db: Session = Depends(get_db),
) -> PrescriptionOut:
    return pharmacy_service.dispense_prescription(db, ctx, rx_id, payload)


@router.post("/prescriptions/{rx_id}/cancel", response_model=PrescriptionOut)
def api_cancel_prescription(
    rx_id: PositiveId,
    payload: PrescriptionCancelRequest,
    ctx: CurrentUser = Depends(require_permission("pharmacy", "edit")),
    db: Session = Depends(get_db),
) -> PrescriptionOut:
    return pharmacy_service.cancel_prescription(db, ctx, rx_id, payload)
