/**
 * Receivables tab: outstanding invoices with ageing buckets, filters, CSV and follow-ups.
 * Every figure, including bucket totals, is computed by the server from the balance views.
 */
import { apiRequest } from "./api.js";
import { formatDay, kpiCard, moneyCell } from "./billing_ui.js";
import { AGEING_BUCKET_LABELS, FOLLOWUP_CHANNEL_LABELS, FOLLOWUP_STATUS_LABELS, labelFor } from "./labels.js";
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

export function renderReceivablesTab(host, ctx) {
  const canFollow = hasPermission(ctx, "billing.collect", "edit") || hasPermission(ctx, "billing.reconcile", "edit");
  const filters = { bucket: "", billed_to: "", department_id: "", q: "" };
  const kpiHost = el("div", { class: "kpi-row" });
  const listHost = el("div");
  const worklistHost = el("div", { class: "two-col" });
  const filterBar = el("div", { class: "toolbar-group" });
  clear(host);
  host.append(el("div", { class: "toolbar" }, [el("h2", { class: "section-heading", text: "Receivables and ageing" })]), kpiHost, filterBar, listHost, worklistHost);

  function query(extra = {}) {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries({ ...filters, ...extra })) if (v) params.set(k, v);
    return params.toString();
  }

  async function drawFilters() {
    const meta = await apiRequest("/api/receivables/filters");
    const q = createInput({ type: "search", fieldName: "recv_q", rule: "search_query", placeholder: "Patient, invoice or corporate account" });
    const bucket = el("select", { class: "form-control", "aria-label": "Ageing" }, [el("option", { value: "", text: "All ages" })].concat(meta.buckets.map((b) => el("option", { value: b, text: labelFor(AGEING_BUCKET_LABELS, b) }))));
    const billed = el("select", { class: "form-control", "aria-label": "Billed to" }, [
      el("option", { value: "", text: "Patients and corporate" }),
      el("option", { value: "patient", text: "Patients only" }),
      el("option", { value: "corporate", text: "Corporate only" }),
    ]);
    const dept = el("select", { class: "form-control", "aria-label": "Department" }, [el("option", { value: "", text: "All departments" })].concat(meta.departments.map((d) => el("option", { value: String(d.id), text: d.name }))));
    clear(filterBar);
    filterBar.append(
      q, bucket, billed, dept,
      el("button", {
        type: "button", class: "btn", text: "Apply filters",
        onClick: () => {
          if (!validateControl(q)) return;
          Object.assign(filters, { q: q.value.trim(), bucket: bucket.value, billed_to: billed.value, department_id: dept.value });
          load();
        },
      }),
      el("a", { class: "btn", text: "Download CSV", href: `/api/receivables?${query({ format: "csv" })}`, download: "receivables.csv" })
    );
    filterBar.lastChild.addEventListener("click", () => {
      filterBar.lastChild.setAttribute("href", `/api/receivables?${query({ format: "csv" })}`);
    });
  }

  async function load() {
    renderLoading(listHost);
    try {
      const data = await apiRequest(`/api/receivables?${query()}`);
      clear(kpiHost);
      kpiHost.append(kpiCard({ label: "Total outstanding", value: formatMoney(data.total_outstanding_paise), chip: "Rs", tone: "kpi-chip-warn" }));
      for (const b of data.buckets) {
        kpiHost.append(kpiCard({ label: `${labelFor(AGEING_BUCKET_LABELS, b.bucket)} (${b.count})`, value: formatMoney(b.balance_paise), chip: b.bucket === "90+" ? "90+" : b.bucket.split("-")[0] }));
      }
      clear(listHost);
      listHost.appendChild(
        createTable({
          columns: [
            { label: "Invoice", render: (r) => el("strong", { text: r.invoice_code }) },
            { label: "Patient", render: (r) => `${r.patient_name} (${r.patient_code})` },
            { label: "Billed to", render: (r) => r.corporate_name || "Patient" },
            { label: "Due date", render: (r) => formatDay(r.due_date) },
            { label: "Days overdue", render: (r) => String(r.days_past_due) },
            { label: "Ageing", render: (r) => labelFor(AGEING_BUCKET_LABELS, r.bucket) },
            { label: "Balance", render: (r) => moneyCell(r.balance_paise) },
            { label: "Last follow-up", render: (r) => (r.last_followup ? `${labelFor(FOLLOWUP_STATUS_LABELS, r.last_followup.status)}, ${formatDay(r.last_followup.at)}` : "None") },
            {
              label: "",
              render: (r) =>
                el("div", { class: "inline-gap" }, [
                  el("button", { type: "button", class: "btn btn-sm", text: "Follow-up", onClick: () => openFollowups(r) }),
                  el("button", { type: "button", class: "btn btn-sm", text: "Invoice", onClick: () => ctx.navigate({ route: `#/billing/invoice/${r.invoice_id}`, params: {} }) }),
                ]),
            },
          ],
          rows: data.rows.map((r) => ({ ...r, id: r.invoice_id })),
          emptyText: "Nothing is outstanding.",
        })
      );
      loadWorklists();
    } catch (err) {
      renderError(listHost, formatApiErrorMessage(err, "Could not load receivables."), load);
    }
  }

  async function loadWorklists() {
    try {
      const w = await apiRequest("/api/receivables/worklists");
      clear(worklistHost);
      const card = (title, rows, empty) =>
        el("div", { class: "card stack-gap" }, [
          el("h3", { class: "section-heading", text: `${title} (${rows.length})` }),
          createTable({
            columns: [
              { label: "Invoice", render: (r) => r.invoice_code },
              { label: "Patient", render: (r) => r.patient_name },
              { label: "Balance", render: (r) => moneyCell(r.balance_paise) },
              { label: "", render: (r) => el("button", { type: "button", class: "btn btn-sm", text: "Open", onClick: () => openFollowups(r) }) },
            ],
            rows: rows.map((r) => ({ ...r, id: r.invoice_id })),
            emptyText: empty,
          }),
        ]);
      worklistHost.append(
        card("Follow-ups overdue", w.overdue, "No follow-ups are overdue."),
        card("Promised to pay today", w.promised_today, "No promises are due today."),
        card("Broken promises", w.broken_promises, "No promises were missed.")
      );
    } catch (err) {
      clear(worklistHost);
      worklistHost.appendChild(el("div", { class: "muted-text", text: formatApiErrorMessage(err, "Could not load worklists.") }));
    }
  }

  async function openFollowups(row) {
    const body = el("div", { class: "stack-gap" });
    const modal = openModal({ title: `Follow-up: ${row.invoice_code}`, body });
    async function refresh() {
      clear(body);
      renderLoading(body);
      try {
        const history = await apiRequest(`/api/receivables/invoices/${row.invoice_id}/followups`);
        clear(body);
        body.append(
          el("div", { class: "muted-text", text: `${row.patient_name}. Balance ${formatMoney(row.balance_paise)}, ${row.days_past_due} days past due.` }),
          createTable({
            columns: [
              { label: "When", render: (r) => formatDay(r.at) },
              { label: "How", render: (r) => labelFor(FOLLOWUP_CHANNEL_LABELS, r.channel) },
              { label: "Outcome", render: (r) => r.outcome },
              { label: "Status", render: (r) => labelFor(FOLLOWUP_STATUS_LABELS, r.status) },
              { label: "Promise", render: (r) => (r.promised_on ? `${formatDay(r.promised_on)}, ${formatMoney(r.promised_paise)}` : "-") },
              { label: "Next", render: (r) => formatDay(r.next_followup_on) },
              { label: "By", render: (r) => r.by || "-" },
            ],
            rows: history,
            emptyText: "No follow-ups yet.",
          }),
          canFollow ? form() : null
        );
      } catch (err) {
        renderError(body, formatApiErrorMessage(err, "Could not load follow-ups."), refresh);
      }
    }
    function form() {
      const errorBox = el("div", { class: "error-box hidden" });
      const f = el("form", { class: "stack-gap soft-panel", novalidate: "novalidate" }, [
        el("div", { class: "section-heading", text: "Log a follow-up" }),
        errorBox,
        el("div", { class: "two-col" }, [
          createFormField({ id: "fu-channel", fieldName: "channel", label: "How", type: "select", required: true, options: Object.entries(FOLLOWUP_CHANNEL_LABELS).map(([value, label]) => ({ value, label })) }),
          createFormField({ id: "fu-status", fieldName: "status", label: "Result", type: "select", required: true, options: Object.entries(FOLLOWUP_STATUS_LABELS).map(([value, label]) => ({ value, label })) }),
          createFormField({ id: "fu-promised-on", fieldName: "promised_on", label: "Promised date (if promised)", type: "date", rule: "due_date" }),
          createFormField({ id: "fu-promised", fieldName: "promised_rupees", label: "Promised amount (Rs.)", rule: "money" }),
          createFormField({ id: "fu-next", fieldName: "next_followup_on", label: "Next follow-up on", type: "date", rule: "due_date" }),
        ]),
        createFormField({ id: "fu-outcome", fieldName: "outcome", label: "What happened", type: "textarea", required: true, rule: "reason_short" }),
        el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: "Save follow-up" })]),
      ]);
      f.addEventListener("submit", async (ev) => {
        ev.preventDefault();
        clearFormErrors(f, errorBox);
        if (!validateForm(f, errorBox)) return;
        const val = (id) => f.querySelector(id).value.trim();
        const promised = val("#fu-status") === "promised";
        try {
          await apiRequest("/api/receivables/followups", {
            method: "POST",
            body: {
              invoice_id: row.invoice_id, channel: val("#fu-channel"), status: val("#fu-status"), outcome: val("#fu-outcome"),
              promised_on: promised ? val("#fu-promised-on") || null : null,
              promised_rupees: promised ? val("#fu-promised") || null : null,
              next_followup_on: val("#fu-next") || null,
            },
          });
          showToast("Follow-up saved.");
          await refresh();
          await load();
        } catch (err) {
          applyFormApiErrors(f, err, errorBox);
        }
      });
      return f;
    }
    await refresh();
    return modal;
  }

  drawFilters().then(load);
}
