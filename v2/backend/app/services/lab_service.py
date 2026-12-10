"""Lab domain service: test catalogue, lab orders, sample collection, results, release, and external referrals."""
from __future__ import annotations

from decimal import Decimal

from fastapi import status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.config import ensure_utc, utc_now
from app.core.errors import AppError
from app.core.permissions import CurrentUser
from app.core.scope import visible_patient_filter
from app.core.validation import FieldValidationError, escape_like, validate_search_query
from app.db.codes import CODE_PREFIXES, next_code
from app.models.catalogues import LabTest, LabTestParameter
from app.models.clinical import Episode
from app.models.enums import (
    ExternalReferralStatus,
    InvoiceSourceType,
    LabFlag,
    LabRequestStatus,
    enum_values,
)
from app.models.foundation import Staff
from app.models.patients import Patient
from app.models.pharmacy_lab import ExternalReferral, LabRequest, LabRequestTest, LabResult
from app.schemas.admin import (
    LabParameterOut,
    LabTestCreateRequest,
    LabTestOut,
    LabTestUpdateRequest,
    paise_to_rupees_str,
    resolve_paise,
)
from app.schemas.lab import (
    ExternalReferralCreateRequest,
    ExternalReferralOut,
    ExternalReferralReceiveRequest,
    LabOptionsOut,
    LabRequestCancelRequest,
    LabRequestCreateRequest,
    LabRequestOut,
    LabRequestPageOut,
    LabRequestTestOut,
    LabResultOut,
    LabResultsSubmitRequest,
)
from app.schemas.patients import OptionItemOut
from app.services.billing_interface import add_invoice_line


def get_lab_options() -> LabOptionsOut:
    def _opts(vals: tuple[str, ...]) -> list[OptionItemOut]:
        return [OptionItemOut(value=v, label=v.replace("_", " ").capitalize()) for v in vals]

    return LabOptionsOut(
        request_statuses=_opts(enum_values(LabRequestStatus)),
        lab_flags=_opts(enum_values(LabFlag)),
        external_statuses=_opts(enum_values(ExternalReferralStatus)),
    )


def _lab_test_out(db: Session, row: LabTest) -> LabTestOut:
    params = db.scalars(
        select(LabTestParameter)
        .where(LabTestParameter.test_id == row.id)
        .order_by(LabTestParameter.sort_order.asc(), LabTestParameter.id.asc())
    ).all()
    return LabTestOut(
        id=row.id,
        code=row.code,
        branch_id=row.branch_id,
        name=row.name,
        group_name=row.group_name,
        price_paise=row.price_paise,
        price_rupees=paise_to_rupees_str(row.price_paise),
        tax_enabled=row.tax_enabled,
        tax_basis_points=row.tax_basis_points,
        is_active=row.is_active,
        parameters=[
            LabParameterOut(
                id=p.id,
                test_id=p.test_id,
                name=p.name,
                unit=p.unit,
                ref_low=str(p.ref_low) if p.ref_low is not None else None,
                ref_high=str(p.ref_high) if p.ref_high is not None else None,
                ref_text=p.ref_text,
                sort_order=p.sort_order,
            )
            for p in params
        ],
    )


def list_lab_tests(db: Session, ctx: CurrentUser, *, q: str | None = None, active_only: bool = False) -> list[LabTestOut]:
    stmt = select(LabTest).where(LabTest.branch_id == ctx.branch_id)
    if active_only:
        stmt = stmt.where(LabTest.is_active.is_(True))
    clean_q = validate_search_query(q)
    if clean_q:
        like = f"%{escape_like(clean_q)}%"
        stmt = stmt.where(or_(LabTest.name.ilike(like, escape="\\"), LabTest.code.ilike(like, escape="\\")))
    return [_lab_test_out(db, r) for r in db.scalars(stmt.order_by(LabTest.name.asc(), LabTest.id.asc())).all()]


