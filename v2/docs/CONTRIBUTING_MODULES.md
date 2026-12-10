# Contributing Modules Safely in HosPAI Rehab v2

This guide explains how parallel authors add new modules (Billing, Pharmacy, Lab, Care plan, Sessions, Inpatient, HR, Reports) without edit conflicts or drift across shared facts.

## 1. How to Add a Module (The Five Steps)

Adding a new module never edits `main.py`, `core/validation.py`, `core/settings_registry.py`, `core/scope.py`, or `frontend/js/shell.js`.

1. **Create backend schemas and service(s)** under `v2/backend/app/schemas/<module>.py` and `v2/backend/app/services/<module>_service.py`. Inherit `StrictRequestModel` on all request payloads, wrap `.ilike()` queries with `escape_like(q)` and `escape="\\"`, use `app.core.money` for integer paise, and call `app.services.patient_summary.get_patient_summary` or `app.services.billing_interface.add_invoice_line` instead of copying patient fields or writing invoice rows directly.
2. **Create the backend router** at `v2/backend/app/routers/<module>.py` exposing `router = APIRouter(dependencies=[Depends(enforce_csrf)])`, enforcing `require_permission(...)` and `visible_patient_filter(ctx)` / `visible_entity_filter(...)`, and writing `write_audit(...)` inside the same database transaction. `app.routers` auto-discovers and mounts it in alphabetical module order without touching `main.py`.
3. **Declare module validation rules, settings, and scope rules in dedicated module files**:
   - Validation rules: drop `v2/backend/app/validation_modules/<module>.py` exposing `RULES = { "<key>": (validator_fn, catalogue_spec) }`. `/api/validation-rules` merges it automatically.
   - Branch settings: drop `v2/backend/app/settings_modules/<module>.py` exposing `SETTINGS = [SettingDefinition(..., validator=...)]`. `/api/settings` and `get_setting(...)` pick it up automatically.
   - Row visibility scope: drop `v2/backend/app/scope_modules/<module>.py` exposing `PATIENT_SCOPES` and/or `ENTITY_SCOPES`. `visible_patient_filter(user)` and `visible_entity_filter(entity_key, user)` apply it automatically.
4. **Create the frontend screen** at `v2/frontend/js/screens/<module>.js` exporting `screenMeta` (`id`, `sidebarGroup`, `label`, `route`, `permission`, `isDefaultForGroup`) and `export function render(container, ctx, params)`. Use `ui.js` helpers (`createFormField`, `createInput`, `createTextarea`, `formatMoney`) and import role/status/kind labels from `v2/frontend/js/labels.js`. `/api/ui/screens` and `shell.js` load and route it automatically.
5. **Add tests and module documentation**:
   - Write module tests in `v2/backend/tests/test_<module>.py` using shared helpers from `v2/backend/tests/factories.py`.
   - Extend `v2/backend/tests/test_consistency.py` with the module's cross-module scenario.
   - Document endpoints, permissions, and manual verification steps under `v2/docs/modules/<area>/`.

## 2. Ownership Rules

Shared files that require the project owner's review before editing:
- `v2/backend/app/models/*.py` and `v2/backend/alembic/versions/*.py`
- `v2/backend/app/models/enums.py`
- Shared core validators in `v2/backend/app/core/validation.py`
- Contract signatures, dataclasses, and constants in `v2/backend/app/services/billing_interface.py`
- `v2/scripts/bootstrap.py` (`PERMISSION_CATALOGUE`) and `v2/backend/app/core/permissions.py` (`MENU_ORDER`, `compute_menu`)

Schema rule:
- **No schema changes inside module branches.** If a module needs a new table, column, or constraint, submit a schema request to the owner, who batches migrations centrally.

Allowed UI exception:
- The Billing author may make small edits to the post-save success step of `v2/frontend/js/screens/patient_register.js` and the billing summary section of `v2/frontend/js/screens/patient_record.js`, and must notify the owner when doing so.

## 3. Ten Consistency Rules

1. **Every fact has one owner and everyone else reads it from the owner.** Use `patient_summary.get_patient_summary` for patient demographics and allergy alerts, and `billing_interface` for billing totals.
2. **Money is whole paise, one formatter, no totals added up on screen.** Use `app/core/money.py` on the server and `formatMoney(paise)` in `ui.js` on the client; never use floats and never sum line totals in frontend JS.
3. **Everything chargeable reaches Billing only through `add_invoice_line`, never by writing `invoice` rows.** Call `app.services.billing_interface.add_invoice_line(...)` with one of `ALLOWED_BILLING_SOURCE_TYPES`.
4. **Totals, balances, dues, stock and occupancy are views or services, never stored and never recomputed in reports.** Query canonical SQL views (`v_invoice_balance`, `v_patient_balance`, `v_payment_unallocated`, `v_stock_on_hand`, `v_bed_state`, `v_plan_progress`, `v_goal_summary`) or owner services.
5. **One vocabulary for statuses and labels.** Backend uses `app/models/enums.py`; frontend imports display text exclusively from `v2/frontend/js/labels.js`.
6. **No hardcoded fees or prices; they come from catalogues.** Read prices from `service_item`, `package`, `inventory_item`, and `lab_test`.
7. **Reload from the server after every write.** Never patch client caches optimistically without re-fetching authoritative state.
8. **Print and CSV read the same data as the screen.** Print templates and exports must read from the same backend service queries as the UI.
9. **Every money write is audited.** Call `write_audit(...)` with actor, entity, reason, and before/after snapshots in the same transaction.
10. **Each module adds its scenario to `test_consistency.py`.** Replace any placeholder for your module with real end-to-end assertions.

## 4. Definition of Done

A module PR is ready only when:
- Zero shared hotspot files (`main.py`, `shell.js`, `core/validation.py`, `core/settings_registry.py`, `core/scope.py`) were edited for module registration.
- `StrictRequestModel`, `escape_like`, `write_audit`, `require_permission`, and scope checks are enforced on all endpoints.
- `node scripts/check_frontend.js` passes from `v2/` with 0 undefined identifiers, zero `innerHTML`, zero regex outside `validate.js`, and zero em dashes anywhere.
- Module pytest tests and `test_consistency.py` pass, and module docs exist under `v2/docs/modules/<area>/`.
