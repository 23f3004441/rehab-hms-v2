# C-1 Fix 6 Test Coverage Map

Settled T-1 `xfail`, permission-gated UI controls with plain permission messages, and doctor-named Break bands.

## Requirement-to-Test Table

| Requirement | Mapped Test / Check |
|---|---|
| R1 `xfail` removed and T-1 check-in test passes for real | `v2/backend/tests/test_t1_calendar_rules.py::test_t1_first_assessment_checkin_sets_assessing_and_responsible_doctor` |
| R2 First check-in creates both doctor rows, audited, one transaction | `v2/backend/tests/test_c1_fix6.py::test_c1_fix6_checkin_creates_both_doctor_rows_audited_in_one_transaction` |
| R3 Backfill script adds missing rows, second run changes nothing | `v2/backend/tests/test_c1_fix6.py::test_c1_fix6_backfill_owner_doctor_idempotent` |
| R4 Controls hidden for user below edit on `calendar.book`, shown for edit | `v2/backend/tests/test_c1_fix6_frontend.py::test_c1_fix6_controls_hidden_below_edit_and_shown_for_edit` |
| R5 Muted reason line shown where controls are hidden | `v2/backend/tests/test_c1_fix6_frontend.py::test_c1_fix6_muted_permission_note_shown` |
| R6 Raw permission key never reaches the screen for a permission refusal | `v2/backend/tests/test_c1_fix6_frontend.py::test_c1_fix6_raw_permission_key_never_shown_in_ui` |
| R7 Break band names the doctor in All staff view and stays plain for one doctor | `v2/backend/tests/test_c1_fix6_frontend.py::test_c1_fix6_break_band_doctor_labels` |
| R8 No regex outside `validate.js`, no `innerHTML`, no em dashes | `v2/backend/tests/test_v1_validation.py::test_v1_frontend_static_validation_hygiene_and_no_em_dash` |
| R9 `node scripts/check_frontend.js` passes | `v2/backend/tests/test_c1_fix6_frontend.py::test_c1_fix6_frontend_no_undef` |
