# HosPAI Rehab v2 Episode Rules at Check-In

Episodes (`episode` rows, coded `EP-000001`, `EP-000002`, ...) group a patient's assessments, goals, care plans, sessions, and discharge summary for a clinical presentation. Reception never chooses episode mechanics manually on first visit; episode creation, continuation, and reopening run inside the single `POST /api/appointments/{id}/check-in` transaction in branch local time (`Branch.timezone`, default `Asia/Kolkata`).

## 1. Check-In Preconditions

- Only `booked` or today's `no_show` appointments can check in (`arrived`, `in_progress`, `completed`, `cancelled` return `409 INVALID_STATUS`).
- Check-in is allowed **only on the appointment's scheduled branch local date** (`409 WRONG_CHECKIN_DATE` otherwise).
- For `follow_up` appointments, check-in links `appointment.episode_id = followup.episode_id` and moves the appointment to `arrived` **without reopening a closed episode** and without prompting for `episode_choice`.

## 2. The Three Clinical Situations (`assessment` and `reconsultation`)

| Situation | Server Behaviour Without `episode_choice` | Allowed Choices & `suggested` Flag | Example |
|---|---|---|---|
| **1. First-ever visit** (no prior `episode` rows for patient) | Automatically creates `episode_no = 1` (`EP-000001`), sets `status = 'open'`, `opened_at = now`, writes `episode_event` (`event = 'opened'`), links `appointment.episode_id`, and ensures active `assessing_doctor` and `owner_doctor` (`match_staff_id=False`) `episode_clinician` rows. | No prompt needed (`200 OK`). | Patient `PT-000001` arrives for first shoulder pain assessment with Dr. Meera -> `EP-000001` opens immediately with Dr. Meera as `assessing_doctor` and `owner_doctor`. |
| **2. Returning patient with an currently open episode** | Returns `409 EPISODE_CHOICE_REQUIRED` with selectable options and `suggested = "continue_open"`. | `continue_open` (suggested), `new` (or `reopen` if another closed episode is also within window). Re-submitting with `continue_open` attaches the appointment to the open episode and avoids duplicate active `assessing_doctor` rows. | Patient `PT-000001` still has `EP-000001` (`open`) and books a reconsultation -> Reception confirms `"Continue current problem (EP-000001)"`. |
| **3. Returning patient whose episodes are all closed** | Checks `latest_closed.closed_at` in branch local date against `episode_window_days` (`0` = never offer reopen). Returns `409 EPISODE_CHOICE_REQUIRED`. | Within window (`(today - close_date).days <= episode_window_days` and `window > 0`): offers `reopen` (**suggested**) and `new`. Outside window or `window == 0`: offers `new` (**suggested**) only and rejects `reopen` with `409 REOPEN_WINDOW_EXPIRED`. | `EP-000001` closed 10 days ago with `episode_window_days = 30` -> `"Reopen previous problem (EP-000001)"` is suggested; reopening clears `closed_at` and `close_reason` and writes `episode_event` (`event = 'reopened'`, `reason = 'returned within window'`). If closed 31 days ago (or `episode_window_days = 0`), `"Start a new problem (Episode 2)"` is suggested and opens `EP-000002`. |

## 3. Atomicity & Clinician Attribution

- Every step of check-in (`Episode`, `EpisodeEvent`, `EpisodeClinician`, `Appointment` update, and `AuditLog`) commits in **one database transaction**. Any failure rolls back all changes cleanly and leaves zero audit rows.
- `_ensure_active_assessing_doctor` checks for an existing active (`to_at IS NULL`) `assessing_doctor` row for `(episode_id, appointment.staff_id)` before inserting, preventing duplicate active assignments on repeat visits within the same episode.
- `POST /api/episodes/{episode_id}/reassign` closes the active `EpisodeClinician` row (`to_at = now`) for the specified role (`assessing_doctor`, `owner_doctor`, or `treating_therapist`), opens a new active row for `new_staff_id`, and moves future `booked` appointments when `move_future_appointments = true` (listing any conflicted slots in `unmoved_appointments` rather than failing the handover).
