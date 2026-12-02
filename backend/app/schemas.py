import re
import unicodedata
from datetime import date, date as DateType, time
from typing import Literal, Annotated
from pydantic import AfterValidator, BeforeValidator, ConfigDict, Field, field_validator, model_validator
from pydantic.main import BaseModel

from .core.timezones import now_tz
from .reference_data import (
    get_canonical_values,
    normalize_care_setting,
    normalize_payment_method,
    normalize_referral_source,
)

Text = Annotated[str, Field(min_length=1, max_length=5000)]
Short = Annotated[str, Field(min_length=1, max_length=200)]
Money = Annotated[int, Field(strict=True, ge=0, le=1_000_000_000)]
RoleType = Annotated[str, Field(min_length=2, max_length=50)]

# --- Reference-registry backed field rules ----------------------------------
REFERRAL_SOURCES = get_canonical_values('referral_sources')
ReferralSource = Annotated[str, BeforeValidator(lambda v: normalize_referral_source(v, allow_blank=False))]
OptionalReferralSource = Annotated[str | None, BeforeValidator(lambda v: normalize_referral_source(v, allow_blank=True))]
CareSetting = Annotated[str, BeforeValidator(lambda v: normalize_care_setting(v, default='OPD', allow_blank=True))]
OptionalCareSetting = Annotated[str | None, BeforeValidator(lambda v: normalize_care_setting(v, default=None, allow_blank=True))]
PaymentMethod = Annotated[str, BeforeValidator(lambda v: normalize_payment_method(v, allow_blank=False))]
PatientPaymentMode = Annotated[
    str,
    BeforeValidator(lambda v: 'Pay Later' if str(v or '').strip().lower() == 'pay later' else normalize_payment_method(v, default='Cash', allow_blank=True)),
]
def _rule(regex: str, message: str, allow_blank: bool):
    pattern = re.compile(regex)
    def check(v: str) -> str:
        if allow_blank and v == '':
            return v
        if not pattern.fullmatch(v):
            raise ValueError(message)
        return v
    return AfterValidator(check)

MOBILE_MSG = 'Enter a valid 10-digit mobile number starting with 6, 7, 8 or 9.'
Mobile = Annotated[str, _rule(r'[6-9]\d{9}', MOBILE_MSG, False)]
OptionalMobile = Annotated[str, _rule(r'[6-9]\d{9}', MOBILE_MSG, True)]
Pincode = Annotated[str, _rule(r'[1-9]\d{5}', 'Enter a valid 6-digit PIN code.', True)]
Email = Annotated[str, Field(max_length=200), _rule(r'[^@\s]+@[^@\s]+\.[^@\s]+', 'Enter a valid email address.', True)]

def clean_person_name(v):
    """Letters in any script (with their vowel signs), spaces and . ' - only; at least two letters."""
    if v is None:
        return v
    v = ' '.join(str(v).split())
    # Unicode category L = letter, M = combining mark (e.g. Telugu/Hindi vowel signs).
    kind = [unicodedata.category(ch)[0] for ch in v]
    if kind.count('L') < 2 or not all(k in 'LM' or ch in " .'-" for k, ch in zip(kind, v)):
        raise ValueError("Enter a valid name (letters, spaces, . ' - only).")
    return v

def blank_to_none(v):
    return None if v == '' else v

def blank_to_routine(v):
    return 'Routine' if not v else v

def blank_to_none_aid(v):
    return 'None' if not v else v

def blank_to_self_pay(v):
    return 'Self-pay' if not v else v

def blank_to_pay_at_billing(v):
    return 'Pay at billing' if not v else v

def age_from_dob(dob: date) -> int:
    today_ = date.today()
    if dob > today_:
        raise ValueError('Date of birth cannot be in the future.')
    age = today_.year - dob.year - ((today_.month, today_.day) < (dob.month, dob.day))
    if age > 120:
        raise ValueError('Date of birth gives an age over 120.')
    return age

class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

class PatientInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    name: Short
    age: int = Field(default=0, ge=0, le=120)
    aadhaar_number: str = Field(default='', max_length=25)
    phone: Mobile
    sex: Literal['Female', 'Male', 'Other', 'Prefer not to say']
    concern: Text
    guardian: str = Field(default='', max_length=300)
    consent: bool = False             # legacy registration acknowledgement; never defaulted to True
    treatment_consent: bool = False   # no longer captured at registration (recorded at initial assessment)
    privacy_consent: bool = False     # privacy notice acknowledged by patient/guardian
    signature_image: str = ''
    photo: str = ''
    confirm_duplicate: bool = False
    status: Literal['Enquiry', 'Active', 'Discharged'] = 'Active'
    is_enquiry: bool = False
    emergency_contact: str = Field(default='', max_length=200)
    emergency_phone: str = Field(default='', max_length=20)
    use_caregiver_as_emergency: bool = False
    insurance: str = Field(default='', max_length=200)
    dob: date | None = None
    blood_group: str = Field(default='', max_length=20)
    occupation: str = Field(default='', max_length=100)
    id_proof_type: str = Field(default='', max_length=50)
    id_proof_number: str = Field(default='', max_length=100)
    alternate_phone: OptionalMobile = ''
    email: Email = ''
    address: str = Field(default='', max_length=500)
    city: str = Field(default='', max_length=100)
    pincode: Pincode = ''
    relationship: str = Field(default='', max_length=100)
    caregiver_phone: OptionalMobile = ''
    referral_source: ReferralSource
    referring_doctor: str = Field(default='', max_length=200)
    referral_center: str = Field(default='', max_length=200)
    referral_date: date | None = None
    care_setting: CareSetting = 'OPD'
    priority: Literal['Routine', 'Urgent'] = 'Routine'
    reminders_opt_in: bool = False
    preferred_language: str = Field(default='', max_length=50)
    contact_method: str = Field(default='', max_length=50)
    secondary_guardian: str = Field(default='', max_length=300)
    # Medical screening (optional)
    known_conditions: list[str] = Field(default_factory=list)
    allergies: str = Field(default='', max_length=1000)
    current_medications: str = Field(default='', max_length=1000)
    past_surgeries: str = Field(default='', max_length=1000)
    mobility_aid: Literal['None', 'Stick', 'Walker', 'Wheelchair'] = 'None'
    safety_recent_fall: bool = False
    safety_numbness_weakness: bool = False
    safety_weight_loss: bool = False
    safety_fever: bool = False
    safety_pregnant: bool = False
    pain_score: int = Field(default=0, ge=0, le=10)
    # Baseline Intake Vitals (Clinical Triage)
    bp: str = Field(default='', max_length=50)
    pulse: str = Field(default='', max_length=20)
    spo2: str = Field(default='', max_length=20)
    temperature: str = Field(default='', max_length=20)
    respiratory_rate: str = Field(default='', max_length=20)
    height: str = Field(default='', max_length=20)
    weight: str = Field(default='', max_length=20)
    bmi: str = Field(default='', max_length=50)
    vitals: dict = Field(default_factory=dict)
    # Payer
    payer_type: Literal['Self-pay', 'Insurance', 'Corporate', 'Government scheme'] = 'Self-pay'
    insurance_provider: str = Field(default='', max_length=100)
    insurance_policy_number: str = Field(default='', max_length=100)
    insurance_validity: str = Field(default='', max_length=50)
    insurance_tpa: str = Field(default='', max_length=100)
    corporate_company: str = Field(default='', max_length=100)
    corporate_employee_id: str = Field(default='', max_length=100)
    registration_fee: float = 0.0
    payment_option: Literal['Pay at billing', 'Paid now'] = 'Paid now'
    payment_mode: PatientPaymentMode = 'Cash'
    payment_reference: str = Field(default='', max_length=100)
    # Preferred appointment
    preferred_date: date | None = None
    preferred_time: Literal['Morning', 'Afternoon', 'Evening', ''] = ''
    preferred_therapist: str = Field(default='', max_length=100)
    assigned_therapist: str = Field(default='', max_length=100)
    primary_therapist: str = Field(default='', max_length=100)
    # Optional initial-assessment booking at registration:
    book_assessment: bool = False
    assessment_date: date | None = None
    assessment_time: str = Field(default='', max_length=10)
    assessment_therapist: str = Field(default='', max_length=100)
    assessment_room: str = Field(default='', max_length=100)
    # Accepted only so older cached pages don't fail; ignored. WhatsApp permission is recorded in the
    # patient profile (Communication preferences) or the WhatsApp dialog, never at registration.
    whatsapp_opt_in: bool = False
    documents: list[dict] = Field(default_factory=list)
    consents: list[dict] = Field(default_factory=list)

    _name = field_validator('name', mode='after')(clean_person_name)
    _blank_dates = field_validator('dob', 'referral_date', 'preferred_date', 'assessment_date', mode='before')(blank_to_none)
    _priority = field_validator('priority', mode='before')(blank_to_routine)
    _aid = field_validator('mobility_aid', mode='before')(blank_to_none_aid)
    _payer = field_validator('payer_type', mode='before')(blank_to_self_pay)
    _pay_opt = field_validator('payment_option', mode='before')(blank_to_pay_at_billing)

    @model_validator(mode='after')
    def consistent(self):
        if self.dob:
            if self.dob > date.today():
                raise ValueError('Date of birth cannot be in the future.')
            self.age = age_from_dob(self.dob)
        if self.age is not None and self.age < 18:
            if not (self.guardian or '').strip():
                raise ValueError('Caregiver name is required for patients under 18.')
            if not (self.relationship or '').strip():
                raise ValueError('Caregiver relationship is required for patients under 18.')
            if not (self.caregiver_phone or '').strip():
                raise ValueError('Caregiver contact number is required for patients under 18.')
        if self.use_caregiver_as_emergency and self.guardian:
            self.emergency_contact = self.guardian
            if self.caregiver_phone:
                self.emergency_phone = self.caregiver_phone
        if self.referral_date and self.referral_date > date.today():
            raise ValueError('Referral date cannot be in the future.')
        if self.referral_source in ('Self / Walk-in', 'Walk-in'):
            self.referring_doctor = self.referral_center = ''
            self.referral_date = None
        return self

