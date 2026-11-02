from datetime import date, time
from typing import Literal, Annotated
from pydantic import BaseModel, ConfigDict, Field, field_validator

Text = Annotated[str, Field(min_length=1, max_length=5000)]
Short = Annotated[str, Field(min_length=1, max_length=200)]
Money = Annotated[int, Field(strict=True, ge=0, le=1_000_000_000)]
class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
class PatientInput(Input):
    name: Short
    age: int = Field(ge=0, le=120)
    phone: str = Field(pattern=r'^\d{10}$')
    sex: Literal['Female','Male','Other','Prefer not to say']
    concern: Text
    guardian: str = Field(default='', max_length=300)
    consent: Literal[True]
class PatientRef(Input):
    patient: Short
class AssessmentInput(PatientRef):
    history: Text
    baseline: Text
    precautions: str = Field(default='', max_length=5000)
    pain: float | None = Field(default=None, ge=0, le=10)
    rom: str = Field(default='', max_length=2000)
    strength: str = Field(default='', max_length=2000)
    gait: str = Field(default='', max_length=2000)
    outcome: str = Field(default='', max_length=2000)
    diagnosis: str = Field(default='', max_length=2000)
    fee: Money = 0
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
    room: Literal['Therapy 1','Therapy 2','Neuro gym','Bedside']
class StatusInput(PatientRef):
    appointment: Short
    status: Literal['Arrived','Cancelled','No-show']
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
    goalStatus: Literal['Active','Achieved']
    nextReview: date
class PayInput(PatientRef):
    amount: Annotated[int, Field(strict=True, gt=0, le=1_000_000_000)]
    method: Literal['Cash','UPI','Card','Bank transfer']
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
    role: Literal['admin','reception','therapist','accounts']
    password: str = Field(min_length=12, max_length=128)
class LoginInput(Input):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=128)

SCHEMAS = dict(patient=PatientInput,assessment=AssessmentInput,plan=PlanInput,admit=AdmitInput,book=BookInput,status=StatusInput,complete=CompleteInput,review=ReviewInput,pay=PayInput,discharge=DischargeInput,bedReady=BedReadyInput,settings=SettingsInput,closeDay=CloseInput,user=UserInput)
ROLES = {
 'admin': set(SCHEMAS),
 'reception': {'patient','admit','book','status','bedReady'},
 'therapist': {'assessment','plan','book','status','complete','review','discharge'},
 'accounts': {'pay','closeDay'},
}


class SignNoteInput(PatientRef):
    note: Short
    attest: Literal[True]
class AmendNoteInput(SignNoteInput):
    reason: Text
    correction: Text
class ReopenDayInput(Input):
    close: Short
    reason: Text
SCHEMAS.update(signNote=SignNoteInput, amendNote=AmendNoteInput, reopenDay=ReopenDayInput)
ROLES['admin'].update({'signNote','amendNote','reopenDay'})
ROLES['therapist'].update({'signNote','amendNote'})
