# HosPAI Rehab v2 Foundation & Module API (`95` Endpoints)

All state-changing routes (`POST`, `PUT`, `PATCH`, `DELETE`) require header `X-Requested-With: hospai` and a same-origin `Origin` or `Referer`. Request bodies larger than `1 MB` (`1,048,576` bytes) are rejected with `413 PAYLOAD_TOO_LARGE`. All error responses follow `{"error": {"code": "...", "message": "..."}}`, and `422 VALIDATION_ERROR` responses include a `"fields": {"<field>": "<message>"}` map for inline highlighting.

## 1. Health, Auth, Context & Break-Glass (`8` endpoints)

| Method | Path | Permission Needed | Audited | Notes |
|---|---|---|---|---|
| `GET` | `/api/health` | Public | No | Liveness check |
| `POST` | `/api/auth/login` | Public | Yes | Case-insensitive username, 5-attempt / 15-min lockout, 12h HttpOnly SameSite=Lax cookie |
| `POST` | `/api/auth/logout` | Authenticated (allows `must_change_password`) | Yes | Revokes current `auth_session` and clears cookie |
| `POST` | `/api/auth/logout-all` | Authenticated (allows `must_change_password`) | Yes | Revokes all active `auth_session` rows of user |
| `POST` | `/api/auth/change-password` | Authenticated (allows `must_change_password`) | Yes | Min 8 chars, not equal username, clears `must_change_password` |
| `GET` | `/api/me` | Authenticated (allows `must_change_password`) | No | Returns profile, active roles, effective permissions, and 9-item menu |
| `GET` | `/api/validation-rules` | Authenticated (allows `must_change_password`) | No | Returns canonical 40-rule client validation catalogue and `max_body_bytes` |
| `POST` | `/api/patients/{patient_id}/break-glass` | Scope: `patients.break_glass` | Yes | Mandatory reason (>= 10 chars), grants 30-min patient scope via `audit_log` |

## 2. Audit Log (`1` endpoint)

| Method | Path | Permission Needed | Audited | Notes |
|---|---|---|---|---|
| `GET` | `/api/audit` | `admin` (`view`) | No | Filters: `date_from`, `date_to`, `staff_id`, `entity_type`, `patient_id`, `action`, `q`; newest first; page size <= 50 |

## 3. Settings, Holidays & Autocorrect (`9` endpoints)

| Method | Path | Permission Needed | Audited | Notes |
|---|---|---|---|---|
| `GET` | `/api/settings` | `admin` (`view`) | No | All 15 keys from `settings_registry.py` with value/default, type, label, group, help_text |
| `PUT` | `/api/settings/{key}` | `admin` (`edit`) | Yes | Registry-validated branch update with before/after snapshot |
| `GET` | `/api/holidays` | `admin` (`view`) | No | Lists active branch holidays ordered by `holiday_date` |
| `POST` | `/api/holidays` | `admin` (`edit`) | Yes | Creates branch holiday (`409` on duplicate date) |
| `DELETE` | `/api/holidays/{holiday_id}` | `admin` (`edit`) | Yes | Deletes branch holiday |
| `GET` | `/api/autocorrect` | `admin` (`view`) | No | Lists branch autocorrect shortcuts |
| `POST` | `/api/autocorrect` | `admin` (`edit`) | Yes | Creates shortcut (`409` on duplicate `typed`) |
| `PUT` | `/api/autocorrect/{entry_id}` | `admin` (`edit`) | Yes | Updates shortcut |
| `DELETE` | `/api/autocorrect/{entry_id}` | `admin` (`edit`) | Yes | Deletes shortcut |

## 4. Admin Staff & Branches (`9` endpoints)

