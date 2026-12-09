# Phase C-1 Fix 4 Test Map

Every requirement from Phase C-1 Fix 4 (`R1` to `R13`) is mapped below with zero `MISSING` rows.

**New tests added: `12`** (`10` backend tests in `v2/backend/tests/test_c1_fix4.py` and `2` frontend wrapper tests in `v2/backend/tests/test_c1_fix4_frontend.py` running `check_frontend.js` and `smoke_frontend_c1_fix4.mjs`).

## Requirement-to-Test Map

| ID | Requirement | Test / Verification |
|---|---|---|
| R1 | Role options show current holder and help text | `smoke_frontend_c1_fix4.mjs` (`test_c1_fix4_frontend.py::test_c1_fix4_reassign_dialog_smoke`) |
| R2 | New clinician list excludes current holder, rebuilds on role change | `smoke_frontend_c1_fix4.mjs` (`test_c1_fix4_frontend.py::test_c1_fix4_reassign_dialog_smoke`) + `test_c1_fix4.py::test_c1_fix4_reassign_role_eligibility_enforced` |
| R3 | No eligible clinician shows message and disables Confirm | `smoke_frontend_c1_fix4.mjs` (`test_c1_fix4_frontend.py::test_c1_fix4_reassign_dialog_smoke`) |
| R4 | Server refuses same clinician with `REASSIGN_SAME_CLINICIAN` | `test_c1_fix4.py::test_c1_fix4_reassign_same_clinician_refused` + `smoke_frontend_c1_fix4.mjs` (`test_c1_fix4_reassign_dialog_smoke`) |
| R5 | Appointments section lists upcoming booked appointments and requires a choice | `smoke_frontend_c1_fix4.mjs` (`test_c1_fix4_frontend.py::test_c1_fix4_reassign_dialog_smoke`) + `test_c1_fix4.py::test_c1_fix4_reassign_preview_lists_upcoming_booked_for_role` |
| R6 | No appointments shows the "Nothing to move" line | `smoke_frontend_c1_fix4.mjs` (`test_c1_fix4_frontend.py::test_c1_fix4_reassign_dialog_smoke`) |
| R7 | Move succeeds atomically and keep leaves them | `test_c1_fix4.py::test_c1_fix4_reassign_atomic_move_and_keep_with_audit_before_after` + `test_c1_fix2.py::test_c1_fix2_reassign_with_appointments_atomic_keep_move_and_conflict` |
| R8 | Conflict on move returns 409 and the dialog lists clashes | `test_c1_fix4.py::test_c1_fix4_reassign_conflict_409_lists_all_clashes_and_rolls_back` + `smoke_frontend_c1_fix4.mjs` (`test_c1_fix4_frontend.py::test_c1_fix4_reassign_dialog_smoke`) |
| R9 | Arrived appointments untouched | `test_c1_fix4.py::test_c1_fix4_reassign_arrived_appointments_untouched_and_today_flagged` |
| R10 | Reason below 10 or above 500 refused on both sides | `test_c1_fix4.py::test_c1_fix4_reassign_reason_bounds_10_to_500_refused` + `smoke_frontend_c1_fix4.mjs` (`test_c1_fix4_frontend.py::test_c1_fix4_reassign_dialog_smoke`) |
| R11 | Success message and Episodes card refresh | `smoke_frontend_c1_fix4.mjs` (`test_c1_fix4_frontend.py::test_c1_fix4_reassign_dialog_smoke`) |
| R12 | Scope: a user outside the patient's scope cannot see the preview or reassign | `test_c1_fix4.py::test_c1_fix4_reassign_scope_out_of_scope_blocked_on_preview_and_reassign` |
| R13 | Frontend check passes with zero undefined identifiers | `node scripts/check_frontend.js` + `test_c1_fix4_frontend.py::test_c1_fix4_frontend_no_undef` |

## Additional C-1 Fix 4 Regression Tests

- `test_c1_fix4.py::test_c1_fix4_reassign_preview_404_and_invalid_role`: Verifies `404 EPISODE_NOT_FOUND` and `422 VALIDATION_ERROR` on `GET /api/episodes/{id}/reassign-preview`.
- `test_c1_fix4.py::test_c1_fix4_static_no_em_dash_and_strict_model`: Verifies zero em dashes in C-1 Fix 4 files and `StrictRequestModel` extra field rejection on `POST /api/episodes/{id}/reassign`.

## Manual Verification Checklist

1. **Single Episode, Role Labels, and Role Help Line**:
   - Open a patient with one episode -> `More` -> `Reassign doctor or therapist`.
   - Confirm Episode renders as plain text (`EP-000001 (open)`), not a dropdown.
   - Confirm Role dropdown options read like `Assessing doctor (currently <name>)`, `Owner doctor (currently <name or unassigned>)`, `Treating therapist (currently <name or unassigned>)`.
   - Confirm the help line under Role reads: `Assessing doctor: who examined the patient first. Owner doctor: who is responsible for the care now. Therapist roles: who delivers the sessions.`
2. **New Clinician Exclusion, Rebuild on Role Change, and Empty State**:
   - Confirm the current holder of the selected role does not appear in `New clinician`.
   - Switch role (for example from `Assessing doctor` to `Owner doctor` or `Treating therapist`) and confirm `New clinician` rebuilds and excludes the holder of the newly chosen role.
   - Test with a role where only one clinician is eligible in the branch -> confirm `No other eligible clinician available` appears and `Confirm reassignment` is disabled.
3. **Appointments Section Always Visible, Required Choice, and Arrived Notice**:
   - Select a role with no upcoming booked appointments -> confirm `No upcoming booked appointments with <old clinician>. Nothing to move.` is visible.
   - Select a role with upcoming booked appointments -> confirm each appointment shows date, time, and kind, and neither `Keep them with <old clinician>` nor `Move them to <new clinician>` is selected by default.
   - If the patient has an `arrived` appointment today, confirm the one-line note `Arrived appointments today are never touched by reassignment.` is displayed.
   - Click `Confirm reassignment` without picking Keep or Move -> confirm an inline error blocks submission and no request is sent.
4. **Reason Validation, Conflict List, and Success Refresh**:
   - Enter a reason under 10 chars -> confirm inline error blocks submission.
   - Choose `Move them to <new clinician>` when the target clinician has a clash -> confirm `409 REASSIGN_APPOINTMENT_CONFLICT` stays in the dialog, lists which appointment(s) clash and why, and offers `Pick a new time`.
   - Resolve or choose `Keep them with <old clinician>` (or pick a free clinician) and submit with a 10-500 char reason -> confirm toast shows exact transition and counts (for example `Owner doctor changed from DocTwo to DocOne. 2 appointments moved, 0 kept.`), Episodes card refreshes with the new clinician, and `Admin -> Audit log` shows before and after values.
