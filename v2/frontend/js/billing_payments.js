/**
 * Payments tab and Refunds tab. Lists come straight from the server; no money is added on screen.
 */
import { apiRequest } from "./api.js";
import {
  loadBillingOptions,
  openRecordPaymentModal,
  openRefundRequestModal,
  reversePaymentFlow,
  withApprover,
} from "./billing_forms.js";
import { formatDay, moneyCell, statusBadge } from "./billing_ui.js";
import { PAYMENT_KIND_LABELS, REFUND_STATUS_LABELS, labelFor } from "./labels.js";
import {
  clear,
  confirmDialog,
  createFormField,
  createInput,
  createTable,
  el,
  formatApiErrorMessage,
  hasPermission,
  openModal,
  renderError,
  renderLoading,
  showToast,
} from "./ui.js";
import { applyFormApiErrors, clearFormErrors, validateControl, validateForm } from "./validate.js";

/** Search for an active patient and hand the choice to `onPick`. */
export function openPatientPicker(title, onPick) {
  let modal = null;
  const resultsHost = el("div", { class: "stack-gap" });
  const searchIn = createInput({ type: "search", fieldName: "patient_q", rule: "search_query", placeholder: "Search patient by name, code or phone" });
  async function run() {
    if (!validateControl(searchIn)) return;
    clear(resultsHost);
    resultsHost.appendChild(el("div", { class: "muted-text", text: "Searching..." }));
    try {
      const params = new URLSearchParams({ status: "active", page: "1", page_size: "10" });
      if (searchIn.value.trim()) params.set("q", searchIn.value.trim());
      const res = await apiRequest(`/api/patients?${params.toString()}`);
      clear(resultsHost);
      if (!res.items || res.items.length === 0) {
        resultsHost.appendChild(el("div", { class: "muted-text", text: "No active patients found." }));
        return;
      }
      for (const p of res.items) {
        resultsHost.appendChild(
          el("button", { type: "button", class: "split-list-btn", onClick: () => { modal.close(); onPick(p); } }, [
            el("span", { text: `${p.full_name} (${p.code})` }),
            el("span", { class: "muted-text", text: `${p.age}y | ${p.masked_phone}` }),
          ])
        );
      }
    } catch (err) {
      clear(resultsHost);
      resultsHost.appendChild(el("div", { class: "error-box", text: formatApiErrorMessage(err, "Search failed.") }));
    }
  }
  searchIn.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") {
      ev.preventDefault();
      run();
    }
  });
  const body = el("div", { class: "stack-gap" }, [
    el("div", { class: "toolbar-group" }, [searchIn, el("button", { type: "button", class: "btn", text: "Search", onClick: run })]),
    resultsHost,
  ]);
  modal = openModal({ title, body });
}

// ---------------------------------------------------------------- Payments tab

