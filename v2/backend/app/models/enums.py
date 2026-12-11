"""Single source of truth for all enumerated text values and CHECK constraints."""
from __future__ import annotations

from enum import StrEnum

from sqlalchemy import CheckConstraint


class StaffStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"


class PermissionKind(StrEnum):
    ACCESS = "access"
    APPROVAL = "approval"
    SCOPE = "scope"


class PermissionLevel(StrEnum):
    VIEW = "view"
    EDIT = "edit"
    YES = "yes"


class RefListKey(StrEnum):
    REFERRAL_SOURCE = "referral_source"
    PAYMENT_METHOD = "payment_method"
    INSURANCE_PROVIDER = "insurance_provider"
    ID_TYPE = "id_type"
    GUARDIAN_RELATIONSHIP = "guardian_relationship"
    WARD_TYPE = "ward_type"
    LEAVE_TYPE = "leave_type"
    SERVICE_CATEGORY = "service_category"
    DISCOUNT_REASON = "discount_reason"
    COMPLAINT_CATEGORY = "complaint_category"
    DISCONTINUATION_REASON = "discontinuation_reason"


class DocumentKind(StrEnum):
    CONSENT = "consent"
    REPORT = "report"
    REFERRAL = "referral"
    PHOTO = "photo"
    LOGO = "logo"
    EXERCISE_MEDIA = "exercise_media"
    OTHER = "other"


class ServiceKind(StrEnum):
    REGISTRATION = "registration"
    CONSULTATION = "consultation"
    FOLLOW_UP = "follow_up"
    SESSION = "session"
    HOME_VISIT_TRAVEL = "home_visit_travel"
    BED_DAY = "bed_day"
    OTHER = "other"


class ServicePricing(StrEnum):
    ONE_TIME = "one_time"
    PER_VISIT = "per_visit"
    PER_SESSION = "per_session"
    PER_KM = "per_km"
    FLAT = "flat"
    PER_DAY = "per_day"


class InventoryKind(StrEnum):
    MEDICINE = "medicine"
    SUPPLY = "supply"
    EQUIPMENT = "equipment"


class OutcomeDirection(StrEnum):
    HIGHER_BETTER = "higher_better"
    LOWER_BETTER = "lower_better"


class VitalKey(StrEnum):
    BP_SYS = "bp_sys"
    BP_DIA = "bp_dia"
    PULSE = "pulse"
    SPO2 = "spo2"
    TEMP_C = "temp_c"
    RESP_RATE = "resp_rate"


class Sex(StrEnum):
    MALE = "male"
    FEMALE = "female"
    OTHER = "other"


class NoIdBasis(StrEnum):
    CHILD_WITH_GUARDIAN = "child_with_guardian"


class PatientStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"


class AllergySeverity(StrEnum):
    MILD = "mild"
    MODERATE = "moderate"
    SEVERE = "severe"


class EnquiryStatus(StrEnum):
    OPEN = "open"
    FOLLOW_UP = "follow_up"
    CONVERTED = "converted"
    LOST = "lost"


class EpisodeStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


class EpisodeEventType(StrEnum):
    OPENED = "opened"
    CLOSED = "closed"
    REOPENED = "reopened"


class EpisodeClinicianRole(StrEnum):
    ASSESSING_DOCTOR = "assessing_doctor"
    OWNER_DOCTOR = "owner_doctor"
    TREATING_THERAPIST = "treating_therapist"


class ConsentGivenBy(StrEnum):
    PATIENT = "patient"
    GUARDIAN = "guardian"


class AppointmentKind(StrEnum):
    ASSESSMENT = "assessment"
    SESSION = "session"
    FOLLOW_UP = "follow_up"
    HOME_VISIT = "home_visit"
    RECONSULTATION = "reconsultation"


class AppointmentLocation(StrEnum):
    OPD = "opd"
    HOME = "home"
    IPD = "ipd"


class AppointmentStatus(StrEnum):
    BOOKED = "booked"
    ARRIVED = "arrived"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    NO_SHOW = "no_show"


class AssessmentStatus(StrEnum):
    DRAFT = "draft"
    SIGNED = "signed"


class AssessmentFindingKind(StrEnum):
    ROM = "rom"
    MMT = "mmt"
    SPECIAL_TEST = "special_test"
    POSTURE = "posture"
    OTHER = "other"


class BodySide(StrEnum):
    LEFT = "left"
    RIGHT = "right"
    BOTH = "both"
    NA = "na"


class EpisodeMeasureStatus(StrEnum):
    ACTIVE = "active"
    RETIRED = "retired"


class MeasureReadingSource(StrEnum):
    ASSESSMENT = "assessment"
    SESSION = "session"
    REVIEW = "review"


class GoalStatus(StrEnum):
    OPEN = "open"
    MET = "met"
    NOT_MET = "not_met"
    DROPPED = "dropped"


class ReferralStatus(StrEnum):
    OPEN = "open"
    DONE = "done"
    CANCELLED = "cancelled"


