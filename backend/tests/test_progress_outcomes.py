"""Progress & Outcomes: configurable, episode-specific measures built only from saved records."""
from datetime import date, timedelta

from app.core.database import factory
from app.models import Assessment, Plan

from test_application import env, make_client, action, today  # noqa: F401  (env is a fixture)

LEAD = 'clinical_lead'


def d(days_ago: int) -> str:
    return (date.fromisoformat(today()) - timedelta(days=days_ago)).isoformat()


def new_patient(c, csrf, name, concern, phone):
    """Registration is a reception task; register with a reception session."""
    app = c.app
    rc, rcsrf = make_client(app, 'reception')
    r = action(rc, rcsrf, 'patient', {'name': name, 'age': 40, 'phone': phone, 'sex': 'Female',
                                    'concern': concern, 'consent': True, 'referral_source': 'Self / Walk-in'})
    assert r.status_code == 200, r.text
    return r.json()['id']


def new_plan(app, pid, code, goals='Walk 15 minutes | Climb one flight of stairs | Home exercise routine',
             diagnosis='', total=12, assessment=None):
    with factory(app.state.engine)() as db, db.begin():
        data = {'goal': goals, 'diagnosis': diagnosis}
        if assessment:
            data['assessment_id'] = assessment
        pl = Plan(patient=pid, author=LEAD, plan_code=code, status='Active', diagnosis=diagnosis,
                  total_sessions=total, data=data)
        db.add(pl)
        db.flush()
        return pl.id


def signed_assessment(app, pid, **data):
    with factory(app.state.engine)() as db, db.begin():
        a = Assessment(patient=pid, author=LEAD, status='Signed', assessment_code='AS-T1',
                       data={'status': 'Signed', 'assessment_date': d(30), **data})
        db.add(a)
        db.flush()
        return a.id


def track(c, csrf, pid, plan, measure, **cfg):
    return action(c, csrf, 'measureTrack', {'patient': pid, 'plan': plan, 'measure_id': measure, **cfg})


def review(c, csrf, pid, plan, obs, status='Signed', when=None, **extra):
    body = {'patient': pid, 'plan': plan, 'review_date': when or today(), 'review_status': status,
            'attest': status == 'Signed', 'observations': obs, **extra}
    return action(c, csrf, 'outcomeReview', body)


def summary(c, plan):
    return c.get('/api/state').json()['outcomeSummaries'][plan]


def measure(sm, tm_id):
    return next(m for m in sm['measures'] if m['tracked_measure'] == tm_id)


def test_two_patients_have_independent_measure_sets(env):
    app, _ = env
    c, csrf = make_client(app, LEAD)
    knee = new_patient(c, csrf, 'Ravi Kumar', 'Right knee pain on stairs', '9876500001')
    back = new_patient(c, csrf, 'Kiran Rao', 'Low back pain', '9876500002')
    p1, p2 = new_plan(app, knee, 'CP-1'), new_plan(app, back, 'CP-2')
    t1 = track(c, csrf, knee, p1, 'lefs', is_primary=True).json()['id']
    t2 = track(c, csrf, back, p2, 'odi', is_primary=True).json()['id']
    s1, s2 = summary(c, p1), summary(c, p2)
    assert [m['measure_id'] for m in s1['measures']] == ['lefs']
    assert [m['measure_id'] for m in s2['measures']] == ['odi']
    # A measure of one patient cannot be recorded against another patient's episode.
    r = review(c, csrf, back, p2, [{'tracked_measure': t1, 'value': 40}])
    assert r.status_code == 404
    assert t2 != t1


def test_one_patient_two_episodes_never_mix(env):
    app, _ = env
    c, csrf = make_client(app, LEAD)
    pid = new_patient(c, csrf, 'Lakshmi Devi', 'Knee pain', '9876500003')
    ep_a, ep_b = new_plan(app, pid, 'CP-A'), new_plan(app, pid, 'CP-B')
    ta = track(c, csrf, pid, ep_a, 'nprs').json()['id']
    assert review(c, csrf, pid, ep_a, [{'tracked_measure': ta, 'value': 6}]).status_code == 200
    r = review(c, csrf, pid, ep_b, [{'tracked_measure': ta, 'value': 5}])
    assert r.status_code == 409 and 'different care episode' in r.json()['detail']
    assert summary(c, ep_b)['measures'] == []
    assert measure(summary(c, ep_a), ta)['baseline']['value'] == 6


