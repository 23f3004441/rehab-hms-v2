# Phase C-1 Fix 3 Test Map

Every requirement from Phase C-1 Fix 3 (`R1` to `R10`) is mapped below with zero `MISSING` rows.

## Requirement-to-Test Map

| ID | Requirement | Test / Verification |
|---|---|---|
| R1 | Reschedule dialog opens without error | `node scripts/check_frontend.js` (`test_c1_fix3_frontend_no_undef`) + `smoke_frontend_c1_fix3.mjs` (`test_c1_fix3_browserless_flows_smoke`) |
| R2 | Reschedule save sends `POST .../reschedule` and own slot is offered | `smoke_frontend_c1_fix3.mjs` (`test_c1_fix3_browserless_flows_smoke`) + `test_c1_fix2_reschedule_excludes_own_slot_and_doctor_isolation` |
| R3 | Reassign dialog opens without error | `node scripts/check_frontend.js` (`test_c1_fix3_frontend_no_undef`) + `smoke_frontend_c1_fix3.mjs` (`test_c1_fix3_browserless_flows_smoke`) |
| R4 | Reassign requires clinician and reason 10 to 500 | `smoke_frontend_c1_fix3.mjs` (`test_c1_fix3_browserless_flows_smoke`) + `test_c1_calendar.py::test_c1_episode_reassign_and_scope_change` |
| R5 | Reassign shows `409` conflict message | `smoke_frontend_c1_fix3.mjs` (`test_c1_fix3_browserless_flows_smoke`) + `test_c1_fix2_reassign_with_appointments_atomic_keep_move_and_conflict` |
| R6 | Cancel confirm sends `POST .../cancel` with a valid reason | `smoke_frontend_c1_fix3.mjs` (`test_c1_fix3_browserless_flows_smoke`) |
| R7 | Cancel with invalid reason shows inline error and sends nothing | `smoke_frontend_c1_fix3.mjs` (`test_c1_fix3_browserless_flows_smoke`) |
| R8 | No undefined identifiers in any frontend screen file | `node scripts/check_frontend.js` + `test_c1_fix3_frontend.py::test_c1_fix3_frontend_no_undef` |
| R9 | Backend untouched and all existing tests pass | Full pytest suite run (`Rehab-HMS\.venv\Scripts\python.exe -m pytest Rehab-HMS\v2\backend\tests -v`) |
| R10 | Silent failure handlers fixed and listed | Reported in Section 3 of C-1 Fix 3 report + manual verification checklist |

## Manual Verification Checklist (3 Flows)

1. **Flow A: Reschedule Appointment (`Calendar`)**
   - Open `http://localhost:8010`, sign in, and open `Calendar`.
   - Click a `booked` appointment block -> click `Reschedule`.
   - Confirm the Reschedule modal opens with no console errors, the clinician/date load free slots, and the appointment's own current start time is selectable.
   - Enter a reason of 10-500 characters and click `Save reschedule` -> confirm `POST /api/appointments/{id}/reschedule` succeeds, toast appears, and the Week/Day views refresh.

2. **Flow B: Reassign Doctor or Therapist (`Patient Record`)**
   - Open a patient record that has an active episode and at least one upcoming `booked` appointment with the current clinician.
   - Click `More` -> `Reassign doctor or therapist`.
   - Confirm the dialog opens with `Role to reassign`, `New clinician`, `Upcoming booked appointments` (`Keep with ...` / `Move to ...`), and `Reason` (`10-500` chars).
   - Submit with a busy target slot -> confirm inline `409 REASSIGN_APPOINTMENT_CONFLICT` message appears with `"Pick a new time"`; submit with a valid free move -> confirm `POST /api/episodes/{id}/reassign` succeeds, Episodes card refreshes, and success toast appears.

3. **Flow C: Cancel Appointment (`Calendar`)**
   - Click a `booked` appointment -> click `Cancel appointment`.
   - Leave the reason blank or enter `< 10` characters and click `Confirm cancellation` -> confirm inline validation error shows and NO `POST /api/appointments/{id}/cancel` request is sent.
   - Enter a clear 10-500 character reason and click `Confirm cancellation` -> confirm `POST /api/appointments/{id}/cancel` returns `200`, the dialog & drawer close, toast shows cancellation, the slot opens up, and Today's Cancelled list shows the entry.
   - Click an `arrived` appointment -> confirm no cancel button is shown and the notice `"Checked-in appointments cannot be cancelled. Undo check-in is not available yet."` is displayed.
