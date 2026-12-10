import { apiRequest } from "../api.js";
import { formatDay, invoiceStateBadge, moneyCell, openApproverDialog, statusBadge, totalsBox } from "../billing_ui.js";
import { openApplyAdvanceModal, openRecordPaymentModal, openWaiveModal } from "../billing_forms.js";
import { CREDIT_NOTE_KIND_LABELS, BILL_SOURCE_LABELS, labelFor } from "../labels.js";
import {
  clear,
  confirmDialog,
  createFormField,
  createTable,
  el,
  formatApiErrorMessage,
  hasPermission,
  openModal,
  renderError,
  renderLoading,
  showToast,
} from "../ui.js";
import { applyFormApiErrors, clearFormErrors, validateForm } from "../validate.js";

export const screenMeta = {
  id: "BillingInvoice",
  sidebarGroup: "Billing",
  label: "Invoice",
  route: "#/billing/invoice/:id",
  permission: null,
  isDefaultForGroup: false,
};

export function render(container, ctx, params = {}) {
  const invoiceId = Number(params?.id);
  const canCollect = hasPermission(ctx, "billing.collect", "edit");
  const canManual = hasPermission(ctx, "billing.manual_line", "edit");
  const host = el("div", { class: "stack-gap" });
  clear(container);
  container.appendChild(host);

  async function load() {
    renderLoading(host);
    try {
      const inv = await apiRequest(`/api/invoices/${invoiceId}`);
      draw(inv);
    } catch (err) {
      renderError(host, formatApiErrorMessage(err, "Could not load this invoice."), load);
    }
  }

  function backToList() {
    ctx.billingTab = "Invoices";
    ctx.navigate({ route: "#/billing", params: {} });
  }

  function draw(inv) {
    clear(host);
    const isDraft = inv.status === "draft";
    const isIssued = inv.status === "issued";
    const actions = [
      el("button", { type: "button", class: "btn", text: "Back to invoices", onClick: backToList }),
      el("button", {
        type: "button",
        class: "btn",
        text: "Print view",
        onClick: () => ctx.navigate({ route: `#/billing/invoice/${inv.id}/print`, params: {} }),
      }),
    ];
    if (canCollect && isDraft) {
      actions.push(el("button", { type: "button", class: "btn btn-primary", text: "Issue invoice", onClick: () => openIssue(inv) }));
    }
    if (canCollect && isDraft && canManual) {
      actions.push(el("button", { type: "button", class: "btn", text: "Add manual line", onClick: () => openManualLine(inv) }));
    }
    if (canCollect && isIssued && inv.totals.balance_paise > 0) {
      actions.push(el("button", { type: "button", class: "btn btn-primary", text: "Record payment", onClick: () => openRecordPaymentModal(ctx, { patient: inv.patient, invoiceId: inv.id, onDone: load }) }));
      actions.push(el("button", { type: "button", class: "btn", text: "Apply advance", onClick: () => openApplyAdvanceModal(ctx, { invoice: inv, onDone: load }) }));
      actions.push(el("button", { type: "button", class: "btn", text: "Waive amount", onClick: () => openWaiveModal(ctx, { invoice: inv, onDone: load }) }));
    }
    if (canCollect && isIssued) {
      actions.push(el("button", { type: "button", class: "btn", text: "Issue credit note", onClick: () => openCreditNote(inv) }));
    }
    if (inv.patient) {
      actions.push(el("button", { type: "button", class: "btn", text: "Patient account", onClick: () => ctx.navigate({ route: `#/billing/patient/${inv.patient.id}`, params: {} }) }));
    }
    if (canCollect && (isDraft || isIssued)) {
      actions.push(el("button", { type: "button", class: "btn btn-danger", text: "Void invoice", onClick: () => openVoid(inv) }));
    }

    host.append(
      el("div", { class: "page-header" }, [
        el("h1", { class: "page-title", text: `Invoice ${inv.code}` }),
        el("div", { class: "inline-gap" }, [invoiceStateBadge(inv.status), statusBadge(inv.payment_status)]),
      ]),
      el("div", { class: "inline-gap no-print" }, actions),
      el("div", { class: "card two-col" }, [
        el("div", {}, [
          el("div", { class: "muted-text", text: "Patient" }),
          el("strong", { text: inv.patient ? `${inv.patient.full_name} (${inv.patient.code})` : "-" }),
        ]),
        el("div", {}, [el("div", { class: "muted-text", text: "Invoice date" }), el("strong", { text: formatDay(inv.invoice_date) })]),
        el("div", {}, [
          el("div", { class: "muted-text", text: "Due date" }),
          el("strong", { text: formatDay(inv.due_date) }),
          inv.overdue ? el("span", { class: "badge badge-danger", text: "Overdue" }) : null,
        ]),
      ]),
      inv.status === "void"
        ? el("div", { class: "notice-box", text: `Voided by ${inv.voided_by || "staff"} on ${formatDay(inv.voided_at)}. Reason: ${inv.void_reason}` })
        : null,
      el("div", { class: "card stack-gap" }, [
        el("h2", { class: "section-heading", text: "Items" }),
        createTable({
          columns: [
            { label: "Item", render: (r) => el("div", {}, [el("div", { text: r.description }), el("div", { class: "muted-text", text: labelFor(BILL_SOURCE_LABELS, r.source_type) })]) },
            { label: "Service date", render: (r) => formatDay(r.service_date) },
            { label: "Department", render: (r) => r.department_name || "-" },
            { label: "Therapist", render: (r) => r.therapist_name || "-" },
            { label: "Qty", render: (r) => String(r.qty) },
            { label: "Price", render: (r) => moneyCell(r.unit_price_paise) },
            {
              label: "Discount",
              render: (r) =>
                r.discount_paise > 0
                  ? el("div", {}, [moneyCell(r.discount_paise), el("div", { class: "muted-text", text: `${r.discount_reason_value || ""} (approved by ${r.discount_approved_by || "-"})` })])
                  : "-",
            },
            { label: "Tax", render: (r) => moneyCell(r.tax_paise) },
            { label: "Total", render: (r) => moneyCell(r.line_total_paise) },
          ],
          rows: inv.lines,
        }),
        totalsBox(inv.totals, { withSettlement: !isDraft }),
      ]),
      inv.payments.length + inv.advance_applications.length > 0
        ? el("div", { class: "card stack-gap" }, [
            el("h2", { class: "section-heading", text: "Payments" }),
            createTable({
              columns: [
                { label: "Receipt", render: (r) => r.receipt_number },
                { label: "Date", render: (r) => formatDay(r.business_date || r.at) },
                { label: "Mode", render: (r) => r.method_value || "Advance applied" },
                { label: "Reference", render: (r) => r.reference || "-" },
                { label: "Amount", render: (r) => moneyCell(r.amount_paise) },
                { label: "Status", render: (r) => statusBadge(r.status === "reversed" ? "reversed" : "valid") },
                { label: "", render: (r) => el("button", { type: "button", class: "btn btn-sm", text: "Receipt", onClick: () => ctx.navigate({ route: `#/billing/receipt/${r.payment_id}`, params: {} }) }) },
              ],
              rows: inv.payments.concat(inv.advance_applications).map((r, i) => ({ ...r, id: i })),
            }),
          ])
        : null,
      inv.waivers.length > 0
        ? el("div", { class: "card stack-gap" }, [
            el("h2", { class: "section-heading", text: "Waivers" }),
            createTable({
              columns: [
                { label: "Number", render: (r) => r.code },
                { label: "Amount", render: (r) => moneyCell(r.amount_paise) },
                { label: "Reason", render: (r) => r.reason_value },
                { label: "Approved by", render: (r) => r.approved_by || "-" },
                { label: "Date", render: (r) => formatDay(r.waived_at) },
              ],
              rows: inv.waivers.map((r, i) => ({ ...r, id: i })),
            }),
          ])
        : null,
      inv.credit_notes.length > 0
        ? el("div", { class: "card stack-gap" }, [
            el("h2", { class: "section-heading", text: "Credit notes" }),
            createTable({
              columns: [
                { label: "Number", render: (r) => r.code },
                { label: "Type", render: (r) => labelFor(CREDIT_NOTE_KIND_LABELS, r.kind) },
                { label: "Amount", render: (r) => moneyCell(r.amount_paise) },
                { label: "Reason", render: (r) => r.reason },
                { label: "Approved by", render: (r) => r.approved_by || "-" },
                { label: "Date", render: (r) => formatDay(r.issued_at) },
              ],
              rows: inv.credit_notes,
            }),
          ])
        : null
    );
  }

  async function openIssue(inv) {
    const errorBox = el("div", { class: "error-box hidden" });
    const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
      errorBox,
      createFormField({ id: "issue-due", fieldName: "due_date", label: "Due date (optional)", type: "date", rule: "due_date" }),
      el("p", { class: "muted-text", text: "After issuing, the invoice cannot be edited. Corrections are made with a credit note." }),
      el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: "Issue invoice" })]),
    ]);
    const modal = openModal({ title: `Issue ${inv.code}`, body: form });
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      clearFormErrors(form, errorBox);
      const due = form.querySelector("#issue-due");
      if (due.value && !validateForm(form, errorBox)) return;
      try {
        await apiRequest(`/api/invoices/${inv.id}/issue`, { method: "POST", body: due.value ? { due_date: due.value } : {} });
        modal.close();
        showToast("Invoice issued.");
        await load();
      } catch (err) {
        applyFormApiErrors(form, err, errorBox);
      }
    });
  }

  async function openVoid(inv) {
    const res = await confirmDialog({
      title: `Void ${inv.code}`,
      message: "The invoice stays on record. Its items become billable again. Enter the reason.",
      confirmLabel: "Void invoice",
      danger: true,
      requireReason: true,
      reasonRule: "reason_500",
    });
    if (!res.confirmed) return;
    try {
      await apiRequest(`/api/invoices/${inv.id}/void`, { method: "POST", body: { reason: res.reason } });
    } catch (err) {
      if (err.code !== "VOID_APPROVAL_REQUIRED") {
        showToast(formatApiErrorMessage(err, "Could not void the invoice."), "error");
        return;
      }
      const approver = await openApproverDialog({
        title: "Approval to void",
        message: "Voiding an issued invoice needs an approver. Enter their username and password.",
      });
      if (!approver) return;
      try {
        await apiRequest(`/api/invoices/${inv.id}/void`, { method: "POST", body: { reason: res.reason, approver } });
      } catch (err2) {
        showToast(formatApiErrorMessage(err2, "Could not void the invoice."), "error");
        return;
      }
    }
    showToast("Invoice voided.");
    await load();
  }

  async function openManualLine(inv) {
    const options = await apiRequest("/api/billing/options");
    const errorBox = el("div", { class: "error-box hidden" });
    const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
      errorBox,
      createFormField({ id: "ml-desc", fieldName: "description", label: "Description", required: true, rule: "short_text" }),
      createFormField({ id: "ml-qty", fieldName: "qty", label: "Quantity", required: true, value: "1", rule: "billing_qty" }),
      createFormField({ id: "ml-rate", fieldName: "rate_rupees", label: "Rate per unit (Rs.)", required: true, rule: "money_nonzero" }),
      createFormField({ id: "ml-tax", fieldName: "tax_percent", label: "Tax percent (optional)", rule: "billing_discount_percent" }),
      createFormField({
        id: "ml-dept", fieldName: "department_id", label: "Department (optional)", type: "select",
        options: [{ value: "", label: "No department" }].concat(options.departments.map((d) => ({ value: String(d.id), label: d.name }))),
      }),
      createFormField({ id: "ml-reason", fieldName: "reason", label: "Reason for adding this line", type: "textarea", required: true, rule: "reason_short" }),
      el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: "Add line" })]),
    ]);
    const modal = openModal({ title: `Add a line to ${inv.code}`, body: form });
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      clearFormErrors(form, errorBox);
      if (!validateForm(form, errorBox)) return;
      const val = (id) => form.querySelector(id).value.trim();
      try {
        await apiRequest(`/api/invoices/${inv.id}/lines`, {
          method: "POST",
          body: {
            description: val("#ml-desc"),
            qty: Number(val("#ml-qty")),
            rate_rupees: val("#ml-rate"),
            tax_percent: val("#ml-tax") || null,
            department_id: val("#ml-dept") ? Number(val("#ml-dept")) : null,
            reason: val("#ml-reason"),
          },
        });
        modal.close();
        showToast("Line added.");
        await load();
      } catch (err) {
        applyFormApiErrors(form, err, errorBox);
      }
    });
  }

  async function openCreditNote(inv) {
    const errorBox = el("div", { class: "error-box hidden" });
    const lineOptions = [{ value: "", label: "Whole invoice" }].concat(inv.lines.map((l) => ({ value: String(l.id), label: l.description })));
    const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
      errorBox,
      createFormField({ id: "cn-amount", fieldName: "amount_rupees", label: "Credit amount (Rs.)", required: true, rule: "money_nonzero" }),
      createFormField({
        id: "cn-kind",
        fieldName: "kind",
        label: "Type",
        type: "select",
        required: true,
        value: "adjustment",
        options: Object.entries(CREDIT_NOTE_KIND_LABELS).map(([value, label]) => ({ value, label })),
      }),
      createFormField({ id: "cn-line", fieldName: "invoice_line_id", label: "Applies to", type: "select", options: lineOptions }),
      createFormField({ id: "cn-reason", fieldName: "reason", label: "Reason", type: "textarea", required: true, rule: "reason_500" }),
      el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: "Issue credit note" })]),
    ]);
    const modal = openModal({ title: `Credit note for ${inv.code}`, body: form });
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      clearFormErrors(form, errorBox);
      if (!validateForm(form, errorBox)) return;
      const val = (id) => form.querySelector(id).value.trim();
      const body = {
        amount_rupees: val("#cn-amount"),
        kind: val("#cn-kind"),
        reason: val("#cn-reason"),
        invoice_line_id: val("#cn-line") ? Number(val("#cn-line")) : null,
      };
      try {
        try {
          await apiRequest(`/api/invoices/${inv.id}/credit-notes`, { method: "POST", body });
        } catch (err) {
          if (err.code !== "CREDIT_NOTE_APPROVAL_REQUIRED") throw err;
          const approver = await openApproverDialog({
            title: "Credit note approval",
            message: "A credit note needs an approver. Enter their username and password.",
          });
          if (!approver) return;
          await apiRequest(`/api/invoices/${inv.id}/credit-notes`, { method: "POST", body: { ...body, approver } });
        }
        modal.close();
        showToast("Credit note issued.");
        await load();
      } catch (err) {
        applyFormApiErrors(form, err, errorBox);
      }
    });
  }

  load();
}
