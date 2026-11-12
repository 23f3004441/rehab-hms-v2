import os
os.environ['APP_ENV'] = 'test'
import uuid
import pytest
from fastapi.testclient import TestClient

from app.database import make_engine, factory
from app.models import Base, User, Settings, Bed
from app.main import create_app
from app.services import today

TEST_PASSWORD_HASH = '$argon2id$v=19$m=65536,t=3,p=4$nZrSC0RrvB8jRSm3rR42Kw$h1MR8sOOYIgFiuPS+yN+Ji+nXIIRDvYRJReFYjG2d0U'


@pytest.fixture
def env(tmp_path):
    engine = make_engine('sqlite:///' + str(tmp_path / 'test_hrms.sqlite'))
    Base.metadata.create_all(engine)
    with factory(engine)() as db, db.begin():
        db.add(Settings(id=1, data={'name': 'Test Centre', 'address': 'Test', 'phone': 'Test', 'bedPolicyConfirmed': True}))
        for i in range(1, 5):
            db.add(Bed(id=f'B-{i:02d}', room='Ward', status='Ready'))
        for role in ['admin', 'clinical_lead', 'therapist', 'nurse', 'accounts', 'reception']:
            db.add(User(id=role, username=role, name=f'{role.title()} Staff', role=role, password_hash=TEST_PASSWORD_HASH, active=True))
    app = create_app(engine)
    with TestClient(app) as client:
        yield app, client
    engine.dispose()


def make_client(app, role='admin', password='Only-for-tests-123'):
    c = TestClient(app)
    r = c.post('/api/auth/login', json={'username': role, 'password': password})
    assert r.status_code == 200, r.text
    return c, r.json()['csrf']


def action(c, csrf, kind, data):
    return c.post('/api/actions/' + kind, json=data, headers={'X-CSRF-Token': csrf, 'Idempotency-Key': str(uuid.uuid4())})