def test_left_and_right_are_separate_series(env):
    app, _ = env
    c, csrf = make_client(app, LEAD)
    pid = new_patient(c, csrf, 'Anita Sharma', 'Bilateral knee stiffness', '9876500004')
    plan = new_plan(app, pid, 'CP-LR')
    cfg = {'body_region': 'Knee', 'movement': 'Flexion', 'method': 'Universal goniometer'}
    left = track(c, csrf, pid, plan, 'rom', side='Left', **cfg).json()['id']
    right = track(c, csrf, pid, plan, 'rom', side='Right', **cfg).json()['id']
    assert track(c, csrf, pid, plan, 'rom', side='Left', **cfg).status_code == 409   # duplicate config
    assert track(c, csrf, pid, plan, 'rom', side='Left', body_region='Knee', movement='Flexion').status_code == 422  # method required
    review(c, csrf, pid, plan, [{'tracked_measure': left, 'value': 85}, {'tracked_measure': right, 'value': 120}], when=d(14))
    review(c, csrf, pid, plan, [{'tracked_measure': left, 'value': 110}, {'tracked_measure': right, 'value': 125}])
    sm = summary(c, plan)
    assert measure(sm, left)['change'] == 25 and measure(sm, right)['change'] == 5
    assert all(o['value'] in (85, 110) for o in measure(sm, left)['series'])


def test_missing_and_baseline_only_states(env):
    app, _ = env
    c, csrf = make_client(app, LEAD)
    pid = new_patient(c, csrf, 'Suresh B', 'Neck pain', '9876500005')
    plan = new_plan(app, pid, 'CP-M')
    ndi = track(c, csrf, pid, plan, 'ndi').json()['id']
    pain = track(c, csrf, pid, plan, 'nprs').json()['id']
    assert measure(summary(c, plan), ndi)['state'] == 'not_recorded'
    r = review(c, csrf, pid, plan, [{'tracked_measure': ndi, 'status': 'Declined'},
                                    {'tracked_measure': pain, 'value': 0}])
    assert r.status_code == 422 and 'reason' in r.json()['detail']          # Declined needs a reason
    r = review(c, csrf, pid, plan, [{'tracked_measure': ndi, 'status': 'Declined', 'reason': 'Patient declined'},
                                    {'tracked_measure': pain, 'value': 0}])
    assert r.status_code == 200, r.text
    sm = summary(c, plan)
    n, p = measure(sm, ndi), measure(sm, pain)
    assert n['state'] == 'not_recorded' and n['baseline'] is None and n['change'] is None
    assert n['last_entry']['status'] == 'Declined' and n['last_entry']['value'] is None
    assert p['state'] == 'baseline_only' and p['baseline']['value'] == 0 and p['change'] is None  # valid zero


def test_versions_ranges_and_unknown_measures(env):
    app, _ = env
    c, csrf = make_client(app, LEAD)
    pid = new_patient(c, csrf, 'Meena P', 'Back pain', '9876500006')
    plan = new_plan(app, pid, 'CP-V')
    assert track(c, csrf, pid, plan, 'made_up_scale').status_code == 422
    odi = track(c, csrf, pid, plan, 'odi')
    assert odi.status_code == 200
    sm = summary(c, plan)
    assert measure(sm, odi.json()['id'])['version'] == '2.1a' and measure(sm, odi.json()['id'])['unit'] == '%'
    r = review(c, csrf, pid, plan, [{'tracked_measure': odi.json()['id'], 'value': 140}])
    assert r.status_code == 422 and 'between 0 and 100' in r.json()['detail']
    mmt = track(c, csrf, pid, plan, 'mmt', body_region='Hip', side='Left', movement='Abduction',
                method='Oxford / MRC grading').json()['id']
    assert review(c, csrf, pid, plan, [{'tracked_measure': mmt, 'value': 3.5}]).status_code == 422  # whole grades