| Method | Path | Permission Needed | Audited | Notes |
|---|---|---|---|---|
| `GET` | `/api/branches` | `admin` (`view`) | No | Lists branches |
| `GET` | `/api/staff` | `admin` (`view`) | No | Search (`q`) and `status` filter |
| `POST` | `/api/staff` | `admin` (`edit`) | Yes | Creates `staff` + `user_account` (`must_change_password=true`) + roles/branches; returns temp password once |
| `PATCH` | `/api/staff/{staff_id}` | `admin` (`edit`) | Yes | Edits profile, roles, branches; protects last active Admin (`409`) |
| `PUT` | `/api/staff/{staff_id}/roles` | `admin` (`edit`) | Yes | Assigns roles; protects last active Admin (`409`) |
| `PUT` | `/api/staff/{staff_id}/branches` | `admin` (`edit`) | Yes | Assigns branches |
| `POST` | `/api/staff/{staff_id}/deactivate` | `admin` (`edit`) | Yes | Requires `reason`, protects last active Admin (`409`), revokes all sessions |
| `POST` | `/api/staff/{staff_id}/reactivate` | `admin` (`edit`) | Yes | Requires `reason`, restores `staff` and `user_account` |
| `POST` | `/api/staff/{staff_id}/reset-password` | `admin` (`edit`) | Yes | Sets `must_change_password=true`, revokes all sessions, returns new temp password once |

## 5. Admin Roles & Permissions (`8` endpoints)

| Method | Path | Permission Needed | Audited | Notes |
|---|---|---|---|---|
| `GET` | `/api/permissions` | `admin` (`view`) | No | Returns all 22 permission definitions |
| `GET` | `/api/roles` | `admin` (`view`) | No | Lists roles with staff count and granted levels |
| `POST` | `/api/roles` | `admin` (`edit`) | Yes | Creates custom role (`is_system=false`) |
| `PATCH` | `/api/roles/{role_id}` | `admin` (`edit`) | Yes | Updates name/description; blocks renaming `is_system` roles (`409`) |
| `POST` | `/api/roles/{role_id}/deactivate` | `admin` (`edit`) | Yes | Blocks system roles and roles with assigned staff (`409`) |
| `POST` | `/api/roles/{role_id}/reactivate` | `admin` (`edit`) | Yes | Reactivates role |
| `GET` | `/api/roles/{role_id}/permissions` | `admin` (`view`) | No | Returns role grants and permission catalogue |
| `PUT` | `/api/roles/{role_id}/permissions` | `admin` (`edit`) | Yes | Updates role permissions up to `max_level`; locks `Admin` role (`409`) |

## 6. Admin Catalogues (`40` endpoints)