class PatientRef(Input):
    patient: Short

class PatientUpdateInput(PatientRef):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    name: Short | None = None
    age: int | None = Field(default=None, ge=0, le=120)
    aadhaar_number: str | None = Field(default=None, max_length=25)
    phone: Mobile | None = None
    sex: Literal['Female', 'Male', 'Other', 'Prefer not to say'] | None = None
    concern: str | None = Field(default=None, max_length=5000)
    guardian: str | None = Field(default=None, max_length=300)
    dob: date | None = None
    alternate_phone: OptionalMobile | None = None
    email: Email | None = None
    address: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, max_length=100)
    pincode: Pincode | None = None
    relationship: str | None = Field(default=None, max_length=100)
    caregiver_phone: OptionalMobile | None = None
    secondary_guardian: str | None = Field(default=None, max_length=300)
    referral_source: OptionalReferralSource = None
    referring_doctor: str | None = Field(default=None, max_length=200)
    referral_center: str | None = Field(default=None, max_length=200)
    referral_date: date | None = None
    care_setting: OptionalCareSetting = None
    reminders_opt_in: bool | None = None
    preferred_language: str | None = Field(default=None, max_length=50)
    contact_method: str | None = Field(default=None, max_length=50)
    blood_group: str | None = Field(default=None, max_length=20)
    occupation: str | None = Field(default=None, max_length=100)
    registration_fee: float | None = None
    payment_mode: str | None = None
    payment_option: str | None = None
    payment_reference: str | None = None
    id_proof_type: str | None = Field(default=None, max_length=50)
    id_proof_number: str | None = Field(default=None, max_length=100)
    allergies: str | None = Field(default=None, max_length=1000)
    known_conditions: list[str] | None = None
    current_medications: str | None = Field(default=None, max_length=1000)
    past_surgeries: str | None = Field(default=None, max_length=1000)
    # Baseline Intake Vitals
    bp: str | None = Field(default=None, max_length=50)
    pulse: str | None = Field(default=None, max_length=20)
    spo2: str | None = Field(default=None, max_length=20)
    temperature: str | None = Field(default=None, max_length=20)
    respiratory_rate: str | None = Field(default=None, max_length=20)
    height: str | None = Field(default=None, max_length=20)
    weight: str | None = Field(default=None, max_length=20)
    bmi: str | None = Field(default=None, max_length=50)
    vitals: dict | None = None
    documents: list[dict] | None = None
    consents: list[dict] | None = None

    _name = field_validator('name', mode='after')(clean_person_name)
    _blank_dates = field_validator('dob', 'referral_date', mode='before')(blank_to_none)

    @model_validator(mode='after')
    def consistent(self):
        if self.dob:
            self.age = age_from_dob(self.dob)
        if self.referral_date and self.referral_date > date.today():
            raise ValueError('Referral date cannot be in the future.')
        return self

class AssessmentInput(PatientRef):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    # Treatment consent (captured at the initial assessment, before sign-off)
    treatment_consent_given: bool = False
    treatment_consent_by: Literal['', 'Patient', 'Parent / guardian', 'Legal representative'] = ''
    treatment_consent_person: str = Field(default='', max_length=200)
    assessment_id: str | None = Field(default=None, max_length=50)
    assessment_date: str | None = Field(default=None, max_length=50)
    assessment_type: str | None = Field(default='Initial', max_length=50)
    template: str | None = Field(default='Musculoskeletal', max_length=100)
    status: Literal['Waiting', 'Draft', 'Pending review', 'Awaiting review', 'Signed', 'Returned'] = 'Draft'
    # History Tab
    history: str = Field(default='', max_length=5000)
    concern: str = Field(default='', max_length=5000)
    onset_duration: str = Field(default='', max_length=500)
    past_history: str = Field(default='', max_length=5000)
    medicines: str = Field(default='', max_length=5000)
    allergies: str = Field(default='', max_length=5000)
    # Pain and Function Tab
    pain: float | None = Field(default=None, ge=0, le=10)
    pain_now: float | None = Field(default=None, ge=0, le=10)
    pain_worst: float | None = Field(default=None, ge=0, le=10)
    pain_site: str = Field(default='', max_length=500)
    pain_locations: list[str] | str = Field(default_factory=list)
    aggravating_factors: str = Field(default='', max_length=2000)
    relieving_factors: str = Field(default='', max_length=2000)
    functional_score: float | int | None = Field(default=None, ge=0, le=100)
    functional_scale: str = Field(default='LEFS', max_length=50)
    activity_limitations: str = Field(default='', max_length=5000)
    # Examination Tab
    bp: str = Field(default='', max_length=50)
    pulse: str = Field(default='', max_length=50)
    spo2: str = Field(default='', max_length=50)
    temperature: str = Field(default='', max_length=50)
    weight: str = Field(default='', max_length=50)
    height: str = Field(default='', max_length=50)
    bmi: str = Field(default='', max_length=50)
    respiratory_rate: str = Field(default='', max_length=50)
    vitals: dict = Field(default_factory=dict)
    rom_table: list[dict] = Field(default_factory=list)
    strength: str = Field(default='', max_length=2000)
    strength_grades: dict | str = Field(default_factory=dict)
    posture_gait: list[str] | str = Field(default_factory=list)
    special_tests: list[dict] = Field(default_factory=list)
    # Diagnosis and Plan Tab
    diagnosis: str = Field(default='', max_length=2000)
    provisional_diagnosis: str = Field(default='', max_length=2000)
    icd_code: str = Field(default='', max_length=50)
    icd_name: str = Field(default='', max_length=500)
    red_flags: list[str] = Field(default_factory=list)
    care_setting: CareSetting = 'OPD'
    recommended_care_setting: CareSetting = 'OPD'
    recommended_sessions: int = Field(default=12, ge=1, le=100)
    sessions_per_week: int = Field(default=3, ge=1, le=7)
    attachments: list[dict] = Field(default_factory=list)
    # Doctor review & finalization
    doctor_action: str | None = Field(default=None, max_length=50)
    review_comments: str = Field(default='', max_length=5000)
    signed_by: str | None = Field(default=None, max_length=100)
    signed_at: str | None = Field(default=None, max_length=100)
    amendment: str = Field(default='', max_length=5000)

    @field_validator('pain', 'pain_now', 'pain_worst', mode='before')
    @classmethod
    def blank_pain(cls, v): return None if v == '' else v

