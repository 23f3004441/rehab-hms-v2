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

## 3. Registered Catalogue Rules (`40` keys)

| Category | Rule Keys | Core Guarantees |
|---|---|---|
| Identity & Contact | `person_name`, `phone_person`, `phone_org`, `email`, `pincode`, `aadhaar`, `other_id` | ASCII `[0-9]` digits only where numeric; Unicode letters + Indic combining marks in `person_name` (`>= 2` base letters, no digits/symbols); Indian 10-digit mobile normalization (`6-9`); UIDAI 12-digit Aadhaar (`2-9` start, no identical digits); 6-digit Indian pincode (`1-9` start) |
| Calendar Dates | `dob`, `holiday_date`, `joined_on`, `due_date` | Strict `YYYY-MM-DD` real calendar date check; `dob` between `1900-01-01` (max 120 yrs) and today IST; `holiday_date` within 5 years of today; `joined_on` from `1950-01-01` to today |
| Money & Numbers | `money`, `money_nonzero`, `sessions_count`, `valid_days`, `reorder_level`, `expected_duration_weeks`, `age_years`, `vital_age_years`, `sort_order`, `tax_basis_points`, `percent_int`, `percent`, `clinical_decimal` | Exact `Decimal` rupees converted to integer paise (`0 .. 999,999,999`, `<= 2` decimals); finite check rejects `NaN`/`Infinity`; booleans rejected for integer inputs; range ordering (`scale_min < scale_max`, `ref_low <= ref_high`, `low < high`) |
| Codes & Accounts | `username`, `username_login`, `registration_no`, `short_code`, `autocorrect_typed`, `autocorrect_replacement`, `password`, `password_login` | `username` lowercase `^[a-z][a-z0-9._-]{2,29}$`; `registration_no` `3..30` letters/digits/`/`/`-` |
| Text, Reasons, Search & Paging | `short_text`, `long_text`, `reason_short`, `reason_long`, `search_query`, `positive_id`, `page`, `page_size` | Strips control characters (`\x00-\x08`, `\x0b-\x1f`, `\x7f`); tabs rejected (`reason` requires meaningful non-repeated characters, `>= 3` or `>= 10` chars) |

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