export function renderPaymentsTab(host, ctx) {
  const canCollect = hasPermission(ctx, "billing.collect", "edit");
  let page = 1;
  const filters = { q: "", status: "", method: "", kind: "", date_from: "", date_to: "" };
  const listHost = el("div");
  const pagerHost = el("div", { class: "toolbar" });
  const filterBar = el("div", { class: "toolbar-group" });
  clear(host);
  host.append(
    el("div", { class: "toolbar" }, [
      el("h2", { class: "section-heading", text: "Payments received" }),
      canCollect
        ? el("button", { type: "button", class: "btn btn-primary", text: "Record payment", onClick: () => openPatientPicker("Record payment for", (p) => openRecordPaymentModal(ctx, { patient: p, onDone: load })) })
        : null,
    ]),
    filterBar,
    listHost,
    pagerHost
  );

  async function drawFilters() {
    const options = await loadBillingOptions();
    const q = createInput({ type: "search", fieldName: "q", rule: "search_query", placeholder: "Receipt number, patient name or code" });
    const status = el("select", { class: "form-control", "aria-label": "Status" }, [
      el("option", { value: "", text: "Any status" }),
      el("option", { value: "valid", text: "Received" }),
      el("option", { value: "reversed", text: "Reversed" }),
    ]);
    const method = el("select", { class: "form-control", "aria-label": "Mode" }, [el("option", { value: "", text: "Any mode" })].concat((options.payment_methods || []).map((m) => el("option", { value: m.value, text: m.label }))));
    const kind = el("select", { class: "form-control", "aria-label": "Type" }, [
      el("option", { value: "", text: "Any type" }),
      el("option", { value: "payment", text: "Payments" }),
      el("option", { value: "advance_deposit", text: "Advances" }),
    ]);
    const from = createInput({ type: "date", fieldName: "date_from", rule: "due_date" });
    const to = createInput({ type: "date", fieldName: "date_to", rule: "due_date" });
    from.setAttribute("aria-label", "From date");
    to.setAttribute("aria-label", "To date");
    clear(filterBar);
    filterBar.append(
      q, status, method, kind, from, to,
      el("button", {
        type: "button",
        class: "btn",
        text: "Apply filters",
        onClick: () => {
          if (!validateControl(q)) return;
          Object.assign(filters, { q: q.value.trim(), status: status.value, method: method.value, kind: kind.value, date_from: from.value, date_to: to.value });
          page = 1;
          load();
        },
      })
    );
  }

  async function load() {
    renderLoading(listHost);
    try {
      const params = new URLSearchParams({ page: String(page), page_size: "25" });
      for (const [k, v] of Object.entries(filters)) if (v) params.set(k, v);
      const data = await apiRequest(`/api/payments?${params.toString()}`);
      clear(listHost);
      listHost.appendChild(
        createTable({
          columns: [
            { label: "Receipt", render: (r) => el("strong", { text: r.receipt_number }) },
            { label: "Patient", render: (r) => (r.patient ? `${r.patient.full_name} (${r.patient.code})` : "-") },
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
                  r.status === "valid"
                    ? el("button", { type: "button", class: "btn btn-sm", text: "Reverse", onClick: () => reversePaymentFlow(ctx, { payment: r, onDone: load }) })
                    : null,
                  canCollect && r.status === "valid" && r.unallocated_paise > 0
                    ? el("button", { type: "button", class: "btn btn-sm", text: "Refund", onClick: () => openRefundRequestModal(ctx, { patient: r.patient, onDone: load }) })
                    : null,
                  r.patient
                    ? el("button", { type: "button", class: "btn btn-sm", text: "Account", onClick: () => ctx.navigate({ route: `#/billing/patient/${r.patient.id}`, params: {} }) })
                    : null,
                ]),
            },
          ],
          rows: data.items,
          emptyText: "No payments match.",
        })
      );
      clear(pagerHost);
      const maxPage = Math.max(1, Math.ceil(data.total / data.page_size));
      pagerHost.append(
        el("span", { class: "muted-text", text: `Page ${data.page} of ${maxPage} (${data.total} payments)` }),
        el("div", { class: "inline-gap" }, [
          el("button", { type: "button", class: "btn btn-sm", text: "Previous", disabled: page <= 1, onClick: () => { page -= 1; load(); } }),
          el("button", { type: "button", class: "btn btn-sm", text: "Next", disabled: page >= maxPage, onClick: () => { page += 1; load(); } }),
        ])
      );
    } catch (err) {
      renderError(listHost, formatApiErrorMessage(err, "Could not load payments."), load);
    }
  }

  drawFilters().then(load);
}

// ---------------------------------------------------------------- Refunds tab

