/**
 * Corporate tab: list of corporate accounts with balances, and the add or edit account form.
 */
import { apiRequest } from "./api.js";
import { moneyCell } from "./billing_ui.js";
import {
  clear,
  createFormField,
  createInput,
  createTable,
  el,
  formatApiErrorMessage,
  hasPermission,
  openModal,
  renderError,
  renderLoading,
  showToast,
} from "./ui.js";
import { applyFormApiErrors, clearFormErrors, validateControl, validateForm } from "./validate.js";

export function openCorporateAccountForm(existing, onDone) {
  const errorBox = el("div", { class: "error-box hidden" });
  const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
    errorBox,
    createFormField({ id: "ca-name", fieldName: "name", label: "Company or institution name", required: true, value: existing?.name || "", rule: "short_text" }),
    createFormField({ id: "ca-contact", fieldName: "contact_person", label: "Contact person", value: existing?.contact_person || "", rule: "short_text" }),
    createFormField({ id: "ca-phone", fieldName: "phone", label: "Phone", value: existing?.phone || "", rule: "phone_org" }),
    createFormField({ id: "ca-email", fieldName: "email", label: "Email", value: existing?.email || "", rule: "email" }),
    createFormField({ id: "ca-address", fieldName: "address", label: "Address", type: "textarea", value: existing?.address || "", rule: "long_text" }),
    createFormField({ id: "ca-credit", fieldName: "credit_period_days", label: "Credit period (days)", required: true, value: String(existing ? existing.credit_period_days : 30), rule: "valid_days" }),
    createFormField({
      id: "ca-status", fieldName: "status", label: "Status", type: "select", value: existing?.status || "active",
      options: [{ value: "active", label: "Active" }, { value: "inactive", label: "Inactive" }],
    }),
    el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: existing ? "Save account" : "Add account" })]),
  ]);
  const modal = openModal({ title: existing ? "Edit corporate account" : "Add corporate account", body: form });
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    clearFormErrors(form, errorBox);
    if (!validateForm(form, errorBox)) return;
    const val = (id) => form.querySelector(id).value.trim();
    const body = {
      name: val("#ca-name"), contact_person: val("#ca-contact") || null, phone: val("#ca-phone") || null, email: val("#ca-email") || null,
      address: val("#ca-address") || null, credit_period_days: Number(val("#ca-credit")), status: val("#ca-status"),
    };
    try {
      if (existing) await apiRequest(`/api/corporate/accounts/${existing.id}`, { method: "PUT", body });
      else await apiRequest("/api/corporate/accounts", { method: "POST", body });
      modal.close();
      showToast(existing ? "Account saved." : "Account added.");
      if (onDone) await onDone();
    } catch (err) {
      applyFormApiErrors(form, err, errorBox);
    }
  });
}

export function renderCorporateTab(host, ctx) {
  const canEdit = hasPermission(ctx, "billing.catalogue", "edit") || hasPermission(ctx, "admin", "edit");
  let query = "";
  const listHost = el("div");
  const searchIn = createInput({ type: "search", fieldName: "corp_q", rule: "search_query", placeholder: "Search corporate accounts" });
  clear(host);
  host.append(
    el("div", { class: "toolbar" }, [
      el("div", { class: "toolbar-group" }, [
        el("h2", { class: "section-heading", text: "Corporate accounts" }),
        searchIn,
        el("button", { type: "button", class: "btn", text: "Search", onClick: () => { if (!validateControl(searchIn)) return; query = searchIn.value.trim(); load(); } }),
      ]),
      canEdit ? el("button", { type: "button", class: "btn btn-primary", text: "Add corporate account", onClick: () => openCorporateAccountForm(null, load) }) : null,
    ]),
    listHost
  );

  async function load() {
    renderLoading(listHost);
    try {
      const params = new URLSearchParams();
      if (query) params.set("q", query);
      const rows = await apiRequest(`/api/corporate/accounts?${params.toString()}`);
      clear(listHost);
      listHost.appendChild(
        createTable({
          columns: [
            { label: "Account", render: (r) => el("div", {}, [el("strong", { text: r.name }), el("div", { class: "muted-text", text: r.code })]) },
            { label: "Contact", render: (r) => r.contact_person || "-" },
            { label: "Credit period", render: (r) => `${r.credit_period_days} days` },
            { label: "Patients", render: (r) => String(r.patient_count) },
            { label: "Billed", render: (r) => moneyCell(r.billed_paise) },
            { label: "Paid", render: (r) => moneyCell(r.paid_paise) },
            { label: "Outstanding", render: (r) => moneyCell(r.outstanding_paise) },
            { label: "Status", render: (r) => el("span", { class: `badge ${r.status === "active" ? "badge-active" : "badge-inactive"}`, text: r.status === "active" ? "Active" : "Inactive" }) },
          ],
          rows,
          emptyText: "No corporate accounts yet.",
          onRowClick: (row) => ctx.navigate({ route: `#/billing/corporate/${row.id}`, params: {} }),
        })
      );
    } catch (err) {
      renderError(listHost, formatApiErrorMessage(err, "Could not load corporate accounts."), load);
    }
  }

  load();
}
