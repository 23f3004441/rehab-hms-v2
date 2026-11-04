import re
import unicodedata
from datetime import date, time
from typing import Literal, Annotated
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

Text = Annotated[str, Field(min_length=1, max_length=5000)]
Short = Annotated[str, Field(min_length=1, max_length=200)]
Money = Annotated[int, Field(strict=True, ge=0, le=1_000_000_000)]
RoleType = Annotated[str, Field(min_length=2, max_length=50)]

# --- Patient registration field rules ---------------------------------------
# One list used by registration and edit screens alike.
REFERRAL_SOURCES = (
    'Self / Walk-in', 'Orthopaedic Surgeon', 'Neurologist', 'General Practitioner',
    'Hospital Discharge', 'Physiotherapist', 'Other',
)
ReferralSource = Literal[
    'Self / Walk-in', 'Orthopaedic Surgeon', 'Neurologist', 'General Practitioner',
    'Hospital Discharge', 'Physiotherapist', 'Other',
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
    name: Short
    age: int = Field(ge=0, le=120)
    phone: Mobile
    sex: Literal['Female', 'Male', 'Other', 'Prefer not to say']
    concern: Text
    guardian: str = Field(default='', max_length=300)
    consent: Literal[True]
    dob: date | None = None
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
    care_setting: Literal['Outpatient', 'Inpatient', 'Day Care'] = 'Outpatient'
    reminders_opt_in: bool = False
    preferred_language: str = Field(default='', max_length=50)
    contact_method: str = Field(default='', max_length=50)
    secondary_guardian: str = Field(default='', max_length=300)
    documents: list[dict] = Field(default_factory=list)
    consents: list[dict] = Field(default_factory=list)

    _name = field_validator('name', mode='after')(clean_person_name)
    _blank_dates = field_validator('dob', 'referral_date', mode='before')(blank_to_none)

    @model_validator(mode='after')
    def consistent(self):
        if self.dob:
            self.age = age_from_dob(self.dob)   # DOB wins: age can never contradict it
        if self.referral_date and self.referral_date > date.today():
            raise ValueError('Referral date cannot be in the future.')
        if self.referral_source == 'Self / Walk-in':
            self.referring_doctor = self.referral_center = ''
            self.referral_date = None
        return self

class PatientRef(Input):
    patient: Short

class PatientUpdateInput(PatientRef):
    name: Short | None = None
    age: int | None = Field(default=None, ge=0, le=120)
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
    referral_source: ReferralSource | None = None
    referring_doctor: str | None = Field(default=None, max_length=200)
    referral_center: str | None = Field(default=None, max_length=200)
    referral_date: date | None = None
    care_setting: Literal['Outpatient', 'Inpatient', 'Day Care'] | None = None
    reminders_opt_in: bool | None = None
    preferred_language: str | None = Field(default=None, max_length=50)
    contact_method: str | None = Field(default=None, max_length=50)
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
    history: str = Field(default='Clinical history recorded', max_length=5000)
    baseline: str = Field(default='Baseline findings recorded', max_length=5000)
    precautions: str = Field(default='', max_length=5000)
    pain: float | None = Field(default=None, ge=0, le=10)
    rom: str = Field(default='', max_length=2000)
    strength: str = Field(default='', max_length=2000)
    gait: str = Field(default='', max_length=2000)
    outcome: str = Field(default='', max_length=2000)
    diagnosis: str = Field(default='', max_length=2000)
    fee: Money = 0
    assessment_id: str | None = Field(default=None, max_length=50)
    assessment_date: str | None = Field(default=None, max_length=50)
    assessment_type: str | None = Field(default='Initial', max_length=50)
    template: str | None = Field(default='Musculoskeletal', max_length=100)
    episode: str | None = Field(default=None, max_length=50)
    status: Literal['Draft', 'Awaiting review', 'Signed'] = 'Signed'
    concern: str = Field(default='', max_length=5000)
    medicines: str = Field(default='', max_length=5000)
    priorities: str = Field(default='', max_length=5000)
    observations: str = Field(default='', max_length=5000)
    escalation: str = Field(default='', max_length=500)
    pain_site: str = Field(default='', max_length=500)
    rom_side: str = Field(default='', max_length=100)
    strength_method: str = Field(default='', max_length=200)
    activity_limitations: str = Field(default='', max_length=5000)
    outcome_tool: str = Field(default='', max_length=200)
    outcome_version: str = Field(default='', max_length=50)
    outcome_score: str = Field(default='', max_length=100)
    outcome_units: str = Field(default='', max_length=100)
    impression: str = Field(default='', max_length=5000)
    problem_list: str = Field(default='', max_length=5000)
    recommendations: str = Field(default='', max_length=5000)
    review_comments: str = Field(default='', max_length=5000)
    attest: bool = False
    amendment: str = Field(default='', max_length=5000)
    @field_validator('pain', mode='before')
    @classmethod
    def blank_pain(cls, v): return None if v == '' else v

class PlanInput(PatientRef):
    goal: Text
    baseline: Text
    target: Text
    frequency: Short
    review: date
    home: str = Field(default='', max_length=5000)

class AdmitInput(PatientRef):
    bed: Short
    start: date
    rate: Money

class BookInput(PatientRef):
    plan: Short
    date: date
    time: time
    duration: int = Field(ge=15, le=120)
    therapist: Short
    room: Literal['Therapy 1', 'Therapy 2', 'Neuro gym', 'Bedside']

class StatusInput(PatientRef):
    appointment: Short
    status: Literal['Arrived', 'Cancelled', 'No-show']

class CompleteInput(PatientRef):
    appointment: Short
    subjective: Text
    objective: Text
    treatment: Text
    response: Text
    next: Text
    home: str = Field(default='', max_length=5000)
    fee: Money

class ReviewInput(PatientRef):
    plan: Short
    measure: Text
    value: Text
    observation: Text
    goalStatus: Literal['Active', 'Achieved']
    nextReview: date

class PayInput(PatientRef):
    amount: Annotated[int, Field(strict=True, gt=0, le=1_000_000_000)]
    method: Literal['Cash', 'UPI', 'Card', 'Bank transfer']
    reference: str = Field(default='', max_length=200)

class DischargeInput(PatientRef):
    admission: Short
    end: date
    summary: Text
    followup: Text

class BedReadyInput(Input):
    bed: Short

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
    password: str = Field(min_length=12, max_length=128)
    must_change_password: bool = False
    active: bool = True

class UserUpdateInput(Input):
    user_id: Short
    name: Short | None = None
    role: RoleType | None = None
    active: bool | None = None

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
    new_password: str = Field(min_length=12, max_length=128)
    must_change_password: bool = True

class RevokeSessionsInput(Input):
    user_id: Short

class ChangePasswordInput(Input):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)

