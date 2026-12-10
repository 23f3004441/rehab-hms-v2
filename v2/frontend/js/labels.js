/**
 * Single source of truth for episode role, appointment status, and appointment kind labels.
 */

export const EPISODE_ROLE_LABELS = {
  assessing_doctor: "Assessing doctor",
  owner_doctor: "Responsible doctor",
  treating_therapist: "Therapist",
};

export function formatEpisodeRoleLabel(roleKey) {
  return EPISODE_ROLE_LABELS[roleKey] || "Clinician";
}

export const APPOINTMENT_STATUS_LABELS = {
  booked: "Booked",
  arrived: "Arrived",
  in_progress: "In progress",
  completed: "Completed",
  no_show: "No-show",
  cancelled: "Cancelled",
};

export function formatAppointmentStatusLabel(statusKey, { lowercase = false } = {}) {
  const label = APPOINTMENT_STATUS_LABELS[statusKey] || String(statusKey || "");
  return lowercase ? label.toLowerCase() : label;
}

export const APPOINTMENT_KIND_LABELS = {
  assessment: "Assessment",
  reconsultation: "Reconsultation",
  follow_up: "Follow-up",
  session: "Session",
  home_visit: "Home visit",
};

export const APPOINTMENT_KIND_PROSE_LABELS = {
  assessment: "assessment",
  reconsultation: "reconsultation",
  follow_up: "follow up",
  session: "session",
  home_visit: "home visit",
};

export function formatAppointmentKindLabel(kindKey, { prose = false } = {}) {
  if (prose) {
    return APPOINTMENT_KIND_PROSE_LABELS[kindKey] || String(kindKey || "");
  }
  return APPOINTMENT_KIND_LABELS[kindKey] || String(kindKey || "");
}
