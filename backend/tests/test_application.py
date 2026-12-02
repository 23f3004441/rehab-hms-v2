import os
os.environ['APP_ENV'] = 'test'
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.database import make_engine, factory
from app.models import Base, User, Settings, Bed, Patient, SessionNote, Charge, Command
from app.security import hasher
from app.main import create_app
from pathlib import Path
from alembic import command
from alembic.config import Config
from app.services import today, ensure_default_roles

TEST_PASSWORD_HASH = '$argon2id$v=19$m=65536,t=3,p=4$nZrSC0RrvB8jRSm3rR42Kw$h1MR8sOOYIgFiuPS+yN+Ji+nXIIRDvYRJReFYjG2d0U'


def _stamp_test_db_head(db_path):
    repo_root = Path(__file__).resolve().parents[2]
    db_url = f'sqlite:///{Path(db_path).resolve().as_posix()}'
    cfg = Config(str(repo_root / 'alembic.ini'))
    cfg.set_main_option('script_location', str(repo_root / 'alembic'))
    cfg.set_main_option('sqlalchemy.url', db_url)
    command.stamp(cfg, 'head')


@pytest.fixture
def env(tmp_path):
    db_path = tmp_path / 'test.sqlite'
    engine = make_engine('sqlite:///' + str(db_path))
    Base.metadata.create_all(engine)
    _stamp_test_db_head(db_path)
    with factory(engine)() as db, db.begin():
        ensure_default_roles(db)
        db.add(Settings(id=1, data={'name': 'Test Centre', 'address': 'Test', 'phone': 'Test', 'bedPolicyConfirmed': True}))
        for i in range(1, 21):
            db.add(Bed(id=f'B-{i:02d}', room='Ward', status='Ready'))
        for role in ['admin', 'clinical_lead', 'therapist', 'nurse', 'accounts', 'reception']:
            db.add(User(id=role, username=role, name=role.title(), role=role, password_hash=TEST_PASSWORD_HASH, active=True))
    app = create_app(engine)
    with TestClient(app) as client:
        yield app, client
    engine.dispose()

def make_client(app, role='admin', password='Only-for-tests-123'):
    c = TestClient(app)
    r = c.post('/api/auth/login', json={'username': role, 'password': password})
    assert r.status_code == 200, r.text
    return c, r.json()['csrf']

def action(c, csrf, kind, data, key=None):
    return c.post('/api/actions/' + kind, json=data, headers={'X-CSRF-Token': csrf, 'Idempotency-Key': key or str(uuid.uuid4())})

def add_patient(c, csrf):
    r = action(c, csrf, 'patient', {'name': 'Test Patient', 'age': 40, 'phone': '9000000099', 'sex': 'Female', 'concern': 'Fictional test', 'consent': True, 'referral_source': 'Self / Walk-in'})
    assert r.status_code == 200, r.text
    return r.json()['id']

def add_plan(c, csrf, p):
    r = action(c, csrf, 'assessment', {'patient': p, 'history': 'Test history', 'baseline': 'Test baseline', 'fee': 80000})
    assert r.status_code == 200, r.text
    r = action(c, csrf, 'plan', {'patient': p, 'goal': 'Test goal', 'baseline': 'Test baseline', 'target': 'Test target', 'frequency': '3/week', 'review': today()})
    assert r.status_code == 200, r.text
    return r.json()['id']

def test_auth_csrf_logout_and_no_public_data(env):
    app, c = env
    assert c.get('/api/state').status_code == 401
    assert c.post('/api/auth/login', json={'username': 'admin', 'password': 'wrong'}).status_code == 401
    adm_c, csrf = make_client(app, 'admin')
    assert adm_c.get('/api/auth/me').json()['user']['role'] == 'admin'
    assert adm_c.post('/api/actions/bedReady', json={'bed': 'B-01'}, headers={'Idempotency-Key': str(uuid.uuid4())}).status_code == 403
    assert adm_c.post('/api/auth/logout', headers={'X-CSRF-Token': csrf}).status_code == 200
    assert adm_c.get('/api/state').status_code == 401

