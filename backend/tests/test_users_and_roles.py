import os
os.environ['APP_ENV'] = 'test'
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.database import make_engine, factory
from app.models import Base, User, Settings, Bed, RoleDefinition, Audit
from app.security import hasher
from app.main import create_app

@pytest.fixture
def env(tmp_path):
    engine = make_engine('sqlite:///' + str(tmp_path / 'test_roles.sqlite'))
    Base.metadata.create_all(engine)
    with factory(engine)() as db, db.begin():
        db.add(Settings(id=1, data={'name': 'Test Centre', 'address': 'Test', 'phone': 'Test', 'bedPolicyConfirmed': True}))
        for i in range(1, 5):
            db.add(Bed(id=f'B-{i:02d}', room='Ward A', status='Ready'))
        db.add(User(id='adm', username='adm', name='Admin One', role='admin', password_hash=hasher.hash('AdminPass-1234'), active=True))
        db.add(User(id='rec', username='rec', name='Receptionist', role='reception', password_hash=hasher.hash('ReceptPass-1234'), active=True))

    app = create_app(engine)
    with TestClient(app) as client:
        yield app, client
    engine.dispose()

def make_client(app, username, password):
    c = TestClient(app)
    r = c.post('/api/auth/login', json={'username': username, 'password': password})
    assert r.status_code == 200, r.text
    return c, r.json()['csrf']

def action(c, csrf, kind, data):
    return c.post('/api/actions/' + kind, json=data, headers={'X-CSRF-Token': csrf, 'Idempotency-Key': str(uuid.uuid4())})

def test_user_creation_update_and_last_admin_protection(env):
    app, _ = env
    adm_c, csrf = make_client(app, 'adm', 'AdminPass-1234')

    # 1. Admin creates a new user
    r = action(adm_c, csrf, 'user', {
        'username': 'john.doe',
        'name': 'John Doe',
        'role': 'reception',
        'password': 'InitialPass-12345',
        'must_change_password': True,
        'active': True
    })
    assert r.status_code == 200, r.text

    # Verify state shows the new user without password hash
    st = adm_c.get('/api/state').json()
    new_user = next((u for u in st['staff'] if u['username'] == 'john.doe'), None)
    assert new_user is not None
    assert new_user['name'] == 'John Doe'
    assert new_user['role'] == 'reception'
    assert new_user['must_change_password'] is True
    assert 'password_hash' not in str(st)

    # 2. Update user name and role
    r_up = action(adm_c, csrf, 'userUpdate', {
        'user_id': new_user['id'],
        'name': 'Johnathan Doe',
        'role': 'accounts'
    })
    assert r_up.status_code == 200

    st2 = adm_c.get('/api/state').json()
    updated = next((u for u in st2['staff'] if u['id'] == new_user['id']), None)
    assert updated['name'] == 'Johnathan Doe'
    assert updated['role'] == 'accounts'

    # 3. Last admin protection: cannot deactivate sole admin
    r_deact = action(adm_c, csrf, 'userUpdate', {
        'user_id': 'adm',
        'active': False
    })
    assert r_deact.status_code == 409
    assert 'last active administrator' in r_deact.json()['detail'].lower()

def test_password_reset_and_session_revocation(env):
    app, _ = env
    adm_c, adm_csrf = make_client(app, 'adm', 'AdminPass-1234')

    # Reception user logs in
    rec_c, _ = make_client(app, 'rec', 'ReceptPass-1234')
    assert rec_c.get('/api/auth/me').status_code == 200

    # Admin resets reception password
    r = action(adm_c, adm_csrf, 'userResetPassword', {
        'user_id': 'rec',
        'new_password': 'NewPassword-987654',
        'must_change_password': True
    })
    assert r.status_code == 200

    # Prior reception session must now be revoked (401)
    assert rec_c.get('/api/auth/me').status_code == 401

    # Reception logs in with new password
    rec_new, _ = make_client(app, 'rec', 'NewPassword-987654')
    assert rec_new.get('/api/auth/me').status_code == 200

def test_configurable_roles_and_permissions(env):
    app, _ = env
    adm_c, csrf = make_client(app, 'adm', 'AdminPass-1234')

    # State includes roles and currentUserRole
    st = adm_c.get('/api/state').json()
    assert 'roles' in st
    assert len(st['roles']) >= 6

    # Create a custom role
    custom_role = {
        'id': 'care_coordinator',
        'name': 'Care Coordinator',
        'description': 'Coordinates care plans and patient intake',
        'patient_scope': 'all',
        'permissions': {
            'patient_management': {'view': True, 'create': True, 'edit': True, 'sign': False, 'export': True},
            'scheduling': {'view': True, 'create': True, 'edit': True, 'sign': False, 'export': True},
            'clinical_assessment': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'care_planning': {'view': True, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'therapy_sessions': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'progress_outcomes': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'nursing_ward_care': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'billing_payments': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
            'reports': {'view': True, 'create': False, 'edit': False, 'sign': False, 'export': True},
            'staff_security': {'view': False, 'create': False, 'edit': False, 'sign': False, 'export': False},
        }
    }
    r_create = action(adm_c, csrf, 'roleCreate', custom_role)
    assert r_create.status_code == 200, r_create.text

    # Update role permissions
    custom_role['permissions']['scheduling']['create'] = False
    r_up = action(adm_c, csrf, 'roleUpdate', {
        'role_id': 'care_coordinator',
        'description': 'Updated description',
        'permissions': custom_role['permissions']
    })
    assert r_up.status_code == 200

    st_after = adm_c.get('/api/state').json()
    role_entry = next((r for r in st_after['roles'] if r['id'] == 'care_coordinator'), None)
    assert role_entry is not None
    assert role_entry['description'] == 'Updated description'
    assert role_entry['permissions']['scheduling']['create'] is False

