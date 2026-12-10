import { apiRequest } from "../api.js";
import {
  clear,
  closeDrawer,
  confirmDialog,
  createFormField,
  createInput,
  createMoreMenu,
  createTable,
  el,
  formatApiErrorMessage,
  openDrawer,
  renderError,
  renderLoading,
  showToast,
} from "../ui.js";
import { applyFormApiErrors, validateControl, validateForm } from "../validate.js";

const CATEGORIES = [
  { id: "services", label: "Services and prices", endpoint: "/api/catalogues/services", searchable: true, canDeactivate: true },
  { id: "packages", label: "Packages", endpoint: "/api/catalogues/packages", searchable: true, canDeactivate: true },
  { id: "exercises", label: "Exercises", endpoint: "/api/catalogues/exercises", searchable: true, canDeactivate: true },
  { id: "inventory", label: "Inventory items", endpoint: "/api/catalogues/inventory-items", searchable: true, canDeactivate: true },
  { id: "suppliers", label: "Suppliers", endpoint: "/api/catalogues/suppliers", searchable: true, canDeactivate: true },
  { id: "lab_tests", label: "Lab tests", endpoint: "/api/catalogues/lab-tests", searchable: true, canDeactivate: true },
  { id: "diagnoses", label: "Diagnoses", endpoint: "/api/catalogues/diagnoses", searchable: true, canDeactivate: true },
  { id: "measures", label: "Outcome measures", endpoint: "/api/catalogues/outcome-measures", searchable: true, canDeactivate: true },
  { id: "vital_ranges", label: "Vital ranges", endpoint: "/api/catalogues/vital-ranges", searchable: false, canDeactivate: false },
  { id: "ref_items", label: "Dropdown lists", endpoint: "/api/catalogues/ref-items", searchable: false, canDeactivate: true },
];

function statusBadge(active) {
  return el("span", {
    class: `badge ${active ? "badge-active" : "badge-inactive"}`,
    text: active ? "active" : "inactive",
  });
}

function getColumns(catId) {
  switch (catId) {
    case "services":
      return [
        { label: "Code", render: (r) => el("span", { class: "mono", text: r.code }) },
        { label: "Name", key: "name" },
        { label: "Kind", key: "kind" },
        { label: "Ward type", key: "ward_type_value" },
        { label: "Price (Rs.)", render: (r) => `Rs. ${r.price_rupees}` },
        { label: "Status", render: (r) => statusBadge(r.is_active) },
      ];
    case "packages":
      return [
        { label: "Code", render: (r) => el("span", { class: "mono", text: r.code }) },
        { label: "Name", key: "name" },
        { label: "Sessions", key: "sessions_count" },
        { label: "Valid days", key: "valid_days" },
        { label: "Price (Rs.)", render: (r) => `Rs. ${r.price_rupees}` },
        { label: "Status", render: (r) => statusBadge(r.is_active) },
      ];
    case "exercises":
      return [
        { label: "Code", render: (r) => el("span", { class: "mono", text: r.code }) },
        { label: "Name", key: "name" },
        { label: "Body region", key: "body_region" },
        { label: "Status", render: (r) => statusBadge(r.is_active) },
      ];
    case "inventory":
      return [
        { label: "Code", render: (r) => el("span", { class: "mono", text: r.code }) },
        { label: "Name", key: "name" },
        { label: "Kind", key: "kind" },
        { label: "Unit", key: "unit" },
        { label: "MRP (Rs.)", render: (r) => `Rs. ${r.mrp_rupees}` },
        { label: "Status", render: (r) => statusBadge(r.is_active) },
      ];
    case "suppliers":
      return [
        { label: "Name", key: "name" },
        { label: "Phone", key: "phone" },
        { label: "Email", key: "email" },
        { label: "Status", render: (r) => statusBadge(r.is_active) },
      ];
    case "lab_tests":
      return [
        { label: "Code", render: (r) => el("span", { class: "mono", text: r.code }) },
        { label: "Name", key: "name" },
        { label: "Group", key: "group_name" },
        { label: "Parameters", render: (r) => String((r.parameters || []).length) },
        { label: "Price (Rs.)", render: (r) => `Rs. ${r.price_rupees}` },
        { label: "Status", render: (r) => statusBadge(r.is_active) },
      ];
    case "diagnoses":
      return [
        { label: "Name", key: "name" },
        { label: "Body region", key: "body_region" },
        { label: "Status", render: (r) => statusBadge(r.is_active) },
      ];
    case "measures":
      return [
        { label: "Code", render: (r) => el("span", { class: "mono", text: r.code }) },
        { label: "Name", key: "name" },
        { label: "Direction", key: "direction" },
        { label: "Unit", key: "unit" },
        { label: "Status", render: (r) => statusBadge(r.is_active) },
      ];
    case "vital_ranges":
      return [
        { label: "Vital", key: "vital_key" },
        { label: "Low", key: "low" },
        { label: "High", key: "high" },
        { label: "Age range (yrs)", render: (r) => `${r.age_min_years} - ${r.age_max_years}` },
      ];
    case "ref_items":
      return [
        { label: "List", key: "list_key" },
        { label: "Value", key: "value" },
        { label: "Label", key: "label" },
        { label: "Order", key: "sort_order" },
        { label: "Status", render: (r) => statusBadge(r.is_active) },
      ];
    default:
      return [];
  }
}