def create_lab_test(db: Session, ctx: CurrentUser, payload: LabTestCreateRequest) -> LabTestOut:
    price_paise = resolve_paise(paise=payload.price_paise, rupees=payload.price_rupees, field_label="price", required=True)
    assert price_paise is not None
    row = LabTest(
        code=next_code(db, CODE_PREFIXES["lab_test"]),
        branch_id=ctx.branch_id,
        name=payload.name.strip(),
        group_name=payload.group_name.strip() if payload.group_name else None,
        price_paise=price_paise,
        tax_enabled=payload.tax_enabled,
        tax_basis_points=payload.tax_basis_points,
        is_active=True,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(row)
    db.flush()
    for idx, p in enumerate(payload.parameters):
        if p.ref_low is not None and p.ref_high is not None and p.ref_low > p.ref_high:
            raise FieldValidationError({"parameters": "Lab parameter ref_low must be <= ref_high."})
        db.add(
            LabTestParameter(
                test_id=row.id,
                name=p.name.strip(),
                unit=p.unit.strip() if p.unit else None,
                ref_low=p.ref_low,
                ref_high=p.ref_high,
                ref_text=p.ref_text.strip() if p.ref_text else None,
                sort_order=p.sort_order if p.sort_order else idx,
                created_by_staff_id=ctx.staff_id,
                updated_by_staff_id=ctx.staff_id,
            )
        )
    db.flush()
    out = _lab_test_out(db, row)
    write_audit(db, ctx, action="lab_test.create", entity_type="lab_test", entity_id=row.id, after=out.model_dump())
    db.commit()
    return out


def deactivate_lab_test(db: Session, ctx: CurrentUser, test_id: int) -> LabTestOut:
    row = db.scalar(select(LabTest).where(LabTest.id == test_id, LabTest.branch_id == ctx.branch_id))
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "LAB_TEST_NOT_FOUND", "Lab test not found.")
    before = _lab_test_out(db, row).model_dump()
    row.is_active = False
    row.updated_by_staff_id = ctx.staff_id
    out = _lab_test_out(db, row)
    write_audit(db, ctx, action="lab_test.deactivate", entity_type="lab_test", entity_id=row.id, before=before, after=out.model_dump())
    db.commit()
    return out


