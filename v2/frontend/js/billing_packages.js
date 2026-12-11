/**
 * Packages tab: package catalogue, sale drawer and purchases list. Prices, sessions and dates come from the server.
 */
import { apiRequest } from "./api.js";
import { loadBillingOptions } from "./billing_forms.js";
import { openPatientPicker } from "./billing_payments.js";
import { formatDay, moneyCell } from "./billing_ui.js";
import { PACKAGE_KIND_LABELS, PACKAGE_STATUS_LABELS, labelFor } from "./labels.js";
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

function rupeesText(paise) {
  return `${Math.floor(paise / 100)}.${String(paise % 100).padStart(2, "0")}`;
}

function percentText(bp) {
  const whole = Math.floor(bp / 100);
  const rem = bp % 100;
  return rem === 0 ? String(whole) : `${whole}.${String(rem).padStart(2, "0")}`;
}

export function packageStatusBadge(effectiveStatus) {
  const tone = effectiveStatus === "active" ? "badge-active" : effectiveStatus === "pending_payment" ? "badge-notice" : effectiveStatus === "expired" || effectiveStatus === "cancelled" ? "badge-danger" : "badge-soft";
  return el("span", { class: `badge ${tone}`, text: labelFor(PACKAGE_STATUS_LABELS, effectiveStatus) });
}

/** Sell a package to a patient. The invoice is created from the catalogue price; nothing is typed by hand. */
export async function openSellPackageModal(ctx, { patient, onDone }) {
  const packages = (await apiRequest("/api/packages?include_inactive=false")) || [];
  if (packages.length === 0) {
    showToast("There are no active packages to sell. Ask a finance manager to add one.", "error");
    return;
  }
  const errorBox = el("div", { class: "error-box hidden" });
  const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
    errorBox,
    createFormField({
      id: "sale-package", fieldName: "package_id", label: "Package", type: "select", required: true,
      options: packages.map((p) => ({ value: String(p.id), label: `${p.name} (${labelFor(PACKAGE_KIND_LABELS, p.kind)})` })),
    }),
    el("div", { id: "sale-info", class: "soft-panel muted-text" }),
    createFormField({ id: "sale-issue", label: "Issue the invoice now (the package starts today)", type: "checkbox", value: true }),
    el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: "Sell package" })]),
  ]);
  const info = form.querySelector("#sale-info");
  function showInfo() {
    const p = packages.find((x) => String(x.id) === form.querySelector("#sale-package").value);
    clear(info);
    if (!p) return;
    info.append(
      el("div", { text: `Price ${rupeesText(p.price_paise)} rupees. ${p.sessions_total} sessions, valid for ${p.valid_days} days.` }),
      el("div", { text: `Covers: ${p.services.map((s) => s.name).join(", ")}` })
    );
  }
  form.querySelector("#sale-package").addEventListener("change", showInfo);
  showInfo();
  const modal = openModal({ title: `Sell a package to ${patient.full_name}`, body: form });
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    clearFormErrors(form, errorBox);
    if (!validateForm(form, errorBox)) return;
    try {
      const res = await apiRequest("/api/packages/sales", {
        method: "POST",
        body: { patient_id: patient.id, package_id: Number(form.querySelector("#sale-package").value), issue: form.querySelector("#sale-issue").checked },
      });
      modal.close();
      showToast(`Package ${res.code} sold.`);
      if (onDone) await onDone(res);
    } catch (err) {
      applyFormApiErrors(form, err, errorBox);
    }
  });
}

