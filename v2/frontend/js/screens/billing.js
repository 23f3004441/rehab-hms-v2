import { apiRequest } from "../api.js";
import { formatDay, kpiCard, moneyCell, openApproverDialog, statusBadge, totalsBox } from "../billing_ui.js";
import { renderServicesTab } from "../billing_services.js";
import { accountKpis, buildRegistrationFeeCard, openRecordPaymentModal } from "../billing_forms.js";
import { renderPaymentsTab, renderRefundsTab } from "../billing_payments.js";
import { renderPackagesTab } from "../billing_packages.js";
import { renderReceivablesTab } from "../billing_receivables.js";
import { renderCorporateTab } from "../billing_corporate.js";
import { renderDashboardTab } from "../billing_dashboard.js";
import { renderExpensesTab, renderPayablesTab } from "../billing_expenses.js";
import { renderDayCloseTab } from "../billing_dayclose.js";
import { BILL_SOURCE_LABELS, REGISTRATION_FEE_LABELS, INVOICE_STATUS_LABELS, RATE_SCOPE_LABELS, labelFor } from "../labels.js";
import {
  clear,
  createFormField,
  createInput,
  createTable,
  el,
  formatApiErrorMessage,
  formatMoney,
  hasPermission,
  renderError,
  renderLoading,
  showToast,
} from "../ui.js";
import { clearFormErrors, validateControl, validateForm } from "../validate.js";

export const screenMeta = {
  id: "Billing",
  sidebarGroup: "Billing",
  label: "Billing",
  route: "#/billing",
  permission: null,
  isDefaultForGroup: true,
};

const VIEW_KEYS = ["billing.view", "billing.collect", "billing.catalogue", "billing.reconcile"];

export function render(container, ctx) {
  const canView = VIEW_KEYS.some((k) => hasPermission(ctx, k, "view"));
  const canCollect = hasPermission(ctx, "billing.collect", "edit");
  const canCatalogue = hasPermission(ctx, "billing.catalogue", "view") || hasPermission(ctx, "admin", "view");

  const tabs = [];
  if (hasPermission(ctx, "billing.view", "view")) tabs.push("Dashboard");
  if (canView) tabs.push("Invoices", "Payments", "Refunds", "Packages", "Receivables", "Corporate");
  if (hasPermission(ctx, "billing.expenses", "view")) tabs.push("Expenses", "Payables");
  if (hasPermission(ctx, "billing.reconcile", "view")) tabs.push("Day close");
  if (canCollect) tabs.push("Patient billing");
  if (canCatalogue) tabs.push("Services and rates");
  let activeTab = ctx.billingTab && tabs.includes(ctx.billingTab) ? ctx.billingTab : tabs[0];

  clear(container);
  container.appendChild(el("div", { class: "page-header" }, [el("h1", { class: "page-title", text: "Billing" })]));
  if (tabs.length === 0) {
    container.appendChild(el("div", { class: "card empty-state", text: "You do not have access to billing." }));
    return;
  }
  const tabBar = el("div", { class: "tab-bar" });
  const bodyHost = el("div");
  container.append(tabBar, bodyHost);

  function drawTabs() {
    clear(tabBar);
    for (const name of tabs) {
      tabBar.appendChild(
        el("button", {
          type: "button",
          class: `tab-btn ${activeTab === name ? "active" : ""}`,
          text: name,
          onClick: () => {
            activeTab = name;
            ctx.billingTab = name;
            drawTabs();
            drawBody();
          },
        })
      );
    }
  }

  function drawBody() {
    clear(bodyHost);
    if (activeTab === "Dashboard") renderDashboardTab(bodyHost, ctx, (name) => { if (tabs.includes(name)) { activeTab = name; ctx.billingTab = name; drawTabs(); drawBody(); } });
    else if (activeTab === "Expenses") renderExpensesTab(bodyHost, ctx);
    else if (activeTab === "Payables") renderPayablesTab(bodyHost, ctx);
    else if (activeTab === "Day close") renderDayCloseTab(bodyHost, ctx);
    else if (activeTab === "Invoices") renderInvoicesTab(bodyHost, ctx);
    else if (activeTab === "Payments") renderPaymentsTab(bodyHost, ctx);
    else if (activeTab === "Refunds") renderRefundsTab(bodyHost, ctx);
    else if (activeTab === "Packages") renderPackagesTab(bodyHost, ctx);
    else if (activeTab === "Receivables") renderReceivablesTab(bodyHost, ctx);
    else if (activeTab === "Corporate") renderCorporateTab(bodyHost, ctx);
    else if (activeTab === "Patient billing") renderPatientBillingTab(bodyHost, ctx, () => {
      activeTab = "Invoices";
      ctx.billingTab = "Invoices";
      drawTabs();
      drawBody();
    });
    else renderServicesTab(bodyHost, ctx);
  }

  drawTabs();
  drawBody();
}

