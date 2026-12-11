import { apiRequest } from "../api.js";
import { differenceCell } from "../billing_dayclose.js";
import { formatDay, moneyCell } from "../billing_ui.js";
import { DAY_CLOSE_STATUS_LABELS, labelFor } from "../labels.js";
import { clear, createTable, el, formatApiErrorMessage, formatMoney, renderError, renderLoading } from "../ui.js";

export const screenMeta = {
  id: "BillingDayClosePrint",
  sidebarGroup: "Billing",
  label: "Day close report",
  route: "#/billing/dayclose/:id",
  permission: null,
  isDefaultForGroup: false,
};

export function render(container, ctx, params = {}) {
  const closeId = Number(params?.id);
  const host = el("div");
  clear(container);
  container.appendChild(host);

  async function load() {
    renderLoading(host);
    try {
      // Same endpoint as the Day close screen history, so the report and the screen always agree.
      draw(await apiRequest(`/api/day-close/${closeId}`));
    } catch (err) {
      renderError(host, formatApiErrorMessage(err, "Could not load the day close report."), load);
    }
  }

  function draw(r) {
    clear(host);
    host.append(
      el("div", { class: "inline-gap no-print" }, [
        el("button", { type: "button", class: "btn", text: "Back to Billing", onClick: () => { ctx.billingTab = "Day close"; ctx.navigate({ route: "#/billing", params: {} }); } }),
        el("button", { type: "button", class: "btn btn-primary", text: "Print or save as PDF", onClick: () => window.print() }),
      ]),
      el("div", { class: "card stack-gap" }, [
        el("h1", { class: "page-title", text: `Day close report, ${formatDay(r.business_date)}` }),
        el("div", { text: `Status: ${labelFor(DAY_CLOSE_STATUS_LABELS, r.status)}. Closed by ${r.closed_by || "-"} on ${formatDay(r.closed_at)}.` }),
        el("div", { text: `Opening cash ${formatMoney(r.opening_cash_paise)}. Expected cash ${formatMoney(r.expected_cash_paise)}. Counted cash ${formatMoney(r.counted_cash_paise)}.` }),
        createTable({
          columns: [
            { label: "Payment mode", render: (m) => m.label }, { label: "Collected", render: (m) => moneyCell(m.collected_paise) }, { label: "Refunds paid", render: (m) => moneyCell(m.refunds_paise) },
            { label: "Expenses paid", render: (m) => moneyCell(m.expense_paise) }, { label: "Expected", render: (m) => moneyCell(m.expected_paise) },
            { label: "Counted", render: (m) => moneyCell(m.counted_paise) }, { label: "Difference", render: (m) => differenceCell(m.difference_paise) },
          ],
          rows: r.modes.map((m) => ({ ...m, id: m.mode })), emptyText: "No payment modes.",
        }),
        el("div", { class: "inline-gap" }, [el("strong", { text: "Total difference: " }), differenceCell(r.total_difference_paise)]),
        r.reason ? el("div", { text: `Reason for the difference: ${r.reason}` }) : null,
        r.reopen_reason ? el("div", { text: `Last reopened: ${r.reopen_reason}` }) : null,
        ...(r.warnings || []).map((w) => el("div", { text: `Open at close: ${w.message}` })),
        el("h3", { class: "section-heading", text: "History" }),
        createTable({
          columns: [{ label: "Event", render: (h) => (h.event === "closed" ? "Closed" : "Reopened") }, { label: "When", render: (h) => formatDay(h.at) }, { label: "Reason", render: (h) => h.reason || "-" }],
          rows: r.history.map((h, i) => ({ ...h, id: i })), emptyText: "No history.",
        }),
      ])
    );
  }

  load();
}
