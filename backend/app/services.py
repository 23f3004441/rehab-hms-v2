"""Atomic clinical and financial commands; browser state is never trusted."""
from datetime import datetime, date
import hashlib, json
from zoneinfo import ZoneInfo
from sqlalchemy import select, text
from fastapi import HTTPException
from .models import *
from .security import hasher

def today(): return datetime.now(ZoneInfo('Asia/Kolkata')).date().isoformat()
def require(ok, message, status=409):
    if not ok: raise HTTPException(status, message)
def rows(db, cls): return list(db.scalars(select(cls)))
def lock_writes(db):
    # Conservative serialisation for one 20-bed centre; held until commit/rollback.
    # All domain writes (including bootstrap CLI) must use this same lock.
    if db.bind.dialect.name == 'postgresql': db.execute(text('SELECT pg_advisory_xact_lock(740021)'))
def charge(db, patient, amount, description, source, actor, day=None):
    if amount: db.add(Charge(patient=patient, amount=amount, description=description, source=source, author=actor.id, date=day or today()))
def get_patient(db, value):
    p=db.get(Patient,value); require(p is not None,'Patient not found.',404); return p

def apply(db, action, x, actor):
    data=x.model_dump(mode='json')
    pid=data.get('patient')
    if pid: get_patient(db,pid)
    entity=None
    if action=='patient':
        entity=Patient(name=x.name,phone=x.phone,data={**data,'created':today(),'consentRecordedBy':actor.id,'consentRecordedAt':now().isoformat()})
    elif action=='assessment':
        entity=Assessment(patient=pid,author=actor.id,data={**data,'date':today(),'clinician':actor.name})
        db.add(entity);db.flush();charge(db,pid,x.fee,'Physiotherapy assessment','assessment:'+entity.id,actor)
    elif action=='plan':
        require(db.scalar(select(Assessment.id).where(Assessment.patient==pid).limit(1)),'Record an assessment first.')
        require(data['review']>=today(),'Review date cannot be in the past.')
        entity=Plan(patient=pid,author=actor.id,data=data,status='Active')
    elif action=='admit':
        settings=db.get(Settings,1)
        require(settings and settings.data.get('bedPolicyConfirmed'),'Administrator must confirm overnight-bed and tariff policy in Settings.')
        require(data['start']<=today(),'Admission date cannot be in the future.')
        bed=db.get(Bed,x.bed);require(bed and bed.status=='Ready','Bed is not ready.')
        require(not db.scalar(select(Admission.id).where(Admission.status=='Active',Admission.bed==x.bed)),'Bed is occupied.')
        require(not db.scalar(select(Admission.id).where(Admission.status=='Active',Admission.patient==pid)),'Patient has an active admission.')
        entity=Admission(patient=pid,bed=x.bed,status='Active',data=data)
    elif action=='book':
        plan=db.get(Plan,x.plan); require(plan and plan.patient==pid and plan.status=='Active','Select an active plan for this patient.')
        therapist=db.get(User,x.therapist);require(therapist and therapist.active and therapist.role=='therapist','Select an active physiotherapist.')
        start=x.time.hour*60+x.time.minute
        require(x.time.second==0 and start+x.duration<=1440,'Invalid session time.')
        for a in db.scalars(select(Appointment).where(Appointment.date==data['date'],Appointment.status.not_in(['Cancelled','No-show']))):
            other=int(a.time[:2])*60+int(a.time[3:])
            if a.patient==pid or a.therapist==x.therapist or a.room==x.room:
                require(not(start<other+a.duration and other<start+x.duration),'Patient, therapist or room has an overlapping session.')
        entity=Appointment(**{**data,'time':x.time.strftime('%H:%M')},status='Scheduled')
    elif action in {'status','complete'}:
        a=db.get(Appointment,x.appointment)
        require(a and a.patient==pid and a.status in {'Scheduled','Arrived'},'Session is unavailable or already completed.')
        if actor.role=='therapist': require(a.therapist==actor.id,'Only the assigned therapist may document this session.',403)
        if action=='status': a.status=x.status;entity=a
        else:
            require(a.date<=today(),'A future session cannot be completed.')
            a.status='Completed'
            entity=SessionNote(patient=pid,author=actor.id,appointment=a.id,data={**data,'date':today(),'therapist':actor.name})
            charge(db,pid,x.fee,'Physiotherapy session','session:'+a.id,actor)
    elif action=='review':
        plan=db.get(Plan,x.plan);require(plan and plan.patient==pid,'Care plan not found.')
        require(data['nextReview']>=today(),'Next review cannot be in the past.')
        plan.status=x.goalStatus;plan.data={**plan.data,'review':data['nextReview']}
        entity=Review(patient=pid,author=actor.id,plan=x.plan,data={**data,'date':today()})
    elif action=='pay':
        require(x.method=='Cash' or x.reference,'Transaction reference is required.',422)
        require(not db.scalar(select(DayClose.id).where(DayClose.date==today(),DayClose.status=='Closed')),'Today is closed. Ask an administrator to resolve the accounting period before further receipts.')
        entity=Payment(patient=pid,date=today(),amount=x.amount,method=x.method,reference=x.reference,author=actor.id)
    elif action=='discharge':
        a=db.get(Admission,x.admission); require(a and a.patient==pid and a.status=='Active','Active admission not found.')
        require(a.data['start']<=data['end']<=today(),'Invalid discharge date.')
        require(not db.scalar(select(Appointment.id).where(Appointment.patient==pid,Appointment.status.in_(['Scheduled','Arrived']))),'Resolve open appointments before discharge.')
        days=max(1,(x.end-date.fromisoformat(a.data['start'])).days)
        a.status='Discharged';a.data={**a.data,**data,'days':days,'dischargedBy':actor.id}
        db.get(Bed,a.bed).status='Cleaning'
        charge(db,pid,days*a.data['rate'],f'Bed charges • {days} day(s)','admission:'+a.id,actor,data['end']);entity=a
    elif action=='bedReady':
        entity=db.get(Bed,x.bed);require(entity and entity.status=='Cleaning','Only a cleaning bed can be released.');entity.status='Ready'
    elif action=='settings':
        entity=db.get(Settings,1);require(entity,'Initialise the centre first.');entity.data={**entity.data,**data}
    elif action=='closeDay':
        require(data['date']<=today(),'Cannot close a future day.')
        previous=db.scalar(select(DayClose).where(DayClose.date==data['date']))
        require(not previous or previous.status=='Reopened','Date already closed.')
        expected=sum(p.amount for p in db.scalars(select(Payment).where(Payment.date==data['date'],Payment.method=='Cash')))
        entity=previous or DayClose(date=data['date'])
        entity.counted=x.counted;entity.expected=expected;entity.variance=x.counted-expected
        entity.notes=x.notes;entity.author=actor.id;entity.status='Closed'
    elif action=='reopenDay':
        closed=db.get(DayClose,x.close);require(closed and closed.status=='Closed','Select a closed day.')
        entity=CloseReopening(close=closed.id,author=actor.id,reason=x.reason,snapshot=serialize(closed))
        closed.status='Reopened'
    elif action in {'signNote','amendNote'}:
        note=db.get(SessionNote,x.note)
        require(note and note.patient==pid,'Treatment note not found.',404)
        require(note.author==actor.id,'Only the original note author may attest or amend it.',403)
        if action=='signNote':
            require(not db.scalar(select(NoteSignoff.id).where(NoteSignoff.note==note.id)),'Note already signed off.')
            amendments=[serialize(a) for a in db.scalars(select(NoteAmendment).where(NoteAmendment.note==note.id).order_by(NoteAmendment.at,NoteAmendment.id))]
            fingerprint=hashlib.sha256(json.dumps({'note':serialize(note),'amendments':amendments},sort_keys=True).encode()).hexdigest()
            entity=NoteSignoff(note=note.id,author=actor.id,author_name=actor.name,content_hash=fingerprint)
        else:
            entity=NoteAmendment(note=note.id,author=actor.id,author_name=actor.name,reason=x.reason,correction=x.correction)
    elif action=='user':
        require(not db.scalar(select(User.id).where(User.username==x.username)),'Username already exists.')
        entity=User(username=x.username,name=x.name,role=x.role,password_hash=hasher.hash(x.password))
    else: raise HTTPException(404,'Unknown action.')
    db.add(entity);db.flush()
    db.add(Audit(actor=actor.id,action=action,entity_id=str(entity.id)))
    return {'id':entity.id,'action':action}