class PlanInput(PatientRef):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    plan_id: str | None = Field(default=None, max_length=50)
    assessment_id: str | None = None
    care_setting: CareSetting = 'OPD'
    care_pathway: str = Field(default='Outpatient', max_length=50)
    treatment_disciplines: list[dict] = Field(default_factory=list)
    inpatient_details: dict = Field(default_factory=dict)
    home_visit_details: dict = Field(default_factory=dict)
    diagnosis: str = Field(default='', max_length=2000)
    goal: str = Field(default='', max_length=5000)
    short_term_goals: str = Field(default='', max_length=5000)
    long_term_goals: str = Field(default='', max_length=5000)
    baseline: str = Field(default='', max_length=5000)
    target: str = Field(default='', max_length=5000)
    measurable_targets: str = Field(default='', max_length=5000)
    target_date: date | None = None
    start_date: date | None = None
    frequency: str = Field(default='3 sessions/week', max_length=100)
    review: date | None = None
    home: str = Field(default='', max_length=5000)
    therapies: list[str] | str = Field(default_factory=list)
    sessions_per_week: int = Field(default=3, ge=1, le=7)
    total_sessions: int = Field(default=12, ge=1, le=100)
    session_duration: int = Field(default=45, ge=15, le=180)
    fee_per_session: int = Field(default=80000, ge=0)
    discount: int = Field(default=0, ge=0, le=100)
    package_discount: int = Field(default=0, ge=0, le=100)
    insurance_cover: int = Field(default=0, ge=0)
    patient_payable: int = Field(default=0, ge=0)
    estimated_total: int = Field(default=960000, ge=0)
    cost_items: list[dict] = Field(default_factory=list)
    approving_doctor: str = Field(default='', max_length=100)
    patient_consent: bool = True
    version_number: int = 1
    status: Literal['Draft', 'Active', 'Completed'] = 'Active'
    approve_and_book: bool = False
    versions: list[dict] = Field(default_factory=list)

    _blank_dates = field_validator('review', 'target_date', 'start_date', mode='before')(blank_to_none) 

class SchedulePlanSessionsInput(BaseModel):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    plan: str = Field(min_length=1, max_length=100)
    start_date: str | None = None
    time: str = Field(default='10:00', max_length=10)
    therapist: str | None = None
    room: str | None = None
    duration: int = Field(default=45, ge=15, le=180)
    sessions_per_week: int = Field(default=3, ge=1, le=7) 

class AdmitInput(PatientRef):
    model_config = ConfigDict(extra='ignore')
    bed: Short
    start: DateType | None = None
    date: DateType | None = None
    rate: Money = 250000
    admitting_doctor: Short | None = None
    reason: str = ''
    care_plan: str | None = None
    time: str = '10:00'
    expected_stay: int = 7
    deposit: int = 500000
    insurance_preauth: str = ''

    @field_validator('start', 'date', mode='before')
    @classmethod
    def _parse_admit_date(cls, v):
        if v is None:
            return None
        if isinstance(v, str):
            s = v.strip()
            return DateType.fromisoformat(s) if s else None
        return v

    @model_validator(mode='after')
    def _default_admit_start(self):
        resolved = self.start or self.date or now_tz().date()
        self.start = resolved
        if self.date is None:
            self.date = resolved
        return self

class BookInput(PatientRef):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    plan: Short | None = None
    date: date
    time: time
    duration: int = Field(default=45, ge=15, le=120)
    therapist: Short
    room: str = 'Therapy 1'
    care_setting: CareSetting = 'OPD'
    purpose: str = 'Therapy session'
    appointment_type: str = ''

class StatusInput(PatientRef):
    appointment: Short
    status: Literal['Booked', 'Arrived', 'In session', 'Completed', 'Cancelled', 'No-show']

class CompleteInput(PatientRef):
    model_config = ConfigDict(extra='ignore')
    appointment: Short
    subjective: Text = 'Patient attended session as scheduled'
    objective: Text = 'Treatment executed per protocol'
    treatment: Text = 'Physical therapy modalities administered'
    response: Text = 'Tolerated session well'
    next: Text = 'Continue care plan cadence'
    home: str = Field(default='', max_length=5000)
    fee: Money = 75000
    pain_before: float | None = 4
    pain_after: float | None = 2
    exercises: str = ''
    equipment_used: str = ''
    handover_note: str = ''
    consumable_used: str | None = None
    consumable_qty: int = 1
    timer_seconds: int = 0
    therapies_done: str = ''
    exercises_done: str = ''
    next_plan: str = ''
    send_home_exercises: bool = False
    bill_immediately: bool = True
    progress_note: str = ''

class ReviewInput(PatientRef):
    model_config = ConfigDict(extra='ignore')
    plan: Short
    measure: Text = 'Multi-dimensional clinical milestone review'
    value: Text = 'Progressing towards functional targets'
    observation: Text = 'Good tolerance to therapy program'
    goalStatus: Literal['Active', 'Achieved', 'Met', 'Partial', 'Not met'] = 'Active'
    nextReview: date | None = None
    pain_score: float | None = None
    rom: str = ''
    strength: str = ''
    functional_score: str = ''
    decision: Literal['Continue', 'Change plan', 'Ready for discharge'] = 'Continue'
    revised_sessions: int | None = None
    notes: str = ''
    goals_status: dict | None = None 


# --- Progress & Outcomes: configurable episode measures ------------------------
ObservationStatus = Literal['Recorded', 'Not recorded', 'Not applicable', 'Unable to assess', 'Declined']
GoalStatus = Literal['Active', 'Partial', 'Met', 'Not met']

class MeasureTrackInput(PatientRef):
    plan: Short
    measure_id: Short
    body_region: str = Field(default='', max_length=50)
    side: str = Field(default='', max_length=20)
    movement: str = Field(default='', max_length=100)
    method: str = Field(default='', max_length=100)
    is_primary: bool = False
    target_value: float | None = None
    target_note: str = Field(default='', max_length=500)
    # Explicit clinician choice of a signed assessment whose recorded value becomes the baseline.
    baseline_assessment: str | None = Field(default=None, max_length=36)

class MeasureUpdateInput(PatientRef):
    tracked_measure: Short
    is_primary: bool | None = None
    target_value: float | None = None
    clear_target: bool = False
    target_note: str | None = Field(default=None, max_length=500)
    baseline_observation: str | None = Field(default=None, max_length=36)