class AdmissionAdviceStatus(StrEnum):
    ADVISED = "advised"
    ADMITTED = "admitted"
    CANCELLED = "cancelled"


class CarePlanStatus(StrEnum):
    DRAFT = "draft"
    PROPOSED = "proposed"
    ACTIVE = "active"
    ON_HOLD = "on_hold"
    COMPLETED = "completed"
    DISCONTINUED = "discontinued"


class CareSetting(StrEnum):
    OPD = "opd"
    IPD = "ipd"
    HOME = "home"


class BillingMode(StrEnum):
    PACKAGE = "package"
    PER_SESSION = "per_session"


class QuotationStatus(StrEnum):
    DRAFT = "draft"
    SENT = "sent"
    ACCEPTED = "accepted"
    EXPIRED = "expired"
    REJECTED = "rejected"


class SessionStatus(StrEnum):
    DRAFT = "draft"
    SIGNED = "signed"


class ProgressReviewDecision(StrEnum):
    CONTINUE = "continue"
    CHANGE_PLAN = "change_plan"
    READY_TO_DISCHARGE = "ready_to_discharge"


class ProgressReviewStatus(StrEnum):
    DRAFT = "draft"
    SIGNED = "signed"


class DischargeStatus(StrEnum):
    DRAFT = "draft"
    FINAL = "final"


class DischargeOutcome(StrEnum):
    GOALS_MET = "goals_met"
    PARTLY_MET = "partly_met"
    STOPPED_BY_PATIENT = "stopped_by_patient"
    REFERRED = "referred"


class FollowupStatus(StrEnum):
    DUE = "due"
    DONE = "done"
    RESCHEDULED = "rescheduled"
    UNREACHABLE = "unreachable"
    CANCELLED = "cancelled"


class FollowupReminderChannel(StrEnum):
    MANUAL = "manual"


class HousekeepingStatus(StrEnum):
    READY = "ready"
    CLEANING = "cleaning"


class AdmissionStatus(StrEnum):
    ACTIVE = "active"
    DISCHARGED = "discharged"


class ShiftName(StrEnum):
    MORNING = "morning"
    AFTERNOON = "afternoon"
    EVENING = "evening"
    NIGHT = "night"


class NursingTaskStatus(StrEnum):
    OPEN = "open"
    DONE = "done"


class InvoiceKind(StrEnum):
    CLINICAL = "clinical"
    COUNTER_SALE = "counter_sale"


class InvoiceStatus(StrEnum):
    DRAFT = "draft"
    ISSUED = "issued"
    VOID = "void"


class InvoiceSourceType(StrEnum):
    REGISTRATION = "registration"
    CONSULTATION = "consultation"
    SESSION = "session"
    PACKAGE_INSTALMENT = "package_instalment"
    BED_DAY = "bed_day"
    HOME_TRAVEL = "home_travel"
    LAB = "lab"
    PHARMACY = "pharmacy"
    MANUAL = "manual"


class PaymentKind(StrEnum):
    PAYMENT = "payment"
    ADVANCE_DEPOSIT = "advance_deposit"


class PaymentStatus(StrEnum):
    VALID = "valid"
    REVERSED = "reversed"


class DayCloseStatus(StrEnum):
    CLOSED = "closed"
    REOPENED = "reopened"


class StockMovementReason(StrEnum):
    RECEIPT = "receipt"
    DISPENSE = "dispense"
    SALE = "sale"
    RETURN = "return"
    ADJUSTMENT = "adjustment"
    USAGE = "usage"
    PURCHASE_RECEIPT = "purchase_receipt"


class PrescriptionStatus(StrEnum):
    PENDING = "pending"
    PART_DISPENSED = "part_dispensed"
    DISPENSED = "dispensed"
    CANCELLED = "cancelled"


class PurchaseOrderStatus(StrEnum):
    DRAFT = "draft"
    ORDERED = "ordered"
    PART_RECEIVED = "part_received"
    RECEIVED = "received"
    CANCELLED = "cancelled"


class LabRequestStatus(StrEnum):
    REQUESTED = "requested"
    COLLECTED = "collected"
    RESULTED = "resulted"
    RELEASED = "released"
    CANCELLED = "cancelled"


class LabFlag(StrEnum):
    NORMAL = "normal"
    LOW = "low"
    HIGH = "high"
    ABNORMAL = "abnormal"


class ExternalReferralStatus(StrEnum):
    SENT = "sent"
    RECEIVED = "received"


class AttendanceStatus(StrEnum):
    PRESENT = "present"
    ABSENT = "absent"
    LEAVE = "leave"
    HALF_DAY = "half_day"


class LeaveRequestStatus(StrEnum):
    REQUESTED = "requested"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class PayrollRunStatus(StrEnum):
    DRAFT = "draft"
    FINAL = "final"


class PayslipStatus(StrEnum):
    DRAFT = "draft"
    PAID = "paid"


class PayslipLineKind(StrEnum):
    ALLOWANCE = "allowance"
    DEDUCTION = "deduction"


