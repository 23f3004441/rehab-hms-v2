# HospAI Rehab v2 BUILD PROGRESS (kept current by the builder; owner of plan: Claude chat)

INIT DONE (2026-12-11)

## Starting point (2026-12-11)
Done and pushed (stacked branches): v2/db-2a, v2/billing-1, v2/billing-2, v2/billing-3 (37b4a52), v2/reg-fee-prompt (5df72d6), v2/seed-demo (f94f19b), v2/billing-4 (1ed66b0, 638 passed 3 failed fixed 2 skipped). main = 7aa2676. Latest branch: v2/billing-4.
Baseline known gaps from earlier reports: dashboard cards do not pass the date filter to lists; expense payment reversal not built; credit notes cannot be voided; billing.manual_line needs granting on existing DBs; day close does not flag an earlier open day; Total expenses card counts drafts and cancelled; closed-day message shows ISO date; expense attachment is a placeholder until D-1; skipped placeholder tests: discharge clearance, reports revenue (2 remain).

## Phase table (status: NEXT, IN PROGRESS, DONE)
| # | Phase | Branch | Status | Commit | Tests (passed/failed/skipped) | Notes |
|---|-------|--------|--------|--------|-------------------------------|-------|
| P1 | DB-2B schema | v2/db-2b | DONE | see Phase log | 668 passed / 0 failed / 2 skipped (full suite, xdist -n 4); 27 new tests (26 in test_db2b.py + 1 consistency) + 4 front end smoke checks | 12 starter measures, 4 new tables, 9 altered, 0 views changed |
| P2 | M-1 reports framework, management dashboard, Home | v2/reports-1 | NEXT | | | |
| P3 | M-2 finance reports | v2/reports-2 | PENDING | | | |
| P4 | D-1 documents service | v2/documents | PENDING | | | |
| P5 | Phase 5 vitals and assessment | v2/assessment | PENDING | | | |
| P6 | Phase 6 care plan, quotation, consent | v2/careplan | PENDING | | | |
| P7 | Phase 8 sessions, home visits | v2/sessions | PENDING | | | |
| P8 | Phase 9 progress, discharge, follow-ups | v2/discharge | PENDING | | | |
| P9 | P-2 patient extras | v2/patient-extras | PENDING | | | |
| P10 | Pharmacy | v2/pharmacy | PENDING | | | |
| P11 | Lab | v2/lab | PENDING | | | |
| P12 | HR | v2/hr | PENDING | | | |
| P13 | Inpatient | v2/inpatient | PENDING | | | |
| P14 | M-3 advanced reports | v2/reports-3 | PENDING | | | |
| P15 | Hardening | v2/hardening | PENDING | | | |
| P16 | Messaging (WhatsApp) | v2/messaging | PENDING | | | |
| P17 | Document AI intake | v2/doc-intake | PENDING | | | |
| P18 | FINAL acceptance | v2/rc1 | PENDING | | | |

## P1 DB-2B plan and decisions (2026-12-11)
Plan: (1) migration 0016 + models [DONE, commit 2017dc2]; (2) schemas/services/routers: patient fields, measure catalogue depth + reading status rules, equipment fields on inventory_item + due-soon API, exercise defaults, lab test details, diagnostic centre catalogue, staff HR fields + pay components, therapy templates; (3) bootstrap starters (12 outcome measures); (4) tests + TEST_MAP; (5) frontend (register, record, admin screens); (6) demo + docs + checklist.
Decisions:
- Equipment lives on inventory_item (kind equipment) as serial_number, last_service_date, next_service_due, equipment_status; one owner for equipment stock and maintenance. CHECK: fields only allowed when kind = equipment. Due-soon window = setting equipment_due_soon_days (default 14).
- patient.referring_doctor and referral_centre are new; existing referred_by and referral_source_value stay untouched.
- measure_reading.value is now nullable; CHECK ties it to observation_status (recorded <=> value present). unable_to_assess and declined need a reason of 10+ chars. Side reuses existing BodySide enum (left, right, both, na).
- Staff allowances and default deductions are rows in staff_pay_component (kind, name, paise); read by payroll in the HR phase.
- therapy_template (+ therapy_template_exercise) is the saved session note template; diagnostic_centre is the external centre catalogue; external_referral gets a nullable diagnostic_centre_id (external_lab_name stays).
- Migration 0016 saves and recreates SQLite views around table rebuilds; patient and staff use plain ADD COLUMN so their expression indexes survive.

