/**
 * Shared Billing UI builders: money cells, status badges, KPI cards, totals box, approver dialog.
 * Totals shown here always come from the server; this file never adds money.
 */
import { PAYMENT_STATUS_LABELS, INVOICE_STATUS_LABELS, labelFor } from "./labels.js";
import { createFormField, el, formatMoney, openModal } from "./ui.js";
import { clearFormErrors, validateForm } from "./validate.js";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function formatDay(iso) {
  if (!iso) return "-";
  const parts = String(iso).slice(0, 10).split("-");
  if (parts.length !== 3) return String(iso);
  const month = MONTHS[Number(parts[1]) - 1] || parts[1];
  return `${parts[2]} ${month} ${parts[0]}`;
}

export function moneyCell(paise) {
  return el("span", { class: "money-cell", text: formatMoney(paise) });
}

export function statusBadge(paymentStatus) {
  const tone =
    paymentStatus === "paid"
      ? "badge-active"
      : paymentStatus === "overdue" || paymentStatus === "cancelled"
        ? "badge-danger"
        : paymentStatus === "draft"
          ? "badge-soft"
          : "badge-notice";
  return el("span", { class: `badge ${tone}`, text: labelFor(PAYMENT_STATUS_LABELS, paymentStatus) });
}

export function invoiceStateBadge(status) {
  return el("span", { class: "badge badge-soft", text: labelFor(INVOICE_STATUS_LABELS, status) });
}

export function kpiCard({ label, value, chip, tone = "" }) {
  return el("div", { class: "kpi-card" }, [
    el("div", { class: `kpi-chip ${tone}`, text: chip }),
    el("div", {}, [el("div", { class: "kpi-value", text: value }), el("div", { class: "kpi-label", text: label })]),
  ]);
}

export function totalsBox(totals, { withSettlement = false } = {}) {
  const row = (label, paise, strong = false) =>
    el("div", { class: `totals-row ${strong ? "strong" : ""}` }, [
      el("span", { text: label }),
      el("span", { class: "money-cell", text: formatMoney(paise) }),
    ]);
  const rows = [row("Gross amount", totals.subtotal_paise)];
  if (totals.discount_paise > 0) rows.push(row("Discount", -totals.discount_paise));
  rows.push(row("Tax", totals.tax_paise));
  rows.push(row("Invoice total", totals.total_paise, true));
  if (withSettlement) {
    if (totals.credit_paise > 0) rows.push(row("Credit notes", -totals.credit_paise));
    if (totals.waived_paise > 0) rows.push(row("Waived", -totals.waived_paise));
    rows.push(row("Paid", totals.paid_paise));
    rows.push(row("Balance due", totals.balance_paise, true));
  }
  return el("div", { class: "totals-box" }, rows);
}

/**
 * Ask an approver to confirm with their own username and password.
 * Resolves with {username, password} or null when cancelled.
 */
export function openApproverDialog({ title, message }) {
  return new Promise((resolve) => {
    let settled = false;
    let modal = null;
    const finish = (value) => {
      if (settled) return;
      settled = true;
      if (modal) modal.close();
      resolve(value);
    };
    const errorBox = el("div", { class: "error-box hidden" });
    const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
      el("p", { text: message }),
      errorBox,
      createFormField({ id: "approver-username", fieldName: "username", label: "Approver username", required: true, rule: "username" }),
      createFormField({ id: "approver-password", fieldName: "password", label: "Approver password", type: "password", required: true, rule: "password_login" }),
      el("div", { class: "inline-gap" }, [
        el("button", { type: "submit", class: "btn btn-primary", text: "Approve" }),
        el("button", { type: "button", class: "btn", text: "Cancel", onClick: () => finish(null) }),
      ]),
    ]);
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      clearFormErrors(form, errorBox);
      if (!validateForm(form, errorBox)) return;
      finish({
        username: form.querySelector("#approver-username").value.trim(),
        password: form.querySelector("#approver-password").value,
      });
    });
    modal = openModal({ title, body: form, onClose: () => finish(null) });
  });
}
