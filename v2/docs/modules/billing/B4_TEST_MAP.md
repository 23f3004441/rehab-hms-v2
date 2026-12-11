# B-4 test map (expenses, payables, day close, dashboard, exports)

Backend tests are in `v2/backend/tests/test_billing_b4.py` (49 tests), plus `test_consistency.py` (B-4 scenario), `test_seed_demo.py` (demo data) and the front end smoke script `v2/scripts/smoke_frontend_b4.mjs`.

## Part 1: schema check

| # | Requirement | Test or evidence |
|---|---|---|
| 1.1 | Existing DB-2A tables are enough, no migration 0016 | `alembic check` clean on a fresh database; `test_migrations_and_bootstrap.py` unchanged. Payment state (paid, partly paid) is derived from `v_expense_balance`, per-mode day close detail lives in `day_close.snapshot_json` |

## Part 2: expenses and payables

| # | Requirement | Test |
|---|---|---|
| 2.1 | Categories: list, add, deactivate | `test_a_categories_list_add_deactivate` |
| 2.2 | Expense entry fields and draft status | `test_a_expense_is_a_draft_and_draft_can_be_edited`, `test_a_expense_validation_in_plain_words` |
| 2.2 | Approval by the approval key or an approver, no self approval without the key | `test_b_entering_user_without_the_key_cannot_approve_own_expense`, `test_b_key_holder_may_approve_their_own_expense`, `test_b_wrong_approver_password_refused_and_five_failures_lock`, `test_b_only_a_draft_can_be_approved` |
| 2.3 | Payments reduce the payable, overpay refused, closed date blocks | `test_c_part_payment_and_balance_equals_view`, `test_c_overpayment_is_refused`, `test_c_unapproved_expense_cannot_be_paid`, `test_c_non_cash_needs_a_reference_and_mode_must_be_listed`, `test_c_payment_date_rules`, `test_e_closed_day_blocks_payment_refund_and_expense_payment` |
| 2.4 | Payables list with ageing, filters, totals from the view | `test_d_payables_list_ageing_filters_and_totals_from_view`, `test_d_fully_paid_expense_leaves_payables`, `test_d_expense_list_filters` |
| 2.5 | Cancel with reason and approval, cancelled leaves totals | `test_d_cancel_needs_reason_and_approver_and_leaves_totals`, `test_d_expense_with_payments_cannot_be_cancelled` |
| 2.6 | No editing of approved or paid expenses | `test_a_approved_expense_cannot_be_edited` |

## Part 3: daily cash close

| # | Requirement | Test |
|---|---|---|
| 3.1 | Expected by mode, cash refunds and cash expenses, expected cash in hand | `test_e_preview_arithmetic_by_mode`, `test_e_cash_refund_reduces_expected_cash`, `test_e_non_cash_modes_are_not_reduced_by_expense_payments`, `test_e_opening_cash_comes_from_the_last_closed_day`, `test_e_negative_cash_needs_an_opening_cash_figure` |
| 3.2 | Counted amounts, difference per mode, reason required | `test_e_difference_needs_a_reason`, `test_e_other_mode_difference_also_needs_reason`, `test_e_missing_counted_amount_is_asked_for`, `test_e_check_endpoint_shows_differences_without_saving` |
| 3.3 | Close writes day_close and is audited, closed day blocks payment, refund and expense payment | `test_e_close_with_matching_counts_and_report`, `test_e_closed_day_blocks_payment_refund_and_expense_payment`, `test_h_every_money_write_is_audited` |
| 3.4 | Reopen needs a reason and an approver, audited, in history | `test_e_reopen_needs_reason_and_approver_then_work_resumes`, `test_e_reopen_of_an_open_day_refused` |
| 3.5 | History list and report with the same data | `test_e_close_with_matching_counts_and_report`, `test_g_day_close_and_collections_by_mode_exports`, smoke script (day close screen) |
| 3.6 | Placeholder day close test replaced | `test_consistency_day_close_and_expenses_same_number_everywhere` (the two other placeholders, discharge clearance and reports revenue, belong to other modules and stay skipped) |
| 3.7 | Close once, no future date, warnings do not block | `test_e_double_close_and_future_date_refused`, `test_e_warnings_list_open_items_but_do_not_block` |

## Part 4: billing dashboard

| # | Requirement | Test |
|---|---|---|
| 4.1 | KPI cards equal the views | `test_f_cards_equal_the_views`, `test_f_dashboard_matches_billing_summary_and_receivables`, `test_f_refunds_waivers_and_range_selector` |
| 4.2 | Charts (by day, by mode, ageing, top services, receivables vs payables) | `test_f_cards_equal_the_views`, `test_f_top_services_and_each_card_links_to_its_list`, smoke script (dashboard draws five charts) |
| 4.3 | Date range selector changes cards and charts | `test_f_refunds_waivers_and_range_selector`, smoke script (range buttons) |
| 4.4 | Each KPI links to its list | `test_f_top_services_and_each_card_links_to_its_list`, smoke script (open list link) |

## Part 5: exports

| # | Requirement | Test |
|---|---|---|
| 5.1 | CSV and Excel for the eight reports | `test_g_invoices_payments_refunds_receivables_exports_equal_screens`, `test_g_expenses_and_payables_export_equal_the_screen`, `test_g_day_close_and_collections_by_mode_exports`, `test_g_xlsx_is_a_real_workbook_with_the_same_numbers` |
| 5.2 | Same query and filters as the screen | `test_g_filters_carry_over_to_the_export`, `test_g_expenses_and_payables_export_equal_the_screen` |
| 5.3 | Header rows, rupees with two decimals, UTF-8 BOM | `test_g_header_rows_business_report_period_generated`, `test_g_expenses_and_payables_export_equal_the_screen`, `test_g_csv_text_cannot_run_as_a_formula` |
| 5.4 | Permission checked like the screen | `test_h_reception_sees_none_of_it`, `test_h_view_only_user_cannot_write`, `test_g_unknown_report_and_format` |

## Part 6: access

| # | Requirement | Test |
|---|---|---|
| 6.1 | Existing keys only (billing.expenses, billing.reconcile, billing.view, approve.expense, approve.reopen_day), no new key | `test_h_finance_manager_gets_all_of_b4_by_default` |
| 6.2 | Reception sees none of the expense or day close screens | `test_h_reception_sees_none_of_it` |
| 6.3 | Screens live under Billing, sidebar unchanged | smoke script and browser check (tabs inside Billing) |

## Tests list in the brief

| Brief item | Test |
|---|---|
| self approval refused | `test_b_entering_user_without_the_key_cannot_approve_own_expense` |
| balance equals total minus payments from the view | `test_c_part_payment_and_balance_equals_view` |
| double close refused, future date refused | `test_e_double_close_and_future_date_refused` |
| audit entries for every money write | `test_h_every_money_write_is_audited`, demo audit lines j, k, l |
| same number everywhere | `test_consistency_day_close_and_expenses_same_number_everywhere`, `test_f_dashboard_matches_billing_summary_and_receivables` |
| demo generator extended | `test_b4_expenses_cover_every_state_and_payables_have_a_balance`, `test_b4_past_days_are_closed_once_with_one_small_difference_and_today_is_open` |

No rows are MISSING.
