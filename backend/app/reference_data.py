"""Single backend reference-data registry for canonical enumerations and legacy alias mapping."""
from __future__ import annotations

from copy import deepcopy


REFERENCE_DATA: dict[str, list[dict]] = {
    'referral_sources': [
        {'value': 'Self / Walk-in', 'label': 'Self / Walk-in', 'aliases': ['Walk-in', 'Self', 'Direct', 'Walk-in / Direct Visit']},
        {'value': 'Doctor referral', 'label': 'Doctor referral', 'aliases': ['Doctor Referral']},
        {'value': 'Hospital Discharge', 'label': 'Hospital Discharge', 'aliases': []},
        {'value': 'Hospital transfer', 'label': 'Hospital transfer', 'aliases': ['Hospital Transfer']},
        {'value': 'Orthopaedic Surgeon', 'label': 'Orthopaedic Surgeon', 'aliases': []},
        {'value': 'Neurologist', 'label': 'Neurologist', 'aliases': []},
        {'value': 'General Practitioner', 'label': 'General Practitioner', 'aliases': []},
        {'value': 'Physiotherapist', 'label': 'Physiotherapist', 'aliases': []},
        {'value': 'Online / Website', 'label': 'Online / Website', 'aliases': ['Online', 'Online / Social Media', 'Website']},
        {'value': 'Phone Enquiry', 'label': 'Phone Enquiry', 'aliases': []},
        {'value': 'Other', 'label': 'Other', 'aliases': []},
    ],
    'care_settings': [
        {'value': 'OPD', 'label': 'Outpatient', 'aliases': ['OP', 'OPD', 'Outpatient', 'Outpatient (OPD)', 'Day Care', 'Outpatient Rehabilitation (OPD)']},
        {'value': 'IPD', 'label': 'Inpatient', 'aliases': ['IP', 'IPD', 'Inpatient', 'Inpatient (IPD)', 'Inpatient Rehabilitation (IPD)']},
        {'value': 'Home', 'label': 'Home Visit', 'aliases': ['Home', 'Home Visit', 'Home Care', 'Home Rehab', 'Home Visit / Care', 'Home Visit Care Programme']},
    ],
    'payment_methods': [
        {'value': 'Cash', 'label': 'Cash', 'aliases': ['Cash Desk']},
        {'value': 'UPI', 'label': 'UPI / QR', 'aliases': ['UPI / QR Code', 'UPI/QR']},
        {'value': 'Card', 'label': 'Card', 'aliases': ['Card (POS)', 'Debit / Credit Card POS', 'Credit / Debit Card']},
        {'value': 'Bank transfer', 'label': 'Bank Transfer', 'aliases': ['Bank Transfer', 'Net Banking / NEFT', 'Bank Transfer / NEFT']},
        {'value': 'Insurance', 'label': 'Insurance', 'aliases': ['Insurance Settlement']},
    ],
}


def _build_lookup() -> dict[str, dict[str, str]]:
    lookup: dict[str, dict[str, str]] = {}
    for group, entries in REFERENCE_DATA.items():
        gmap: dict[str, str] = {}
        for entry in entries:
            canon = entry['value']
            gmap[canon.strip().lower()] = canon
            gmap[entry['label'].strip().lower()] = canon
            for alias in entry.get('aliases', ()):
                gmap[alias.strip().lower()] = canon
        lookup[group] = gmap
    return lookup


_LOOKUP = _build_lookup()


def get_reference_registry() -> dict[str, list[dict]]:
    """Return a clean copy of all reference enumerations for API consumers."""
    return deepcopy(REFERENCE_DATA)


def get_canonical_values(group: str) -> tuple[str, ...]:
    return tuple(entry['value'] for entry in REFERENCE_DATA[group])


def normalize_reference_value(
    group: str,
    raw: object,
    *,
    default: str | None = None,
    allow_blank: bool = False,
) -> str | None:
    """Map canonical values or legacy aliases to the canonical string, or raise ValueError."""
    if raw is None:
        if allow_blank:
            return default
        raise ValueError(f'Value is required. Allowed: {", ".join(get_canonical_values(group))}.')
    cleaned = ' '.join(str(raw).split()).strip()
    if cleaned == '':
        if allow_blank:
            return default
        raise ValueError(f'Value is required. Allowed: {", ".join(get_canonical_values(group))}.')
    mapped = _LOOKUP[group].get(cleaned.lower())
    if mapped is not None:
        return mapped
    allowed = ', '.join(f"'{v}'" for v in get_canonical_values(group))
    raise ValueError(f'Input should be {allowed}.')


def normalize_referral_source(raw: object, *, allow_blank: bool = False) -> str | None:
    return normalize_reference_value('referral_sources', raw, default=None, allow_blank=allow_blank)


def normalize_care_setting(raw: object, *, default: str | None = 'OPD', allow_blank: bool = True) -> str | None:
    return normalize_reference_value('care_settings', raw, default=default, allow_blank=allow_blank)


def normalize_payment_method(raw: object, *, default: str | None = None, allow_blank: bool = False) -> str | None:
    return normalize_reference_value('payment_methods', raw, default=default, allow_blank=allow_blank)
