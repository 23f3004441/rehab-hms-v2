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
import { EQUIPMENT_DUE_STATE_LABELS, EQUIPMENT_STATUS_LABELS, SAMPLE_TYPE_LABELS, labelFor, optionsFromLabels } from "../labels.js";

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
  { id: "diagnostic_centres", label: "Diagnostic centres", endpoint: "/api/catalogues/diagnostic-centres", searchable: true, canDeactivate: true },
  { id: "therapy_templates", label: "Therapy templates", endpoint: "/api/catalogues/therapy-templates", searchable: true, canDeactivate: true },
  { id: "equipment_due", label: "Equipment service due", endpoint: "/api/catalogues/equipment/due-soon", searchable: false, canDeactivate: false, readOnly: true },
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
        { label: "Default sets", render: (r) => (r.default_sets ?? "-") },
        { label: "Default reps", render: (r) => (r.default_reps ?? "-") },
        { label: "Status", render: (r) => statusBadge(r.is_active) },
      ];
    case "inventory":
      return [
        { label: "Code", render: (r) => el("span", { class: "mono", text: r.code }) },
        { label: "Name", key: "name" },
        { label: "Kind", key: "kind" },
        { label: "Unit", key: "unit" },
        { label: "MRP (Rs.)", render: (r) => `Rs. ${r.mrp_rupees}` },
        { label: "Serial number", render: (r) => r.serial_number || "-" },
        { label: "Next service due", render: (r) => r.next_service_due || "-" },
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
        { label: "Sample", render: (r) => (r.sample_type ? labelFor(SAMPLE_TYPE_LABELS, r.sample_type) : "-") },
        { label: "Fasting", render: (r) => (r.fasting_required ? "Yes" : "No") },
        { label: "Turnaround (hours)", render: (r) => (r.turnaround_hours ?? "-") },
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
        { label: "Version", key: "version" },
        { label: "Status", render: (r) => statusBadge(r.is_active) },
      ];
    case "diagnostic_centres":
      return [
        { label: "Code", render: (r) => el("span", { class: "mono", text: r.code }) },
        { label: "Name", key: "name" },
        { label: "Contact person", render: (r) => r.contact_person || "-" },
        { label: "Phone", render: (r) => r.phone || "-" },
        { label: "Status", render: (r) => statusBadge(r.is_active) },
      ];
    case "therapy_templates":
      return [
        { label: "Code", render: (r) => el("span", { class: "mono", text: r.code }) },
        { label: "Name", key: "name" },
        { label: "Body region", render: (r) => r.body_region || "-" },
        { label: "Exercises", render: (r) => String((r.exercises || []).length) },
        { label: "Status", render: (r) => statusBadge(r.is_active) },
      ];
    case "equipment_due":
      return [
        { label: "Code", render: (r) => el("span", { class: "mono", text: r.code }) },
        { label: "Equipment", key: "name" },
        { label: "Serial number", render: (r) => r.serial_number || "-" },
        { label: "Next service due", key: "next_service_due" },
        { label: "Days left", render: (r) => String(r.days_until_due) },
        { label: "State", render: (r) => el("span", { class: `badge ${r.state === "overdue" ? "badge-inactive" : "badge-active"}`, text: labelFor(EQUIPMENT_DUE_STATE_LABELS, r.state) }) },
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
  let exerciseChoices = [];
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
    let tplExercises = [];
    let tplWrap = null;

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
      fields.default_sets = createFormField({ id: "cat-dsets", fieldName: "default_sets", label: "Default sets", rule: "default_sets", value: row?.default_sets ?? "", disabled: !canEdit, help: "Pre-filled when this exercise is added to a session. Optional." });
      fields.default_reps = createFormField({ id: "cat-dreps", fieldName: "default_reps", label: "Default reps", rule: "default_reps", value: row?.default_reps ?? "", disabled: !canEdit });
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
      const equipFields = {
        serial_number: createFormField({ id: "cat-serial", fieldName: "serial_number", label: "Serial number", rule: "short_text", value: row?.serial_number || "", disabled: !canEdit }),
        last_service_date: createFormField({ id: "cat-lastsvc", fieldName: "last_service_date", label: "Last service date", type: "date", value: row?.last_service_date || "", disabled: !canEdit }),
        next_service_due: createFormField({ id: "cat-nextsvc", fieldName: "next_service_due", label: "Next service due", type: "date", value: row?.next_service_due || "", disabled: !canEdit }),
        equipment_status: createFormField({ id: "cat-eqstatus", fieldName: "equipment_status", label: "Equipment status", type: "select", value: row?.equipment_status || "in_service", options: optionsFromLabels(EQUIPMENT_STATUS_LABELS), disabled: !canEdit }),
      };
      const equipBox = el("div", { class: "stack-gap" }, Object.values(equipFields));
      const equipNote = el("div", { class: "muted", text: "Serial number and service dates apply only to items of kind Equipment." });
      const syncEquip = () => {
        const isEquip = fields.kind.querySelector("#cat-kind").value === "equipment";
        equipBox.classList.toggle("hidden", !isEquip);
        equipNote.classList.toggle("hidden", isEquip);
      };
      fields.kind.querySelector("#cat-kind").addEventListener("change", syncEquip);
      syncEquip();
      formNodes.push(equipNote, equipBox);
    } else if (activeCatId === "suppliers") {
      fields.name = createFormField({ id: "cat-name", fieldName: "name", label: "Supplier name", rule: "short_text", value: row?.name || "", required: true, disabled: !canEdit });
      fields.phone = createFormField({ id: "cat-phone", fieldName: "phone", label: "Phone", rule: "phone_org", value: row?.phone || "", disabled: !canEdit });
      fields.email = createFormField({ id: "cat-email", fieldName: "email", label: "Email", type: "email", rule: "email", value: row?.email || "", disabled: !canEdit });
      fields.address = createFormField({ id: "cat-addr", fieldName: "address", label: "Address", type: "textarea", rule: "long_text", value: row?.address || "", disabled: !canEdit });
      formNodes.push(...Object.values(fields));
    } else if (activeCatId === "lab_tests") {
      fields.name = createFormField({ id: "cat-name", fieldName: "name", label: "Test name", rule: "short_text", value: row?.name || "", required: true, disabled: !canEdit });
      fields.group_name = createFormField({ id: "cat-group", fieldName: "group_name", label: "Group name", rule: "short_text", value: row?.group_name || "", disabled: !canEdit });
      fields.sample_type = createFormField({ id: "cat-sample", fieldName: "sample_type", label: "Sample type", type: "select", value: row?.sample_type || "", options: optionsFromLabels(SAMPLE_TYPE_LABELS, { blank: "Not specified" }), disabled: !canEdit });
      fields.fasting_required = createFormField({ id: "cat-fasting", fieldName: "fasting_required", label: "Fasting required", type: "checkbox", value: row?.fasting_required || false, disabled: !canEdit });
      fields.turnaround_hours = createFormField({ id: "cat-tat", fieldName: "turnaround_hours", label: "Turnaround (hours)", rule: "turnaround_hours", value: row?.turnaround_hours ?? "", disabled: !canEdit });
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
      fields.version = createFormField({ id: "cat-ver", fieldName: "version", label: "Measure version", rule: "short_text", value: row?.version || "1", disabled: !canEdit, help: "Saved with every reading so older results stay comparable." });
      fields.uses_region = createFormField({ id: "cat-uregion", fieldName: "uses_region", label: "Measured per body region", type: "checkbox", value: row?.uses_region || false, disabled: !canEdit });
      fields.uses_side = createFormField({ id: "cat-uside", fieldName: "uses_side", label: "Measured per side (left or right)", type: "checkbox", value: row?.uses_side || false, disabled: !canEdit });
      fields.uses_movement = createFormField({ id: "cat-umove", fieldName: "uses_movement", label: "Measured per movement", type: "checkbox", value: row?.uses_movement || false, disabled: !canEdit });
      fields.keywords = createFormField({ id: "cat-kw", fieldName: "keywords", label: "Suggestion keywords", rule: "short_text", value: row?.keywords || "", disabled: !canEdit, help: "Comma separated. Used only to suggest this measure; it is never added automatically." });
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
    } else if (activeCatId === "diagnostic_centres") {
      fields.name = createFormField({ id: "cat-name", fieldName: "name", label: "Centre name", rule: "short_text", value: row?.name || "", required: true, disabled: !canEdit });
      fields.contact_person = createFormField({ id: "cat-contact", fieldName: "contact_person", label: "Contact person", rule: "person_name", value: row?.contact_person || "", disabled: !canEdit });
      fields.phone = createFormField({ id: "cat-phone", fieldName: "phone", label: "Phone", rule: "phone_org", value: row?.phone || "", disabled: !canEdit });
      fields.email = createFormField({ id: "cat-email", fieldName: "email", label: "Email", type: "email", rule: "email", value: row?.email || "", disabled: !canEdit });
      fields.address = createFormField({ id: "cat-addr", fieldName: "address", label: "Address", type: "textarea", rule: "long_text", value: row?.address || "", disabled: !canEdit });
      formNodes.push(...Object.values(fields));
    } else if (activeCatId === "therapy_templates") {
      try {
        exerciseChoices = (await apiRequest("/api/catalogues/exercises")).filter((x) => x.is_active);
      } catch (_e) {
        exerciseChoices = [];
      }
      tplExercises = isNew ? [] : (row.exercises || []).map((x) => ({ exercise_id: x.exercise_id, sets: x.sets ?? "", reps: x.reps ?? "" }));
      fields.name = createFormField({ id: "cat-name", fieldName: "name", label: "Template name", rule: "short_text", value: row?.name || "", required: true, disabled: !canEdit });
      fields.body_region = createFormField({ id: "cat-region", fieldName: "body_region", label: "Body region", rule: "short_text", value: row?.body_region || "", disabled: !canEdit });
      fields.note_text = createFormField({ id: "cat-note", fieldName: "note_text", label: "Session note text", type: "textarea", rule: "long_text", value: row?.note_text || "", required: true, disabled: !canEdit });
      fields.modalities = createFormField({ id: "cat-mod", fieldName: "modalities", label: "Modalities", rule: "short_text", value: row?.modalities || "", disabled: !canEdit, help: "For example: Ice, TENS, Ultrasound." });
      formNodes.push(...Object.values(fields));
      tplWrap = el("div", { class: "stack-gap" });
      const drawTpl = () => {
        clear(tplWrap);
        tplWrap.appendChild(el("div", { class: "section-heading", text: "Exercises in this template" }));
        if (!tplExercises.length) tplWrap.appendChild(el("div", { class: "muted", text: "No exercises added yet." }));
        tplExercises.forEach((line, idx) => {
          const used = new Set(tplExercises.map((l, i) => (i === idx ? null : String(l.exercise_id))));
          const choices = exerciseChoices.filter((x) => !used.has(String(x.id)));
          const sel = el("select", { class: "form-control", disabled: !canEdit, onChange: (e) => {
            line.exercise_id = Number(e.target.value);
            const ex = exerciseChoices.find((x) => x.id === line.exercise_id);
            if (ex) { line.sets = ex.default_sets ?? ""; line.reps = ex.default_reps ?? ""; }
            drawTpl();
          } }, [el("option", { value: "", text: "Choose an exercise", selected: !line.exercise_id })].concat(
            choices.map((x) => el("option", { value: String(x.id), text: x.name, selected: x.id === line.exercise_id }))));
          const sets = createInput({ fieldName: `exercises.${idx}.sets`, rule: "default_sets", placeholder: "Sets", value: String(line.sets ?? ""), disabled: !canEdit, onInput: (e) => { line.sets = e.target.value; } });
          const reps = createInput({ fieldName: `exercises.${idx}.reps`, rule: "default_reps", placeholder: "Reps", value: String(line.reps ?? ""), disabled: !canEdit, onInput: (e) => { line.reps = e.target.value; } });
          const rem = canEdit ? el("button", { type: "button", class: "btn btn-sm btn-danger", text: "Remove", onClick: () => { tplExercises.splice(idx, 1); drawTpl(); } }) : null;
          tplWrap.appendChild(el("div", { class: "soft-panel stack-gap" }, [el("div", { class: "form-grid" }, [el("div", { class: "form-field" }, [sel]), el("div", { class: "form-field" }, [sets]), el("div", { class: "form-field" }, [reps])]), rem]));
        });
        if (canEdit) tplWrap.appendChild(el("button", { type: "button", class: "btn btn-sm", text: "Add exercise", onClick: () => { tplExercises.push({ exercise_id: 0, sets: "", reps: "" }); drawTpl(); } }));
      };
      drawTpl();
      formNodes.push(tplWrap);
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
        if (saveBtn && saveBtn.disabled) return;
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
            default_sets: val("cat-dsets") ? Number(val("cat-dsets")) : null,
            default_reps: val("cat-dreps") ? Number(val("cat-dreps")) : null,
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
            serial_number: val("cat-kind") === "equipment" ? (val("cat-serial") || null) : null,
            last_service_date: val("cat-kind") === "equipment" ? (val("cat-lastsvc") || null) : null,
            next_service_due: val("cat-kind") === "equipment" ? (val("cat-nextsvc") || null) : null,
            equipment_status: val("cat-kind") === "equipment" ? val("cat-eqstatus") : null,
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
            sample_type: val("cat-sample") || null,
            fasting_required: val("cat-fasting"),
            turnaround_hours: val("cat-tat") ? Number(val("cat-tat")) : null,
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
            version: val("cat-ver") || "1",
            uses_region: val("cat-uregion"),
            uses_side: val("cat-uside"),
            uses_movement: val("cat-umove"),
            keywords: val("cat-kw") || null,
            diagnosis_ids: diagIds,
          };
        } else if (activeCatId === "diagnostic_centres") {
          body = { name: val("cat-name"), contact_person: val("cat-contact") || null, phone: val("cat-phone") || null, email: val("cat-email") || null, address: val("cat-addr") || null };
        } else if (activeCatId === "therapy_templates") {
          if (tplExercises.some((l) => !l.exercise_id)) {
            errorBox.textContent = "Choose an exercise for every row, or remove the empty rows.";
            errorBox.classList.remove("hidden");
            return;
          }
          body = {
            name: val("cat-name"),
            body_region: val("cat-region") || null,
            note_text: val("cat-note"),
            modalities: val("cat-mod") || null,
            exercises: tplExercises.map((l) => ({ exercise_id: l.exercise_id, sets: l.sets === "" ? null : Number(l.sets), reps: l.reps === "" ? null : Number(l.reps) })),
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
    if (canEdit && !cat.readOnly) {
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
      const loaded = await apiRequest(`${cat.endpoint}${qs}`);
      rows = Array.isArray(loaded) ? loaded : loaded.items;
      clear(tableSlot);
      if (cat.id === "equipment_due") {
        tableSlot.appendChild(el("div", { class: "muted", text: `Equipment overdue or due within ${loaded.window_days} days (as of ${loaded.today}). Set service dates on the Inventory items page.` }));
      }
      tableSlot.appendChild(
        createTable({
          columns: getColumns(activeCatId),
          rows,
          onRowClick: cat.readOnly ? undefined : openEditDrawer,
          emptyText: cat.readOnly ? "No equipment is due for service." : `No entries in ${cat.label}. Use Add to create one.`,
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