| Method | Path | Permission Needed | Audited | Notes |
|---|---|---|---|---|
| `GET` | `/api/catalogues/options` | `admin` (`view`) | No | Canonical enum option lists |
| `GET` | `/api/catalogues/services` | `admin` (`view`) | No | Search (`q`) |
| `POST` | `/api/catalogues/services` | `admin` (`edit`) | Yes | Exact rupees->paise; `bed_day` requires `ward_type_value`; `409` on duplicate active price |
| `PUT` | `/api/catalogues/services/{item_id}` | `admin` (`edit`) | Yes | Audited before/after |
| `POST` | `/api/catalogues/services/{item_id}/deactivate` | `admin` (`edit`) | Yes | Soft deactivation (`is_active=false`) |
| `GET` | `/api/catalogues/packages` | `admin` (`view`) | No | Search (`q`) |
| `POST` | `/api/catalogues/packages` | `admin` (`edit`) | Yes | Exact rupees->paise |
| `PUT` | `/api/catalogues/packages/{pkg_id}` | `admin` (`edit`) | Yes | Audited before/after |
| `POST` | `/api/catalogues/packages/{pkg_id}/deactivate` | `admin` (`edit`) | Yes | Soft deactivation |
| `GET` | `/api/catalogues/exercises` | `admin` (`view`) | No | Search (`q`) |
| `POST` | `/api/catalogues/exercises` | `admin` (`edit`) | Yes | Branch-scoped exercise |
| `PUT` | `/api/catalogues/exercises/{exercise_id}` | `admin` (`edit`) | Yes | Audited before/after |
| `POST` | `/api/catalogues/exercises/{exercise_id}/deactivate` | `admin` (`edit`) | Yes | Soft deactivation |
| `GET` | `/api/catalogues/inventory-items` | `admin` (`view`) | No | Medicine, supply, equipment in one list |
| `POST` | `/api/catalogues/inventory-items` | `admin` (`edit`) | Yes | Exact MRP rupees->paise |
| `PUT` | `/api/catalogues/inventory-items/{item_id}` | `admin` (`edit`) | Yes | Audited before/after |
| `POST` | `/api/catalogues/inventory-items/{item_id}/deactivate` | `admin` (`edit`) | Yes | Soft deactivation |
| `GET` | `/api/catalogues/suppliers` | `admin` (`view`) | No | Search (`q`) |
| `POST` | `/api/catalogues/suppliers` | `admin` (`edit`) | Yes | Branch-scoped supplier |
| `PUT` | `/api/catalogues/suppliers/{supplier_id}` | `admin` (`edit`) | Yes | Audited before/after |
| `POST` | `/api/catalogues/suppliers/{supplier_id}/deactivate` | `admin` (`edit`) | Yes | Soft deactivation |
| `GET` | `/api/catalogues/lab-tests` | `admin` (`view`) | No | Includes nested `lab_test_parameter` rows |
| `POST` | `/api/catalogues/lab-tests` | `admin` (`edit`) | Yes | Creates test and parameters |
| `PUT` | `/api/catalogues/lab-tests/{test_id}` | `admin` (`edit`) | Yes | Updates test & parameters (`409` if deleting parameter in use) |
| `POST` | `/api/catalogues/lab-tests/{test_id}/deactivate` | `admin` (`edit`) | Yes | Soft deactivation |
| `GET` | `/api/catalogues/diagnoses` | `admin` (`view`) | No | Shared diagnoses |
| `POST` | `/api/catalogues/diagnoses` | `admin` (`edit`) | Yes | Creates diagnosis |
| `PUT` | `/api/catalogues/diagnoses/{diag_id}` | `admin` (`edit`) | Yes | Audited before/after |
| `POST` | `/api/catalogues/diagnoses/{diag_id}/deactivate` | `admin` (`edit`) | Yes | Soft deactivation |
| `GET` | `/api/catalogues/outcome-measures` | `admin` (`view`) | No | Includes linked `diagnosis_ids` |
| `POST` | `/api/catalogues/outcome-measures` | `admin` (`edit`) | Yes | Unique code (`409`), syncs `diagnosis_measure` |
| `PUT` | `/api/catalogues/outcome-measures/{measure_id}` | `admin` (`edit`) | Yes | Audited before/after |
| `POST` | `/api/catalogues/outcome-measures/{measure_id}/deactivate` | `admin` (`edit`) | Yes | Soft deactivation |
| `GET` | `/api/catalogues/vital-ranges` | `admin` (`view`) | No | Reference vital bounds |
| `POST` | `/api/catalogues/vital-ranges` | `admin` (`edit`) | Yes | Validates `high >= low` and age bounds |
| `PUT` | `/api/catalogues/vital-ranges/{range_id}` | `admin` (`edit`) | Yes | Audited before/after |
| `GET` | `/api/catalogues/ref-items` | `admin` (`view`) | No | Optional `list_key` filter |
| `POST` | `/api/catalogues/ref-items` | `admin` (`edit`) | Yes | Duplicate `(list_key, value)` -> `409` |
| `PUT` | `/api/catalogues/ref-items/{item_id}` | `admin` (`edit`) | Yes | Audited before/after |
| `POST` | `/api/catalogues/ref-items/{item_id}/deactivate` | `admin` (`edit`) | Yes | Soft deactivation |

## 7. Patients, Guardians & Allergies (`13` endpoints)