def test_measure_added_midway_and_retired_measure_history(env):
    app, _ = env
    c, csrf = make_client(app, LEAD)
    pid = new_patient(c, csrf, 'Arun K', 'Shoulder pain', '9876500007')
    plan = new_plan(app, pid, 'CP-R')
    pain = track(c, csrf, pid, plan, 'nprs').json()['id']
    review(c, csrf, pid, plan, [{'tracked_measure': pain, 'value': 7}], when=d(20))
    qd = track(c, csrf, pid, plan, 'quickdash').json()['id']          # added midway
    review(c, csrf, pid, plan, [{'tracked_measure': pain, 'value': 4}, {'tracked_measure': qd, 'value': 45.5}], when=d(5))
    sm = summary(c, plan)
    assert measure(sm, pain)['baseline']['value'] == 7 and measure(sm, pain)['change'] == -3
    assert measure(sm, pain)['trend'] == 'improved'
    assert measure(sm, qd)['baseline']['recorded_on'] == d(5) and measure(sm, qd)['state'] == 'baseline_only'

    assert action(c, csrf, 'measureRetire', {'patient': pid, 'tracked_measure': qd, 'reason': 'Not relevant'}).status_code == 200
    r = review(c, csrf, pid, plan, [{'tracked_measure': qd, 'value': 30}])
    assert r.status_code == 409 and 'retired' in r.json()['detail']
    retired = measure(summary(c, plan), qd)
    assert retired['status'] == 'Retired' and len(retired['history']) == 1 and retired['baseline']['value'] == 45.5


def test_complaint_change_does_not_replace_tracked_measures(env):
    app, _ = env
    c, csrf = make_client(app, LEAD)
    pid = new_patient(c, csrf, 'Divya R', 'Knee pain', '9876500008')
    plan = new_plan(app, pid, 'CP-C')
    lefs = track(c, csrf, pid, plan, 'lefs').json()['id']
    before = summary(c, plan)
    assert 'lefs' not in [s['measure_id'] for s in before['suggestions']]      # already tracked
    assert action(c, csrf, 'patientUpdate', {'patient': pid, 'concern': 'Neck pain after a fall'}).status_code == 200
    after = summary(c, plan)
    assert [m['tracked_measure'] for m in after['measures']] == [lefs]
    assert 'ndi' in [s['measure_id'] for s in after['suggestions']]           # suggested, not created
    assert action(c, csrf, 'measureSuggestionDismiss', {'patient': pid, 'plan': plan, 'measure_id': 'ndi'}).status_code == 200
    assert 'ndi' not in [s['measure_id'] for s in summary(c, plan)['suggestions']]


def test_draft_sign_and_amend_review(env):
    app, _ = env
    c, csrf = make_client(app, LEAD)
    pid = new_patient(c, csrf, 'Farah N', 'Ankle pain', '9876500009')
    plan = new_plan(app, pid, 'CP-D')
    pain = track(c, csrf, pid, plan, 'nprs').json()['id']
    r = review(c, csrf, pid, plan, [{'tracked_measure': pain, 'value': 6}], status='Draft')
    rid = r.json()['id']
    assert measure(summary(c, plan), pain)['state'] == 'not_recorded'          # drafts do not feed cards
    upd = {'patient': pid, 'plan': plan, 'review': rid, 'review_date': today(), 'review_status': 'Signed',
           'attest': True, 'observations': [{'tracked_measure': pain, 'value': 5}]}
    assert action(c, csrf, 'outcomeReviewUpdate', upd).status_code == 200
    assert measure(summary(c, plan), pain)['baseline']['value'] == 5
    amend = {**upd, 'observations': [{'tracked_measure': pain, 'value': 4}]}
    r = action(c, csrf, 'outcomeReviewUpdate', amend)
    assert r.status_code == 422 and 'reason' in r.json()['detail']
    r = action(c, csrf, 'outcomeReviewUpdate', {**amend, 'amendment_reason': 'Transcription error'})
    assert r.status_code == 200, r.text
    m = measure(summary(c, plan), pain)
    assert m['baseline']['value'] == 4                                          # amended value keeps baseline role
    assert len(m['history']) == 3 and sum(1 for h in m['history'] if h['superseded_by']) == 2
    # Another clinician cannot amend this review.
    t, tcsrf = make_client(app, 'therapist')
    action(c, csrf, 'assignPatient', {'patient': pid, 'staff': 'therapist', 'role': 'therapist', 'start_date': today()})
    r = action(t, tcsrf, 'outcomeReviewUpdate', {**amend, 'amendment_reason': 'x'})
    assert r.status_code == 403


