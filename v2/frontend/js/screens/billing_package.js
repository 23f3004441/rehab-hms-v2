import { apiRequest } from "../api.js";
import { withApprover } from "../billing_forms.js";
import { formatDay, kpiCard, moneyCell } from "../billing_ui.js";
import { packageStatusBadge } from "../billing_packages.js";
import {
  clear,
  confirmDialog,
  createTable,
  el,
  formatApiErrorMessage,
  formatMoney,
  hasPermission,
  renderError,
  renderLoading,
  showToast,
} from "../ui.js";

export const screenMeta = {
  id: "BillingPackage",
  sidebarGroup: "Billing",
  label: "Package",
  route: "#/billing/package/:id",
  permission: null,
  isDefaultForGroup: false,
};

export function render(container, ctx, params = {}) {
  const purchaseId = Number(params?.id);
  const canCollect = hasPermission(ctx, "billing.collect", "edit");
  const host = el("div", { class: "stack-gap" });
  clear(container);
  container.appendChild(host);

  async function load() {
    renderLoading(host);
    try {
      draw(await apiRequest(`/api/packages/purchases/${purchaseId}`));
    } catch (err) {
      renderError(host, formatApiErrorMessage(err, "Could not load this package."), load);
    }
  }

  async function reverseUse(use) {
    const res = await confirmDialog({
      title: `Reverse the session for ${use.appointment_code}`,
      message: "The session returns to the package and the visit can be billed on its own. Enter the reason.",
      confirmLabel: "Reverse session",
      danger: true,
      requireReason: true,
      reasonRule: "reason_500",
    });
    if (!res.confirmed) return;
    try {
      const done = await withApprover(
        (approver) => apiRequest(`/api/packages/uses/${use.id}/reverse`, { method: "POST", body: approver ? { reason: res.reason, approver } : { reason: res.reason } }),
        { codes: ["SESSION_REVERSAL_APPROVAL_REQUIRED"], title: "Approval to reverse", message: "Reversing a session needs an approver. Enter their username and password." }
      );
      if (!done) return;
      showToast("Session reversed.");
      await load();
    } catch (err) {
      showToast(formatApiErrorMessage(err, "Could not reverse the session."), "error");
    }
  }

  async function renew() {
    try {
      const res = await apiRequest(`/api/packages/purchases/${purchaseId}/renew`, { method: "POST", body: {} });
      showToast(`Renewal ${res.code} created. Issue its invoice to start it.`);
      ctx.navigate({ route: `#/billing/package/${res.id}`, params: {} });
    } catch (err) {
      showToast(formatApiErrorMessage(err, "Could not renew the package."), "error");
    }
  }

  async function refundUnused() {
    const res = await confirmDialog({
      title: "Refund unused sessions",
      message: "The unused sessions are credited at the package rate. Any money already paid above the remaining bill goes into a refund request. Enter the reason.",
      confirmLabel: "Refund unused sessions",
      danger: true,
      requireReason: true,
      reasonRule: "reason_500",
    });
    if (!res.confirmed) return;
    try {
      const done = await withApprover(
        (approver) =>
          apiRequest(`/api/packages/purchases/${purchaseId}/refund-unused`, { method: "POST", body: approver ? { reason: res.reason, approver } : { reason: res.reason } }),
        { codes: ["CREDIT_NOTE_APPROVAL_REQUIRED"], title: "Approval to refund", message: "Refunding unused sessions needs an approver. Enter their username and password." }
      );
      if (!done) return;
      showToast(done.refund_request ? "Credit note issued and a refund requested. Approve it in Refunds." : "Credit note issued.");
      await load();
    } catch (err) {
      showToast(formatApiErrorMessage(err, "Could not refund the unused sessions."), "error");
    }
  }

  function draw(p) {
    clear(host);
    const live = p.effective_status === "active" || p.effective_status === "expired" || p.effective_status === "completed";
    const m = p.measures;
    const actions = [
      el("button", { type: "button", class: "btn", text: "Back to packages", onClick: () => { ctx.billingTab = "Packages"; ctx.navigate({ route: "#/billing", params: {} }); } }),
    ];
    if (p.invoice) actions.push(el("button", { type: "button", class: "btn", text: "Open invoice", onClick: () => ctx.navigate({ route: `#/billing/invoice/${p.invoice.id}`, params: {} }) }));
    if (canCollect && live) actions.push(el("button", { type: "button", class: "btn btn-primary", text: "Renew", onClick: renew }));
    if (live && p.status !== "refunded" && p.sessions_remaining > 0 && p.invoice && p.invoice.status === "issued") {
      actions.push(el("button", { type: "button", class: "btn btn-danger", text: "Refund unused sessions", onClick: refundUnused }));
    }
    host.append(
      el("div", { class: "page-header" }, [
        el("h1", { class: "page-title", text: `${p.package.name} for ${p.patient.full_name}` }),
        el("div", { class: "inline-gap" }, [el("span", { class: "badge badge-soft mono", text: p.code }), packageStatusBadge(p.effective_status)]),
      ]),
      el("div", { class: "inline-gap no-print" }, actions),
      el("div", { class: "kpi-row" }, [
        kpiCard({ label: "Sessions used", value: `${p.sessions_used} of ${p.sessions_total}`, chip: "Us" }),
        kpiCard({ label: "Sessions remaining", value: String(p.sessions_remaining), chip: "Rm", tone: "kpi-chip-teal" }),
        kpiCard({ label: "Valid until", value: formatDay(p.valid_to), chip: "Ex", tone: "kpi-chip-warn" }),
        kpiCard({ label: "Package price", value: formatMoney(p.price_paise), chip: "Rs" }),
      ]),
      p.renewed_from ? el("div", { class: "notice-box", text: `Renewal of ${p.renewed_from}.` }) : null,
      p.renewed_by.length > 0 ? el("div", { class: "notice-box", text: `Renewed as ${p.renewed_by.join(", ")}.` }) : null,
      p.close_reason ? el("div", { class: "notice-box", text: `Closed: ${p.close_reason}` }) : null,
      el("div", { class: "card stack-gap" }, [
        el("h2", { class: "section-heading", text: "Money" }),
        el("div", { class: "muted-text", text: m.basis === "on_collection" ? "Revenue is recognised when payment is collected." : "Revenue is recognised as sessions are delivered." }),
        el("div", { class: "kpi-row" }, [
          kpiCard({ label: "Billed", value: formatMoney(m.billed_paise), chip: "Bi" }),
          kpiCard({ label: "Collected", value: formatMoney(m.collected_paise), chip: "Co", tone: "kpi-chip-teal" }),
          kpiCard({ label: "Recognised", value: formatMoney(m.recognised_paise), chip: "Rc" }),
          kpiCard({ label: "Deferred", value: formatMoney(m.deferred_paise), chip: "Df" }),
          kpiCard({ label: "Receivable", value: formatMoney(m.receivable_paise), chip: "Rv", tone: "kpi-chip-warn" }),
          kpiCard({ label: "Credited", value: formatMoney(m.adjustment_paise), chip: "Cr" }),
          kpiCard({ label: "Refunded", value: formatMoney(m.refunded_paise), chip: "Rf" }),
        ]),
      ]),
      el("div", { class: "card stack-gap" }, [
        el("h2", { class: "section-heading", text: "Sessions" }),
        createTable({
          columns: [
            { label: "Visit", render: (r) => r.appointment_code },
            { label: "Date", render: (r) => formatDay(r.used_on) },
            { label: "Status", render: (r) => el("span", { class: `badge ${r.status === "used" ? "badge-active" : "badge-danger"}`, text: r.status === "used" ? "Used" : "Reversed" }) },
            { label: "Note", render: (r) => r.reversed_reason || "-" },
            { label: "", render: (r) => (r.status === "used" ? el("button", { type: "button", class: "btn btn-sm", text: "Reverse", onClick: () => reverseUse(r) }) : null) },
          ],
          rows: p.uses,
          emptyText: "No sessions used yet. A session is used when a covered visit is completed.",
        }),
      ])
    );
  }

  load();
}
