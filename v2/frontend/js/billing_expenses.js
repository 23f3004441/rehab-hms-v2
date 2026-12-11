/**
 * Expenses and Payables tabs (B-4). Totals, balances and ageing come from the server (v_expense_balance).
 * Approval uses the approver dialog when the signed-in user does not hold the approval key.
 */
import { apiRequest } from "./api.js";
import { formatDay, kpiCard, moneyCell } from "./billing_ui.js";
import { loadBillingOptions, modeOptions, rupeesText, withApprover } from "./billing_forms.js";
import { EXPENSE_KIND_LABELS, EXPENSE_STATUS_LABELS, PAYABLE_BUCKET_LABELS, labelFor } from "./labels.js";
import {
  clear,
  createFormField,
  createInput,
  createTable,
  el,
  formatApiErrorMessage,
  formatMoney,
  hasPermission,
  openModal,
  renderError,
  renderLoading,
  showToast,
} from "./ui.js";
import { applyFormApiErrors, clearFormErrors, validateControl, validateForm } from "./validate.js";

const APPROVAL = { codes: ["EXPENSE_APPROVAL_REQUIRED"], title: "Approver needed", message: "Someone who can approve expenses must enter their username and password." };

function post(url, body) {
  return apiRequest(url, { method: "POST", body });
}

function statusBadge(status) {
  const tone = status === "paid" ? "badge-active" : status === "cancelled" ? "badge-danger" : status === "draft" ? "badge-soft" : "badge-notice";
  return el("span", { class: `badge ${tone}`, text: labelFor(EXPENSE_STATUS_LABELS, status) });
}

function todayIso() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function exportLinks(report, query) {
  return ["csv", "xlsx"].map((f) => {
    const a = el("a", { class: "btn btn-sm", text: f === "csv" ? "Download CSV" : "Download Excel", href: `/api/exports/${report}?format=${f}&${query()}` });
    a.addEventListener("click", () => a.setAttribute("href", `/api/exports/${report}?format=${f}&${query()}`));
    return a;
  });
}

// ---------------------------------------------------------------- forms

export async function openExpenseForm(ctx, { expense = null, onDone }) {
  const cats = (await apiRequest("/api/expense-categories?include_inactive=false")).map((c) => ({ value: String(c.id), label: c.name }));
  let depts = [];
  try {
    depts = (await apiRequest("/api/receivables/filters")).departments.map((d) => ({ value: String(d.id), label: d.name }));
  } catch (err) {
    depts = [];
  }
  const errorBox = el("div", { class: "error-box hidden" });
  const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
    errorBox,
    el("div", { class: "form-grid" }, [
      createFormField({ id: "ex-date", fieldName: "expense_date", label: "Expense date", type: "date", required: true, value: expense ? expense.expense_date : todayIso() }),
      createFormField({ id: "ex-cat", fieldName: "category_id", label: "Category", type: "select", required: true, value: expense ? String(expense.category_id) : "", options: [{ value: "", label: "Choose a category" }].concat(cats) }),
      createFormField({ id: "ex-payee", fieldName: "payee_name", label: "Vendor or payee", rule: "short_text", required: true, value: expense ? expense.payee_name : "" }),
      createFormField({ id: "ex-amount", fieldName: "amount_rupees", label: "Amount (Rs.)", rule: "money_nonzero", required: true, value: expense ? rupeesText(expense.total_paise) : "" }),
      createFormField({ id: "ex-bill", fieldName: "bill_reference", label: "Bill or invoice number", rule: "short_text", value: expense?.bill_reference || "" }),
      createFormField({ id: "ex-due", fieldName: "due_date", label: "Due date (optional)", type: "date", value: expense?.due_date || "" }),
    ]),
    depts.length ? createFormField({ id: "ex-dept", fieldName: "department_id", label: "Department (optional)", type: "select", value: expense?.department_id ? String(expense.department_id) : "", options: [{ value: "", label: "None" }].concat(depts) }) : null,
    createFormField({ id: "ex-desc", fieldName: "description", label: "Description", type: "textarea", rule: "long_text", required: true, value: expense ? expense.description : "" }),
    el("div", { class: "muted", text: "Attachments for bills will be added in a later release." }),
    el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: expense ? "Save changes" : "Save as draft" })]),
  ]);
  const modal = openModal({ title: expense ? `Edit ${expense.code}` : "Add expense", body: form });
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    clearFormErrors(form, errorBox);
    if (!validateForm(form, errorBox)) return;
    const val = (id) => form.querySelector(id).value.trim();
    const body = {
      expense_date: val("#ex-date"), category_id: Number(val("#ex-cat")), payee_name: val("#ex-payee"), description: val("#ex-desc"), amount_rupees: val("#ex-amount"),
      bill_reference: val("#ex-bill") || null, due_date: val("#ex-due") || null, department_id: form.querySelector("#ex-dept") && val("#ex-dept") ? Number(val("#ex-dept")) : null,
    };
    try {
      await apiRequest(expense ? `/api/expenses/${expense.id}` : "/api/expenses", { method: expense ? "PUT" : "POST", body });
      modal.close();
      showToast(expense ? "Expense updated." : "Expense saved as a draft.");
      if (onDone) await onDone();
    } catch (err) {
      applyFormApiErrors(form, err, errorBox);
    }
  });
}