def test_full_workflow_persistence_and_idempotency(env):
    app, _ = env
    # Reception registers patient
    rec_c, r_csrf = make_client(app, 'reception')
    p = add_patient(rec_c, r_csrf)

    # Clinical Lead performs assessment & plan, assigns therapist
    cl_c, cl_csrf = make_client(app, 'clinical_lead')
    plan = add_plan(cl_c, cl_csrf, p)
    action(cl_c, cl_csrf, 'assignPatient', {'patient': p, 'staff': 'therapist', 'role': 'therapist', 'start_date': today()})

    # Reception admits patient to bed B-01
    r = action(rec_c, r_csrf, 'admit', {'patient': p, 'bed': 'B-01', 'start': today(), 'rate': 150000})
    assert r.status_code == 200, r.text
    admission = r.json()['id']

    # Book session
    r = action(rec_c, r_csrf, 'book', {'patient': p, 'plan': plan, 'date': today(), 'time': '09:00', 'duration': 45, 'therapist': 'therapist', 'room': 'Therapy 1'})
    assert r.status_code == 200, r.text
    a = r.json()['id']

    # Early discharge is blocked while appointment is open
    discharge = {'patient': p, 'admission': admission, 'end': today(), 'summary': 'Test summary', 'followup': 'Test followup'}
    assert action(cl_c, cl_csrf, 'discharge', discharge).status_code == 409

    # Therapist documents session
    th_c, t_csrf = make_client(app, 'therapist')
    data = {'patient': p, 'appointment': a, 'subjective': 'Report', 'objective': 'Observed', 'treatment': 'Performed', 'response': 'Response', 'next': 'Next', 'home': 'Exercises', 'fee': 60000}
    key = str(uuid.uuid4())
    r = action(th_c, t_csrf, 'complete', data, key)
    assert r.status_code == 200, r.text
    assert action(th_c, t_csrf, 'complete', data, key).json() == r.json()
    assert action(th_c, t_csrf, 'complete', data).status_code == 409
    assert action(th_c, t_csrf, 'complete', {**data, 'fee': 50000}, key).status_code == 409

    # Clinical discharge performed by Clinical Lead
    assert action(cl_c, cl_csrf, 'discharge', discharge).status_code == 200
    assert action(cl_c, cl_csrf, 'discharge', discharge).status_code == 409

    # Reception checks bed status
    state = rec_c.get('/api/state').json()
    assert state['beds'][0]['status'] == 'Cleaning'
    assert action(rec_c, r_csrf, 'bedReady', {'bed': 'B-01'}).status_code == 200

    # Accounts sees charges and receives payment
    acc_c, acc_csrf = make_client(app, 'accounts')
    acc_state = acc_c.get('/api/state').json()
    assert sum(x['amount'] for x in acc_state['charges']) == 290000
    payment = {'patient': p, 'amount': 290000, 'method': 'Cash', 'reference': ''}
    key = str(uuid.uuid4())
    assert action(acc_c, acc_csrf, 'pay', payment, key).status_code == 200
    assert action(acc_c, acc_csrf, 'pay', payment, key).status_code == 200
    assert len(acc_c.get('/api/state').json()['payments']) == 1

    # Day close
    assert action(acc_c, acc_csrf, 'closeDay', {'date': today(), 'counted': 290000}).status_code == 200
    assert action(acc_c, acc_csrf, 'pay', payment).status_code == 409
    assert acc_c.get('/api/state').json()['closes'][0]['variance'] == 0

    # Verifying SQLAlchemy persistence
    with factory(app.state.engine)() as db:
        assert len(list(db.scalars(select(SessionNote)))) == 1
        assert len(list(db.scalars(select(Charge)))) == 3
    fresh_c, _ = make_client(create_app(app.state.engine), 'admin')
    assert fresh_c.get('/api/state').json()['patients'][0]['id'] == p

