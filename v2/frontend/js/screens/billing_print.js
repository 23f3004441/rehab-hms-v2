import { apiRequest } from "../api.js";
import { formatDay, moneyCell, totalsBox } from "../billing_ui.js";
import { PAYMENT_STATUS_LABELS, labelFor } from "../labels.js";
import { clear, createTable, el, formatApiErrorMessage, renderError, renderLoading } from "../ui.js";

export const screenMeta = {
  id: "BillingInvoicePrint",
  sidebarGroup: "Billing",
  label: "Invoice print",
  route: "#/billing/invoice/:id/print",
  permission: null,
  isDefaultForGroup: false,
};

export function render(container, ctx, params = {}) {
  const invoiceId = Number(params?.id);
  const host = el("div");
  clear(container);
  container.appendChild(host);

  async function load() {
    renderLoading(host);
    try {
      // Same endpoint data as the invoice screen, so print and screen always agree.
      const inv = await apiRequest(`/api/invoices/${invoiceId}/print`);
      draw(inv);
    } catch (err) {
      renderError(host, formatApiErrorMessage(err, "Could not load this invoice."), load);
    }
  }

  function draw(inv) {
    clear(host);
    const letterhead = (inv.centre.letterhead_lines || []).map((line) => el("div", { text: line }));
    host.append(
      el("div", { class: "inline-gap no-print" }, [
        el("button", { type: "button", class: "btn", text: "Back to invoice", onClick: () => ctx.navigate({ route: `#/billing/invoice/${inv.id}`, params: {} }) }),
        el("button", { type: "button", class: "btn btn-primary", text: "Print or save as PDF", onClick: () => window.print() }),
      ]),
      el("div", { class: "print-sheet stack-gap" }, [
        el("div", {}, [el("h1", { class: "page-title", text: inv.centre.name || "Invoice" }), ...letterhead]),
        el("div", { class: "two-col" }, [
          el("div", {}, [el("div", { text: "Invoice" }), el("strong", { text: inv.code })]),
          el("div", {}, [el("div", { text: "Invoice date" }), el("strong", { text: formatDay(inv.invoice_date) })]),
          el("div", {}, [el("div", { text: "Due date" }), el("strong", { text: formatDay(inv.due_date) })]),
          el("div", {}, [el("div", { text: "Status" }), el("strong", { text: labelFor(PAYMENT_STATUS_LABELS, inv.payment_status) })]),
        ]),
        el("div", {}, [
          el("div", { text: "Patient" }),
          el("strong", { text: inv.patient ? `${inv.patient.full_name} (${inv.patient.code})` : "-" }),
        ]),
        createTable({
          columns: [
            { label: "Description", render: (r) => r.description },
            { label: "Qty", render: (r) => String(r.qty) },
            { label: "Price", render: (r) => moneyCell(r.unit_price_paise) },
            { label: "Discount", render: (r) => moneyCell(r.discount_paise) },
            { label: "Tax", render: (r) => moneyCell(r.tax_paise) },
            { label: "Total", render: (r) => moneyCell(r.line_total_paise) },
          ],
          rows: inv.lines,
        }),
        totalsBox(inv.totals, { withSettlement: inv.status !== "draft" }),
        inv.credit_notes.length > 0
          ? createTable({
              columns: [
                { label: "Credit note", render: (r) => r.code },
                { label: "Reason", render: (r) => r.reason },
                { label: "Amount", render: (r) => moneyCell(r.amount_paise) },
              ],
              rows: inv.credit_notes,
            })
          : null,
        inv.status === "void" ? el("div", { text: `This invoice is void. Reason: ${inv.void_reason}` }) : null,
        inv.centre.footer ? el("div", { class: "muted-text", text: inv.centre.footer }) : null,
      ]),
    );
  }

  load();
}