export async function openExpensePaymentForm(ctx, { expense, onDone }) {
  const options = await loadBillingOptions();
  const errorBox = el("div", { class: "error-box hidden" });
  const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
    el("p", { text: `${expense.code}, ${expense.payee_name}. Still owed: ${formatMoney(expense.outstanding_paise)}.` }),
    errorBox,
    createFormField({ id: "ep-amount", fieldName: "amount_rupees", label: "Amount paid (Rs.)", rule: "money_nonzero", required: true, value: rupeesText(expense.outstanding_paise) }),
    createFormField({ id: "ep-mode", fieldName: "method_value", label: "Payment mode", type: "select", required: true, options: modeOptions(options, "Choose a mode") }),
    createFormField({ id: "ep-ref", fieldName: "reference", label: "Reference", rule: "short_text", help: "Needed for every mode except cash." }),
    el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: "Record payment" })]),
  ]);
  const modal = openModal({ title: "Pay expense", body: form });
  let busy = false;
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (busy) return;
    clearFormErrors(form, errorBox);
    if (!validateForm(form, errorBox)) return;
    busy = true;
    try {
      await post(`/api/expenses/${expense.id}/payments`, {
        amount_rupees: form.querySelector("#ep-amount").value.trim(), method_value: form.querySelector("#ep-mode").value, reference: form.querySelector("#ep-ref").value.trim() || null,
      });
      modal.close();
      showToast("Payment recorded.");
      if (onDone) await onDone();
    } catch (err) {
      applyFormApiErrors(form, err, errorBox);
    } finally {
      busy = false;
    }
  });
}

function openCancelForm(ctx, { expense, onDone }) {
  const errorBox = el("div", { class: "error-box hidden" });
  const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
    el("p", { text: `Cancel ${expense.code}? A cancelled expense leaves every total and cannot be brought back. Enter it again if needed.` }),
    errorBox,
    createFormField({ id: "cx-reason", fieldName: "reason", label: "Reason", type: "textarea", rule: "reason_500", required: true }),
    el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: "Cancel expense" })]),
  ]);
  const modal = openModal({ title: "Cancel expense", body: form });
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    clearFormErrors(form, errorBox);
    if (!validateForm(form, errorBox)) return;
    const reason = form.querySelector("#cx-reason").value.trim();
    try {
      const done = await withApprover((approver) => post(`/api/expenses/${expense.id}/cancel`, { reason, approver }), APPROVAL);
      if (!done) return;
      modal.close();
      showToast("Expense cancelled.");
      if (onDone) await onDone();
    } catch (err) {
      applyFormApiErrors(form, err, errorBox);
    }
  });
}

async function approve(expense, onDone) {
  try {
    const done = await withApprover((approver) => post(`/api/expenses/${expense.id}/approve`, { approver }), APPROVAL);
    if (!done) return;
    showToast(`${expense.code} approved.`);
    if (onDone) await onDone();
  } catch (err) {
    showToast(formatApiErrorMessage(err, "Could not approve the expense."), "error");
  }
}

