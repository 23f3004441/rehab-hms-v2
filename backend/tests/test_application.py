import os
os.environ['APP_ENV']='test'
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.database import make_engine,factory
from app.models import Base,User,Settings,Bed,Patient,SessionNote,Charge,Command
from app.security import hasher
from app.main import create_app
from app.services import today

@pytest.fixture
def env(tmp_path):
    engine=make_engine('sqlite:///'+str(tmp_path/'test.sqlite'))
    Base.metadata.create_all(engine)
    with factory(engine)() as db,db.begin():
        db.add(Settings(id=1,data={'name':'Test Centre','address':'Test','phone':'Test','bedPolicyConfirmed':True}))
        for i in range(1,21):db.add(Bed(id=f'B-{i:02d}',room='Ward',status='Ready'))
        for role in ['admin','therapist','accounts','reception']:
            db.add(User(id=role,username=role,name=role.title(),role=role,password_hash=hasher.hash('Only-for-tests-123')))
    app=create_app(engine)
    with TestClient(app) as client:
        yield app,client
    engine.dispose()

def login(c,role='admin'):
    response=c.post('/api/auth/login',json={'username':role,'password':'Only-for-tests-123'})
    assert response.status_code==200,response.text
    return response.json()['csrf']

def action(c,csrf,kind,data,key=None):
    return c.post('/api/actions/'+kind,json=data,headers={'X-CSRF-Token':csrf,'Idempotency-Key':key or str(uuid.uuid4())})

def add_patient(c,csrf):
    r=action(c,csrf,'patient',{'name':'Test Patient','age':40,'phone':'9000000099','sex':'Female','concern':'Fictional test','consent':True})
    assert r.status_code==200,r.text
    return r.json()['id']

def add_plan(c,csrf,p):
    r=action(c,csrf,'assessment',{'patient':p,'history':'Test history','baseline':'Test baseline','fee':80000})
    assert r.status_code==200,r.text
    r=action(c,csrf,'plan',{'patient':p,'goal':'Test goal','baseline':'Test baseline','target':'Test target','frequency':'3/week','review':today()})
    assert r.status_code==200,r.text
    return r.json()['id']

def test_auth_csrf_logout_and_no_public_data(env):
    app,c=env
    assert c.get('/api/state').status_code==401
    assert c.post('/api/auth/login',json={'username':'admin','password':'wrong'}).status_code==401
    csrf=login(c)
    assert c.get('/api/auth/me').json()['user']['role']=='admin'
    assert c.post('/api/actions/bedReady',json={'bed':'B-01'},headers={'Idempotency-Key':str(uuid.uuid4())}).status_code==403
    assert c.post('/api/auth/logout',headers={'X-CSRF-Token':csrf}).status_code==200
    assert c.get('/api/state').status_code==401

def test_full_workflow_persistence_and_idempotency(env):
    app,c=env;csrf=login(c);p=add_patient(c,csrf);plan=add_plan(c,csrf,p)
    admission=action(c,csrf,'admit',{'patient':p,'bed':'B-01','start':today(),'rate':150000}).json()['id']
    r=action(c,csrf,'book',{'patient':p,'plan':plan,'date':today(),'time':'09:00','duration':45,'therapist':'therapist','room':'Therapy 1'})
    assert r.status_code==200,r.text
    a=r.json()['id']
    discharge={'patient':p,'admission':admission,'end':today(),'summary':'Test summary','followup':'Test followup'}
    assert action(c,csrf,'discharge',discharge).status_code==409
    data={'patient':p,'appointment':a,'subjective':'Report','objective':'Observed','treatment':'Performed','response':'Response','next':'Next','fee':60000}
    key=str(uuid.uuid4());r=action(c,csrf,'complete',data,key);assert r.status_code==200,r.text
    assert action(c,csrf,'complete',data,key).json()==r.json()
    assert action(c,csrf,'complete',data).status_code==409
    assert action(c,csrf,'complete',{**data,'fee':50000},key).status_code==409
    assert action(c,csrf,'discharge',discharge).status_code==200
    assert action(c,csrf,'discharge',discharge).status_code==409
    state=c.get('/api/state').json();assert state['beds'][0]['status']=='Cleaning'
    assert sum(x['amount'] for x in state['charges'])==290000
    assert action(c,csrf,'bedReady',{'bed':'B-01'}).status_code==200
    payment={'patient':p,'amount':290000,'method':'Cash','reference':''}
    key=str(uuid.uuid4());assert action(c,csrf,'pay',payment,key).status_code==200
    assert action(c,csrf,'pay',payment,key).status_code==200
    assert len(c.get('/api/state').json()['payments'])==1
    assert action(c,csrf,'closeDay',{'date':today(),'counted':290000}).status_code==200
    assert action(c,csrf,'pay',payment).status_code==409
    assert c.get('/api/state').json()['closes'][0]['variance']==0
    # New SQLAlchemy session and new app see committed records.
    with factory(app.state.engine)() as db:
        assert len(list(db.scalars(select(SessionNote))))==1
        assert len(list(db.scalars(select(Charge))))==3
    with TestClient(create_app(app.state.engine)) as fresh:
        login(fresh);assert fresh.get('/api/state').json()['patients'][0]['id']==p