def test_backdated_entry_does_not_move_pinned_baseline(env):
    app, _ = env
    c, csrf = make_client(app, LEAD)
    pid = new_patient(c, csrf, 'Gopal S', 'Hip pain', '9876500010')
    plan = new_plan(app, pid, 'CP-B2')
    pain = track(c, csrf, pid, plan, 'nprs').json()['id']
    review(c, csrf, pid, plan, [{'tracked_measure': pain, 'value': 6}], when=d(3))
    review(c, csrf, pid, plan, [{'tracked_measure': pain, 'value': 8}], when=d(10))   # entered later, dated earlier
    m = measure(summary(c, plan), pain)
    assert m['baseline']['value'] == 6 and m['latest']['value'] == 8


def test_baseline_from_signed_assessment_only_when_unambiguous(env):
    app, _ = env
    c, csrf = make_client(app, LEAD)
    pid = new_patient(c, csrf, 'Hema L', 'Knee pain', '9876500011')
    ast = signed_assessment(app, pid, pain=7, outcome_tool='LEFS', outcome_score='34', rom='Flexion 95°')
    plan = new_plan(app, pid, 'CP-AS', assessment=ast)
    pain = track(c, csrf, pid, plan, 'nprs', baseline_assessment=ast)
    assert pain.status_code == 200, pain.text
    lefs = track(c, csrf, pid, plan, 'lefs', baseline_assessment=ast)
    assert lefs.status_code == 200, lefs.text
    rom = track(c, csrf, pid, plan, 'rom', side='Right', body_region='Knee', movement='Flexion',
                method='Universal goniometer', baseline_assessment=ast)
    assert rom.status_code == 409                                 # free-text ROM is not mapped by guessing
    sm = summary(c, plan)
    b = measure(sm, pain.json()['id'])['baseline']
    assert b['value'] == 7 and b['source_type'] == 'assessment' and b['recorded_on'] == d(30)
    assert measure(sm, lefs.json()['id'])['baseline']['value'] == 34


def test_goals_come_from_plan_and_count_is_consistent(env):
    app, _ = env
    c, csrf = make_client(app, LEAD)
    pid = new_patient(c, csrf, 'Isha M', 'Knee pain', '9876500012')
    plan = new_plan(app, pid, 'CP-G')
    sm = summary(c, plan)
    assert sm['goals_total'] == 3 and sm['goals_met'] == 0 and all(not g['reviewed'] for g in sm['goals'])
    r = review(c, csrf, pid, plan, [], goal_reviews=[{'goal': 'Home exercise routine', 'status': 'Met'}])
    assert r.status_code == 200, r.text
    sm = summary(c, plan)
    assert sm['goals_met'] == 1 and sm['goals_total'] == 3
    assert next(g for g in sm['goals'] if g['goal'] == 'Home exercise routine')['status'] == 'Met'
    r = review(c, csrf, pid, plan, [], goal_reviews=[{'goal': 'Run a marathon', 'status': 'Met'}])
    assert r.status_code == 422
    assert sm['attendance']['completed'] == 0 and sm['attendance']['planned'] == 12


def test_permissions(env):
    app, _ = env
    lead, lcsrf = make_client(app, LEAD)
    pid = new_patient(lead, lcsrf, 'Jaya T', 'Back pain', '9876500013')
    plan = new_plan(app, pid, 'CP-P')
    rec, rcsrf = make_client(app, 'reception')
    assert track(rec, rcsrf, pid, plan, 'odi').status_code == 403
    adm, acsrf = make_client(app, 'admin')
    assert track(adm, acsrf, pid, plan, 'odi').status_code == 403                    # clinical isolation
    ther, tcsrf = make_client(app, 'therapist')
    assert track(ther, tcsrf, pid, plan, 'odi').status_code == 403                   # not assigned
    action(lead, lcsrf, 'assignPatient', {'patient': pid, 'staff': 'therapist', 'role': 'therapist', 'start_date': today()})
    assert track(ther, tcsrf, pid, plan, 'odi').status_code == 200
    assert rec.get('/api/state').json()['outcomeSummaries'] == {}
    assert rec.get(f'/api/outcomes/export.csv?patient={pid}&plan={plan}').status_code == 403


