import { apiRequest } from "../api.js";
import { formatDay } from "../billing_ui.js";
import { clear, el, formatApiErrorMessage, formatMoney, renderError, renderLoading } from "../ui.js";

export const screenMeta = {
  id: "BillingRefundReceipt",
  sidebarGroup: "Billing",
  label: "Refund receipt",
  route: "#/billing/refund/:id/receipt",
  permission: null,
  isDefaultForGroup: false,
};

export function render(container, ctx, params = {}) {
  const requestId = Number(params?.id);
  const host = el("div");
  clear(container);
  container.appendChild(host);

  async function load() {
    renderLoading(host);
    try {
      draw(await apiRequest(`/api/refunds/${requestId}/receipt`));
    } catch (err) {
      renderError(host, formatApiErrorMessage(err, "Could not load this refund receipt."), load);
    }
  }

  async function printNow() {
    try {
      await apiRequest(`/api/refunds/${requestId}/receipt/print`, { method: "POST", body: {} });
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
        el("button", { type: "button", class: "btn", text: "Back to refunds", onClick: () => { ctx.billingTab = "Refunds"; ctx.navigate({ route: "#/billing", params: {} }); } }),
        el("button", { type: "button", class: "btn btn-primary", text: r.is_duplicate ? "Print duplicate copy" : "Print refund receipt", onClick: printNow }),
      ]),
      el("div", { class: "print-sheet stack-gap" }, [
        el("div", {}, [el("h1", { class: "page-title", text: r.centre.name || "Refund receipt" }), ...letterhead]),
        el("h2", { class: "section-heading", text: "Refund receipt" }),
        r.is_duplicate ? el("div", { class: "notice-box", text: "Duplicate copy" }) : null,
        el("div", { class: "two-col" }, [
          el("div", {}, [el("div", { text: "Refund number" }), el("strong", { text: r.refund_code || r.code })]),
          el("div", {}, [el("div", { text: "Date" }), el("strong", { text: formatDay(r.processed_at) })]),
          el("div", {}, [el("div", { text: "Paid to" }), el("strong", { text: r.patient ? `${r.patient.full_name} (${r.patient.code})` : "-" })]),
          el("div", {}, [el("div", { text: "Against" }), el("strong", { text: `${r.source_type === "payment" ? "Receipt" : "Credit note"} ${r.source_code}` })]),
          el("div", {}, [el("div", { text: "Mode" }), el("strong", { text: r.method_value })]),
          el("div", {}, [el("div", { text: "Reference" }), el("strong", { text: r.process_reference || "-" })]),
        ]),
        el("div", { text: `Reason: ${r.reason}` }),
        el("div", { class: "totals-row strong" }, [el("span", { text: "Amount refunded" }), el("span", { class: "money-cell", text: formatMoney(r.amount_paise) })]),
        el("div", { class: "muted-text", text: `Approved by ${r.decided_by || "-"}. Paid out by ${r.processed_by || "-"}.` }),
        r.centre.footer ? el("div", { class: "muted-text", text: r.centre.footer }) : null,
      ])
    );
  }

  load();
}