def _requests_to_out(db: Session, reqs: list[LabRequest], *, include_results: bool = True) -> list[LabRequestOut]:
    if not reqs:
        return []
    req_ids = [r.id for r in reqs]
    pt_ids = {r.patient_id for r in reqs}
    staff_ids = {r.ordered_by_staff_id for r in reqs} | {r.collected_by_staff_id for r in reqs if r.collected_by_staff_id}

    pt_map = {p.id: p for p in db.scalars(select(Patient).where(Patient.id.in_(pt_ids))).all()}
    lrt_rows = db.scalars(
        select(LabRequestTest).where(LabRequestTest.request_id.in_(req_ids)).order_by(LabRequestTest.id.asc())
    ).all()
    test_ids = {lrt.test_id for lrt in lrt_rows}
    test_map = {t.id: t for t in db.scalars(select(LabTest).where(LabTest.id.in_(test_ids))).all()} if test_ids else {}

    params_by_test: dict[int, list[LabTestParameter]] = {}
    if include_results and test_ids:
        for p in db.scalars(
            select(LabTestParameter)
            .where(LabTestParameter.test_id.in_(test_ids))
            .order_by(LabTestParameter.sort_order.asc(), LabTestParameter.id.asc())
        ).all():
            params_by_test.setdefault(p.test_id, []).append(p)

    lrt_ids = [lrt.id for lrt in lrt_rows]
    res_by_lrt_param: dict[tuple[int, int], LabResult] = {}
    ext_by_lrt: dict[int, list[ExternalReferral]] = {}
    if include_results and lrt_ids:
        for res in db.scalars(select(LabResult).where(LabResult.lab_request_test_id.in_(lrt_ids))).all():
            res_by_lrt_param[(res.lab_request_test_id, res.parameter_id)] = res
            if res.entered_by_staff_id:
                staff_ids.add(res.entered_by_staff_id)
            if res.verified_by_staff_id:
                staff_ids.add(res.verified_by_staff_id)
        for ref in db.scalars(select(ExternalReferral).where(ExternalReferral.lab_request_test_id.in_(lrt_ids)).order_by(ExternalReferral.id.asc())).all():
            ext_by_lrt.setdefault(ref.lab_request_test_id, []).append(ref)

    staff_map = {s.id: s.full_name for s in db.scalars(select(Staff).where(Staff.id.in_(staff_ids))).all()} if staff_ids else {}
    req_by_id = {r.id: r for r in reqs}

    tests_by_req: dict[int, list[LabRequestTestOut]] = {}
    for lrt in lrt_rows:
        t = test_map[lrt.test_id]
        req_obj = req_by_id[lrt.request_id]
        pt = pt_map[req_obj.patient_id]
        res_outs: list[LabResultOut] = []
        if include_results:
            for param in params_by_test.get(t.id, []):
                existing = res_by_lrt_param.get((lrt.id, param.id))
                if existing is not None:
                    res_outs.append(
                        LabResultOut(
                            id=existing.id,
                            lab_request_test_id=lrt.id,
                            parameter_id=param.id,
                            parameter_name=param.name,
                            unit=existing.unit_snapshot or param.unit,
                            ref_low=str(existing.ref_low_snapshot) if existing.ref_low_snapshot is not None else (str(param.ref_low) if param.ref_low is not None else None),
                            ref_high=str(existing.ref_high_snapshot) if existing.ref_high_snapshot is not None else (str(param.ref_high) if param.ref_high is not None else None),
                            ref_text=param.ref_text,
                            value_numeric=str(existing.value_numeric) if existing.value_numeric is not None else None,
                            value_text=existing.value_text,
                            flag_snapshot=LabFlag(existing.flag_snapshot) if existing.flag_snapshot else None,
                            entered_by_staff_name=staff_map.get(existing.entered_by_staff_id) if existing.entered_by_staff_id else None,
                            verified_by_staff_name=staff_map.get(existing.verified_by_staff_id) if existing.verified_by_staff_id else None,
                            released_at=ensure_utc(existing.released_at),
                        )
                    )
                else:
                    res_outs.append(
                        LabResultOut(
                            id=None,
                            lab_request_test_id=lrt.id,
                            parameter_id=param.id,
                            parameter_name=param.name,
                            unit=param.unit,
                            ref_low=str(param.ref_low) if param.ref_low is not None else None,
                            ref_high=str(param.ref_high) if param.ref_high is not None else None,
                            ref_text=param.ref_text,
                        )
                    )
        ext_outs = [
            ExternalReferralOut(
                id=er.id,
                lab_request_test_id=lrt.id,
                request_id=req_obj.id,
                request_code=req_obj.code,
                patient_code=pt.code,
                patient_name=pt.full_name,
                test_name=t.name,
                external_lab_name=er.external_lab_name,
                sent_at=ensure_utc(er.sent_at) or utc_now(),
                status=ExternalReferralStatus(er.status),
                report_document_id=er.report_document_id,
            )
            for er in ext_by_lrt.get(lrt.id, [])
        ]
        tests_by_req.setdefault(lrt.request_id, []).append(
            LabRequestTestOut(
                id=lrt.id,
                request_id=lrt.request_id,
                test_id=t.id,
                test_code=t.code,
                test_name=t.name,
                group_name=t.group_name,
                price_paise=t.price_paise,
                price_rupees=paise_to_rupees_str(t.price_paise),
                is_external=lrt.is_external,
                results=res_outs,
                external_referrals=ext_outs,
            )
        )

    out: list[LabRequestOut] = []
    for r in reqs:
        pt = pt_map[r.patient_id]
        out.append(
            LabRequestOut(
                id=r.id,
                code=r.code,
                branch_id=r.branch_id,
                patient_id=r.patient_id,
                patient_code=pt.code,
                patient_name=pt.full_name,
                episode_id=r.episode_id,
                ordered_by_staff_id=r.ordered_by_staff_id,
                ordered_by_name=staff_map.get(r.ordered_by_staff_id, "Clinician"),
                status=LabRequestStatus(r.status),
                collected_at=ensure_utc(r.collected_at),
                collected_by_staff_name=staff_map.get(r.collected_by_staff_id) if r.collected_by_staff_id else None,
                cancel_reason=r.cancel_reason,
                created_at=ensure_utc(r.created_at) or utc_now(),
                tests=tests_by_req.get(r.id, []),
            )
        )
    return out


