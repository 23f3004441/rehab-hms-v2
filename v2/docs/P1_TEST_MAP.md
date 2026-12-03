# Phase P-1 & P-1b Verification Coverage Map

| # | Requirement | Proving Test Function(s) |
|---|---|---|
| 1 | Adult with Aadhaar saved (raw kept, normalized 12 digits) | `test_adult_aadhaar_and_invalid_aadhaar_rules`, `test_p1_registration_rules_identity_age_and_codes` (`test_p1_patients.py`) |
| 2 | Aadhaar not 12 digits rejected | `test_adult_aadhaar_and_invalid_aadhaar_rules`, `test_p1_registration_rules_identity_age_and_codes` (`test_p1_patients.py`) |
| 3 | Adult without ID rejected | `test_adult_without_id_and_no_id_basis_rejected` (`test_p1_patients.py`) |
| 4 | Adult with `no_id_basis` attempt rejected | `test_adult_without_id_and_no_id_basis_rejected` (`test_p1_patients.py`) |
| 5 | Passport accepted and uppercased (spaces rejected) | `test_passport_uppercased_and_child_rules`, `test_p1_registration_rules_identity_age_and_codes` (`test_p1_patients.py`) |
| 6 | Child without ID with guardian saved with `dedupe_key` | `test_passport_uppercased_and_child_rules` (`test_p1_patients.py`) |
| 7 | Child without guardian rejected | `test_passport_uppercased_and_child_rules` (`test_p1_patients.py`) |
| 8 | Child with ID and guardian saved | `test_passport_uppercased_and_child_rules` (`test_p1_patients.py`) |
| 9 | Same Aadhaar twice returns `409 ALREADY_REGISTERED` and creates nothing | `test_p1_duplicates_siblings_override_and_race_integrity` (`test_p1_patients.py`) |
| 10 | Same child twice (`dedupe_key`) returns `409 ALREADY_REGISTERED` | `test_p1_duplicates_siblings_override_and_race_integrity` (`test_p1_patients.py`) |
| 11 | Siblings sharing guardian phone with different names/DOBs do not collide or warn | `test_p1_duplicates_siblings_override_and_race_integrity` (`test_p1_patients.py`) |
| 12 | Possible duplicate warning bypassed with `confirm_not_duplicate` + override audit row | `test_p1_duplicates_siblings_override_and_race_integrity` (`test_p1_patients.py`) |
| 13 | Unique constraint race (`IntegrityError`) returns `409 ALREADY_REGISTERED` | `test_p1_duplicates_siblings_override_and_race_integrity` (`test_p1_patients.py`) |
| 14 | Phone normalisation (`+91 98765 43210` becomes `9876543210`) | `test_phone_normalisation_age_conversion_and_pt_code_sequence` (`test_p1_patients.py`) |
| 15 | Age entry converts to valid Jan 1 date + `dob_is_approximate=true` saved and shown | `test_phone_normalisation_age_conversion_and_pt_code_sequence`, `test_p1b_approximate_dob_saved_shown_and_cleared_on_exact_edit` (`test_p1_patients.py`) |
| 16 | Exact DOB edit with reason clears `dob_is_approximate=false` | `test_p1b_approximate_dob_saved_shown_and_cleared_on_exact_edit` (`test_p1_patients.py`) |
| 17 | Code sequence `PT-000001`, `PT-000002` with no repeats | `test_phone_normalisation_age_conversion_and_pt_code_sequence` (`test_p1_patients.py`) |
| 18 | List for Reception returns all patients | `test_p1_scope_break_glass_and_view_audit_throttle` (`test_p1_patients.py`) |
| 19 | List for Doctor returns only assigned patients | `test_p1_scope_break_glass_and_view_audit_throttle` (`test_p1_patients.py`) |
| 20 | `GET /api/patients/{id}` outside scope returns `403 OUT_OF_SCOPE` with accurate `can_break_glass` | `test_p1_scope_break_glass_and_view_audit_throttle` (`test_p1_patients.py`) |
| 21 | Break glass opens only that patient for 30 minutes and is audited | `test_p1_scope_break_glass_and_view_audit_throttle` (`test_p1_patients.py`) |
| 22 | Pharmacist and Lab technician get empty scope / denied | `test_p1_scope_break_glass_and_view_audit_throttle` (`test_p1_patients.py`) |
| 23 | Search by name, phone, code, and last ID digits; masked phone/ID in list rows | `test_p1_list_search_masking_not_yet_booked_and_pagination` (`test_p1_patients.py`) |
| 24 | "Not yet booked" filter uses `unattended_registration_flag_days` and excludes booked/episode patients | `test_p1_list_search_masking_not_yet_booked_and_pagination` (`test_p1_patients.py`) |
| 25 | Pagination and total count | `test_p1_list_search_masking_not_yet_booked_and_pagination` (`test_p1_patients.py`) |
| 26 | Edit ID or DOB requires reason (`>= 10` chars) and writes before/after to audit | `test_p1_edit_guardians_allergies_and_admin_deactivate_reactivate` (`test_p1_patients.py`) |
| 27 | Changing ID to existing patient's ID returns `ALREADY_REGISTERED` | `test_p1_edit_guardians_allergies_and_admin_deactivate_reactivate` (`test_p1_patients.py`) |
| 28 | Under 18 must keep at least one active guardian | `test_p1b_last_active_guardian_of_child_cannot_be_removed` (`test_p1_patients.py`) |
| 29 | Removed guardian sets `is_active=false`, `deactivated_at`, `deactivated_by_staff_id`, clears `is_primary`, hidden by default, visible with flag, reassigns earliest active primary & audits both | `test_p1b_guardian_removal_hidden_default_visible_flag_and_earliest_primary_reassigned` (`test_p1_patients.py`) |
| 30 | Allergies add, edit, deactivate (`is_active=false`), audited | `test_p1_edit_guardians_allergies_and_admin_deactivate_reactivate` (`test_p1_patients.py`) |
| 31 | Patient deactivate and reactivate Admin-only, mandatory reason, audited | `test_p1_edit_guardians_allergies_and_admin_deactivate_reactivate` (`test_p1_patients.py`) |
| 32 | Enquiries create (`ENQ-XXXXXX`), follow-up, lost (mandatory reason), atomic conversion via `enquiry_id` and `/convert` | `test_p1_enquiries_lifecycle_and_atomic_conversion` (`test_p1_patients.py`) |
| 33 | Audit `patient_registered`, `patient_viewed` (throttled per 10 min), every edit 1 audit row | `test_audit_patient_registered_single_edit_and_no_qr_token_leak`, `test_p1_scope_break_glass_and_view_audit_throttle` (`test_p1_patients.py`) |
| 34 | No `qr_token` anywhere in any API response | `test_audit_patient_registered_single_edit_and_no_qr_token_leak` (`test_p1_patients.py`) |
| 35 | Static smoke (JS/CSS served, no inline script, no CDN URL, no em dash anywhere in `v2`) | `test_p1_static_smoke_and_no_em_dash_in_v2` (`test_p1_patients.py`) |
| 36 | Migration `0011` (`dob_is_approximate`, guardian `is_active` / `deactivated_at` / `deactivated_by_staff_id`) upgrade, downgrade, re-upgrade, `alembic check` clean | `test_alembic_check_zero_drift`, `test_alembic_upgrade_downgrade_upgrade_cycle` (`test_migrations_and_bootstrap.py`) |
