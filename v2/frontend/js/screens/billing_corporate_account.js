import { apiRequest } from "../api.js";
import { loadBillingOptions, reversePaymentFlow } from "../billing_forms.js";
import { openCorporateAccountForm } from "../billing_corporate.js";
import { openPatientPicker } from "../billing_payments.js";
import { formatDay, kpiCard, moneyCell, statusBadge } from "../billing_ui.js";
import { AGEING_BUCKET_LABELS, CONSOLIDATED_STATUS_LABELS, labelFor } from "../labels.js";
import {
  clear,
  createFormField,
  createTable,
  el,
  formatApiErrorMessage,
  formatMoney,
  hasPermission,
  openModal,
  renderError,
  renderLoading,
  showToast,
} from "../ui.js";
import { applyFormApiErrors, clearFormErrors, validateForm } from "../validate.js";

export const screenMeta = {
  id: "BillingCorporateAccount",
  sidebarGroup: "Billing",
  label: "Corporate account",
  route: "#/billing/corporate/:id",
  permission: null,
  isDefaultForGroup: false,
};

function todayIso() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export function render(container, ctx, params = {}) {
  const accountId = Number(params?.id);
  const canEdit = hasPermission(ctx, "billing.catalogue", "edit") || hasPermission(ctx, "admin", "edit");
  const canCollect = hasPermission(ctx, "billing.collect", "edit");
  const host = el("div", { class: "stack-gap" });
  clear(container);
  container.appendChild(host);
  if (!ctx.statementFrom) ctx.statementFrom = `${todayIso().slice(0, 4)}-01-01`;
  if (!ctx.statementTo) ctx.statementTo = todayIso();

  async function load() {
    renderLoading(host);
    try {
      const [detail, rates] = await Promise.all([apiRequest(`/api/corporate/accounts/${accountId}`), apiRequest(`/api/corporate/accounts/${accountId}/rates`)]);
      draw(detail, rates);
    } catch (err) {
      renderError(host, formatApiErrorMessage(err, "Could not load this corporate account."), load);
    }
  }

  async function openRate(account) {
    const options = await loadBillingOptions(true);
    const errorBox = el("div", { class: "error-box hidden" });
    const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
      errorBox,
      createFormField({ id: "cr-service", fieldName: "service_item_id", label: "Service", type: "select", required: true, options: options.services.map((s) => ({ value: String(s.id), label: s.name })) }),
      createFormField({ id: "cr-price", fieldName: "price_rupees", label: "Contracted rate (Rs.)", required: true, rule: "money" }),
      createFormField({ id: "cr-from", fieldName: "effective_from", label: "Starts on", type: "date", required: true, rule: "due_date" }),
      createFormField({ id: "cr-to", fieldName: "effective_to", label: "Ends on (optional)", type: "date", rule: "due_date" }),
      el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: "Add contracted rate" })]),
    ]);
    const modal = openModal({ title: `Contracted rate for ${account.name}`, body: form });
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      clearFormErrors(form, errorBox);
      if (!form.querySelector("#cr-to").value) form.querySelector("#cr-to").removeAttribute("data-field-name");
      if (!validateForm(form, errorBox)) return;
      const val = (id) => form.querySelector(id).value.trim();
      try {
        await apiRequest(`/api/corporate/accounts/${accountId}/rates`, {
          method: "POST",
          body: { service_item_id: Number(val("#cr-service")), price_rupees: val("#cr-price"), effective_from: val("#cr-from"), effective_to: val("#cr-to") || null },
        });
        modal.close();
        showToast("Contracted rate added.");
        await load();
      } catch (err) {
        applyFormApiErrors(form, err, errorBox);
      }
    });
  }

  async function openPayment(detail) {
    const options = await loadBillingOptions();
    const open = detail.invoices.filter((i) => i.status === "issued" && i.balance_paise > 0);
    if (open.length === 0) {
      showToast("This account has no invoice waiting for payment.", "error");
      return;
    }
    const errorBox = el("div", { class: "error-box hidden" });
    const inputs = new Map();
    const allocFields = open.map((inv) => {
      const f = createFormField({ id: `cp-alloc-${inv.id}`, fieldName: "allocation", label: `${inv.code} (${inv.patient_name}): balance ${formatMoney(inv.balance_paise)}`, placeholder: "Amount for this invoice", rule: "money" });
      inputs.set(inv.id, f.querySelector("input"));
      return f;
    });
    const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
      errorBox,
      createFormField({ id: "cp-amount", fieldName: "amount_rupees", label: "Amount received (Rs.)", required: true, rule: "money_nonzero" }),
      createFormField({ id: "cp-mode", fieldName: "method_value", label: "Payment mode", type: "select", required: true, options: [{ value: "", label: "Choose a mode" }].concat((options.payment_methods || []).map((m) => ({ value: m.value, label: m.label }))) }),
      createFormField({ id: "cp-ref", fieldName: "reference", label: "Reference", rule: "short_text", help: "Needed for every mode except cash." }),
      el("div", { class: "section-heading", text: "Apply to invoices" }),
      ...allocFields,
      el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: "Record payment" })]),
    ]);
    const modal = openModal({ title: `Payment from ${detail.account.name}`, body: form });
    form.querySelector("#cp-amount").addEventListener("input", (ev) => {
      if (inputs.size === 1) Array.from(inputs.values())[0].value = ev.target.value;
    });
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      clearFormErrors(form, errorBox);
      if (!validateForm(form, errorBox)) return;
      const val = (id) => form.querySelector(id).value.trim();
      const allocations = [];
      for (const [id, input] of inputs) if (input.value.trim()) allocations.push({ invoice_id: id, amount_rupees: input.value.trim() });
      try {
        const pay = await apiRequest(`/api/corporate/accounts/${accountId}/payments`, {
          method: "POST",
          body: { amount_rupees: val("#cp-amount"), method_value: val("#cp-mode"), reference: val("#cp-ref") || null, allocations },
        });
        modal.close();
        showToast(`Payment recorded. Receipt ${pay.receipt_number}.`);
        await load();
      } catch (err) {
        applyFormApiErrors(form, err, errorBox);
      }
    });
  }

  function openConsolidate() {
    const errorBox = el("div", { class: "error-box hidden" });
    const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
      errorBox,
      el("p", { class: "muted-text", text: "Combines this account's issued invoices dated in the period that are not already in a consolidated invoice." }),
      createFormField({ id: "ci-from", fieldName: "period_from", label: "From", type: "date", required: true, value: `${todayIso().slice(0, 8)}01`, rule: "due_date" }),
      createFormField({ id: "ci-to", fieldName: "period_to", label: "To", type: "date", required: true, value: todayIso(), rule: "due_date" }),
      el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: "Create consolidated invoice" })]),
    ]);
    const modal = openModal({ title: "Consolidated invoice", body: form });
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      clearFormErrors(form, errorBox);
      if (!validateForm(form, errorBox)) return;
      try {
        const ci = await apiRequest(`/api/corporate/accounts/${accountId}/consolidated`, {
          method: "POST",
          body: { period_from: form.querySelector("#ci-from").value, period_to: form.querySelector("#ci-to").value },
        });
        modal.close();
        showToast(`Consolidated invoice ${ci.code} created.`);
        ctx.navigate({ route: `#/billing/consolidated/${ci.id}`, params: {} });
      } catch (err) {
        applyFormApiErrors(form, err, errorBox);
      }
    });
  }

  function linkPatient() {
    openPatientPicker("Link a patient to this account", async (p) => {
      try {
        await apiRequest(`/api/corporate/accounts/${accountId}/patients/${p.id}`, { method: "PUT", body: {} });
        showToast(`${p.full_name} linked.`);
        await load();
      } catch (err) {
        showToast(formatApiErrorMessage(err, "Could not link the patient."), "error");
      }
    });
  }

  async function unlink(patient) {
    try {
      await apiRequest(`/api/corporate/accounts/${accountId}/patients/${patient.id}`, { method: "DELETE" });
      showToast(`${patient.full_name} unlinked.`);
      await load();
    } catch (err) {
      showToast(formatApiErrorMessage(err, "Could not unlink the patient."), "error");
    }
  }

  function draw(detail, rates) {
    clear(host);
    const a = detail.account;
    host.append(
      el("div", { class: "page-header" }, [
        el("h1", { class: "page-title", text: `${a.name}` }),
        el("div", { class: "inline-gap" }, [el("span", { class: "badge badge-soft mono", text: a.code }), el("span", { class: `badge ${a.status === "active" ? "badge-active" : "badge-inactive"}`, text: a.status === "active" ? "Active" : "Inactive" })]),
      ]),
      el("div", { class: "inline-gap no-print" }, [
        el("button", { type: "button", class: "btn", text: "Back to billing", onClick: () => { ctx.billingTab = "Corporate"; ctx.navigate({ route: "#/billing", params: {} }); } }),
        canEdit ? el("button", { type: "button", class: "btn", text: "Edit account", onClick: () => openCorporateAccountForm(a, load) }) : null,
        canCollect ? el("button", { type: "button", class: "btn btn-primary", text: "Record payment", onClick: () => openPayment(detail) }) : null,
        canCollect ? el("button", { type: "button", class: "btn", text: "Consolidate invoices", onClick: openConsolidate }) : null,
      ]),
      el("div", { class: "muted-text", text: `Contact: ${a.contact_person || "-"}. Phone: ${a.phone || "-"}. Email: ${a.email || "-"}. Credit period: ${a.credit_period_days} days.` }),
      el("div", { class: "kpi-row" }, [
        kpiCard({ label: "Billed", value: formatMoney(a.billed_paise), chip: "Bi" }),
        kpiCard({ label: "Paid", value: formatMoney(a.paid_paise), chip: "Pd", tone: "kpi-chip-teal" }),
        kpiCard({ label: "Outstanding", value: formatMoney(a.outstanding_paise), chip: "Du", tone: "kpi-chip-warn" }),
        kpiCard({ label: "Linked patients", value: String(a.patient_count), chip: "Pt" }),
      ]),
      el("div", { class: "card stack-gap" }, [
        el("h2", { class: "section-heading", text: "Ageing of outstanding invoices" }),
        el("div", { class: "kpi-row" }, detail.ageing.buckets.map((b) => kpiCard({ label: `${labelFor(AGEING_BUCKET_LABELS, b.bucket)} (${b.count})`, value: formatMoney(b.balance_paise), chip: b.bucket === "90+" ? "90+" : b.bucket.split("-")[0] }))),
      ]),
      el("div", { class: "card stack-gap" }, [
        el("div", { class: "toolbar" }, [
          el("h2", { class: "section-heading", text: "Contracted rates" }),
          canEdit ? el("button", { type: "button", class: "btn btn-sm", text: "Add contracted rate", onClick: () => openRate(a) }) : null,
        ]),
        el("p", { class: "muted-text", text: "A contracted rate beats every other rate for this account's linked patients." }),
        createTable({
          columns: [
            { label: "Service", render: (r) => r.service_name },
            { label: "Standard price", render: (r) => moneyCell(r.standard_price_paise) },
            { label: "Contracted rate", render: (r) => moneyCell(r.price_paise) },
            { label: "From", render: (r) => formatDay(r.effective_from) },
            { label: "To", render: (r) => (r.effective_to ? formatDay(r.effective_to) : "Open") },
          ],
          rows: rates,
          emptyText: "No contracted rates. Standard rules apply.",
        }),
      ]),
      el("div", { class: "card stack-gap" }, [
        el("div", { class: "toolbar" }, [
          el("h2", { class: "section-heading", text: "Linked patients" }),
          canEdit ? el("button", { type: "button", class: "btn btn-sm", text: "Link a patient", onClick: linkPatient }) : null,
        ]),
        createTable({
          columns: [
            { label: "Patient", render: (r) => `${r.full_name} (${r.code})` },
            { label: "", render: (r) => (canEdit ? el("button", { type: "button", class: "btn btn-sm", text: "Unlink", onClick: () => unlink(r) }) : null) },
          ],
          rows: detail.patients,
          emptyText: "No linked patients.",
        }),
      ]),
      el("div", { class: "card stack-gap" }, [
        el("h2", { class: "section-heading", text: "Invoices" }),
        createTable({
          columns: [
            { label: "Invoice", render: (r) => el("strong", { text: r.code }) },
            { label: "Patient", render: (r) => `${r.patient_name} (${r.patient_code})` },
            { label: "Due", render: (r) => formatDay(r.due_date) },
            { label: "Total", render: (r) => moneyCell(r.total_paise) },
            { label: "Paid", render: (r) => moneyCell(r.paid_paise) },
            { label: "Balance", render: (r) => moneyCell(r.balance_paise) },
            { label: "Status", render: (r) => statusBadge(r.status === "void" ? "cancelled" : r.status === "draft" ? "draft" : r.balance_paise <= 0 ? "paid" : "unpaid") },
          ],
          rows: detail.invoices,
          emptyText: "No invoices billed to this account.",
          onRowClick: (row) => ctx.navigate({ route: `#/billing/invoice/${row.id}`, params: {} }),
        }),
      ]),
      el("div", { class: "card stack-gap" }, [
        el("h2", { class: "section-heading", text: "Payments" }),
        createTable({
          columns: [
            { label: "Receipt", render: (r) => r.receipt_number },
            { label: "Date", render: (r) => formatDay(r.business_date) },
            { label: "Mode", render: (r) => r.method_value },
            { label: "Amount", render: (r) => moneyCell(r.amount_paise) },
            { label: "Status", render: (r) => statusBadge(r.status === "reversed" ? "reversed" : "valid") },
            {
              label: "",
              render: (r) =>
                el("div", { class: "inline-gap" }, [
                  el("button", { type: "button", class: "btn btn-sm", text: "Receipt", onClick: () => ctx.navigate({ route: `#/billing/receipt/${r.id}`, params: {} }) }),
                  r.status === "valid" ? el("button", { type: "button", class: "btn btn-sm", text: "Reverse", onClick: () => reversePaymentFlow(ctx, { payment: r, onDone: load }) }) : null,
                ]),
            },
          ],
          rows: detail.payments,
          emptyText: "No payments received yet.",
        }),
      ]),
      el("div", { class: "card stack-gap" }, [
        el("h2", { class: "section-heading", text: "Consolidated invoices" }),
        createTable({
          columns: [
            { label: "Number", render: (r) => el("strong", { text: r.code }) },
            { label: "Period", render: (r) => `${formatDay(r.period_from)} to ${formatDay(r.period_to)}` },
            { label: "Invoices", render: (r) => String(r.totals.invoice_count) },
            { label: "Total", render: (r) => moneyCell(r.totals.total_paise) },
            { label: "Balance", render: (r) => moneyCell(r.totals.balance_paise) },
            { label: "Status", render: (r) => labelFor(CONSOLIDATED_STATUS_LABELS, r.status) },
          ],
          rows: detail.consolidated,
          emptyText: "None yet.",
          onRowClick: (row) => ctx.navigate({ route: `#/billing/consolidated/${row.id}`, params: {} }),
        }),
      ]),
      statementCard()
    );
  }

  function statementCard() {
    const errorBox = el("div", { class: "error-box hidden" });
    const form = el("form", { class: "toolbar-group", novalidate: "novalidate" }, [
      createFormField({ id: "cs-from", fieldName: "date_from", label: "From", type: "date", value: ctx.statementFrom, required: true, rule: "due_date" }),
      createFormField({ id: "cs-to", fieldName: "date_to", label: "To", type: "date", value: ctx.statementTo, required: true, rule: "due_date" }),
      el("button", { type: "submit", class: "btn", text: "Use these dates" }),
    ]);
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      clearFormErrors(form, errorBox);
      if (!validateForm(form, errorBox)) return;
      ctx.statementFrom = form.querySelector("#cs-from").value;
      ctx.statementTo = form.querySelector("#cs-to").value;
      showToast("Dates set for the statement.");
      load();
    });
    return el("div", { class: "card stack-gap" }, [
      el("h2", { class: "section-heading", text: "Statement" }),
      errorBox,
      form,
      el("div", { class: "inline-gap" }, [
        el("button", { type: "button", class: "btn", text: "Print statement", onClick: () => ctx.navigate({ route: `#/billing/corporate/${accountId}/statement`, params: {} }) }),
        el("a", { class: "btn", href: `/api/corporate/accounts/${accountId}/statement?date_from=${ctx.statementFrom}&date_to=${ctx.statementTo}&format=csv`, download: "corporate-statement.csv", text: "Download CSV" }),
      ]),
    ]);
  }

  load();
}