def list_lab_requests(
    db: Session,
    ctx: CurrentUser,
    *,
    q: str | None = None,
    status_filter: LabRequestStatus | None = None,
    patient_id: int | None = None,
    page: int = 1,
    page_size: int = 25,
) -> LabRequestPageOut:
    stmt = select(LabRequest).where(LabRequest.branch_id == ctx.branch_id)
    if status_filter is not None:
        stmt = stmt.where(LabRequest.status == status_filter.value)
    if patient_id is not None:
        stmt = stmt.where(LabRequest.patient_id == patient_id)
    clean_q = validate_search_query(q)
    if clean_q:
        like = f"%{escape_like(clean_q)}%"
        stmt = stmt.join(Patient, Patient.id == LabRequest.patient_id).where(
            or_(
                LabRequest.code.ilike(like, escape="\\"),
                Patient.full_name.ilike(like, escape="\\"),
                Patient.code.ilike(like, escape="\\"),
            )
        )
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(
        stmt.order_by(LabRequest.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return LabRequestPageOut(
        items=_requests_to_out(db, rows, include_results=False),
        total=total,
        page=page,
        page_size=page_size,
    )


def get_lab_request_detail(db: Session, ctx: CurrentUser, request_id: int) -> LabRequestOut:
    req = db.scalar(select(LabRequest).where(LabRequest.id == request_id, LabRequest.branch_id == ctx.branch_id))
    if req is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "LAB_REQUEST_NOT_FOUND", "Lab request not found.")
    return _requests_to_out(db, [req], include_results=True)[0]


def create_lab_request(db: Session, ctx: CurrentUser, payload: LabRequestCreateRequest) -> LabRequestOut:
    pt = db.scalar(select(Patient).where(Patient.id == payload.patient_id, Patient.home_branch_id == ctx.branch_id))
    if pt is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PATIENT_NOT_FOUND", "Patient not found.")

    if not (ctx.is_admin or ctx.has_permission("lab", "edit")):
        visible = db.scalar(select(Patient.id).where(Patient.id == pt.id, visible_patient_filter(ctx)))
        if visible is None:
            raise AppError(status.HTTP_403_FORBIDDEN, "OUT_OF_SCOPE", "Patient is outside your scope.")

    if payload.episode_id is not None:
        ep = db.scalar(select(Episode).where(Episode.id == payload.episode_id, Episode.branch_id == ctx.branch_id))
        if ep is None or ep.patient_id != pt.id:
            raise FieldValidationError({"episode_id": "Episode not found for this patient."})

    seen_tests: set[int] = set()
    for idx, t_in in enumerate(payload.tests):
        if t_in.test_id in seen_tests:
            raise FieldValidationError({f"tests.{idx}.test_id": "Duplicate test in the same lab order."})
        seen_tests.add(t_in.test_id)
        lt = db.scalar(select(LabTest).where(LabTest.id == t_in.test_id, LabTest.branch_id == ctx.branch_id, LabTest.is_active.is_(True)))
        if lt is None:
            raise FieldValidationError({f"tests.{idx}.test_id": "Active lab test not found in branch."})

    req = LabRequest(
        code=next_code(db, CODE_PREFIXES["lab_request"]),
        branch_id=ctx.branch_id,
        patient_id=pt.id,
        episode_id=payload.episode_id,
        ordered_by_staff_id=ctx.staff_id,
        status=LabRequestStatus.REQUESTED.value,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(req)
    db.flush()

    for t_in in payload.tests:
        db.add(
            LabRequestTest(
                request_id=req.id,
                test_id=t_in.test_id,
                is_external=t_in.is_external,
                created_by_staff_id=ctx.staff_id,
                updated_by_staff_id=ctx.staff_id,
            )
        )
    db.flush()

    write_audit(
        db,
        ctx,
        action="lab_request.create",
        entity_type="lab_request",
        entity_id=req.id,
        after={"code": req.code, "patient_id": req.patient_id, "test_count": len(payload.tests)},
        patient_id=req.patient_id,
        episode_id=req.episode_id,
    )
    db.commit()
    return get_lab_request_detail(db, ctx, req.id)


def collect_lab_sample(db: Session, ctx: CurrentUser, request_id: int) -> LabRequestOut:
    req = db.scalar(select(LabRequest).where(LabRequest.id == request_id, LabRequest.branch_id == ctx.branch_id))
    if req is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "LAB_REQUEST_NOT_FOUND", "Lab request not found.")
    if req.status != LabRequestStatus.REQUESTED.value:
        raise AppError(status.HTTP_409_CONFLICT, "INVALID_STATUS", "Sample can only be collected for requested orders.")

    now = utc_now()
    before = {"status": req.status}
    req.status = LabRequestStatus.COLLECTED.value
    req.collected_at = now
    req.collected_by_staff_id = ctx.staff_id
    req.updated_by_staff_id = ctx.staff_id

    lrts = db.scalars(select(LabRequestTest).where(LabRequestTest.request_id == req.id).order_by(LabRequestTest.id.asc())).all()
    for lrt in lrts:
        lt = db.get(LabTest, lrt.test_id)
        assert lt is not None
        add_invoice_line(
            db,
            ctx,
            patient_id=req.patient_id,
            episode_id=req.episode_id,
            source_type=InvoiceSourceType.LAB.value,
            source_id=lrt.id,
            description=lt.name,
            qty=1,
            unit_price_paise=lt.price_paise,
            tax_basis_points=lt.tax_basis_points if lt.tax_enabled else 0,
        )

    write_audit(
        db,
        ctx,
        action="lab_request.collect",
        entity_type="lab_request",
        entity_id=req.id,
        before=before,
        after={"status": req.status, "collected_at": now.isoformat()},
        patient_id=req.patient_id,
        episode_id=req.episode_id,
    )
    db.commit()
    return get_lab_request_detail(db, ctx, req.id)


def _compute_flag(val: Decimal | None, low: Decimal | None, high: Decimal | None, explicit: LabFlag | None) -> str | None:
    if explicit is not None:
        return explicit.value
    if val is None:
        return None
    if low is not None and val < low:
        return LabFlag.LOW.value
    if high is not None and val > high:
        return LabFlag.HIGH.value
    if low is not None or high is not None:
        return LabFlag.NORMAL.value
    return None


def submit_lab_results(
    db: Session,
    ctx: CurrentUser,
    request_id: int,
    payload: LabResultsSubmitRequest,
) -> LabRequestOut:
    req = db.scalar(select(LabRequest).where(LabRequest.id == request_id, LabRequest.branch_id == ctx.branch_id))
    if req is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "LAB_REQUEST_NOT_FOUND", "Lab request not found.")
    if req.status not in (LabRequestStatus.COLLECTED.value, LabRequestStatus.RESULTED.value):
        raise AppError(status.HTTP_409_CONFLICT, "INVALID_STATUS", "Results can only be entered after sample collection and before release.")

    lrts = {lrt.id: lrt for lrt in db.scalars(select(LabRequestTest).where(LabRequestTest.request_id == req.id)).all()}
    before_status = req.status

    for item in payload.results:
        lrt = lrts.get(item.lab_request_test_id)
        if lrt is None:
            raise AppError(status.HTTP_404_NOT_FOUND, "LAB_TEST_ITEM_NOT_FOUND", "Lab test item does not belong to this request.")
        param = db.scalar(
            select(LabTestParameter).where(
                LabTestParameter.id == item.parameter_id,
                LabTestParameter.test_id == lrt.test_id,
            )
        )
        if param is None:
            raise FieldValidationError({"results": f"Parameter #{item.parameter_id} does not belong to test."})

        flag = _compute_flag(item.value_numeric, param.ref_low, param.ref_high, item.flag_snapshot)
        existing = db.scalar(
            select(LabResult).where(
                LabResult.lab_request_test_id == lrt.id,
                LabResult.parameter_id == param.id,
            )
        )
        if existing is None:
            existing = LabResult(
                lab_request_test_id=lrt.id,
                parameter_id=param.id,
                value_numeric=item.value_numeric,
                value_text=item.value_text,
                unit_snapshot=param.unit,
                ref_low_snapshot=param.ref_low,
                ref_high_snapshot=param.ref_high,
                flag_snapshot=flag,
                entered_by_staff_id=ctx.staff_id,
                created_by_staff_id=ctx.staff_id,
                updated_by_staff_id=ctx.staff_id,
            )
            db.add(existing)
        else:
            existing.value_numeric = item.value_numeric
            existing.value_text = item.value_text
            existing.unit_snapshot = param.unit
            existing.ref_low_snapshot = param.ref_low
            existing.ref_high_snapshot = param.ref_high
            existing.flag_snapshot = flag
            existing.entered_by_staff_id = ctx.staff_id
            existing.updated_by_staff_id = ctx.staff_id

    req.status = LabRequestStatus.RESULTED.value
    req.updated_by_staff_id = ctx.staff_id
    db.flush()

    write_audit(
        db,
        ctx,
        action="lab_request.results",
        entity_type="lab_request",
        entity_id=req.id,
        before={"status": before_status},
        after={"status": req.status, "result_count": len(payload.results)},
        patient_id=req.patient_id,
        episode_id=req.episode_id,
    )
    db.commit()
    return get_lab_request_detail(db, ctx, req.id)