| Method | Path | Permission Needed | Audited | Notes |
|---|---|---|---|---|
| `GET` | `/api/patients/options` | `patients.list` or `patients.register` (`view`) | No | Active ref items (`id_type`, `referral_source`, `guardian_relationship`) and enums (`sex`, `allergy_severity`, `enquiry_status`, `patient_status`) |
| `GET` | `/api/patients` | `patients.list` (`view`) | No | Search (`q`), `status`, `not_yet_booked` filter using `unattended_registration_flag_days`, newest first, page size `<= 25`, `visible_patient_filter`, masked phone/ID |
| `POST` | `/api/patients/check-duplicate` | `patients.register` (`edit`) | No | Non-mutating blur check returning `already_registered` and `possible_duplicates` |
| `POST` | `/api/patients` | `patients.register` (`edit`) | Yes | Normalizes phone/ID, enforces adult ID and minor guardian rules, `409 ALREADY_REGISTERED` / `POSSIBLE_DUPLICATE`, optional `enquiry_id` conversion, audits `patient_registered` (+ `registration_duplicate_override` when overriding) |
| `GET` | `/api/patients/{patient_id}` | `patients.list` (`view`) | Yes | Full demographics, full ID, active guardians (optional `include_inactive_guardians=true`), allergies; enforces `visible_patient_filter` (`403 OUT_OF_SCOPE` + `can_break_glass`); throttles `patient_viewed` audit to once per user per patient per 10 min |
| `PUT` | `/api/patients/{patient_id}` | `patients.register` (`edit`) | Yes | Edits demographics/ID/DOB; changing ID or DOB requires `reason` (`>= 10` chars), re-runs uniqueness, writes before/after |
| `POST` | `/api/patients/{patient_id}/guardians` | `patients.register` (`edit`) | Yes | Adds guardian, normalizes phone, syncs child `dedupe_key` if primary |
| `PUT` | `/api/patients/{patient_id}/guardians/{guardian_id}` | `patients.register` (`edit`) | Yes | Edits guardian and primary flag, syncs child `dedupe_key` |
| `POST` | `/api/patients/{patient_id}/guardians/{guardian_id}/deactivate` | `patients.register` (`edit`) | Yes | Sets `is_active=false`, `is_primary=false`, records `deactivated_at` & `deactivated_by_staff_id`, promotes earliest active guardian if needed; blocks last active guardian for patients under 18 (`409`) |
| `POST` | `/api/patients/{patient_id}/allergies` | `patients.register` (`edit`) | Yes | Records active allergy (`mild`, `moderate`, `severe`) |
| `PUT` | `/api/patients/{patient_id}/allergies/{allergy_id}` | `patients.register` (`edit`) | Yes | Edits or deactivates (`is_active=false`) allergy |
| `POST` | `/api/patients/{patient_id}/deactivate` | `admin` (`edit`) | Yes | Requires `reason`, sets status `inactive` (remains searchable) |
| `POST` | `/api/patients/{patient_id}/reactivate` | `admin` (`edit`) | Yes | Requires `reason`, restores status `active` |

## 8. Enquiries & Follow-ups (`7` endpoints)

| Method | Path | Permission Needed | Audited | Notes |
|---|---|---|---|---|
| `GET` | `/api/enquiries` | `patients.list` (`view`) | No | Search (`q`), `status` filter, newest first, page size `<= 25`, latest follow-up summary |
| `GET` | `/api/enquiries/{enquiry_id}` | `patients.list` (`view`) | No | Full enquiry detail with ordered follow-up notes |
| `POST` | `/api/enquiries` | `patients.register` (`edit`) | Yes | Generates `ENQ-XXXXXX` code, normalizes phone, validates `referral_source` |
| `PUT` | `/api/enquiries/{enquiry_id}` | `patients.register` (`edit`) | Yes | Updates enquiry fields before conversion |
| `POST` | `/api/enquiries/{enquiry_id}/followups` | `patients.register` (`edit`) | Yes | Appends note and moves `open` to `follow_up` |
| `POST` | `/api/enquiries/{enquiry_id}/lost` | `patients.register` (`edit`) | Yes | Mandatory `reason`, sets status `lost` |
| `POST` | `/api/enquiries/{enquiry_id}/convert` | `patients.register` (`edit`) | Yes | Marks `converted` and links `converted_patient_id` |

