/**
 * Shared Billing B-2 forms: record payment, apply advance, waive, reverse, refund, registration fee card.
 * Every figure shown comes from the server. This file never adds or subtracts money.
 */
import { apiRequest } from "./api.js";
import { kpiCard, moneyCell, openApproverDialog, formatDay } from "./billing_ui.js";
import { REGISTRATION_FEE_LABELS, labelFor } from "./labels.js";
import {
  clear,
  confirmDialog,
  createFormField,
  el,
  formatApiErrorMessage,
  formatMoney,
  hasPermission,
  openModal,
  showToast,
} from "./ui.js";
import { applyFormApiErrors, clearFormErrors, validateForm } from "./validate.js";

let optionsCache = null;

export async function loadBillingOptions(force = false) {
  if (!optionsCache || force) optionsCache = await apiRequest("/api/billing/options");
  return optionsCache;
}

export function rupeesText(paise) {
  const whole = Math.floor(paise / 100);
  const rem = paise % 100;
  return `${whole}.${String(rem).padStart(2, "0")}`;
}

export function modeOptions(options, blank) {
  const opts = blank ? [{ value: "", label: blank }] : [];
  for (const m of options.payment_methods || []) opts.push({ value: m.value, label: m.label });
  return opts;
}

/**
 * Run a request that may need an approver. When the server asks for one (409 with the given code) an approver
 * dialog opens, and the request is repeated with the approver's own username and password.
 */
export async function withApprover(send, { codes, title, message }) {
  try {
    return await send(null);
  } catch (err) {
    if (!codes.includes(err.code)) throw err;
    const approver = await openApproverDialog({ title, message });
    if (!approver) return null;
    return send(approver);
  }
}

// ---------------------------------------------------------------- record payment

export async function openRecordPaymentModal(ctx, { patient, invoiceId = null, onDone }) {
  const options = await loadBillingOptions();
  const account = await apiRequest(`/api/billing/patients/${patient.id}/account-detail`);
  const open = account.invoices.filter((i) => i.status === "issued" && i.balance_paise > 0);
  const errorBox = el("div", { class: "error-box hidden" });
  const allocInputs = new Map();

  const kindField = createFormField({
    id: "pay-kind",
    fieldName: "kind",
    label: "Type",
    type: "select",
    required: true,
    value: invoiceId || open.length > 0 ? "payment" : "advance_deposit",
    options: [
      { value: "payment", label: "Payment against invoices" },
      { value: "advance_deposit", label: "Advance (held for later)" },
    ],
  });
  const allocHost = el("div", { class: "stack-gap" });

  function drawAlloc() {
    clear(allocHost);
    allocInputs.clear();
    const isAdvance = kindField.querySelector("select").value === "advance_deposit";
    if (isAdvance) {
      allocHost.appendChild(el("p", { class: "muted-text", text: "The advance is held on the patient account. Apply it to an invoice later." }));
      return;
    }
    if (open.length === 0) {
      allocHost.appendChild(el("p", { class: "notice-box", text: "This patient has no invoice waiting for payment. Record an advance instead." }));
      return;
    }
    allocHost.appendChild(el("div", { class: "section-heading", text: "Apply to invoices" }));
    for (const inv of open) {
      const field = createFormField({
        id: `alloc-${inv.id}`,
        fieldName: "allocation",
        label: `${inv.code}: balance ${formatMoney(inv.balance_paise)}`,
        value: invoiceId === inv.id ? "" : "",
        placeholder: "Amount for this invoice",
        rule: "money",
      });
      allocInputs.set(inv.id, field.querySelector("input"));
      allocHost.appendChild(field);
    }
  }
  kindField.querySelector("select").addEventListener("change", drawAlloc);

  const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
    errorBox,
    kindField,
    createFormField({ id: "pay-amount", fieldName: "amount_rupees", label: "Amount received (Rs.)", required: true, rule: "money_nonzero" }),
    createFormField({ id: "pay-mode", fieldName: "method_value", label: "Payment mode", type: "select", required: true, options: modeOptions(options, "Choose a mode") }),
    createFormField({ id: "pay-ref", fieldName: "reference", label: "Reference (transaction, cheque or card slip)", rule: "short_text", help: "Needed for every mode except cash." }),
    createFormField({ id: "pay-date", fieldName: "business_date", label: "Payment date", type: "date", help: "Leave empty for today." }),
    allocHost,
    el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: "Record payment" })]),
  ]);
  drawAlloc();
  const modal = openModal({ title: `Record payment: ${patient.full_name}`, body: form });

  // A payment against one invoice: copy the amount into that invoice's box so the user types it once.
  form.querySelector("#pay-amount").addEventListener("input", (ev) => {
    if (allocInputs.size === 1 || (invoiceId && allocInputs.has(invoiceId))) {
      const target = invoiceId && allocInputs.has(invoiceId) ? allocInputs.get(invoiceId) : Array.from(allocInputs.values())[0];
      target.value = ev.target.value;
    }
  });

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    clearFormErrors(form, errorBox);
    if (!validateForm(form, errorBox)) return;
    const val = (id) => form.querySelector(id).value.trim();
    const kind = val("#pay-kind");
    const body = {
      patient_id: patient.id,
      kind,
      amount_rupees: val("#pay-amount"),
      method_value: val("#pay-mode"),
      reference: val("#pay-ref") || null,
      business_date: val("#pay-date") || null,
      allocations: [],
    };
    if (kind === "payment") {
      for (const [id, input] of allocInputs) {
        if (input.value.trim()) body.allocations.push({ invoice_id: id, amount_rupees: input.value.trim() });
      }
    }
    try {
      const pay = await apiRequest("/api/payments", { method: "POST", body });
      modal.close();
      showToast(`Payment recorded. Receipt ${pay.receipt_number}.`);
      if (onDone) await onDone(pay);
    } catch (err) {
      applyFormApiErrors(form, err, errorBox);
    }
  });
}