async function openDetail(expense) {
  const detail = await apiRequest(`/api/expenses/${expense.id}`);
  const rows = [
    ["Code", detail.code], ["Date", formatDay(detail.expense_date)], ["Category", detail.category], ["Vendor or payee", detail.payee_name], ["Description", detail.description],
    ["Bill number", detail.bill_reference || "-"], ["Due date", detail.due_date ? formatDay(detail.due_date) : "-"], ["Department", detail.department || "-"],
    ["Entered by", detail.entered_by || "-"], ["Approved by", detail.approved_by || "-"],
  ];
  const body = el("div", { class: "stack-gap" }, [
    el("div", { class: "inline-gap" }, [statusBadge(detail.display_status), el("span", { text: `Total ${formatMoney(detail.total_paise)}, paid ${formatMoney(detail.paid_paise)}, owed ${formatMoney(detail.outstanding_paise)}` })]),
    ...rows.map(([k, v]) => el("div", {}, [el("strong", { text: `${k}: ` }), String(v)])),
    detail.cancel_reason ? el("div", { class: "notice-box", text: `Cancelled: ${detail.cancel_reason}` }) : null,
    el("h3", { class: "section-heading", text: "Payments" }),
    createTable({
      columns: [
        { label: "Date", render: (p) => formatDay(p.business_date) }, { label: "Mode", render: (p) => p.method_value }, { label: "Reference", render: (p) => p.reference || "-" },
        { label: "Paid by", render: (p) => p.paid_by || "-" }, { label: "Amount", render: (p) => moneyCell(p.amount_paise) },
      ],
      rows: detail.payments, emptyText: "No payments yet.",
    }),
  ]);
  openModal({ title: `Expense ${detail.code}`, body });
}

export async function openCategories(ctx, onDone) {
  const host = el("div", { class: "stack-gap" });
  const modal = openModal({ title: "Expense categories", body: host, onClose: () => onDone && onDone() });
  const canEdit = hasPermission(ctx, "billing.expenses", "edit");
  async function draw() {
    const cats = await apiRequest("/api/expense-categories");
    clear(host);
    if (canEdit) {
      const errorBox = el("div", { class: "error-box hidden" });
      const kinds = Object.entries(EXPENSE_KIND_LABELS).map(([value, label]) => ({ value, label }));
      const form = el("form", { class: "inline-gap", novalidate: "novalidate" }, [
        errorBox,
        createFormField({ id: "cat-name", fieldName: "name", label: "New category", rule: "short_text", required: true }),
        createFormField({ id: "cat-kind", fieldName: "kind", label: "Type", type: "select", value: "other", options: kinds }),
        el("button", { type: "submit", class: "btn btn-primary", text: "Add category" }),
      ]);
      form.addEventListener("submit", async (ev) => {
        ev.preventDefault();
        clearFormErrors(form, errorBox);
        if (!validateForm(form, errorBox)) return;
        try {
          await post("/api/expense-categories", { name: form.querySelector("#cat-name").value.trim(), kind: form.querySelector("#cat-kind").value });
          showToast("Category added.");
          await draw();
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        }
      });
      host.appendChild(form);
    }
    host.appendChild(createTable({
      columns: [
        { label: "Category", render: (c) => c.name }, { label: "Type", render: (c) => labelFor(EXPENSE_KIND_LABELS, c.kind) },
        { label: "Status", render: (c) => (c.is_active ? "Active" : "Inactive") },
        { label: "", render: (c) => (canEdit ? el("button", { type: "button", class: "btn btn-sm", text: c.is_active ? "Deactivate" : "Activate", onClick: async () => { await post(`/api/expense-categories/${c.id}/${c.is_active ? "deactivate" : "activate"}`, {}); await draw(); } }) : "") },
      ],
      rows: cats, emptyText: "No categories yet.",
    }));
  }
  await draw();
  return modal;
}

// ---------------------------------------------------------------- expenses tab

