from datetime import date, time
from typing import Literal, Annotated
from pydantic import BaseModel, ConfigDict, Field, field_validator

Text = Annotated[str, Field(min_length=1, max_length=5000)]
Short = Annotated[str, Field(min_length=1, max_length=200)]
Money = Annotated[int, Field(strict=True, ge=0, le=1_000_000_000)]
RoleType = Annotated[str, Field(min_length=2, max_length=50)]

class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

class PatientInput(Input):
    name: Short
    age: int = Field(ge=0, le=120)
    phone: str = Field(pattern=r'^\d{10}$')
    sex: Literal['Female', 'Male', 'Other', 'Prefer not to say']
    concern: Text
    guardian: str = Field(default='', max_length=300)
    consent: Literal[True]
    dob: str = Field(default='', max_length=20)
    alternate_phone: str = Field(default='', max_length=20)
    email: str = Field(default='', max_length=200)
    address: str = Field(default='', max_length=500)
    city: str = Field(default='', max_length=100)
    pincode: str = Field(default='', max_length=20)
    relationship: str = Field(default='', max_length=100)
    caregiver_phone: str = Field(default='', max_length=20)
    referral_source: str = Field(default='', max_length=100)
    referring_doctor: str = Field(default='', max_length=200)
    referral_center: str = Field(default='', max_length=200)
    referral_date: str = Field(default='', max_length=50)
    care_setting: Literal['Outpatient', 'Inpatient', 'Day Care'] = 'Outpatient'
    reminders_opt_in: bool = False
    preferred_language: str = Field(default='', max_length=50)
    contact_method: str = Field(default='', max_length=50)
    secondary_guardian: str = Field(default='', max_length=300)
    documents: list[dict] = Field(default_factory=list)
    consents: list[dict] = Field(default_factory=list)

class PatientRef(Input):
    patient: Short

class PatientUpdateInput(PatientRef):
    name: Short | None = None
    age: int | None = Field(default=None, ge=0, le=120)
    phone: str | None = Field(default=None, pattern=r'^\d{10}$')
    sex: Literal['Female', 'Male', 'Other', 'Prefer not to say'] | None = None
    concern: str | None = Field(default=None, max_length=5000)
    guardian: str | None = Field(default=None, max_length=300)
    dob: str | None = Field(default=None, max_length=20)
    alternate_phone: str | None = Field(default=None, max_length=20)
    email: str | None = Field(default=None, max_length=200)
    address: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, max_length=100)
    pincode: str | None = Field(default=None, max_length=20)
    relationship: str | None = Field(default=None, max_length=100)
    caregiver_phone: str | None = Field(default=None, max_length=20)
    secondary_guardian: str | None = Field(default=None, max_length=300)
    referral_source: str | None = Field(default=None, max_length=100)
    referring_doctor: str | None = Field(default=None, max_length=200)
    referral_center: str | None = Field(default=None, max_length=200)
    referral_date: str | None = Field(default=None, max_length=50)
    care_setting: Literal['Outpatient', 'Inpatient', 'Day Care'] | None = None
    reminders_opt_in: bool | None = None
    preferred_language: str | None = Field(default=None, max_length=50)
    contact_method: str | None = Field(default=None, max_length=50)
    documents: list[dict] | None = None
    consents: list[dict] | None = None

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
