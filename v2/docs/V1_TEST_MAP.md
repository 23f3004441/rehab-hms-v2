# Phase V-1 Validation Test Coverage Map

| Requirement | Proving Test Function(s) |
|---|---|
| `validation.py` registry & `GET /api/validation-rules` parity (`40` rules, `max_body_bytes`, auth required) | `test_v1_validation_catalogue_endpoint_and_registry_parity` |
| Person name normalization & rejections (digits, symbols, leading/trailing punctuation, control chars, Indic combining marks) | `test_v1_person_name_valid`, `test_v1_person_name_rejected` |
| Person phone normalization & rejections (`-9238438412`, commas, slashes, bad prefixes/lengths, identical digits, emoji, Arabic/full-width digits) | `test_v1_phone_person_valid`, `test_v1_phone_person_rejected` |
| Organization/supplier phone (mobile + 8-12 digit landlines, rejecting >12 digits, dashes, repeated digits) | `test_v1_phone_org_valid`, `test_v1_phone_org_rejected` |
| Email, 6-digit Indian pincode, 12-digit Aadhaar (2-9 start, no identical digits), and alphanumeric other ID | `test_v1_email_pincode_aadhaar_other_id_rules` |
| Real calendar dates (`dob`, `holiday_date`, `joined_on`, `due_date`), rupees->paise, `money_nonzero`, counts, percent, finite `clinical_decimal` | `test_v1_dates_money_counts_percent_clinical_decimal` |
| Username lowercase normalization, `registration_no`, `short_code`, non-repeated `reason`, password text, `escape_like`, `validate_sort_field` | `test_v1_codes_reasons_search_password_and_escape_like` |
| API endpoints return `422 VALIDATION_ERROR` with `"fields"` map, reject `extra="forbid"` & bad enums, and write zero `audit_log` rows on failure | `test_v1_api_endpoints_reject_bad_inputs_with_fields_and_zero_audit` |
| Request body over `1 MB` (`1,048,576` bytes) returns `413 PAYLOAD_TOO_LARGE`; path ID & query `page` / `page_size` / `q` bounds return `422` | `test_v1_request_body_over_1mb_returns_413_and_strict_query_path_bounds` |
| Literal `%` and `_` SQL LIKE escaping and stored XSS string verbatim JSON round-trip | `test_v1_search_escaping_and_stored_xss_literal_roundtrip` |
| Frontend static scan: zero `innerHTML`/DOM sinks, zero regex outside `validate.js`, screen inputs built via `ui.js`, `.ilike(..., escape="\\")` everywhere, zero em dashes | `test_v1_frontend_static_validation_hygiene_and_no_em_dash`, `test_p1_static_smoke_and_no_em_dash_in_v2` |
