import os
os.environ['APP_ENV'] = 'test'
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.database import make_engine, factory
from app.models import Base, User, Settings, Bed, Patient, SessionNote, PatientAssignment, WardAssignment, NursingObservation, NursingTask, ShiftHandover, Audit
from app.security import hasher
from app.main import create_app
from app.services import today

@pytest.fixture
def env(tmp_path):
    engine = make_engine('sqlite:///' + str(tmp_path / 'test_staff.sqlite'))
    Base.metadata.create_all(engine)
    with factory(engine)() as db, db.begin():
        db.add(Settings(id=1, data={'name': 'Test Centre', 'address': 'Test', 'phone': 'Test', 'bedPolicyConfirmed': True}))
        for i in range(1, 21):
            db.add(Bed(id=f'B-{i:02d}', room='Rehab ward A' if i <= 10 else 'Rehab ward B', status='Ready'))
        # Create initial users
        db.add(User(id='admin1', username='admin1', name='Admin One', role='admin', password_hash=hasher.hash('AdminPass-1234'), active=True))
        db.add(User(id='cl1', username='cl1', name='Dr Lead', role='clinical_lead', password_hash=hasher.hash('LeadPass-1234'), active=True))
        db.add(User(id='th1', username='th1', name='Therapist One', role='therapist', password_hash=hasher.hash('Therapist-1234'), active=True))
        db.add(User(id='th2', username='th2', name='Therapist Two', role='therapist', password_hash=hasher.hash('Therapist-5678'), active=True))
        db.add(User(id='nu1', username='nu1', name='Nurse One', role='nurse', password_hash=hasher.hash('NursePass-1234'), active=True))
        db.add(User(id='rec1', username='rec1', name='Reception One', role='reception', password_hash=hasher.hash('ReceptPass-1234'), active=True))
        db.add(User(id='acc1', username='acc1', name='Accounts One', role='accounts', password_hash=hasher.hash('AccountPass-1234'), active=True))
        # User with must_change_password
        db.add(User(id='temp_user', username='temp_user', name='Temp User', role='therapist', password_hash=hasher.hash('TempPass-12345'), active=True, must_change_password=True))

    app = create_app(engine)
    with TestClient(app) as client:
        yield app, client
    engine.dispose()

def make_client(app, username, password):
    c = TestClient(app)
    r = c.post('/api/auth/login', json={'username': username, 'password': password})
    assert r.status_code == 200, r.text
    return c, r.json()['csrf']

def action(c, csrf, kind, data, key=None):
    return c.post('/api/actions/' + kind, json=data, headers={'X-CSRF-Token': csrf, 'Idempotency-Key': key or str(uuid.uuid4())})

def test_first_login_forced_password_change(env):
    app, _ = env
    c, csrf = make_client(app, 'temp_user', 'TempPass-12345')
    me = c.get('/api/auth/me').json()
    assert me['user']['must_change_password'] is True

    # Blocked from performing normal actions
    r = action(c, csrf, 'book', {'patient': 'p1', 'plan': 'pl1', 'date': today(), 'time': '10:00', 'duration': 30, 'therapist': 'th1', 'room': 'Therapy 1'})
    assert r.status_code == 403
    assert 'Password change required' in r.text

    # Complete firstLoginPassword
    r = action(c, csrf, 'firstLoginPassword', {'new_password': 'BrandNewPassword-1234'})
    assert r.status_code == 200, r.text

    # Next login with new password succeeds and must_change_password is False
    new_c, _ = make_client(app, 'temp_user', 'BrandNewPassword-1234')
    me = new_c.get('/api/auth/me').json()
    assert me['user']['must_change_password'] is False

def test_self_service_change_password_and_verification(env):
    app, _ = env
    c, csrf = make_client(app, 'th1', 'Therapist-1234')

    # Wrong current password fails with 400
    r = action(c, csrf, 'changePassword', {'current_password': 'WrongPassword12', 'new_password': 'UpdatedPassword-1234'})
    assert r.status_code == 400
    assert 'Current password is incorrect.' in r.text

    # Correct current password succeeds
    r = action(c, csrf, 'changePassword', {'current_password': 'Therapist-1234', 'new_password': 'UpdatedPassword-1234'})
    assert r.status_code == 200, r.text

    # Verify old password no longer works and new password works
    fresh_c = TestClient(app)
    assert fresh_c.post('/api/auth/login', json={'username': 'th1', 'password': 'Therapist-1234'}).status_code == 401
    assert fresh_c.post('/api/auth/login', json={'username': 'th1', 'password': 'UpdatedPassword-1234'}).status_code == 200

