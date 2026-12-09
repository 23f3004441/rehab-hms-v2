# Phase C-1 Fix 5 Test Map

Every requirement from Phase C-1 Fix 5 (`R1` to `R9`) is mapped below with zero `MISSING` rows.

**New tests added: `6`** (`4` backend tests in `v2/backend/tests/test_c1_fix5.py` and `2` frontend wrapper tests in `v2/backend/tests/test_c1_fix5_frontend.py` running `check_frontend.js` and `smoke_frontend_c1_fix5.mjs`).

## Requirement-to-Test Map

| ID | Requirement | Test / Verification |
|---|---|---|
| R1 | Dialog offers only Responsible doctor and Therapist | `smoke_frontend_c1_fix5.mjs` (`test_c1_fix5_frontend.py::test_c1_fix5_reassign_and_episodes_card_smoke`) |
| R2 | Role labels come from the shared map, no raw role key on screen | `smoke_frontend_c1_fix5.mjs` (`test_c1_fix5_frontend.py::test_c1_fix5_reassign_and_episodes_card_smoke`) + `test_c1_fix5.py::test_c1_fix5_static_no_raw_role_keys_or_regex_outside_validate` |
| R3 | Episodes card shows Assessed by, Responsible doctor, Therapist | `smoke_frontend_c1_fix5.mjs` (`test_c1_fix5_frontend.py::test_c1_fix5_reassign_and_episodes_card_smoke`) |
| R4 | Server refuses reassigning `assessing_doctor` with `REASSIGN_ROLE_NOT_ALLOWED` | `test_c1_fix5.py::test_c1_fix5_reassign_assessing_doctor_refused` |
| R5 | Preview endpoint refuses `assessing_doctor` | `test_c1_fix5.py::test_c1_fix5_preview_assessing_doctor_refused` |
| R6 | All Fix 4 reassign tests updated and still cover same-clinician, keep or move, conflict, arrived untouched, reason bounds, scope | `test_c1_fix4_reassign_same_clinician_refused`, `test_c1_fix4_reassign_preview_lists_upcoming_booked_for_role`, `test_c1_fix4_reassign_arrived_appointments_untouched_and_today_flagged`, `test_c1_fix4_reassign_atomic_move_and_keep_with_audit_before_after`, `test_c1_fix4_reassign_conflict_409_lists_all_clashes_and_rolls_back`, `test_c1_fix4_reassign_reason_bounds_10_to_500_refused`, `test_c1_fix4_reassign_scope_out_of_scope_blocked_on_preview_and_reassign`, `test_c1_fix4_reassign_role_eligibility_enforced`, `test_c1_fix4_reassign_preview_404_and_invalid_role`, `test_c1_fix4_static_no_em_dash_and_strict_model`, `test_c1_fix4_reassign_dialog_smoke`, plus `test_c1_episode_reassign_and_scope_change` and `test_c1_fix2_reassign_with_appointments_atomic_keep_move_and_conflict` |
| R7 | No regex literal or `new RegExp` outside `validate.js` | `test_v1_validation.py::test_v1_frontend_static_validation_hygiene_and_no_em_dash` |
| R8 | No undefined identifiers | `node scripts/check_frontend.js` + `test_c1_fix5_frontend.py::test_c1_fix5_frontend_no_undef` |
| R9 | Scope behaviour after reassignment documented | `v2/docs/ASSUMPTIONS.md` (item 42) + `test_c1_fix5.py::test_c1_fix5_scope_after_owner_doctor_reassign_history_preserved` |

## Manual Verification Checklist

1. **Episodes Card Read-Only Clinician Labels**:
   - Open a patient record with an episode -> confirm the Episodes card displays `Assessed by <name>`, `Responsible doctor: <name>`, and `Therapist: <name>` (only when a therapist is assigned), with no raw keys (`assessing_doctor`, `owner_doctor`, `treating_therapist`).
2. **Reassign Dialog Roles and Help Text**:
   - Click `More` -> `Reassign doctor or therapist` -> confirm the Role dropdown offers only `Responsible doctor (currently <name or unassigned>)` and `Therapist (currently <name or unassigned>)`, with help text `Responsible doctor: the doctor in charge of this patient's care now. Therapist: who delivers the sessions.`.
3. **Success Message and Unchanged Assessing Doctor**:
   - Reassign `Responsible doctor` from `DocTwo` to `DocOne` moving 2 appointments -> confirm toast reads `Responsible doctor changed from DocTwo to DocOne. 2 appointments moved, 0 kept.` and Episodes card updates `Responsible doctor: DocOne` while `Assessed by` remains unchanged.