def test_role_authorization_and_clinical_redaction(env):
    _,c=env;csrf=login(c);p=add_patient(c,csrf);add_plan(c,csrf,p)
    csrf=login(c,'accounts');state=c.get('/api/state').json()
    assert state['assessments']==[] and state['notes']==[] and 'concern' not in state['patients'][0]
    assert action(c,csrf,'assessment',{'patient':p,'history':'x','baseline':'y'}).status_code==403
    assert c.get('/api/audit').status_code==403
    csrf=login(c,'therapist');assert c.get('/api/state').json()['charges']==[]
    assert action(c,csrf,'pay',{'patient':p,'amount':100,'method':'Cash'}).status_code==403

def test_booking_conflict_and_admission_constraints(env):
    _,c=env;csrf=login(c);p=add_patient(c,csrf);plan=add_plan(c,csrf,p)
    data={'patient':p,'plan':plan,'date':today(),'time':'09:00','duration':45,'therapist':'therapist','room':'Therapy 1'}
    assert action(c,csrf,'book',data).status_code==200
    assert action(c,csrf,'book',{**data,'time':'09:15'}).status_code==409
    assert action(c,csrf,'book',{**data,'time':'09:45'}).status_code==200
    assert action(c,csrf,'admit',{'patient':p,'bed':'B-01','start':today(),'rate':100}).status_code==200
    assert action(c,csrf,'admit',{'patient':p,'bed':'B-02','start':today(),'rate':100}).status_code==409
    q=add_patient(c,csrf)
    assert action(c,csrf,'admit',{'patient':q,'bed':'B-01','start':today(),'rate':100}).status_code==409

def test_invalid_inputs_and_author_not_spoofable(env):
    _,c=env;csrf=login(c);p=add_patient(c,csrf)
    assert action(c,csrf,'assessment',{'patient':p,'history':'x','baseline':'y','clinician':'Someone else'}).status_code==422
    assert action(c,csrf,'assessment',{'patient':p,'history':'x','baseline':'y','pain':11}).status_code==422
    assert action(c,csrf,'pay',{'patient':p,'amount':-100,'method':'Cash'}).status_code==422
    assert action(c,csrf,'pay',{'patient':p,'amount':100,'method':'UPI'}).status_code==422
    assert action(c,csrf,'admit',{'patient':p,'bed':'B-01','start':'2099-01-01','rate':100}).status_code==409

def test_policy_must_be_confirmed(env):
    _,c=env;csrf=login(c);p=add_patient(c,csrf)
    assert action(c,csrf,'settings',{'name':'Centre','address':'','phone':'','bedPolicyConfirmed':False}).status_code==200
    assert action(c,csrf,'admit',{'patient':p,'bed':'B-01','start':today(),'rate':100}).status_code==409

def test_staff_creation_and_audit(env):
    _,c=env;csrf=login(c)
    r=action(c,csrf,'user',{'username':'new.therapist','name':'New Therapist','role':'therapist','password':'Test-only-password-123'})
    assert r.status_code==200,r.text
    assert any(x['action']=='user' for x in c.get('/api/audit').json())
    assert 'password_hash' not in str(c.get('/api/state').json())
    r=c.post('/api/auth/login',json={'username':'new.therapist','password':'Test-only-password-123'})
    assert r.status_code==200

def test_throttle_persists_failed_attempts(env):
    _,c=env
    for _ in range(10):assert c.post('/api/auth/login',json={'username':'admin','password':'wrong'}).status_code==401
    assert c.post('/api/auth/login',json={'username':'admin','password':'wrong'}).status_code==429

def test_postgresql_schema_compiles():
    from sqlalchemy import create_mock_engine
    from sqlalchemy.dialects import postgresql
    statements=[]
    mock=create_mock_engine('postgresql+psycopg://',lambda statement,*a,**kw:statements.append(str(statement.compile(dialect=postgresql.dialect()))))
    Base.metadata.create_all(mock)
    assert any('one_active_bed_stay' in x and 'WHERE' in x for x in statements)

def test_web_assets_security_headers_and_production_cookie(env,monkeypatch):
    app,c=env
    r=c.get('/');assert r.status_code==200
    assert '/assets/app.js' in r.text and 'core.js' not in r.text
    js=c.get('/assets/app.js');assert js.status_code==200
    assert 'localStorage' not in js.text
    assert "frame-ancestors 'none'" in r.headers['content-security-policy']
    monkeypatch.setenv('APP_ENV','production')
    with TestClient(create_app(app.state.engine),base_url='https://testserver') as secure:
        r=secure.post('/api/auth/login',json={'username':'admin','password':'Only-for-tests-123'})
        assert r.status_code==200
        assert 'Secure' in r.headers['set-cookie'] and 'HttpOnly' in r.headers['set-cookie']
        assert secure.get('/api/state').status_code==200
        assert secure.get('/api/docs').status_code==404