## 9. Calendar, Booking, Check-in & Episodes (`15` endpoints)

| Method | Path | Permission Needed | Audited | Notes |
|---|---|---|---|---|
| `GET` | `/api/calendar/bookable-staff` | `calendar.book` (`view`) | No | Active branch staff permitted (`edit`) for `kind` (`assessment` requires active non-admin Doctor role; `session` requires Doctor/Therapist) |
| `GET` | `/api/calendar/availability` | `calendar.book` (`view`) | No | Free grid slots for one `date` or a `from`..`to` range (up to 14 days), computed live minus lunch breaks; optional `exclude_appointment_id` ignores that appointment for reschedule |
| `GET` | `/api/calendar/next-available` | `calendar.book` (`view`) | No | Searches forward day-by-day up to `booking_horizon_days`; optional `exclude_appointment_id` ignores that appointment for reschedule |
| `GET` | `/api/calendar/week` | `calendar.book` (`view`) | No | Week grid data (`holidays`, `leave_blocks`, `working_hours_blocks` incl. `break_start`/`break_end`, `centre_hours`, privacy-masked `appointments`) |
| `GET` | `/api/calendar/day` | `calendar.book` (`view`) | No | Day view data (`date`, `centre_hours`, `is_holiday`, `holiday_name`, only `staff` with shifts on `date`, `working_hours_blocks` incl. `break_start`/`break_end`, `leave_blocks`, privacy-masked `appointments`) |
| `GET` | `/api/calendar/today` | `calendar.book` (`view`) | No | Today's queue grouped into `booked`, `arrived`, `no_show`, `cancelled` for user's visibility (`not_arrived_yet` flag) |
| `POST` | `/api/appointments` | `calendar.book` (`edit`) | Yes | Books `assessment`, `reconsultation`, or `follow_up` under staff lock; `409 SLOT_TAKEN`, `PATIENT_OVERLAP`, `ALREADY_BOOKED`; 12m `noshow_limit` warning |
| `GET` | `/api/appointments/{appointment_id}` | `calendar.book` (`view`) | No | Appointment detail; masks patient fields as `"Busy"` outside scope |
| `POST` | `/api/appointments/{appointment_id}/reschedule` | `calendar.book` (`edit`) | Yes | Reschedules `booked` slot keeping `AP` code; mandatory `reason` (10..500 chars); `409` once `arrived` |
| `POST` | `/api/appointments/{appointment_id}/cancel` | `calendar.book` (`edit`) | Yes | Cancels `booked` appointment with mandatory `reason` (10..500 chars), frees slot, clears `followup.appointment_id` |
| `POST` | `/api/appointments/{appointment_id}/no-show` | `calendar.book` (`edit`) | Yes | Marks `booked` appointment as `no_show` only after `starts_at` has passed |
| `POST` | `/api/appointments/{appointment_id}/check-in` | `calendar.book` (`edit`) | Yes | Same-date check-in strictly from `booked` (`409` for `cancelled`, `no_show`, `completed`, or wrong date); links/opens/reopens `Episode` atomically (`409 EPISODE_CHOICE_REQUIRED` when returning) |
| `GET` | `/api/episodes/{episode_id}/reassign-preview` | `calendar.book` (`view`) | No | Scope-checked preview for reassignable `role` (`owner_doctor` or `treating_therapist`; `assessing_doctor` refused with `409 REASSIGN_ROLE_NOT_ALLOWED`), returning current holder, upcoming `booked` appointments with that holder, and `arrived_today_count` |
| `POST` | `/api/episodes/{episode_id}/reassign` | `calendar.book` (`edit`) | Yes | Scope-checked reassign of `owner_doctor` / `treating_therapist` (`assessing_doctor` refused with `409 REASSIGN_ROLE_NOT_ALLOWED`); refuses same clinician (`409 REASSIGN_SAME_CLINICIAN`); accepts `appointments: [{appointment_id, action}]` (`keep`/`move`) failing atomically (`409 REASSIGN_APPOINTMENT_CONFLICT`) if any `move` slot is unavailable |
| `GET` | `/api/patients/{patient_id}/episodes` | `patients.list` (`view`) | No | Lists patient episodes (`open`/`closed`), active clinicians, and `upcoming_booked_appointments`; scope enforced (`403 OUT_OF_SCOPE`) |