def test_role_authorization_and_clinical_redaction(env):
    app, _ = env
    rec_c, r_csrf = make_client(app, 'reception')
    p = add_patient(rec_c, r_csrf)
    cl_c, cl_csrf = make_client(app, 'clinical_lead')
    add_plan(cl_c, cl_csrf, p)

    # Accounts role: clinical histories, assessments, notes are completely omitted
    acc_c, acc_csrf = make_client(app, 'accounts')
    state = acc_c.get('/api/state').json()
    assert state['assessments'] == [] and state['notes'] == [] and 'concern' not in state['patients'][0]
    assert action(acc_c, acc_csrf, 'assessment', {'patient': p, 'history': 'x', 'baseline': 'y'}).status_code == 403
    assert acc_c.get('/api/audit').status_code == 403

    # Therapist: financial records are restricted
    th_c, th_csrf = make_client(app, 'therapist')
    assert th_c.get('/api/state').json()['charges'] == []
    assert action(th_c, th_csrf, 'pay', {'patient': p, 'amount': 100, 'method': 'Cash'}).status_code == 403

def test_booking_conflict_and_admission_constraints(env):
    app, _ = env
    rec_c, r_csrf = make_client(app, 'reception')
    p = add_patient(rec_c, r_csrf)
    cl_c, cl_csrf = make_client(app, 'clinical_lead')
    plan = add_plan(cl_c, cl_csrf, p)

    data = {'patient': p, 'plan': plan, 'date': today(), 'time': '09:00', 'duration': 45, 'therapist': 'therapist', 'room': 'Therapy 1'}
    assert action(rec_c, r_csrf, 'book', data).status_code == 200
    assert action(rec_c, r_csrf, 'book', {**data, 'time': '09:15'}).status_code == 409
    assert action(rec_c, r_csrf, 'book', {**data, 'time': '09:45'}).status_code == 200
    assert action(rec_c, r_csrf, 'admit', {'patient': p, 'bed': 'B-01', 'start': today(), 'rate': 100}).status_code == 200
    assert action(rec_c, r_csrf, 'admit', {'patient': p, 'bed': 'B-02', 'start': today(), 'rate': 100}).status_code == 409
    q = add_patient(rec_c, r_csrf)
    assert action(rec_c, r_csrf, 'admit', {'patient': q, 'bed': 'B-01', 'start': today(), 'rate': 100}).status_code == 409

def test_invalid_inputs_and_author_not_spoofable(env):
    app, _ = env
    rec_c, rec_csrf = make_client(app, 'reception')
    p = add_patient(rec_c, rec_csrf)
    cl_c, cl_csrf = make_client(app, 'clinical_lead')
    assert action(cl_c, cl_csrf, 'assessment', {'patient': p, 'history': 'x', 'baseline': 'y', 'clinician': 'Someone else'}).status_code == 422
    assert action(cl_c, cl_csrf, 'assessment', {'patient': p, 'history': 'x', 'baseline': 'y', 'pain': 11}).status_code == 422
    acc_c, acc_csrf = make_client(app, 'accounts')
    assert action(acc_c, acc_csrf, 'pay', {'patient': p, 'amount': -100, 'method': 'Cash'}).status_code == 422
    assert action(acc_c, acc_csrf, 'pay', {'patient': p, 'amount': 100, 'method': 'UPI'}).status_code == 422
    assert action(rec_c, rec_csrf, 'admit', {'patient': p, 'bed': 'B-01', 'start': '2099-01-01', 'rate': 100}).status_code == 409

def test_policy_must_be_confirmed(env):
    app, _ = env
    adm_c, adm_csrf = make_client(app, 'admin')
    rec_c, rec_csrf = make_client(app, 'reception')
    p = add_patient(rec_c, rec_csrf)
    assert action(adm_c, adm_csrf, 'settings', {'name': 'Centre', 'address': '', 'phone': '', 'bedPolicyConfirmed': False}).status_code == 200
    assert action(rec_c, rec_csrf, 'admit', {'patient': p, 'bed': 'B-01', 'start': today(), 'rate': 100}).status_code == 409

