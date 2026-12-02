"""Patient registration rules (Stage 1): field validation and referral handling."""
from datetime import date, timedelta

import pytest

from test_application import env, make_client, action  # noqa: F401  (env is a fixture)

VALID = {
    'name': 'Ravi Kumar', 'age': 45, 'phone': '9876543210', 'sex': 'Male',
    'concern': 'Right knee pain after ACL surgery', 'consent': True,
    'referral_source': 'Orthopaedic Surgeon', 'referring_doctor': 'Dr. Sharma',
    'referral_center': 'KIMS Hospital',
}


def register(c, csrf, **changes):
    return action(c, csrf, 'patient', {**VALID, **changes})


def saved_patient(c, patient_id):
    return next(p for p in c.get('/api/state').json()['patients'] if p['id'] == patient_id)


def test_valid_registration_is_saved_with_referral_details(env):
    app, _ = env
    c, csrf = make_client(app, 'reception')
    r = register(c, csrf)
    assert r.status_code == 200, r.text
    p = saved_patient(c, r.json()['id'])
    assert p['referral_source'] == 'Orthopaedic Surgeon'
    assert p['referring_doctor'] == 'Dr. Sharma' and p['referral_center'] == 'KIMS Hospital'
    assert p['guardian'] == ''            # no "None on file" placeholder
    assert p['reminders_opt_in'] is False  # opt-in, never assumed


@pytest.mark.parametrize('idx,ref_source', list(enumerate([
    'Self / Walk-in', 'Doctor referral', 'Hospital Discharge', 'Hospital transfer',
    'Orthopaedic Surgeon', 'Neurologist', 'General Practitioner', 'Physiotherapist',
    'Online / Website', 'Phone Enquiry', 'Other',
])))
def test_canonical_referral_sources_are_accepted(env, idx, ref_source):
    app, _ = env
    c, csrf = make_client(app, 'reception')
    r = register(c, csrf, phone=f'98765400{idx:02d}', referral_source=ref_source)
    assert r.status_code == 200, f'{ref_source}: {r.text}'
    assert saved_patient(c, r.json()['id'])['referral_source'] == ref_source


@pytest.mark.parametrize('field,value', [
    ('name', 'a'),
    ('name', 'Ravi123'),
    ('phone', '1234567890'),        # Indian mobiles start with 6-9
    ('phone', '98765'),
    ('alternate_phone', 'abc'),
    ('caregiver_phone', '12345'),
    ('pincode', '50003a'),
    ('email', 'ravi@'),
    ('referral_source', ''),        # now mandatory
    ('referral_source', 'Not a real source'),
    ('dob', (date.today() + timedelta(days=2)).isoformat()),
    ('referral_date', (date.today() + timedelta(days=1)).isoformat()),
])
def test_invalid_fields_are_rejected_with_a_clear_message(env, field, value):
    app, _ = env
    c, csrf = make_client(app, 'reception')
    r = register(c, csrf, **{field: value})
    assert r.status_code == 422, r.text
    assert field in r.json()['detail'] or 'date' in r.json()['detail'].lower()
    assert 'Value error' not in r.json()['detail']


def test_indian_script_names_are_accepted(env):
    app, _ = env
    c, csrf = make_client(app, 'reception')
    for name in ['రవి కుమార్', 'लक्ष्मी देवी', "K. D'Souza"]:
        assert register(c, csrf, name=name).status_code == 200, name


def test_age_is_derived_from_date_of_birth(env):
    app, _ = env
    c, csrf = make_client(app, 'reception')
    dob = date.today().replace(year=date.today().year - 30) - timedelta(days=1)
    r = register(c, csrf, dob=dob.isoformat(), age=99)
    assert r.status_code == 200, r.text
    assert saved_patient(c, r.json()['id'])['age'] == 30


def test_walk_in_drops_referrer_details(env):
    app, _ = env
    c, csrf = make_client(app, 'reception')
    r = register(c, csrf, referral_source='Self / Walk-in', referral_date=date.today().isoformat())
    assert r.status_code == 200, r.text
    p = saved_patient(c, r.json()['id'])
    assert p['referring_doctor'] == '' and p['referral_center'] == '' and p['referral_date'] is None

    # Changing an existing patient to walk-in also clears stale referrer details.
    r = register(c, csrf)
    pid = r.json()['id']
    assert action(c, csrf, 'patientUpdate', {'patient': pid, 'referral_source': 'Self / Walk-in'}).status_code == 200
    p = saved_patient(c, pid)
    assert 'referring_doctor' not in p and 'referral_center' not in p


def test_edit_rejects_invalid_phone(env):
    app, _ = env
    c, csrf = make_client(app, 'reception')
    pid = register(c, csrf).json()['id']
    r = action(c, csrf, 'patientUpdate', {'patient': pid, 'phone': '12345'})
    assert r.status_code == 422
    assert 'mobile number' in r.json()['detail']