def completed_note(c,csrf):
    p=add_patient(c,csrf);plan=add_plan(c,csrf,p)
    a=action(c,csrf,'book',{'patient':p,'plan':plan,'date':today(),'time':'13:00','duration':45,'therapist':'therapist','room':'Therapy 1'}).json()['id']
    n=action(c,csrf,'complete',{'patient':p,'appointment':a,'subjective':'Original report','objective':'Observed','treatment':'Performed','response':'Response','next':'Next','fee':100}).json()['id']
    return p,n

def test_note_attestation_and_append_only_corrections(env):
    _,c=env;csrf=login(c);p,n=completed_note(c,csrf)
    payload={'patient':p,'note':n,'attest':True}
    assert action(c,csrf,'amendNote',{**payload,'reason':'Clarify wording','correction':'First correction'}).status_code==200
    key=str(uuid.uuid4());r=action(c,csrf,'signNote',payload,key);assert r.status_code==200,r.text
    assert action(c,csrf,'signNote',payload,key).json()==r.json()
    assert action(c,csrf,'signNote',payload).status_code==409
    assert action(c,csrf,'amendNote',{**payload,'reason':'Additional observation','correction':'Second correction'}).status_code==200
    state=c.get('/api/state').json()
    assert state['notes'][0]['subjective']=='Original report'
    assert len(state['amendments'])==2 and len(state['signoffs'])==1
    assert len(state['signoffs'][0]['content_hash'])==64
    csrf=login(c,'therapist')
    assert action(c,csrf,'amendNote',{**payload,'reason':'Wrong author attempt','correction':'Blocked'}).status_code==403
    csrf=login(c,'accounts');state=c.get('/api/state').json()
    assert state['notes']==[] and state['signoffs']==[] and state['amendments']==[]

def test_reopen_requires_admin_preserves_snapshot_and_allows_reclose(env):
    _,c=env;csrf=login(c);p=add_patient(c,csrf)
    assert action(c,csrf,'pay',{'patient':p,'amount':10000,'method':'Cash'}).status_code==200
    r=action(c,csrf,'closeDay',{'date':today(),'counted':9500});close=r.json()['id']
    csrf=login(c,'accounts')
    assert action(c,csrf,'reopenDay',{'close':close,'reason':'Late receipt'}).status_code==403
    csrf=login(c)
    assert action(c,csrf,'reopenDay',{'close':close,'reason':''}).status_code==422
    key=str(uuid.uuid4());r=action(c,csrf,'reopenDay',{'close':close,'reason':'Late receipt identified'},key)
    assert r.status_code==200,r.text
    assert action(c,csrf,'reopenDay',{'close':close,'reason':'Late receipt identified'},key).json()==r.json()
    assert action(c,csrf,'pay',{'patient':p,'amount':5000,'method':'Cash'}).status_code==200
    assert action(c,csrf,'closeDay',{'date':today(),'counted':15000}).status_code==200
    state=c.get('/api/state').json()
    assert state['closes'][0]['status']=='Closed' and state['closes'][0]['expected']==15000
    assert state['reopenings'][0]['snapshot']['counted']==9500
    assert state['reopenings'][0]['snapshot']['variance']==-500
    assert action(c,csrf,'pay',{'patient':p,'amount':100,'method':'Cash'}).status_code==409

def test_cannot_complete_future_session(env):
    from datetime import date,timedelta
    _,c=env;csrf=login(c);p=add_patient(c,csrf);plan=add_plan(c,csrf,p)
    tomorrow=(date.fromisoformat(today())+timedelta(days=1)).isoformat()
    a=action(c,csrf,'book',{'patient':p,'plan':plan,'date':tomorrow,'time':'09:00','duration':45,'therapist':'therapist','room':'Therapy 1'}).json()['id']
    r=action(c,csrf,'complete',{'patient':p,'appointment':a,'subjective':'Report','objective':'Observed','treatment':'Performed','response':'Response','next':'Next','fee':100})
    assert r.status_code==409
    assert c.get('/api/state').json()['notes']==[]

def test_v02_upgrade_preserves_existing_day_close(tmp_path,monkeypatch):
    from alembic.config import Config
    from alembic import command
    from sqlalchemy import text
    from pathlib import Path
    from app.models import DayClose
    url='sqlite:///'+str(tmp_path/'upgrade.sqlite')
    monkeypatch.setenv('DATABASE_URL',url)
    config=Config(str(Path(__file__).resolve().parents[1]/'alembic.ini'))
    command.upgrade(config,'344acd8ba226')
    engine=make_engine(url)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users(id,username,name,role,password_hash,active) VALUES ('old-user','old.admin','Old Admin','admin','unused-test-record',1)"))
        conn.execute(text("INSERT INTO day_closes(id,date,counted,expected,variance,notes,author) VALUES ('old-close','2026-01-01',9500,10000,-500,'Original close','old-user')"))
    command.upgrade(config,'head')
    with factory(engine)() as db:
        close=db.get(DayClose,'old-close')
        assert close.status=='Closed' and close.counted==9500 and close.notes=='Original close'
    command.check(config)
    engine.dispose()
