# HosPAI Rehab v2 Parallel-Ready Plan (P-0 Inventory)

This document inventories how shared extension points work before the P-0 refactor and identifies every merge-conflict hotspot where two parallel feature authors would currently edit the same file.

## Current Architecture Inventory

### (a) Router Registration in `v2/backend/app/main.py`
- `v2/backend/app/main.py` line 18 imports every router module explicitly in one statement:
  `from app.routers import admin_catalogues, admin_roles, admin_staff, audit, auth, calendar, enquiries, followups, hr_schedule, patients, settings, validation`
- Lines 74 to 85 manually call `application.include_router(<module>.router)` for each of the 12 modules.
- **Conflict hotspot**: Every new module must edit `main.py` in two places (the import list and the `include_router` block).

### (b) Validation Rules and `/api/validation-rules`
- `v2/backend/app/core/validation.py` declares all 46 validator callables inside a single `VALIDATOR_REGISTRY` dict (lines 533 to 580) and builds the entire machine-readable frontend catalogue inside a single `build_validation_catalogue()` dict literal (lines 583 to 1048).
- `v2/backend/app/routers/validation.py` exposes `GET /api/validation-rules`, which calls `build_validation_catalogue(on_date=..., booking_horizon_days=...)`.
- `v2/frontend/js/validate.js` loads that JSON once via `setValidationCatalogue(rules)` in `shell.js` and validates any control using `rule: "<key>"`.
- **Conflict hotspot**: Any module needing a new domain validation rule must edit `v2/backend/app/core/validation.py` (`VALIDATOR_REGISTRY` and `build_validation_catalogue()`).

### (c) Settings and Defaults in `v2/backend/app/core/settings_registry.py`
- `v2/backend/app/core/settings_registry.py` declares all 17 `SettingDefinition` objects in one monolithic `SETTINGS_REGISTRY` dict (lines 111 to 248) and validates every key in a single `if/elif` chain inside `validate_setting_value(key, value)` (lines 251 to 283).
- `v2/scripts/bootstrap.py` calls `get_default_settings()`, and `v2/backend/app/routers/settings.py` iterates `SETTINGS_REGISTRY.values()` for `GET /api/settings` and calls `validate_setting_value` on `PUT /api/settings/{key}`.
- **Conflict hotspot**: Any module introducing branch settings must edit `SETTINGS_REGISTRY` and `validate_setting_value()` in `v2/backend/app/core/settings_registry.py`.

### (d) Scope Rules in `v2/backend/app/core/scope.py`
- `v2/backend/app/core/scope.py` implements `visible_patient_filter(user)` with hardcoded role branches (`Doctor`, `Therapist`, `Nurse`, `Pharmacist`/`Lab technician`, `Reception`-style fallback, and `patients.break_glass`).
- **Conflict hotspot**: Any module adding record/patient visibility for its own entities (such as Pharmacy orders or Lab referrals) would currently have to edit `visible_patient_filter()` in `v2/backend/app/core/scope.py`.

### (e) Frontend Screens and Sidebar Registration in `v2/frontend/js/shell.js`
- `v2/frontend/js/shell.js` statically imports every top-level and sub-route screen at lines 4 to 11 (`home.js`, `placeholder.js`, `change_password.js`, `admin.js`, `patients.js`, `patient_register.js`, `patient_record.js`, `calendar.js`).
- `SCREEN_REGISTRY` (lines 13 to 23) hardcodes the 9 top-level menu entries (`Home`, `Patients`, `Calendar`, `Inpatient`, `Billing`, `Pharmacy`, `Lab`, `Reports`, `Admin`).
- `renderSidebar()` (lines 62 to 87), `renderActiveScreen()` (lines 89 to 121), and `applyHashRoute()` (lines 123 to 142) hardcode hash route strings (`#/patients`, `#/patients/register`, `#/patients/{id}`, `#/calendar`).
- `v2/frontend/js/ui.js` also contains `EPISODE_ROLE_LABELS` and `formatEpisodeRoleLabel`, while screen files inline appointment status and kind labels (`calendar.js`, `calendar_booking.js`, `patient_record.js`).
- **Conflict hotspot**: Every new screen or sub-route must edit `v2/frontend/js/shell.js` (imports, `SCREEN_REGISTRY`, `renderSidebar`, `renderActiveScreen`, `applyHashRoute`).

### (f) Shared Test Fixtures in `v2/backend/tests/conftest.py`
- `v2/backend/tests/conftest.py` provides `db_url`, `db_engine`, `db_session`, `migrated_template_db`, `api_env`, `api_login`, `CSRF_HEADERS`, and basic DB helpers (`create_branch`, `create_staff`, `create_patient`).
- Higher-level API test helpers (`_create_staff`, `_create_patient`, `_set_working_hours`, `_freeze_utc`, checked-in patient with episode setup) are currently duplicated across `test_c1_calendar.py`, `test_c1_fix.py`, `test_c1_fix2.py`, `test_c1_fix4.py`, and `test_c1_fix5.py`.
- **Conflict hotspot / duplication**: New module test files either duplicate setup helpers or import private helpers from `test_c1_*` files.

### (g) Summary of Merge-Conflict Hotspots

| File | Current Problem | Removed By |
|---|---|---|
| `v2/backend/app/main.py` | Manual router imports and `include_router(...)` list | Requirement A (Router auto-registration) |
| `v2/backend/app/core/validation.py` | Single hardcoded `VALIDATOR_REGISTRY` and `build_validation_catalogue()` | Requirement B (Validation rules registry per module) |
| `v2/backend/app/core/settings_registry.py` | Single hardcoded `SETTINGS_REGISTRY` and `validate_setting_value()` | Requirement C (Settings registry per module) |
| `v2/backend/app/core/scope.py` | Hardcoded role branches in `visible_patient_filter()` | Requirement D (Scope extension registry per module) |
| `v2/frontend/js/shell.js` | Static screen imports, `SCREEN_REGISTRY`, and hardcoded hash routing | Requirement E (Manifest-driven screen loader + `screenMeta`) |
| `v2/frontend/js/ui.js` & screen files | Scattered role, status, and kind label maps; ad-hoc money text | Requirements I & J (`money.py` / `formatMoney`, `labels.js`) |
| `v2/backend/tests/conftest.py` & `test_c1_*.py` | Duplicated API test helpers across test files | Requirement F (`v2/backend/tests/factories.py`) |
| Billing & patient cross-module calls | Future modules risk writing invoice rows or copying patient demographic formatting | Requirements G & H (`billing_interface.py`, `patient_summary.py`) |