// ---------------------------------------------------------------- apply advance

export async function openApplyAdvanceModal(ctx, { invoice, onDone }) {
  const account = await apiRequest(`/api/billing/patients/${invoice.patient.id}/account-detail`);
  const advances = account.payments.filter((p) => p.kind === "advance_deposit" && p.status === "valid" && p.unallocated_paise > 0);
  if (advances.length === 0) {
    showToast("This patient has no advance left to apply.", "error");
    return;
  }
  const errorBox = el("div", { class: "error-box hidden" });
  const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
    errorBox,
    createFormField({
      id: "adv-pay",
      fieldName: "payment_id",
      label: "Advance",
      type: "select",
      required: true,
      options: advances.map((a) => ({ value: String(a.id), label: `${a.receipt_number}: ${formatMoney(a.unallocated_paise)} left` })),
    }),
    createFormField({ id: "adv-amount", fieldName: "amount_rupees", label: "Amount to apply (Rs.)", required: true, rule: "money_nonzero" }),
    el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: "Apply advance" })]),
  ]);
  const modal = openModal({ title: `Apply advance to ${invoice.code}`, body: form });
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    clearFormErrors(form, errorBox);
    if (!validateForm(form, errorBox)) return;
    try {
      await apiRequest(`/api/invoices/${invoice.id}/apply-advance`, {
        method: "POST",
        body: { payment_id: Number(form.querySelector("#adv-pay").value), amount_rupees: form.querySelector("#adv-amount").value.trim() },
      });
      modal.close();
      showToast("Advance applied.");
      if (onDone) await onDone();
    } catch (err) {
      applyFormApiErrors(form, err, errorBox);
    }
  });
}

// ---------------------------------------------------------------- waive

export async function openWaiveModal(ctx, { invoice, onDone }) {
  const options = await loadBillingOptions();
  const errorBox = el("div", { class: "error-box hidden" });
  const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
    errorBox,
    el("p", { class: "muted-text", text: "A waiver is recorded on the invoice. It is not a discount and the amount is never deleted." }),
    createFormField({ id: "wv-amount", fieldName: "amount_rupees", label: "Amount to waive (Rs.)", required: true, rule: "money_nonzero" }),
    createFormField({
      id: "wv-reason",
      fieldName: "reason_value",
      label: "Reason",
      type: "select",
      required: true,
      options: [{ value: "", label: "Choose a reason" }].concat(options.discount_reasons.map((r) => ({ value: r.value, label: r.label }))),
    }),
    createFormField({ id: "wv-note", fieldName: "note", label: "Note (optional)", type: "textarea", rule: "long_text" }),
    el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: "Waive amount" })]),
  ]);
  const modal = openModal({ title: `Waive on ${invoice.code}`, body: form });
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    clearFormErrors(form, errorBox);
    if (!validateForm(form, errorBox)) return;
    const val = (id) => form.querySelector(id).value.trim();
    const base = { amount_rupees: val("#wv-amount"), reason_value: val("#wv-reason"), note: val("#wv-note") || null };
    try {
      const done = await withApprover(
        (approver) => apiRequest(`/api/invoices/${invoice.id}/waivers`, { method: "POST", body: approver ? { ...base, approver } : base }),
        { codes: ["WAIVER_APPROVAL_REQUIRED"], title: "Waiver approval", message: "A waiver needs an approver. Enter their username and password." }
      );
      if (!done) return;
      modal.close();
      showToast("Waiver recorded.");
      if (onDone) await onDone();
    } catch (err) {
      applyFormApiErrors(form, err, errorBox);
    }
  });
}

