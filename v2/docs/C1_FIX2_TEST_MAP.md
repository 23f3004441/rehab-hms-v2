# Phase C-1 Fix 2 Test Map

Every requirement from Phase C-1 Fix 2 is mapped below to automated pytest functions (zero `MISSING` rows) plus the documented manual browser checklist for layout/visual screen items.

## Automated Pytest Requirements Map

| Requirement | Proof Test Function(s) |
|---|---|
| Cancel booked appointment works with valid reason (10..500 chars) and frees slot immediately | `test_c1_fix2_cancel_reason_frees_slot_and_refuses_invalid_checkin` |
| Cancel with invalid/short reason (<10 chars) returns 422 `VALIDATION_ERROR` and saves no audit row | `test_c1_fix2_cancel_reason_frees_slot_and_refuses_invalid_checkin` |
| Cancel and mark no-show refused (`409`) for `arrived` and `completed` appointments | `test_c1_fix2_cancel_reason_frees_slot_and_refuses_invalid_checkin` |
| Check-in refused (`409`) for `cancelled`, `no_show`, `completed`, and wrong date | `test_c1_fix2_cancel_reason_frees_slot_and_refuses_invalid_checkin`, `test_c1_lifecycle_reschedule_cancel_noshow_and_late_checkin` |
| Cancel writes canonical `audit_log` row | `test_c1_fix2_cancel_reason_frees_slot_and_refuses_invalid_checkin` |
| Reschedule offers own current slot and nearby overlapping slots to same doctor via `exclude_appointment_id` | `test_c1_fix2_reschedule_excludes_own_slot_and_doctor_isolation` |
| `exclude_appointment_id` supported in `GET /api/calendar/availability` and `GET /api/calendar/next-available` | `test_c1_fix2_reschedule_excludes_own_slot_and_doctor_isolation` |
| Regression: Doctor A booked at 15:00 never hides Doctor B's free 15:00 slot | `test_c1_fix2_reschedule_excludes_own_slot_and_doctor_isolation` |
| Reschedule updates atomically and real slot conflict still returns `409 SLOT_TAKEN` | `test_c1_fix2_reschedule_excludes_own_slot_and_doctor_isolation` |
| Break validation (422 per field: both or neither, inside shift, `start < break_start < break_end < end`) + DB CHECK constraint | `test_c1_fix2_lunch_break_validation_availability_and_copy` |
| Break subtracts from free availability and blocks overlapping appointment starts | `test_c1_fix2_lunch_break_validation_availability_and_copy` |
| Copy shifts (`POST /api/hr/working-hours/copy`) carries `break_start` and `break_end` | `test_c1_fix2_lunch_break_validation_availability_and_copy` |
| Weekday chips apply break across every saved weekday row & `GET /api/calendar/week` carries breaks | `test_c1_fix2_lunch_break_validation_availability_and_copy` |
| Migration `0012` upgrade, downgrade to `0011`, upgrade to head, and `alembic check` zero drift | `test_alembic_check_zero_drift`, `test_alembic_upgrade_downgrade_upgrade_cycle` |
| Episode reassign lists upcoming booked appointments (`KEEP`/`MOVE`), moves free slots, keeps `keep` slots, leaves `arrived` untouched | `test_c1_fix2_reassign_with_appointments_atomic_keep_move_and_conflict` |
| Episode reassign moving to a busy slot fails (`409 REASSIGN_APPOINTMENT_CONFLICT`) with per-appointment message and atomic rollback (0 changes, 0 audit rows) | `test_c1_fix2_reassign_with_appointments_atomic_keep_move_and_conflict` |
| Reassign moves write `appointment.reassign_move` audit rows carrying reassign reason | `test_c1_fix2_reassign_with_appointments_atomic_keep_move_and_conflict` |
| Day view data (`GET /api/calendar/day`) returns doctors with shifts on that day only, breaks, and `Busy` privacy outside scope | `test_c1_fix2_day_view_privacy_and_next_available_empty` |
| `next-available` returns `null` when no slot is free in the next 90 days | `test_c1_fix2_day_view_privacy_and_next_available_empty` |
| Frontend static hygiene (`no innerHTML`, `no regex`, `shared ui inputs`, `no em dash`) and Fix 2 UI markers | `test_c1_fix2_frontend_screens_hygiene_and_markers`, `test_c1_static_frontend_and_no_em_dash`, `test_v1_static_frontend_security` |

**New tests added in `v2/backend/tests/test_c1_fix2.py`: `6`** (all passing; `0 MISSING` rows).

## Manual UI & Screen Verification Checklist

1. **Appointment Cancel & No-show UX (`calendar.js`)**:
   - Open a `booked` appointment -> verify visible `"Cancel appointment"` and `"Mark no-show"` buttons in the details drawer -> click `"Cancel appointment"` -> verify modal prompts for 10-500 char reason with `"Keep appointment"` cancel button -> submit -> verify Week/Day grid, Today queue refresh, toast appears, and slot `+` reappears.
   - Open an `arrived` appointment -> verify `"Cancel appointment"` is absent and note `"Checked-in appointments cannot be cancelled. Undo check-in is not available yet."` is shown.
2. **Proportional Blocks & Side-by-Side Overlap (`calendar.js`, `app.css`)**:
   - Book a 45-min `assessment` and a 20-min `follow_up` on the Week view -> verify proportional visual block heights matching duration.
   - Book overlapping slots for Dr. A and Dr. B at 10:00 on the same weekday -> verify Dr. A and Dr. B blocks sit side by side in the day column with distinct doctor colours matching the legend above the grid.
3. **Day View (`calendar.js`)**:
   - Switch to the `Day` tab -> verify columns show only doctors scheduled on that day, lunch break bands are shaded `"Break"`, holidays/leave shade columns clearly, non-scope patients display `"Busy"`, and clicking a free `+` slot opens the Book drawer pre-filled with that doctor, date, and start time.
4. **No Silent Failures & Next Available (`calendar_booking.js`, `patient_record.js`, `admin_time_pay.js`, `admin_setup.js`)**:
   - Click `"Next available"` for a doctor with zero shifts -> verify searching status and `"No free slot for <doctor> in the next 90 days. Check working hours, leave and holidays."`.
   - Trigger a reassign move conflict -> verify inline per-appointment conflict reason appears cleanly with `"Pick a new time"` opening the reschedule modal.
   - Enter mismatched or invalid lunch break times in Admin Time & Pay -> verify inline field error appears cleanly under `Lunch break from` / `Lunch break to`.