export function renderPackagesTab(host, ctx) {
  const canCatalogue = hasPermission(ctx, "billing.catalogue", "edit") || hasPermission(ctx, "admin", "edit");
  const canSell = hasPermission(ctx, "billing.collect", "edit");
  let page = 1;
  let statusFilter = "";
  let query = "";
  const catalogueHost = el("div");
  const purchasesHost = el("div");
  const pagerHost = el("div", { class: "toolbar" });
  const searchIn = createInput({ type: "search", fieldName: "pkg_q", rule: "search_query", placeholder: "Search patient, code or purchase" });
  const statusSel = el(
    "select",
    { class: "form-control", "aria-label": "Package status", onChange: (ev) => { statusFilter = ev.target.value; page = 1; loadPurchases(); } },
    [el("option", { value: "", text: "All purchases" })].concat(Object.entries(PACKAGE_STATUS_LABELS).map(([v, l]) => el("option", { value: v, text: l })))
  );
  clear(host);
  host.append(
    el("div", { class: "toolbar" }, [
      el("h2", { class: "section-heading", text: "Package catalogue" }),
      el("div", { class: "inline-gap" }, [
        canCatalogue ? el("button", { type: "button", class: "btn", text: "Add package", onClick: () => openPackageForm(null) }) : null,
        canSell ? el("button", { type: "button", class: "btn btn-primary", text: "Sell a package", onClick: () => openPatientPicker("Sell a package to", (p) => openSellPackageModal(ctx, { patient: p, onDone: (res) => ctx.navigate({ route: `#/billing/package/${res.id}`, params: {} }) })) }) : null,
      ]),
    ]),
    catalogueHost,
    el("div", { class: "toolbar" }, [
      el("h2", { class: "section-heading", text: "Sold packages" }),
      el("div", { class: "toolbar-group" }, [
        searchIn,
        statusSel,
        el("button", { type: "button", class: "btn", text: "Search", onClick: () => { if (!validateControl(searchIn)) return; query = searchIn.value.trim(); page = 1; loadPurchases(); } }),
      ]),
    ]),
    purchasesHost,
    pagerHost
  );

  async function loadCatalogue() {
    renderLoading(catalogueHost);
    try {
      const rows = await apiRequest("/api/packages");
      clear(catalogueHost);
      catalogueHost.appendChild(
        createTable({
          columns: [
            { label: "Package", render: (r) => el("div", {}, [el("strong", { text: r.name }), el("div", { class: "muted-text", text: r.code })]) },
            { label: "Type", render: (r) => labelFor(PACKAGE_KIND_LABELS, r.kind) },
            { label: "Sessions", render: (r) => String(r.sessions_total) },
            { label: "Valid for", render: (r) => `${r.valid_days} days` },
            { label: "Price", render: (r) => moneyCell(r.price_paise) },
            { label: "Covers", render: (r) => r.services.map((s) => s.name).join(", ") },
            { label: "Sold", render: (r) => String(r.sold_count) },
            { label: "Status", render: (r) => el("span", { class: `badge ${r.is_active ? "badge-active" : "badge-inactive"}`, text: r.is_active ? "Active" : "Inactive" }) },
            { label: "", render: (r) => (canCatalogue ? el("button", { type: "button", class: "btn btn-sm", text: "Edit", onClick: () => openPackageForm(r) }) : null) },
          ],
          rows: rows,
          emptyText: "No packages yet.",
        })
      );
    } catch (err) {
      renderError(catalogueHost, formatApiErrorMessage(err, "Could not load packages."), loadCatalogue);
    }
  }

  async function loadPurchases() {
    renderLoading(purchasesHost);
    try {
      const params = new URLSearchParams({ page: String(page), page_size: "25" });
      if (statusFilter) params.set("status", statusFilter);
      if (query) params.set("q", query);
      const data = await apiRequest(`/api/packages/purchases?${params.toString()}`);
      clear(purchasesHost);
      purchasesHost.appendChild(
        createTable({
          columns: [
            { label: "Purchase", render: (r) => el("strong", { text: r.code }) },
            { label: "Patient", render: (r) => `${r.patient.full_name} (${r.patient.code})` },
            { label: "Package", render: (r) => r.package.name },
            { label: "Sessions left", render: (r) => `${r.sessions_remaining} of ${r.sessions_total}` },
            { label: "Valid until", render: (r) => formatDay(r.valid_to) },
            { label: "Price", render: (r) => moneyCell(r.price_paise) },
            { label: "Status", render: (r) => packageStatusBadge(r.effective_status) },
          ],
          rows: data.items,
          emptyText: "No sold packages match.",
          onRowClick: (row) => ctx.navigate({ route: `#/billing/package/${row.id}`, params: {} }),
        })
      );
      clear(pagerHost);
      const maxPage = Math.max(1, Math.ceil(data.total / data.page_size));
      pagerHost.append(
        el("span", { class: "muted-text", text: `Page ${data.page} of ${maxPage} (${data.total} purchases)` }),
        el("div", { class: "inline-gap" }, [
          el("button", { type: "button", class: "btn btn-sm", text: "Previous", disabled: page <= 1, onClick: () => { page -= 1; loadPurchases(); } }),
          el("button", { type: "button", class: "btn btn-sm", text: "Next", disabled: page >= maxPage, onClick: () => { page += 1; loadPurchases(); } }),
        ])
      );
    } catch (err) {
      renderError(purchasesHost, formatApiErrorMessage(err, "Could not load purchases."), loadPurchases);
    }
  }

  async function openPackageForm(existing) {
    const options = await loadBillingOptions(true);
    const errorBox = el("div", { class: "error-box hidden" });
    const kind = existing ? existing.kind : "fixed_sessions";
    const selected = new Set((existing ? existing.services : []).map((s) => s.id));
    const serviceBoxes = options.services.map((s) => {
      const cb = el("input", { type: "checkbox", id: `pk-svc-${s.id}`, checked: selected.has(s.id) });
      return el("label", { class: "checkbox-row", for: `pk-svc-${s.id}` }, [cb, el("span", { text: s.name })]);
    });
    const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
      errorBox,
      createFormField({ id: "pk-name", fieldName: "name", label: "Package name", required: true, value: existing?.name || "", rule: "short_text" }),
      createFormField({
        id: "pk-kind", fieldName: "kind", label: "Type", type: "select", required: true, value: kind,
        options: Object.entries(PACKAGE_KIND_LABELS).map(([value, label]) => ({ value, label })),
      }),
      createFormField({ id: "pk-price", fieldName: "price_rupees", label: "Price (Rs.)", required: true, value: existing ? rupeesText(existing.price_paise) : "", rule: "money_nonzero" }),
      createFormField({ id: "pk-sessions", fieldName: "sessions_count", label: "Number of sessions (fixed package)", value: existing?.sessions_count ? String(existing.sessions_count) : "", rule: "sessions_count" }),
      createFormField({ id: "pk-valid", fieldName: "valid_days", label: "Valid for (days, fixed package)", value: existing && existing.kind === "fixed_sessions" ? String(existing.valid_days) : "", rule: "valid_days" }),
      createFormField({ id: "pk-per", fieldName: "sessions_per_period", label: "Sessions in each period (membership)", value: existing?.sessions_per_period ? String(existing.sessions_per_period) : "", rule: "sessions_count", help: "A membership allows this many sessions in its month or quarter." }),
      createFormField({
        id: "pk-dept", fieldName: "department_id", label: "Department (optional)", type: "select", value: existing?.department_id ? String(existing.department_id) : "",
        options: [{ value: "", label: "No department" }].concat(options.departments.map((d) => ({ value: String(d.id), label: d.name }))),
      }),
      el("div", { class: "stack-gap" }, [el("div", { class: "section-heading", text: "Services covered" }), ...serviceBoxes]),
      createFormField({ id: "pk-tax-on", label: "Tax applies", type: "checkbox", value: existing ? existing.tax_enabled : false }),
      createFormField({ id: "pk-tax", fieldName: "tax_percent", label: "Tax percent", value: existing && existing.tax_enabled ? percentText(existing.tax_basis_points) : "", rule: "billing_discount_percent" }),
      createFormField({ id: "pk-active", label: "Active (can be sold)", type: "checkbox", value: existing ? existing.is_active : true }),
      el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: existing ? "Save package" : "Add package" })]),
    ]);
    const modal = openModal({ title: existing ? "Edit package" : "Add package", body: form });
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      clearFormErrors(form, errorBox);
      const taxOn = form.querySelector("#pk-tax-on").checked;
      form.querySelector("#pk-tax").required = taxOn;
      if (!taxOn) form.querySelector("#pk-tax").value = "";
      const isFixed = form.querySelector("#pk-kind").value === "fixed_sessions";
      form.querySelector("#pk-sessions").required = isFixed;
      form.querySelector("#pk-valid").required = isFixed;
      form.querySelector("#pk-per").required = !isFixed;
      if (isFixed) form.querySelector("#pk-per").value = "";
      else { form.querySelector("#pk-sessions").value = ""; form.querySelector("#pk-valid").value = ""; }
      if (!validateForm(form, errorBox)) return;
      const val = (id) => form.querySelector(id).value.trim();
      const body = {
        name: val("#pk-name"), kind: val("#pk-kind"), price_rupees: val("#pk-price"),
        sessions_count: val("#pk-sessions") ? Number(val("#pk-sessions")) : null,
        valid_days: val("#pk-valid") ? Number(val("#pk-valid")) : null,
        sessions_per_period: val("#pk-per") ? Number(val("#pk-per")) : null,
        department_id: val("#pk-dept") ? Number(val("#pk-dept")) : null,
        service_ids: options.services.filter((s) => form.querySelector(`#pk-svc-${s.id}`).checked).map((s) => s.id),
        tax_enabled: taxOn, tax_percent: taxOn ? val("#pk-tax") : null, is_active: form.querySelector("#pk-active").checked,
      };
      try {
        if (existing) await apiRequest(`/api/packages/${existing.id}`, { method: "PUT", body });
        else await apiRequest("/api/packages", { method: "POST", body });
        modal.close();
        showToast(existing ? "Package saved." : "Package added.");
        await loadCatalogue();
      } catch (err) {
        applyFormApiErrors(form, err, errorBox);
      }
    });
  }

  loadCatalogue();
  loadPurchases();
}
