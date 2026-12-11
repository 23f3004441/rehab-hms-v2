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

export const INVOICE_STATUS_LABELS = {
  draft: "Draft",
  issued: "Issued",
  void: "Void",
};

export const PAYMENT_STATUS_LABELS = {
  draft: "Draft",
  unpaid: "Unpaid",
  partially_paid: "Partially paid",
  paid: "Paid",
  overdue: "Overdue",
  cancelled: "Cancelled",
  reversed: "Reversed",
  valid: "Received",
};

export const SERVICE_KIND_LABELS = {
  registration: "Registration fee",
  consultation: "Consultation",
  follow_up: "Follow-up consultation",
  session: "Therapy session",
  home_visit_travel: "Home visit travel",
  bed_day: "Bed day",
  other: "Other",
};

export const SERVICE_PRICING_LABELS = {
  one_time: "One time",
  per_visit: "Per visit",
  per_session: "Per session",
  per_km: "Per km",
  flat: "Flat",
};

export const BILL_SOURCE_LABELS = {
  registration: "Registration",
  consultation: "Consultation",
  session: "Session",
};

export const RATE_SCOPE_LABELS = {
  therapist: "Therapist rate",
  department: "Department rate",
  branch: "Branch rate",
  default: "Standard price",
  corporate: "Contracted rate",
};

export const CREDIT_NOTE_KIND_LABELS = {
  adjustment: "Adjustment",
  cancelled_service: "Cancelled service",
  correction: "Correction",
};

export const REGISTRATION_FEE_LABELS = {
  not_charged: "Not charged",
  due: "Due",
  paid: "Paid",
  waived: "Waived",
};

export function labelFor(map, key) {
  return map[key] || String(key || "");
}

export const PAYMENT_KIND_LABELS = {
  payment: "Payment",
  advance_deposit: "Advance",
};

export const REFUND_STATUS_LABELS = {
  requested: "Waiting for approval",
  approved: "Approved",
  rejected: "Rejected",
  processed: "Paid out",
};

export const PACKAGE_STATUS_LABELS = {
  pending_payment: "Waiting for invoice",
  active: "Active",
  completed: "All sessions used",
  expired: "Expired",
  cancelled: "Cancelled",
  refunded: "Refunded",
};

export const PACKAGE_KIND_LABELS = {
  fixed_sessions: "Fixed sessions",
  monthly_membership: "Monthly membership",
  quarterly_membership: "Quarterly membership",
};

export const AGEING_BUCKET_LABELS = {
  "0-30": "0 to 30 days",
  "31-60": "31 to 60 days",
  "61-90": "61 to 90 days",
  "90+": "Over 90 days",
};

export const FOLLOWUP_CHANNEL_LABELS = {
  call: "Phone call",
  visit: "Visit",
  message: "Message",
  other: "Other",
};

export const FOLLOWUP_STATUS_LABELS = {
  open: "Open",
  promised: "Promised to pay",
  paid: "Paid",
  escalated: "Escalated",
  closed: "Closed",
};

export const CONSOLIDATED_STATUS_LABELS = {
  draft: "Draft",
  issued: "Issued",
  void: "Void",
};
