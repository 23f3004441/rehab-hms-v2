# Phase P-1 Verification Coverage Map

| # | Requirement | Proving Test Function(s) |
|---|---|---|
| 1 | Adult with Aadhaar saved (raw kept, normalized 12 digits) | `test_p1_registration_rules_identity_age_and_codes` (`test_p1_patients.py`) |
| 2 | Aadhaar not 12 digits rejected | `test_p1_registration_rules_identity_age_and_codes` (`test_p1_patients.py`) |
| 3 | Adult without ID rejected | `test_p1_registration_rules_identity_age_and_codes` (`test_p1_patients.py`) |
| 4 | Adult with `no_id_basis` attempt rejected | `test_p1_registration_rules_identity_age_and_codes` (`test_p1_patients.py`) |
| 5 | Passport accepted and uppercased (spaces rejected) | `test_p1_registration_rules_identity_age_and_codes` (`test_p1_patients.py`) |
| 6 | Child without ID with guardian saved with `dedupe_key` | `test_p1_registration_rules_identity_age_and_codes` (`test_p1_patients.py`) |
| 7 | Child without guardian rejected | `test_p1_registration_rules_identity_age_and_codes` (`test_p1_patients.py`) |
| 8 | Child with ID and guardian saved | `test_p1_registration_rules_identity_age_and_codes` (`test_p1_patients.py`) |
| 9 | Phone normalisation (`+91 98765 43210` becomes `9876543210`) | `test_p1_registration_rules_identity_age_and_codes` (`test_p1_patients.py`) |
| 10 | Age entry converts to valid Jan 1 date | `test_p1_registration_rules_identity_age_and_codes` (`test_p1_patients.py`) |
| 11 | Code sequence `PT-000001`, `PT-000002` with no repeats | `test_p1_registration_rules_identity_age_and_codes` (`test_p1_patients.py`) |
| 12 | Registration creates no invoice, appointment, or episode | `test_p1_registration_rules_identity_age_and_codes` (`test_p1_patients.py`) |
| 13 | Same Aadhaar twice returns `409 ALREADY_REGISTERED` and creates nothing | `test_p1_duplicates_siblings_override_and_race_integrity` (`test_p1_patients.py`) |
| 14 | Same child twice (`dedupe_key`) returns `409 ALREADY_REGISTERED` | `test_p1_duplicates_siblings_override_and_race_integrity` (`test_p1_patients.py`) |
| 15 | Siblings sharing guardian phone with different names/DOBs do not collide or warn | `test_p1_duplicates_siblings_override_and_race_integrity` (`test_p1_patients.py`) |
| 16 | Possible duplicate warning bypassed with `confirm_not_duplicate` + audit override row | `test_p1_duplicates_siblings_override_and_race_integrity` (`test_p1_patients.py`) |
| 17 | Unique constraint race (`IntegrityError`) returns `409 ALREADY_REGISTERED` | `test_p1_duplicates_siblings_override_and_race_integrity` (`test_p1_patients.py`) |
| 18 | List for Reception returns all patients | `test_p1_scope_break_glass_and_view_audit_throttle` (`test_p1_patients.py`) |
| 19 | List for Doctor returns only assigned patients | `test_p1_scope_break_glass_and_view_audit_throttle` (`test_p1_patients.py`) |
| 20 | `GET /api/patients/{id}` outside scope returns `403 OUT_OF_SCOPE` with accurate `can_break_glass` | `test_p1_scope_break_glass_and_view_audit_throttle` (`test_p1_patients.py`) |
| 21 | Break glass opens only that patient for 30 minutes and is audited | `test_p1_scope_break_glass_and_view_audit_throttle` (`test_p1_patients.py`) |
| 22 | Pharmacist and Lab technician denied directory access | `test_p1_scope_break_glass_and_view_audit_throttle` (`test_p1_patients.py`) |
| 23 | `patient_viewed` audit throttled to once per 10 minutes per user/patient | `test_p1_scope_break_glass_and_view_audit_throttle` (`test_p1_patients.py`) |
| 24 | Search by name, phone, code, and last ID digits; masked phone/ID in list rows | `test_p1_list_search_masking_not_yet_booked_and_pagination` (`test_p1_patients.py`) |
| 25 | "Not yet booked" filter uses `unattended_registration_flag_days` and excludes booked/episode patients | `test_p1_list_search_masking_not_yet_booked_and_pagination` (`test_p1_patients.py`) |
| 26 | Pagination (`page_size=25`) and total count | `test_p1_list_search_masking_not_yet_booked_and_pagination` (`test_p1_patients.py`) |
| 27 | Edit demographic/ID/DOB requires min-10 reason for ID/DOB, writes single audit row with before/after | `test_p1_edit_guardians_allergies_and_admin_deactivate_reactivate` (`test_p1_patients.py`) |
| 28 | Editing ID to existing patient's ID returns `409 ALREADY_REGISTERED` | `test_p1_edit_guardians_allergies_and_admin_deactivate_reactivate` (`test_p1_patients.py`) |
| 29 | Under 18 must keep at least one guardian; add/edit/soft-deactivate audited | `test_p1_edit_guardians_allergies_and_admin_deactivate_reactivate` (`test_p1_patients.py`) |
| 30 | Allergies add, edit, deactivate (`is_active=false`) and severe allergy flag | `test_p1_edit_guardians_allergies_and_admin_deactivate_reactivate` (`test_p1_patients.py`) |
| 31 | Patient deactivate and reactivate Admin-only, mandatory reason, inactive searchable | `test_p1_edit_guardians_allergies_and_admin_deactivate_reactivate` (`test_p1_patients.py`) |
| 32 | Enquiries create (`ENQ-XXXXXX`), follow-up, lost (mandatory reason), convert via register & convert endpoint | `test_p1_enquiries_lifecycle_and_atomic_conversion` (`test_p1_patients.py`) |
| 33 | No `qr_token` leaked in any API response | `test_p1_registration_rules_identity_age_and_codes`, `test_p1_list_search_masking_not_yet_booked_and_pagination` (`test_p1_patients.py`) |
| 34 | Static JS/CSS assets served, no CDN URLs, no em dash anywhere in `v2` | `test_p1_static_smoke_and_no_em_dash_in_v2` (`test_p1_patients.py`) |