class PackageKind(StrEnum):
    FIXED_SESSIONS = "fixed_sessions"
    MEMBERSHIP = "membership"


class PackagePeriod(StrEnum):
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"


class PackagePurchaseStatus(StrEnum):
    PENDING_PAYMENT = "pending_payment"
    ACTIVE = "active"
    COMPLETED = "completed"
    EXPIRED = "expired"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"


class PackageSessionUseStatus(StrEnum):
    USED = "used"
    REVERSED = "reversed"


class DiscountType(StrEnum):
    PERCENT = "percent"
    FIXED = "fixed"


class CreditNoteKind(StrEnum):
    ADJUSTMENT = "adjustment"
    CANCELLED_SERVICE = "cancelled_service"
    CORRECTION = "correction"


class CreditNoteStatus(StrEnum):
    ISSUED = "issued"
    VOID = "void"


class ReceivableChannel(StrEnum):
    CALL = "call"
    VISIT = "visit"
    MESSAGE = "message"
    OTHER = "other"


class ReceivableStatus(StrEnum):
    OPEN = "open"
    PROMISED = "promised"
    PAID = "paid"
    ESCALATED = "escalated"
    CLOSED = "closed"


class CorporateStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"


class ConsolidatedInvoiceStatus(StrEnum):
    DRAFT = "draft"
    ISSUED = "issued"
    VOID = "void"


class ExpenseCategoryKind(StrEnum):
    SALARY = "salary"
    CONSULTANT = "consultant"
    RENT = "rent"
    UTILITIES = "utilities"
    EQUIPMENT = "equipment"
    CONSUMABLES = "consumables"
    ADMINISTRATIVE = "administrative"
    SOFTWARE = "software"
    MARKETING = "marketing"
    REIMBURSEMENT = "reimbursement"
    OTHER = "other"


class PayeeType(StrEnum):
    SUPPLIER = "supplier"
    STAFF = "staff"
    OTHER = "other"


class ExpenseStatus(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class ExpensePaymentStatus(StrEnum):
    VALID = "valid"
    REVERSED = "reversed"


class ComplaintStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    CLOSED = "closed"


class BloodGroup(StrEnum):
    A_POS = "A+"
    A_NEG = "A-"
    B_POS = "B+"
    B_NEG = "B-"
    AB_POS = "AB+"
    AB_NEG = "AB-"
    O_POS = "O+"
    O_NEG = "O-"
    UNKNOWN = "unknown"


class MaritalStatus(StrEnum):
    SINGLE = "single"
    MARRIED = "married"
    DIVORCED = "divorced"
    WIDOWED = "widowed"
    SEPARATED = "separated"


class PatientPriority(StrEnum):
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class ObservationStatus(StrEnum):
    RECORDED = "recorded"
    NOT_RECORDED = "not_recorded"
    NOT_APPLICABLE = "not_applicable"
    UNABLE_TO_ASSESS = "unable_to_assess"
    DECLINED = "declined"


# Statuses that must carry a written reason.
OBSERVATION_REASON_REQUIRED: tuple[str, ...] = (
    ObservationStatus.UNABLE_TO_ASSESS.value,
    ObservationStatus.DECLINED.value,
)


class EquipmentStatus(StrEnum):
    IN_SERVICE = "in_service"
    UNDER_MAINTENANCE = "under_maintenance"
    OUT_OF_SERVICE = "out_of_service"
    RETIRED = "retired"


class SampleType(StrEnum):
    BLOOD = "blood"
    SERUM = "serum"
    URINE = "urine"
    STOOL = "stool"
    SWAB = "swab"
    SPUTUM = "sputum"
    FLUID = "fluid"
    TISSUE = "tissue"
    OTHER = "other"


class EmploymentType(StrEnum):
    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    CONTRACT = "contract"
    CONSULTANT = "consultant"
    VISITING = "visiting"
    INTERN = "intern"


class PayComponentKind(StrEnum):
    ALLOWANCE = "allowance"
    DEDUCTION = "deduction"


WEEKDAY_KEYS: tuple[str, ...] = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def enum_values(enum_cls: type[StrEnum]) -> tuple[str, ...]:
    """Return tuple of string values for an enum."""
    return tuple(member.value for member in enum_cls)


def enum_check(
    column_name: str,
    enum_cls: type[StrEnum],
    *,
    name: str | None = None,
    nullable: bool = False,
) -> CheckConstraint:
    """Construct a portable SQL CHECK constraint from a StrEnum."""
    quoted = ", ".join(f"'{item}'" for item in enum_values(enum_cls))
    expr = f"{column_name} IN ({quoted})"
    if nullable:
        expr = f"({column_name} IS NULL OR {expr})"
    return CheckConstraint(expr, name=name or f"{column_name}_enum")


class RefundRequestStatus(StrEnum):
    REQUESTED = "requested"
    APPROVED = "approved"
    REJECTED = "rejected"
    PROCESSED = "processed"