def test_last_active_admin_protection(env):
    app, _ = env
    admin_c, admin_csrf = make_client(app, 'admin1', 'AdminPass-1234')

    # Attempting to deactivate only admin is blocked
    r = action(admin_c, admin_csrf, 'userUpdate', {'user_id': 'admin1', 'active': False})
    assert r.status_code == 409
    assert 'Cannot deactivate or demote the last active administrator' in r.text

    # Attempting to demote only admin is blocked
    r = action(admin_c, admin_csrf, 'userUpdate', {'user_id': 'admin1', 'role': 'reception'})
    assert r.status_code == 409
    assert 'Cannot deactivate or demote the last active administrator' in r.text

    # Create second admin
    action(admin_c, admin_csrf, 'user', {'username': 'admin2', 'name': 'Admin Two', 'role': 'admin', 'password': 'SecondAdminPass-1234', 'must_change_password': False})

    # Now deactivating admin1 succeeds because admin2 is active
    r = action(admin_c, admin_csrf, 'userUpdate', {'user_id': 'admin1', 'active': False})
    assert r.status_code == 200

def test_session_revocation_on_admin_reset_and_manual_revoke(env):
    app, _ = env
    # Login as th2 on its own client
    th2_c, th2_csrf = make_client(app, 'th2', 'Therapist-5678')
    assert th2_c.get('/api/state').status_code == 200

    # Admin initiates reset on admin's client
    admin_c, admin_csrf = make_client(app, 'admin1', 'AdminPass-1234')
    r = action(admin_c, admin_csrf, 'userResetPassword', {'user_id': 'th2', 'new_password': 'ResetPass-123456', 'must_change_password': True})
    assert r.status_code == 200

    # th2 session is now invalid (revoked)
    assert th2_c.get('/api/state').status_code == 401

    # th2 logs in with new password and is flagged must_change_password
    new_th2_c, _ = make_client(app, 'th2', 'ResetPass-123456')
    assert new_th2_c.get('/api/auth/me').json()['user']['must_change_password'] is True

def test_admin_cannot_perform_clinical_actions(env):
    app, _ = env
    admin_c, admin_csrf = make_client(app, 'admin1', 'AdminPass-1234')
    # Admin can register patient
    r = action(admin_c, admin_csrf, 'patient', {'name': 'Clinical Test Pt', 'age': 45, 'phone': '9888877771', 'sex': 'Male', 'concern': 'Knee pain', 'consent': True, 'referral_source': 'Self / Walk-in'})
    assert r.status_code == 200
    pt_id = r.json()['id']

    # Admin CANNOT perform assessment
    r = action(admin_c, admin_csrf, 'assessment', {'patient': pt_id, 'history': 'H', 'baseline': 'B'})
    assert r.status_code == 403

    # Admin CANNOT create plan
    r = action(admin_c, admin_csrf, 'plan', {'patient': pt_id, 'goal': 'G', 'baseline': 'B', 'target': 'T', 'frequency': '1x', 'review': today()})
    assert r.status_code == 403

    # Admin CANNOT discharge
    r = action(admin_c, admin_csrf, 'discharge', {'patient': pt_id, 'admission': 'adm1', 'end': today(), 'summary': 'S', 'followup': 'F'})
    assert r.status_code == 403

    # Audit records access_denied
    audit_logs = admin_c.get('/api/audit').json()
    assert any(l['action'] == 'access_denied' for l in audit_logs)

def test_therapist_assigned_patient_scoping(env):
    app, _ = env
    rec_c, rec_csrf = make_client(app, 'rec1', 'ReceptPass-1234')
    r1 = action(rec_c, rec_csrf, 'patient', {'name': 'Patient Assigned', 'age': 30, 'phone': '9111111111', 'sex': 'Female', 'concern': 'Neck strain', 'consent': True, 'referral_source': 'Self / Walk-in'})
    p_assigned = r1.json()['id']

    r2 = action(rec_c, rec_csrf, 'patient', {'name': 'Patient Unassigned', 'age': 50, 'phone': '9222222222', 'sex': 'Male', 'concern': 'Back pain', 'consent': True, 'referral_source': 'Self / Walk-in'})
    p_unassigned = r2.json()['id']

    # Clinical lead assigns p_assigned to th1
    cl_c, cl_csrf = make_client(app, 'cl1', 'LeadPass-1234')
    action(cl_c, cl_csrf, 'assignPatient', {'patient': p_assigned, 'staff': 'th1', 'role': 'therapist', 'start_date': today()})

    # Therapist 1 logs in
    th_c, _ = make_client(app, 'th1', 'Therapist-1234')
    state = th_c.get('/api/state').json()
    patient_ids = [p['id'] for p in state['patients']]
    assert p_assigned in patient_ids
    assert p_unassigned not in patient_ids