// ---------------------------------------------------------------- Invoices tab

function renderInvoicesTab(host, ctx) {
  let page = 1;
  let statusFilter = "";
  let query = "";
  const kpiHost = el("div", { class: "kpi-row" });
  const listHost = el("div");
  const pagerHost = el("div", { class: "toolbar" });

  const searchIn = createInput({
    type: "search",
    fieldName: "q",
    rule: "search_query",
    placeholder: "Search invoice, patient name or code",
    onKeydown: (ev) => {
      if (ev.key === "Enter") {
        query = searchIn.value.trim();
        page = 1;
        loadList();
      }
    },
  });
  const statusSel = el(
    "select",
    {
      class: "form-control",
      "aria-label": "Filter by status",
      onChange: (ev) => {
        statusFilter = ev.target.value;
        page = 1;
        loadList();
      },
    },
    [el("option", { value: "", text: "All invoices" })].concat(
      Object.entries(INVOICE_STATUS_LABELS).map(([value, label]) => el("option", { value, text: label }))
    )
  );
  const searchBtn = el("button", {
    type: "button",
    class: "btn",
    text: "Search",
    onClick: () => {
      query = searchIn.value.trim();
      page = 1;
      loadList();
    },
  });

  clear(host);
  host.append(
    kpiHost,
    el("div", { class: "toolbar" }, [el("div", { class: "toolbar-group" }, [searchIn, searchBtn, statusSel])]),
    listHost,
    pagerHost
  );

  async function loadKpis() {
    try {
      const s = await apiRequest("/api/billing/summary");
      clear(kpiHost);
      kpiHost.append(
        kpiCard({ label: "Invoiced today", value: formatMoney(s.invoiced_today_paise), chip: "In" }),
        kpiCard({ label: "Outstanding", value: formatMoney(s.outstanding_paise), chip: "Due", tone: "kpi-chip-warn" }),
        kpiCard({ label: "Invoices with balance", value: String(s.outstanding_invoices), chip: "No", tone: "kpi-chip-teal" }),
        kpiCard({ label: "Draft invoices", value: String(s.draft_invoices), chip: "Dr" })
      );
    } catch (err) {
      clear(kpiHost);
      kpiHost.appendChild(el("div", { class: "muted-text", text: formatApiErrorMessage(err, "Could not load the summary.") }));
    }
  }

  async function loadList() {
    renderLoading(listHost);
    try {
      const params = new URLSearchParams({ page: String(page), page_size: "25" });
      if (statusFilter) params.set("status", statusFilter);
      if (query) params.set("q", query);
      const data = await apiRequest(`/api/invoices?${params.toString()}`);
      clear(listHost);
      listHost.appendChild(
        createTable({
          columns: [
            { label: "Invoice", render: (r) => el("strong", { text: r.code }) },
            { label: "Patient", render: (r) => `${r.patient_name} (${r.patient_code})` },
            { label: "Date", render: (r) => formatDay(r.invoice_date) },
            { label: "Due", render: (r) => formatDay(r.due_date) },
            { label: "Total", render: (r) => moneyCell(r.total_paise) },
            { label: "Balance", render: (r) => moneyCell(r.balance_paise) },
            { label: "Status", render: (r) => statusBadge(r.payment_status) },
          ],
          rows: data.items,
          emptyText: "No invoices match.",
          onRowClick: (row) => ctx.navigate({ route: `#/billing/invoice/${row.id}`, params: {} }),
        })
      );
      clear(pagerHost);
      const maxPage = Math.max(1, Math.ceil(data.total / data.page_size));
      pagerHost.append(
        el("span", { class: "muted-text", text: `Page ${data.page} of ${maxPage} (${data.total} invoices)` }),
        el("div", { class: "inline-gap" }, [
          el("button", { type: "button", class: "btn btn-sm", text: "Previous", disabled: page <= 1, onClick: () => { page -= 1; loadList(); } }),
          el("button", { type: "button", class: "btn btn-sm", text: "Next", disabled: page >= maxPage, onClick: () => { page += 1; loadList(); } }),
        ])
      );
    } catch (err) {
      renderError(listHost, formatApiErrorMessage(err, "Could not load invoices."), loadList);
    }
  }

  loadKpis();
  loadList();
}

