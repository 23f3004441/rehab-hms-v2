# HospAI Rehab v2 BUILD PROGRESS (kept current by the builder; owner of plan: Claude chat)

INIT DONE (2026-12-11)

## Starting point (2026-12-11)
Done and pushed (stacked branches): v2/db-2a, v2/billing-1, v2/billing-2, v2/billing-3 (37b4a52), v2/reg-fee-prompt (5df72d6), v2/seed-demo (f94f19b), v2/billing-4 (1ed66b0, 638 passed 3 failed fixed 2 skipped). main = 7aa2676. Latest branch: v2/billing-4.
Baseline known gaps from earlier reports: dashboard cards do not pass the date filter to lists; expense payment reversal not built; credit notes cannot be voided; billing.manual_line needs granting on existing DBs; day close does not flag an earlier open day; Total expenses card counts drafts and cancelled; closed-day message shows ISO date; expense attachment is a placeholder until D-1; skipped placeholder tests: discharge clearance, reports revenue (2 remain).

## Phase table (status: NEXT, IN PROGRESS, DONE)
| # | Phase | Branch | Status | Commit | Tests (passed/failed/skipped) | Notes |
|---|-------|--------|--------|--------|-------------------------------|-------|
| P1 | DB-2B schema | v2/db-2b | IN PROGRESS | | | |
| P2 | M-1 reports framework, management dashboard, Home | v2/reports-1 | PENDING | | | |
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
- Demo DB files created:

## Decisions log
(builder appends: date, phase, decision)

## Known gaps log
(builder appends: phase, gap, reason)

## New permission keys log
(builder appends)

## Parity checklist per phase
(builder appends: old feature, v2 location, status)

## Where I stopped (only when a phase is IN PROGRESS)
