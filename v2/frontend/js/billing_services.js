/**
 * Service and rates tab: service catalogue with categories and departments, and append-only rate history.
 * Prices shown here are read from the server; this file never works out a price.
 */
import { apiRequest } from "./api.js";
import { formatDay, moneyCell } from "./billing_ui.js";
import {
  RATE_SCOPE_LABELS,
  SERVICE_KIND_LABELS,
  SERVICE_PRICING_LABELS,
  labelFor,
} from "./labels.js";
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
import { applyFormApiErrors, clearFormErrors, validateForm } from "./validate.js";

function optionList(items, valueKey, labelKey, blankLabel) {
  const opts = blankLabel ? [{ value: "", label: blankLabel }] : [];
  for (const item of items || []) opts.push({ value: String(item[valueKey]), label: item[labelKey] });
  return opts;
}

function rupeesText(paise) {
  const whole = Math.floor(paise / 100);
  const rem = paise % 100;
  return `${whole}.${String(rem).padStart(2, "0")}`;
}

function percentText(basisPoints) {
  const whole = Math.floor(basisPoints / 100);
  const rem = basisPoints % 100;
  return rem === 0 ? String(whole) : `${whole}.${String(rem).padStart(2, "0")}`;
}

export function renderServicesTab(host, ctx) {
  const canEdit = hasPermission(ctx, "billing.catalogue", "edit") || hasPermission(ctx, "admin", "edit");
  let options = null;
  let services = [];
  let query = "";

  const listHost = el("div");
  const searchIn = createInput({
    type: "search",
    fieldName: "service_q",
    rule: "search_query",
    placeholder: "Search services",
    onInput: (ev) => {
      query = ev.target.value;
      renderList();
    },
  });
  const toolbar = el("div", { class: "toolbar" }, [
    el("div", { class: "toolbar-group" }, [searchIn]),
    canEdit
      ? el("button", { type: "button", class: "btn btn-primary", text: "Add service", onClick: () => openServiceForm(null) })
      : null,
  ]);
  clear(host);
  host.append(
    el("p", { class: "muted-text", text: "The standard price is used unless a more specific rate applies on the service date." }),
    toolbar,
    listHost
  );

  async function load() {
    renderLoading(listHost);
    try {
      [options, services] = await Promise.all([apiRequest("/api/billing/options"), apiRequest("/api/billing/services")]);
      renderList();
    } catch (err) {
      renderError(listHost, formatApiErrorMessage(err, "Could not load services."), load);
    }
  }

  function renderList() {
    clear(listHost);
    const needle = query.trim().toLowerCase();
    const rows = services.filter((s) => !needle || s.name.toLowerCase().includes(needle));
    listHost.appendChild(
      createTable({
        columns: [
          { label: "Service", render: (r) => el("div", {}, [el("strong", { text: r.name }), el("div", { class: "muted-text", text: r.code })]) },
          { label: "Type", render: (r) => labelFor(SERVICE_KIND_LABELS, r.kind) },
          { label: "Category", render: (r) => r.category_value || "-" },
          { label: "Department", render: (r) => r.department_name || "-" },
          { label: "Minutes", render: (r) => (r.session_minutes ? String(r.session_minutes) : "-") },
          { label: "Standard price", render: (r) => moneyCell(r.price_paise) },
          {
            label: "Price today",
            render: (r) =>
              el("div", {}, [moneyCell(r.current_price_paise), el("div", { class: "muted-text", text: labelFor(RATE_SCOPE_LABELS, r.current_price_source) })]),
          },
          {
            label: "Status",
            render: (r) => el("span", { class: `badge ${r.is_active ? "badge-active" : "badge-inactive"}`, text: r.is_active ? "Active" : "Inactive" }),
          },
          {
            label: "",
            render: (r) =>
              el("div", { class: "inline-gap" }, [
                el("button", { type: "button", class: "btn btn-sm", text: "Rates", onClick: () => openRates(r) }),
                canEdit ? el("button", { type: "button", class: "btn btn-sm", text: "Edit", onClick: () => openServiceForm(r) }) : null,
              ]),
          },
        ],
        rows,
        emptyText: "No services yet. Add the first service to start billing.",
      })
    );
  }

  function openServiceForm(existing) {
    const errorBox = el("div", { class: "error-box hidden" });
    const taxOn = existing ? existing.tax_enabled : false;
    const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
      errorBox,
      createFormField({ id: "svc-name", fieldName: "name", label: "Service name", required: true, value: existing?.name || "", rule: "short_text" }),
      createFormField({
        id: "svc-kind",
        fieldName: "kind",
        label: "Service type",
        type: "select",
        required: true,
        value: existing?.kind || "session",
        options: Object.entries(SERVICE_KIND_LABELS).map(([value, label]) => ({ value, label })),
      }),
      createFormField({
        id: "svc-pricing",
        fieldName: "pricing",
        label: "Charged",
        type: "select",
        required: true,
        value: existing?.pricing || "per_session",
        options: Object.entries(SERVICE_PRICING_LABELS).map(([value, label]) => ({ value, label })),
      }),
      createFormField({
        id: "svc-price",
        fieldName: "price_rupees",
        label: "Standard price (Rs.)",
        required: true,
        value: existing ? rupeesText(existing.price_paise) : "",
        rule: "money",
      }),
      createFormField({
        id: "svc-category",
        fieldName: "category_value",
        label: "Category",
        type: "select",
        value: existing?.category_value || "",
        options: optionList(options.service_categories, "value", "label", "No category"),
      }),
      createFormField({
        id: "svc-dept",
        fieldName: "department_id",
        label: "Department",
        type: "select",
        value: existing?.department_id ? String(existing.department_id) : "",
        options: optionList(options.departments, "id", "name", "No department"),
      }),
      createFormField({
        id: "svc-minutes",
        fieldName: "session_minutes",
        label: "Session length (minutes)",
        value: existing?.session_minutes ? String(existing.session_minutes) : "",
        rule: "billing_session_minutes",
      }),
      createFormField({ id: "svc-desc", fieldName: "description", label: "Description", type: "textarea", value: existing?.description || "", rule: "long_text" }),
      createFormField({ id: "svc-tax-on", label: "Tax applies to this service", type: "checkbox", value: taxOn }),
      createFormField({
        id: "svc-tax",
        fieldName: "tax_percent",
        label: "Tax percent",
        value: existing && existing.tax_enabled ? percentText(existing.tax_basis_points) : "",
        rule: "billing_discount_percent",
      }),
      createFormField({ id: "svc-active", label: "Active", type: "checkbox", value: existing ? existing.is_active : true }),
      el("div", { class: "inline-gap" }, [
        el("button", { type: "submit", class: "btn btn-primary", text: existing ? "Save service" : "Add service" }),
      ]),
    ]);
    const modal = openModal({ title: existing ? "Edit service" : "Add service", body: form });
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      clearFormErrors(form, errorBox);
      const taxChecked = form.querySelector("#svc-tax-on").checked;
      const taxControl = form.querySelector("#svc-tax");
      taxControl.required = taxChecked;
      if (!taxChecked) taxControl.value = "";
      if (!validateForm(form, errorBox)) return;
      const val = (id) => form.querySelector(id).value.trim();
      const body = {
        name: val("#svc-name"),
        kind: val("#svc-kind"),
        pricing: val("#svc-pricing"),
        price_rupees: val("#svc-price"),
        category_value: val("#svc-category") || null,
        department_id: val("#svc-dept") ? Number(val("#svc-dept")) : null,
        session_minutes: val("#svc-minutes") ? Number(val("#svc-minutes")) : null,
        description: val("#svc-desc") || null,
        tax_enabled: taxChecked,
        tax_percent: taxChecked ? val("#svc-tax") : null,
        is_active: form.querySelector("#svc-active").checked,
      };
      try {
        if (existing) await apiRequest(`/api/billing/services/${existing.id}`, { method: "PUT", body });
        else await apiRequest("/api/billing/services", { method: "POST", body });
        modal.close();
        showToast(existing ? "Service saved." : "Service added.");
        await load();
      } catch (err) {
        applyFormApiErrors(form, err, errorBox);
      }
    });
  }

  async function openRates(service) {
    const body = el("div", { class: "stack-gap" });
    const modal = openModal({ title: `Rates: ${service.name}`, body });

    async function refresh() {
      clear(body);
      renderLoading(body);
      try {
        const rates = await apiRequest(`/api/billing/services/${service.id}/rates`);
        clear(body);
        body.append(
          el("p", { class: "muted-text", text: `Standard price: ${formatMoney(service.price_paise)}. Rates are never edited; add a new rate to change a price.` }),
          createTable({
            columns: [
              { label: "Applies to", render: (r) => scopeText(r) },
              { label: "Rate", render: (r) => moneyCell(r.price_paise) },
              { label: "From", render: (r) => formatDay(r.effective_from) },
              { label: "To", render: (r) => (r.effective_to ? formatDay(r.effective_to) : "Open") },
              { label: "Reason", render: (r) => r.reason || "-" },
            ],
            rows: rates,
            emptyText: "No special rates. The standard price always applies.",
          }),
          canEdit ? rateForm() : null
        );
      } catch (err) {
        renderError(body, formatApiErrorMessage(err, "Could not load rates."), refresh);
      }
    }

    function scopeText(r) {
      const parts = [];
      if (r.branch_id) parts.push("This branch");
      if (r.department_name) parts.push(r.department_name);
      if (r.therapist_name) parts.push(r.therapist_name);
      return parts.length ? parts.join(" / ") : "Everyone";
    }

    function rateForm() {
      const errorBox = el("div", { class: "error-box hidden" });
      const form = el("form", { class: "stack-gap soft-panel", novalidate: "novalidate" }, [
        el("div", { class: "section-heading", text: "Add a rate" }),
        errorBox,
        el("div", { class: "two-col" }, [
          createFormField({ id: "rate-price", fieldName: "price_rupees", label: "Rate (Rs.)", required: true, rule: "money" }),
          createFormField({ id: "rate-from", fieldName: "effective_from", label: "Starts on", type: "date", required: true, rule: "due_date" }),
          createFormField({ id: "rate-to", fieldName: "effective_to", label: "Ends on (optional)", type: "date" }),
          createFormField({
            id: "rate-dept",
            fieldName: "department_id",
            label: "Department (optional)",
            type: "select",
            options: optionList(options.departments, "id", "name", "Any department"),
          }),
          createFormField({
            id: "rate-therapist",
            fieldName: "therapist_staff_id",
            label: "Therapist (optional)",
            type: "select",
            options: optionList(options.therapists, "id", "name", "Any therapist"),
          }),
          createFormField({ id: "rate-branch", label: "This branch only", type: "checkbox", value: false }),
        ]),
        createFormField({ id: "rate-reason", fieldName: "reason", label: "Reason", required: true, type: "textarea", rule: "reason_short" }),
        el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: "Add rate" })]),
      ]);
      form.addEventListener("submit", async (ev) => {
        ev.preventDefault();
        clearFormErrors(form, errorBox);
        if (!validateForm(form, errorBox)) return;
        const val = (id) => form.querySelector(id).value.trim();
        const payload = {
          price_rupees: val("#rate-price"),
          effective_from: val("#rate-from"),
          effective_to: val("#rate-to") || null,
          department_id: val("#rate-dept") ? Number(val("#rate-dept")) : null,
          therapist_staff_id: val("#rate-therapist") ? Number(val("#rate-therapist")) : null,
          branch_scoped: form.querySelector("#rate-branch").checked,
          reason: val("#rate-reason"),
        };
        try {
          await apiRequest(`/api/billing/services/${service.id}/rates`, { method: "POST", body: payload });
          showToast("Rate added.");
          await refresh();
          await load();
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        }
      });
      return form;
    }

    await refresh();
    return modal;
  }

  load();
}
