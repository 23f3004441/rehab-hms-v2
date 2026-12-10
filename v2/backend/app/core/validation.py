"""Single source of truth for all server and client input validation rules and sanitizers."""
from __future__ import annotations

import importlib
import pkgutil
import re
import unicodedata
from collections.abc import Iterable
from copy import deepcopy
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Callable
from zoneinfo import ZoneInfo

from fastapi import status
from pydantic import BaseModel, ConfigDict

from app.core.errors import AppError

MAX_REQUEST_BODY_BYTES = 1_048_576  # 1 MB

_RE_PERSON_ALLOWED = re.compile(r"^[ .'\-]+$", re.ASCII)
_RE_PHONE_ALLOWED_CHARS = re.compile(r"^[0-9+ ]+$", re.ASCII)
_RE_PHONE_10 = re.compile(r"^[6-9][0-9]{9}$", re.ASCII)
_RE_ORG_PHONE_DIGITS = re.compile(r"^(?:0[1-9][0-9]{6,10}|[1-9][0-9]{7,11})$", re.ASCII)
_RE_EMAIL = re.compile(r"^[^\s@,;<>()]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$", re.ASCII)
_RE_PINCODE = re.compile(r"^[1-9][0-9]{5}$", re.ASCII)
_RE_AADHAAR_CHARS = re.compile(r"^[0-9 ]+$", re.ASCII)
_RE_AADHAAR_12 = re.compile(r"^[2-9][0-9]{11}$", re.ASCII)
_RE_OTHER_ID = re.compile(r"^[A-Za-z0-9]{5,20}$", re.ASCII)
_RE_MONEY_STR = re.compile(r"^[0-9]+(?:\.[0-9]{1,2})?$", re.ASCII)
_RE_USERNAME = re.compile(r"^[a-z][a-z0-9._-]{2,29}$", re.ASCII)
_RE_REG_NO = re.compile(r"^[A-Za-z0-9/-]{3,30}$", re.ASCII)
_RE_SHORT_CODE = re.compile(r"^[A-Za-z0-9._/-]{1,60}$", re.ASCII)
_RE_WHOLE_INT_STR = re.compile(r"^[0-9]+$", re.ASCII)
_RE_UNIT_OR_SEARCH_CTRL = re.compile(r"[\x00-\x1f\x7f]")
_RE_TIME_HHMM = re.compile(r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$", re.ASCII)
_RE_FOLLOWUP_LABEL = re.compile(r"^[A-Za-z0-9 /-]{2,60}$", re.ASCII)

MAX_MONEY_RUPEES = Decimal("9999999.99")
MAX_MONEY_PAISE = 999_999_999
MAX_POSITIVE_ID = 2_147_483_647
ALLOWED_SORT_DIRECTIONS = frozenset({"asc", "desc"})


class StrictRequestModel(BaseModel):
    """Base schema rejecting unknown extra fields across all request bodies."""

    model_config = ConfigDict(extra="forbid")


class FieldValidationError(AppError):
    """422 validation error carrying per-field plain messages."""

    def __init__(self, fields: dict[str, str], message: str = "Please correct the highlighted fields.") -> None:
        super().__init__(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "VALIDATION_ERROR",
            message,
            extra={"fields": fields},
        )
        self.fields = fields


def _today_ist() -> date:
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


def _check_no_control_chars(text: str, *, allow_newlines: bool) -> None:
    if "\x00" in text:
        raise ValueError("Invalid character is not allowed.")
    for ch in text:
        code = ord(ch)
        if code == 127:
            raise ValueError("Invalid control character is not allowed.")
        if code < 32:
            if allow_newlines and ch in ("\n", "\r"):
                continue
            raise ValueError("Control characters or tabs are not allowed here.")


def clean_text(
    raw: Any,
    *,
    min_length: int = 1,
    max_length: int = 200,
    allow_newlines: bool = False,
    required: bool = True,
    field_label: str = "Value",
) -> str | None:
    if raw is None:
        if required:
            raise ValueError(f"{field_label} is required.")
        return None
    if not isinstance(raw, str):
        raise ValueError(f"{field_label} must be text.")
    _check_no_control_chars(raw, allow_newlines=allow_newlines)
    if allow_newlines:
        normalized_nl = raw.replace("\r\n", "\n").replace("\r", "\n")
        lines = [re.sub(r" +", " ", ln.strip()) for ln in normalized_nl.split("\n")]
        cleaned = "\n".join(lines).strip()
    else:
        cleaned = re.sub(r" +", " ", raw.strip())

    if not cleaned:
        if required:
            raise ValueError(f"{field_label} cannot be blank.")
        return None
    if len(cleaned) < min_length:
        raise ValueError(f"{field_label} must be at least {min_length} characters.")
    if len(cleaned) > max_length:
        raise ValueError(f"{field_label} must be {max_length} characters or fewer.")
    return cleaned


def validate_person_name(raw: Any) -> str:
    cleaned = clean_text(raw, min_length=2, max_length=100, allow_newlines=False, required=True, field_label="Name")
    assert cleaned is not None
    if unicodedata.category(cleaned[0])[0] != "L" or (
        cleaned[-1] != "." and unicodedata.category(cleaned[-1])[0] not in ("L", "M")
    ):
        raise ValueError("Name must start with a letter and cannot end with a hyphen or apostrophe.")
    letter_count = 0
    for ch in cleaned:
        if ch in " .'-":
            continue
        cat = unicodedata.category(ch)
        if cat[0] == "L":
            letter_count += 1
            continue
        if cat in ("Mn", "Mc"):
            continue
        raise ValueError("Enter a valid name using letters, spaces, dots, hyphens, or apostrophes only.")
    if letter_count < 2:
        raise ValueError("Name must contain at least 2 letters.")
    return cleaned


def validate_phone_person(raw: Any) -> str:
    cleaned = clean_text(raw, min_length=10, max_length=25, allow_newlines=False, required=True, field_label="Phone")
    assert cleaned is not None
    if not _RE_PHONE_ALLOWED_CHARS.match(cleaned):
        raise ValueError("Enter a 10 digit mobile number, for example 9876543210.")
    if "+" in cleaned and not cleaned.startswith("+91"):
        raise ValueError("Enter a 10 digit mobile number with optional +91 prefix only.")
    if cleaned.count("+") > 1:
        raise ValueError("Enter a 10 digit mobile number, for example 9876543210.")

    compact = cleaned.replace(" ", "")
    if compact.startswith("+91"):
        digits = compact[3:]
    elif len(compact) == 12 and compact.startswith("91"):
        digits = compact[2:]
    elif len(compact) == 11 and compact.startswith("0"):
        digits = compact[1:]
    else:
        digits = compact

    if not _RE_PHONE_10.match(digits) or len(set(digits)) == 1:
        raise ValueError("Enter a valid 10 digit Indian mobile number starting with 6, 7, 8, or 9.")
    return digits


def validate_phone_org(raw: Any, *, required: bool = False) -> str | None:
    cleaned = clean_text(raw, min_length=8, max_length=25, allow_newlines=False, required=required, field_label="Phone")
    if cleaned is None:
        return None
    if cleaned.startswith("+"):
        return validate_phone_person(cleaned)
    if not _RE_AADHAAR_CHARS.match(cleaned):
        raise ValueError("Enter a valid mobile number or 8 to 12 digit landline number (digits and spaces only).")
    digits = cleaned.replace(" ", "")
    if len(digits) == 12 and digits.startswith("91") and _RE_PHONE_10.match(digits[2:]):
        return validate_phone_person(cleaned)
    if not _RE_ORG_PHONE_DIGITS.match(digits) or len(set(digits)) == 1:
        raise ValueError("Enter a valid mobile number or 8 to 12 digit landline number.")
    return digits


def validate_email(raw: Any, *, required: bool = False) -> str | None:
    cleaned = clean_text(raw, min_length=5, max_length=254, allow_newlines=False, required=required, field_label="Email")
    if cleaned is None:
        return None
    lowered = cleaned.lower()
    if " " in lowered or lowered.count("@") != 1 or not _RE_EMAIL.match(lowered):
        raise ValueError("Enter a valid email address, for example name@example.com.")
    return lowered


def validate_pincode(raw: Any, *, required: bool = False) -> str | None:
    cleaned = clean_text(raw, min_length=6, max_length=6, allow_newlines=False, required=required, field_label="Pincode")
    if cleaned is None:
        return None
    if not _RE_PINCODE.match(cleaned):
        raise ValueError("Enter a valid 6 digit pincode starting with 1 to 9.")
    return cleaned


def validate_aadhaar(raw: Any) -> tuple[str, str]:
    cleaned = clean_text(raw, min_length=12, max_length=20, allow_newlines=False, required=True, field_label="Aadhaar number")
    assert cleaned is not None
    if not _RE_AADHAAR_CHARS.match(cleaned):
        raise ValueError("Enter a 12 digit Aadhaar number using digits and spaces only.")
    norm = cleaned.replace(" ", "")
    if not _RE_AADHAAR_12.match(norm) or len(set(norm)) == 1:
        raise ValueError("Enter a valid 12 digit Aadhaar number starting with 2 to 9.")
    return cleaned, norm


def validate_other_id(raw: Any) -> tuple[str, str]:
    cleaned = clean_text(raw, min_length=5, max_length=20, allow_newlines=False, required=True, field_label="ID number")
    assert cleaned is not None
    if not _RE_OTHER_ID.match(cleaned):
        raise ValueError("Enter 5 to 20 letters or digits with no spaces or symbols.")
    return cleaned, cleaned.upper()


def validate_dob(raw: Any, *, on_date: date | None = None) -> date:
    d = _parse_real_date(raw, field_label="Date of birth")
    ref = on_date or _today_ist()
    if d > ref:
        raise ValueError("Date of birth cannot be in the future.")
    if d < date(1900, 1, 1):
        raise ValueError("Date of birth cannot be before 1900-01-01.")
    age = ref.year - d.year - ((ref.month, ref.day) < (d.month, d.day))
    if age > 120:
        raise ValueError("Age cannot exceed 120 years.")
    return d


def validate_holiday_date(raw: Any, *, on_date: date | None = None) -> date:
    d = _parse_real_date(raw, field_label="Holiday date")
    ref = on_date or _today_ist()
    min_d = date(ref.year - 5, ref.month, min(ref.day, 28))
    max_d = date(ref.year + 5, ref.month, min(ref.day, 28))
    if d < min_d or d > max_d:
        raise ValueError("Holiday date must be within 5 years of today.")
    return d


def validate_joined_on(raw: Any, *, on_date: date | None = None, required: bool = False) -> date | None:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        if required:
            raise ValueError("Joined date is required.")
        return None
    d = _parse_real_date(raw, field_label="Joined date")
    ref = on_date or _today_ist()
    if d > ref:
        raise ValueError("Joined date cannot be in the future.")
    if d < date(1950, 1, 1):
        raise ValueError("Joined date cannot be before 1950-01-01.")
    return d


def validate_due_date(raw: Any, *, required: bool = False) -> date | None:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        if required:
            raise ValueError("Date is required.")
        return None
    d = _parse_real_date(raw, field_label="Due date")
    if d < date(2000, 1, 1) or d > date(2100, 12, 31):
        raise ValueError("Due date must be between 2000-01-01 and 2100-12-31.")
    return d


def validate_time_hhmm(raw: Any, *, required: bool = True, field_label: str = "Time") -> time | None:
    if isinstance(raw, time) and not isinstance(raw, datetime):
        return time(raw.hour, raw.minute)
    cleaned = clean_text(raw, min_length=5, max_length=5, allow_newlines=False, required=required, field_label=field_label)
    if cleaned is None:
        return None
    if not _RE_TIME_HHMM.match(cleaned):
        raise ValueError(f"{field_label} must be HH:MM in 24-hour format (00:00 to 23:59).")
    hh, mm = int(cleaned[:2]), int(cleaned[3:])
    return time(hh, mm)


def validate_booking_date(
    raw: Any,
    *,
    on_date: date | None = None,
    horizon_days: int = 90,
    required: bool = True,
) -> date | None:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        if required:
            raise ValueError("Booking date is required.")
        return None
    d = _parse_real_date(raw, field_label="Booking date")
    ref = on_date or _today_ist()
    max_d = ref + timedelta(days=horizon_days)
    if d < ref:
        raise ValueError("Booking date cannot be in the past.")
    if d > max_d:
        raise ValueError(f"Booking date cannot be more than {horizon_days} days ahead ({max_d.isoformat()}).")
    return d


def validate_working_hours_date(
    raw: Any,
    *,
    on_date: date | None = None,
    required: bool = True,
    field_label: str = "Date",
) -> date | None:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        if required:
            raise ValueError(f"{field_label} is required.")
        return None
    d = _parse_real_date(raw, field_label=field_label)
    ref = on_date or _today_ist()
    max_d = date(ref.year + 10, ref.month, min(ref.day, 28))
    if d < date(1950, 1, 1) or d > max_d:
        raise ValueError(f"{field_label} must be between 1950-01-01 and {max_d.isoformat()}.")
    return d


def validate_weekday(raw: Any) -> int:
    return validate_whole_int(raw, minimum=0, maximum=6, field_label="Weekday")


def validate_followup_label(raw: Any) -> str:
    cleaned = clean_text(raw, min_length=2, max_length=60, allow_newlines=False, required=True, field_label="Follow-up label")
    assert cleaned is not None
    if not _RE_FOLLOWUP_LABEL.match(cleaned) or sum(1 for c in cleaned if c.isalnum()) < 2:
        raise ValueError("Follow-up label must be 2 to 60 characters using letters, digits, spaces, hyphens, or slashes.")
    return cleaned


def _parse_real_date(raw: Any, *, field_label: str) -> date:
    if isinstance(raw, datetime):
        raise ValueError(f"Enter a valid calendar date for {field_label.lower()}.")
    if isinstance(raw, date):
        return raw
    if isinstance(raw, str):
        cleaned = raw.strip()
        if _RE_UNIT_OR_SEARCH_CTRL.search(cleaned):
            raise ValueError(f"Enter a valid date in YYYY-MM-DD format for {field_label.lower()}.")
        try:
            return date.fromisoformat(cleaned)
        except ValueError as exc:
            raise ValueError(f"Enter a valid date in YYYY-MM-DD format for {field_label.lower()}.") from exc
    raise ValueError(f"Enter a valid date for {field_label.lower()}.")


def validate_money_rupees(raw: Any, *, allow_zero: bool = True, field_label: str = "Amount") -> int:
    """Validate rupees input (string, Decimal, int) and return integer paise."""
    if isinstance(raw, bool):
        raise ValueError(f"{field_label} must be a valid amount in rupees.")
    if isinstance(raw, float):
        if not Decimal(str(raw)).is_finite():
            raise ValueError(f"{field_label} must be a finite number.")
        raw_str = f"{raw}"
    elif isinstance(raw, Decimal):
        if not raw.is_finite():
            raise ValueError(f"{field_label} must be a finite number.")
        raw_str = format(raw, "f")
    elif isinstance(raw, int):
        raw_str = str(raw)
    elif isinstance(raw, str):
        raw_str = raw.strip()
    else:
        raise ValueError(f"{field_label} must be a valid amount in rupees.")

    if not raw_str or not _RE_MONEY_STR.match(raw_str):
        raise ValueError(f"{field_label} must be a non-negative amount with at most 2 decimal places and no commas or letters.")

    try:
        dec = Decimal(raw_str)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{field_label} must be a valid amount in rupees.") from exc

    if dec < Decimal("0") or (not allow_zero and dec == Decimal("0")):
        msg = "must be greater than zero." if not allow_zero else "cannot be negative."
        raise ValueError(f"{field_label} {msg}")
    if dec > MAX_MONEY_RUPEES:
        raise ValueError(f"{field_label} cannot exceed 99,99,999.99.")
    return int((dec * 100).to_integral_exact())


def validate_money_paise(raw: Any, *, allow_zero: bool = True, field_label: str = "Amount") -> int:
    val = validate_whole_int(raw, minimum=0 if allow_zero else 1, maximum=MAX_MONEY_PAISE, field_label=field_label)
    return val


def validate_whole_int(
    raw: Any,
    *,
    minimum: int = 0,
    maximum: int = MAX_POSITIVE_ID,
    field_label: str = "Number",
) -> int:
    if isinstance(raw, (bool, float)):
        raise ValueError(f"{field_label} must be a whole number.")
    if isinstance(raw, int):
        val = raw
    elif isinstance(raw, str):
        cleaned = raw.strip()
        if not cleaned or not _RE_WHOLE_INT_STR.match(cleaned):
            raise ValueError(f"{field_label} must be a whole number using digits only.")
        val = int(cleaned)
    else:
        raise ValueError(f"{field_label} must be a whole number.")
    if val < minimum or val > maximum:
        raise ValueError(f"{field_label} must be between {minimum} and {maximum}.")
    return val


def validate_percent(raw: Any) -> Decimal:
    return validate_clinical_decimal(raw, minimum=Decimal("0"), maximum=Decimal("100"), field_label="Percentage")


def validate_clinical_decimal(
    raw: Any,
    *,
    minimum: Decimal = Decimal("-100000"),
    maximum: Decimal = Decimal("100000"),
    field_label: str = "Value",
) -> Decimal:
    if isinstance(raw, bool):
        raise ValueError(f"{field_label} must be a valid number.")
    if isinstance(raw, Decimal):
        if not raw.is_finite():
            raise ValueError(f"{field_label} must be a finite number.")
        raw_str = format(raw, "f")
    elif isinstance(raw, (int, float)):
        try:
            d_tmp = Decimal(str(raw))
        except InvalidOperation as exc:
            raise ValueError(f"{field_label} must be a valid number.") from exc
        if not d_tmp.is_finite():
            raise ValueError(f"{field_label} must be a finite number.")
        raw_str = format(d_tmp, "f")
    elif isinstance(raw, str):
        raw_str = raw.strip()
    else:
        raise ValueError(f"{field_label} must be a valid number.")

    if not re.match(r"^-?[0-9]+(?:\.[0-9]{1,2})?$", raw_str, re.ASCII):
        raise ValueError(f"{field_label} must be a valid number with at most 2 decimal places.")
    dec = Decimal(raw_str)
    if dec < minimum or dec > maximum:
        raise ValueError(f"{field_label} must be between {minimum} and {maximum}.")
    return dec


def validate_username(raw: Any) -> str:
    cleaned = clean_text(raw, min_length=3, max_length=30, allow_newlines=False, required=True, field_label="Username")
    assert cleaned is not None
    lowered = cleaned.lower()
    if not _RE_USERNAME.match(lowered):
        raise ValueError("Username must be 3 to 30 lowercase letters, digits, dots, underscores, or hyphens, starting with a letter.")
    return lowered


def validate_registration_no(raw: Any, *, required: bool = False) -> str | None:
    cleaned = clean_text(raw, min_length=3, max_length=30, allow_newlines=False, required=required, field_label="Registration number")
    if cleaned is None:
        return None
    if not _RE_REG_NO.match(cleaned):
        raise ValueError("Registration number must be 3 to 30 letters, digits, slashes, or hyphens.")
    return cleaned


def validate_short_code(raw: Any, *, field_label: str = "Code") -> str:
    cleaned = clean_text(raw, min_length=1, max_length=60, allow_newlines=False, required=True, field_label=field_label)
    assert cleaned is not None
    if not _RE_SHORT_CODE.match(cleaned):
        raise ValueError(f"{field_label} must use letters, digits, dots, underscores, slashes, or hyphens only.")
    return cleaned


def validate_reason(raw: Any, *, min_length: int = 3, max_length: int = 2000, required: bool = True) -> str | None:
    cleaned = clean_text(
        raw,
        min_length=min_length,
        max_length=max_length,
        allow_newlines=True,
        required=required,
        field_label="Reason",
    )
    if cleaned is None:
        return None
    non_space = re.sub(r"\s+", "", cleaned)
    if len(set(non_space.lower())) <= 1:
        raise ValueError("Please enter a meaningful reason rather than repeated identical characters.")
    return cleaned


def validate_search_query(raw: str | None) -> str | None:
    if raw is None:
        return None
    cleaned = clean_text(raw, min_length=1, max_length=100, allow_newlines=False, required=False, field_label="Search")
    return cleaned


def escape_like(value: str) -> str:
    """Escape SQL LIKE wildcard characters so search input matches literally."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def validate_sort_field(value: str | None, allowed: frozenset[str], default: str) -> str:
    if value is None or not value.strip():
        return default
    cleaned = value.strip()
    if cleaned not in allowed:
        raise FieldValidationError({"sort": f"Sort field must be one of: {', '.join(sorted(allowed))}."})
    return cleaned


def validate_password_text(raw: Any, *, min_length: int = 8) -> str:
    if not isinstance(raw, str):
        raise ValueError("Password must be text.")
    if "\x00" in raw or any((ord(c) < 32 or ord(c) == 127) for c in raw):
        raise ValueError("Password contains invalid control characters.")
    if not raw or not raw.strip():
        raise ValueError("Password is required.")
    if len(raw) < min_length or len(raw) > 128:
        raise ValueError(f"Password must be between {min_length} and 128 characters.")
    return raw


# ---- 1:1 Rule Registry & Machine-Readable Catalogue ----

def _v_short_text(raw: Any) -> str:
    val = clean_text(raw, min_length=1, max_length=200, allow_newlines=False, required=True, field_label="Text")
    assert val is not None
    return val


def _v_long_text(raw: Any) -> str:
    val = clean_text(raw, min_length=1, max_length=2000, allow_newlines=True, required=True, field_label="Text")
    assert val is not None
    return val


VALIDATOR_REGISTRY: dict[str, Callable[[Any], Any]] = {
    "person_name": validate_person_name,
    "phone_person": validate_phone_person,
    "phone_org": lambda v: validate_phone_org(v, required=True),
    "email": lambda v: validate_email(v, required=True),
    "pincode": lambda v: validate_pincode(v, required=True),
    "aadhaar": validate_aadhaar,
    "other_id": validate_other_id,
    "dob": validate_dob,
    "holiday_date": validate_holiday_date,
    "joined_on": lambda v: validate_joined_on(v, required=True),
    "due_date": lambda v: validate_due_date(v, required=True),
    "money": lambda v: validate_money_rupees(v, allow_zero=True),
    "money_nonzero": lambda v: validate_money_rupees(v, allow_zero=False),
    "sessions_count": lambda v: validate_whole_int(v, minimum=1, maximum=200, field_label="Sessions count"),
    "valid_days": lambda v: validate_whole_int(v, minimum=1, maximum=3650, field_label="Valid days"),
    "reorder_level": lambda v: validate_whole_int(v, minimum=0, maximum=1_000_000, field_label="Reorder level"),
    "expected_duration_weeks": lambda v: validate_whole_int(v, minimum=1, maximum=104, field_label="Expected duration weeks"),
    "age_years": lambda v: validate_whole_int(v, minimum=0, maximum=120, field_label="Age"),
    "vital_age_years": lambda v: validate_whole_int(v, minimum=0, maximum=150, field_label="Age bracket"),
    "sort_order": lambda v: validate_whole_int(v, minimum=0, maximum=10_000, field_label="Sort order"),
    "tax_basis_points": lambda v: validate_whole_int(v, minimum=0, maximum=10_000, field_label="Tax basis points"),
    "percent_int": lambda v: validate_whole_int(v, minimum=0, maximum=100, field_label="Percentage"),
    "percent": validate_percent,
    "clinical_decimal": validate_clinical_decimal,
    "username": validate_username,
    "username_login": lambda v: clean_text(v, min_length=1, max_length=100, allow_newlines=False, required=True, field_label="Username"),
    "registration_no": lambda v: validate_registration_no(v, required=True),
    "short_code": validate_short_code,
    "autocorrect_typed": lambda v: clean_text(v, min_length=1, max_length=60, allow_newlines=False, required=True, field_label="Shortcut"),
    "autocorrect_replacement": lambda v: clean_text(v, min_length=1, max_length=60, allow_newlines=False, required=True, field_label="Replacement"),
    "short_text": _v_short_text,
    "long_text": _v_long_text,
    "reason_short": lambda v: validate_reason(v, min_length=3, max_length=2000, required=True),
    "reason_long": lambda v: validate_reason(v, min_length=10, max_length=2000, required=True),
    "reason_500": lambda v: validate_reason(v, min_length=10, max_length=500, required=True),
    "time_hhmm": lambda v: validate_time_hhmm(v, required=True),
    "booking_date": lambda v: validate_booking_date(v, required=True),
    "working_hours_date": lambda v: validate_working_hours_date(v, required=True),
    "weekday": validate_weekday,
    "followup_label": validate_followup_label,
    "search_query": validate_search_query,
    "password": lambda v: validate_password_text(v, min_length=8),
    "password_login": lambda v: validate_password_text(v, min_length=1),
    "positive_id": lambda v: validate_whole_int(v, minimum=1, maximum=MAX_POSITIVE_ID, field_label="ID"),
    "page": lambda v: validate_whole_int(v, minimum=1, maximum=1_000_000, field_label="Page"),
    "page_size": lambda v: validate_whole_int(v, minimum=1, maximum=100, field_label="Page size"),
}

_MODULE_RULE_SPECS: dict[str, dict[str, Any] | Callable[[date, int], dict[str, Any]]] = {}


def register_validation_rule(
    key: str,
    validator: Callable[[Any], Any],
    rule_spec: dict[str, Any] | Callable[[date, int], dict[str, Any]],
    *,
    allow_override: bool = False,
    target_validators: dict[str, Callable[[Any], Any]] | None = None,
    target_specs: dict[str, Any] | None = None,
) -> None:
    """Register a validation callable and its /api/validation-rules catalogue entry."""
    validators_map = VALIDATOR_REGISTRY if target_validators is None else target_validators
    specs_map = _MODULE_RULE_SPECS if target_specs is None else target_specs
    if not allow_override and key in validators_map:
        raise ValueError(f"Duplicate validation rule key: {key!r}")
    validators_map[key] = validator
    specs_map[key] = rule_spec


def register_validation_module(
    rules_map: dict[str, tuple[Callable[[Any], Any], dict[str, Any] | Callable[[date, int], dict[str, Any]]]],
    *,
    allow_override: bool = False,
    target_validators: dict[str, Callable[[Any], Any]] | None = None,
    target_specs: dict[str, Any] | None = None,
) -> list[str]:
    """Register a dictionary of {rule_key: (validator, catalogue_spec)} for a module."""
    added: list[str] = []
    for key, (validator, spec) in rules_map.items():
        register_validation_rule(
            key,
            validator,
            spec,
            allow_override=allow_override,
            target_validators=target_validators,
            target_specs=target_specs,
        )
        added.append(key)
    return added


def discover_module_validation_rules(
    package_name: str = "app.validation_modules",
    package_path: Iterable[str] | None = None,
    *,
    target_validators: dict[str, Callable[[Any], Any]] | None = None,
    target_specs: dict[str, Any] | None = None,
) -> list[str]:
    """Auto-discover per-module validation files exposing RULES or register_validation_rules."""
    if package_path is None:
        try:
            pkg = importlib.import_module(package_name)
        except ModuleNotFoundError:
            return []
        search_paths = list(getattr(pkg, "__path__", []))
    else:
        search_paths = list(package_path)

    registered_keys: list[str] = []
    modules = sorted(
        (info for info in pkgutil.iter_modules(search_paths) if not info.name.startswith("_")),
        key=lambda info: info.name,
    )
    for info in modules:
        mod = importlib.import_module(f"{package_name}.{info.name}")
        rules_map = getattr(mod, "RULES", None)
        if isinstance(rules_map, dict):
            registered_keys.extend(
                register_validation_module(
                    rules_map,
                    allow_override=True,
                    target_validators=target_validators,
                    target_specs=target_specs,
                )
            )
        reg_fn = getattr(mod, "register_validation_rules", None)
        if callable(reg_fn):
            reg_fn(
                lambda k, v, s: register_validation_rule(
                    k,
                    v,
                    s,
                    allow_override=True,
                    target_validators=target_validators,
                    target_specs=target_specs,
                )
            )
    return registered_keys


def build_validation_catalogue(
    *,
    on_date: date | None = None,
    booking_horizon_days: int = 90,
) -> dict[str, Any]:
    """Return machine-readable validation rules used by frontend screens and /api/validation-rules."""
    ref = on_date or _today_ist()
    min_dob = date(max(1900, ref.year - 120), 1, 1).isoformat()
    max_dob = ref.isoformat()
    min_hol = date(ref.year - 5, ref.month, min(ref.day, 28)).isoformat()
    max_hol = date(ref.year + 5, ref.month, min(ref.day, 28)).isoformat()
    min_book = ref.isoformat()
    max_book = (ref + timedelta(days=booking_horizon_days)).isoformat()
    max_wh = date(ref.year + 10, ref.month, min(ref.day, 28)).isoformat()

    rules: dict[str, dict[str, Any]] = {
        "person_name": {
            "kind": "person_name",
            "min_length": 2,
            "max_length": 100,
            "min_letters": 2,
            "pattern": r"^[\p{L}][\p{L}\p{M} .'\-]*[\p{L}\p{M}.]$",
            "flags": "u",
            "html_type": "text",
            "filter_mode": "person_name",
            "message": "Enter a valid name (2 to 100 letters; spaces, dots, hyphens, and apostrophes only).",
        },
        "phone_person": {
            "kind": "phone_person",
            "min_length": 10,
            "max_length": 10,
            "first_digit": "[6-9]",
            "strip_india_prefix_on_paste": True,
            "pattern": r"^[6-9][0-9]{9}$",
            "html_type": "tel",
            "input_mode": "numeric",
            "filter_mode": "phone",
            "reject_all_identical": True,
            "message": "Enter a 10 digit mobile number starting with 6 to 9 (for example 9876543210).",
        },
        "phone_org": {
            "kind": "phone_org",
            "min_length": 8,
            "max_length": 12,
            "strip_india_prefix_on_paste": True,
            "pattern": r"^(?:0[1-9][0-9]{6,10}|[1-9][0-9]{7,11})$",
            "html_type": "tel",
            "input_mode": "numeric",
            "filter_mode": "phone_org",
            "reject_all_identical": True,
            "message": "Enter a valid mobile number or 8 to 12 digit landline number.",
        },
        "email": {
            "kind": "email",
            "min_length": 5,
            "max_length": 254,
            "pattern": r"^[^\s@,;<>()]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$",
            "html_type": "email",
            "lowercase": True,
            "filter_mode": "no_spaces",
            "message": "Enter a valid email address, for example name@example.com.",
        },
        "pincode": {
            "kind": "pincode",
            "min_length": 6,
            "max_length": 6,
            "first_digit": "[1-9]",
            "pattern": r"^[1-9][0-9]{5}$",
            "html_type": "tel",
            "input_mode": "numeric",
            "filter_mode": "fixed_digits",
            "message": "Enter a valid 6 digit pincode starting with 1 to 9.",
        },
        "aadhaar": {
            "kind": "aadhaar",
            "min_length": 12,
            "max_length": 12,
            "first_digit": "[2-9]",
            "pattern": r"^[2-9][0-9]{11}$",
            "html_type": "tel",
            "input_mode": "numeric",
            "autocomplete": "off",
            "filter_mode": "fixed_digits",
            "reject_all_identical": True,
            "message": "Enter a 12 digit Aadhaar number starting with 2 to 9 (digits only).",
        },
        "other_id": {
            "kind": "other_id",
            "min_length": 5,
            "max_length": 20,
            "pattern": r"^[A-Za-z0-9]{5,20}$",
            "html_type": "tel",
            "input_mode": "text",
            "autocomplete": "off",
            "filter_mode": "alnum",
            "message": "Enter 5 to 20 letters or digits with no spaces or symbols.",
        },
        "dob": {
            "kind": "date",
            "min": min_dob,
            "max": max_dob,
            "html_type": "date",
            "message": f"Date of birth must be between {min_dob} and {max_dob}.",
        },
        "holiday_date": {
            "kind": "date",
            "min": min_hol,
            "max": max_hol,
            "html_type": "date",
            "message": f"Holiday date must be between {min_hol} and {max_hol}.",
        },
        "joined_on": {
            "kind": "date",
            "min": "1950-01-01",
            "max": max_dob,
            "html_type": "date",
            "message": f"Joined date must be between 1950-01-01 and {max_dob}.",
        },
        "due_date": {
            "kind": "date",
            "min": "2000-01-01",
            "max": "2100-12-31",
            "html_type": "date",
            "message": "Due date must be between 2000-01-01 and 2100-12-31.",
        },
        "money": {
            "kind": "decimal",
            "min": 0,
            "max": 9999999.99,
            "decimals": 2,
            "allow_zero": True,
            "max_length": 10,
            "pattern": r"^[0-9]+(?:\.[0-9]{1,2})?$",
            "html_type": "text",
            "input_mode": "decimal",
            "filter_mode": "money",
            "message": "Enter an amount up to 99,99,999.99 with at most 2 decimal places.",
        },
        "money_nonzero": {
            "kind": "decimal",
            "min": 0.01,
            "max": 9999999.99,
            "decimals": 2,
            "allow_zero": False,
            "max_length": 10,
            "pattern": r"^[0-9]+(?:\.[0-9]{1,2})?$",
            "html_type": "text",
            "input_mode": "decimal",
            "filter_mode": "money",
            "message": "Enter an amount greater than 0 with at most 2 decimal places.",
        },
        "sessions_count": {
            "kind": "integer",
            "min": 1,
            "max": 200,
            "max_length": 3,
            "step": 1,
            "html_type": "text",
            "input_mode": "numeric",
            "filter_mode": "digits",
            "message": "Enter a whole number between 1 and 200.",
        },
        "valid_days": {
            "kind": "integer",
            "min": 1,
            "max": 3650,
            "max_length": 4,
            "step": 1,
            "html_type": "text",
            "input_mode": "numeric",
            "filter_mode": "digits",
            "message": "Enter a whole number between 1 and 3650.",
        },
        "reorder_level": {
            "kind": "integer",
            "min": 0,
            "max": 1000000,
            "max_length": 7,
            "step": 1,
            "html_type": "text",
            "input_mode": "numeric",
            "filter_mode": "digits",
            "message": "Enter a whole number between 0 and 1000000.",
        },
        "expected_duration_weeks": {
            "kind": "integer",
            "min": 1,
            "max": 104,
            "max_length": 3,
            "step": 1,
            "html_type": "text",
            "input_mode": "numeric",
            "filter_mode": "digits",
            "message": "Enter a whole number between 1 and 104 weeks.",
        },
        "age_years": {
            "kind": "integer",
            "min": 0,
            "max": 120,
            "max_length": 3,
            "step": 1,
            "html_type": "text",
            "input_mode": "numeric",
            "filter_mode": "digits",
            "message": "Enter a whole number between 0 and 120.",
        },
        "vital_age_years": {
            "kind": "integer",
            "min": 0,
            "max": 150,
            "max_length": 3,
            "step": 1,
            "html_type": "text",
            "input_mode": "numeric",
            "filter_mode": "digits",
            "message": "Enter a whole number between 0 and 150.",
        },
        "sort_order": {
            "kind": "integer",
            "min": 0,
            "max": 10000,
            "max_length": 5,
            "step": 1,
            "html_type": "text",
            "input_mode": "numeric",
            "filter_mode": "digits",
            "message": "Enter a whole number between 0 and 10000.",
        },
        "tax_basis_points": {
            "kind": "integer",
            "min": 0,
            "max": 10000,
            "max_length": 5,
            "step": 1,
            "html_type": "text",
            "input_mode": "numeric",
            "filter_mode": "digits",
            "message": "Enter a whole number between 0 and 10000.",
        },
        "percent_int": {
            "kind": "integer",
            "min": 0,
            "max": 100,
            "max_length": 3,
            "step": 1,
            "html_type": "text",
            "input_mode": "numeric",
            "filter_mode": "digits",
            "message": "Enter a whole number between 0 and 100.",
        },
        "percent": {
            "kind": "decimal",
            "min": 0,
            "max": 100,
            "decimals": 2,
            "max_length": 6,
            "pattern": r"^[0-9]+(?:\.[0-9]{1,2})?$",
            "html_type": "text",
            "input_mode": "decimal",
            "filter_mode": "money",
            "message": "Enter a percentage between 0 and 100 with up to 2 decimal places.",
        },
        "clinical_decimal": {
            "kind": "decimal",
            "min": -100000,
            "max": 100000,
            "decimals": 2,
            "max_length": 12,
            "pattern": r"^-?[0-9]+(?:\.[0-9]{1,2})?$",
            "html_type": "text",
            "input_mode": "decimal",
            "filter_mode": "signed_decimal",
            "message": "Enter a valid number with at most 2 decimal places.",
        },
        "username": {
            "kind": "code",
            "min_length": 3,
            "max_length": 30,
            "pattern": r"^[a-z][a-z0-9._-]{2,29}$",
            "html_type": "text",
            "lowercase": True,
            "filter_mode": "username",
            "message": "Use 3 to 30 lowercase letters, digits, dots, underscores, or hyphens, starting with a letter.",
        },
        "username_login": {
            "kind": "text",
            "min_length": 1,
            "max_length": 100,
            "html_type": "text",
            "message": "Enter your username.",
        },
        "registration_no": {
            "kind": "code",
            "min_length": 3,
            "max_length": 30,
            "pattern": r"^[A-Za-z0-9/-]{3,30}$",
            "html_type": "text",
            "filter_mode": "reg_no",
            "message": "Use 3 to 30 letters, digits, slashes, or hyphens.",
        },
        "short_code": {
            "kind": "code",
            "min_length": 1,
            "max_length": 60,
            "pattern": r"^[A-Za-z0-9._/-]{1,60}$",
            "html_type": "text",
            "message": "Use 1 to 60 letters, digits, dots, underscores, slashes, or hyphens.",
        },
        "autocorrect_typed": {
            "kind": "text",
            "min_length": 1,
            "max_length": 60,
            "html_type": "text",
            "message": "Shortcut must be 1 to 60 characters.",
        },
        "autocorrect_replacement": {
            "kind": "text",
            "min_length": 1,
            "max_length": 60,
            "html_type": "text",
            "message": "Replacement must be 1 to 60 characters.",
        },
        "short_text": {
            "kind": "text",
            "min_length": 1,
            "max_length": 200,
            "html_type": "text",
            "message": "Must be 1 to 200 characters.",
        },
        "long_text": {
            "kind": "long_text",
            "min_length": 1,
            "max_length": 2000,
            "multiline": True,
            "html_type": "textarea",
            "message": "Must be 1 to 2000 characters.",
        },
        "reason_short": {
            "kind": "reason",
            "min_length": 3,
            "max_length": 2000,
            "multiline": True,
            "reject_repeated_char": True,
            "html_type": "textarea",
            "message": "Please enter a clear reason of at least 3 characters.",
        },
        "reason_long": {
            "kind": "reason",
            "min_length": 10,
            "max_length": 2000,
            "multiline": True,
            "reject_repeated_char": True,
            "html_type": "textarea",
            "message": "Please enter a clear reason of at least 10 characters.",
        },
        "reason_500": {
            "kind": "reason",
            "min_length": 10,
            "max_length": 500,
            "multiline": True,
            "reject_repeated_char": True,
            "html_type": "textarea",
            "message": "Please enter a clear reason between 10 and 500 characters.",
        },
        "time_hhmm": {
            "kind": "text",
            "min_length": 5,
            "max_length": 5,
            "pattern": r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$",
            "html_type": "text",
            "input_mode": "numeric",
            "filter_mode": "time_hhmm",
            "message": "Enter time as HH:MM in 24-hour format (00:00 to 23:59).",
        },
        "booking_date": {
            "kind": "date",
            "min": min_book,
            "max": max_book,
            "html_type": "date",
            "message": f"Booking date must be between {min_book} and {max_book}.",
        },
        "working_hours_date": {
            "kind": "date",
            "min": "1950-01-01",
            "max": max_wh,
            "html_type": "date",
            "message": f"Date must be between 1950-01-01 and {max_wh}.",
        },
        "weekday": {
            "kind": "integer",
            "min": 0,
            "max": 6,
            "max_length": 1,
            "step": 1,
            "html_type": "text",
            "input_mode": "numeric",
            "filter_mode": "digits",
            "message": "Weekday must be between 0 (Monday) and 6 (Sunday).",
        },
        "followup_label": {
            "kind": "code",
            "min_length": 2,
            "max_length": 60,
            "pattern": r"^[A-Za-z0-9 /-]{2,60}$",
            "html_type": "text",
            "message": "Use 2 to 60 characters: letters, digits, spaces, hyphens, or slashes.",
        },
        "search_query": {
            "kind": "search",
            "min_length": 0,
            "max_length": 100,
            "html_type": "search",
            "message": "Search text must be 100 characters or fewer.",
        },
        "password": {
            "kind": "password",
            "min_length": 8,
            "max_length": 128,
            "html_type": "password",
            "message": "Password must be 8 to 128 characters.",
        },
        "password_login": {
            "kind": "password",
            "min_length": 1,
            "max_length": 128,
            "html_type": "password",
            "message": "Password is required (max 128 characters).",
        },
        "positive_id": {
            "kind": "integer",
            "min": 1,
            "max": MAX_POSITIVE_ID,
            "max_length": 10,
            "step": 1,
            "html_type": "text",
            "input_mode": "numeric",
            "filter_mode": "digits",
            "message": "Enter a positive whole number.",
        },
        "page": {
            "kind": "integer",
            "min": 1,
            "max": 1000000,
            "max_length": 7,
            "step": 1,
            "html_type": "text",
            "input_mode": "numeric",
            "filter_mode": "digits",
            "message": "Page must be at least 1.",
        },
        "page_size": {
            "kind": "integer",
            "min": 1,
            "max": 100,
            "max_length": 3,
            "step": 1,
            "html_type": "text",
            "input_mode": "numeric",
            "filter_mode": "digits",
            "message": "Page size must be between 1 and 100.",
        },
    }
    for mod_key, spec in _MODULE_RULE_SPECS.items():
        rules[mod_key] = deepcopy(spec(ref, booking_horizon_days) if callable(spec) else spec)
    return {
        "max_body_bytes": MAX_REQUEST_BODY_BYTES,
        "rules": rules,
    }


discover_module_validation_rules()
