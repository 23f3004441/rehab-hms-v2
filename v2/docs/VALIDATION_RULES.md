# HosPAI Rehab v2 Input Validation Standard

Phase V-1 establishes a single, permanent validation architecture across backend and frontend. Every future module and screen MUST follow this document.

## 1. Single Source of Truth

- **Backend module**: `v2/backend/app/core/validation.py`
- **Live catalogue endpoint**: `GET /api/validation-rules` (available to every authenticated user, including `must_change_password = true`)
- **Frontend engine**: `v2/frontend/js/validate.js` (loaded once on boot by `shell.js` via `setValidationCatalogue`)
- **Shared UI builders**: `createInput`, `createTextarea`, `createFormField`, and `confirmDialog` in `v2/frontend/js/ui.js`

No screen JS file may hardcode business field regexes or field length rules outside `validate.js` and the server catalogue. Every text, search, date, number, email, and textarea control in a screen MUST be built through `ui.js` builders (`createFormField`, `createInput`, `createTextarea`).

## 2. Canonical Error & Request Limits

- **Max JSON/request body size**: `1,048,576` bytes (`1 MB`), enforced globally by ASGI middleware in `v2/backend/app/main.py`. Oversized requests return `413` with `{"error": {"code": "PAYLOAD_TOO_LARGE", ...}}`.
- **Unknown fields rejected**: All request Pydantic models inherit `StrictRequestModel` (`ConfigDict(extra="forbid")`), rejecting extra keys with `422`.
- **Canonical validation error envelope**:
  ```json
  {
    "error": {
      "code": "VALIDATION_ERROR",
      "message": "Please correct the highlighted fields.",
      "fields": {
        "phone": "Enter a 10 digit mobile number starting with 6, 7, 8, or 9 (for example 9876543210)."
      }
    }
  }
  ```
- **Path and query bounds**: Positive entity IDs require `ge=1, le=2_147_483_647` (`PositiveId` / `Query(..., ge=1, le=MAX_POSITIVE_ID)`), `page >= 1`, `page_size <= 100` (`<= 50` for audit, `<= 25` for list screens), and `q` has `max_length = 100`.
- **LIKE wildcard escaping**: Every SQL `.ilike(...)` MUST wrap the query term with `escape_like(q)` and pass `escape="\\"`.

## 3. Registered Catalogue Rules (`46` keys)

| Category | Rule Keys | Core Guarantees |
|---|---|---|
| Identity & Contact | `person_name`, `phone_person`, `phone_org`, `email`, `pincode`, `aadhaar`, `other_id` | Client screens enforce strict fixed digits via shared `fixedDigits` helper in `validate.js`: `phone_person` (`maxlength=10`, digits only, strips `+91`/`91`/`0` + 10 digits on paste, starts `6-9`), `phone_org` (`maxlength=12`, 8-12 digits), `aadhaar` (`maxlength=12`, digits only, starts `2-9`), `pincode` (`maxlength=6`, digits only, starts `1-9`). Server strictly validates normalized values and rejects over-length / invalid prefixes with `422 VALIDATION_ERROR`. |
| Calendar Dates | `dob`, `holiday_date`, `joined_on`, `due_date`, `booking_date`, `working_hours_date` | Strict `YYYY-MM-DD` real calendar date check; `dob` between `1900-01-01` (max 120 yrs) and today IST; `booking_date` from branch local today up to `booking_horizon_days` ahead; `working_hours_date` `1950-01-01 .. today+10y` |
| Time & Schedule | `time_hhmm`, `weekday` | `time_hhmm`: strict 24-hour `HH:MM` (`00:00`..`23:59`, `maxlength=5`, digits and colon only via shared `timeField` helper; grid alignment checked server-side against `calendar_grid_minutes`); `weekday`: integer `0` (Monday) to `6` (Sunday) (`maxlength=1`) |
| Money & Numbers | `money`, `money_nonzero`, `sessions_count`, `valid_days`, `reorder_level`, `expected_duration_weeks`, `age_years`, `vital_age_years`, `sort_order`, `tax_basis_points`, `percent_int`, `percent`, `clinical_decimal` | Exact `Decimal` rupees converted to integer paise (`0 .. 999,999,999`, `<= 2` decimals, `maxlength=10`); integer inputs enforce `maxlength` equal to max-value digits (`age_years` 3, `sessions_count` 3, `valid_days` 4, `reorder_level` 7, etc.), digits only, and numeric range checks |
| Codes & Accounts | `username`, `username_login`, `registration_no`, `short_code`, `followup_label`, `autocorrect_typed`, `autocorrect_replacement`, `password`, `password_login` | `username` lowercase `^[a-z][a-z0-9._-]{2,29}$`; `registration_no` `3..30` letters/digits/`/`/`-`; `followup_label` `2..60` chars matching `^[A-Za-z0-9 /-]{2,60}$` |
| Text, Reasons, Search & Paging | `short_text`, `long_text`, `reason_short`, `reason_long`, `reason_500`, `search_query`, `positive_id`, `page`, `page_size` | Strips control characters (`\x00-\x08`, `\x0b-\x1f`, `\x7f`); tabs rejected (`reason_short` 3..2000, `reason_long` 10..2000, `reason_500` 10..500 all reject repeated single-character spam) |

