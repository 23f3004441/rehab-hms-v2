import { apiRequest } from "../api.js";
import {
  clear,
  createInput,
  createTable,
  el,
  renderError,
  renderLoading,
} from "../ui.js";

const TABS = [
  "Revenue & Collections",
  "Operations & Appointments",
  "Pharmacy & Stock",
  "Lab & Staff HR",
];

function csvEscape(v) {
  const s = v === null || v === undefined ? "" : String(v);
  if (s.includes(",") || s.includes('"') || s.includes("\n")) {
    return `"${s.replaceAll('"', '""')}"`;
  }
  return s;
}

function downloadCsv(filename, headers, rows) {
  const lines = [headers.map(csvEscape).join(",")];
  for (const row of rows) {
    lines.push(row.map(csvEscape).join(","));
  }
  const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

function defaultRange() {
  const to = new Date();
  const from = new Date(to);
  from.setDate(from.getDate() - 29);
  return {
    dateFrom: from.toISOString().slice(0, 10),
    dateTo: to.toISOString().slice(0, 10),
  };
}

function kpiStrip(items) {
  return el(
    "div",
    { class: "kpi-grid" },
    items.map((item) =>
      el("div", { class: `kpi-tile${item.tone ? ` kpi-tile-${item.tone}` : ""}` }, [
        el("span", { class: "kpi-label", text: item.label }),
        el("strong", { class: "kpi-value", text: item.value }),
        item.sub ? el("span", { class: "kpi-sub", text: item.sub }) : null,
      ])
    )
  );
}

export function renderReportsScreen(container, ctx) {
  clear(container);
  let activeTab = ctx.reportsTab && TABS.includes(ctx.reportsTab) ? ctx.reportsTab : TABS[0];
  const initRange = defaultRange();
  let dateFrom = initRange.dateFrom;
  let dateTo = initRange.dateTo;

  const fromInput = createInput({ type: "date", value: dateFrom });
  const toInput = createInput({ type: "date", value: dateTo });

  const tabBar = el("div", { class: "tab-bar", role: "tablist" });
  const body = el("div", { class: "stack-gap" });

  const filterBar = el("div", { class: "filter-bar" }, [
    el("div", { class: "filter-field" }, [el("label", { text: "From date" }), fromInput]),
    el("div", { class: "filter-field" }, [el("label", { text: "To date" }), toInput]),
    el("button", {
      type: "button",
      class: "btn btn-primary",
      text: "Apply range",
      onClick: () => {
        if (fromInput.value) dateFrom = fromInput.value;
        if (toInput.value) dateTo = toInput.value;
        renderActiveTab();
      },
    }),
  ]);

  container.append(
    el("div", { class: "page-header" }, [
      el("div", {}, [
        el("h1", { class: "page-title", text: "Branch Reports" }),
        el("p", {
          class: "muted-text",
          text: `Live operational and financial metrics for ${ctx.me.branch_name}.`,
        }),
      ]),
    ]),
    tabBar,
    el("div", { class: "card" }, [filterBar]),
    body
  );

  function renderTabs() {
    clear(tabBar);
    for (const label of TABS) {
      tabBar.appendChild(
        el("button", {
          type: "button",
          class: `tab-btn${activeTab === label ? " active" : ""}`,
          text: label,
          onClick: () => {
            activeTab = label;
            renderTabs();
            renderActiveTab();
          },
        })
      );
    }
  }

  function qs() {
    return `?date_from=${encodeURIComponent(dateFrom)}&date_to=${encodeURIComponent(dateTo)}`;
  }

  async function renderRevenueTab() {
    renderLoading(body, "Loading revenue report...");
    try {
      const data = await apiRequest(`/api/reports/revenue${qs()}`);
      clear(body);
      body.append(
        kpiStrip([
          { label: "Total Invoiced", value: `Rs. ${data.total_invoiced_rupees}`, sub: `${data.date_from} to ${data.date_to}`, tone: "soft" },
          { label: "Total Collected", value: `Rs. ${data.total_collected_rupees}`, sub: `Advance receipts: Rs. ${data.total_advance_rupees}`, tone: "success" },
          { label: "Refunded", value: `Rs. ${data.total_refunded_rupees}`, sub: `Net collected: Rs. ${data.net_collected_rupees}`, tone: "notice" },
          { label: "Outstanding Dues", value: `Rs. ${data.outstanding_dues_rupees}`, sub: `Advance held: Rs. ${data.advance_held_rupees}` },
          { label: "Waived", value: `Rs. ${data.waived_rupees}`, sub: "Approved dues waivers" },
        ]),
        el("section", { class: "card stack-gap" }, [
          el("div", { class: "toolbar" }, [
            el("h2", { class: "section-heading", text: "Collections by payment mode" }),
            el("button", {
              type: "button",
              class: "btn btn-secondary",
              text: "Export CSV",
              onClick: () =>
                downloadCsv(
                  `revenue-by-mode-${data.date_from}-to-${data.date_to}.csv`,
                  ["Mode", "Transactions", "Collected (Rs.)", "Refunded (Rs.)", "Net (Rs.)"],
                  (data.by_mode || []).map((r) => [
                    r.method_value,
                    r.tx_count,
                    r.collected_rupees,
                    r.refunded_rupees,
                    r.net_rupees,
                  ])
                ),
            }),
          ]),
          createTable({
            columns: [
              { label: "Payment mode", render: (r) => r.method_value },
              { label: "Tx count", render: (r) => String(r.tx_count) },
              { label: "Collected (Rs.)", render: (r) => r.collected_rupees },
              { label: "Refunded (Rs.)", render: (r) => r.refunded_rupees },
              { label: "Net (Rs.)", render: (r) => r.net_rupees },
            ],
            rows: data.by_mode || [],
            emptyText: "No payment transactions recorded in this date range.",
          }),
        ])
      );
    } catch (err) {
      renderError(body, err.message || "Failed to load revenue report.", renderRevenueTab);
    }
  }

  async function renderOperationsTab() {
    renderLoading(body, "Loading operations report...");
    try {
      const data = await apiRequest(`/api/reports/operations${qs()}`);
      clear(body);
      body.append(
        kpiStrip([
          { label: "New Patients", value: String(data.new_patients_count), sub: `${data.date_from} to ${data.date_to}`, tone: "soft" },
          { label: "Episodes Opened", value: String(data.episodes_opened_count), sub: "Clinical episodes started" },
          { label: "Total Appointments", value: String(data.total_appointments), sub: "Scheduled in range", tone: "success" },
          { label: "Followups Due / Done", value: `${data.followups_due} / ${data.followups_done}`, sub: "Patient follow-up tracking" },
        ]),
        el("section", { class: "card stack-gap" }, [
          el("div", { class: "toolbar" }, [
            el("h2", { class: "section-heading", text: "Appointments by status & kind" }),
          ]),
          el("div", { class: "two-col-grid" }, [
            createTable({
              columns: [
                { label: "Status", render: (r) => r.label },
                { label: "Count", render: (r) => String(r.count) },
              ],
              rows: data.appointments_by_status || [],
              emptyText: "No appointments in range.",
            }),
            createTable({
              columns: [
                { label: "Kind", render: (r) => r.label },
                { label: "Count", render: (r) => String(r.count) },
              ],
              rows: data.appointments_by_kind || [],
              emptyText: "No appointments in range.",
            }),
          ]),
        ]),
        el("section", { class: "card stack-gap" }, [
          el("div", { class: "toolbar" }, [
            el("h2", { class: "section-heading", text: "Clinician workload" }),
            el("button", {
              type: "button",
              class: "btn btn-secondary",
              text: "Export CSV",
              onClick: () =>
                downloadCsv(
                  `clinician-workload-${data.date_from}-to-${data.date_to}.csv`,
                  ["Clinician", "Total Appointments", "Completed", "No-show"],
                  (data.clinician_workload || []).map((r) => [
                    r.staff_name,
                    r.total_appointments,
                    r.completed_count,
                    r.no_show_count,
                  ])
                ),
            }),
          ]),
          createTable({
            columns: [
              { label: "Clinician", render: (r) => r.staff_name },
              { label: "Total appointments", render: (r) => String(r.total_appointments) },
              { label: "Completed", render: (r) => String(r.completed_count) },
              { label: "No-show", render: (r) => String(r.no_show_count) },
            ],
            rows: data.clinician_workload || [],
            emptyText: "No clinician appointments in this range.",
          }),
        ])
      );
    } catch (err) {
      renderError(body, err.message || "Failed to load operations report.", renderOperationsTab);
    }
  }

  async function renderPharmacyTab() {
    renderLoading(body, "Loading pharmacy report...");
    try {
      const data = await apiRequest(`/api/reports/pharmacy${qs()}`);
      clear(body);
      body.append(
        kpiStrip([
          { label: "Active Items", value: String(data.total_active_items), sub: `${data.low_stock_count} low stock`, tone: data.low_stock_count > 0 ? "notice" : "soft" },
          { label: "Stock Valuation", value: `Rs. ${data.total_stock_value_rupees}`, sub: "Current batch value", tone: "success" },
          { label: "Prescriptions", value: `${data.prescriptions_dispensed} / ${data.prescriptions_total}`, sub: `${data.dispense_units_total} units dispensed` },
          { label: "PO Value Ordered", value: `Rs. ${data.po_ordered_value_rupees}`, sub: `${data.po_total_count} purchase order(s)` },
        ]),
        el("section", { class: "card stack-gap" }, [
          el("div", { class: "toolbar" }, [
            el("h2", { class: "section-heading", text: "Stock on hand by item" }),
            el("button", {
              type: "button",
              class: "btn btn-secondary",
              text: "Export CSV",
              onClick: () =>
                downloadCsv(
                  `pharmacy-stock-${data.date_to}.csv`,
                  ["Code", "Item", "Kind", "Unit", "On Hand", "Reorder Level", "Low Stock", "Value (Rs.)"],
                  (data.items || []).map((r) => [
                    r.item_code,
                    r.item_name,
                    r.kind,
                    r.unit,
                    r.qty_on_hand,
                    r.reorder_level,
                    r.low_stock ? "Yes" : "No",
                    r.stock_value_rupees,
                  ])
                ),
            }),
          ]),
          createTable({
            columns: [
              { label: "Code", render: (r) => r.item_code },
              { label: "Item", render: (r) => r.item_name },
              { label: "Kind", render: (r) => r.kind },
              { label: "On Hand", render: (r) => `${r.qty_on_hand} ${r.unit}` },
              { label: "Reorder Level", render: (r) => String(r.reorder_level) },
              {
                label: "Status",
                render: (r) =>
                  el("span", {
                    class: `badge ${r.low_stock ? "badge-notice" : "badge-active"}`,
                    text: r.low_stock ? "Low stock" : "Healthy",
                  }),
              },
              { label: "Value (Rs.)", render: (r) => r.stock_value_rupees },
            ],
            rows: data.items || [],
            emptyText: "No active inventory items found.",
          }),
        ]),
        el("section", { class: "card stack-gap" }, [
          el("h2", { class: "section-heading", text: "Expiring / expired batches (next 90 days)" }),
          createTable({
            columns: [
              { label: "Code", render: (r) => r.item_code },
              { label: "Item", render: (r) => r.item_name },
              { label: "Batch no.", render: (r) => r.batch_no },
              { label: "Expiry date", render: (r) => r.expiry_date },
              { label: "Qty on hand", render: (r) => String(r.qty_on_hand) },
            ],
            rows: data.expiring_batches || [],
            emptyText: "No batches expiring within 90 days.",
          }),
        ])
      );
    } catch (err) {
      renderError(body, err.message || "Failed to load pharmacy report.", renderPharmacyTab);
    }
  }

  async function renderLabHrTab() {
    renderLoading(body, "Loading lab and HR report...");
    try {
      const data = await apiRequest(`/api/reports/lab-hr${qs()}`);
      clear(body);
      body.append(
        kpiStrip([
          { label: "Lab Requests", value: String(data.lab_requests_total), sub: `${data.abnormal_results_count} abnormal result(s)`, tone: "soft" },
          { label: "External Referrals", value: `${data.external_referrals_sent} sent`, sub: `${data.external_referrals_received} received` },
          {
            label: "Latest Payroll Net",
            value: `Rs. ${data.latest_payroll_net_rupees}`,
            sub: data.latest_payroll_month
              ? `${data.latest_payroll_month}: ${data.latest_payroll_paid_count}/${data.latest_payroll_staff_count} paid`
              : "No payroll run yet",
            tone: "success",
          },
        ]),
        el("section", { class: "card stack-gap" }, [
          el("h2", { class: "section-heading", text: "Lab requests by status" }),
          createTable({
            columns: [
              { label: "Status", render: (r) => r.label },
              { label: "Count", render: (r) => String(r.count) },
            ],
            rows: data.lab_requests_by_status || [],
            emptyText: "No lab requests in this range.",
          }),
        ]),
        el("section", { class: "card stack-gap" }, [
          el("h2", { class: "section-heading", text: "Staff attendance & leave breakdown" }),
          el("div", { class: "two-col-grid" }, [
            createTable({
              columns: [
                { label: "Attendance status", render: (r) => r.label },
                { label: "Count", render: (r) => String(r.count) },
              ],
              rows: data.attendance_by_status || [],
              emptyText: "No attendance records in range.",
            }),
            createTable({
              columns: [
                { label: "Leave status", render: (r) => r.label },
                { label: "Count", render: (r) => String(r.count) },
              ],
              rows: data.leave_requests_by_status || [],
              emptyText: "No leave requests in range.",
            }),
          ]),
        ])
      );
    } catch (err) {
      renderError(body, err.message || "Failed to load lab & HR report.", renderLabHrTab);
    }
  }

  function renderActiveTab() {
    if (activeTab === "Revenue & Collections") renderRevenueTab();
    else if (activeTab === "Operations & Appointments") renderOperationsTab();
    else if (activeTab === "Pharmacy & Stock") renderPharmacyTab();
    else renderLabHrTab();
  }

  renderTabs();
  renderActiveTab();
}
