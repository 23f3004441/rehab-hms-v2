import { apiRequest } from "../api.js";
import { loadBillingOptions } from "../billing_forms.js";
import { formatDay, kpiCard, moneyCell } from "../billing_ui.js";
import { CONSOLIDATED_STATUS_LABELS, labelFor } from "../labels.js";
import {
  clear,
  confirmDialog,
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
  id: "BillingConsolidated",
  sidebarGroup: "Billing",
  label: "Consolidated invoice",
  route: "#/billing/consolidated/:id",
  permission: null,
  isDefaultForGroup: false,
};

export function render(container, ctx, params = {}) {
  const ciId = Number(params?.id);
  const canCollect = hasPermission(ctx, "billing.collect", "edit");
  const host = el("div", { class: "stack-gap" });
  clear(container);
  container.appendChild(host);

  async function load() {
    renderLoading(host);
    try {
      draw(await apiRequest(`/api/corporate/consolidated/${ciId}`));
    } catch (err) {
      renderError(host, formatApiErrorMessage(err, "Could not load this consolidated invoice."), load);
    }
  }

  async function issue() {
    try {
      await apiRequest(`/api/corporate/consolidated/${ciId}/issue`, { method: "POST", body: {} });
      showToast("Consolidated invoice issued.");
      await load();
    } catch (err) {
      showToast(formatApiErrorMessage(err, "Could not issue it."), "error");
    }
  }

  async function voidIt() {
    const res = await confirmDialog({
      title: "Void consolidated invoice",
      message: "Its invoices become free to consolidate again. Enter the reason.",
      confirmLabel: "Void",
      danger: true,
      requireReason: true,
      reasonRule: "reason_500",
    });
    if (!res.confirmed) return;
    try {
      await apiRequest(`/api/corporate/consolidated/${ciId}/void`, { method: "POST", body: { reason: res.reason } });
      showToast("Consolidated invoice voided.");
      await load();
    } catch (err) {
      showToast(formatApiErrorMessage(err, "Could not void it."), "error");
    }
  }

  async function pay() {
    const options = await loadBillingOptions();
    const errorBox = el("div", { class: "error-box hidden" });
    const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
      errorBox,
      el("p", { class: "muted-text", text: "The amount is applied to the oldest invoice first and never above any invoice balance." }),
      createFormField({ id: "cip-amount", fieldName: "amount_rupees", label: "Amount received (Rs.)", required: true, rule: "money_nonzero" }),
      createFormField({ id: "cip-mode", fieldName: "method_value", label: "Payment mode", type: "select", required: true, options: [{ value: "", label: "Choose a mode" }].concat((options.payment_methods || []).map((m) => ({ value: m.value, label: m.label }))) }),
      createFormField({ id: "cip-ref", fieldName: "reference", label: "Reference", rule: "short_text", help: "Needed for every mode except cash." }),
      el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: "Record payment" })]),
    ]);
    const modal = openModal({ title: "Payment for this consolidated invoice", body: form });
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      clearFormErrors(form, errorBox);
      if (!validateForm(form, errorBox)) return;
      const val = (id) => form.querySelector(id).value.trim();
      try {
        const res = await apiRequest(`/api/corporate/consolidated/${ciId}/payments`, {
          method: "POST",
          body: { amount_rupees: val("#cip-amount"), method_value: val("#cip-mode"), reference: val("#cip-ref") || null },
        });
        modal.close();
        showToast(`Payment recorded. Receipt ${res.receipt_number}.`);
        await load();
      } catch (err) {
        applyFormApiErrors(form, err, errorBox);
      }
    });
  }

  function draw(ci) {
    clear(host);
    const t = ci.totals;
    const letterhead = (ci.centre.letterhead_lines || []).map((line) => el("div", { text: line }));
    const actions = [
      el("button", { type: "button", class: "btn", text: "Back to account", onClick: () => ctx.navigate({ route: `#/billing/corporate/${ci.corporate_account.id}`, params: {} }) }),
      el("button", { type: "button", class: "btn", text: "Print or save as PDF", onClick: () => window.print() }),
      el("a", { class: "btn", href: `/api/corporate/consolidated/${ciId}?format=csv`, download: `${ci.code}.csv`, text: "Download CSV" }),
    ];
    if (canCollect && ci.status === "draft") actions.push(el("button", { type: "button", class: "btn btn-primary", text: "Issue", onClick: issue }));
    if (canCollect && ci.status === "issued") actions.push(el("button", { type: "button", class: "btn btn-primary", text: "Record payment", onClick: pay }));
    if (canCollect && ci.status !== "void") actions.push(el("button", { type: "button", class: "btn btn-danger", text: "Void", onClick: voidIt }));
    host.append(
      el("div", { class: "inline-gap no-print" }, actions),
      el("div", { class: "kpi-row no-print" }, [
        kpiCard({ label: "Total", value: formatMoney(t.total_paise), chip: "Rs" }),
        kpiCard({ label: "Paid", value: formatMoney(t.paid_paise), chip: "Pd", tone: "kpi-chip-teal" }),
        kpiCard({ label: "Balance", value: formatMoney(t.balance_paise), chip: "Du", tone: "kpi-chip-warn" }),
      ]),
      el("div", { class: "print-sheet stack-gap" }, [
        el("div", {}, [el("h1", { class: "page-title", text: ci.centre.name || "Consolidated invoice" }), ...letterhead]),
        el("h2", { class: "section-heading", text: `Consolidated invoice ${ci.code}` }),
        el("div", { class: "two-col" }, [
          el("div", {}, [el("div", { text: "Billed to" }), el("strong", { text: ci.corporate_account.name }), ci.corporate_account.address ? el("div", { text: ci.corporate_account.address }) : null]),
          el("div", {}, [el("div", { text: "Period" }), el("strong", { text: `${formatDay(ci.period_from)} to ${formatDay(ci.period_to)}` })]),
          el("div", {}, [el("div", { text: "Status" }), el("strong", { text: labelFor(CONSOLIDATED_STATUS_LABELS, ci.status) })]),
          el("div", {}, [el("div", { text: "Credit period" }), el("strong", { text: `${ci.corporate_account.credit_period_days} days` })]),
        ]),
        createTable({
          columns: [
            { label: "Invoice", render: (r) => r.invoice_code },
            { label: "Patient", render: (r) => `${r.patient_name} (${r.patient_code})` },
            { label: "Date", render: (r) => formatDay(r.invoice_date) },
            { label: "Due", render: (r) => formatDay(r.due_date) },
            { label: "Total", render: (r) => moneyCell(r.total_paise) },
            { label: "Credit", render: (r) => moneyCell(r.credit_paise) },
            { label: "Paid", render: (r) => moneyCell(r.paid_paise) },
            { label: "Balance", render: (r) => moneyCell(r.balance_paise) },
          ],
          rows: ci.invoices.map((r) => ({ ...r, id: r.invoice_id })),
          emptyText: "No invoices (this consolidated invoice is void).",
          onRowClick: (row) => ctx.navigate({ route: `#/billing/invoice/${row.invoice_id}`, params: {} }),
        }),
        el("div", { class: "totals-box" }, [
          el("div", { class: "totals-row" }, [el("span", { text: "Total" }), el("span", { class: "money-cell", text: formatMoney(t.total_paise) })]),
          el("div", { class: "totals-row" }, [el("span", { text: "Credit notes" }), el("span", { class: "money-cell", text: formatMoney(-t.credit_paise) })]),
          el("div", { class: "totals-row" }, [el("span", { text: "Paid" }), el("span", { class: "money-cell", text: formatMoney(t.paid_paise) })]),
          el("div", { class: "totals-row strong" }, [el("span", { text: "Balance due" }), el("span", { class: "money-cell", text: formatMoney(t.balance_paise) })]),
        ]),
        ci.centre.footer ? el("div", { class: "muted-text", text: ci.centre.footer }) : null,
      ])
    );
  }

  load();
}