// ---------------------------------------------------------------- reverse

export async function reversePaymentFlow(ctx, { payment, onDone }) {
  const res = await confirmDialog({
    title: `Reverse receipt ${payment.receipt_number}`,
    message: "The payment stays on record as reversed and its invoices become payable again. Enter the reason.",
    confirmLabel: "Reverse payment",
    danger: true,
    requireReason: true,
    reasonRule: "reason_500",
  });
  if (!res.confirmed) return;
  try {
    const done = await withApprover(
      (approver) =>
        apiRequest(`/api/payments/${payment.id}/reverse`, { method: "POST", body: approver ? { reason: res.reason, approver } : { reason: res.reason } }),
      { codes: ["PAYMENT_REVERSAL_APPROVAL_REQUIRED"], title: "Approval to reverse", message: "Reversing a payment needs an approver. Enter their username and password." }
    );
    if (!done) return;
    showToast("Payment reversed.");
    if (onDone) await onDone();
  } catch (err) {
    showToast(formatApiErrorMessage(err, "Could not reverse the payment."), "error");
  }
}

// ---------------------------------------------------------------- refund request

export async function openRefundRequestModal(ctx, { patient, onDone }) {
  const options = await loadBillingOptions();
  const refundable = await apiRequest(`/api/billing/patients/${patient.id}/refund-options`);
  const sources = [];
  for (const p of refundable.payments) {
    sources.push({ value: `payment:${p.id}`, label: `${p.kind === "advance_deposit" ? "Advance" : "Payment"} ${p.code}: up to ${formatMoney(p.refundable_paise)}` });
  }
  for (const n of refundable.credit_notes) {
    sources.push({ value: `credit_note:${n.id}`, label: `Credit note ${n.code}: up to ${formatMoney(n.refundable_paise)}` });
  }
  if (sources.length === 0) {
    showToast("There is nothing refundable for this patient.", "error");
    return;
  }
  const errorBox = el("div", { class: "error-box hidden" });
  const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
    errorBox,
    createFormField({ id: "rf-source", fieldName: "source", label: "Refund from", type: "select", required: true, options: sources }),
    createFormField({ id: "rf-amount", fieldName: "amount_rupees", label: "Refund amount (Rs.)", required: true, rule: "money_nonzero" }),
    createFormField({ id: "rf-mode", fieldName: "method_value", label: "Refund mode", type: "select", required: true, options: modeOptions(options, "Choose a mode") }),
    createFormField({ id: "rf-reason", fieldName: "reason", label: "Reason", type: "textarea", required: true, rule: "reason_500" }),
    el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: "Request refund" })]),
  ]);
  const modal = openModal({ title: `Refund for ${patient.full_name}`, body: form });
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    clearFormErrors(form, errorBox);
    if (!validateForm(form, errorBox)) return;
    const val = (id) => form.querySelector(id).value.trim();
    const [kind, id] = val("#rf-source").split(":");
    const body = {
      amount_rupees: val("#rf-amount"),
      method_value: val("#rf-mode"),
      reason: val("#rf-reason"),
      payment_id: kind === "payment" ? Number(id) : null,
      credit_note_id: kind === "credit_note" ? Number(id) : null,
    };
    try {
      await apiRequest("/api/refunds", { method: "POST", body });
      modal.close();
      showToast("Refund requested.");
      if (onDone) await onDone();
    } catch (err) {
      applyFormApiErrors(form, err, errorBox);
    }
  });
}

// ---------------------------------------------------------------- registration fee card

/** Fields shared by the registration fee card and the post-registration prompt. */
export function feeCollectFields(options) {
  return [
    createFormField({ id: "fee-mode", fieldName: "method_value", label: "Payment mode", type: "select", required: true, options: modeOptions(options, "Choose a mode") }),
    createFormField({ id: "fee-ref", fieldName: "reference", label: "Reference", rule: "short_text", help: "Needed for every mode except cash." }),
  ];
}

export function feeWaiveFields(options) {
  return [
    createFormField({
      id: "fee-reason",
      fieldName: "reason_value",
      label: "Reason",
      type: "select",
      required: true,
      options: [{ value: "", label: "Choose a reason" }].concat(options.discount_reasons.map((r) => ({ value: r.value, label: r.label }))),
    }),
    createFormField({ id: "fee-note", fieldName: "note", label: "Note (optional)", type: "textarea", rule: "long_text" }),
  ];
}

export function feeCollectBody(form) {
  return { action: "collect", payment: { method_value: form.querySelector("#fee-mode").value, reference: form.querySelector("#fee-ref").value.trim() || null } };
}

