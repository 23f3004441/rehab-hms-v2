import { apiRequest } from "../api.js";
import { formatDay, moneyCell } from "../billing_ui.js";
import { PAYMENT_KIND_LABELS, labelFor } from "../labels.js";
import { clear, createTable, el, formatApiErrorMessage, formatMoney, renderError, renderLoading } from "../ui.js";

export const screenMeta = {
  id: "BillingReceipt",
  sidebarGroup: "Billing",
  label: "Receipt",
  route: "#/billing/receipt/:id",
  permission: null,
  isDefaultForGroup: false,
};

export function render(container, ctx, params = {}) {
  const paymentId = Number(params?.id);
  const host = el("div");
  clear(container);
  container.appendChild(host);

  async function load() {
    renderLoading(host);
    try {
      draw(await apiRequest(`/api/payments/${paymentId}/receipt`));
    } catch (err) {
      renderError(host, formatApiErrorMessage(err, "Could not load this receipt."), load);
    }
  }

  async function printNow() {
    try {
      await apiRequest(`/api/payments/${paymentId}/receipt/print`, { method: "POST", body: {} });
      window.print();
      await load();
    } catch (err) {
      renderError(host, formatApiErrorMessage(err, "Could not record the print."), load);
    }
  }

  function draw(r) {
    clear(host);
    const letterhead = (r.centre.letterhead_lines || []).map((line) => el("div", { text: line }));
    host.append(
      el("div", { class: "inline-gap no-print" }, [
        el("button", { type: "button", class: "btn", text: "Back", onClick: () => (r.patient ? ctx.navigate({ route: `#/billing/patient/${r.patient.id}`, params: {} }) : ctx.navigate({ route: "#/billing", params: {} })) }),
        el("button", { type: "button", class: "btn btn-primary", text: r.is_duplicate ? "Print duplicate copy" : "Print receipt", onClick: printNow }),
      ]),
      el("div", { class: "print-sheet stack-gap" }, [
        el("div", {}, [el("h1", { class: "page-title", text: r.centre.name || "Receipt" }), ...letterhead]),
        el("h2", { class: "section-heading", text: r.kind === "advance_deposit" ? "Advance receipt" : "Payment receipt" }),
        r.cancelled ? el("div", { class: "error-box", text: `CANCELLED. This receipt was reversed. Reason: ${r.reversed_reason || "-"}` }) : null,
        r.is_duplicate ? el("div", { class: "notice-box", text: "Duplicate copy" }) : null,
        el("div", { class: "two-col" }, [
          el("div", {}, [el("div", { text: "Receipt number" }), el("strong", { text: r.receipt_number })]),
          el("div", {}, [el("div", { text: "Date" }), el("strong", { text: formatDay(r.business_date) })]),
          el("div", {}, [el("div", { text: "Received from" }), el("strong", { text: r.patient ? `${r.patient.full_name} (${r.patient.code})` : "-" })]),
          el("div", {}, [el("div", { text: "Type" }), el("strong", { text: labelFor(PAYMENT_KIND_LABELS, r.kind) })]),
          el("div", {}, [el("div", { text: "Mode" }), el("strong", { text: r.method_value })]),
          el("div", {}, [el("div", { text: "Reference" }), el("strong", { text: r.reference || "-" })]),
        ]),
        createTable({
          columns: [
            { label: "Applied to", render: (x) => x.invoice_code },
            { label: "Amount", render: (x) => moneyCell(x.amount_paise) },
          ],
          rows: r.allocations.concat(r.applications).map((x, i) => ({ ...x, id: i })),
          emptyText: r.kind === "advance_deposit" ? "Held as advance on the patient account." : "Not applied yet.",
        }),
        el("div", { class: "totals-row strong" }, [el("span", { text: "Amount received" }), el("span", { class: "money-cell", text: formatMoney(r.amount_paise) })]),
        el("div", { class: "muted-text", text: `Received by ${r.received_by || "-"}` }),
        r.centre.footer ? el("div", { class: "muted-text", text: r.centre.footer }) : null,
      ])
    );
  }

  load();
}
