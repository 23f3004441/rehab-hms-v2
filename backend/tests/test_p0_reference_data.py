"""P0 tests: Reference data registry, alias normalization, payment casing, and registration warnings."""
from datetime import date, timedelta
import logging

import pytest
from fastapi.testclient import TestClient

from app.reference_data import get_canonical_values, get_reference_registry
from test_application import env, make_client, action  # noqa: F401


def test_reference_data_endpoint_requires_auth_and_returns_three_groups(env):
    app, anon = env
    assert anon.get('/api/reference-data').status_code == 401

    rec_c, _ = make_client(app, 'reception')
    r = rec_c.get('/api/reference-data')
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body.keys()) >= {'referral_sources', 'care_settings', 'payment_methods'}

    ref_vals = [x['value'] for x in body['referral_sources']]
    assert len(ref_vals) == 11
    for expected in (
        'Self / Walk-in', 'Doctor referral', 'Hospital Discharge', 'Hospital transfer',
        'Orthopaedic Surgeon', 'Neurologist', 'General Practitioner', 'Physiotherapist',
        'Online / Website', 'Phone Enquiry', 'Other',
    ):
        assert expected in ref_vals

    cs_map = {x['value']: x['label'] for x in body['care_settings']}
    assert cs_map == {'OPD': 'Outpatient', 'IPD': 'Inpatient', 'Home': 'Home Visit'}

    pm_vals = [x['value'] for x in body['payment_methods']]
    assert pm_vals == ['Cash', 'UPI', 'Card', 'Bank transfer', 'Insurance']
    for group in body.values():
        for entry in group:
            assert {'value', 'label', 'aliases'} <= set(entry.keys())


@pytest.mark.parametrize('idx,ref_value', list(enumerate(get_canonical_values('referral_sources'))))
def test_all_eleven_referral_sources_register_successfully(env, idx, ref_value):
    app, _ = env
    rec_c, rcsrf = make_client(app, 'reception')
    phone = f'98765110{idx:02d}'
    r = action(rec_c, rcsrf, 'patient', {
        'name': f'Referral Test {chr(65 + idx)}',
        'age': 34,
        'phone': phone,
        'sex': 'Female',
        'concern': 'Lumbar pain',
        'referral_source': ref_value,
        'privacy_consent': True,
    })
    assert r.status_code == 200, f'{ref_value}: {r.text}'
    pts = rec_c.get('/api/state').json()['patients']
    saved = next(p for p in pts if p['id'] == r.json()['id'])
    assert saved['data']['referral_source'] == ref_value


def test_legacy_aliases_map_to_canonical_and_unknown_rejected(env):
    app, _ = env
    rec_c, rcsrf = make_client(app, 'reception')

    r1 = action(rec_c, rcsrf, 'patient', {
        'name': 'Walkin Legacy', 'age': 29, 'phone': '9876522001', 'sex': 'Male',
        'concern': 'Shoulder pain', 'referral_source': 'Walk-in',
        'referring_doctor': 'Dr. Stale', 'care_setting': 'Outpatient',
    })
    assert r1.status_code == 200, r1.text

    r2 = action(rec_c, rcsrf, 'patient', {
        'name': 'Online Legacy', 'age': 31, 'phone': '9876522002', 'sex': 'Female',
        'concern': 'Knee pain', 'referral_source': 'Online', 'care_setting': 'Home Visit',
    })
    assert r2.status_code == 200, r2.text

    r3 = action(rec_c, rcsrf, 'patientUpdate', {
        'patient': r2.json()['id'],
        'referral_source': 'Hospital Transfer',
        'care_setting': 'IP',
    })
    # IP care_setting requires active bed admission (409), proving schema mapped IP -> IPD cleanly before service guard
    assert r3.status_code == 409

    r_bad = action(rec_c, rcsrf, 'patient', {
        'name': 'Bad Referral', 'age': 31, 'phone': '9876522003', 'sex': 'Female',
        'concern': 'Knee pain', 'referral_source': 'Made Up Source',
    })
    assert r_bad.status_code == 422

    pts = {p['id']: p for p in rec_c.get('/api/state').json()['patients']}
    p1 = pts[r1.json()['id']]
    assert p1['data']['referral_source'] == 'Self / Walk-in'
    assert p1['data']['referring_doctor'] == ''
    p2 = pts[r2.json()['id']]
    assert p2['data']['referral_source'] == 'Online / Website'


def test_payment_methods_canonical_and_alias_mapping(env):
    app, _ = env
    rec_c, rcsrf = make_client(app, 'reception')
    acc_c, acsrf = make_client(app, 'accounts')

    pid = action(rec_c, rcsrf, 'patient', {
        'name': 'Payment Payer', 'age': 40, 'phone': '9876533001', 'sex': 'Male',
        'concern': 'Back rehab', 'referral_source': 'Doctor referral',
    }).json()['id']

    for method_in, expected in [('Bank transfer', 'Bank transfer'), ('Bank Transfer', 'Bank transfer'), ('Cash', 'Cash'), ('UPI', 'UPI')]:
        rp = action(acc_c, acsrf, 'pay', {'patient': pid, 'amount': 50000, 'method': method_in, 'reference': 'REF-1'})
        assert rp.status_code == 200, rp.text
        payments = [p for p in acc_c.get('/api/state').json()['payments'] if p['id'] == rp.json()['id']]
        assert payments[0]['method'] == expected

    r_bad = action(acc_c, acsrf, 'pay', {'patient': pid, 'amount': 50000, 'method': 'Crypto'})
    assert r_bad.status_code == 422


def test_registration_booking_failure_logs_and_returns_warning(env, caplog):
    app, _ = env
    rec_c, rcsrf = make_client(app, 'reception')
    tomorrow = (date.today() + timedelta(days=1)).isoformat()

    with caplog.at_level(logging.WARNING, logger='hospai.services'):
        r = action(rec_c, rcsrf, 'patient', {
            'name': 'Booking Warning Pt',
            'age': 35,
            'phone': '9876544001',
            'sex': 'Female',
            'concern': 'Neck stiffness',
            'referral_source': 'Online / Website',
            'book_assessment': True,
            'assessment_date': tomorrow,
            'assessment_time': '10:00',
            'assessment_therapist': 'therapist',
            'assessment_room': 'Therapy 1',
        })
    assert r.status_code == 200, r.text
    body = r.json()
    assert 'warning' in body and 'initial assessment booking failed' in body['warning'].lower()
    assert any('Initial assessment booking failed during registration' in rec.message for rec in caplog.records)
