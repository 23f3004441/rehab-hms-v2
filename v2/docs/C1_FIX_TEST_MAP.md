# Phase C-1 Fix Test Coverage Map

Every requirement in **PHASE C-1 FIX** maps below to concrete passing tests in [test_c1_fix.py](file:///C:/Users/user/Downloads/Rehab-HMS%20(4)/Rehab-HMS/v2/backend/tests/test_c1_fix.py) and [test_v1_validation.py](file:///C:/Users/user/Downloads/Rehab-HMS%20(4)/Rehab-HMS/v2/backend/tests/test_v1_validation.py). Zero `MISSING` rows.

| Requirement | Proof Test Function(s) |
|---|---|
| Admin-only staff not offered in bookable clinicians (`assessment`, `reconsultation`, `follow_up`) | `test_c1_fix_bookable_clinicians_and_doctor_detection` |
| Non-doctor (`Admin`-only, `Therapist`, `Nurse`) refused with `422 VALIDATION_ERROR` on `staff_id` across all 3 kinds (create & reschedule) | `test_c1_fix_bookable_clinicians_and_doctor_detection` |
| Person holding both `Admin` + `Doctor` offered and bookable; custom active Doctor role offered and bookable | `test_c1_fix_bookable_clinicians_and_doctor_detection` |
| Calendar `Week` staff filter and `Next available` search use the exact same bookable clinician rule | `test_c1_fix_bookable_clinicians_and_doctor_detection` |
| Time & Pay weekday chips expand into one stored row per weekday | `test_c1_fix_copy_working_hours_and_weekday_expansion` |
| `POST /api/hr/working-hours/copy` `replace` and `add` modes, clash warnings, and atomic rollback on overlap | `test_c1_fix_copy_working_hours_and_weekday_expansion` |
| `POST /api/hr/working-hours/copy` refuses non-schedulable targets, >50 targets, self-copy, non-admin (`403`) | `test_c1_fix_copy_working_hours_and_weekday_expansion` |
| `POST /api/hr/working-hours/copy` writes one `audit_log` row per target staff (zero on rollback) | `test_c1_fix_copy_working_hours_and_weekday_expansion` |
| Leave list scoped to selected staff (`?staff_id=...`) vs everyone mode (`GET /api/leave`) | `test_c1_fix_leave_filtering_and_centre_hours_validation` |
| Leave table non-scrolling flow, inline `Cancel leave` action, and zero `"null"` DOM append bugs | `test_c1_fix_frontend_validate_js_live_and_static_checks` |
| Centre operating hours validation (HH:MM 24h format, 00:00..23:59 range, close > open, both or neither, per-field `422`) | `test_c1_fix_leave_filtering_and_centre_hours_validation` |
| `/api/validation-rules` strict fixed lengths (`phone_person` 10, `phone_org` 12, `aadhaar` 12, `pincode` 6, integer digit caps, `money` 10, `time_hhmm` 5) | `test_c1_fix_strict_fixed_length_server_and_catalogue` |
| Server over-length and wrong-first-digit `422 VALIDATION_ERROR` with 0 DB/audit writes across patient, guardian, enquiry, staff, supplier/org phone, Aadhaar, pincode | `test_c1_fix_strict_fixed_length_server_and_catalogue` |
| Frontend `validate.js` helpers (`fixedDigits`, `timeField`) typing-time blocking, `maxlength` clamping, and `+91`/`91`/`0` 10-digit paste stripping | `test_c1_fix_frontend_validate_js_live_and_static_checks` |
| Static checks: no `innerHTML` / similar DOM sinks, shared builders everywhere, zero em dashes (`\u2014`) in `v2/` | `test_v1_frontend_static_validation_hygiene_and_no_em_dash`, `test_c1_static_frontend_and_no_em_dash` |
