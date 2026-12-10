# B-1 requirement-to-test map (Billing part 1)

Tests are in `v2/backend/tests/test_billing_b1.py` unless a file is named. There are 70 test functions there (74 cases with parameters) plus 2 new scenarios in `test_consistency.py`. No requirement is MISSING.

| Req | Requirement | Tests |
|---|---|---|
| A1 | Service catalogue with category, department, description, session minutes, effective date | `test_a_service_create_with_category_department_minutes`, `test_a_duplicate_active_kind_refused_and_update_audited` |
| A2 | Rates are append-only with effective_from; history kept | `test_a_rates_are_append_only_and_audited`, `test_a_later_start_closes_the_previous_open_rate` |
| A3 | resolve_rate: therapist, then department, then branch, then default, latest effective on the service date | `test_a_resolve_default_without_rates`, `test_a_rate_specificity_order`, `test_a_latest_effective_rate_on_service_date`, `test_a_future_rate_is_ignored_until_its_date`, `test_a_resolve_rate_function_directly` |
| A4 | Duplicate scope plus start refused (empty scope equal) | `test_a_duplicate_scope_and_start_refused_with_empty_scope`, `test_a_duplicate_scope_and_start_refused_with_full_scope` |
| A5 | Overlapping range of the same scope refused; other scopes allowed | `test_a_overlap_of_same_scope_refused`, `test_a_open_new_rate_before_later_existing_rate_refused`, `test_a_other_scope_same_dates_is_allowed` |
| A6 | Rate input validation and permissions | `test_a_rate_validation`, `test_a_rate_permissions` |
| A7 | No hardcoded fees: price comes from the catalogue, clients cannot send a price | `test_b_arrived_appointment_is_billable_with_catalogue_price`, `test_b_rate_override_changes_item_price`, `test_f_unknown_fields_are_rejected` |
| B1 | Booking never makes an item billable | `test_b_booked_appointment_is_not_billable`, `test_b_cancelled_noshow_booked_are_not_billable` |
| B2 | Arrived, in progress, completed are billable | `test_b_arrived_appointment_is_billable_with_catalogue_price`, `test_b_in_progress_and_completed_are_billable` |
| B3 | Not yet invoiced; returns after void | `test_b_billed_item_disappears_and_returns_after_void`, `test_c_same_item_cannot_be_billed_twice` |
| B4 | Not covered by a package | `test_b_package_covered_session_is_not_billable` |
| B5 | Only through add_invoice_line with unique source | `test_e_add_invoice_line_creates_draft_and_refuses_repeat_source`, `test_c_create_draft_has_context_and_code` |
| B6 | Missing price, registration fee, other patient | `test_b_missing_service_price_is_reported`, `test_b_registration_fee_item_appears_once`, `test_b_cannot_bill_another_patients_appointment` |
| C1 | Draft, preview, issue, void; server totals | `test_c_preview_returns_server_totals_and_writes_nothing`, `test_c_create_draft_has_context_and_code`, `test_c_issue_sets_date_and_default_due_date`, `test_c_void_draft_keeps_record_and_releases_items`, `test_math_round_half_up_and_tax_edges` |
| C2 | Tax per line, half up | `test_c_tax_rounds_half_up_on_the_line`, `test_c_discount_is_taken_before_tax`, `test_math_round_half_up_and_tax_edges` |
| C3 | Invoice number, due date, service date, department, therapist per line | `test_c_create_draft_has_context_and_code`, `test_c_issue_with_due_date_and_past_due_refused`, `test_f_overdue_flag_after_due_date` |
| C4 | Line discount with reason and approver | `test_c_discount_by_approver_records_approver_and_reason`, `test_c_discount_reason_must_come_from_the_list`, `test_c_fixed_discount_cannot_exceed_line`, `test_math_discount_rules` |
| C5 | Above the threshold gives 409 DISCOUNT_APPROVAL_REQUIRED unless an approver confirms | `test_c_discount_over_threshold_needs_approval_for_reception`, `test_c_threshold_setting_decides_when_approval_is_needed`, `test_c_wrong_or_unauthorised_approver_is_refused`, `test_c_preview_flags_approval_requirement` |
| C6 | Void needs a reason, keeps the record, releases items | `test_c_void_draft_keeps_record_and_releases_items`, `test_c_void_twice_refused`, `test_c_void_issued_needs_approver_for_non_approvers`, `test_c_void_issued_with_credit_is_refused` |
| C7 | Issued invoices are immutable except by credit note | `test_c_issued_invoice_is_immutable`, `test_c_issue_twice_refused` |
| D1 | Credit note on an issued invoice reduces v_invoice_balance | `test_d_credit_note_reduces_balance_everywhere`, `test_d_credit_note_to_zero_balance_shows_paid_status` |
| D2 | Reason required, approval needed, limits | `test_d_credit_note_needs_issued_invoice_reason_and_approver`, `test_d_credit_cannot_exceed_invoice_or_line` |
| D3 | Audited | `test_d_credit_note_is_audited_with_before_and_after`, `test_c_every_invoice_write_is_audited`, `test_f_audit_entries_belong_to_the_actor` |
| E1 | add_invoice_line real body | `test_e_add_invoice_line_creates_draft_and_refuses_repeat_source` |
| E2 | get_patient_dues, get_patient_account | `test_e_dues_and_account_follow_invoices`, `test_f_patient_account_endpoint` |
| E3 | get_registration_fee_status; BillingNotAvailable kept | `test_e_registration_fee_status_transitions` |
| F1 | Screens are discovered; permission aware | `test_f_screens_are_discovered`, `test_f_permissions_matrix`, `test_f_finance_manager_sees_billing_menu` |
| F2 | Lists, filters, pagination, KPI summary | `test_f_list_filters_pagination_and_balances_match_detail`, `test_f_summary_kpis` |
| F3 | Print reads the same data as the screen | `test_f_print_uses_same_data_as_detail` and `test_consistency_billed_session_dues_identical_on_every_screen` (test_consistency.py) |
| F4 | Frontend static rules (no innerHTML, no CDN, no undefined names) | `node scripts/check_frontend.js` |
| G1 | Money writes audited; one owner; dues identical everywhere | `test_c_every_invoice_write_is_audited`, `test_consistency_billed_session_dues_identical_on_every_screen` (test_consistency.py) |
| G2 | Validation module and rules published | `test_validation_percent_parsing_accepts_and_rejects`, `test_validation_rules_are_published` |
| G3 | Auth, CSRF, unknown fields | `test_f_unauthenticated_and_csrf`, `test_f_unknown_fields_are_rejected` |
| G4 | Registration fee status follows the invoice on every screen | `test_consistency_registration_fee_status_follows_the_invoice` (test_consistency.py) |
| H | Docs | This file, `TEST_CHECKLIST_B1.md`, DATA_MODEL.md section 3K, ASSUMPTIONS.md items 60 to 74 |