def test_clinical_admission_data_redaction(env):
    app, _ = env
    rec_c, rec_csrf = make_client(app, 'rec1', 'ReceptPass-1234')
    p = action(rec_c, rec_csrf, 'patient', {'name': 'Redaction Patient', 'age': 35, 'phone': '9333333333', 'sex': 'Female', 'concern': 'Post stroke', 'consent': True, 'referral_source': 'Self / Walk-in'}).json()['id']

    adm_id = action(rec_c, rec_csrf, 'admit', {'patient': p, 'bed': 'B-01', 'start': today(), 'rate': 100000}).json()['id']

    # Clinical Lead discharges patient with sensitive clinical summary
    cl_c, cl_csrf = make_client(app, 'cl1', 'LeadPass-1234')
    r = action(cl_c, cl_csrf, 'discharge', {
        'patient': p,
        'admission': adm_id,
        'end': today(),
        'summary': 'Confidential clinical discharge details: Neuro recovery 75%',
        'followup': 'Follow up with neurologist and daily gait exercises'
    })
    assert r.status_code == 200, r.text

    # Clinical Lead sees clinical summary
    cl_state = cl_c.get('/api/state').json()
    cl_adm = next(a for a in cl_state['admissions'] if a['id'] == adm_id)
    assert 'summary' in cl_adm and 'Confidential' in cl_adm['summary']

    # Non-clinical roles (admin, reception, accounts) MUST have summary and followup redacted
    for role, pwd in [('admin1', 'AdminPass-1234'), ('rec1', 'ReceptPass-1234'), ('acc1', 'AccountPass-1234')]:
        role_c, _ = make_client(app, role, pwd)
        state = role_c.get('/api/state').json()
        role_adm = next((a for a in state['admissions'] if a['id'] == adm_id), None)
        if role_adm:
            assert 'summary' not in role_adm
            assert 'followup' not in role_adm
            assert 'dischargedBy' not in role_adm

def test_nurse_workspace_scoping_observations_and_handovers(env):
    app, _ = env
    admin_c, admin_csrf = make_client(app, 'admin1', 'AdminPass-1234')
    rec_c, rec_csrf = make_client(app, 'rec1', 'ReceptPass-1234')

    # Assign nu1 to Rehab ward A
    action(admin_c, admin_csrf, 'assignWard', {'staff': 'nu1', 'ward': 'Rehab ward A', 'start_date': today()})

    # Admit patient into Rehab ward A (B-01)
    p_ward_a = action(rec_c, rec_csrf, 'patient', {'name': 'Ward A Patient', 'age': 60, 'phone': '9444444441', 'sex': 'Male', 'concern': 'Rehab', 'consent': True, 'referral_source': 'Self / Walk-in'}).json()['id']
    action(rec_c, rec_csrf, 'admit', {'patient': p_ward_a, 'bed': 'B-01', 'start': today(), 'rate': 50000})

    # Admit patient into Rehab ward B (B-11)
    p_ward_b = action(rec_c, rec_csrf, 'patient', {'name': 'Ward B Patient', 'age': 65, 'phone': '9444444442', 'sex': 'Female', 'concern': 'Rehab', 'consent': True, 'referral_source': 'Self / Walk-in'}).json()['id']
    action(rec_c, rec_csrf, 'admit', {'patient': p_ward_b, 'bed': 'B-11', 'start': today(), 'rate': 50000})

    # Nurse 1 logs in
    nu_c, nu_csrf = make_client(app, 'nu1', 'NursePass-1234')
    nu_state = nu_c.get('/api/state').json()
    assert 'Rehab ward A' in nu_state['assignedWards']
    patient_ids = [p['id'] for p in nu_state['patients']]
    assert p_ward_a in patient_ids
    assert p_ward_b not in patient_ids

    # Nurse logs observations
    obs_r = action(nu_c, nu_csrf, 'nursingObservation', {
        'patient': p_ward_a,
        'blood_pressure': '125/82',
        'pulse': 72,
        'temperature': 98.6,
        'resp_rate': 18,
        'spo2': 98,
        'pain_score': 2.5,
        'notes': 'Patient alert, oriented, vitals stable',
        'precautions': 'Fall risk assistance required'
    })
    assert obs_r.status_code == 200, obs_r.text

    # Nurse creates task
    task_r = action(nu_c, nu_csrf, 'nursingTaskCreate', {
        'patient': p_ward_a,
        'ward': 'Rehab ward A',
        'description': 'Check morning BP and mobility support',
        'due_date': today(),
        'shift': 'Morning'
    })
    assert task_r.status_code == 200, task_r.text
    task_id = task_r.json()['id']

    # Nurse completes task
    complete_r = action(nu_c, nu_csrf, 'nursingTaskComplete', {
        'task_id': task_id,
        'status': 'Completed',
        'notes': 'BP verified normal, assisted to gym'
    })
    assert complete_r.status_code == 200

    # Nurse submits shift handover
    handover_r = action(nu_c, nu_csrf, 'shiftHandoverCreate', {
        'ward': 'Rehab ward A',
        'shift': 'Morning',
        'date': today(),
        'summary': 'All morning tasks completed, patient in B-01 responding well.'
    })
    assert handover_r.status_code == 200
    handover_id = handover_r.json()['id']

    # Incoming nurse acknowledges handover
    ack_r = action(nu_c, nu_csrf, 'shiftHandoverAck', {'handover_id': handover_id})
    assert ack_r.status_code == 200

    # Nurse cannot do physiotherapy note completion or payment
    assert action(nu_c, nu_csrf, 'complete', {'patient': p_ward_a, 'appointment': 'a1', 'subjective': 'S', 'objective': 'O', 'treatment': 'T', 'response': 'R', 'next': 'N', 'fee': 0}).status_code == 403
    assert action(nu_c, nu_csrf, 'pay', {'patient': p_ward_a, 'amount': 500, 'method': 'Cash'}).status_code == 403