// ---------------------------------------------------------------- Patient billing tab

function renderPatientBillingTab(host, ctx, onCreated) {
  let options = null;
  let patient = null;
  let billable = null;
  let account = null;
  let preview = null;
  let feeHost = null;
  const selected = new Map(); // key -> {discount form state}

  const searchHost = el("div");
  const bodyHost = el("div", { class: "stack-gap" });
  clear(host);
  host.append(searchHost, bodyHost);

  const searchIn = createInput({
    type: "search",
    fieldName: "patient_q",
    rule: "search_query",
    placeholder: "Search patient by name, code or phone",
    onKeydown: (ev) => {
      if (ev.key === "Enter") runSearch();
    },
  });
  const resultsHost = el("div", { class: "stack-gap" });
  searchHost.append(
    el("div", { class: "toolbar" }, [
      el("div", { class: "toolbar-group" }, [searchIn, el("button", { type: "button", class: "btn", text: "Search", onClick: runSearch })]),
    ]),
    resultsHost
  );

  async function runSearch() {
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
          el(
            "button",
            { type: "button", class: "split-list-btn", onClick: () => choosePatient(p) },
            [el("span", { text: `${p.full_name} (${p.code})` }), el("span", { class: "muted-text", text: `${p.age}y | ${p.masked_phone}` })]
          )
        );
      }
    } catch (err) {
      clear(resultsHost);
      resultsHost.appendChild(el("div", { class: "error-box", text: formatApiErrorMessage(err, "Search failed.") }));
    }
  }

  async function choosePatient(p) {
    patient = p;
    clear(resultsHost);
    selected.clear();
    preview = null;
    await reload();
  }

  async function reload() {
    renderLoading(bodyHost);
    try {
      if (!options) options = await apiRequest("/api/billing/options");
      [billable, account] = await Promise.all([
        apiRequest(`/api/billing/patients/${patient.id}/billable-items`),
        apiRequest(`/api/billing/patients/${patient.id}/account`),
      ]);
      draw();
    } catch (err) {
      renderError(bodyHost, formatApiErrorMessage(err, "Could not load billing for this patient."), reload);
    }
  }

  function draw() {
    clear(bodyHost);
    bodyHost.appendChild(
      el("div", { class: "card" }, [
        el("div", { class: "toolbar" }, [
          el("h2", { class: "section-heading", text: `${patient.full_name} (${patient.code})` }),
          el("div", { class: "inline-gap" }, [
            el("button", { type: "button", class: "btn btn-sm", text: "Record payment", onClick: () => openRecordPaymentModal(ctx, { patient, onDone: reload }) }),
            el("button", { type: "button", class: "btn btn-sm", text: "Account and statement", onClick: () => ctx.navigate({ route: `#/billing/patient/${patient.id}`, params: {} }) }),
          ]),
        ]),
        accountKpis(account),
      ])
    );
    feeHost = el("div");
    bodyHost.appendChild(feeHost);
    buildRegistrationFeeCard(ctx, { patient, onChange: reload }).then((card) => feeHost.appendChild(card));
    if (account.draft_invoices > 0) {
      bodyHost.appendChild(el("div", { class: "notice-box", text: `This patient has ${account.draft_invoices} draft invoice(s). Open them from the Invoices tab.` }));
    }
    if (billable.missing_service.length > 0) {
      bodyHost.appendChild(
        el("div", { class: "notice-box", text: "Some completed visits cannot be billed because no price is set for their service. Ask an administrator to add the service." })
      );
    }
    if (billable.items.length === 0) {
      bodyHost.appendChild(el("div", { class: "card empty-state", text: "Nothing to bill yet. Items appear after the patient has arrived for a visit." }));
      return;
    }
    const rows = billable.items.map((item) => itemRow(item));
    bodyHost.appendChild(el("div", { class: "card stack-gap" }, [el("h2", { class: "section-heading", text: "Billable items" }), ...rows]));
    bodyHost.appendChild(actionBar());
    if (preview) bodyHost.appendChild(previewCard());
  }

  function itemRow(item) {
    const state = selected.get(item.key);
    const checked = Boolean(state);
    const box = el("input", {
      type: "checkbox",
      id: `bill-${item.key}`,
      checked,
      onChange: (ev) => {
        if (ev.target.checked) selected.set(item.key, { item, discountType: "", value: "", reason: "" });
        else selected.delete(item.key);
        preview = null;
        draw();
      },
    });
    const head = el("label", { class: "checkbox-row", for: `bill-${item.key}` }, [
      box,
      el("span", { text: `${labelFor(BILL_SOURCE_LABELS, item.source_type)}: ${item.description}` }),
      el("span", { class: "muted-text", text: `${formatDay(item.service_date)} | ${labelFor(RATE_SCOPE_LABELS, item.rate_source)}` }),
      moneyCell(item.unit_price_paise),
    ]);
    const parts = [head];
    if (checked) parts.push(discountControls(state));
    return el("div", { class: "soft-panel stack-gap" }, parts);
  }

  function discountControls(state) {
    const typeSel = createFormField({
      id: `disc-type-${state.item.key}`,
      label: "Discount",
      type: "select",
      value: state.discountType,
      options: [
        { value: "", label: "No discount" },
        { value: "percent", label: "Percent" },
        { value: "fixed", label: "Fixed amount" },
      ],
    });
    typeSel.querySelector("select").addEventListener("change", (ev) => {
      state.discountType = ev.target.value;
      preview = null;
      draw();
    });
    const out = [typeSel];
    if (state.discountType) {
      const isPercent = state.discountType === "percent";
      const valueField = createFormField({
        id: `disc-value-${state.item.key}`,
        fieldName: "discount_value",
        label: isPercent ? "Discount percent" : "Discount amount (Rs.)",
        value: state.value,
        required: true,
        rule: isPercent ? "billing_discount_percent" : "money_nonzero",
      });
      valueField.querySelector("input").addEventListener("input", (ev) => {
        state.value = ev.target.value;
        preview = null;
      });
      const reasonField = createFormField({
        id: `disc-reason-${state.item.key}`,
        fieldName: "discount_reason",
        label: "Reason",
        type: "select",
        required: true,
        value: state.reason,
        options: [{ value: "", label: "Choose a reason" }].concat(options.discount_reasons.map((r) => ({ value: r.value, label: r.label }))),
      });
      reasonField.querySelector("select").addEventListener("change", (ev) => {
        state.reason = ev.target.value;
        preview = null;
      });
      out.push(valueField, reasonField);
    }
    return el("div", { class: "two-col" }, out);
  }

  function buildItems() {
    return Array.from(selected.values()).map((s) => {
      const body = { source_type: s.item.source_type, source_id: s.item.source_id };
      if (s.discountType) {
        body.discount = { type: s.discountType, reason_value: s.reason };
        if (s.discountType === "percent") body.discount.percent = s.value;
        else body.discount.amount_rupees = s.value;
      }
      return body;
    });
  }

  function actionBar() {
    const errorBox = el("div", { class: "error-box hidden", id: "bill-error" });
    const run = async (kind) => {
      errorBox.classList.add("hidden");
      if (selected.size === 0) {
        errorBox.textContent = "Tick at least one item to bill.";
        errorBox.classList.remove("hidden");
        return;
      }
      if (!validateForm(bodyHost, errorBox)) return;
      const payload = { patient_id: patient.id, items: buildItems() };
      try {
        if (kind === "preview") {
          preview = await apiRequest("/api/invoices/preview", { method: "POST", body: payload });
          draw();
          return;
        }
        await createDraft(payload);
      } catch (err) {
        errorBox.textContent = formatApiErrorMessage(err, "Could not complete this step.");
        errorBox.classList.remove("hidden");
      }
    };
    return el("div", { class: "stack-gap" }, [
      errorBox,
      el("div", { class: "inline-gap" }, [
        el("button", { type: "button", class: "btn", text: "Preview invoice", onClick: () => run("preview") }),
        el("button", { type: "button", class: "btn btn-primary", text: "Create draft invoice", onClick: () => run("create") }),
      ]),
    ]);
  }

  async function createDraft(payload) {
    try {
      const inv = await apiRequest("/api/invoices", { method: "POST", body: payload });
      showToast(`Draft invoice ${inv.code} created.`);
      ctx.navigate({ route: `#/billing/invoice/${inv.id}`, params: {} });
    } catch (err) {
      if (err.code === "DISCOUNT_APPROVAL_REQUIRED") {
        const approver = await openApproverDialog({
          title: "Discount approval",
          message: "This discount needs approval. An approver must enter their username and password.",
        });
        if (!approver) return;
        const inv = await apiRequest("/api/invoices", { method: "POST", body: { ...payload, approver } });
        showToast(`Draft invoice ${inv.code} created.`);
        ctx.navigate({ route: `#/billing/invoice/${inv.id}`, params: {} });
        return;
      }
      if (err.code === "ITEM_NOT_BILLABLE") {
        selected.clear();
        preview = null;
        await reload();
      }
      throw err;
    }
  }

  function previewCard() {
    const t = preview.totals;
    return el("div", { class: "card stack-gap" }, [
      el("h2", { class: "section-heading", text: "Invoice preview" }),
      preview.approval.required
        ? el("div", {
            class: "notice-box",
            text: preview.approval.can_self_approve
              ? "A discount needs approval. You can approve it yourself."
              : "A discount needs approval. An approver will be asked to confirm when you create the invoice.",
          })
        : null,
      createTable({
        columns: [
          { label: "Item", render: (r) => r.description },
          { label: "Price", render: (r) => moneyCell(r.gross_paise) },
          { label: "Discount", render: (r) => moneyCell(r.discount_paise) },
          { label: "Tax", render: (r) => moneyCell(r.tax_paise) },
          { label: "Line total", render: (r) => moneyCell(r.line_total_paise) },
        ],
        rows: preview.lines.map((l, i) => ({ ...l, id: i })),
      }),
      totalsBox(t),
    ]);
  }

  if (ctx.billingPatient) {
    const p = ctx.billingPatient;
    ctx.billingPatient = null;
    choosePatient(p);
  }
  void onCreated;
}