class FirstLoginPasswordInput(Input):
    new_password: str = Field(min_length=12, max_length=128)

class AssignPatientInput(Input):
    patient: Short
    staff: Short
    role: Literal['therapist', 'clinical_lead'] = 'therapist'
    start_date: date
    end_date: date | None = None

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
    attest: Literal[True]

class AmendNoteInput(SignNoteInput):
    reason: Text
    correction: Text

class ReopenDayInput(Input):
    close: Short
    reason: Text

SCHEMAS = dict(
    patient=PatientInput,
    patientUpdate=PatientUpdateInput,
    assessment=AssessmentInput,
    plan=PlanInput,
    admit=AdmitInput,
    book=BookInput,
    status=StatusInput,
    complete=CompleteInput,
    review=ReviewInput,
    pay=PayInput,
    discharge=DischargeInput,
    bedReady=BedReadyInput,
    settings=SettingsInput,
    closeDay=CloseInput,
    reopenDay=ReopenDayInput,
    user=UserInput,
    userUpdate=UserUpdateInput,
    userResetPassword=UserResetPasswordInput,
    revokeSessions=RevokeSessionsInput,
    roleCreate=RoleCreateInput,
    roleUpdate=RoleUpdateInput,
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
)

ROLES = {
    'admin': {
        'patient', 'patientUpdate', 'settings', 'closeDay', 'reopenDay',
        'user', 'userUpdate', 'userResetPassword', 'revokeSessions',
        'roleCreate', 'roleUpdate',
        'assignWard', 'unassignWard', 'bedReady',
        'changePassword', 'firstLoginPassword'
    },
    'reception': {
        'patient', 'patientUpdate', 'admit', 'book', 'status', 'bedReady',
        'changePassword', 'firstLoginPassword'
    },
    'clinical_lead': {
        'patientUpdate', 'assessment', 'plan', 'book', 'status', 'complete', 'review', 'discharge',
        'signNote', 'amendNote', 'assignPatient', 'unassignPatient',
        'changePassword', 'firstLoginPassword'
    },
    'therapist': {
        'assessment', 'book', 'status', 'complete', 'review',
        'signNote', 'amendNote',
        'changePassword', 'firstLoginPassword'
    },
    'nurse': {
        'nursingObservation', 'nursingTaskCreate', 'nursingTaskComplete',
        'shiftHandoverCreate', 'shiftHandoverAck',
        'changePassword', 'firstLoginPassword'
    },
    'accounts': {
        'pay', 'closeDay',
        'changePassword', 'firstLoginPassword'
    }
}
