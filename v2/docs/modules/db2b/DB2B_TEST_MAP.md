# DB-2B requirement to test map

Test file: `v2/backend/tests/test_db2b.py` (26 tests), cross-module scenario in `tests/test_consistency.py`, migration and bootstrap counts in `tests/test_migrations_and_bootstrap.py`, front end in `scripts/smoke_frontend_db2b.mjs`.

| Req | Requirement | Test |
|-----|-------------|------|
| R1 | Patient email, blood group, marital status, priority, referring doctor, referral centre, known conditions save and read back | test_r1_patient_new_fields_round_trip |
| R2 | Bad email, blood group, marital status or priority is refused with a field message | test_r2_patient_new_fields_are_validated |
| R3 | Patient update sets and clears the new fields and the audit entry carries before and after | test_r3_patient_update_sets_clears_and_audits |
| R4 | Priority defaults to normal; duplicate patient rules are unchanged | test_r4_default_priority_normal_and_duplicate_rules_untouched |
| R5 | 12 starter outcome measures exist and bootstrap adds no duplicates | test_r5_twelve_starter_measures_and_bootstrap_idempotent |
| R6 | Measure catalogue has version, per region, side, movement flags and keywords; create and update are audited | test_r6_measure_catalogue_depth_create_update_audit |
| R7 | A Recorded reading needs a number inside the scale with at most 2 decimals | test_r7_reading_recorded_needs_value_in_range |
| R8 | Unable to assess and Declined need a reason of 10 or more characters; other statuses refuse a reason or value | test_r8_unable_and_declined_need_reason_others_refuse_one |
| R9 | Region, side and movement are required only when the measure uses them and refused otherwise | test_r9_region_side_movement_only_where_the_measure_uses_them |
| R10 | The database itself enforces value and reason rules on measure_reading | test_r10_database_enforces_value_and_reason_rules |
| R11 | Keyword suggestions return measures and never create an episode measure | test_r11_keyword_suggestions_never_create_anything |
| R12 | Equipment saves serial number, service dates and status (default In service) | test_r12_equipment_fields_saved_default_status_in_service |
| R13 | Equipment fields are refused for other kinds; next service cannot precede last service; moving away from Equipment clears the status | test_r13_equipment_fields_refused_for_other_kinds_and_bad_dates |
| R14 | Due-soon list holds overdue and due-soon active equipment only, window from the setting or query, equals the database | test_r14_due_soon_list_matches_rules_and_setting |
| R15 | Exercise default sets and reps (1 to 50, 1 to 500) | test_r15_exercise_default_sets_and_reps |
| R16 | Lab test sample type, fasting required, turnaround hours | test_r16_lab_test_details |
| R17 | Diagnostic centre catalogue: create, duplicate name, validation, update, search, deactivate, audit | test_r17_diagnostic_centre_catalogue |
| R18 | Staff department, employment type, weekly off | test_r18_staff_hr_fields |
| R19 | Allowances and default deductions: replace, server totals equal the rows, duplicates refused, removal deactivates, audit | test_r19_pay_components_replace_totals_audit |
| R20 | Therapy templates with exercises: create, duplicates, missing and inactive exercises, replace list, deactivate, audit | test_r20_therapy_templates |
| R21 | A Reception user is refused on every new admin endpoint | test_r21_permissions_non_admin_refused |
| R22 | Clinicians can use suggestions but not pay components | test_r22_suggestions_allowed_for_clinicians |
| R23 | The options endpoint lists observation statuses, reason-required statuses, blood groups, weekdays, departments, equipment statuses | test_r23_options_lists |
| R24 | The equipment warning window is a branch setting | test_r24_new_settings_and_codes_registered |
| R25 | Database CHECK constraints on the new patient columns | test_r25_database_constraints_on_new_columns |
| R26 | Same number everywhere for patient fields (detail, database) | test_r26_patient_summary_sources_agree |
| R27 | Cross-module: patient fields on detail, database and audit agree; due-soon counts equal SQL for three windows | test_consistency_db2b_patient_fields_and_equipment_same_everywhere |
| R28 | Migration 0016 upgrades, downgrades and re-upgrades with no drift; views survive | test_alembic_upgrade_downgrade_upgrade_cycle, test_alembic_check_zero_drift |
| R29 | Bootstrap stays idempotent with the new setting and starter measures | test_bootstrap_idempotent_and_no_dummy_data |
| R30 | Front end: extra patient fields, new catalogues, read-only equipment list, staff HR fields | scripts/smoke_frontend_db2b.mjs (4 checks) |
