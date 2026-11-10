"""
Outcome measure catalogue and episode outcome summaries.

Design rules (see Progress & Outcomes spec):
- Every value shown in the UI comes from a saved MeasureObservation. Nothing is
  estimated, extrapolated or defaulted.
- A tracked measure (EpisodeMeasure) fixes measure + version + unit + body region +
  side + movement + method, so every observation in one series is comparable by
  construction. Left and right, different instruments, versions or methods are
  always separate series.
- Questionnaire instruments are recorded as the clinician-scored TOTAL. Item-level
  entry/automatic scoring is not implemented (see `item_scoring` on each entry).
- No clinical-significance thresholds, "normal" ROM values or plateau rules are
  defined here; none have been verified for this application.
- Suggestions are keyword matches against recorded text. They never create a
  tracked measure, diagnosis, score or treatment decision.
"""
from __future__ import annotations

REGIONS = ['Cervical spine', 'Thoracic spine', 'Lumbar spine', 'Shoulder', 'Elbow', 'Wrist / Hand',
           'Hip', 'Knee', 'Ankle / Foot', 'Whole body']
SIDES = ['Left', 'Right', 'Bilateral', 'Not applicable']
OBSERVATION_STATUSES = ['Recorded', 'Not recorded', 'Not applicable', 'Unable to assess', 'Declined']
STATUSES_NEEDING_REASON = {'Unable to assess', 'Declined'}