def release_lab_results(db: Session, ctx: CurrentUser, request_id: int) -> LabRequestOut:
    req = db.scalar(select(LabRequest).where(LabRequest.id == request_id, LabRequest.branch_id == ctx.branch_id))
    if req is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "LAB_REQUEST_NOT_FOUND", "Lab request not found.")
    if req.status != LabRequestStatus.RESULTED.value:
        raise AppError(status.HTTP_409_CONFLICT, "INVALID_STATUS", "Results must be entered before releasing.")

    lrt_ids = list(db.scalars(select(LabRequestTest.id).where(LabRequestTest.request_id == req.id)).all())
    results = db.scalars(select(LabResult).where(LabResult.lab_request_test_id.in_(lrt_ids))).all() if lrt_ids else []
    if not results:
        raise AppError(status.HTTP_409_CONFLICT, "NO_RESULTS", "Enter at least one result before releasing.")

    now = utc_now()
    for r in results:
        r.verified_by_staff_id = ctx.staff_id
        r.released_at = now
        r.updated_by_staff_id = ctx.staff_id

    req.status = LabRequestStatus.RELEASED.value
    req.updated_by_staff_id = ctx.staff_id
    write_audit(
        db,
        ctx,
        action="lab_request.release",
        entity_type="lab_request",
        entity_id=req.id,
        before={"status": LabRequestStatus.RESULTED.value},
        after={"status": req.status, "released_at": now.isoformat()},
        patient_id=req.patient_id,
        episode_id=req.episode_id,
    )
    db.commit()
    return get_lab_request_detail(db, ctx, req.id)


