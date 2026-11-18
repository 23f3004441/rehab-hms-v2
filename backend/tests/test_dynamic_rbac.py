import os
os.environ['APP_ENV'] = 'test'
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.database import make_engine, factory
from app.models import Base, User, Settings, Bed, RoleDefinition, Audit, Patient
from app.security import hasher
from app.main import create_app
from app.services import DEFAULT_ROLES, ensure_default_roles

@pytest.fixture
def rbac_env(tmp_path):
    engine = make_engine('sqlite:///' + str(tmp_path / 'test_rbac.sqlite'))
    Base.metadata.create_all(engine)
    with factory(engine)() as db, db.begin():
        db.add(Settings(id=1, data={'name': 'Rehab HMS Test Centre', 'bedPolicyConfirmed': True}))
        for i in range(1, 5):
            db.add(Bed(id=f'B-{i:02d}', room='Ward A', status='Ready'))
        ensure_default_roles(db)
        
        # Seed test users for all roles
        db.add(User(id='u-super', username='superadmin', name='Super Admin', role='super_admin', password_hash=hasher.hash('Pass123!'), active=True))
        db.add(User(id='u-admin', username='admin', name='Admin One', role='admin', password_hash=hasher.hash('Pass123!'), active=True))
        db.add(User(id='u-rec', username='receptionist', name='Receptionist One', role='reception', password_hash=hasher.hash('Pass123!'), active=True))
        db.add(User(id='u-pt', username='therapist', name='Therapist One', role='therapist', password_hash=hasher.hash('Pass123!'), active=True))
        db.add(User(id='u-doc', username='doctor', name='Clinical Lead One', role='clinical_lead', password_hash=hasher.hash('Pass123!'), active=True))
        db.add(User(id='u-nurse', username='nurse', name='Nurse One', role='nurse', password_hash=hasher.hash('Pass123!'), active=True))
        db.add(User(id='u-acc', username='accounts', name='Accounts One', role='accounts', password_hash=hasher.hash('Pass123!'), active=True))
        db.add(User(id='u-hr', username='hrmanager', name='HR Manager One', role='hrms_manager', password_hash=hasher.hash('Pass123!'), active=True))

        # Seed sample patient
        db.add(Patient(id='pt-101', name='John Patient', phone='9876543210', data={'dob': '1990-01-01', 'care_setting': 'OPD'}))

    app = create_app(engine)
    with TestClient(app) as client:
        yield app, client, engine
    engine.dispose()

def login(app, username, password='Pass123!'):
    c = TestClient(app)
    r = c.post('/api/auth/login', json={'username': username, 'password': password})
    assert r.status_code == 200, f"Login failed for {username}: {r.text}"
    return c, r.json()['csrf']

def run_action(c, csrf, kind, data):
    return c.post('/api/actions/' + kind, json=data, headers={'X-CSRF-Token': csrf, 'Idempotency-Key': str(uuid.uuid4())})

# 1. Receptionist scenarios
def test_receptionist_permissions(rbac_env):
    app, _, _ = rbac_env
    c, csrf = login(app, 'receptionist')

    # Receptionist can register a patient
    r_pt = run_action(c, csrf, 'patient', {
        'name': 'New Patient By Reception',
        'age': 40,
        'sex': 'Male',
        'phone': '9123456780',
        'care_setting': 'OPD'
    })
    assert r_pt.status_code == 200, r_pt.text

    # Receptionist can book an appointment
    r_book = run_action(c, csrf, 'book', {
        'patient': 'pt-101',
        'date': '2026-11-20',
        'time': '10:00',
        'purpose': 'Consultation',
        'care_setting': 'OPD'
    })
    assert r_book.status_code == 200, r_book.text

    # Receptionist CANNOT create clinical assessment (HTTP 403)
    r_ast = run_action(c, csrf, 'assessment', {
        'patient': 'pt-101',
        'data': {'chief_complaint': 'Knee pain'}
    })
    assert r_ast.status_code == 403

    # Receptionist CANNOT collect billing payment (HTTP 403)
    r_pay = run_action(c, csrf, 'pay', {
        'patient': 'pt-101',
        'amount': 500,
        'method': 'Cash'
    })
    assert r_pay.status_code == 403

    # Receptionist CANNOT manage users (HTTP 403)
    r_usr = run_action(c, csrf, 'user', {
        'username': 'hacker',
        'name': 'Hacker',
        'role': 'admin',
        'password': 'Pass12345678!'
    })
    assert r_usr.status_code == 403