export function renderExpensesTab(host, ctx) {
  const canEdit = hasPermission(ctx, "billing.expenses", "edit");
  const filters = { q: "", status: "", category_id: "", date_from: "", date_to: "" };
  let page = 1;
  const kpiHost = el("div", { class: "kpi-row" });
  const filterBar = el("div", { class: "toolbar-group" });
  const listHost = el("div");
  const toolbar = el("div", { class: "toolbar" }, [el("h2", { class: "section-heading", text: "Expenses" })]);
  clear(host);
  host.append(toolbar, kpiHost, filterBar, listHost);

  function query(extra = {}) {
    const p = new URLSearchParams();
    for (const [k, v] of Object.entries({ ...filters, ...extra })) if (v) p.set(k, v);
    return p.toString();
  }

  const reload = async () => load();

  async function drawToolbar() {
    const actions = el("div", { class: "inline-gap" });
    if (canEdit) actions.appendChild(el("button", { type: "button", class: "btn btn-primary", text: "Add expense", onClick: () => openExpenseForm(ctx, { onDone: reload }) }));
    actions.appendChild(el("button", { type: "button", class: "btn", text: "Categories", onClick: () => openCategories(ctx, drawFilters) }));
    actions.append(...exportLinks("expenses", () => query()));
    toolbar.appendChild(actions);
  }

  async function drawFilters() {
    const cats = await apiRequest("/api/expense-categories");
    const q = createInput({ type: "search", fieldName: "exp_q", rule: "search_query", placeholder: "Vendor, description, code or bill number" });
    const status = el("select", { class: "form-control", "aria-label": "Status" }, [el("option", { value: "", text: "All statuses" })].concat(Object.entries(EXPENSE_STATUS_LABELS).map(([v, l]) => el("option", { value: v, text: l }))));
    const cat = el("select", { class: "form-control", "aria-label": "Category" }, [el("option", { value: "", text: "All categories" })].concat(cats.map((c) => el("option", { value: String(c.id), text: c.name }))));
    const from = el("input", { type: "date", class: "form-control", "aria-label": "From date" });
    const to = el("input", { type: "date", class: "form-control", "aria-label": "To date" });
    clear(filterBar);
    filterBar.append(q, status, cat, from, to, el("button", {
      type: "button", class: "btn", text: "Apply filters",
      onClick: () => {
        if (!validateControl(q)) return;
        Object.assign(filters, { q: q.value.trim(), status: status.value, category_id: cat.value, date_from: from.value, date_to: to.value });
        page = 1;
        load();
      },
    }));
  }

  async function load() {
    renderLoading(listHost);
    try {
      const data = await apiRequest(`/api/expenses?${query({ page: String(page) })}`);
      clear(kpiHost);
      kpiHost.append(
        kpiCard({ label: "Total expenses", value: formatMoney(data.totals.total_paise), chip: "Ex" }),
        kpiCard({ label: "Paid", value: formatMoney(data.totals.paid_paise), chip: "Pd", tone: "kpi-chip-teal" }),
        kpiCard({ label: "Still owed", value: formatMoney(data.totals.outstanding_paise), chip: "Ow", tone: "kpi-chip-warn" })
      );
      clear(listHost);
      listHost.appendChild(createTable({
        columns: [
          { label: "Expense", render: (e) => el("button", { type: "button", class: "btn-link", text: e.code, onClick: () => openDetail(e) }) },
          { label: "Date", render: (e) => formatDay(e.expense_date) }, { label: "Category", render: (e) => e.category }, { label: "Vendor or payee", render: (e) => e.payee_name },
          { label: "Total", render: (e) => moneyCell(e.total_paise) }, { label: "Paid", render: (e) => moneyCell(e.paid_paise) }, { label: "Owed", render: (e) => moneyCell(e.outstanding_paise) },
          { label: "Status", render: (e) => statusBadge(e.display_status) },
          { label: "", render: (e) => rowActions(e) },
        ],
        rows: data.items, emptyText: "No expenses found.",
      }));
      const pages = Math.max(1, Math.ceil(data.total / data.page_size));
      listHost.appendChild(el("div", { class: "inline-gap" }, [
        el("button", { type: "button", class: "btn btn-sm", text: "Previous", disabled: page <= 1, onClick: () => { page -= 1; load(); } }),
        el("span", { text: `Page ${page} of ${pages} (${data.total} expenses)` }),
        el("button", { type: "button", class: "btn btn-sm", text: "Next", disabled: page >= pages, onClick: () => { page += 1; load(); } }),
      ]));
    } catch (err) {
      renderError(listHost, formatApiErrorMessage(err, "Could not load expenses."), load);
    }
  }

  function rowActions(e) {
    if (!canEdit) return "";
    const b = [];
    if (e.status === "draft") {
      b.push(el("button", { type: "button", class: "btn btn-sm", text: "Edit", onClick: () => openExpenseForm(ctx, { expense: e, onDone: reload }) }));
      b.push(el("button", { type: "button", class: "btn btn-sm btn-primary", text: "Approve", onClick: () => approve(e, reload) }));
    }
    if (e.status === "approved" && e.outstanding_paise > 0) b.push(el("button", { type: "button", class: "btn btn-sm btn-primary", text: "Pay", onClick: () => openExpensePaymentForm(ctx, { expense: e, onDone: reload }) }));
    if ((e.status === "draft" || e.status === "approved") && e.paid_paise === 0) b.push(el("button", { type: "button", class: "btn btn-sm", text: "Cancel", onClick: () => openCancelForm(ctx, { expense: e, onDone: reload }) }));
    return el("div", { class: "inline-gap" }, b);
  }

  drawToolbar();
  drawFilters();
  load();
}