def test_hrms_full_workflow_and_integrations(env):
    app, _ = env
    adm, adm_csrf = make_client(app, 'admin')
    acc, acc_csrf = make_client(app, 'accounts')
    th, th_csrf = make_client(app, 'therapist')

    # 1. Existing users auto-synced into HrmsEmployee
    state_adm = adm.get('/api/state').json()
    emps = state_adm['hrmsEmployees']
    assert len(emps) >= 6
    th_emp = next(e for e in emps if e['user_id'] == 'therapist')
    nurse_emp = next(e for e in emps if e['user_id'] == 'nurse')

    # 2. Admin creates a standalone employee and configures salary via Accounts
    r = action(adm, adm_csrf, 'hrmsEmployeeCreate', {
        'name': 'Dr. Ananya Reddy',
        'email': 'ananya@rehab.in',
        'phone': '9876543210',
        'department': 'Rehabilitation',
        'designation': 'Senior Physiotherapist',
        'employment_type': 'Full-time',
        'join_date': '2026-04-01',
        'status': 'Active',
        'weekly_off': 'Sunday',
        'basic_salary': 6000000,   # ₹60,000
        'allowances': 800000,      # ₹8,000
        'default_deductions': 200000,  # ₹2,000
    })
    assert r.status_code == 200, r.text
    ananya_id = r.json()['id']

    # Configure therapist salary as Accounts role
    r = action(acc, acc_csrf, 'hrmsEmployeeUpdate', {
        'employee_id': th_emp['id'],
        'basic_salary': 5200000,   # ₹52,000
        'allowances': 0,
        'default_deductions': 200000,  # ₹2,000
    })
    assert r.status_code == 200, r.text

    # 3. Assign shift & test attendance linkage + check-in/out hours calculation
    d_today = today()
    r = action(adm, adm_csrf, 'hrmsShiftCreate', {
        'employee_id': th_emp['id'],
        'date': d_today,
        'shift_code': 'A',
        'start_time': '09:00',
        'end_time': '17:00',
        'duty_area': 'OPD Rehab',
    })
    assert r.status_code == 200, r.text

    # Therapist self check-in and check-out
    r = action(th, th_csrf, 'hrmsAttendanceCheckIn', {'employee_id': th_emp['id'], 'date': d_today, 'time_str': '09:05'})
    assert r.status_code == 200, r.text
    r = action(th, th_csrf, 'hrmsAttendanceCheckOut', {'employee_id': th_emp['id'], 'date': d_today, 'time_str': '17:15'})
    assert r.status_code == 200, r.text

    state_th = th.get('/api/state').json()
    my_att = next(a for a in state_th['hrmsAttendance'] if a['employee_id'] == th_emp['id'] and a['date'] == d_today)
    assert my_att['work_minutes'] == 490
    assert 'A' in my_att['shift_name']

    # 4. Inactive employee cannot receive shift assignments
    r = action(adm, adm_csrf, 'hrmsEmployeeStatus', {'employee_id': nurse_emp['id'], 'status': 'Inactive'})
    assert r.status_code == 200, r.text
    r_bad = action(adm, adm_csrf, 'hrmsShiftCreate', {
        'employee_id': nurse_emp['id'],
        'date': d_today,
        'shift_code': 'A',
    })
    assert r_bad.status_code == 409

    # 5. Leave request approval propagates to Attendance & Shifts
    next_day = '2026-11-20'
    action(adm, adm_csrf, 'hrmsShiftCreate', {'employee_id': ananya_id, 'date': next_day, 'shift_code': 'A'})
    r_lv = action(adm, adm_csrf, 'hrmsLeaveRequest', {
        'employee_id': ananya_id,
        'leave_type': 'Loss of Pay',
        'start_date': next_day,
        'end_date': next_day,
        'reason': 'Personal leave',
    })
    assert r_lv.status_code == 200, r.text
    lv_id = r_lv.json()['id']

    r_app = action(adm, adm_csrf, 'hrmsLeaveReview', {'leave_id': lv_id, 'status': 'Approved', 'review_note': 'Approved'})
    assert r_app.status_code == 200, r.text

    st_after = adm.get('/api/state').json()
    ananya_att = next(a for a in st_after['hrmsAttendance'] if a['employee_id'] == ananya_id and a['date'] == next_day)
    assert ananya_att['status'] == 'On Leave'
    ananya_shift = next(s for s in st_after['hrmsShifts'] if s['employee_id'] == ananya_id and s['date'] == next_day)
    assert ananya_shift['status'] == 'On Leave'

    # 6. Payroll calculation uses attendance/LOP & configurable deductions
    month_str = next_day[:7]
    r_pay = action(acc, acc_csrf, 'hrmsPayrollGenerate', {'month': month_str, 'working_days': 26})
    assert r_pay.status_code == 200, r.text

    st_acc = acc.get('/api/state').json()
    ananya_pay = next(p for p in st_acc['hrmsPayroll'] if p['employee_id'] == ananya_id and p['month'] == month_str)
    assert ananya_pay['gross_salary'] == 6800000
    assert ananya_pay['attendance_deduction'] > 0
    assert ananya_pay['net_salary'] == ananya_pay['gross_salary'] - ananya_pay['deductions']

    # Process payroll
    r_proc = action(acc, acc_csrf, 'hrmsPayrollProcess', {'payroll_id': ananya_pay['id'], 'status': 'Processed'})
    assert r_proc.status_code == 200, r.text

    # 7. Salary confidentiality & RBAC: therapist cannot see Ananya's salary or other employees' payroll
    th_state_2 = th.get('/api/state').json()
    ananya_from_th = next(e for e in th_state_2['hrmsEmployees'] if e['id'] == ananya_id)
    assert ananya_from_th['basic_salary'] is None
    assert ananya_from_th['allowances'] is None
    assert all(p['employee_id'] == th_emp['id'] for p in th_state_2['hrmsPayroll'])

    # Therapist cannot generate payroll or approve others' leave
    assert action(th, th_csrf, 'hrmsPayrollGenerate', {'month': month_str, 'working_days': 26}).status_code == 403
    assert action(th, th_csrf, 'hrmsAttendanceCheckIn', {'employee_id': ananya_id, 'date': d_today}).status_code == 403

    # 8. Performance & Training records
    r_perf = action(adm, adm_csrf, 'hrmsPerformanceCreate', {
        'employee_id': ananya_id,
        'review_period': 'Jul - Dec 2026',
        'goal_title': 'Patient outcome completion > 90%',
        'goal_status': 'Achieved',
        'rating': 4.8,
        'status': 'Completed',
        'outcome_band': 'Exceeds Expectation',
        'feedback': 'Excellent clinical adherence',
    })
    assert r_perf.status_code == 200, r.text

    r_tr = action(adm, adm_csrf, 'hrmsTrainingCreate', {
        'employee_id': ananya_id,
        'title': 'BLS Renewal',
        'provider': 'AHA',
        'category': 'Certification',
        'training_date': '2026-10-01',
        'expiry_date': '2026-11-25',
        'status': 'Completed',
    })
    assert r_tr.status_code == 200, r.text

