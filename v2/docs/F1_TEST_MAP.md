# Phase F-1 Verification Coverage Map

| # | Requirement | Proving Test Function(s) |
|---|---|---|
| 1 | Login success (case-insensitive username, user profile returned) | `test_login_success_case_insensitive_and_cookie_flags` (`test_f1_auth.py`) |
| 2 | Wrong password rejected | `test_login_unknown_user_and_wrong_password_identical_message` (`test_f1_auth.py`) |
| 3 | Unknown username returns same message as wrong password | `test_login_unknown_user_and_wrong_password_identical_message` (`test_f1_auth.py`) |
| 4 | Lockout after 5 failures | `test_login_lockout_after_5_failures_and_expiry` (`test_f1_auth.py`) |
| 5 | Lockout expiry | `test_login_lockout_after_5_failures_and_expiry` (`test_f1_auth.py`) |
| 6 | `must_change_password` gate | `test_must_change_password_gate_and_change_rules` (`test_f1_auth.py`) |
| 7 | Logout revokes session | `test_session_logout_logout_all_expired_and_deactivated_user` (`test_f1_auth.py`) |
| 8 | Logout-all revokes all user sessions | `test_session_logout_logout_all_expired_and_deactivated_user` (`test_f1_auth.py`) |
| 9 | Expired session rejected | `test_session_logout_logout_all_expired_and_deactivated_user` (`test_f1_auth.py`) |
| 10 | Deactivated user rejected immediately | `test_session_logout_logout_all_expired_and_deactivated_user` (`test_f1_auth.py`), `test_deactivated_staff_and_inactive_account_rejected_immediately` (`test_f1_verification_gaps.py`) |
| 11 | CSRF header missing or invalid / cross-origin rejected | `test_csrf_rejection_rules` (`test_f1_auth.py`) |
| 12 | Cookie is `HttpOnly` and `SameSite` | `test_login_success_case_insensitive_and_cookie_flags` (`test_f1_auth.py`) |
| 13 | Permission order `none < view < edit < yes` | `test_permission_ordering_same_key_multi_role_and_break_glass_denied` (`test_f1_verification_gaps.py`) |
| 14 | Multi-role highest level wins | `test_permission_hierarchy_inactive_role_and_admin_lock` (`test_f1_permissions_and_scope.py`), `test_permission_ordering_same_key_multi_role_and_break_glass_denied` (`test_f1_verification_gaps.py`) |
| 15 | Inactive role grants nothing | `test_permission_hierarchy_inactive_role_and_admin_lock` (`test_f1_permissions_and_scope.py`) |
| 16 | Admin role cannot lose permissions | `test_permission_hierarchy_inactive_role_and_admin_lock` (`test_f1_permissions_and_scope.py`) |
| 17 | Menu per default role (`Admin`, `Doctor`, `Therapist`, `Nurse`, `Reception`, `Pharmacist`, `Lab technician`) | `test_menu_computation_per_default_role_and_403_no_leak` (`test_f1_permissions_and_scope.py`) |
| 18 | 403 without data leak | `test_menu_computation_per_default_role_and_403_no_leak` (`test_f1_permissions_and_scope.py`), `test_permission_ordering_same_key_multi_role_and_break_glass_denied` (`test_f1_verification_gaps.py`) |
| 19 | Scope rule a (`see_all` / Admin) | `test_scope_helper_rules_a_to_g_and_union` (`test_f1_permissions_and_scope.py`), `test_scope_session_record_nurse_exclusions_and_admin_all` (`test_f1_verification_gaps.py`) |
| 20 | Scope rule b (Reception / `patients.list`) | `test_scope_helper_rules_a_to_g_and_union` (`test_f1_permissions_and_scope.py`) |
| 21 | Scope rule c (Doctor) | `test_scope_helper_rules_a_to_g_and_union` (`test_f1_permissions_and_scope.py`) |
| 22 | Scope rule d (Therapist) | `test_scope_helper_rules_a_to_g_and_union` (`test_f1_permissions_and_scope.py`), `test_scope_session_record_nurse_exclusions_and_admin_all` (`test_f1_verification_gaps.py`) |
| 23 | Scope rule e (Nurse) | `test_scope_helper_rules_a_to_g_and_union` (`test_f1_permissions_and_scope.py`), `test_scope_session_record_nurse_exclusions_and_admin_all` (`test_f1_verification_gaps.py`) |
| 24 | Scope rule f (Pharmacist and Lab get nothing) | `test_scope_helper_rules_a_to_g_and_union` (`test_f1_permissions_and_scope.py`) |
| 25 | Scope rule g (Union of roles) | `test_scope_helper_rules_a_to_g_and_union` (`test_f1_permissions_and_scope.py`) |
| 26 | Break glass needs reason, expires after 30 minutes, audited, opens only that one patient | `test_break_glass_endpoint_audit_single_patient_and_30min_expiry` (`test_f1_permissions_and_scope.py`), `test_permission_ordering_same_key_multi_role_and_break_glass_denied` (`test_f1_verification_gaps.py`) |
| 27 | Every admin mutation writes exactly one audit row with before and after | `test_every_admin_mutation_writes_exact_single_audit_row` (`test_f1_verification_gaps.py`), `test_catalogues_crud_exact_money_constraints_and_audit` (`test_f1_admin_and_static.py`) |
| 28 | Secrets redacted in audit | `test_audit_redaction_rollback_and_filters` (`test_f1_audit_and_settings.py`) |
| 29 | Rolled back change leaves no audit row | `test_audit_redaction_rollback_and_filters` (`test_f1_audit_and_settings.py`) |
| 30 | `audit_log` cannot be altered | `test_rule_audit_log_append_only` (`test_db_rules.py`) |
| 31 | Settings invalid value rejected, default served, change audited | `test_settings_defaults_validation_audit_and_helper` (`test_f1_audit_and_settings.py`) |
| 32 | Last admin cannot be deactivated | `test_last_admin_cannot_be_deactivated_or_stripped_and_temp_pw_shown_once` (`test_f1_admin_and_static.py`) |
| 33 | Last admin role cannot be removed | `test_last_admin_cannot_be_deactivated_or_stripped_and_temp_pw_shown_once` (`test_f1_admin_and_static.py`) |
| 34 | Temporary password shown once only | `test_last_admin_cannot_be_deactivated_or_stripped_and_temp_pw_shown_once` (`test_f1_admin_and_static.py`) |
| 35 | Catalogue create, edit, deactivate with no delete | `test_catalogues_crud_exact_money_constraints_and_audit` (`test_f1_admin_and_static.py`), `test_catalogue_full_edit_deactivate_and_no_delete_across_domains` (`test_f1_verification_gaps.py`) |
| 36 | Money `499.50` rupees stores `49950` paise exactly | `test_catalogues_crud_exact_money_constraints_and_audit` (`test_f1_admin_and_static.py`), `test_catalogue_full_edit_deactivate_and_no_delete_across_domains` (`test_f1_verification_gaps.py`) |
| 37 | Duplicate service price returns 409 | `test_catalogues_crud_exact_money_constraints_and_audit` (`test_f1_admin_and_static.py`) |
| 38 | `bed_day` needs ward type | `test_catalogues_crud_exact_money_constraints_and_audit` (`test_f1_admin_and_static.py`) |
| 39 | Startup refuses a database not at head | `test_startup_refuses_database_not_at_head` (`test_f1_admin_and_static.py`), `test_startup_refuses_behind_head_0001_explicitly` (`test_f1_verification_gaps.py`) |
| 40 | Static smoke (files served, no inline script, no CDN URL, no em dash character) | `test_frontend_static_served_and_hygiene_smoke` (`test_f1_admin_and_static.py`) |