# 2. Therapist scenarios
def test_therapist_permissions(rbac_env):
    app, _, _ = rbac_env
    c, csrf = login(app, 'therapist')

    # Therapist can create clinical assessment
    r_ast = run_action(c, csrf, 'assessment', {
        'patient': 'pt-101',
        'data': {'chief_complaint': 'Chronic back stiffness', 'status': 'completed'}
    })
    assert r_ast.status_code == 200, r_ast.text

    # Therapist CANNOT collect billing payments (HTTP 403)
    r_pay = run_action(c, csrf, 'pay', {
        'patient': 'pt-101',
        'amount': 1500,
        'method': 'UPI'
    })
    assert r_pay.status_code == 403

    # Therapist CANNOT manage HRMS payroll (HTTP 403)
    r_payr = run_action(c, csrf, 'hrmsPayrollProcess', {'period': '2026-11'})
    assert r_payr.status_code == 403

    # Therapist CANNOT create or edit user accounts (HTTP 403)
    r_usr = run_action(c, csrf, 'user', {
        'username': 'newpt',
        'name': 'New Staff',
        'role': 'therapist',
        'password': 'Pass12345678!'
    })
    assert r_usr.status_code == 403

# 3. Accounts scenarios
def test_accounts_permissions(rbac_env):
    app, _, _ = rbac_env
    c, csrf = login(app, 'accounts')

    # Accounts can record patient billing payments
    r_pay = run_action(c, csrf, 'pay', {
        'patient': 'pt-101',
        'amount': 2500,
        'method': 'Card'
    })
    assert r_pay.status_code == 200, r_pay.text

    # Accounts can execute Day Close
    r_close = run_action(c, csrf, 'closeDay', {
        'closing_balance': 2500,
        'notes': 'Day closed verified'
    })
    assert r_close.status_code == 200, r_close.text

    # Accounts CANNOT write clinical assessments (HTTP 403)
    r_ast = run_action(c, csrf, 'assessment', {
        'patient': 'pt-101',
        'data': {'chief_complaint': 'Accounts trying clinical'}
    })
    assert r_ast.status_code == 403

    # Accounts CANNOT sign therapy session notes (HTTP 403)
    r_sign = run_action(c, csrf, 'signNote', {'note_id': 'note-1', 'signature': 'sig'})
    assert r_sign.status_code == 403

# 4. Admin vs Clinical Sign-off isolation
def test_admin_clinical_isolation(rbac_env):
    app, _, _ = rbac_env
    c, csrf = login(app, 'admin')

    # Admin can manage hospital scheduling
    r_book = run_action(c, csrf, 'book', {
        'patient': 'pt-101',
        'date': '2026-11-21',
        'time': '11:00',
        'purpose': 'Consultation',
        'care_setting': 'OPD'
    })
    assert r_book.status_code == 200

    # Admin can manage users
    r_usr = run_action(c, csrf, 'user', {
        'username': 'new_staff_by_admin',
        'name': 'New Staff',
        'role': 'reception',
        'password': 'InitialPass123!'
    })
    assert r_usr.status_code == 200

    # Admin CANNOT sign clinical notes or care plans (HTTP 403)
    r_ast = run_action(c, csrf, 'assessment', {
        'patient': 'pt-101',
        'data': {'chief_complaint': 'Admin attempting clinical evaluation'}
    })
    assert r_ast.status_code == 403

    r_dis = run_action(c, csrf, 'clinicalDischarge', {
        'patient': 'pt-101',
        'discharge_summary': 'Admin signing clinical discharge'
    })
    assert r_dis.status_code == 403

# 5. Super Admin privileges and self-protection
def test_super_admin_privileges_and_protection(rbac_env):
    app, _, _ = rbac_env
    c, csrf = login(app, 'superadmin')

    # Super Admin can view audit logs
    r_audit = c.get('/api/audit')
    assert r_audit.status_code == 200

    # Super Admin cannot delete own account
    r_del_self = run_action(c, csrf, 'userDelete', {'user_id': 'u-super'})
    assert r_del_self.status_code == 403
    assert 'cannot delete your own account' in r_del_self.json()['detail'].lower()

    # Super Admin cannot demote self away from super_admin
    r_self_role = run_action(c, csrf, 'userUpdate', {'user_id': 'u-super', 'role': 'reception'})
    assert r_self_role.status_code == 403
    assert 'cannot modify your own role' in r_self_role.json()['detail'].lower()

    # Super Admin clinical isolation: cannot sign clinical notes unless granted
    r_sign = run_action(c, csrf, 'clinicalDischarge', {
        'patient': 'pt-101',
        'discharge_summary': 'Superadmin signing clinical'
    })
    assert r_sign.status_code == 403

