"""Idempotent database bootstrap for HosPAI Rehab v2 (never seed/dummy data)."""
from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

V2_BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(V2_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(V2_BACKEND_DIR))

import app.models  # noqa: E402, F401
from app.core.settings_registry import get_default_settings  # noqa: E402
from app.db.codes import CODE_PREFIXES, next_code  # noqa: E402
from app.db.session import create_db_engine, create_session_factory  # noqa: E402
from app.models.enums import PermissionKind, PermissionLevel, RefListKey  # noqa: E402
from app.models.foundation import Branch, Permission, RefItem, Role, RolePermission, Setting  # noqa: E402

PERMISSION_CATALOGUE: tuple[tuple[str, str, str, str, str], ...] = (
    ("patients.list", "patients", "View patient list and search", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("patients.register", "patients", "Register and edit patients", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("calendar.book", "scheduling", "View and book appointments", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("vitals.record", "clinical", "View and record vitals", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("assessment", "clinical", "Perform and view clinical assessments", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("careplan.clinical", "care_plan", "Author and view clinical care plans", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("careplan.pricing", "care_plan", "Price care plans and quotations", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("sessions", "treatment", "Document and view therapy sessions", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("progress_discharge", "treatment", "Manage progress reviews, discharge, and follow-ups", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("inpatient.admit", "inpatient", "Admit and assign beds for inpatients", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("inpatient.ward", "inpatient", "Manage inpatient ward nursing tasks and handovers", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("billing.collect", "billing", "Create invoices and collect payments", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("pharmacy", "pharmacy", "Manage pharmacy stock and dispenses", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("lab", "lab", "Manage lab requests, results, and referrals", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("reports", "reports", "Access clinical and financial reports", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("admin", "admin", "Configure branch, staff, roles, and catalogues", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("approve.waive_dues", "approvals", "Approve dues waivers", PermissionKind.APPROVAL.value, PermissionLevel.YES.value),
    ("approve.refund", "approvals", "Approve patient refunds", PermissionKind.APPROVAL.value, PermissionLevel.YES.value),
    ("approve.discount", "approvals", "Approve discounts above limit", PermissionKind.APPROVAL.value, PermissionLevel.YES.value),
    ("approve.reopen_day", "approvals", "Approve reopening a closed business date", PermissionKind.APPROVAL.value, PermissionLevel.YES.value),
    ("patients.see_all", "scope", "View patients across all clinicians", PermissionKind.SCOPE.value, PermissionLevel.YES.value),
    ("patients.break_glass", "scope", "Emergency break-glass patient access", PermissionKind.SCOPE.value, PermissionLevel.YES.value),
)

DEFAULT_ROLE_DEFINITIONS: tuple[tuple[str, str, bool, dict[str, str]], ...] = (
    (
        "Admin",
        "Editable default role (system admin): full access, approvals, and scope.",
        True,
        {key: max_level for key, _, _, _, max_level in PERMISSION_CATALOGUE},
    ),
    (
        "Doctor",
        "Editable default role: clinical assessment, care planning, and discharge.",
        False,
        {
            "assessment": PermissionLevel.EDIT.value,
            "careplan.clinical": PermissionLevel.EDIT.value,
            "progress_discharge": PermissionLevel.EDIT.value,
            "patients.list": PermissionLevel.VIEW.value,
            "calendar.book": PermissionLevel.VIEW.value,
            "vitals.record": PermissionLevel.VIEW.value,
            "sessions": PermissionLevel.VIEW.value,
            "pharmacy": PermissionLevel.VIEW.value,
            "lab": PermissionLevel.VIEW.value,
        },
    ),
    (
        "Therapist",
        "Editable default role: therapy sessions and clinical assessments.",
        False,
        {
            "sessions": PermissionLevel.EDIT.value,
            "assessment": PermissionLevel.EDIT.value,
            "careplan.clinical": PermissionLevel.VIEW.value,
            "patients.list": PermissionLevel.VIEW.value,
            "vitals.record": PermissionLevel.VIEW.value,
            "progress_discharge": PermissionLevel.VIEW.value,
        },
    ),
    (
        "Nurse",
        "Editable default role: vitals recording and inpatient ward operations.",
        False,
        {
            "vitals.record": PermissionLevel.EDIT.value,
            "inpatient.ward": PermissionLevel.EDIT.value,
            "patients.list": PermissionLevel.VIEW.value,
            "calendar.book": PermissionLevel.VIEW.value,
            "assessment": PermissionLevel.VIEW.value,
            "sessions": PermissionLevel.VIEW.value,
        },
    ),
    (
        "Reception",
        "Editable default role: front desk, scheduling, pricing, admissions, and billing.",
        False,
        {
            "patients.register": PermissionLevel.EDIT.value,
            "calendar.book": PermissionLevel.EDIT.value,
            "careplan.pricing": PermissionLevel.EDIT.value,
            "inpatient.admit": PermissionLevel.EDIT.value,
            "billing.collect": PermissionLevel.EDIT.value,
            "patients.list": PermissionLevel.EDIT.value,
        },
    ),
    (
        "Pharmacist",
        "Editable default role: pharmacy dispensing and stock management.",
        False,
        {
            "pharmacy": PermissionLevel.EDIT.value,
        },
    ),
    (
        "Lab technician",
        "Editable default role: laboratory requests and results entry.",
        False,
        {
            "lab": PermissionLevel.EDIT.value,
        },
    ),
)

STARTER_REF_ITEMS: dict[str, tuple[tuple[str, str], ...]] = {
    RefListKey.ID_TYPE.value: (
        ("Aadhaar", "Aadhaar"),
        ("Passport", "Passport"),
        ("Other", "Other"),
    ),
    RefListKey.PAYMENT_METHOD.value: (
        ("Cash", "Cash"),
        ("UPI", "UPI"),
        ("Card", "Card"),
        ("Bank transfer", "Bank transfer"),
    ),
    RefListKey.GUARDIAN_RELATIONSHIP.value: (
        ("Mother", "Mother"),
        ("Father", "Father"),
        ("Guardian", "Guardian"),
        ("Other", "Other"),
    ),
    RefListKey.WARD_TYPE.value: (
        ("General", "General"),
        ("Semi-private", "Semi-private"),
        ("Private", "Private"),
    ),
    RefListKey.LEAVE_TYPE.value: (
        ("Casual", "Casual"),
        ("Sick", "Sick"),
        ("Earned", "Earned"),
    ),
    RefListKey.REFERRAL_SOURCE.value: (
        ("Self / Walk-in", "Self / Walk-in"),
        ("Doctor referral", "Doctor referral"),
        ("Hospital Discharge", "Hospital Discharge"),
        ("Hospital transfer", "Hospital transfer"),
        ("Orthopaedic Surgeon", "Orthopaedic Surgeon"),
        ("Neurologist", "Neurologist"),
        ("General Practitioner", "General Practitioner"),
        ("Physiotherapist", "Physiotherapist"),
        ("Online / Website", "Online / Website"),
        ("Phone Enquiry", "Phone Enquiry"),
        ("Other", "Other"),
    ),
    RefListKey.INSURANCE_PROVIDER.value: (),
}


def run_bootstrap(session: Session) -> Branch:
    """Populate default branch, branch settings, permissions, default roles, and starter reference lists."""
    branch = session.scalar(select(Branch).order_by(Branch.id.asc()).limit(1))
    if branch is None:
        branch = Branch(
            code=next_code(session, CODE_PREFIXES["branch"]),
            name="Main Centre",
            timezone="Asia/Kolkata",
            is_active=True,
        )
        session.add(branch)
        session.flush()

    existing_setting_keys = set(
        session.scalars(select(Setting.key).where(Setting.branch_id == branch.id)).all()
    )
    for key, default_val in get_default_settings().items():
        if key not in existing_setting_keys:
            session.add(Setting(branch_id=branch.id, key=key, value_json=default_val))

    existing_perms = {
        perm.key: perm for perm in session.scalars(select(Permission)).all()
    }
    for key, area, label, kind, max_level in PERMISSION_CATALOGUE:
        if key not in existing_perms:
            perm = Permission(
                key=key,
                area=area,
                label=label,
                kind=kind,
                max_level=max_level,
            )
            session.add(perm)
            session.flush()
            existing_perms[key] = perm

    existing_roles = {role.name: role for role in session.scalars(select(Role)).all()}
    for role_name, description, is_system, grant_map in DEFAULT_ROLE_DEFINITIONS:
        role = existing_roles.get(role_name)
        role_created = False
        if role is None:
            role = Role(
                name=role_name,
                description=description,
                is_system=is_system,
                is_active=True,
            )
            session.add(role)
            session.flush()
            existing_roles[role_name] = role
            role_created = True

        if role_created:
            for perm_key, level in grant_map.items():
                session.add(
                    RolePermission(
                        role_id=role.id,
                        permission_id=existing_perms[perm_key].id,
                        level=level,
                    )
                )

    existing_ref_pairs = set(
        session.execute(select(RefItem.list_key, RefItem.value)).all()
    )
    for list_key, items in STARTER_REF_ITEMS.items():
        for idx, (value, label) in enumerate(items, start=1):
            if (list_key, value) not in existing_ref_pairs:
                session.add(
                    RefItem(
                        list_key=list_key,
                        value=value,
                        label=label,
                        sort_order=idx,
                        is_active=True,
                    )
                )

    session.flush()
    return branch


def main() -> int:
    engine = create_db_engine()
    session_factory = create_session_factory(engine)
    with session_factory() as session:
        with session.begin():
            branch = run_bootstrap(session)
        print(f"Bootstrap complete. Default branch: {branch.code} ({branch.name})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
