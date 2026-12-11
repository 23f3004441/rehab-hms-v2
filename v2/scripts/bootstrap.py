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
from app.models.billing import ExpenseCategory  # noqa: E402
from app.models.catalogues import OutcomeMeasure  # noqa: E402
from app.models.enums import ExpenseCategoryKind  # noqa: E402
from app.models.foundation import (  # noqa: E402
    Branch,
    Department,
    Permission,
    RefItem,
    Role,
    RolePermission,
    Setting,
)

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
    ("billing.view", "billing", "View invoices, payments, packages, and balances", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("billing.catalogue", "billing", "Manage services and rates", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("billing.expenses", "billing", "Record and manage expenses and payables", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("billing.reconcile", "billing", "Close and reconcile the day (cash and collections)", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("billing.manual_line", "billing", "Add manual lines to draft invoices", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("reports.management", "reports", "View management reports", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("reports.operations", "reports", "View operations reports", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("reports.clinical", "reports", "View clinical reports", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("reports.financial", "reports", "View financial reports", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("reports.hr", "reports", "View HR reports", PermissionKind.ACCESS.value, PermissionLevel.EDIT.value),
    ("approve.expense", "approvals", "Approve expenses", PermissionKind.APPROVAL.value, PermissionLevel.YES.value),
    ("approve.credit_note", "approvals", "Approve credit notes", PermissionKind.APPROVAL.value, PermissionLevel.YES.value),
    ("approve.payment_reversal", "approvals", "Approve payment reversals", PermissionKind.APPROVAL.value, PermissionLevel.YES.value),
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
    (
        "Finance Manager",
        "Editable default role: billing oversight, expenses, day close, and financial approvals.",
        False,
        {
            "billing.view": PermissionLevel.EDIT.value,
            "billing.catalogue": PermissionLevel.EDIT.value,
            "billing.expenses": PermissionLevel.EDIT.value,
            "billing.reconcile": PermissionLevel.EDIT.value,
            "billing.manual_line": PermissionLevel.EDIT.value,
            "reports": PermissionLevel.VIEW.value,
            "reports.financial": PermissionLevel.VIEW.value,
            "reports.management": PermissionLevel.VIEW.value,
            "approve.refund": PermissionLevel.YES.value,
            "approve.discount": PermissionLevel.YES.value,
            "approve.expense": PermissionLevel.YES.value,
            "approve.credit_note": PermissionLevel.YES.value,
            "approve.payment_reversal": PermissionLevel.YES.value,
        },
    ),
    (
        "HR Manager",
        "Editable default role: HR reports (no separate HR access keys exist yet).",
        False,
        {
            "reports": PermissionLevel.VIEW.value,
            "reports.hr": PermissionLevel.VIEW.value,
        },
    ),
    (
        "Operations Manager",
        "Editable default role: operations and management reports.",
        False,
        {
            "reports": PermissionLevel.VIEW.value,
            "reports.operations": PermissionLevel.VIEW.value,
            "reports.management": PermissionLevel.VIEW.value,
        },
    ),
    (
        "Clinical Head",
        "Editable default role: clinical reports.",
        False,
        {
            "reports": PermissionLevel.VIEW.value,
            "reports.clinical": PermissionLevel.VIEW.value,
        },
    ),
    (
        "Department Head",
        "Editable default role: operations and clinical reports (department scoping is built later).",
        False,
        {
            "reports": PermissionLevel.VIEW.value,
            "reports.operations": PermissionLevel.VIEW.value,
            "reports.clinical": PermissionLevel.VIEW.value,
        },
    ),
    (
        "Management",
        "Editable default role: all report families, view only.",
        False,
        {
            "reports": PermissionLevel.VIEW.value,
            "reports.management": PermissionLevel.VIEW.value,
            "reports.operations": PermissionLevel.VIEW.value,
            "reports.clinical": PermissionLevel.VIEW.value,
            "reports.financial": PermissionLevel.VIEW.value,
            "reports.hr": PermissionLevel.VIEW.value,
        },
    ),
)

# Starter lists below are editable defaults, not fixed data: admins may rename, deactivate, or add.
STARTER_DEPARTMENTS: tuple[str, ...] = (
    "Physiotherapy",
    "Neuro rehabilitation",
    "Orthopaedic",
    "Sports",
    "Paediatric",
    "Post-operative rehabilitation",
    "Occupational therapy",
    "Speech therapy",
    "Pain management",
    "Fitness and wellness",
)

STARTER_EXPENSE_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("Salaries", ExpenseCategoryKind.SALARY.value),
    ("Consultant fees", ExpenseCategoryKind.CONSULTANT.value),
    ("Rent", ExpenseCategoryKind.RENT.value),
    ("Utilities", ExpenseCategoryKind.UTILITIES.value),
    ("Equipment", ExpenseCategoryKind.EQUIPMENT.value),
    ("Consumables", ExpenseCategoryKind.CONSUMABLES.value),
    ("Administrative", ExpenseCategoryKind.ADMINISTRATIVE.value),
    ("Software", ExpenseCategoryKind.SOFTWARE.value),
    ("Marketing", ExpenseCategoryKind.MARKETING.value),
    ("Reimbursements", ExpenseCategoryKind.REIMBURSEMENT.value),
    ("Other", ExpenseCategoryKind.OTHER.value),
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
        ("Cheque", "Cheque"),
        ("Online payment", "Online payment"),
    ),
    RefListKey.SERVICE_CATEGORY.value: (
        ("Physiotherapy", "Physiotherapy"),
        ("Rehabilitation", "Rehabilitation"),
        ("Specialised therapy", "Specialised therapy"),
        ("Fitness and wellness", "Fitness and wellness"),
        ("Consultation", "Consultation"),
        ("Assessment", "Assessment"),
        ("Home visit", "Home visit"),
        ("Other", "Other"),
    ),
    RefListKey.DISCOUNT_REASON.value: (
        ("Promotional", "Promotional"),
        ("Staff concession", "Staff concession"),
        ("Management concession", "Management concession"),
        ("Package discount", "Package discount"),
        ("Service specific", "Service specific"),
        ("Other", "Other"),
    ),
    RefListKey.COMPLAINT_CATEGORY.value: (
        ("Service quality", "Service quality"),
        ("Waiting time", "Waiting time"),
        ("Staff behaviour", "Staff behaviour"),
        ("Billing", "Billing"),
        ("Facilities and cleanliness", "Facilities and cleanliness"),
        ("Treatment outcome", "Treatment outcome"),
        ("Other", "Other"),
    ),
    RefListKey.DISCONTINUATION_REASON.value: (
        ("Cost", "Cost"),
        ("Distance or travel", "Distance or travel"),
        ("Recovered or goals met", "Recovered or goals met"),
        ("Unsatisfied with service", "Unsatisfied with service"),
        ("Moved to another provider", "Moved to another provider"),
        ("Time constraints", "Time constraints"),
        ("Other", "Other"),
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


# (code, name, scale_min, scale_max, direction, unit, uses_region, uses_side, uses_movement, keywords)
STARTER_OUTCOME_MEASURES: tuple[tuple[str, str, int | None, int | None, str, str, bool, bool, bool, str], ...] = (
    ("NPRS", "Numeric Pain Rating Scale", 0, 10, "lower_better", "points", True, True, False, "pain,nprs,vas"),
    ("ROM", "Range of Motion", 0, 360, "higher_better", "degrees", True, True, True, "range of motion,goniometer,flexion,extension"),
    ("MMT", "Manual Muscle Testing (MRC grade)", 0, 5, "higher_better", "grade", True, True, True, "strength,mrc,muscle power"),
    ("LEFS", "Lower Extremity Functional Scale", 0, 80, "higher_better", "points", False, False, False, "lower limb,knee,hip,ankle,function"),
    ("ODI", "Oswestry Disability Index", 0, 100, "lower_better", "%", False, False, False, "low back,lumbar,oswestry"),
    ("NDI", "Neck Disability Index", 0, 100, "lower_better", "%", False, False, False, "neck,cervical"),
    ("QUICKDASH", "QuickDASH (arm, shoulder and hand)", 0, 100, "lower_better", "points", False, True, False, "arm,shoulder,elbow,wrist,hand,dash"),
    ("BERG", "Berg Balance Scale", 0, 56, "higher_better", "points", False, False, False, "balance,falls,stroke"),
    ("TUG", "Timed Up and Go", 0, None, "lower_better", "seconds", False, False, False, "mobility,falls,gait,timed up and go"),
    ("6MWT", "Six Minute Walk Test", 0, None, "higher_better", "metres", False, False, False, "walk,endurance,cardiac,distance"),
    ("PSFS", "Patient Specific Functional Scale", 0, 10, "higher_better", "points", False, False, False, "patient specific,function,activity"),
    ("GIRTH", "Girth (circumference)", 0, None, "lower_better", "cm", True, True, False, "circumference,swelling,oedema,atrophy"),
)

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
    new_perm_keys: list[str] = []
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
            new_perm_keys.append(key)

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

    # Additive only: an existing Admin role gains newly introduced permissions (never edited or removed ones).
    admin_role = existing_roles.get("Admin")
    if admin_role is not None and new_perm_keys:
        held = set(
            session.scalars(
                select(RolePermission.permission_id).where(RolePermission.role_id == admin_role.id)
            ).all()
        )
        max_levels = {key: max_level for key, _, _, _, max_level in PERMISSION_CATALOGUE}
        for key in new_perm_keys:
            if existing_perms[key].id not in held:
                session.add(
                    RolePermission(
                        role_id=admin_role.id,
                        permission_id=existing_perms[key].id,
                        level=max_levels[key],
                    )
                )

    existing_dept_names = set(
        session.scalars(select(Department.name).where(Department.branch_id == branch.id)).all()
    )
    for dept_name in STARTER_DEPARTMENTS:
        if dept_name not in existing_dept_names:
            session.add(
                Department(
                    code=next_code(session, CODE_PREFIXES["department"]),
                    branch_id=branch.id,
                    name=dept_name,
                    is_active=True,
                )
            )

    existing_cat_names = set(
        session.scalars(select(ExpenseCategory.name).where(ExpenseCategory.branch_id == branch.id)).all()
    )
    for cat_name, cat_kind in STARTER_EXPENSE_CATEGORIES:
        if cat_name not in existing_cat_names:
            session.add(
                ExpenseCategory(branch_id=branch.id, name=cat_name, kind=cat_kind, is_active=True)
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

    existing_measure_codes = set(session.scalars(select(OutcomeMeasure.code)).all())
    for code, name, lo, hi, direction, unit, region, side, movement, keywords in STARTER_OUTCOME_MEASURES:
        if code not in existing_measure_codes:
            session.add(
                OutcomeMeasure(
                    code=code,
                    name=name,
                    scale_min=lo,
                    scale_max=hi,
                    direction=direction,
                    unit=unit,
                    version="1",
                    uses_region=region,
                    uses_side=side,
                    uses_movement=movement,
                    keywords=keywords,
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