# requirement values: 'required' | 'optional' | 'none'
CATALOGUE: dict[str, dict] = {
    'nprs': {
        'name': 'Numeric Pain Rating Scale', 'short': 'Pain score (NPRS)', 'version': '1',
        'data_type': 'integer', 'unit': '/10', 'unit_label': 'points (0–10)', 'min': 0, 'max': 10, 'step': 1,
        'direction': 'lower',
        'region': 'optional', 'side': 'optional', 'movement': 'none', 'method': 'none',
        'methods': [],
        'scoring': 'Single patient-rated item, 0 = no pain, 10 = worst imaginable pain.',
        'item_scoring': None,
        'reference': 'Hawker GA et al. Measures of adult pain. Arthritis Care Res 2011;63(S11):S240-52.',
        'keywords': ['pain', 'ache', 'aching', 'sore', 'painful'],
    },
    'rom': {
        'name': 'Joint range of motion (goniometry)', 'short': 'Range of motion', 'version': '1',
        'data_type': 'decimal', 'unit': '°', 'unit_label': 'degrees', 'min': -90, 'max': 200, 'step': 1,
        'direction': 'higher',
        'region': 'required', 'side': 'required', 'movement': 'required', 'method': 'required',
        'methods': ['Universal goniometer', 'Inclinometer', 'Visual estimate'],
        'movements': ['Flexion', 'Extension', 'Abduction', 'Adduction', 'Internal rotation',
                      'External rotation', 'Dorsiflexion', 'Plantarflexion', 'Lateral flexion', 'Rotation'],
        'scoring': 'Direct measurement in degrees using the documented method. Valid range is a '
                   'plausibility bound only, not a normal value. Higher = more range, the usual aim '
                   'for a restricted joint; set a patient-specific target where relevant.',
        'item_scoring': None,
        'reference': 'Norkin CC, White DJ. Measurement of Joint Motion: A Guide to Goniometry. 5th ed. F.A. Davis; 2016.',
        'keywords': ['stiff', 'stiffness', 'range', 'flexion', 'extension', 'frozen', 'acl', 'tkr', 'thr',
                     'replacement', 'reconstruction', 'fracture'],
    },
    'mmt': {
        'name': 'Manual muscle testing (Oxford / MRC scale)', 'short': 'Muscle strength (MRC)', 'version': '1',
        'data_type': 'integer', 'unit': '/5', 'unit_label': 'grade (0–5)', 'min': 0, 'max': 5, 'step': 1,
        'direction': 'higher',
        'region': 'required', 'side': 'required', 'movement': 'required', 'method': 'required',
        'methods': ['Oxford / MRC grading'],
        'scoring': 'Whole grades 0–5. "+" / "−" modifiers are not supported as numeric values.',
        'item_scoring': None,
        'reference': 'Medical Research Council. Aids to the Examination of the Peripheral Nervous System. HMSO; 1976.',
        'keywords': ['weak', 'weakness', 'strength', 'stroke', 'hemiplegia', 'paresis'],
    },
    'lefs': {
        'name': 'Lower Extremity Functional Scale', 'short': 'LEFS', 'version': '1',
        'data_type': 'integer', 'unit': '/80', 'unit_label': 'points (0–80)', 'min': 0, 'max': 80, 'step': 1,
        'direction': 'higher',
        'region': 'optional', 'side': 'optional', 'movement': 'none', 'method': 'none', 'methods': [],
        'scoring': 'Total of 20 items scored 0–4, entered as the clinician-verified total.',
        'item_scoring': 'Not implemented: item entry and missing-item handling are not defined in this application.',
        'reference': 'Binkley JM et al. The Lower Extremity Functional Scale. Phys Ther 1999;79(4):371-83.',
        'keywords': ['knee', 'hip', 'ankle', 'foot', 'leg', 'thigh', 'calf', 'acl', 'tkr', 'thr', 'stairs', 'walking'],
    },
    'odi': {
        'name': 'Oswestry Disability Index', 'short': 'ODI', 'version': '2.1a',
        'data_type': 'decimal', 'unit': '%', 'unit_label': 'percent (0–100)', 'min': 0, 'max': 100, 'step': 1,
        'direction': 'lower',
        'region': 'none', 'side': 'none', 'movement': 'none', 'method': 'none', 'methods': [],
        'scoring': 'Percentage disability, entered as the clinician-verified total.',
        'item_scoring': 'Not implemented: section entry and missing-section handling are not defined in this application.',
        'reference': 'Fairbank JC, Pynsent PB. The Oswestry Disability Index. Spine 2000;25(22):2940-52.',
        'keywords': ['back', 'lumbar', 'spine', 'sciatica', 'disc', 'prolapse'],
    },
    'ndi': {
        'name': 'Neck Disability Index', 'short': 'NDI', 'version': '1',
        'data_type': 'integer', 'unit': '/50', 'unit_label': 'points (0–50)', 'min': 0, 'max': 50, 'step': 1,
        'direction': 'lower',
        'region': 'none', 'side': 'none', 'movement': 'none', 'method': 'none', 'methods': [],
        'scoring': 'Total of 10 sections scored 0–5, entered as the clinician-verified total.',
        'item_scoring': 'Not implemented: section entry and missing-section handling are not defined in this application.',
        'reference': 'Vernon H, Mior S. The Neck Disability Index. J Manipulative Physiol Ther 1991;14(7):409-15.',
        'keywords': ['neck', 'cervical', 'whiplash', 'spondylosis'],
    },
    'quickdash': {
        'name': 'QuickDASH', 'short': 'QuickDASH', 'version': '1',
        'data_type': 'decimal', 'unit': '/100', 'unit_label': 'points (0–100)', 'min': 0, 'max': 100, 'step': 0.1,
        'direction': 'lower',
        'region': 'optional', 'side': 'optional', 'movement': 'none', 'method': 'none', 'methods': [],
        'scoring': 'Disability score 0–100, entered as the clinician-verified score.',
        'item_scoring': 'Not implemented: 11-item entry and the missing-item rule are not defined in this application.',
        'reference': 'Beaton DE et al. Development of the QuickDASH. J Bone Joint Surg Am 2005;87(5):1038-46.',
        'keywords': ['shoulder', 'elbow', 'wrist', 'hand', 'arm', 'finger', 'rotator', 'tennis elbow', 'carpal'],
    },
    'berg': {
        'name': 'Berg Balance Scale', 'short': 'Berg Balance', 'version': '1',
        'data_type': 'integer', 'unit': '/56', 'unit_label': 'points (0–56)', 'min': 0, 'max': 56, 'step': 1,
        'direction': 'higher',
        'region': 'none', 'side': 'none', 'movement': 'none', 'method': 'none', 'methods': [],
        'scoring': 'Total of 14 items scored 0–4, entered as the clinician-verified total.',
        'item_scoring': 'Not implemented: item entry is not defined in this application.',
        'reference': 'Berg KO et al. Measuring balance in the elderly. Can J Public Health 1992;83 Suppl 2:S7-11.',
        'keywords': ['balance', 'fall', 'falls', 'stroke', 'parkinson', 'gait', 'unsteady'],
    },
    'tug': {
        'name': 'Timed Up and Go', 'short': 'Timed Up and Go', 'version': '1',
        'data_type': 'decimal', 'unit': 's', 'unit_label': 'seconds', 'min': 0, 'max': 600, 'step': 0.1,
        'direction': 'lower',
        'region': 'none', 'side': 'none', 'movement': 'none', 'method': 'required',
        'methods': ['Standard 3 m protocol', 'Standard 3 m protocol with walking aid'],
        'scoring': 'Time in seconds to rise, walk 3 m, turn, return and sit.',
        'item_scoring': None,
        'reference': 'Podsiadlo D, Richardson S. The timed "Up & Go". J Am Geriatr Soc 1991;39(2):142-8.',
        'keywords': ['balance', 'fall', 'falls', 'mobility', 'gait', 'walking', 'stroke', 'elderly'],
    },
    'six_mwt': {
        'name': 'Six-Minute Walk Test', 'short': '6-minute walk', 'version': '1',
        'data_type': 'decimal', 'unit': 'm', 'unit_label': 'metres', 'min': 0, 'max': 1500, 'step': 1,
        'direction': 'higher',
        'region': 'none', 'side': 'none', 'movement': 'none', 'method': 'required',
        'methods': ['ATS 30 m corridor protocol'],
        'scoring': 'Distance walked in six minutes.',
        'item_scoring': None,
        'reference': 'ATS statement: guidelines for the six-minute walk test. Am J Respir Crit Care Med 2002;166(1):111-7.',
        'keywords': ['endurance', 'walking', 'cardiac', 'breathless', 'deconditioning'],
    },
    'psfs': {
        'name': 'Patient-Specific Functional Scale', 'short': 'PSFS', 'version': '1',
        'data_type': 'decimal', 'unit': '/10', 'unit_label': 'points (0–10)', 'min': 0, 'max': 10, 'step': 0.1,
        'direction': 'higher',
        'region': 'none', 'side': 'none', 'movement': 'required', 'method': 'none', 'methods': [],
        'movement_label': 'Activity',
        'scoring': 'Patient rates ability to perform the named activity, 0 = unable, 10 = pre-injury level. '
                   'Track each activity as its own measure.',
        'item_scoring': None,
        'reference': 'Stratford P et al. Assessing disability and change on individual patients. Physiother Can 1995;47:258-63.',
        'keywords': [],
    },
    'girth': {
        'name': 'Limb circumference', 'short': 'Limb girth', 'version': '1',
        'data_type': 'decimal', 'unit': 'cm', 'unit_label': 'centimetres', 'min': 0, 'max': 200, 'step': 0.1,
        'direction': 'neither',
        'region': 'required', 'side': 'required', 'movement': 'none', 'method': 'required',
        'methods': ['Tape measure at documented landmark'],
        'scoring': 'Direct tape measurement; interpretation (swelling vs muscle bulk) is clinical. No improvement direction is assumed.',
        'item_scoring': None,
        'reference': 'Direct anthropometric measurement; landmark protocol documented by the clinician.',
        'keywords': ['swelling', 'oedema', 'edema', 'effusion', 'wasting'],
    },
}