def cancel_lab_request(
    db: Session,
    ctx: CurrentUser,
    request_id: int,
    payload: LabRequestCancelRequest,
) -> LabRequestOut:
    req = db.scalar(select(LabRequest).where(LabRequest.id == request_id, LabRequest.branch_id == ctx.branch_id))
    if req is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "LAB_REQUEST_NOT_FOUND", "Lab request not found.")
    if req.status not in (LabRequestStatus.REQUESTED.value, LabRequestStatus.COLLECTED.value):
        raise AppError(status.HTTP_409_CONFLICT, "INVALID_STATUS", "Only requested or collected orders without results can be cancelled.")

    before = {"status": req.status}
    req.status = LabRequestStatus.CANCELLED.value
    req.cancel_reason = payload.reason
    req.updated_by_staff_id = ctx.staff_id
    write_audit(
        db,
        ctx,
        action="lab_request.cancel",
        entity_type="lab_request",
        entity_id=req.id,
        before=before,
        after={"status": req.status, "cancel_reason": req.cancel_reason},
        patient_id=req.patient_id,
        episode_id=req.episode_id,
        reason=payload.reason,
    )
    db.commit()
    return get_lab_request_detail(db, ctx, req.id)


def list_external_referrals(db: Session, ctx: CurrentUser) -> list[ExternalReferralOut]:
    rows = db.execute(
        select(ExternalReferral, LabRequestTest, LabRequest, Patient, LabTest)
        .join(LabRequestTest, LabRequestTest.id == ExternalReferral.lab_request_test_id)
        .join(LabRequest, LabRequest.id == LabRequestTest.request_id)
        .join(Patient, Patient.id == LabRequest.patient_id)
        .join(LabTest, LabTest.id == LabRequestTest.test_id)
        .where(LabRequest.branch_id == ctx.branch_id)
        .order_by(ExternalReferral.id.desc())
        .limit(100)
    ).all()
    return [
        ExternalReferralOut(
            id=er.id,
            lab_request_test_id=lrt.id,
            request_id=req.id,
            request_code=req.code,
            patient_code=pt.code,
            patient_name=pt.full_name,
            test_name=lt.name,
            external_lab_name=er.external_lab_name,
            sent_at=ensure_utc(er.sent_at) or utc_now(),
            status=ExternalReferralStatus(er.status),
            report_document_id=er.report_document_id,
        )
        for er, lrt, req, pt, lt in rows
    ]


