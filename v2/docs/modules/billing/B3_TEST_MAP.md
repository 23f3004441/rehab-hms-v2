# B-3 requirement-to-test map (packages, receivables, corporate)

Tests are in `v2/backend/tests/test_billing_b3_packages.py` (package file) and `test_billing_b3_corporate.py` (corporate file) unless `test_consistency.py` is named. No requirement is MISSING.

| Req | Requirement | Tests |
|---|---|---|
| A1 | Package catalogue: fixed, monthly and quarterly, price, sessions, validity, services, department | `test_a_create_fixed_package_with_services_and_department`, `test_a_membership_period_sets_length_and_cap`, `test_a_update_changes_services_price_and_audits`, `test_a_list_filters_and_sold_count` |
| A2 | Validation, no hardcoded price, unique name | `test_a_package_validation`, `test_a_duplicate_package_name_refused`, `test_a_inactive_package_cannot_be_sold` |
| A3 | Catalogue permissions | `test_a_catalogue_permissions` |
| B1 | Sale creates a purchase and a billing line through add_invoice_line | `test_b_sale_creates_pending_purchase_and_draft_invoice_line`, `test_b_sale_unknown_patient_and_package` |
| B2 | Active when its invoice is issued; dates computed on the server | `test_b_issue_activates_and_dates_are_server_computed`, `test_b_sale_with_issue_flag_is_active_at_once`, `test_b_sale_never_accepts_client_prices_or_dates` |
| B3 | Normal B-2 payments (partial) | `test_b_package_paid_in_parts_through_normal_payment_flow`, `test_b_package_tax_and_audit` |
| B4 | Void cancels; used sessions block the void | `test_b_void_draft_invoice_cancels_purchase`, `test_b_void_issued_package_invoice_blocked_once_sessions_used` |
| B5 | Sale permissions, list and detail | `test_b_sale_permissions`, `test_b_purchase_list_and_detail` |
| C1 | Completing a visit consumes one session | `test_c_completing_a_visit_consumes_a_session`, `test_c_complete_endpoint_status_rules` |
| C2 | A covered visit is never billable as a single session | `test_c_covered_visit_is_never_billable`, `test_c_waiting_visits_reserve_sessions`, `test_c_already_billed_single_session_is_not_consumed` |
| C3 | One use per appointment; database rules | `test_c_one_use_per_appointment`, `test_c_session_use_database_rules` |
| C4 | Validity, coverage and balance limits | `test_c_visit_outside_validity_or_not_covered_stays_billable`, `test_c_no_sessions_left_makes_next_visit_billable`, `test_c_earliest_expiring_package_is_used_first` |
| C5 | Safety net for visits completed elsewhere | `test_c_sync_safety_net_for_visits_completed_elsewhere` |
| C6 | Reverse a use with reason and approver; visit billable again; audited | `test_c_reverse_use_needs_approver_restores_session_and_bills_again`, `test_c_reverse_use_rules` |
| C7 | Sessions used, remaining and expiry for the patient record and booking drawer | `test_c_patient_package_summary` |
| D1 | Expiry derived from dates and balance; close_expired_packages | `test_d_status_is_derived_from_dates_and_balance`, `test_d_close_expired_packages_is_idempotent_and_audited`, `test_d_expired_package_does_not_cover_later_visits` |
| D2 | Renewal linked to the old purchase | `test_d_renew_links_to_the_old_purchase`, `test_d_renew_rules` |
| D3 | Refund of unused sessions at the package rate, never above paid, with approver | `test_d_refund_unused_credits_value_and_requests_refund_for_paid_amount`, `test_d_refund_never_above_what_was_paid`, `test_d_refund_unpaid_package_only_credits`, `test_d_refund_unused_needs_approver_and_valid_state`, `test_d_nothing_to_refund_when_all_sessions_used`, `test_d_refunded_package_no_longer_covers_visits` |
| E1 | Revenue recognition on delivery or on collection | `test_e_measures_on_delivery_by_default`, `test_e_measures_on_collection_setting` |
| E2 | Separate billed, collected, recognised, deferred, receivable, advance, refund, adjustment | `test_e_measures_separate_advance_credit_and_refund`, `test_e_package_consistency_with_invoice_and_dues` |
| E3 | v_package_balance rounding and unused value | `test_e_view_rounds_consumed_value_half_up`, `test_e_unused_value_plus_consumed_equals_price` |
| F1 | Ageing buckets 0-30, 31-60, 61-90, 90+ from the due date | `test_f_bucket_boundaries`, `test_f_ageing_is_counted_from_the_due_date`, `test_f_not_yet_due_stays_in_first_bucket` |
| F2 | Totals come from the views | `test_f_totals_equal_the_views_and_each_other`, `test_f_paid_and_draft_and_void_invoices_are_not_receivables`, `test_f_waiver_and_credit_reduce_the_receivable` |
| F3 | Filters (bucket, department, corporate, search) | `test_f_filters`, `test_f_department_filter` |
| F4 | CSV from the same data, audited | `test_f_csv_matches_the_screen_data_and_is_audited` |
| F5 | Follow-ups: log, promise, validation, history | `test_f_followup_logged_with_promise`, `test_f_followup_validation`, `test_f_followup_on_settled_invoice`, `test_f_followup_database_rules` |
| F6 | Overdue and promised-today worklists | `test_f_worklists_overdue_promised_today_and_broken`, `test_f_closed_followup_leaves_the_worklists` |
| F7 | Permissions | `test_f_receivables_permissions`, `test_f_followup_permissions` |
| G1 | Corporate account master | `test_g_account_create_update_and_list`, `test_g_account_validation`, `test_g_account_permissions` |
| G2 | Linked patients | `test_g_link_and_unlink_patient` |
| G3 | Contracted rates beat every other rate; most recent valid contract wins | `test_g_contracted_rate_beats_every_other_rate`, `test_g_most_recent_valid_contract_wins_and_dates_apply`, `test_g_without_a_contract_the_normal_rules_apply`, `test_g_contract_for_another_account_is_ignored` |
| G4 | Contract duplicate, overlap and validation | `test_g_rate_duplicate_overlap_and_auto_close`, `test_g_rate_validation_and_audit` |
| G5 | Invoice billed to the corporate account, credit period, override | `test_g_invoice_billed_to_corporate_uses_credit_period_for_due_date`, `test_g_bill_to_patient_override`, `test_g_preview_reports_the_corporate_account` |
| G6 | Corporate invoices are not patient dues; corporate balance from v_corporate_balance | `test_g_corporate_invoices_are_not_patient_dues`, `test_g_patient_cannot_pay_a_corporate_invoice` |
| B-pay | Corporate payment allocated, never above balance, closed day, reversal | `test_g_corporate_payment_allocated_across_invoices`, `test_g_corporate_payment_rules`, `test_g_corporate_payment_blocked_on_closed_day_and_by_permission`, `test_g_corporate_payment_reversal_like_b2` |
| G7 | Consolidated invoice create, one per invoice, period, void releases | `test_g_consolidated_collects_unconsolidated_issued_invoices`, `test_g_consolidated_period_and_draft_invoices_are_respected`, `test_g_consolidated_outside_period_not_picked`, `test_g_an_invoice_is_in_one_consolidated_invoice_only`, `test_g_void_consolidated_releases_invoices` |
| G8 | Issue and pay consolidated (oldest first), permissions | `test_g_issue_pay_and_void_consolidated`, `test_g_consolidated_permissions` |
| G9 | Consolidated print and CSV use the same data | `test_g_consolidated_csv_same_as_screen_and_audited` |
| G10 | Corporate statement, balance, detail, CSV | `test_g_corporate_statement_closing_equals_the_view`, `test_g_corporate_statement_range_csv_and_validation`, `test_g_account_detail_has_invoices_payments_patients_and_ageing` |
| H | Screens discovered; endpoints need sign-in; static rules | `test_screens_for_b3_are_discovered`, `test_unauthenticated_requests_to_b3_endpoints`, `node scripts/check_frontend.js` |
| I | Same number on every screen | `test_consistency_package_sold_and_paid`, `test_consistency_package_session_consumed`, `test_consistency_package_expiry`, `test_consistency_package_unused_refund`, `test_consistency_corporate_invoice_consolidated_and_payment`, `test_consistency_receivable_ageing` (test_consistency.py) |
| J | No new permission key (existing keys reused) | `test_a_catalogue_permissions`, `test_b_sale_permissions`, `test_g_account_permissions`, `test_f_followup_permissions` |
| K | Migration 0015 upgrade, downgrade, upgrade with no drift | `test_migration_0015_cycle_keeps_data_and_no_drift` |