# 6. Privilege escalation prevention
def test_privilege_escalation_prevention(rbac_env):
    app, _, _ = rbac_env
    adm_c, csrf = login(app, 'admin')

    # Ordinary Admin CANNOT assign super_admin role to anyone
    r_esc = run_action(adm_c, csrf, 'user', {
        'username': 'imposter_super',
        'name': 'Imposter',
        'role': 'super_admin',
        'password': 'InitialPass123!'
    })
    assert r_esc.status_code == 403
    assert 'only super administrators can assign' in r_esc.json()['detail'].lower()

    # Ordinary Admin CANNOT modify super_admin account
    r_mod_super = run_action(adm_c, csrf, 'userUpdate', {
        'user_id': 'u-super',
        'name': 'Compromised Super Admin'
    })
    assert r_mod_super.status_code == 403
    assert 'only super administrators can modify' in r_mod_super.json()['detail'].lower()

    # Ordinary Admin CANNOT delete super_admin account
    r_del_super = run_action(adm_c, csrf, 'userDelete', {
        'user_id': 'u-super'
    })
    assert r_del_super.status_code == 403

    # Ordinary Admin CANNOT modify Super Admin role definition
    r_role_esc = run_action(adm_c, csrf, 'roleUpdate', {
        'role_id': 'super_admin',
        'name': 'Hacked Super Admin',
        'permissions': {}
    })
    assert r_role_esc.status_code == 403

# 7. Dynamic Permission Update and Session Revocation
def test_dynamic_permission_update_and_session_revocation(rbac_env):
    app, _, engine = rbac_env
    super_c, s_csrf = login(app, 'superadmin')

    # 1. Login as Receptionist: Cannot collect payment initially
    rec_c, r_csrf = login(app, 'receptionist')
    r_pay_init = run_action(rec_c, r_csrf, 'pay', {
        'patient': 'pt-101',
        'amount': 300,
        'method': 'Cash'
    })
    assert r_pay_init.status_code == 403

    # 2. Super Admin dynamically updates Receptionist role permissions to grant billing_payments (view + create)
    with factory(engine)() as db:
        rec_role = db.get(RoleDefinition, 'reception')
        new_perms = dict(rec_role.permissions)
        new_perms['billing_payments'] = {'view': True, 'create': True, 'edit': False, 'delete': False, 'sign': False, 'export': False}
    
    r_update = run_action(super_c, s_csrf, 'roleUpdate', {
        'role_id': 'reception',
        'name': 'Receptionist Dynamic',
        'patient_scope': 'all',
        'permissions': new_perms
    })
    assert r_update.status_code == 200

    # 3. Verify previous session was revoked (401 on next request)
    r_revoked = rec_c.get('/api/state')
    assert r_revoked.status_code == 401

    # 4. Receptionist logs in again with updated permissions -> Payment now succeeds!
    rec_c2, r_csrf2 = login(app, 'receptionist')
    r_pay_after = run_action(rec_c2, r_csrf2, 'pay', {
        'patient': 'pt-101',
        'amount': 300,
        'method': 'Cash'
    })
    assert r_pay_after.status_code == 200, r_pay_after.text

# 8. HR Manager permissions
def test_hr_manager_permissions(rbac_env):
    app, _, _ = rbac_env
    c, csrf = login(app, 'hrmanager')

    # HR Manager can create/manage HRMS employee records
    r_emp = run_action(c, csrf, 'hrmsEmployeeCreate', {
        'user_id': None,
        'first_name': 'Ravi',
        'last_name': 'Sharma',
        'email': 'ravi@rehab.local',
        'phone': '9876543210',
        'designation': 'Care Coordinator',
        'department': 'Administration',
        'centre': 'Centre A'
    })
    assert r_emp.status_code == 200, r_emp.text

    # HR Manager CANNOT write clinical assessments (HTTP 403)
    r_ast = run_action(c, csrf, 'assessment', {
        'patient': 'pt-101',
        'data': {'chief_complaint': 'HR writing assessment'}
    })
    assert r_ast.status_code == 403