## 10. Follow-ups Due (`4` endpoints)

| Method | Path | Permission Needed | Audited | Notes |
|---|---|---|---|---|
| `GET` | `/api/followups` | `calendar.book` (`view`) | No | Filtered (`status`, `overdue`, `date_from`, `date_to`, `q`), paginated (`<= 25`), scope enforced |
| `POST` | `/api/followups/{followup_id}/reminders` | `calendar.book` (`edit`) | Yes | Records a manual call log (`channel="manual"`, `note` 5..500 chars; no outbound message) |
| `POST` | `/api/followups/{followup_id}/unreachable` | `calendar.book` (`edit`) | Yes | Marks follow-up `unreachable` with mandatory `reason` (10..500 chars) |
| `POST` | `/api/followups/{followup_id}/move-due-date` | `calendar.book` (`edit`) | Yes | Moves `due_on` (`>= today`) and marks `rescheduled` with mandatory `reason` |

## 11. Admin Time & Pay - Working Hours & Leave (`6` endpoints)

| Method | Path | Permission Needed | Audited | Notes |
|---|---|---|---|---|
| `GET` | `/api/staff/{staff_id}/working-hours` | `admin` (`view`) | No | Lists weekly recurring shifts with `valid_from`..`valid_to` |
| `PUT` | `/api/staff/{staff_id}/working-hours` | `admin` (`edit`) | Yes | Atomically replaces staff schedule incl. optional `break_start`/`break_end`; validates grid alignment, break bounds & overlaps; warns on future booked clashes |
| `POST` | `/api/hr/working-hours/copy` | `admin` (`edit`) | Yes | Copies shifts & breaks (`replace` or `add`) to up to `50` schedulable targets in one transaction (`422` on overlap or non-schedulable target); audits once per target |
| `GET` | `/api/leave` | `admin` (`view`) | No | Lists leave records filtered by `staff_id`, `from`, `to`, `status` |
| `POST` | `/api/leave` | `admin` (`edit`) | Yes | Records `approved` staff leave (`leave_type` ref item, mandatory `reason`); returns `clashing_appointments` without cancelling |
| `POST` | `/api/leave/{leave_id}/cancel` | `admin` (`edit`) | Yes | Cancels leave with mandatory `reason` |

## Billing B-4 endpoints