def definition(measure_id: str) -> dict | None:
    d = CATALOGUE.get(measure_id)
    return {**d, 'id': measure_id} if d else None


def public_catalogue() -> list[dict]:
    """Catalogue for the client (keywords stay server-side; suggestions are computed here)."""
    out = []
    for mid in CATALOGUE:
        d = definition(mid)
        d.pop('keywords', None)
        out.append(d)
    return out


def measure_label(tm) -> str:
    d = definition(tm.measure_id) or {}
    parts = [d.get('short') or tm.measure_id]
    detail = ' '.join(x for x in [tm.side if tm.side not in (None, '', 'Not applicable') else '',
                                    tm.body_region or '', tm.movement or ''] if x).strip()
    return f"{parts[0]} · {detail}" if detail else parts[0]


def validate_value(defn: dict, value) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{defn['short']}: enter a number.")
    if defn['data_type'] == 'integer' and v != int(v):
        raise ValueError(f"{defn['short']}: whole numbers only.")
    if defn.get('min') is not None and v < defn['min'] or defn.get('max') is not None and v > defn['max']:
        raise ValueError(f"{defn['short']}: must be between {defn['min']} and {defn['max']} {defn['unit_label']}.")
    return v


# ---------------------------------------------------------------------------
# Suggestions (never create anything)
# ---------------------------------------------------------------------------
def suggest(texts: list[tuple[str, str]], tracked_ids: set[str], dismissed: set[str]) -> list[dict]:
    """texts: [(source label, recorded text)]. Returns pending catalogue suggestions."""
    found: dict[str, dict] = {}
    for source, text in texts:
        low = f" {(text or '').lower()} "
        for mid, d in CATALOGUE.items():
            if mid in tracked_ids or mid in dismissed or mid in found:
                continue
            for kw in d['keywords']:
                if f' {kw}' in low or f'{kw} ' in low:
                    found[mid] = {'measure_id': mid, 'name': d['short'], 'reason': f'"{kw}" in {source}'}
                    break
    return list(found.values())


