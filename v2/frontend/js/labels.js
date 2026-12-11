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

export const EXPENSE_STATUS_LABELS = {
  draft: "Draft",
  approved: "Approved",
  partly_paid: "Partly paid",
  paid: "Paid",
  cancelled: "Cancelled",
};

export const PAYABLE_BUCKET_LABELS = {
  not_due: "Not due",
  "0-30": "0 to 30 days past due",
  "31-60": "31 to 60 days past due",
  "61-90": "61 to 90 days past due",
  "90+": "Over 90 days past due",
};

export const EXPENSE_KIND_LABELS = {
  salary: "Salary",
  consultant: "Consultant fees",
  rent: "Rent",
  utilities: "Utilities",
  equipment: "Equipment",
  consumables: "Consumables",
  administrative: "Administrative",
  software: "Software",
  marketing: "Marketing",
  reimbursement: "Reimbursement",
  other: "Other",
};

export const DAY_CLOSE_STATUS_LABELS = {
  closed: "Closed",
  reopened: "Reopened",
};

export const DASHBOARD_RANGE_LABELS = {
  today: "Today",
  week: "This week",
  month: "This month",
  last_month: "Last month",
  custom: "Custom dates",
};

export const BLOOD_GROUP_LABELS = {
  "A+": "A+", "A-": "A-", "B+": "B+", "B-": "B-", "AB+": "AB+", "AB-": "AB-", "O+": "O+", "O-": "O-", unknown: "Unknown",
};

export const MARITAL_STATUS_LABELS = {
  single: "Single",
  married: "Married",
  divorced: "Divorced",
  widowed: "Widowed",
  separated: "Separated",
};

export const PATIENT_PRIORITY_LABELS = {
  normal: "Normal",
  high: "High",
  urgent: "Urgent",
};

export const EQUIPMENT_STATUS_LABELS = {
  in_service: "In service",
  under_maintenance: "Under maintenance",
  out_of_service: "Out of service",
  retired: "Retired",
};

export const EQUIPMENT_DUE_STATE_LABELS = {
  overdue: "Overdue",
  due_soon: "Due soon",
};

export const SAMPLE_TYPE_LABELS = {
  blood: "Blood",
  serum: "Serum",
  urine: "Urine",
  stool: "Stool",
  swab: "Swab",
  sputum: "Sputum",
  fluid: "Body fluid",
  tissue: "Tissue",
  other: "Other",
};

export const EMPLOYMENT_TYPE_LABELS = {
  full_time: "Full time",
  part_time: "Part time",
  contract: "Contract",
  consultant: "Consultant",
  visiting: "Visiting",
  intern: "Intern",
};

export const WEEKDAY_LABELS = {
  mon: "Monday",
  tue: "Tuesday",
  wed: "Wednesday",
  thu: "Thursday",
  fri: "Friday",
  sat: "Saturday",
  sun: "Sunday",
};

export const PAY_COMPONENT_KIND_LABELS = {
  allowance: "Allowance",
  deduction: "Deduction",
};

export const OBSERVATION_STATUS_LABELS = {
  recorded: "Recorded",
  not_recorded: "Not recorded",
  not_applicable: "Not applicable",
  unable_to_assess: "Unable to assess",
  declined: "Declined",
};

export function optionsFromLabels(map, { blank = null } = {}) {
  const opts = Object.entries(map).map(([value, label]) => ({ value, label }));
  return blank === null ? opts : [{ value: "", label: blank }].concat(opts);
}
