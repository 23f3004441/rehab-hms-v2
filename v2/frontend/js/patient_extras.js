// Shared builder for the DB-2B patient fields (register screen, edit drawer, record summary).
import {
  BLOOD_GROUP_LABELS,
  MARITAL_STATUS_LABELS,
  PATIENT_PRIORITY_LABELS,
  labelFor,
  optionsFromLabels,
} from "./labels.js";
import { createFormField, el } from "./ui.js";

export function buildPatientExtraFields(prefix, values = {}, { disabled = false } = {}) {
  const id = (name) => `${prefix}-${name}`;
  const fEmail = createFormField({ id: id("email"), fieldName: "email", label: "Email", type: "email", rule: "email", value: values.email || "", disabled });
  const fBlood = createFormField({
    id: id("blood"), fieldName: "blood_group", label: "Blood group", type: "select", value: values.blood_group || "",
    options: optionsFromLabels(BLOOD_GROUP_LABELS, { blank: "Not recorded" }), disabled,
  });
  const fMarital = createFormField({
    id: id("marital"), fieldName: "marital_status", label: "Marital status", type: "select", value: values.marital_status || "",
    options: optionsFromLabels(MARITAL_STATUS_LABELS, { blank: "Not recorded" }), disabled,
  });
  const fPriority = createFormField({
    id: id("priority"), fieldName: "priority", label: "Priority", type: "select", value: values.priority || "normal",
    options: optionsFromLabels(PATIENT_PRIORITY_LABELS), disabled,
  });
  const fRefDoc = createFormField({ id: id("refdoc"), fieldName: "referring_doctor", label: "Referring doctor", rule: "short_text", value: values.referring_doctor || "", disabled });
  const fRefCentre = createFormField({ id: id("refcentre"), fieldName: "referral_centre", label: "Referral centre", rule: "short_text", value: values.referral_centre || "", disabled });
  const fKnown = createFormField({
    id: id("known"), fieldName: "known_conditions", label: "Known conditions", type: "textarea", rule: "long_text",
    value: values.known_conditions || "", disabled, help: "For example diabetes or high blood pressure. Optional.",
  });
  const node = el("div", { class: "stack-gap" }, [
    el("div", { class: "form-grid" }, [fEmail, fBlood]),
    el("div", { class: "form-grid" }, [fMarital, fPriority]),
    el("div", { class: "form-grid" }, [fRefDoc, fRefCentre]),
    fKnown,
  ]);
  const read = () => ({
    email: fEmail.querySelector(`#${id("email")}`).value.trim() || null,
    blood_group: fBlood.querySelector(`#${id("blood")}`).value || null,
    marital_status: fMarital.querySelector(`#${id("marital")}`).value || null,
    priority: fPriority.querySelector(`#${id("priority")}`).value || "normal",
    referring_doctor: fRefDoc.querySelector(`#${id("refdoc")}`).value.trim() || null,
    referral_centre: fRefCentre.querySelector(`#${id("refcentre")}`).value.trim() || null,
    known_conditions: fKnown.querySelector(`#${id("known")}`).value.trim() || null,
  });
  return { node, read };
}

export function patientExtraSummaryItems(patient) {
  const dash = (v) => v || "-";
  return [
    el("li", { text: `Email: ${dash(patient.email)}` }),
    el("li", { text: `Blood group: ${patient.blood_group ? labelFor(BLOOD_GROUP_LABELS, patient.blood_group) : "-"}` }),
    el("li", { text: `Marital status: ${patient.marital_status ? labelFor(MARITAL_STATUS_LABELS, patient.marital_status) : "-"}` }),
    el("li", { text: `Priority: ${labelFor(PATIENT_PRIORITY_LABELS, patient.priority)}` }),
    el("li", { text: `Referring doctor: ${dash(patient.referring_doctor)}` }),
    el("li", { text: `Referral centre: ${dash(patient.referral_centre)}` }),
    el("li", { text: `Known conditions: ${dash(patient.known_conditions)}` }),
  ];
}
