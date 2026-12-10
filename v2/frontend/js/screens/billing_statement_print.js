import { apiRequest } from "../api.js";
import { formatDay, moneyCell } from "../billing_ui.js";
import { clear, createTable, el, formatApiErrorMessage, formatMoney, renderError, renderLoading } from "../ui.js";

export const screenMeta = {
  id: "BillingStatementPrint",
  sidebarGroup: "Billing",
  label: "Statement print",
  route: "#/billing/patient/:id/statement",
  permission: null,
  isDefaultForGroup: false,
};

export function render(container, ctx, params = {}) {
  const patientId = Number(params?.id);
  const host = el("div");
  clear(container);
  container.appendChild(host);

  async function load() {
    renderLoading(host);
    try {
      const from = ctx.statementFrom || "2000-01-01";
      const to = ctx.statementTo || "2100-12-31";
      // Same endpoint as the account screen, so the print and the screen always agree.
      const st = await apiRequest(`/api/billing/patients/${patientId}/statement?date_from=${from}&date_to=${to}`);
      draw(st);
    } catch (err) {
      renderError(host, formatApiErrorMessage(err, "Could not load the statement."), load);
    }
  }

  function draw(st) {
    clear(host);
    const letterhead = (st.centre.letterhead_lines || []).map((line) => el("div", { text: line }));
    host.append(
      el("div", { class: "inline-gap no-print" }, [
        el("button", { type: "button", class: "btn", text: "Back to account", onClick: () => ctx.navigate({ route: `#/billing/patient/${patientId}`, params: {} }) }),
        el("button", { type: "button", class: "btn btn-primary", text: "Print or save as PDF", onClick: () => window.print() }),
      ]),
      el("div", { class: "print-sheet stack-gap" }, [
        el("div", {}, [el("h1", { class: "page-title", text: st.centre.name || "Statement" }), ...letterhead]),
        el("h2", { class: "section-heading", text: "Account statement" }),
        el("div", {}, [el("strong", { text: `${st.patient.full_name} (${st.patient.code})` })]),
        el("div", { text: `From ${formatDay(st.date_from)} to ${formatDay(st.date_to)}. Printed on ${formatDay(st.generated_on)}.` }),
        el("div", { class: "totals-row" }, [el("span", { text: "Opening balance" }), el("span", { class: "money-cell", text: formatMoney(st.opening_paise) })]),
        createTable({
          columns: [
            { label: "Date", render: (r) => formatDay(r.date) },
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
        st.centre.footer ? el("div", { class: "muted-text", text: st.centre.footer }) : null,
      ])
    );
  }

  load();
}