export function renderAdminCataloguesTab(container, ctx) {
  let activeCatId = "services";
  let rows = [];
  let searchText = "";
  let refListKey = "referral_source";
  let wardTypes = [];
  let diagnosesList = [];
  let enumOptions = {
    service_kinds: [],
    service_pricing: [],
    inventory_kinds: [],
    outcome_directions: [],
    vital_keys: [],
    ref_list_keys: [],
  };
  let optionsLoaded = false;
  const canEdit = (ctx.me.permissions?.admin || "none") === "edit";

  const leftList = el("div", { class: "split-list" });
  const rightArea = el("div", { class: "stack-gap" });
  const tableSlot = el("div");
  const filterSlot = el("div", { class: "toolbar" });

  function getCategory() {
    return CATEGORIES.find((c) => c.id === activeCatId) || CATEGORIES[0];
  }

  async function openEditDrawer(row) {
    const cat = getCategory();
    const isNew = row === null;
    const errorBox = el("div", { class: "error-box hidden" });
    const fields = {};
    const formNodes = [errorBox];
    let labParams = isNew ? [] : [...(row.parameters || [])].map((p) => ({ ...p }));
    let labParamWrap = null;
    let diagCheckboxes = null;

    if (activeCatId === "services") {
      try {
        wardTypes = await apiRequest("/api/catalogues/ref-items?list_key=ward_type");
      } catch (_e) {
        wardTypes = [];
      }
      const wardOptions = [{ value: "", label: "None (not ward-specific)" }].concat(
        wardTypes.filter((w) => w.is_active || (row && row.ward_type_value === w.value)).map((w) => ({ value: w.value, label: w.label }))
      );
      fields.name = createFormField({ id: "cat-name", fieldName: "name", label: "Service name", rule: "short_text", value: row?.name || "", required: true, disabled: !canEdit });
      fields.kind = createFormField({ id: "cat-kind", fieldName: "kind", label: "Kind", type: "select", value: row?.kind || "consultation", options: enumOptions.service_kinds, disabled: !canEdit });
      fields.pricing = createFormField({ id: "cat-pricing", fieldName: "pricing", label: "Pricing model", type: "select", value: row?.pricing || "per_visit", options: enumOptions.service_pricing, disabled: !canEdit });
      fields.price_rupees = createFormField({ id: "cat-price", fieldName: "price_rupees", label: "Price (Rupees)", rule: "money", value: row?.price_rupees || "0.00", required: true, disabled: !canEdit, help: "Exact up to 2 decimal places (e.g. 499.50)" });
      fields.ward_type_value = createFormField({ id: "cat-ward", fieldName: "ward_type_value", label: "Ward type (required for bed_day)", type: "select", value: row?.ward_type_value || "", options: wardOptions, disabled: !canEdit });
      fields.tax_enabled = createFormField({ id: "cat-tax-on", fieldName: "tax_enabled", label: "Tax enabled", type: "checkbox", value: row?.tax_enabled || false, disabled: !canEdit });
      fields.tax_basis_points = createFormField({ id: "cat-tax-bp", fieldName: "tax_basis_points", label: "Tax basis points (e.g. 1800 = 18%)", type: "number", rule: "tax_basis_points", value: row?.tax_basis_points ?? 0, disabled: !canEdit });
      formNodes.push(...Object.values(fields));
    } else if (activeCatId === "packages") {
      fields.name = createFormField({ id: "cat-name", fieldName: "name", label: "Package name", rule: "short_text", value: row?.name || "", required: true, disabled: !canEdit });
      fields.sessions_count = createFormField({ id: "cat-sess", fieldName: "sessions_count", label: "Sessions count", type: "number", rule: "sessions_count", value: row?.sessions_count ?? 10, required: true, disabled: !canEdit });
      fields.valid_days = createFormField({ id: "cat-days", fieldName: "valid_days", label: "Valid days", type: "number", rule: "valid_days", value: row?.valid_days ?? 60, required: true, disabled: !canEdit });
      fields.price_rupees = createFormField({ id: "cat-price", fieldName: "price_rupees", label: "Price (Rupees)", rule: "money", value: row?.price_rupees || "0.00", required: true, disabled: !canEdit });
      fields.tax_enabled = createFormField({ id: "cat-tax-on", fieldName: "tax_enabled", label: "Tax enabled", type: "checkbox", value: row?.tax_enabled || false, disabled: !canEdit });
      fields.tax_basis_points = createFormField({ id: "cat-tax-bp", fieldName: "tax_basis_points", label: "Tax basis points", type: "number", rule: "tax_basis_points", value: row?.tax_basis_points ?? 0, disabled: !canEdit });
      formNodes.push(...Object.values(fields));
    } else if (activeCatId === "exercises") {
      fields.name = createFormField({ id: "cat-name", fieldName: "name", label: "Exercise name", rule: "short_text", value: row?.name || "", required: true, disabled: !canEdit });
      fields.body_region = createFormField({ id: "cat-region", fieldName: "body_region", label: "Body region", rule: "short_text", value: row?.body_region || "", disabled: !canEdit });
      fields.instructions = createFormField({ id: "cat-inst", fieldName: "instructions", label: "Instructions", type: "textarea", rule: "long_text", value: row?.instructions || "", disabled: !canEdit });
      formNodes.push(...Object.values(fields));
    } else if (activeCatId === "inventory") {
      fields.name = createFormField({ id: "cat-name", fieldName: "name", label: "Item name", rule: "short_text", value: row?.name || "", required: true, disabled: !canEdit });
      fields.kind = createFormField({ id: "cat-kind", fieldName: "kind", label: "Kind", type: "select", value: row?.kind || "medicine", options: enumOptions.inventory_kinds, disabled: !canEdit });
      fields.unit = createFormField({ id: "cat-unit", fieldName: "unit", label: "Unit", rule: "short_text", value: row?.unit || "unit", required: true, disabled: !canEdit });
      fields.reorder_level = createFormField({ id: "cat-reorder", fieldName: "reorder_level", label: "Reorder level", type: "number", rule: "reorder_level", value: row?.reorder_level ?? 0, disabled: !canEdit });
      fields.mrp_rupees = createFormField({ id: "cat-mrp", fieldName: "mrp_rupees", label: "MRP (Rupees)", rule: "money", value: row?.mrp_rupees || "0.00", required: true, disabled: !canEdit });
      fields.tax_enabled = createFormField({ id: "cat-tax-on", fieldName: "tax_enabled", label: "Tax enabled", type: "checkbox", value: row?.tax_enabled || false, disabled: !canEdit });
      fields.tax_basis_points = createFormField({ id: "cat-tax-bp", fieldName: "tax_basis_points", label: "Tax basis points", type: "number", rule: "tax_basis_points", value: row?.tax_basis_points ?? 0, disabled: !canEdit });
      fields.requires_prescription = createFormField({ id: "cat-rx", fieldName: "requires_prescription", label: "Requires prescription", type: "checkbox", value: row?.requires_prescription || false, disabled: !canEdit });
      formNodes.push(...Object.values(fields));
    } else if (activeCatId === "suppliers") {
      fields.name = createFormField({ id: "cat-name", fieldName: "name", label: "Supplier name", rule: "short_text", value: row?.name || "", required: true, disabled: !canEdit });
      fields.phone = createFormField({ id: "cat-phone", fieldName: "phone", label: "Phone", rule: "phone_org", value: row?.phone || "", disabled: !canEdit });
      fields.email = createFormField({ id: "cat-email", fieldName: "email", label: "Email", type: "email", rule: "email", value: row?.email || "", disabled: !canEdit });
      fields.address = createFormField({ id: "cat-addr", fieldName: "address", label: "Address", type: "textarea", rule: "long_text", value: row?.address || "", disabled: !canEdit });
      formNodes.push(...Object.values(fields));
    } else if (activeCatId === "lab_tests") {
      fields.name = createFormField({ id: "cat-name", fieldName: "name", label: "Test name", rule: "short_text", value: row?.name || "", required: true, disabled: !canEdit });
      fields.group_name = createFormField({ id: "cat-group", fieldName: "group_name", label: "Group name", rule: "short_text", value: row?.group_name || "", disabled: !canEdit });
      fields.price_rupees = createFormField({ id: "cat-price", fieldName: "price_rupees", label: "Price (Rupees)", rule: "money", value: row?.price_rupees || "0.00", required: true, disabled: !canEdit });
      fields.tax_enabled = createFormField({ id: "cat-tax-on", fieldName: "tax_enabled", label: "Tax enabled", type: "checkbox", value: row?.tax_enabled || false, disabled: !canEdit });
      fields.tax_basis_points = createFormField({ id: "cat-tax-bp", fieldName: "tax_basis_points", label: "Tax basis points", type: "number", rule: "tax_basis_points", value: row?.tax_basis_points ?? 0, disabled: !canEdit });
      formNodes.push(...Object.values(fields));

      labParamWrap = el("div", { class: "stack-gap" });
      const drawParams = () => {
        clear(labParamWrap);
        labParamWrap.appendChild(el("div", { class: "section-heading", text: "Parameters" }));
        labParams.forEach((p, idx) => {
          const pName = createInput({
            fieldName: `parameters.${idx}.name`,
            rule: "short_text",
            placeholder: "Parameter name",
            value: p.name || "",
            disabled: !canEdit,
            onInput: (e) => { p.name = e.target.value; },
          });
          const pUnit = createInput({
            fieldName: `parameters.${idx}.unit`,
            rule: "short_text",
            placeholder: "Unit",
            value: p.unit || "",
            disabled: !canEdit,
            onInput: (e) => { p.unit = e.target.value; },
          });
          const pLow = createInput({
            fieldName: `parameters.${idx}.ref_low`,
            rule: "clinical_decimal",
            placeholder: "Ref low",
            value: p.ref_low || "",
            disabled: !canEdit,
            onInput: (e) => { p.ref_low = e.target.value; },
          });
          const pHigh = createInput({
            fieldName: `parameters.${idx}.ref_high`,
            rule: "clinical_decimal",
            placeholder: "Ref high",
            value: p.ref_high || "",
            disabled: !canEdit,
            onInput: (e) => { p.ref_high = e.target.value; },
          });
          const remBtn = canEdit
            ? el("button", { type: "button", class: "btn btn-sm btn-danger", text: "Remove", onClick: () => { labParams.splice(idx, 1); drawParams(); } })
            : null;
          labParamWrap.appendChild(el("div", { class: "soft-panel stack-gap" }, [
            el("div", { class: "form-grid" }, [
              el("div", { class: "form-field" }, [pName]),
              el("div", { class: "form-field" }, [pUnit]),
              el("div", { class: "form-field" }, [pLow]),
              el("div", { class: "form-field" }, [pHigh]),
            ]),
            remBtn,
          ]));
        });
        if (canEdit) {
          labParamWrap.appendChild(
            el("button", {
              type: "button",
              class: "btn btn-sm",
              text: "Add parameter",
              onClick: () => {
                labParams.push({ id: null, name: "", unit: "", ref_low: "", ref_high: "", sort_order: labParams.length + 1 });
                drawParams();
              },
            })
          );
        }
      };
      drawParams();
      formNodes.push(labParamWrap);
    } else if (activeCatId === "diagnoses") {
      fields.name = createFormField({ id: "cat-name", fieldName: "name", label: "Diagnosis name", rule: "short_text", value: row?.name || "", required: true, disabled: !canEdit });
      fields.body_region = createFormField({ id: "cat-region", fieldName: "body_region", label: "Body region", rule: "short_text", value: row?.body_region || "", disabled: !canEdit });
      formNodes.push(...Object.values(fields));
    } else if (activeCatId === "measures") {
      try {
        diagnosesList = await apiRequest("/api/catalogues/diagnoses");
      } catch (_e) {
        diagnosesList = [];
      }
      fields.code = createFormField({ id: "cat-code", fieldName: "code", label: "Measure code", rule: "short_code", value: row?.code || "", required: true, disabled: !canEdit });
      fields.name = createFormField({ id: "cat-name", fieldName: "name", label: "Measure name", rule: "short_text", value: row?.name || "", required: true, disabled: !canEdit });
      fields.direction = createFormField({ id: "cat-dir", fieldName: "direction", label: "Direction", type: "select", value: row?.direction || "higher_better", options: enumOptions.outcome_directions, disabled: !canEdit });
      fields.scale_min = createFormField({ id: "cat-min", fieldName: "scale_min", label: "Scale min", rule: "clinical_decimal", value: row?.scale_min ?? "", disabled: !canEdit });
      fields.scale_max = createFormField({ id: "cat-max", fieldName: "scale_max", label: "Scale max", rule: "clinical_decimal", value: row?.scale_max ?? "", disabled: !canEdit });
      fields.unit = createFormField({ id: "cat-unit", fieldName: "unit", label: "Unit", rule: "short_text", value: row?.unit || "", disabled: !canEdit });
      formNodes.push(...Object.values(fields));
      const linked = new Set(row?.diagnosis_ids || []);
      const cbList = el(
        "div",
        { class: "checkbox-list" },
        diagnosesList.map((d) =>
          el("label", { class: "checkbox-row" }, [
            el("input", { type: "checkbox", value: String(d.id), checked: linked.has(d.id), disabled: !canEdit }),
            el("span", { text: d.name }),
          ])
        )
      );
      diagCheckboxes = cbList;
      formNodes.push(el("div", { class: "form-field" }, [el("label", { text: "Linked diagnoses" }), cbList]));
    } else if (activeCatId === "vital_ranges") {
      fields.vital_key = createFormField({ id: "cat-vkey", fieldName: "vital_key", label: "Vital sign", type: "select", value: row?.vital_key || "bp_sys", options: enumOptions.vital_keys, disabled: !canEdit });
      fields.low = createFormField({ id: "cat-low", fieldName: "low", label: "Low threshold", rule: "clinical_decimal", value: row?.low || "", required: true, disabled: !canEdit });
      fields.high = createFormField({ id: "cat-high", fieldName: "high", label: "High threshold", rule: "clinical_decimal", value: row?.high || "", required: true, disabled: !canEdit });
      fields.age_min_years = createFormField({ id: "cat-amin", fieldName: "age_min_years", label: "Min age (years)", type: "number", rule: "vital_age_years", value: row?.age_min_years ?? 0, required: true, disabled: !canEdit });
      fields.age_max_years = createFormField({ id: "cat-amax", fieldName: "age_max_years", label: "Max age (years)", type: "number", rule: "vital_age_years", value: row?.age_max_years ?? 150, required: true, disabled: !canEdit });
      formNodes.push(...Object.values(fields));
    } else if (activeCatId === "ref_items") {
      fields.list_key = createFormField({ id: "cat-lkey", fieldName: "list_key", label: "Dropdown list", type: "select", value: row?.list_key || refListKey, options: enumOptions.ref_list_keys, disabled: !isNew || !canEdit });
      fields.value = createFormField({ id: "cat-val", fieldName: "value", label: "Stored value", rule: "short_text", value: row?.value || "", required: true, disabled: !isNew || !canEdit });
      fields.label = createFormField({ id: "cat-label", fieldName: "label", label: "Display label", rule: "short_text", value: row?.label || "", required: true, disabled: !canEdit });
      fields.sort_order = createFormField({ id: "cat-order", fieldName: "sort_order", label: "Sort order", type: "number", rule: "sort_order", value: row?.sort_order ?? 1, disabled: !canEdit });
      formNodes.push(...Object.values(fields));
    }

    const saveBtn = canEdit
      ? el("button", { type: "submit", class: "btn btn-primary", text: isNew ? "Create" : "Save changes" })
      : null;
    if (saveBtn) formNodes.push(saveBtn);

    const form = el("form", {
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        if (!validateForm(form, errorBox)) return;
        const val = (id) => {
          const input = form.querySelector(`#${id}`);
          if (!input) return null;
          if (input.type === "checkbox") return input.checked;
          return input.value.trim();
        };

        let body = {};
        if (activeCatId === "services") {
          body = {
            name: val("cat-name"),
            kind: val("cat-kind"),
            pricing: val("cat-pricing"),
            price_rupees: val("cat-price"),
            ward_type_value: val("cat-ward") || null,
            tax_enabled: val("cat-tax-on"),
            tax_basis_points: Number(val("cat-tax-bp") || 0),
          };
        } else if (activeCatId === "packages") {
          body = {
            name: val("cat-name"),
            sessions_count: Number(val("cat-sess")),
            valid_days: Number(val("cat-days")),
            price_rupees: val("cat-price"),
            tax_enabled: val("cat-tax-on"),
            tax_basis_points: Number(val("cat-tax-bp") || 0),
          };
        } else if (activeCatId === "exercises") {
          body = {
            name: val("cat-name"),
            body_region: val("cat-region") || null,
            instructions: val("cat-inst") || null,
          };
        } else if (activeCatId === "inventory") {
          body = {
            name: val("cat-name"),
            kind: val("cat-kind"),
            unit: val("cat-unit"),
            reorder_level: Number(val("cat-reorder") || 0),
            mrp_rupees: val("cat-mrp"),
            tax_enabled: val("cat-tax-on"),
            tax_basis_points: Number(val("cat-tax-bp") || 0),
            requires_prescription: val("cat-rx"),
          };
        } else if (activeCatId === "suppliers") {
          body = {
            name: val("cat-name"),
            phone: val("cat-phone") || null,
            email: val("cat-email") || null,
            address: val("cat-addr") || null,
          };
        } else if (activeCatId === "lab_tests") {
          body = {
            name: val("cat-name"),
            group_name: val("cat-group") || null,
            price_rupees: val("cat-price"),
            tax_enabled: val("cat-tax-on"),
            tax_basis_points: Number(val("cat-tax-bp") || 0),
            parameters: labParams
              .filter((p) => (p.name || "").trim())
              .map((p, idx) => ({
                id: p.id || null,
                name: p.name.trim(),
                unit: (p.unit || "").trim() || null,
                ref_low: p.ref_low === "" || p.ref_low === null ? null : p.ref_low,
                ref_high: p.ref_high === "" || p.ref_high === null ? null : p.ref_high,
                sort_order: idx + 1,
              })),
          };
        } else if (activeCatId === "diagnoses") {
          body = {
            name: val("cat-name"),
            body_region: val("cat-region") || null,
          };
        } else if (activeCatId === "measures") {
          const diagIds = diagCheckboxes
            ? Array.from(diagCheckboxes.querySelectorAll("input[type='checkbox']:checked")).map((cb) => Number(cb.value))
            : [];
          body = {
            code: val("cat-code"),
            name: val("cat-name"),
            direction: val("cat-dir"),
            scale_min: val("cat-min") || null,
            scale_max: val("cat-max") || null,
            unit: val("cat-unit") || null,
            diagnosis_ids: diagIds,
          };
        } else if (activeCatId === "vital_ranges") {
          body = {
            vital_key: val("cat-vkey"),
            low: val("cat-low"),
            high: val("cat-high"),
            age_min_years: Number(val("cat-amin")),
            age_max_years: Number(val("cat-amax")),
          };
        } else if (activeCatId === "ref_items") {
          body = isNew
            ? {
                list_key: val("cat-lkey"),
                value: val("cat-val"),
                label: val("cat-label"),
                sort_order: Number(val("cat-order") || 0),
              }
            : {
                label: val("cat-label"),
                sort_order: Number(val("cat-order") || 0),
              };
        }

        if (saveBtn) saveBtn.disabled = true;
        try {
          if (isNew) {
            await apiRequest(cat.endpoint, { method: "POST", body });
            showToast("Item added.");
          } else {
            await apiRequest(`${cat.endpoint}/${row.id}`, { method: "PUT", body });
            showToast("Item updated.");
          }
          closeDrawer();
          await loadRows();
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        } finally {
          if (saveBtn) saveBtn.disabled = false;
        }
      },
    }, formNodes);

    const moreMenu = !isNew && canEdit && cat.canDeactivate
      ? createMoreMenu([
          row.is_active
            ? {
                label: "Deactivate",
                danger: true,
                onClick: async () => {
                  const res = await confirmDialog({
                    title: "Deactivate catalogue item",
                    message: "Deactivate this catalogue entry? Existing historical records remain unchanged.",
                    confirmLabel: "Deactivate",
                    danger: true,
                  });
                  if (!res.confirmed) return;
                  try {
                    await apiRequest(`${cat.endpoint}/${row.id}/deactivate`, { method: "POST" });
                    showToast("Item deactivated.");
                    closeDrawer();
                    await loadRows();
                  } catch (err) {
                    errorBox.textContent = formatApiErrorMessage(err, "Deactivate failed.");
                    errorBox.classList.remove("hidden");
                  }
                },
              }
            : {
                label: "Reactivate",
                onClick: async () => {
                  try {
                    await apiRequest(`${cat.endpoint}/${row.id}`, { method: "PUT", body: { is_active: true } });
                    showToast("Item reactivated.");
                    closeDrawer();
                    await loadRows();
                  } catch (err) {
                    errorBox.textContent = formatApiErrorMessage(err, "Reactivate failed.");
                    errorBox.classList.remove("hidden");
                  }
                },
              },
        ])
      : null;

    openDrawer({
      title: isNew ? `Add: ${cat.label}` : (row.name || row.label || row.vital_key || cat.label),
      headerExtra: moreMenu,
      body: form,
    });
  }

  function renderPicker() {
    clear(leftList);
    for (const cat of CATEGORIES) {
      leftList.appendChild(
        el("button", {
          type: "button",
          class: `split-list-btn ${cat.id === activeCatId ? "active" : ""}`,
          onClick: () => {
            closeDrawer();
            activeCatId = cat.id;
            searchText = "";
            renderPicker();
            renderFilterBar();
            loadRows();
          },
        }, [el("span", { text: cat.label })])
      );
    }
  }

  function renderFilterBar() {
    clear(filterSlot);
    const cat = getCategory();
    const group = el("div", { class: "toolbar-group" });
    if (cat.searchable) {
      group.appendChild(
        createInput({
          type: "search",
          fieldName: "q",
          rule: "search_query",
          placeholder: `Search ${cat.label.toLowerCase()}`,
          value: searchText,
          onInput: (ev) => {
            if (!validateControl(ev.target)) return;
            searchText = ev.target.value.trim();
            loadRows();
          },
        })
      );
    }
    if (cat.id === "ref_items") {
      group.appendChild(
        el(
          "select",
          {
            class: "form-control",
            onChange: (ev) => {
              refListKey = ev.target.value;
              loadRows();
            },
          },
          enumOptions.ref_list_keys.map((item) =>
            el("option", { value: item.value, text: item.label, selected: item.value === refListKey })
          )
        )
      );
    }
    filterSlot.appendChild(group);
    if (canEdit) {
      filterSlot.appendChild(
        el("button", {
          type: "button",
          class: "btn btn-primary",
          text: "Add",
          onClick: () => openEditDrawer(null),
        })
      );
    }
  }

  async function loadRows() {
    renderLoading(tableSlot, "Loading catalogue...");
    const cat = getCategory();
    const params = new URLSearchParams();
    if (cat.searchable && searchText) params.set("q", searchText);
    if (cat.id === "ref_items" && refListKey) params.set("list_key", refListKey);
    const qs = params.toString() ? `?${params.toString()}` : "";
    try {
      if (!optionsLoaded) {
        enumOptions = await apiRequest("/api/catalogues/options");
        optionsLoaded = true;
        renderFilterBar();
      }
      rows = await apiRequest(`${cat.endpoint}${qs}`);
      clear(tableSlot);
      tableSlot.appendChild(
        createTable({
          columns: getColumns(activeCatId),
          rows,
          onRowClick: openEditDrawer,
          emptyText: `No entries in ${cat.label}. Use Add to create one.`,
        })
      );
    } catch (err) {
      renderError(tableSlot, err.message || "Failed to load catalogue.", loadRows);
    }
  }

  clear(container);
  rightArea.appendChild(filterSlot);
  rightArea.appendChild(tableSlot);
  renderPicker();
  renderFilterBar();
  container.appendChild(el("div", { class: "split-layout" }, [leftList, rightArea]));
  loadRows();
}