TABLES={'patients':Patient,'beds':Bed,'admissions':Admission,'assessments':Assessment,'plans':Plan,'appointments':Appointment,'notes':SessionNote,'reviews':Review,'charges':Charge,'payments':Payment,'closes':DayClose,'signoffs':NoteSignoff,'amendments':NoteAmendment,'reopenings':CloseReopening}
def serialize(obj):
    result=dict(getattr(obj,'data',{}) or {})
    for column in obj.__table__.columns:
        key=column.name
        if key=='data':continue
        value=getattr(obj,key)
        result[key]=value.isoformat() if isinstance(value,datetime) else value
    return result

def state(db, actor):
    clinical=actor.role in {'admin','therapist'};finance=actor.role in {'admin','accounts'}
    setting=db.get(Settings,1)
    output={'version':3,'settings':setting.data if setting else {},'audit':[], 'staff':[{'id':u.id,'name':u.name,'role':u.role} for u in rows(db,User) if u.active]}
    for key,cls in TABLES.items():
        if key in {'assessments','notes','reviews','signoffs','amendments'} and not clinical: output[key]=[];continue
        if key in {'charges','payments','closes','reopenings'} and not finance:output[key]=[];continue
        objects=[serialize(obj) for obj in rows(db,cls)]
        if not clinical:
            if key=='patients':objects=[{k:v for k,v in p.items() if k not in {'concern','guardian','consentRecordedAt','consentRecordedBy'}} for p in objects]
            if key=='plans':objects=[{'id':p['id'],'patient':p['patient'],'status':p['status'],'goal':'Active care plan'} for p in objects]
            if key=='admissions':objects=[{k:v for k,v in p.items() if k not in {'summary','followup'}} for p in objects]
        output[key]=objects
    return output