def create_external_referral(
    db: Session,
    ctx: CurrentUser,
    request_id: int,
    payload: ExternalReferralCreateRequest,
) -> ExternalReferralOut:
    req = db.scalar(select(LabRequest).where(LabRequest.id == request_id, LabRequest.branch_id == ctx.branch_id))
    if req is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "LAB_REQUEST_NOT_FOUND", "Lab request not found.")
    lrt = db.scalar(
        select(LabRequestTest).where(
            LabRequestTest.id == payload.lab_request_test_id,
            LabRequestTest.request_id == req.id,
        )
    )
    if lrt is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "LAB_TEST_ITEM_NOT_FOUND", "Test item not found on this lab request.")
    lrt.is_external = True
    lrt.updated_by_staff_id = ctx.staff_id
    now = utc_now()
    er = ExternalReferral(
        lab_request_test_id=lrt.id,
        external_lab_name=payload.external_lab_name,
        sent_at=now,
        status=ExternalReferralStatus.SENT.value,
        created_by_staff_id=ctx.staff_id,
        updated_by_staff_id=ctx.staff_id,
    )
    db.add(er)
    db.flush()
    write_audit(
        db,
        ctx,
        action="external_referral.create",
        entity_type="external_referral",
        entity_id=er.id,
        after={"request_id": req.id, "external_lab_name": er.external_lab_name},
        patient_id=req.patient_id,
        episode_id=req.episode_id,
    )
    db.commit()
    pt = db.get(Patient, req.patient_id)
    lt = db.get(LabTest, lrt.test_id)
    assert pt is not None and lt is not None
    return ExternalReferralOut(
        id=er.id,
        lab_request_test_id=lrt.id,
        request_id=req.id,
        request_code=req.code,
        patient_code=pt.code,
        patient_name=pt.full_name,
        test_name=lt.name,
        external_lab_name=er.external_lab_name,
        sent_at=ensure_utc(er.sent_at) or now,
        status=ExternalReferralStatus(er.status),
        report_document_id=er.report_document_id,
    )


def receive_external_referral(
    db: Session,
    ctx: CurrentUser,
    referral_id: int,
    payload: ExternalReferralReceiveRequest,
) -> ExternalReferralOut:
    row = db.execute(
        select(ExternalReferral, LabRequestTest, LabRequest, Patient, LabTest)
        .join(LabRequestTest, LabRequestTest.id == ExternalReferral.lab_request_test_id)
        .join(LabRequest, LabRequest.id == LabRequestTest.request_id)
        .join(Patient, Patient.id == LabRequest.patient_id)
        .join(LabTest, LabTest.id == LabRequestTest.test_id)
        .where(ExternalReferral.id == referral_id, LabRequest.branch_id == ctx.branch_id)
    ).first()
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "REFERRAL_NOT_FOUND", "External referral not found.")
    er, lrt, req, pt, lt = row
    if er.status == ExternalReferralStatus.RECEIVED.value:
        raise AppError(status.HTTP_409_CONFLICT, "ALREADY_RECEIVED", "External referral already marked received.")
    before = {"status": er.status, "report_document_id": er.report_document_id}
    er.status = ExternalReferralStatus.RECEIVED.value
    er.report_document_id = payload.report_document_id
    er.updated_by_staff_id = ctx.staff_id
    write_audit(
        db,
        ctx,
        action="external_referral.receive",
        entity_type="external_referral",
        entity_id=er.id,
        before=before,
        after={"status": er.status, "report_document_id": er.report_document_id},
        patient_id=req.patient_id,
        episode_id=req.episode_id,
    )
    db.commit()
    return ExternalReferralOut(
        id=er.id,
        lab_request_test_id=lrt.id,
        request_id=req.id,
        request_code=req.code,
        patient_code=pt.code,
        patient_name=pt.full_name,
        test_name=lt.name,
        external_lab_name=er.external_lab_name,
        sent_at=ensure_utc(er.sent_at) or utc_now(),
        status=ExternalReferralStatus(er.status),
        report_document_id=er.report_document_id,
    )