# ---------------------------------------------------------------------------
# Summaries — single source of truth for cards, table, charts and export
# ---------------------------------------------------------------------------
def _obs_dict(o, reviews_by_id) -> dict:
    review = reviews_by_id.get(o.review) if o.review else None
    return {
        'id': o.id, 'value': o.value, 'status': o.status, 'reason': o.reason or '',
        'recorded_on': o.recorded_on, 'recorded_by': o.recorded_by, 'notes': o.notes or '',
        'source_type': o.source_type, 'source_id': o.source_id, 'review': o.review,
        'review_code': (review.review_code if review else None),
        'review_status': ((review.data or {}).get('review_status') if review else None),
        'unit': o.unit, 'superseded_by': o.superseded_by, 'amendment_reason': o.amendment_reason or '',
    }


def _counts(o, reviews_by_id) -> bool:
    """Observations that feed cards/charts: current (not amended away) and not from a draft review."""
    if o.superseded_by:
        return False
    if o.review:
        rv = reviews_by_id.get(o.review)
        if rv is not None and (rv.data or {}).get('review_status') == 'Draft':
            return False
    return True


def summarize_measure(tm, observations, reviews_by_id) -> dict:
    defn = definition(tm.measure_id) or {}
    mine = [o for o in observations if o.episode_measure == tm.id]
    current = sorted([o for o in mine if _counts(o, reviews_by_id)],
                     key=lambda o: (o.recorded_on or '', str(o.created_at)))
    recorded = [o for o in current
                if o.status == 'Recorded' and o.value is not None
                and o.unit == tm.unit and o.measure_version == tm.measure_version]

    baseline = None
    if tm.baseline_observation:
        baseline = next((o for o in recorded if o.id == tm.baseline_observation), None)
    if baseline is None and recorded:
        baseline = recorded[0]
    after = [o for o in recorded if baseline is None or o.id != baseline.id]
    latest = after[-1] if after else None

    change = None
    trend = None
    if baseline is not None and latest is not None:
        change = round(latest.value - baseline.value, 2)
        if change == 0:
            trend = 'unchanged'
        elif defn.get('direction') in ('higher', 'lower'):
            better = change > 0 if defn['direction'] == 'higher' else change < 0
            trend = 'improved' if better else 'worsened'
        else:
            trend = 'changed'

    state = 'not_recorded' if baseline is None else ('baseline_only' if latest is None else 'compared')
    last_any = current[-1] if current else None
    return {
        'tracked_measure': tm.id,
        'measure_id': tm.measure_id, 'version': tm.measure_version, 'unit': tm.unit,
        'label': measure_label(tm), 'direction': defn.get('direction'),
        'state': state,
        'baseline': _obs_dict(baseline, reviews_by_id) if baseline else None,
        'latest': _obs_dict(latest, reviews_by_id) if latest else None,
        'change': change, 'trend': trend,
        'last_entry': _obs_dict(last_any, reviews_by_id) if last_any else None,
        'series': [_obs_dict(o, reviews_by_id) for o in current],
        'history': [_obs_dict(o, reviews_by_id) for o in sorted(mine, key=lambda o: (o.recorded_on or '', str(o.created_at)))],
        'target_value': tm.target_value, 'target_note': tm.target_note or '',
    }


def parse_goals(plan) -> list[str]:
    """Goals exactly as written in the care plan (split on new lines or '|'); never invented."""
    d = plan.data or {}
    goals: list[str] = []
    for key in ('goal', 'short_term_goals', 'long_term_goals', 'measurable_targets'):
        raw = d.get(key) or ''
        for part in str(raw).replace('\r', '').replace('|', '\n').split('\n'):
            g = part.strip(' -•\t')
            if g and g not in goals:
                goals.append(g)
    return goals