def test_staff_creation_and_audit(env):
    app, _ = env
    adm_c, csrf = make_client(app, 'admin')
    r = action(adm_c, csrf, 'user', {'username': 'new.therapist', 'name': 'New Therapist', 'role': 'therapist', 'password': 'Test-only-password-123'})
    assert r.status_code == 200, r.text
    assert any(x['action'] == 'user' for x in adm_c.get('/api/audit').json())
    assert 'password_hash' not in str(adm_c.get('/api/state').json())
    new_c, _ = make_client(app, 'new.therapist', 'Test-only-password-123')
    assert new_c.get('/api/auth/me').status_code == 200

def test_throttle_persists_failed_attempts(env):
    _, c = env
    for _ in range(10):
        assert c.post('/api/auth/login', json={'username': 'admin', 'password': 'wrong'}).status_code == 401
    assert c.post('/api/auth/login', json={'username': 'admin', 'password': 'wrong'}).status_code == 429

def test_postgresql_schema_compiles():
    from sqlalchemy import create_mock_engine
    from sqlalchemy.dialects import postgresql
    statements = []
    mock = create_mock_engine('postgresql+psycopg://', lambda statement, *a, **kw: statements.append(str(statement.compile(dialect=postgresql.dialect()))))
    Base.metadata.create_all(mock)
    assert any('one_active_bed_stay' in x and 'WHERE' in x for x in statements)

def test_web_assets_security_headers_and_production_cookie(env, monkeypatch):
    app, c = env
    r = c.get('/')
    assert r.status_code == 200
    assert '/assets/app.js' in r.text and 'core.js' not in r.text
    js = c.get('/assets/app.js')
    assert js.status_code == 200
    assert 'localStorage' not in js.text
    assert "frame-ancestors 'none'" in r.headers['content-security-policy']
    monkeypatch.setenv('APP_ENV', 'production')
    with TestClient(create_app(app.state.engine), base_url='https://testserver') as secure:
        r = secure.post('/api/auth/login', json={'username': 'admin', 'password': 'Only-for-tests-123'})
        assert r.status_code == 200
        assert 'Secure' in r.headers['set-cookie'] and 'HttpOnly' in r.headers['set-cookie']
        assert secure.get('/api/state').status_code == 200
        assert secure.get('/api/docs').status_code == 404

def test_note_attestation_and_append_only_corrections(env):
    app, _ = env
    rec_c, r_csrf = make_client(app, 'reception')
    p = add_patient(rec_c, r_csrf)
    cl_c, cl_csrf = make_client(app, 'clinical_lead')
    plan = add_plan(cl_c, cl_csrf, p)
    action(cl_c, cl_csrf, 'assignPatient', {'patient': p, 'staff': 'therapist', 'role': 'therapist', 'start_date': today()})

    a = action(rec_c, r_csrf, 'book', {'patient': p, 'plan': plan, 'date': today(), 'time': '13:00', 'duration': 45, 'therapist': 'therapist', 'room': 'Therapy 1'}).json()['id']

    th_c, t_csrf = make_client(app, 'therapist')
    n = action(th_c, t_csrf, 'complete', {'patient': p, 'appointment': a, 'subjective': 'Original report', 'objective': 'Observed', 'treatment': 'Performed', 'response': 'Response', 'next': 'Next', 'home': 'Exercises', 'fee': 100}).json()['id']

    payload = {'patient': p, 'note': n, 'attest': True}
    assert action(th_c, t_csrf, 'amendNote', {**payload, 'reason': 'Clarify wording', 'correction': 'First correction'}).status_code == 200
    key = str(uuid.uuid4())
    r = action(th_c, t_csrf, 'signNote', payload, key)
    assert r.status_code == 200, r.text
    assert action(th_c, t_csrf, 'signNote', payload, key).json() == r.json()
    assert action(th_c, t_csrf, 'signNote', payload).status_code == 409
    assert action(th_c, t_csrf, 'amendNote', {**payload, 'reason': 'Additional observation', 'correction': 'Second correction'}).status_code == 200
    state = th_c.get('/api/state').json()
    assert state['notes'][0]['subjective'] == 'Original report'
    assert len(state['amendments']) == 2 and len(state['signoffs']) == 1
    assert len(state['signoffs'][0]['content_hash']) == 64

    # Another user cannot amend note authored by therapist
    assert action(cl_c, cl_csrf, 'amendNote', {**payload, 'reason': 'Wrong author attempt', 'correction': 'Blocked'}).status_code == 403

    acc_c, _ = make_client(app, 'accounts')
    state = acc_c.get('/api/state').json()
    assert state['notes'] == [] and state['signoffs'] == [] and state['amendments'] == []

