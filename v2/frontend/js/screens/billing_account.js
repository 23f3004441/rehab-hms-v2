import { apiRequest } from "../api.js";
import { accountKpis, buildRegistrationFeeCard, openRecordPaymentModal, openRefundRequestModal, reversePaymentFlow } from "../billing_forms.js";
import { formatDay, moneyCell, statusBadge } from "../billing_ui.js";
import { PAYMENT_KIND_LABELS, REFUND_STATUS_LABELS, labelFor } from "../labels.js";
import {
  clear,
  createFormField,
  createTable,
  el,
  formatApiErrorMessage,
  formatMoney,
  hasPermission,
  renderError,
  renderLoading,
} from "../ui.js";
import { clearFormErrors, validateForm } from "../validate.js";

export const screenMeta = {
  id: "BillingAccount",
  sidebarGroup: "Billing",
  label: "Patient account",
  route: "#/billing/patient/:id",
  permission: null,
  isDefaultForGroup: false,
};

function todayIso() {
  const d = new Date();
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${mm}-${dd}`;
}

export function render(container, ctx, params = {}) {
  const patientId = Number(params?.id);
  const canCollect = hasPermission(ctx, "billing.collect", "edit");
  const host = el("div", { class: "stack-gap" });
  clear(container);
  container.appendChild(host);
  if (!ctx.statementFrom) ctx.statementFrom = `${todayIso().slice(0, 4)}-01-01`;
  if (!ctx.statementTo) ctx.statementTo = todayIso();

  async function load() {
    renderLoading(host);
    try {
      const account = await apiRequest(`/api/billing/patients/${patientId}/account-detail`);
      const statement = await apiRequest(`/api/billing/patients/${patientId}/statement?date_from=${ctx.statementFrom}&date_to=${ctx.statementTo}`);
      const feeCard = await buildRegistrationFeeCard(ctx, { patient: account.patient, onChange: load });
      draw(account, statement, feeCard);
    } catch (err) {
      renderError(host, formatApiErrorMessage(err, "Could not load this patient account."), load);
    }
  }

  function draw(a, st, feeCard) {
    clear(host);
    const patient = a.patient;
    host.append(
      el("div", { class: "page-header" }, [
        el("h1", { class: "page-title", text: `Account: ${patient.full_name} (${patient.code})` }),
        el("div", { class: "inline-gap" }, [
          el("button", { type: "button", class: "btn", text: "Back to billing", onClick: () => ctx.navigate({ route: "#/billing", params: {} }) }),
          canCollect ? el("button", { type: "button", class: "btn btn-primary", text: "Record payment", onClick: () => openRecordPaymentModal(ctx, { patient, onDone: load }) }) : null,
          canCollect ? el("button", { type: "button", class: "btn", text: "Request refund", onClick: () => openRefundRequestModal(ctx, { patient, onDone: load }) }) : null,
        ]),
      ]),
      accountKpis(a),
      el("div", { class: "card" }, [
        el("div", { class: "totals-row strong" }, [el("span", { text: "Net balance (dues less advance held)" }), el("span", { class: "money-cell", text: formatMoney(a.net_paise) })]),
      ]),
      feeCard,
      el("div", { class: "card stack-gap" }, [
        el("h2", { class: "section-heading", text: "Invoices" }),
        createTable({
          columns: [
            { label: "Invoice", render: (r) => el("strong", { text: r.code }) },
            { label: "Date", render: (r) => formatDay(r.invoice_date) },
            { label: "Total", render: (r) => moneyCell(r.total_paise) },
            { label: "Credit", render: (r) => moneyCell(r.credit_paise) },
            { label: "Waived", render: (r) => moneyCell(r.waived_paise) },
            { label: "Paid", render: (r) => moneyCell(r.paid_paise) },
            { label: "Balance", render: (r) => moneyCell(r.balance_paise) },
            { label: "Status", render: (r) => el("span", { class: "badge badge-soft", text: r.status }) },
          ],
          rows: a.invoices,
          emptyText: "No invoices yet.",
          onRowClick: (row) => ctx.navigate({ route: `#/billing/invoice/${row.id}`, params: {} }),
        }),
      ]),
      el("div", { class: "card stack-gap" }, [
        el("h2", { class: "section-heading", text: "Payments and advances" }),
        createTable({
          columns: [
            { label: "Receipt", render: (r) => el("strong", { text: r.receipt_number }) },
            { label: "Date", render: (r) => formatDay(r.business_date) },
            { label: "Type", render: (r) => labelFor(PAYMENT_KIND_LABELS, r.kind) },
            { label: "Mode", render: (r) => r.method_value },
            { label: "Amount", render: (r) => moneyCell(r.amount_paise) },
            { label: "Held", render: (r) => (r.kind === "advance_deposit" && r.status === "valid" ? moneyCell(r.unallocated_paise) : "-") },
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
          rows: a.payments,
          emptyText: "No payments yet.",
        }),
      ]),
      el("div", { class: "two-col" }, [
        el("div", { class: "card stack-gap" }, [
          el("h2", { class: "section-heading", text: "Credit notes" }),
          createTable({
            columns: [
              { label: "Number", render: (r) => r.code },
              { label: "Amount", render: (r) => moneyCell(r.amount_paise) },
              { label: "Status", render: (r) => r.status },
            ],
            rows: a.credit_notes,
            emptyText: "None.",
          }),
        ]),
        el("div", { class: "card stack-gap" }, [
          el("h2", { class: "section-heading", text: "Waivers" }),
          createTable({
            columns: [
              { label: "Number", render: (r) => r.code },
              { label: "Amount", render: (r) => moneyCell(r.amount_paise) },
              { label: "Reason", render: (r) => r.reason_value },
            ],
            rows: a.waivers.map((w, i) => ({ ...w, id: i })),
            emptyText: "None.",
          }),
        ]),
      ]),
      el("div", { class: "card stack-gap" }, [
        el("h2", { class: "section-heading", text: "Refunds" }),
        createTable({
          columns: [
            { label: "Request", render: (r) => r.code },
            { label: "Amount", render: (r) => moneyCell(r.amount_paise) },
            { label: "Mode", render: (r) => r.method_value },
            { label: "Status", render: (r) => labelFor(REFUND_STATUS_LABELS, r.status) },
          ],
          rows: a.refunds,
          emptyText: "No refunds.",
        }),
      ]),
      statementCard(st)
    );
  }

  function statementCard(st) {
    const errorBox = el("div", { class: "error-box hidden" });
    const form = el("form", { class: "toolbar-group", novalidate: "novalidate" }, [
      createFormField({ id: "st-from", fieldName: "date_from", label: "From", type: "date", value: ctx.statementFrom, required: true, rule: "due_date" }),
      createFormField({ id: "st-to", fieldName: "date_to", label: "To", type: "date", value: ctx.statementTo, required: true, rule: "due_date" }),
      el("button", { type: "submit", class: "btn", text: "Show statement" }),
    ]);
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      clearFormErrors(form, errorBox);
      if (!validateForm(form, errorBox)) return;
      ctx.statementFrom = form.querySelector("#st-from").value;
      ctx.statementTo = form.querySelector("#st-to").value;
      load();
    });
    const csvHref = `/api/billing/patients/${patientId}/statement?date_from=${ctx.statementFrom}&date_to=${ctx.statementTo}&format=csv`;
    return el("div", { class: "card stack-gap" }, [
      el("div", { class: "toolbar" }, [
        el("h2", { class: "section-heading", text: "Statement" }),
        el("div", { class: "inline-gap" }, [
          el("button", { type: "button", class: "btn", text: "Print statement", onClick: () => ctx.navigate({ route: `#/billing/patient/${patientId}/statement`, params: {} }) }),
          el("a", { class: "btn", href: csvHref, download: "statement.csv", text: "Download CSV" }),
        ]),
      ]),
      errorBox,
      form,
      el("div", { class: "totals-row" }, [el("span", { text: "Opening balance" }), el("span", { class: "money-cell", text: formatMoney(st.opening_paise) })]),
      createTable({
        columns: [
          { label: "Date", render: (r) => formatDay(r.date) },
          { label: "Type", render: (r) => r.type_label },
          { label: "Reference", render: (r) => r.reference },
          { label: "Description", render: (r) => r.description },
          { label: "Debit", render: (r) => (r.debit_paise > 0 ? moneyCell(r.debit_paise) : "-") },
          { label: "Credit", render: (r) => (r.credit_paise > 0 ? moneyCell(r.credit_paise) : "-") },
          { label: "Balance", render: (r) => moneyCell(r.balance_paise) },
        ],
        rows: st.rows.map((r, i) => ({ ...r, id: i })),
        emptyText: "No activity in this period.",
      }),
      el("div", { class: "totals-row strong" }, [el("span", { text: "Closing balance" }), el("span", { class: "money-cell", text: formatMoney(st.closing_paise) })]),
    ]);
  }

  load();
}