class MeasureRetireInput(PatientRef):
    tracked_measure: Short
    reason: Text

class MeasureReorderInput(PatientRef):
    plan: Short
    order: list[Short] = Field(min_length=1, max_length=100)

class MeasureSuggestionDismissInput(PatientRef):
    plan: Short
    measure_id: Short

class ObservationInput(Input):
    tracked_measure: Short
    status: ObservationStatus = 'Recorded'
    value: float | None = None
    reason: str = Field(default='', max_length=500)
    notes: str = Field(default='', max_length=2000)

class GoalReviewInput(Input):
    goal: str = Field(min_length=1, max_length=500)
    status: GoalStatus
    note: str = Field(default='', max_length=1000)

class OutcomeReviewInput(PatientRef):
    plan: Short
    review_date: date = Field(default_factory=date.today)
    review_status: Literal['Draft', 'Signed'] = 'Draft'
    observations: list[ObservationInput] = Field(default_factory=list, max_length=100)
    goal_reviews: list[GoalReviewInput] = Field(default_factory=list, max_length=50)
    notes: str = Field(default='', max_length=5000)
    decision: Literal['Continue', 'Change plan', 'Ready for discharge'] = 'Continue'
    next_review: date | None = None
    attest: bool = False

    _blank_review_date = field_validator('review_date', mode='before')(lambda v: date.today() if not v else v)
    _blank_dates = field_validator('next_review', mode='before')(blank_to_none)

class OutcomeReviewUpdateInput(OutcomeReviewInput):
    review: Short
    amendment_reason: str = Field(default='', max_length=1000)


# --- WhatsApp confirmations --------------------------------------------------------------------
class MessagingPermissionInput(PatientRef):
    recipient_type: Literal['patient', 'caregiver'] = 'patient'
    status: Literal['granted', 'declined', 'revoked']
    source: Literal['Verbal consent at reception', 'Written consent form', 'Patient request by phone', 'Patient profile update']
    note: str = Field(default='', max_length=500)

class NotificationSendInput(PatientRef):
    recipient_type: Literal['patient', 'caregiver'] = 'patient'
    # Fingerprint of the preview the staff member reviewed; a changed message must be reviewed again.
    preview_fingerprint: str = Field(default='', max_length=64)

class NotificationManualInput(PatientRef):
    # Records that staff opened WhatsApp with the reviewed message. It is never a delivery record.
    recipient_type: Literal['patient', 'caregiver'] = 'patient'
    preview_fingerprint: str = Field(default='', max_length=64)

class NotificationRetryInput(PatientRef):
    notification: Short
    confirm_possible_duplicate: bool = False

class PayInput(PatientRef):
    amount: Annotated[int, Field(strict=True, gt=0, le=1_000_000_000)]
    method: PaymentMethod
    reference: str = Field(default='', max_length=200)

class DischargeInput(PatientRef):
    model_config = ConfigDict(extra='ignore')
    admission: Short | None = None
    end: DateType | None = None
    discharge_date: DateType | None = None
    reason: str = 'Goals met'
    summary: str = Field(default='', max_length=5000)
    followup: str = Field(default='', max_length=5000)
    final_diagnosis: str = ''
    condition_at_discharge: str = ''
    treatment_outcome: str = ''
    recommendations: str = ''
    home_exercise_plan: str = ''
    precautions: str = ''
    medicines: str = ''
    red_flags: str = ''
    followup_plan: str = ''
    approved_by: str = ''
    admin_override: bool = False
    override_reason: str = ''
    schedule_2wk_followup: bool = True
    schedule_6wk_followup: bool = True
    reminder_channels: str = 'WhatsApp, SMS'

    _blank_dates = field_validator('end', 'discharge_date', mode='before')(blank_to_none)


class TransferBedInput(Input):
    model_config = ConfigDict(extra='ignore')
    admission: Short
    new_bed: Short
    patient: Short | None = None
    reason: str = ''

class FollowupActionInput(PatientRef):
    model_config = ConfigDict(extra='ignore')
    appointment: Short
    action_type: Literal['remind', 'reschedule', 'complete'] = 'remind'
    new_date: date | None = None
    new_time: time | None = None
    notes: str = ''

class BedReadyInput(Input):
    bed: Short

class RoomBedConfigureInput(Input):
    model_config = ConfigDict(extra='ignore')
    room: Short
    target_capacity: int = Field(default=1, ge=1, le=50)
    prefix: Short | None = None

class BedAddInput(Input):
    model_config = ConfigDict(extra='ignore')
    room: Short
    bed_id: Short

class BedDeleteInput(Input):
    model_config = ConfigDict(extra='ignore')
    bed_id: Short


class ExerciseInput(Input):
    model_config = ConfigDict(extra='ignore')
    id: Short | None = None
    name: Short
    body_area: Short
    instructions: str = Field(default='', max_length=2000)
    media_url: str = Field(default='', max_length=500)
    default_sets: int = 3
    default_reps: str = Field(default='10-12', max_length=50)

class TherapyTemplateSaveInput(Input):
    model_config = ConfigDict(extra='ignore')
    name: Short
    description: str = Field(default='', max_length=1000)
    treatments: list = Field(default_factory=list)
    exercises: list = Field(default_factory=list)
    equipment: list = Field(default_factory=list)

class SettingsInput(Input):
    name: Short
    address: str = Field(max_length=1000)
    phone: str = Field(max_length=100)
    bedPolicyConfirmed: bool = False

class CloseInput(Input):
    date: date
    counted: Money
    notes: str = Field(default='', max_length=2000)

class UserInput(Input):
    username: str = Field(pattern=r'^[a-z0-9_.-]{3,80}$')
    name: Short
    role: RoleType
    password: str = Field(min_length=6, max_length=128)
    must_change_password: bool = False
    active: bool = True

class UserDeleteInput(Input):
    user_id: Short

class RoleDeleteInput(Input):
    role_id: Short

class UserUpdateInput(Input):
    user_id: Short
    name: Short | None = None
    role: RoleType | None = None
    active: bool | None = None
    password: str | None = Field(default=None, min_length=6, max_length=128)

class RoleCreateInput(Input):
    id: str = Field(pattern=r'^[a-z0-9_]{2,50}$')
    name: Short
    description: str = Field(default='', max_length=500)
    patient_scope: Literal['all', 'assigned', 'ward'] = 'assigned'
    permissions: dict[str, dict[str, bool]]

class RoleUpdateInput(Input):
    role_id: str = Field(pattern=r'^[a-z0-9_]{2,50}$')
    name: Short | None = None
    description: str | None = Field(default=None, max_length=500)
    patient_scope: Literal['all', 'assigned', 'ward'] | None = None
    permissions: dict[str, dict[str, bool]] | None = None

class UserResetPasswordInput(Input):
    user_id: Short
    new_password: str = Field(min_length=6, max_length=128)
    must_change_password: bool = True

class RevokeSessionsInput(Input):
    user_id: Short

class ChangePasswordInput(Input):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=6, max_length=128)

class FirstLoginPasswordInput(Input):
    new_password: str = Field(min_length=6, max_length=128)

class AssignPatientInput(Input):
    patient: Short
    staff: Short
    role: Literal['therapist', 'clinical_lead'] = 'therapist'
    start_date: date
    end_date: date | None = None
    # Also hand the patient's upcoming appointments to the newly assigned therapist (clash-checked).
    reassign_upcoming: bool = False

class UnassignPatientInput(Input):
    assignment_id: Short
    end_date: date | None = None

class AssignWardInput(Input):
    staff: Short
    ward: Short
    start_date: date
    end_date: date | None = None