// ---------------------------------------------------------------- payables tab

export function renderPayablesTab(host, ctx) {
  const canEdit = hasPermission(ctx, "billing.expenses", "edit");
  const filters = { q: "", status: "", category_id: "", bucket: "", date_from: "", date_to: "" };
  const kpiHost = el("div", { class: "kpi-row" });
  const filterBar = el("div", { class: "toolbar-group" });
  const listHost = el("div");
  const toolbar = el("div", { class: "toolbar" }, [el("h2", { class: "section-heading", text: "Payables and ageing" })]);
  clear(host);
  host.append(toolbar, kpiHost, filterBar, listHost);
  const query = () => {
    const p = new URLSearchParams();
    for (const [k, v] of Object.entries(filters)) if (v) p.set(k, v);
    return p.toString();
  };
  toolbar.appendChild(el("div", { class: "inline-gap" }, exportLinks("payables", query)));

  async function drawFilters() {
    const cats = await apiRequest("/api/expense-categories");
    const q = createInput({ type: "search", fieldName: "pay_q", rule: "search_query", placeholder: "Vendor, description or bill number" });
    const status = el("select", { class: "form-control", "aria-label": "Status" }, [el("option", { value: "", text: "Unpaid and part paid" }), el("option", { value: "approved", text: "Nothing paid yet" }), el("option", { value: "partly_paid", text: "Partly paid" })]);
    const cat = el("select", { class: "form-control", "aria-label": "Category" }, [el("option", { value: "", text: "All categories" })].concat(cats.map((c) => el("option", { value: String(c.id), text: c.name }))));
    const bucket = el("select", { class: "form-control", "aria-label": "Ageing" }, [el("option", { value: "", text: "All ages" })].concat(Object.entries(PAYABLE_BUCKET_LABELS).map(([v, l]) => el("option", { value: v, text: l }))));
    const from = el("input", { type: "date", class: "form-control", "aria-label": "Expense date from" });
    const to = el("input", { type: "date", class: "form-control", "aria-label": "Expense date to" });
    clear(filterBar);
    filterBar.append(q, status, cat, bucket, from, to, el("button", {
      type: "button", class: "btn", text: "Apply filters",
      onClick: () => {
        if (!validateControl(q)) return;
        Object.assign(filters, { q: q.value.trim(), status: status.value, category_id: cat.value, bucket: bucket.value, date_from: from.value, date_to: to.value });
        load();
      },
    }));
  }

  async function load() {
    renderLoading(listHost);
    try {
      const data = await apiRequest(`/api/payables?${query()}`);
      clear(kpiHost);
      kpiHost.append(kpiCard({ label: "Total payable", value: formatMoney(data.total_outstanding_paise), chip: "Rs", tone: "kpi-chip-warn" }));
      for (const b of data.buckets) kpiHost.append(kpiCard({ label: `${labelFor(PAYABLE_BUCKET_LABELS, b.bucket)} (${b.count})`, value: formatMoney(b.outstanding_paise), chip: b.bucket === "90+" ? "90+" : b.bucket === "not_due" ? "Nd" : b.bucket.slice(0, 2), tone: b.bucket === "not_due" || b.bucket === "0-30" ? "kpi-chip-teal" : "kpi-chip-warn" }));
      clear(listHost);
      listHost.appendChild(createTable({
        columns: [
          { label: "Expense", render: (e) => el("strong", { text: e.code }) }, { label: "Vendor or payee", render: (e) => e.payee_name }, { label: "Category", render: (e) => e.category },
          { label: "Bill number", render: (e) => e.bill_reference || "-" }, { label: "Due date", render: (e) => formatDay(e.due_date || e.expense_date) },
          { label: "Days past due", render: (e) => String(e.days_past_due) }, { label: "Ageing", render: (e) => labelFor(PAYABLE_BUCKET_LABELS, e.bucket) },
          { label: "Owed", render: (e) => moneyCell(e.outstanding_paise) },
          { label: "", render: (e) => (canEdit ? el("button", { type: "button", class: "btn btn-sm btn-primary", text: "Pay", onClick: () => openExpensePaymentForm(ctx, { expense: e, onDone: load }) }) : "") },
        ],
        rows: data.rows, emptyText: "Nothing is payable.",
      }));
    } catch (err) {
      renderError(listHost, formatApiErrorMessage(err, "Could not load payables."), load);
    }
  }

  drawFilters();
  load();
}