def test_export_matches_saved_observations_for_one_episode(env):
    app, _ = env
    c, csrf = make_client(app, LEAD)
    a = new_patient(c, csrf, 'Kamal V', 'Knee pain', '9876500014')
    b = new_patient(c, csrf, 'Other Person', 'Knee pain', '9876500015')
    pa, pb = new_plan(app, a, 'CP-EA'), new_plan(app, b, 'CP-EB')
    ta = track(c, csrf, a, pa, 'nprs').json()['id']
    tb = track(c, csrf, b, pb, 'nprs').json()['id']
    review(c, csrf, a, pa, [{'tracked_measure': ta, 'value': 7}], when=d(7))
    review(c, csrf, a, pa, [{'tracked_measure': ta, 'value': 3}])
    review(c, csrf, b, pb, [{'tracked_measure': tb, 'value': 9}])
    r = c.get(f'/api/outcomes/export.csv?patient={a}&plan={pa}')
    assert r.status_code == 200 and r.headers['content-type'].startswith('text/csv')
    body = r.text
    assert 'Kamal V' in body and 'CP-EA' in body and 'Other Person' not in body
    assert '7 /10' in body and '3 /10' in body and '9 /10' not in body
    assert c.get(f'/api/outcomes/export.csv?patient={b}&plan={pa}').status_code == 404   # plan of another patient


def test_summary_measures_are_limited_to_three_and_keep_clinician_order(env):
    app, _ = env
    c, csrf = make_client(app, LEAD)
    pid = new_patient(c, csrf, 'Lata K', 'Low back pain', '9876500016')
    plan = new_plan(app, pid, 'CP-S')
    ids = [track(c, csrf, pid, plan, m, is_primary=True).json()['id'] for m in ('nprs', 'odi', 'psfs')[:2]]
    ids.append(track(c, csrf, pid, plan, 'psfs', movement='Sitting', is_primary=True).json()['id'])
    r = track(c, csrf, pid, plan, 'tug', method='Standard 3 m protocol', is_primary=True)
    assert r.status_code == 409 and 'Up to 3' in r.json()['detail']
    tug = track(c, csrf, pid, plan, 'tug', method='Standard 3 m protocol').json()['id']   # tracked, not a card
    r = action(c, csrf, 'measureUpdate', {'patient': pid, 'tracked_measure': tug, 'is_primary': True})
    assert r.status_code == 409
    assert action(c, csrf, 'measureUpdate', {'patient': pid, 'tracked_measure': ids[0], 'is_primary': False}).status_code == 200
    assert action(c, csrf, 'measureUpdate', {'patient': pid, 'tracked_measure': tug, 'is_primary': True}).status_code == 200
    new_order = [tug, ids[2], ids[1], ids[0]]
    assert action(c, csrf, 'measureReorder', {'patient': pid, 'plan': plan, 'order': new_order}).status_code == 200
    sm = summary(c, plan)
    assert [m['tracked_measure'] for m in sm['measures']] == new_order          # persisted clinician order
    assert [m['tracked_measure'] for m in sm['measures'] if m['is_primary']] == [tug, ids[2], ids[1]]
    assert len(sm['measures']) == 4                                              # nothing deleted


def test_sparse_episode_lists_confirmed_measure_without_values_and_links_goal_reviews(env):
    """The reference sparse state: one confirmed measure, no observations, no reviews."""
    app, _ = env
    c, csrf = make_client(app, LEAD)
    pid = new_patient(c, csrf, 'Asha Fixture', 'Right shoulder pain overhead', '9876500017')
    plan = new_plan(app, pid, 'CP-SP', goals='Reach overhead shelf without pain')
    qd = track(c, csrf, pid, plan, 'quickdash', side='Right', body_region='Shoulder').json()['id']
    sm = summary(c, plan)
    m = measure(sm, qd)
    assert m['state'] == 'not_recorded' and m['baseline'] is None and m['latest'] is None
    assert m['change'] is None and m['last_entry'] is None and m['is_primary'] is False   # listed without summary setup
    assert sm['last_review'] is None and sm['goals_met'] == 0 and sm['goals_total'] == 1
    assert sm['attendance']['completed'] == 0 and sm['attendance']['planned'] == 12
    rid = review(c, csrf, pid, plan, [], goal_reviews=[{'goal': 'Reach overhead shelf without pain', 'status': 'Partial'}]).json()['id']
    g = summary(c, plan)['goals'][0]
    assert g['status'] == 'Partial' and g['last_review'] == rid and g['last_review_code'].startswith('RV-')
