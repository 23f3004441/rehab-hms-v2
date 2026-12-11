# SEED-1 test map (demo data generator)

Tests live in `v2/backend/tests/test_seed_demo.py`. They run the generator in a separate process on a temporary database (`--size small`), so the shared test process is not affected.

## Requirements

| # | Requirement | Test |
|---|---|---|
| 1 | Users and roles: admin, Finance Manager, 2 front desk, 3 doctors, 4 therapists | `test_item1_users_and_roles`, `test_demo_logins_are_printed` |
| 2 | Departments, services with prices, registration fee price, package services | `test_item2_services_have_prices_including_registration_fee` |
| 3 | Patients with fake numbers; registration fee collected, billed, waived with approver, unresolved | `test_item3_patients_use_fake_numbers_and_all_fee_outcomes_exist` |
| 4 | Appointments in every state through the real booking, check in, cancel, no show, reschedule endpoints | `test_items4_and_5_appointments_cover_every_status_and_visits_complete` |
| 5 | Visits completed through Mark visit completed, charges only through billing | `test_items4_and_5_appointments_cover_every_status_and_visits_complete`, audit line e |
| 6 | Billing: invoices, cash, UPI and card, part payments, unpaid, discounts, waivers, refund requests, advances | `test_item6_billing_has_methods_discounts_waivers_refunds_advances` |
| 7 | Packages sold and sessions consumed by completed visits | `test_item7_packages_sold_and_sessions_consumed`, audit lines d and e |
| 8 | Corporate accounts, rates, patients, corporate invoices, consolidated invoice | `test_item8_corporate_accounts_rates_patients_and_consolidated`, audit line h |
| 9 | Receivable follow-ups with promised dates | `test_item9_followups_with_promises` |
| 10 | Today is never closed (older days are closed from B-4 on) | `test_item10_today_is_never_closed` |
| Safety | Never uses `hospai_v2.db`; refuses a database that has patients | `test_real_database_is_never_a_target`, `test_second_run_refuses_a_database_with_patients` |

## Audit lines (printed by the generator, checked by the tests)

| Line | Checked by |
|---|---|
| a. invoice balance = total - payments - waived - credit notes | `test_small_run_passes_every_audit_line` (11 PASS, no FAIL) |
| b. patient balances = open non corporate invoice balances | same |
| c. no over allocated payment, non advance payments fully allocated | same |
| d. package sold - used = remaining | same |
| e. no package covered visit billed as a single session | same |
| f. no negative balance | same |
| g. every payment, waiver and refund has an audit entry | same |
| h. corporate invoices are not in patient dues | same |
| i. counts printed | `test_small_run_counts_are_above_zero` |

Ageing buckets 0-30, 31-60 and 61-90 are filled by the medium and large sizes. That is checked by eye in `TEST_CHECKLIST_SEED1.md` step 9 and was verified against the medium database when this task was built.