def test_reopen_requires_admin_preserves_snapshot_and_allows_reclose(env):
    app, _ = env
    rec_c, r_csrf = make_client(app, 'reception')
    p = add_patient(rec_c, r_csrf)

    acc_c, acc_csrf = make_client(app, 'accounts')
    assert action(acc_c, acc_csrf, 'pay', {'patient': p, 'amount': 10000, 'method': 'Cash'}).status_code == 200
    r = action(acc_c, acc_csrf, 'closeDay', {'date': today(), 'counted': 9500})
    close = r.json()['id']
    assert action(acc_c, acc_csrf, 'reopenDay', {'close': close, 'reason': 'Late receipt'}).status_code == 403

    adm_c, adm_csrf = make_client(app, 'admin')
    assert action(adm_c, adm_csrf, 'reopenDay', {'close': close, 'reason': ''}).status_code == 422
    key = str(uuid.uuid4())
    r = action(adm_c, adm_csrf, 'reopenDay', {'close': close, 'reason': 'Late receipt identified'}, key)
    assert r.status_code == 200, r.text
    assert action(adm_c, adm_csrf, 'reopenDay', {'close': close, 'reason': 'Late receipt identified'}, key).json() == r.json()
    assert action(acc_c, acc_csrf, 'pay', {'patient': p, 'amount': 5000, 'method': 'Cash'}).status_code == 200
    assert action(acc_c, acc_csrf, 'closeDay', {'date': today(), 'counted': 15000}).status_code == 200
    state = acc_c.get('/api/state').json()
    assert state['closes'][0]['status'] == 'Closed' and state['closes'][0]['expected'] == 15000
    assert state['reopenings'][0]['snapshot']['counted'] == 9500
    assert state['reopenings'][0]['snapshot']['variance'] == -500
    assert action(acc_c, acc_csrf, 'pay', {'patient': p, 'amount': 100, 'method': 'Cash'}).status_code == 409

def test_cannot_complete_future_session(env):
    from datetime import date, timedelta
    app, _ = env
    rec_c, r_csrf = make_client(app, 'reception')
    p = add_patient(rec_c, r_csrf)
    cl_c, cl_csrf = make_client(app, 'clinical_lead')
    plan = add_plan(cl_c, cl_csrf, p)
    action(cl_c, cl_csrf, 'assignPatient', {'patient': p, 'staff': 'therapist', 'role': 'therapist', 'start_date': today()})

    tomorrow = (date.fromisoformat(today()) + timedelta(days=1)).isoformat()
    a = action(rec_c, r_csrf, 'book', {'patient': p, 'plan': plan, 'date': tomorrow, 'time': '09:00', 'duration': 45, 'therapist': 'therapist', 'room': 'Therapy 1'}).json()['id']

    th_c, t_csrf = make_client(app, 'therapist')
    r = action(th_c, t_csrf, 'complete', {'patient': p, 'appointment': a, 'subjective': 'Report', 'objective': 'Observed', 'treatment': 'Performed', 'response': 'Response', 'next': 'Next', 'home': 'Exercises', 'fee': 100})
    assert r.status_code == 409
    assert th_c.get('/api/state').json()['notes'] == []