## Init notes (fill on first run)
- xdist result: pytest-xdist 3.8.0 installed in .venv. tests/test_billing_b3_packages.py: 50 passed normal (190s) and 50 passed with -n 4 (165s). Same count, so xdist is USED for full suites.
- Test command (from v2/backend): ..\..\.venv\Scripts\python.exe -m pytest <files> -q -p no:cacheprovider -o pythonpath=.   (the -o pythonpath=. is REQUIRED: repo-root pyproject.toml puts the OLD backend on the path and breaks imports). Add -n 4 for the full suite.
- Demo DB files created: v2/hospai_v2_demo_db2b.db (medium, built at end of P1; admin / DemoAdmin!2026; not committed). Tools added: v2/scripts/browser_check.py (headless Edge walk with console error capture, per-phase step lists; run from v2 with --base --user --password --phase).

## Decisions log
- 2026-12-11 P1: test run command needs `-o pythonpath=.` (see init notes). Full suite 668 passed in about 11.5 minutes with `-n 4`.
- 2026-12-11 P1: tests/test_migrations_and_bootstrap.py had an unstaged local edit (table count 119, CRLF) that is not mine. I committed only my own lines in it (tables 123, settings 23) through the index and left the rest of the working-copy edit unstaged, as instructed.
- 2026-12-11 P1: counts in test_seed_demo (audit lines 11 to 15) and test_v1_validation (rules 49 to 52, sample values for 3 new rules) were updated because this phase adds audit lines and validation rules. No test was weakened.
- 2026-12-11 P1: staff pay components are entered as amount_rupees (server converts and returns paise and totals), shown through formatMoney. Only the Admin permission can read or edit them for now.
- 2026-12-11 P1: new catalogues (diagnostic centres, therapy templates, equipment service due) are categories inside Admin, Catalogues; equipment fields live in the Inventory items form and appear only when Kind is Equipment.

## Known gaps log
- P1: measure_reading rules (`validate_reading`) are implemented and tested but no screen writes readings yet; the assessment phase (P5) must call it. Reason: readings belong to assessment.
- P1: weekly off, priority and employment type are stored and shown only; attendance, queue order and payroll use them in later phases (HR, Reports).
- P1: patient list and calendar screens do not yet show blood group or priority; they are on the record and edit screens. Reason: kept list columns unchanged to avoid layout churn; revisit in P-2 (patient extras).
- P1: browser check cannot test pre-selected dropdowns and ticked boxes in the fake-DOM smoke script, so that was covered by the headless Edge walk (no console errors).

## New permission keys log
- P1: none (new endpoints use existing `admin` and `assessment` keys). New setting key: equipment_due_soon_days (default 14). New code prefixes: DGC (diagnostic centre), TPL (therapy template).

## Parity checklist per phase
P1 (old app patient model, backend/app/models.py): blood_group = patient.blood_group DONE; priority = patient.priority DONE; payer_type = corporate account and billing (earlier phases) DONE; gender, dob, phone, Aadhaar, alt id = already in v2 DONE; email, marital status, referring doctor, referral centre, known conditions = DB-2B DONE. Old care_setting, clinical_stage, admission_status, care_plan_status, therapy_status, financial_status, followup_status are derived statuses in v2 (workflow chip in P8, not stored) so they are intentionally not added.

## Phase log
- P1 DB-2B: branch v2/db-2b, commits 2017dc2 (schema), then services, tests, frontend, demo, docs (see git log), pushed. Test checklist: v2/docs/modules/db2b/TEST_CHECKLIST_DB2B.md. Test map: v2/docs/modules/db2b/DB2B_TEST_MAP.md. Front end smoke: v2/scripts/smoke_frontend_db2b.mjs. End state: fresh DB API story passed; headless Edge walk of 14 steps passed with 0 console errors. alembic check clean (on a temp DB at head).

## Where I stopped (only when a phase is IN PROGRESS)
None. Next: P2 (v2/reports-1), branch from v2/db-2b.