export function feeWaiveBody(form) {
  return { action: "waive", waiver: { reason_value: form.querySelector("#fee-reason").value, note: form.querySelector("#fee-note").value.trim() || null } };
}

/** Send one registration fee action, asking for an approver when a waiver needs one. Returns null if cancelled. */
export function sendRegistrationFee(patientId, body) {
  return withApprover(
    (approver) => {
      const payload = approver && body.waiver ? { ...body, waiver: { ...body.waiver, approver } } : body;
      return apiRequest(`/api/billing/patients/${patientId}/registration-fee`, { method: "POST", body: payload });
    },
    { codes: ["WAIVER_APPROVAL_REQUIRED"], title: "Waiver approval", message: "Waiving the fee needs an approver. Enter their username and password." }
  );
}


/**
 * Registration fee card: status comes from billing_interface through the account endpoint.
 * Reception can collect or bill to account. Waiving always needs an approver.
 */
export async function buildRegistrationFeeCard(ctx, { patient, onChange }) {
  const card = el("div", { class: "card stack-gap" });
  const canCollect = hasPermission(ctx, "billing.collect", "edit");
  const account = await apiRequest(`/api/billing/patients/${patient.id}/account`);
  const st = account.registration_fee_status;
  card.appendChild(
    el("div", { class: "toolbar" }, [
      el("h2", { class: "section-heading", text: "Registration fee" }),
      el("span", { class: `badge ${st === "due" ? "badge-notice" : st === "not_charged" ? "badge-soft" : "badge-active"}`, text: labelFor(REGISTRATION_FEE_LABELS, st) }),
    ])
  );
  if (!canCollect || st === "paid" || st === "waived") return card;

  async function act(body, doneMessage) {
    try {
      const done = await sendRegistrationFee(patient.id, body);
      if (!done) return;
      showToast(doneMessage);
      if (onChange) await onChange();
    } catch (err) {
      showToast(formatApiErrorMessage(err, "Could not update the registration fee."), "error");
    }
  }

  async function collect() {
    const options = await loadBillingOptions();
    const errorBox = el("div", { class: "error-box hidden" });
    const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
      errorBox,
      ...feeCollectFields(options),
      el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: "Collect fee" })]),
    ]);
    const modal = openModal({ title: "Collect registration fee", body: form });
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      clearFormErrors(form, errorBox);
      if (!validateForm(form, errorBox)) return;
      try {
        const res = await apiRequest(`/api/billing/patients/${patient.id}/registration-fee`, {
          method: "POST",
          body: feeCollectBody(form),
        });
        modal.close();
        showToast(`Registration fee collected. Receipt ${res.receipt_number}.`);
        if (onChange) await onChange();
      } catch (err) {
        applyFormApiErrors(form, err, errorBox);
      }
    });
  }

  async function waive() {
    const options = await loadBillingOptions();
    const errorBox = el("div", { class: "error-box hidden" });
    const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
      errorBox,
      ...feeWaiveFields(options),
      el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: "Waive fee" })]),
    ]);
    const modal = openModal({ title: "Waive registration fee", body: form });
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      clearFormErrors(form, errorBox);
      if (!validateForm(form, errorBox)) return;
      modal.close();
      await act(
        feeWaiveBody(form),
        "Registration fee waived."
      );
    });
  }

  const actions = [el("button", { type: "button", class: "btn btn-primary", text: "Collect now", onClick: collect })];
  if (st === "not_charged") {
    actions.push(el("button", { type: "button", class: "btn", text: "Bill to account", onClick: () => act({ action: "bill" }, "Registration fee added to a draft invoice.") }));
  }
  actions.push(el("button", { type: "button", class: "btn", text: "Waive", onClick: waive }));
  card.appendChild(el("div", { class: "inline-gap" }, actions));
  return card;
}

export function accountKpis(account) {
  return el("div", { class: "kpi-row" }, [
    kpiCard({ label: "Billed", value: formatMoney(account.billed_paise), chip: "Bi" }),
    kpiCard({ label: "Paid", value: formatMoney(account.paid_paise), chip: "Pd", tone: "kpi-chip-teal" }),
    kpiCard({ label: "Dues", value: formatMoney(account.dues_paise), chip: "Du", tone: "kpi-chip-warn" }),
    kpiCard({ label: "Advance held", value: formatMoney(account.advance_held_paise), chip: "Ad", tone: "kpi-chip-teal" }),
    kpiCard({ label: "Refunded", value: formatMoney(account.refunded_paise), chip: "Rf" }),
    kpiCard({ label: "Waived", value: formatMoney(account.waived_paise), chip: "Wv" }),
  ]);
}

export { moneyCell, formatDay };
