# B-2 requirement-to-test map (Billing part 2)

Tests are in `v2/backend/tests/test_billing_b2.py` (91 functions) unless a file is named, plus 6 new scenarios in `test_consistency.py`. No requirement is MISSING.

| Req | Requirement | Tests |
|---|---|---|
| A1 | Record payment with mode, amount, reference, date, received by; manual entry | `test_a_full_payment_clears_invoice_and_issues_receipt`, `test_a_non_cash_needs_reference_and_mode_must_be_listed`, `test_a_payment_is_audited` |
| A2 | Part, full, multi-invoice payments | `test_a_part_payment_then_the_rest`, `test_a_one_payment_across_many_invoices`, `test_a_duplicate_invoice_in_allocations_refused` |
| A3 | Advance held as patient credit; applied later | `test_a_advance_is_held_and_not_allocated`, `test_a_apply_advance_to_invoice`, `test_a_apply_advance_in_pieces_until_used_up` |
| A4 | Never allocate above the balance or the payment | `test_a_allocation_above_balance_is_refused_and_writes_nothing`, `test_a_payment_amount_must_match_allocations`, `test_a_apply_advance_limits`, `test_a_payment_only_on_own_issued_invoices` |
| A5 | Amount validation, no floats | `test_a_bad_amounts_are_rejected`, `test_a_float_amount_is_rejected` |
| A6 | Reversal: reason, approver, original kept, allocations released, audited | `test_a_reversal_needs_approver_for_reception`, `test_a_admin_reverses_and_allocations_are_released`, `test_a_reversal_reason_required_and_twice_refused`, `test_a_reversing_an_applied_advance_reopens_the_invoice`, `test_a_reversal_blocked_when_a_refund_exists`, `test_a_reversal_is_audited_with_balances`, `test_a_finance_manager_can_reverse_directly` |
| A7 | Closed business date is a clear business error | `test_a_closed_business_date_blocks_payment_with_clear_error`, `test_a_back_dated_payment_rules` |
| A8 | No payment edits; list, filters, permissions | `test_a_payments_cannot_be_edited_or_deleted`, `test_a_payment_list_filters_and_pages`, `test_a_payment_permissions`, `test_i_unauthenticated_and_csrf_on_collections` |
| B1 | Receipt is its own document and number sequence | `test_b_receipt_content_and_sequence` |
| B2 | Reversed payment shows a cancelled receipt | `test_b_reversed_payment_receipt_is_cancelled` |
| B3 | Reprint audited and marked Duplicate copy | `test_b_first_print_is_original_then_duplicate`, `test_b_receipt_unknown_payment_is_404` |
| C1 | Refund request, approval, processing flow | `test_c_advance_refund_full_flow`, `test_c_reject_flow`, `test_c_process_rules` |
| C2 | Never above refundable (reserved by pending requests) | `test_c_refund_never_above_refundable`, `test_c_allocated_payment_has_nothing_refundable`, `test_c_reversed_payment_cannot_be_refunded`, `test_c_refund_request_validation` |
| C3 | Approval by approver or refund setting | `test_c_refund_needs_an_approver`, `test_c_setting_can_skip_approval`, `test_c_refund_policy_none_and_partial` |
| C4 | Refund against a credit note | `test_c_credit_note_refund_on_overpaid_invoice`, `test_c_credit_note_refund_needs_overpayment` |
| C5 | Lists, options, audit, refund receipt | `test_c_refund_list_options_and_audit`, `test_c_refund_receipt_prints_and_marks_duplicates` |
| D1 | Waiver lowers balance, recorded never deleted | `test_d_waiver_lowers_balance_and_is_recorded`, `test_d_fully_waived_invoice_shows_paid_status_and_zero_dues` |
| D2 | Waived, discounted and credit-noted are distinct | `test_d_waived_discounted_and_credited_are_different_measures` |
| D3 | Reason list, limit, approver, audit | `test_d_waiver_limits_and_reason`, `test_d_waiver_needs_an_approver_for_reception`, `test_d_waiver_only_on_issued_invoice_and_audited` |
| E1 | Collect now (invoice line and payment in one transaction) | `test_e_collect_creates_invoice_line_and_payment_together`, `test_e_failed_collect_leaves_nothing_behind` |
| E2 | Bill to account, waive | `test_e_bill_to_account_only_adds_the_line`, `test_e_waive_needs_approver_and_reason`, `test_e_collect_after_issued_due_invoice`, `test_e_waive_after_issued_due_invoice` |
| E3 | One fee per patient on the server | `test_e_only_one_registration_fee_per_patient`, `test_e_billed_fee_cannot_be_billed_again`, `test_e_no_registration_service_gives_clear_error` |
| E4 | registration_fee_blocks_booking respected | `test_e_registration_fee_blocks_booking_only_when_setting_on_and_due`, `test_e_booking_allowed_when_fee_not_charged_or_paid_even_with_setting_on` |
| F | Manual lines on drafts, own permission, audited | `test_f_manual_line_on_draft_updates_totals_and_is_audited`, `test_f_manual_line_never_on_issued_or_void`, `test_f_manual_line_needs_its_own_permission`, `test_f_manual_line_validation`, `test_f_manual_line_then_issue_and_pay`, `test_f_two_manual_lines_can_share_a_description` |
| G | Approver lockout (5 in 10 minutes, 10 minute block, audited) | `test_g_five_wrong_passwords_lock_the_approver_flow`, `test_g_lock_ends_after_ten_minutes`, `test_g_four_failures_do_not_lock`, `test_g_failures_against_one_approver_lock_it_for_everyone`, `test_g_failures_for_other_approvers_do_not_lock_this_one`, `test_g_self_approval_is_never_locked`, `test_g_lockout_applies_to_discounts_credit_notes_and_waivers_too` |
| H1 | Patient account from views | `test_h_account_detail_lists_everything_from_the_views`, `test_h_account_and_statement_permissions` |
| H2 | get_patient_account includes payments, advance, refunds | `test_h_get_patient_account_includes_payments_advance_and_refunds` |
| H3 | Statement opening, rows, closing, reconciles with views | `test_h_statement_rows_and_closing_balance`, `test_h_statement_reconciles_after_a_busy_history`, `test_h_statement_opening_balance_for_a_later_range`, `test_h_voided_invoice_nets_out_of_the_statement`, `test_h_statement_range_validation` |
| H4 | CSV uses the same data and is safe | `test_h_csv_matches_the_screen_data_and_is_audited`, `test_h_csv_neutralises_formula_cells` |
| I | Screens discovered; shared builders; static rules | `test_i_b2_screens_are_discovered`, `node scripts/check_frontend.js` |
| J | Same number on every screen | `test_consistency_payment_same_number_everywhere`, `test_consistency_advance_applied_same_number_everywhere`, `test_consistency_refund_same_number_everywhere`, `test_consistency_waiver_same_number_everywhere`, `test_consistency_reversal_same_number_everywhere`, `test_consistency_registration_fee_collected_same_number_everywhere` (test_consistency.py) |
| K | Permission key and role defaults | `test_k_permission_key_and_role_defaults`, `test_p0_r7_billing_interface_stub_contract` (test_p0_parallel_ready.py) |
| L | Migration 0014 and constraints | `test_l_migration_0014_cycle_with_data_and_no_drift`, `test_db_invoice_waiver_and_refund_request_constraints`, `test_db_invoice_balance_view_columns_and_formula` |
