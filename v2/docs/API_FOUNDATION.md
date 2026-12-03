# HosPAI Rehab v2 Foundation API (`74` Endpoints)

All state-changing routes (`POST`, `PUT`, `PATCH`, `DELETE`) require header `X-Requested-With: hospai` and a same-origin `Origin` or `Referer`. All error responses follow `{"error": {"code": "...", "message": "..."}}`.

## 1. Health, Auth, Context & Break-Glass (`7` endpoints)

| Method | Path | Permission Needed | Audited | Notes |
|---|---|---|---|---|
| `GET` | `/api/health` | Public | No | Liveness check |
| `POST` | `/api/auth/login` | Public | Yes | Case-insensitive username, 5-attempt / 15-min lockout, 12h HttpOnly SameSite=Lax cookie |
| `POST` | `/api/auth/logout` | Authenticated (allows `must_change_password`) | Yes | Revokes current `auth_session` and clears cookie |
| `POST` | `/api/auth/logout-all` | Authenticated (allows `must_change_password`) | Yes | Revokes all active `auth_session` rows of user |
| `POST` | `/api/auth/change-password` | Authenticated (allows `must_change_password`) | Yes | Min 8 chars, not equal username, clears `must_change_password` |
| `GET` | `/api/me` | Authenticated (allows `must_change_password`) | No | Returns profile, active roles, effective permissions, and 9-item menu |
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