export function renderRefundsTab(host, ctx) {
  const canCollect = hasPermission(ctx, "billing.collect", "edit");
  let page = 1;
  let statusFilter = "";
  const listHost = el("div");
  const pagerHost = el("div", { class: "toolbar" });
  const statusSel = el(
    "select",
    { class: "form-control", "aria-label": "Refund status", onChange: (ev) => { statusFilter = ev.target.value; page = 1; load(); } },
    [el("option", { value: "", text: "All refunds" })].concat(Object.entries(REFUND_STATUS_LABELS).map(([value, label]) => el("option", { value, text: label })))
  );
  clear(host);
  host.append(
    el("div", { class: "toolbar" }, [
      el("div", { class: "toolbar-group" }, [el("h2", { class: "section-heading", text: "Refunds" }), statusSel]),
      canCollect
        ? el("button", { type: "button", class: "btn btn-primary", text: "Request refund", onClick: () => openPatientPicker("Refund for", (p) => openRefundRequestModal(ctx, { patient: p, onDone: load })) })
        : null,
    ]),
    listHost,
    pagerHost
  );

  async function decide(row, decision) {
    let rejectReason = null;
    if (decision === "reject") {
      const res = await confirmDialog({ title: `Reject ${row.code}`, message: "Enter the reason for rejecting this refund.", confirmLabel: "Reject refund", danger: true, requireReason: true, reasonRule: "reason_short" });
      if (!res.confirmed) return;
      rejectReason = res.reason;
    }
    try {
      const done = await withApprover(
        (approver) => {
          const body = { decision, reject_reason: rejectReason };
          return apiRequest(`/api/refunds/${row.id}/decision`, { method: "POST", body: approver ? { ...body, approver } : body });
        },
        { codes: ["REFUND_APPROVAL_REQUIRED"], title: "Refund approval", message: "A refund needs an approver. Enter their username and password." }
      );
      if (!done) return;
      showToast(decision === "approve" ? "Refund approved." : "Refund rejected.");
      await load();
    } catch (err) {
      showToast(formatApiErrorMessage(err, "Could not record the decision."), "error");
    }
  }

  async function openProcess(row) {
    const options = await loadBillingOptions();
    const errorBox = el("div", { class: "error-box hidden" });
    const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
      errorBox,
      createFormField({
        id: "rp-mode", fieldName: "method_value", label: "Paid out by", type: "select", required: true, value: row.method_value,
        options: (options.payment_methods || []).map((m) => ({ value: m.value, label: m.label })),
      }),
      createFormField({ id: "rp-ref", fieldName: "reference", label: "Reference", rule: "short_text", help: "Needed for every mode except cash." }),
      el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: "Mark as paid out" })]),
    ]);
    const modal = openModal({ title: `Process ${row.code}`, body: form });
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      clearFormErrors(form, errorBox);
      if (!validateForm(form, errorBox)) return;
      try {
        await apiRequest(`/api/refunds/${row.id}/process`, {
          method: "POST",
          body: { method_value: form.querySelector("#rp-mode").value, reference: form.querySelector("#rp-ref").value.trim() || null },
        });
        modal.close();
        showToast("Refund paid out.");
        await load();
      } catch (err) {
        applyFormApiErrors(form, err, errorBox);
      }
    });
  }

  async function load() {
    renderLoading(listHost);
    try {
      const params = new URLSearchParams({ page: String(page), page_size: "25" });
      if (statusFilter) params.set("status", statusFilter);
      const data = await apiRequest(`/api/refunds?${params.toString()}`);
      clear(listHost);
      listHost.appendChild(
        createTable({
          columns: [
            { label: "Request", render: (r) => el("strong", { text: r.code }) },
            { label: "Patient", render: (r) => (r.patient ? `${r.patient.full_name} (${r.patient.code})` : "-") },
            { label: "From", render: (r) => `${r.source_type === "payment" ? "Receipt" : "Credit note"} ${r.source_code}` },
            { label: "Amount", render: (r) => moneyCell(r.amount_paise) },
            { label: "Mode", render: (r) => r.method_value },
            { label: "Reason", render: (r) => r.reason },
            { label: "Status", render: (r) => el("span", { class: `badge ${r.status === "processed" ? "badge-active" : r.status === "rejected" ? "badge-danger" : "badge-notice"}`, text: labelFor(REFUND_STATUS_LABELS, r.status) }) },
            {
              label: "",
              render: (r) =>
                el("div", { class: "inline-gap" }, [
                  r.status === "requested" ? el("button", { type: "button", class: "btn btn-sm", text: "Approve", onClick: () => decide(r, "approve") }) : null,
                  r.status === "requested" ? el("button", { type: "button", class: "btn btn-sm", text: "Reject", onClick: () => decide(r, "reject") }) : null,
                  r.status === "approved" && canCollect ? el("button", { type: "button", class: "btn btn-sm btn-primary", text: "Pay out", onClick: () => openProcess(r) }) : null,
                  r.status === "processed" ? el("button", { type: "button", class: "btn btn-sm", text: "Receipt", onClick: () => ctx.navigate({ route: `#/billing/refund/${r.id}/receipt`, params: {} }) }) : null,
                ]),
            },
          ],
          rows: data.items,
          emptyText: "No refunds match.",
        })
      );
      clear(pagerHost);
      const maxPage = Math.max(1, Math.ceil(data.total / data.page_size));
      pagerHost.append(
        el("span", { class: "muted-text", text: `Page ${data.page} of ${maxPage} (${data.total} refunds)` }),
        el("div", { class: "inline-gap" }, [
          el("button", { type: "button", class: "btn btn-sm", text: "Previous", disabled: page <= 1, onClick: () => { page -= 1; load(); } }),
          el("button", { type: "button", class: "btn btn-sm", text: "Next", disabled: page >= maxPage, onClick: () => { page += 1; load(); } }),
        ])
      );
    } catch (err) {
      renderError(listHost, formatApiErrorMessage(err, "Could not load refunds."), load);
    }
  }

  load();
}