class UnassignWardInput(Input):
    assignment_id: Short
    end_date: date | None = None

class NursingObservationInput(PatientRef):
    blood_pressure: str = Field(default='', max_length=50)
    pulse: int | None = Field(default=None, ge=20, le=300)
    temperature: float | None = Field(default=None, ge=90.0, le=115.0)
    resp_rate: int | None = Field(default=None, ge=5, le=80)
    spo2: int | None = Field(default=None, ge=50, le=100)
    pain_score: float | None = Field(default=None, ge=0, le=10)
    notes: Text
    precautions: str = Field(default='', max_length=2000)

class NursingTaskCreateInput(PatientRef):
    ward: Short
    description: Text
    due_date: date
    shift: Literal['Morning', 'Afternoon', 'Evening', 'Night'] = 'Morning'
    assigned_to: Short | None = None

class NursingTaskCompleteInput(Input):
    task_id: Short
    status: Literal['Completed', 'Cancelled'] = 'Completed'
    notes: str = Field(default='', max_length=2000)

class ShiftHandoverCreateInput(Input):
    ward: Short
    shift: Literal['Morning', 'Afternoon', 'Evening', 'Night']
    date: date
    summary: Text
    patient_highlights: dict = Field(default_factory=dict)

class ShiftHandoverAckInput(Input):
    handover_id: Short

class LoginInput(Input):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=128)

class SignNoteInput(PatientRef):
    note: Short
    attest: bool = True

class AmendNoteInput(SignNoteInput):
    reason: Text
    correction: str = Field(default='', max_length=5000)

class ReopenDayInput(Input):
    close: Short
    reason: Text


class EnquiryConvertInput(PatientRef):
    pass

class HomeVisitInput(PatientRef):
    care_plan_id: str | None = None
    therapist: str | None = None
    date: date
    address: Short
    travel_time: str = '30 mins'
    notes: str | None = None
    exercises_taught: str | None = None
    visit_fee: Money = 150000
    travel_charge: Money = 30000

class HomeVisitCompleteInput(PatientRef):
    visit_id: Short
    checkin_time: str | None = None
    checkout_time: str | None = None
    notes: str | None = None
    exercises_taught: str | None = None
    status: Literal['Completed', 'Cancelled'] = 'Completed'

class ClinicalDischargeInput(PatientRef):
    care_plan_id: str | None = None
    date: date
    reason: str = 'Goals Achieved'
    final_diagnosis: str = ''
    outcome_summary: str = ''
    home_exercise_plan: str = ''
    precautions: str = ''
    followup_2w: date | None = None
    followup_6w: date | None = None
    admin_override: bool = False

class InvoiceCreateInput(PatientRef):
    care_plan_id: str | None = None
    line_items: list[dict] = Field(default_factory=list)
    discount: int = 0
    tax: int = 0
    total: int = 0
    insurance_claim_no: str | None = None
    insurance_status: str | None = None

class InvoicePayInput(PatientRef):
    invoice_id: Short
    amount: Money
    method: PaymentMethod
    reference: str = ''

class InventoryItemInput(Input):
    name: Short
    category: Literal['Equipment', 'Consumable']
    serial_number: str | None = None
    quantity: int = 0
    reorder_level: int = 5
    unit_cost: Money = 0
    supplier: str | None = None
    last_service: str | None = None
    next_service_due: str | None = None

class InventoryUsageInput(Input):
    item_id: Short
    session_id: str | None = None
    patient_id: str | None = None
    quantity: int = 1
    notes: str | None = None

class EnquiryStageInput(PatientRef):
    stage: Literal['New', 'Contacted', 'Assessment booked', 'Registered', 'Lost']
    lost_reason: str = ''


# --- HRMS Schemas -----------------------------------------------------------

class HrmsEmployeeCreateInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    name: Short
    email: Email = ''
    phone: str = Field(default='', max_length=30)
    department: Short
    designation: Short
    employment_type: Literal['Full-time', 'Part-time', 'Contract', 'Visiting Consultant'] = 'Full-time'
    join_date: date
    status: Literal['Active', 'On Leave', 'Inactive'] = 'Active'
    weekly_off: str = Field(default='Sunday', max_length=50)
    user_id: str | None = None
    basic_salary: Money = 0
    allowances: Money = 0
    default_deductions: Money = 0
    salary_components: dict = Field(default_factory=dict)
    address: str = Field(default='', max_length=500)
    emergency_contact: str = Field(default='', max_length=200)
    qualifications: str = Field(default='', max_length=500)

    _name = field_validator('name', mode='after')(clean_person_name)


class HrmsEmployeeUpdateInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    employee_id: Short
    name: Short | None = None
    email: Email | None = None
    phone: str | None = Field(default=None, max_length=30)
    department: Short | None = None
    designation: Short | None = None
    employment_type: Literal['Full-time', 'Part-time', 'Contract', 'Visiting Consultant'] | None = None
    join_date: date | None = None
    status: Literal['Active', 'On Leave', 'Inactive'] | None = None
    weekly_off: str | None = Field(default=None, max_length=50)
    user_id: str | None = None
    basic_salary: Money | None = None
    allowances: Money | None = None
    default_deductions: Money | None = None
    salary_components: dict | None = None
    address: str | None = Field(default=None, max_length=500)
    emergency_contact: str | None = Field(default=None, max_length=200)
    qualifications: str | None = Field(default=None, max_length=500)

    _name = field_validator('name', mode='after')(clean_person_name)


class HrmsEmployeeStatusInput(Input):
    employee_id: Short
    status: Literal['Active', 'On Leave', 'Inactive']


class HrmsEmployeeDocumentInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    employee_id: Short
    doc_name: Short
    doc_type: str = Field(default='ID / Credential', max_length=80)
    file_size: str = Field(default='', max_length=50)
    content: str = Field(default='', max_length=2_000_000)
    notes: str = Field(default='', max_length=500)
    remove_doc_id: str | None = None


class HrmsAttendanceMarkInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    employee_id: Short
    date: DateType
    status: Literal['Present', 'Absent', 'Late', 'On Leave', 'Half Day']
    in_time: str = Field(default='', max_length=10)
    out_time: str = Field(default='', max_length=10)
    notes: str = Field(default='', max_length=500)


class HrmsAttendanceCheckInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    employee_id: Short
    date: DateType | None = None
    time_str: str = Field(default='', max_length=10)
    notes: str = Field(default='', max_length=500)


class HrmsLeaveRequestInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    employee_id: Short
    leave_type: Literal['Casual Leave', 'Sick Leave', 'Earned Leave', 'Comp Off', 'Loss of Pay'] = 'Casual Leave'
    start_date: DateType
    end_date: DateType
    reason: Text

    @model_validator(mode='after')
    def check_dates(self):
        if self.end_date < self.start_date:
            raise ValueError('End date cannot be earlier than start date.')
        if (self.end_date - self.start_date).days > 90:
            raise ValueError('Leave request cannot exceed 90 days.')
        return self


class HrmsLeaveReviewInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    leave_id: Short
    status: Literal['Approved', 'Rejected', 'Cancelled']
    review_note: str = Field(default='', max_length=500)


class HrmsShiftCreateInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    employee_id: Short
    date: DateType
    end_date: DateType | None = None
    shift_code: Literal['A', 'B', 'C', 'Off', 'Custom'] = 'A'
    shift_label: str = Field(default='', max_length=80)
    start_time: str = Field(default='09:00', max_length=10)
    end_time: str = Field(default='17:00', max_length=10)
    duty_area: str = Field(default='', max_length=100)
    status: Literal['Scheduled', 'On Leave', 'Off', 'Completed', 'Cancelled'] = 'Scheduled'
    notes: str = Field(default='', max_length=500)

    _blank_end = field_validator('end_date', mode='before')(blank_to_none)


class HrmsShiftUpdateInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    shift_id: Short
    shift_code: Literal['A', 'B', 'C', 'Off', 'Custom'] | None = None
    shift_label: str | None = Field(default=None, max_length=80)
    start_time: str | None = Field(default=None, max_length=10)
    end_time: str | None = Field(default=None, max_length=10)
    duty_area: str | None = Field(default=None, max_length=100)
    status: Literal['Scheduled', 'On Leave', 'Off', 'Completed', 'Cancelled'] | None = None
    notes: str | None = Field(default=None, max_length=500)


class HrmsShiftDeleteInput(Input):
    shift_id: Short


class HrmsPayrollGenerateInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    month: str = Field(pattern=r'^\d{4}-\d{2}$')
    employee_id: str | None = None
    working_days: int = Field(default=26, ge=1, le=31)


class HrmsPayrollUpdateInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    payroll_id: Short
    basic_salary: Money | None = None
    allowances: Money | None = None
    deductions: Money | None = None
    attendance_deduction: Money | None = None
    components: dict | None = None
    status: Literal['Pending', 'Processed', 'On Hold'] | None = None
    notes: str | None = Field(default=None, max_length=500)


class HrmsPayrollProcessInput(Input):
    payroll_id: Short | None = None
    month: str | None = None
    status: Literal['Processed', 'Pending', 'On Hold'] = 'Processed'


class HrmsPerformanceCreateInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    employee_id: Short
    review_period: Short
    goal_title: str = Field(default='', max_length=300)
    goal_status: Literal['Not Started', 'In Progress', 'Achieved'] = 'In Progress'
    rating: float = Field(default=0.0, ge=0.0, le=5.0)
    status: Literal['In Progress', 'Completed'] = 'In Progress'
    outcome_band: Literal['Exceeds Expectation', 'Meets Expectation', 'Needs Improvement', 'In Progress'] = 'In Progress'
    goals: list[dict] = Field(default_factory=list)
    feedback: str = Field(default='', max_length=3000)
    appraisal_note: str = Field(default='', max_length=2000)


class HrmsPerformanceUpdateInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    perf_id: Short
    review_period: str | None = Field(default=None, max_length=50)
    goal_title: str | None = Field(default=None, max_length=300)
    goal_status: Literal['Not Started', 'In Progress', 'Achieved'] | None = None
    rating: float | None = Field(default=None, ge=0.0, le=5.0)
    status: Literal['In Progress', 'Completed'] | None = None
    outcome_band: Literal['Exceeds Expectation', 'Meets Expectation', 'Needs Improvement', 'In Progress'] | None = None
    goals: list[dict] | None = None
    feedback: str | None = Field(default=None, max_length=3000)
    appraisal_note: str | None = Field(default=None, max_length=2000)


class HrmsTrainingCreateInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    employee_id: Short
    title: Short
    provider: str = Field(default='', max_length=200)
    category: Literal['Certification', 'Clinical Workshop', 'Safety & Compliance'] = 'Certification'
    training_date: date
    expiry_date: date | None = None
    status: Literal['Scheduled', 'Completed', 'Expired'] = 'Completed'
    notes: str = Field(default='', max_length=500)

    _blank_exp = field_validator('expiry_date', mode='before')(blank_to_none)


class HrmsTrainingUpdateInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    training_id: Short
    status: Literal['Scheduled', 'Completed', 'Expired'] | None = None
    expiry_date: date | None = None
    notes: str | None = Field(default=None, max_length=500)

    _blank_exp = field_validator('expiry_date', mode='before')(blank_to_none)


class AutoCorrectSettingsInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    enabled: bool = True
    auto_format: bool = True
    medical_dictionary: bool = True
    sensitivity: Literal['normal', 'strict', 'relaxed'] = 'normal'
    custom_terms: list[str] = Field(default_factory=list)
    approved_abbreviations: list[str] = Field(default_factory=list)


# ===========================================================================
# PHARMACY SCHEMAS
# ===========================================================================

class PharmacyMedicineInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(default='Tablet', max_length=50)  # Tablet, Capsule, Syrup, Injection, Ointment, Other
    batch_number: str = Field(default='', max_length=100)
    expiry_date: str = Field(default='', max_length=10)
    quantity: int = Field(default=0, ge=0)
    purchase_price: int = Field(default=0, ge=0)  # in paise
    selling_price: int = Field(default=0, ge=0)  # in paise
    low_stock_threshold: int = Field(default=10, ge=0)
    active: bool = True


class PharmacyMedicineUpdateInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    medicine_id: str
    name: str | None = None
    category: str | None = None
    batch_number: str | None = None
    expiry_date: str | None = None
    quantity: int | None = None
    purchase_price: int | None = None
    selling_price: int | None = None
    low_stock_threshold: int | None = None
    active: bool | None = None


class PharmacyMedicineDeleteInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    medicine_id: str


class PharmacySupplierInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=200)
    phone: str = Field(default='', max_length=50)
    address: str = Field(default='', max_length=300)
    active: bool = True


class PharmacySupplierUpdateInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    supplier_id: str
    name: str | None = None
    phone: str | None = None
    address: str | None = None
    active: bool | None = None


class PharmacySupplierDeleteInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    supplier_id: str


class PharmacyPurchaseInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    supplier_id: str
    medicine_id: str
    batch_number: str = Field(min_length=1, max_length=100)
    quantity: int = Field(gt=0)
    purchase_price: int = Field(ge=0)  # paise
    expiry_date: str = Field(min_length=1, max_length=10)
    purchase_date: str | None = None
    status: str = Field(default='Received', max_length=20)
    notes: str = Field(default='', max_length=300)


class PharmacySaleItemInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    medicine_id: str
    quantity: int = Field(gt=0)
    unit_price: int | None = None  # optional override in paise


class PharmacySaleInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    patient_id: str | None = None
    customer_type: str = Field(default='Patient', max_length=20)  # Patient or Walk-in
    customer_name: str = Field(min_length=1, max_length=200)
    customer_phone: str = Field(default='', max_length=50)
    prescription_id: str | None = None
    payment_method: Literal['Cash', 'UPI', 'Card'] = 'Cash'
    amount_paid: int | None = None
    payment_status: str | None = None
    discount: int = Field(default=0, ge=0)  # paise
    items: list[PharmacySaleItemInput] = Field(min_length=1)
    notes: str = Field(default='', max_length=500)


class PharmacyBillPayInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    sale_id: str
    amount: int = Field(gt=0)
    payment_method: Literal['Cash', 'UPI', 'Card'] = 'Cash'


class PharmacyPrescriptionCreateInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    patient_id: str
    medicines: list[dict] = Field(min_length=1)
    notes: str = Field(default='', max_length=500)


class PharmacyPrescriptionDispenseInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    prescription_id: str
    sale_id: str | None = None


class PharmacyPrescriptionCancelInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    prescription_id: str
    reason: str = Field(default='', max_length=300)


# ===========================================================================
# LAB & DIAGNOSTICS SCHEMAS
# ===========================================================================

class DiagnosticTestItemInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    test_code: str = Field(default='', max_length=50)
    test_name: str = Field(min_length=1, max_length=200)
    category: str = Field(default='Blood Tests', max_length=80)
    notes: str = Field(default='', max_length=500)


class DiagnosticRequestCreateInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    patient_id: str
    encounter_id: str | None = None
    category: str = Field(default='Blood Tests', max_length=80)
    priority: Literal['Routine', 'Urgent', 'High'] = 'Routine'
    clinical_reason: str = Field(default='', max_length=1000)
    special_instructions: str = Field(default='', max_length=1000)
    tests: list[DiagnosticTestItemInput] = Field(default_factory=list)
    auto_referral: bool = False
    external_lab_id: str | None = None
    collection_mode: str = 'Centre Walk-in'


class DiagnosticRequestUpdateInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    request_id: str
    priority: Literal['Routine', 'Urgent', 'High'] = 'Routine'
    clinical_reason: str = Field(default='', max_length=1000)
    special_instructions: str = Field(default='', max_length=1000)
    tests: list[DiagnosticTestItemInput] = Field(default_factory=list)


class DiagnosticRequestCancelInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    request_id: str
    reason: str = Field(default='Cancelled by clinician', max_length=500)


class DiagnosticReferralCreateInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    request_id: str
    external_lab_id: str
    priority: Literal['Routine', 'Urgent', 'High'] = 'Routine'
    sample_collection_mode: str = Field(default='Centre Walk-in', max_length=50)
    referral_notes: str = Field(default='', max_length=1000)


class DiagnosticReferralCancelInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    referral_id: str
    reason: str = Field(default='Cancelled', max_length=500)


class DiagnosticParameterInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)
    value: str = Field(min_length=1, max_length=100)
    unit: str = Field(default='', max_length=50)
    reference_range: str = Field(default='', max_length=100)
    flag: str = Field(default='Normal', max_length=50)


class DiagnosticReportUploadInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    patient_id: str
    test_name: str = Field(min_length=1, max_length=200)
    category: str = Field(default='Blood Tests', max_length=80)
    request_id: str | None = None
    referral_id: str | None = None
    external_lab_id: str | None = None
    external_lab_name: str = Field(default='', max_length=200)
    report_date: str = Field(default='', max_length=10)
    file_url: str = Field(default='', max_length=50000)
    file_name: str = Field(default='', max_length=250)
    file_size: int = Field(default=0, ge=0)
    file_type: str = Field(default='application/pdf', max_length=50)
    findings_summary: str = Field(default='', max_length=3000)
    impression: str = Field(default='', max_length=1500)
    is_abnormal: bool = False
    parameters: list[DiagnosticParameterInput] = Field(default_factory=list)


class DiagnosticReportReviewInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    report_id: str
    clinical_notes: str = Field(default='', max_length=2000)
    follow_up_recommendation: str = Field(default='', max_length=1000)


class DiagnosticCentreInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=200)
    centre_code: str = Field(default='', max_length=50)
    contact_number: str = Field(default='', max_length=50)
    email: str = Field(default='', max_length=100)
    address: str = Field(default='', max_length=300)
    contact_person: str = Field(default='', max_length=100)
    active: bool = True
    notes: str = Field(default='', max_length=500)


class DiagnosticCentreUpdateInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    centre_id: str
    name: str | None = None
    centre_code: str | None = None
    contact_number: str | None = None
    email: str | None = None
    address: str | None = None
    contact_person: str | None = None
    active: bool | None = None
    notes: str | None = None


class DiagnosticCatalogueInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    test_code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(default='Blood Tests', max_length=80)
    sample_type: str = Field(default='', max_length=80)
    fasting_required: bool = False
    turnaround_hours: int = Field(default=24, ge=1)
    estimated_cost: int = Field(default=0, ge=0)
    active: bool = True


class DiagnosticCatalogueUpdateInput(Input):
    model_config = ConfigDict(extra='ignore', str_strip_whitespace=True)
    item_id: str
    name: str | None = None
    category: str | None = None
    sample_type: str | None = None
    fasting_required: bool | None = None
    turnaround_hours: int | None = None
    estimated_cost: int | None = None
    active: bool | None = None


SCHEMAS = dict(
    diagnosticRequestCreate=DiagnosticRequestCreateInput,
    diagnosticRequestUpdate=DiagnosticRequestUpdateInput,
    diagnosticRequestCancel=DiagnosticRequestCancelInput,
    diagnosticReferralCreate=DiagnosticReferralCreateInput,
    diagnosticReferralCancel=DiagnosticReferralCancelInput,
    diagnosticReportUpload=DiagnosticReportUploadInput,
    diagnosticReportReview=DiagnosticReportReviewInput,
    diagnosticCentreCreate=DiagnosticCentreInput,
    diagnosticCentreUpdate=DiagnosticCentreUpdateInput,
    diagnosticCatalogueCreate=DiagnosticCatalogueInput,
    diagnosticCatalogueUpdate=DiagnosticCatalogueUpdateInput,
    autoCorrectSettingsUpdate=AutoCorrectSettingsInput,
    hrmsEmployeeCreate=HrmsEmployeeCreateInput,
    hrmsEmployeeUpdate=HrmsEmployeeUpdateInput,
    hrmsEmployeeStatus=HrmsEmployeeStatusInput,
    hrmsEmployeeDocument=HrmsEmployeeDocumentInput,
    hrmsAttendanceMark=HrmsAttendanceMarkInput,
    hrmsAttendanceCheckIn=HrmsAttendanceCheckInput,
    hrmsAttendanceCheckOut=HrmsAttendanceCheckInput,
    hrmsLeaveRequest=HrmsLeaveRequestInput,
    hrmsLeaveReview=HrmsLeaveReviewInput,
    hrmsShiftCreate=HrmsShiftCreateInput,
    hrmsShiftUpdate=HrmsShiftUpdateInput,
    hrmsShiftDelete=HrmsShiftDeleteInput,
    hrmsPayrollGenerate=HrmsPayrollGenerateInput,
    hrmsPayrollUpdate=HrmsPayrollUpdateInput,
    hrmsPayrollProcess=HrmsPayrollProcessInput,
    hrmsPerformanceCreate=HrmsPerformanceCreateInput,
    hrmsPerformanceUpdate=HrmsPerformanceUpdateInput,
    hrmsTrainingCreate=HrmsTrainingCreateInput,
    hrmsTrainingUpdate=HrmsTrainingUpdateInput,
    enquiryStage=EnquiryStageInput,
    enquiryConvert=EnquiryConvertInput,
    homeVisitCreate=HomeVisitInput,
    homeVisitComplete=HomeVisitCompleteInput,
    clinicalDischarge=ClinicalDischargeInput,
    invoiceCreate=InvoiceCreateInput,
    invoicePay=InvoicePayInput,
    inventoryItem=InventoryItemInput,
    inventoryUsage=InventoryUsageInput,
    exercise=ExerciseInput,
    transferBed=TransferBedInput,
    followupAction=FollowupActionInput,
    therapyTemplateSave=TherapyTemplateSaveInput,

    pharmacyMedicineCreate=PharmacyMedicineInput,
    pharmacyMedicineUpdate=PharmacyMedicineUpdateInput,
    pharmacyMedicineDelete=PharmacyMedicineDeleteInput,
    pharmacySupplierCreate=PharmacySupplierInput,
    pharmacySupplierUpdate=PharmacySupplierUpdateInput,
    pharmacySupplierDelete=PharmacySupplierDeleteInput,
    pharmacyPurchaseCreate=PharmacyPurchaseInput,
    pharmacySaleCreate=PharmacySaleInput,
    pharmacyBillPay=PharmacyBillPayInput,
    pharmacyPrescriptionCreate=PharmacyPrescriptionCreateInput,
    pharmacyPrescriptionDispense=PharmacyPrescriptionDispenseInput,
    pharmacyPrescriptionCancel=PharmacyPrescriptionCancelInput,

    patient=PatientInput,
    patientUpdate=PatientUpdateInput,
    assessment=AssessmentInput,
    plan=PlanInput,
    schedulePlanSessions=SchedulePlanSessionsInput,
    admit=AdmitInput,
    book=BookInput,
    status=StatusInput,
    complete=CompleteInput,
    review=ReviewInput,
    pay=PayInput,
    payment=PayInput,
    discharge=DischargeInput,
    bedReady=BedReadyInput,
    roomBedConfigure=RoomBedConfigureInput,
    bedAdd=BedAddInput,
    bedDelete=BedDeleteInput,
    settings=SettingsInput,
    closeDay=CloseInput,
    reopenDay=ReopenDayInput,
    user=UserInput,
    userUpdate=UserUpdateInput,
    userResetPassword=UserResetPasswordInput,
    revokeSessions=RevokeSessionsInput,
    roleCreate=RoleCreateInput,
    roleUpdate=RoleUpdateInput,
    userDelete=UserDeleteInput,
    roleDelete=RoleDeleteInput,
    changePassword=ChangePasswordInput,
    firstLoginPassword=FirstLoginPasswordInput,
    assignPatient=AssignPatientInput,
    unassignPatient=UnassignPatientInput,
    assignWard=AssignWardInput,
    unassignWard=UnassignWardInput,
    nursingObservation=NursingObservationInput,
    nursingTaskCreate=NursingTaskCreateInput,
    nursingTaskComplete=NursingTaskCompleteInput,
    shiftHandoverCreate=ShiftHandoverCreateInput,
    shiftHandoverAck=ShiftHandoverAckInput,
    signNote=SignNoteInput,
    amendNote=AmendNoteInput,
    measureTrack=MeasureTrackInput,
    measureUpdate=MeasureUpdateInput,
    measureRetire=MeasureRetireInput,
    measureReorder=MeasureReorderInput,
    measureSuggestionDismiss=MeasureSuggestionDismissInput,
    outcomeReview=OutcomeReviewInput,
    outcomeReviewUpdate=OutcomeReviewUpdateInput,
    messagingPermission=MessagingPermissionInput,
    notificationSend=NotificationSendInput,
    notificationRetry=NotificationRetryInput,
    notificationManual=NotificationManualInput,
)