## 4. XSS & DOM Safety

- `v2/frontend/` NEVER uses `innerHTML`, `outerHTML`, `insertAdjacentHTML`, or `document.write`.
- All rendered values use `textContent` / `el(..., { text: ... })`, so stored payloads like `<img src=x onerror=alert(1)>` round-trip literally in JSON and render inertly as text.

## 5. How to Add a New Field

1. **Choose or register the rule**: Reuse one of the existing 40 rule keys in `v2/backend/app/core/validation.py` (`VALIDATOR_REGISTRY`). Only add a new key if the field represents a genuinely new domain type, and expose it cleanly in `build_validation_catalogue()`.
2. **Backend schema (`StrictRequestModel`)**: Inherit `StrictRequestModel` on the Pydantic request class, attach a `@field_validator` calling the matching function in `app.core.validation`, and verify cross-field ordering constraints in a `@model_validator`.
3. **Backend query/path/search**: Use `PositiveId` for IDs, `Query(ge=..., le=...)` for paging/filters, and `validate_search_query` + `escape_like(..., )` with `escape="\\"` on any `.ilike(...)`.
4. **Frontend field**: Create the field with `createFormField`, `createInput`, or `createTextarea` from `ui.js`, passing BOTH `rule: "<rule_key>"` and `fieldName: "<api_field_name>"`.
5. **Frontend form submit & API errors**: Put `noValidate: true` on `<form>`, run `if (!validateForm(form, errorBox)) return;` before calling `apiRequest`, and call `applyFormApiErrors(form, err, errorBox)` in the `catch` handler so server `VALIDATION_ERROR.fields` highlights matching inputs inline. Never silently disable submit buttons on invalid input.
6. **Test it**: Add valid and invalid cases to the module pytest file confirming `422 VALIDATION_ERROR` with `"fields"` and zero `audit_log` rows written on invalid submissions.
7. **Working hours lunch breaks & appointment reassign decisions (Phase C-1 Fix 2)**: `WorkingHoursRowIn.break_start` and `break_end` use `time_hhmm` (`HH:MM`, 24-hour) and are validated per row in `hr_schedule_service.py` so both are provided or neither (`422` on the missing break field) and `start_time < break_start < break_end < end_time` (`422` on `rows.<i>.break_start` / `rows.<i>.break_end`), backed by `ck_working_hours_break_both_or_neither` and `ck_working_hours_break_inside_shift` in Migration `0012`. `ReassignClinicianRequest.appointments` uses `StrictRequestModel` (`AppointmentReassignDecision`: `appointment_id >= 1`, `action IN ('keep', 'move')`, max 50 items).