| Method | Path | Permission | Notes |
|---|---|---|---|
| `GET` | `/api/expense-categories` | `billing.expenses` (view) | `include_inactive` |
| `POST` | `/api/expense-categories`, `/{id}/deactivate`, `/{id}/activate` | `billing.expenses` (edit) | audited |
| `GET` | `/api/expenses` | `billing.expenses` (view) | filters `status` (draft, approved, partly_paid, paid, cancelled), `category_id`, `q`, `date_from`, `date_to`, `page`; returns `totals` |
| `POST` / `PUT` | `/api/expenses`, `/api/expenses/{id}` | `billing.expenses` (edit) | PUT only while draft (`409 EXPENSE_LOCKED`) |
| `GET` | `/api/expenses/{id}` | `billing.expenses` (view) | includes payments |
| `POST` | `/api/expenses/{id}/approve` | `billing.expenses` (edit) + approval | `409 EXPENSE_APPROVAL_REQUIRED`, `403 APPROVER_INVALID`, `429 APPROVER_LOCKED` |
| `POST` | `/api/expenses/{id}/cancel` | `billing.expenses` (edit) + approval | reason of 10 or more characters, `409 EXPENSE_HAS_PAYMENTS` |
| `POST` | `/api/expenses/{id}/payments` | `billing.expenses` (edit) | `409 EXPENSE_OVERPAID`, `409 BUSINESS_DATE_CLOSED` |
| `GET` | `/api/payables` | `billing.expenses` (view) | filters `category_id`, `q`, `status`, `bucket`, `date_from`, `date_to`; buckets not_due, 0-30, 31-60, 61-90, 90+ |
| `GET` | `/api/day-close/preview` | `billing.reconcile` (view) | `business_date`, optional `opening_cash_rupees` |
| `POST` | `/api/day-close/check` | `billing.reconcile` (view) | differences for typed counts, saves nothing |
| `POST` | `/api/day-close` | `billing.reconcile` (edit) | `409 DAY_ALREADY_CLOSED`, `422` future date or missing reason, `409 EXPECTED_CASH_NEGATIVE` |
| `POST` | `/api/day-close/{id}/reopen` | `billing.reconcile` (edit) + `approve.reopen_day` | reason required, `409 DAY_REOPEN_APPROVAL_REQUIRED` |
| `GET` | `/api/day-close`, `/api/day-close/{id}` | `billing.reconcile` (view) | history and printable report data |
| `GET` | `/api/billing/dashboard` | `billing.view` (view) | `range` today, week, month, last_month, custom (`date_from`, `date_to`) |
| `GET` | `/api/exports/{report}` | per report | `format=csv\|xlsx`; reports invoices, payments, refunds, receivables, payables, expenses, day_close, collections_by_mode; same filters as the screen; audited as `export.downloaded` |

`POST /api/refunds/{id}/process` now also returns `409 BUSINESS_DATE_CLOSED` when today is closed.

## DB-2B endpoints (router `admin_db2b.py`; permission `admin` unless stated)
- `GET /api/catalogues/db2b-options`: dropdown values for the new fields (blood groups, marital statuses, priorities, equipment statuses, sample types, employment types, weekdays, pay component kinds, observation statuses, reason-required statuses, body sides, departments).
- `GET/POST /api/catalogues/diagnostic-centres`, `PUT /api/catalogues/diagnostic-centres/{id}`, `POST .../{id}/deactivate`: centre catalogue (search `q`, `include_inactive`).
- `GET/POST /api/catalogues/therapy-templates`, `PUT .../{id}`, `POST .../{id}/deactivate`: templates with an ordered exercise list (the list in a PUT replaces the old one).
- `GET /api/catalogues/equipment/due-soon?days=`: active, non-retired equipment overdue or due within `days` (default: setting `equipment_due_soon_days`, 14). Each row has days_until_due and state (overdue, due_soon).
- `GET/PUT /api/staff/{id}/pay-components`: allowances and default deductions; PUT replaces the full list, amounts are entered as `amount_rupees`, the server returns paise and the totals.
- `GET /api/outcome-measures/suggest?text=` (permission `assessment` view): keyword suggestions only; nothing is created.
- Extended: patient create and update accept the seven patient fields; exercises accept default_sets and default_reps; inventory items accept the equipment fields; lab tests accept sample_type, fasting_required, turnaround_hours; outcome measures accept version, uses_region, uses_side, uses_movement, keywords; staff create and PATCH accept department_id, employment_type, weekly_off.
- Reading rules live in `app/services/measure_rules.py` (`validate_reading`, `suggest_measures`); the assessment and session phases must call `validate_reading` before writing a reading.