_HRMS_SELF_SERVICE = {'hrmsAttendanceCheckIn', 'hrmsAttendanceCheckOut', 'hrmsLeaveRequest', 'hrmsLeaveReview'}
_HRMS_MANAGER = {
    'hrmsEmployeeCreate', 'hrmsEmployeeUpdate', 'hrmsEmployeeStatus', 'hrmsEmployeeDocument',
    'hrmsAttendanceMark', 'hrmsAttendanceCheckIn', 'hrmsAttendanceCheckOut',
    'hrmsLeaveRequest', 'hrmsLeaveReview',
    'hrmsShiftCreate', 'hrmsShiftUpdate', 'hrmsShiftDelete',
    'hrmsPerformanceCreate', 'hrmsPerformanceUpdate',
    'hrmsTrainingCreate', 'hrmsTrainingUpdate',
}
_HRMS_PAYROLL = {'hrmsPayrollGenerate', 'hrmsPayrollUpdate', 'hrmsPayrollProcess'}

_PHARMACY_ACTIONS = {
    'pharmacyMedicineCreate', 'pharmacyMedicineUpdate', 'pharmacyMedicineDelete',
    'pharmacySupplierCreate', 'pharmacySupplierUpdate', 'pharmacySupplierDelete',
    'pharmacyPurchaseCreate', 'pharmacySaleCreate', 'pharmacyBillPay',
    'pharmacyPrescriptionCreate', 'pharmacyPrescriptionDispense', 'pharmacyPrescriptionCancel',
}

_DIAGNOSTIC_ACTIONS = {
    'diagnosticRequestCreate', 'diagnosticRequestUpdate', 'diagnosticRequestCancel',
    'diagnosticReferralCreate', 'diagnosticReferralCancel',
    'diagnosticReportUpload', 'diagnosticReportReview',
    'diagnosticCentreCreate', 'diagnosticCentreUpdate',
    'diagnosticCatalogueCreate', 'diagnosticCatalogueUpdate',
}

ROLES = {
    'super_admin': set(SCHEMAS.keys()),
    'SUPER_ADMIN': set(SCHEMAS.keys()),
    'admin': set(SCHEMAS.keys()),
    'pharmacist': _PHARMACY_ACTIONS | {'changePassword', 'firstLoginPassword'} | _HRMS_SELF_SERVICE,
    'hrms_manager': _HRMS_MANAGER | _HRMS_PAYROLL | {'changePassword', 'firstLoginPassword'},
    'reception': {
        'enquiryStage', 'enquiryConvert', 'homeVisitCreate', 'invoiceCreate', 'invoicePay',
        'patient', 'patientUpdate', 'admit', 'book', 'status', 'bedReady', 'transferBed', 'followupAction',
        'messagingPermission', 'notificationSend', 'notificationRetry', 'notificationManual',
        'changePassword', 'firstLoginPassword', 'pay', 'payment',
        'pharmacySaleCreate', 'pharmacyBillPay',
        'diagnosticRequestCreate', 'diagnosticReferralCreate', 'diagnosticReportUpload',
        'diagnosticCentreCreate', 'diagnosticCentreUpdate',
    } | _HRMS_SELF_SERVICE,
    'clinical_lead': {
        'enquiryStage', 'enquiryConvert', 'clinicalDischarge', 'homeVisitCreate', 'homeVisitComplete', 'inventoryItem', 'inventoryUsage',
        'exercise', 'transferBed', 'followupAction', 'therapyTemplateSave',
        'patientUpdate', 'assessment', 'plan', 'book', 'status', 'complete', 'review', 'discharge',
        'messagingPermission', 'notificationSend', 'notificationRetry', 'notificationManual',
        'signNote', 'amendNote', 'assignPatient', 'unassignPatient',
        'measureTrack', 'measureUpdate', 'measureRetire', 'measureReorder', 'measureSuggestionDismiss', 'outcomeReview', 'outcomeReviewUpdate',
        'pharmacyPrescriptionCreate', 'pharmacyPrescriptionCancel',
        'changePassword', 'firstLoginPassword',
    } | _HRMS_MANAGER | _DIAGNOSTIC_ACTIONS,
    'therapist': {
        'clinicalDischarge', 'homeVisitCreate', 'homeVisitComplete', 'inventoryUsage',
        'exercise', 'followupAction', 'therapyTemplateSave',
        'assessment', 'book', 'status', 'complete', 'review',
        'signNote', 'amendNote',
        'measureTrack', 'measureUpdate', 'measureRetire', 'measureReorder', 'measureSuggestionDismiss', 'outcomeReview', 'outcomeReviewUpdate',
        'diagnosticRequestCreate', 'diagnosticReportReview',
        'changePassword', 'firstLoginPassword',
    } | _HRMS_SELF_SERVICE,
    'nurse': {
        'clinicalDischarge', 'inventoryUsage', 'transferBed',
        'nursingObservation', 'nursingTaskCreate', 'nursingTaskComplete',
        'shiftHandoverCreate', 'shiftHandoverAck',
        'changePassword', 'firstLoginPassword',
    } | _HRMS_SELF_SERVICE,
    'accounts': {
        'invoiceCreate', 'invoicePay',
        'pay', 'payment', 'closeDay',
        'pharmacySaleCreate', 'pharmacyBillPay',
        'changePassword', 'firstLoginPassword',
    } | _HRMS_SELF_SERVICE | _HRMS_PAYROLL,
}
