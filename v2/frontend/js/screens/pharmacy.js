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
  openDrawer,
  openModal,
  renderError,
  renderLoading,
  showToast,
} from "../ui.js";
import { applyFormApiErrors, validateControl, validateForm } from "../validate.js";

const TABS = ["Dispense Queue", "Stock & Batches", "Purchase Orders", "Items & Suppliers"];

function formatDateTime(isoStr) {
  if (!isoStr) return "-";
  const d = new Date(isoStr);
  return Number.isNaN(d.getTime()) ? String(isoStr) : d.toLocaleString();
}

function statusBadge(status) {
  const map = {
    pending: "badge-notice",
    part_dispensed: "badge-soft",
    dispensed: "badge-active",
    draft: "badge-soft",
    ordered: "badge-notice",
    part_received: "badge-soft",
    received: "badge-active",
    cancelled: "badge-inactive",
    active: "badge-active",
    inactive: "badge-inactive",
  };
  return el("span", {
    class: `badge ${map[status] || "badge-soft"}`,
    text: String(status || "-").replace("_", " "),
  });
}

export function renderPharmacyScreen(container, ctx) {
  const perms = ctx.me.permissions || {};
  const canEdit = (perms.pharmacy || "none") === "edit";
  const canListPatients = ["view", "edit", "yes"].includes(perms["patients.list"] || "none");
  const canPrescribe = canListPatients && (
    canEdit ||
    (perms.assessment || "none") === "edit" ||
    (perms["careplan.clinical"] || "none") === "edit"
  );

  let activeTab = TABS.includes(ctx.pharmacyTab) ? ctx.pharmacyTab : "Dispense Queue";
  let options = null;

  clear(container);
  const header = el("div", { class: "page-header" }, [
    el("h1", { class: "page-title", text: "Pharmacy" }),
  ]);
  const tabBar = el("div", { class: "tab-bar", role: "tablist" });
  const tabHost = el("div");
  container.append(header, tabBar, tabHost);

  async function ensureOptions() {
    if (options) return options;
    options = await apiRequest("/api/pharmacy/options");
    return options;
  }

  function renderTabs() {
    clear(tabBar);
    for (const tabName of TABS) {
      tabBar.appendChild(
        el("button", {
          type: "button",
          role: "tab",
          "aria-selected": String(activeTab === tabName),
          class: `tab-btn ${activeTab === tabName ? "active" : ""}`,
          text: tabName,
          onClick: () => {
            closeDrawer();
            activeTab = tabName;
            ctx.pharmacyTab = tabName;
            renderTabs();
            renderBody();
          },
        })
      );
    }
  }

  // ---- Tab 1: Dispense Queue (patients sent via prescriptions) ----
  async function openNewPrescriptionModal(onCreated) {
    const itemsList = await apiRequest("/api/pharmacy/items?active_only=true");
    const errorBox = el("div", { class: "error-box hidden" });
    let pickedPatient = null;

    const ptSearch = createInput({
      id: "rx-pt-search",
      type: "search",
      rule: "search_query",
      placeholder: "Search patient by name, code, or phone...",
    });
    const ptResults = el("div", { class: "stack-gap hidden" });
    const ptSelected = el("div", { class: "soft-panel hidden" });

    function selectPt(pt) {
      pickedPatient = pt;
      clear(ptResults);
      ptResults.classList.add("hidden");
      if (pt) {
        clear(ptSelected);
        ptSelected.classList.remove("hidden");
        ptSelected.appendChild(
          el("div", { class: "inline-gap" }, [
            el("strong", { text: `${pt.full_name} (${pt.code})` }),
            el("button", { type: "button", class: "btn btn-sm", text: "Change", onClick: () => selectPt(null) }),
          ])
        );
      } else {
        ptSelected.classList.add("hidden");
      }
    }

    async function searchPts() {
      const q = ptSearch.value.trim();
      if (!q) return;
      const res = await apiRequest(`/api/patients?q=${encodeURIComponent(q)}&page_size=10`);
      clear(ptResults);
      ptResults.classList.remove("hidden");
      for (const p of res.items || []) {
        ptResults.appendChild(
          el("button", {
            type: "button",
            class: "split-list-btn",
            onClick: () => selectPt(p),
          }, [el("span", { text: `${p.full_name} (${p.code})` }), el("span", { class: "form-help", text: p.masked_phone })])
        );
      }
    }

    const fItem = createFormField({
      id: "rx-item",
      fieldName: "item_id",
      label: "Medication / Item",
      type: "select",
      required: true,
      options: [
        { value: "", label: "Select item" },
        ...itemsList.map((i) => ({ value: String(i.id), label: `${i.name} (${i.unit}, Rs. ${i.mrp_rupees})` })),
      ],
    });
    const fQty = createFormField({ id: "rx-qty", fieldName: "qty", label: "Quantity", type: "number", value: "1", rule: "sessions_count", required: true });
    const fDose = createFormField({ id: "rx-dose", fieldName: "dose", label: "Dose", rule: "short_text", placeholder: "e.g. 1 tab" });
    const fFreq = createFormField({ id: "rx-freq", fieldName: "frequency", label: "Frequency", rule: "short_text", placeholder: "e.g. BD" });
    const fDur = createFormField({ id: "rx-dur", fieldName: "duration", label: "Duration", rule: "short_text", placeholder: "e.g. 5 days" });
    const fNotes = createFormField({ id: "rx-notes", fieldName: "notes", label: "Notes", type: "textarea", rule: "long_text" });

    const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Create prescription" });
    const form = el("form", {
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        if (!pickedPatient) {
          errorBox.textContent = "Please select a patient.";
          errorBox.classList.remove("hidden");
          return;
        }
        if (!validateForm(form, errorBox)) return;
        submitBtn.disabled = true;
        try {
          const rx = await apiRequest("/api/pharmacy/prescriptions", {
            method: "POST",
            body: {
              patient_id: pickedPatient.id,
              notes: fNotes.querySelector("#rx-notes").value.trim() || null,
              items: [
                {
                  item_id: Number(fItem.querySelector("#rx-item").value),
                  qty: Number(fQty.querySelector("#rx-qty").value),
                  dose: fDose.querySelector("#rx-dose").value.trim() || null,
                  frequency: fFreq.querySelector("#rx-freq").value.trim() || null,
                  duration: fDur.querySelector("#rx-dur").value.trim() || null,
                },
              ],
            },
          });
          modal.close();
          showToast(`Created ${rx.code}.`);
          if (onCreated) await onCreated();
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        } finally {
          submitBtn.disabled = false;
        }
      },
    }, [
      errorBox,
      el("div", { class: "form-field" }, [
        el("label", { for: "rx-pt-search", text: "Patient *" }),
        el("div", { class: "inline-gap" }, [ptSearch, el("button", { type: "button", class: "btn btn-sm", text: "Find", onClick: searchPts })]),
        ptSelected,
        ptResults,
      ]),
      fItem,
      el("div", { class: "form-grid" }, [fQty, fDose, fFreq, fDur]),
      fNotes,
      submitBtn,
    ]);
    const modal = openModal({ title: "New prescription", body: form });
  }

  function openPrescriptionDrawer(rxId, onUpdated) {
    const bodyHost = el("div", { class: "stack-gap" });
    openDrawer({ title: "Prescription & Dispense", body: bodyHost });

    async function refresh() {
      renderLoading(bodyHost, "Loading prescription...");
      try {
        const rx = await apiRequest(`/api/pharmacy/prescriptions/${rxId}`);
        renderDetail(rx);
      } catch (err) {
        renderError(bodyHost, err.message || "Could not load prescription.", refresh);
      }
    }

    function renderDetail(rx) {
      clear(bodyHost);

      const allergyBanner =
        rx.allergies && rx.allergies.length > 0
          ? el("div", { class: rx.has_severe_allergy ? "error-box" : "notice-box" }, [
              el("strong", { text: rx.has_severe_allergy ? "Severe patient allergy alert: " : "Allergy notice: " }),
              el("span", {
                text: rx.allergies.map((a) => `${a.substance} (${a.severity}${a.reaction ? `: ${a.reaction}` : ""})`).join(", "),
              }),
            ])
          : null;

      const summary = el("div", { class: "soft-panel stack-gap" }, [
        el("div", { class: "toolbar" }, [
          el("div", { class: "inline-gap" }, [
            el("strong", { class: "mono", text: rx.code }),
            statusBadge(rx.status),
          ]),
          canEdit && rx.status === "pending"
            ? createMoreMenu([
                {
                  label: "Cancel prescription",
                  danger: true,
                  onClick: async () => {
                    const ans = await confirmDialog({
                      title: `Cancel ${rx.code}`,
                      message: "Enter a reason (10 to 500 characters) to cancel this prescription:",
                      confirmLabel: "Cancel prescription",
                      danger: true,
                      requireReason: true,
                      reasonRule: "reason_500",
                    });
                    if (!ans.confirmed) return;
                    try {
                      await apiRequest(`/api/pharmacy/prescriptions/${rx.id}/cancel`, {
                        method: "POST",
                        body: { reason: ans.reason },
                      });
                      showToast("Prescription cancelled.");
                      await refresh();
                      if (onUpdated) await onUpdated();
                    } catch (err) {
                      showToast(err.message || "Could not cancel prescription.", "error");
                    }
                  },
                },
              ])
            : null,
        ]),
        el("div", { text: `Patient: ${rx.patient_name} (${rx.patient_code})` }),
        el("div", { class: "form-help", text: `Prescriber: ${rx.prescriber_name} | Created: ${formatDateTime(rx.created_at)}` }),
        rx.notes ? el("div", { class: "form-help", text: `Notes: ${rx.notes}` }) : null,
      ]);

      bodyHost.append(allergyBanner, summary);

      const errorBox = el("div", { class: "error-box hidden" });
      const dispenseControls = [];

      const itemsList = el("div", { class: "stack-gap" });
      for (const item of rx.items || []) {
        const card = el("div", { class: "card stack-gap" }, [
          el("div", { class: "inline-gap" }, [
            el("strong", { text: `${item.item_name} (${item.item_code})` }),
            el("span", { class: "badge badge-soft", text: `Ordered: ${item.qty} | Remaining: ${item.qty_remaining}` }),
          ]),
          el("div", {
            class: "form-help",
            text: [item.dose, item.frequency, item.duration, item.instructions].filter(Boolean).join(" | ") || "No extra instructions",
          }),
        ]);

        if (canEdit && item.qty_remaining > 0 && (rx.status === "pending" || rx.status === "part_dispensed")) {
          const batches = item.available_batches || [];
          const fBatch = createFormField({
            id: `disp-batch-${item.id}`,
            label: "Batch",
            type: "select",
            options:
              batches.length > 0
                ? batches.map((b) => ({
                    value: String(b.id),
                    label: `${b.batch_no} (On hand: ${b.qty_on_hand}${b.expiry_date ? `, Exp: ${b.expiry_date}` : ""})`,
                  }))
                : [{ value: "", label: "No available stock batches" }],
          });
          const fQty = createFormField({
            id: `disp-qty-${item.id}`,
            label: "Qty to dispense",
            type: "number",
            value: String(item.qty_remaining),
            rule: "sessions_count",
          });
          dispenseControls.push({ item, fBatch, fQty });
          card.appendChild(el("div", { class: "form-grid" }, [fBatch, fQty]));
        }

        if (item.dispenses && item.dispenses.length > 0) {
          card.appendChild(
            createTable({
              columns: [
                { label: "Batch", key: "batch_no" },
                { label: "Qty", key: "qty" },
                { label: "By", key: "dispensed_by_staff_name" },
                { label: "At", render: (r) => formatDateTime(r.at) },
              ],
              rows: item.dispenses,
            })
          );
        }
        itemsList.appendChild(card);
      }

      if (dispenseControls.length > 0) {
        const fOverride = rx.has_severe_allergy
          ? createFormField({
              id: "disp-allergy-override",
              fieldName: "allergy_override_reason",
              label: "Allergy override reason (required due to severe allergy)",
              type: "textarea",
              rule: "reason_500",
              required: true,
            })
          : null;
        const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Dispense & bill" });
        const form = el("form", {
          class: "stack-gap",
          noValidate: true,
          onSubmit: async (ev) => {
            ev.preventDefault();
            if (!validateForm(form, errorBox)) return;
            const lines = [];
            for (const c of dispenseControls) {
              const bVal = c.fBatch.querySelector(`#disp-batch-${c.item.id}`).value;
              const qVal = Number(c.fQty.querySelector(`#disp-qty-${c.item.id}`).value);
              if (bVal && qVal > 0) {
                lines.push({ prescription_item_id: c.item.id, batch_id: Number(bVal), qty: qVal });
              }
            }
            if (!lines.length) {
              errorBox.textContent = "Select a stock batch and quantity to dispense.";
              errorBox.classList.remove("hidden");
              return;
            }
            submitBtn.disabled = true;
            try {
              await apiRequest(`/api/pharmacy/prescriptions/${rx.id}/dispense`, {
                method: "POST",
                body: {
                  lines,
                  allergy_override_reason: fOverride ? fOverride.querySelector("#disp-allergy-override").value.trim() : null,
                },
              });
              showToast("Medication dispensed and billed to patient draft invoice.");
              await refresh();
              if (onUpdated) await onUpdated();
            } catch (err) {
              applyFormApiErrors(form, err, errorBox);
            } finally {
              submitBtn.disabled = false;
            }
          },
        }, [errorBox, itemsList, fOverride, submitBtn]);
        bodyHost.appendChild(form);
      } else {
        bodyHost.appendChild(itemsList);
      }
    }

    refresh();
  }

  function renderDispenseTab(host) {
    let q = "";
    let statusFilter = "";
    clear(host);

    const searchInput = createInput({
      type: "search",
      fieldName: "q",
      rule: "search_query",
      placeholder: "Search RX code, patient name, or code",
      onKeydown: (ev) => {
        if (ev.key === "Enter") {
          if (!validateControl(searchInput)) return;
          q = searchInput.value.trim();
          load();
        }
      },
    });
    const statusSel = el("select", {
      class: "form-control",
      onChange: () => {
        statusFilter = statusSel.value;
        load();
      },
    }, [
      el("option", { value: "", text: "All statuses" }),
      el("option", { value: "pending", text: "Pending" }),
      el("option", { value: "part_dispensed", text: "Part dispensed" }),
      el("option", { value: "dispensed", text: "Dispensed" }),
      el("option", { value: "cancelled", text: "Cancelled" }),
    ]);

    const toolbar = el("div", { class: "toolbar" }, [
      el("div", { class: "toolbar-group" }, [
        el("div", { class: "form-field" }, [searchInput]),
        el("button", {
          type: "button",
          class: "btn",
          text: "Search",
          onClick: () => {
            if (!validateControl(searchInput)) return;
            q = searchInput.value.trim();
            load();
          },
        }),
        statusSel,
      ]),
      canPrescribe
        ? el("button", {
            type: "button",
            class: "btn btn-primary",
            text: "New prescription",
            onClick: () => openNewPrescriptionModal(() => load()),
          })
        : null,
    ]);
    const tableSlot = el("div");
    host.append(toolbar, tableSlot);

    async function load() {
      renderLoading(tableSlot, "Loading prescriptions...");
      try {
        const params = new URLSearchParams();
        if (q) params.set("q", q);
        if (statusFilter) params.set("status", statusFilter);
        const res = await apiRequest(`/api/pharmacy/prescriptions?${params.toString()}`);
        clear(tableSlot);
        tableSlot.appendChild(
          createTable({
            columns: [
              { label: "RX Code", render: (r) => el("span", { class: "mono", text: r.code }) },
              { label: "Patient", render: (r) => `${r.patient_name} (${r.patient_code})` },
              { label: "Prescriber", key: "prescriber_name" },
              { label: "Items", render: (r) => String((r.items || []).length) },
              { label: "Status", render: (r) => statusBadge(r.status) },
              { label: "Created", render: (r) => formatDateTime(r.created_at) },
            ],
            rows: res.items || [],
            onRowClick: (r) => openPrescriptionDrawer(r.id, load),
            emptyText: "No prescriptions sent to pharmacy.",
          })
        );
      } catch (err) {
        renderError(tableSlot, err.message || "Could not load prescriptions.", load);
      }
    }

    load();
  }

  // ---- Tab 2: Stock & Batches ----
  async function openStockAdjustModal(itemsList, preselectedItemId = null, onSaved = null) {
    const opts = await ensureOptions();
    const errorBox = el("div", { class: "error-box hidden" });
    const fItem = createFormField({
      id: "sa-item",
      fieldName: "item_id",
      label: "Inventory item",
      type: "select",
      required: true,
      value: preselectedItemId ? String(preselectedItemId) : "",
      options: [
        { value: "", label: "Select item" },
        ...itemsList.map((s) => ({ value: String(s.item.id), label: `${s.item.name} (${s.item.code})` })),
      ],
    });
    const fBatch = createFormField({ id: "sa-batch", fieldName: "batch_no", label: "Batch number", rule: "short_code", required: true });
    const fExp = createFormField({ id: "sa-exp", fieldName: "expiry_date", label: "Expiry date", type: "date", rule: "due_date" });
    const fCost = createFormField({ id: "sa-cost", fieldName: "cost_rupees", label: "Unit cost (Rs.)", rule: "money", value: "0.00" });
    const fDelta = createFormField({ id: "sa-delta", fieldName: "qty_delta", label: "Quantity delta (+ add / - deduct)", type: "number", required: true });
    const fType = createFormField({
      id: "sa-type",
      fieldName: "movement_reason",
      label: "Movement type",
      type: "select",
      value: "receipt",
      required: true,
      options: (opts.movement_reasons || []).filter((m) => ["receipt", "adjustment", "return", "usage"].includes(m.value)),
    });
    const fReason = createFormField({ id: "sa-reason", fieldName: "reason", label: "Reason", type: "textarea", rule: "reason_500", required: true });

    const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Save stock movement" });
    const form = el("form", {
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        if (!validateForm(form, errorBox)) return;
        submitBtn.disabled = true;
        try {
          await apiRequest("/api/pharmacy/stock/adjust", {
            method: "POST",
            body: {
              item_id: Number(fItem.querySelector("#sa-item").value),
              batch_no: fBatch.querySelector("#sa-batch").value.trim(),
              expiry_date: fExp.querySelector("#sa-exp").value || null,
              cost_rupees: fCost.querySelector("#sa-cost").value.trim() || "0.00",
              qty_delta: Number(fDelta.querySelector("#sa-delta").value),
              movement_reason: fType.querySelector("#sa-type").value,
              reason: fReason.querySelector("#sa-reason").value.trim(),
            },
          });
          modal.close();
          showToast("Stock updated.");
          if (onSaved) await onSaved();
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        } finally {
          submitBtn.disabled = false;
        }
      },
    }, [errorBox, fItem, el("div", { class: "form-grid" }, [fBatch, fExp, fCost]), el("div", { class: "form-grid" }, [fDelta, fType]), fReason, submitBtn]);

    const modal = openModal({ title: "Stock receipt / adjustment", body: form });
  }

  function renderStockTab(host) {
    let q = "";
    let lowOnly = false;
    let stockRows = [];
    clear(host);

    const searchInput = createInput({
      type: "search",
      fieldName: "q",
      rule: "search_query",
      placeholder: "Search item name or code",
      onKeydown: (ev) => {
        if (ev.key === "Enter") {
          if (!validateControl(searchInput)) return;
          q = searchInput.value.trim();
          load();
        }
      },
    });
    const lowChip = el("button", {
      type: "button",
      class: "chip-btn",
      text: "Low stock only",
      onClick: () => {
        lowOnly = !lowOnly;
        lowChip.classList.toggle("active", lowOnly);
        load();
      },
    });
    const toolbar = el("div", { class: "toolbar" }, [
      el("div", { class: "toolbar-group" }, [
        el("div", { class: "form-field" }, [searchInput]),
        el("button", {
          type: "button",
          class: "btn",
          text: "Search",
          onClick: () => {
            if (!validateControl(searchInput)) return;
            q = searchInput.value.trim();
            load();
          },
        }),
        lowChip,
      ]),
      canEdit
        ? el("button", {
            type: "button",
            class: "btn btn-primary",
            text: "Receive / adjust stock",
            onClick: () => openStockAdjustModal(stockRows, null, load),
          })
        : null,
    ]);
    const tableSlot = el("div", { class: "stack-gap" });
    host.append(toolbar, tableSlot);

    async function load() {
      renderLoading(tableSlot, "Loading stock...");
      try {
        const params = new URLSearchParams();
        if (q) params.set("q", q);
        if (lowOnly) params.set("low_stock_only", "true");
        const [stock, movements] = await Promise.all([
          apiRequest(`/api/pharmacy/stock?${params.toString()}`),
          apiRequest("/api/pharmacy/stock/movements"),
        ]);
        stockRows = stock || [];
        clear(tableSlot);
        tableSlot.append(
          createTable({
            columns: [
              { label: "Code", render: (r) => el("span", { class: "mono", text: r.item.code }) },
              { label: "Item", render: (r) => r.item.name },
              { label: "Kind", render: (r) => r.item.kind },
              { label: "On hand", render: (r) => `${r.qty_on_hand} ${r.item.unit}` },
              { label: "Reorder", render: (r) => String(r.item.reorder_level) },
              {
                label: "Batches",
                render: (r) =>
                  (r.batches || []).filter((b) => b.qty_on_hand > 0).map((b) => `${b.batch_no} (${b.qty_on_hand})`).join(", ") || "-",
              },
              {
                label: "Status",
                render: (r) =>
                  el("span", {
                    class: `badge ${r.low_stock ? "badge-danger" : "badge-active"}`,
                    text: r.low_stock ? "Low stock" : "OK",
                  }),
              },
            ],
            rows: stockRows,
            onRowClick: canEdit ? (r) => openStockAdjustModal(stockRows, r.item.id, load) : null,
            emptyText: "No inventory items configured.",
          }),
          el("h3", { class: "section-heading", text: "Recent stock movements" }),
          createTable({
            columns: [
              { label: "Item", render: (r) => `${r.item_name} (${r.item_code})` },
              { label: "Batch", key: "batch_no" },
              { label: "Delta", render: (r) => (r.qty_delta > 0 ? `+${r.qty_delta}` : String(r.qty_delta)) },
              { label: "Reason", key: "reason" },
              { label: "By", key: "by_staff_name" },
              { label: "At", render: (r) => formatDateTime(r.at) },
            ],
            rows: movements || [],
            emptyText: "No stock movements recorded yet.",
          })
        );
      } catch (err) {
        renderError(tableSlot, err.message || "Could not load stock.", load);
      }
    }

    load();
  }

  // ---- Tab 3: Purchase Orders ----
  async function openNewPOModal(onCreated) {
    const [sups, items] = await Promise.all([
      apiRequest("/api/pharmacy/suppliers"),
      apiRequest("/api/pharmacy/items?active_only=true"),
    ]);
    const activeSups = (sups || []).filter((s) => s.is_active);
    const errorBox = el("div", { class: "error-box hidden" });
    const fSup = createFormField({
      id: "po-sup",
      fieldName: "supplier_id",
      label: "Supplier",
      type: "select",
      required: true,
      options: [{ value: "", label: "Select supplier" }, ...activeSups.map((s) => ({ value: String(s.id), label: s.name }))],
    });
    const fItem = createFormField({
      id: "po-item",
      fieldName: "item_id",
      label: "Item",
      type: "select",
      required: true,
      options: [{ value: "", label: "Select item" }, ...items.map((i) => ({ value: String(i.id), label: `${i.name} (${i.code})` }))],
    });
    const fQty = createFormField({ id: "po-qty", fieldName: "qty_ordered", label: "Qty ordered", type: "number", value: "10", rule: "sessions_count", required: true });
    const fCost = createFormField({ id: "po-cost", fieldName: "cost_rupees", label: "Unit cost (Rs.)", rule: "money", required: true });
    const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Create draft PO" });
    const form = el("form", {
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        if (!validateForm(form, errorBox)) return;
        submitBtn.disabled = true;
        try {
          const po = await apiRequest("/api/pharmacy/purchase-orders", {
            method: "POST",
            body: {
              supplier_id: Number(fSup.querySelector("#po-sup").value),
              lines: [
                {
                  item_id: Number(fItem.querySelector("#po-item").value),
                  qty_ordered: Number(fQty.querySelector("#po-qty").value),
                  cost_rupees: fCost.querySelector("#po-cost").value.trim(),
                },
              ],
            },
          });
          modal.close();
          showToast(`Created ${po.code}.`);
          if (onCreated) await onCreated();
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        } finally {
          submitBtn.disabled = false;
        }
      },
    }, [errorBox, fSup, fItem, el("div", { class: "form-grid" }, [fQty, fCost]), submitBtn]);
    const modal = openModal({ title: "New purchase order", body: form });
  }

  function openPODrawer(po, onUpdated) {
    const bodyHost = el("div", { class: "stack-gap" });
    const drawer = openDrawer({ title: `Purchase Order ${po.code}`, body: bodyHost });

    function draw(cur) {
      clear(bodyHost);
      const more = canEdit && (cur.status === "draft" || cur.status === "ordered")
        ? createMoreMenu([
            {
              label: "Cancel PO",
              danger: true,
              onClick: async () => {
                const ans = await confirmDialog({
                  title: `Cancel ${cur.code}`,
                  message: "Enter cancellation reason (10 to 500 characters):",
                  confirmLabel: "Cancel PO",
                  danger: true,
                  requireReason: true,
                  reasonRule: "reason_500",
                });
                if (!ans.confirmed) return;
                try {
                  await apiRequest(`/api/pharmacy/purchase-orders/${cur.id}/cancel`, {
                    method: "POST",
                    body: { reason: ans.reason },
                  });
                  drawer.close();
                  showToast("Purchase order cancelled.");
                  if (onUpdated) await onUpdated();
                } catch (err) {
                  showToast(err.message || "Could not cancel PO.", "error");
                }
              },
            },
          ])
        : null;

      bodyHost.append(
        el("div", { class: "soft-panel stack-gap" }, [
          el("div", { class: "toolbar" }, [
            el("div", { class: "inline-gap" }, [el("strong", { class: "mono", text: cur.code }), statusBadge(cur.status)]),
            more,
          ]),
          el("div", { text: `Supplier: ${cur.supplier_name} | Total: Rs. ${cur.total_rupees}` }),
        ]),
        createTable({
          columns: [
            { label: "Item", render: (r) => `${r.item_name} (${r.item_code})` },
            { label: "Ordered", key: "qty_ordered" },
            { label: "Received", key: "qty_received" },
            { label: "Remaining", key: "qty_remaining" },
            { label: "Cost", render: (r) => `Rs. ${r.cost_rupees}` },
          ],
          rows: cur.lines || [],
        })
      );

      if (canEdit && cur.status === "draft") {
        bodyHost.appendChild(
          el("button", {
            type: "button",
            class: "btn btn-primary",
            text: "Place order",
            onClick: async () => {
              const updated = await apiRequest(`/api/pharmacy/purchase-orders/${cur.id}/order`, { method: "POST" });
              showToast(`Ordered ${cur.code}.`);
              draw(updated);
              if (onUpdated) await onUpdated();
            },
          })
        );
      }

      if (canEdit && (cur.status === "ordered" || cur.status === "part_received")) {
        const remLines = (cur.lines || []).filter((l) => l.qty_remaining > 0);
        if (remLines.length > 0) {
          const ln = remLines[0];
          const errorBox = el("div", { class: "error-box hidden" });
          const fLine = createFormField({
            id: "gr-line",
            label: "PO line",
            type: "select",
            required: true,
            options: remLines.map((l) => ({ value: String(l.id), label: `${l.item_name} (Remaining: ${l.qty_remaining})` })),
          });
          const fQty = createFormField({ id: "gr-qty", fieldName: "qty", label: "Qty received", type: "number", value: String(ln.qty_remaining), rule: "sessions_count", required: true });
          const fBatch = createFormField({ id: "gr-batch", fieldName: "batch_no", label: "Batch number", rule: "short_code", required: true });
          const fExp = createFormField({ id: "gr-exp", fieldName: "expiry_date", label: "Expiry date", type: "date", rule: "due_date" });
          const recBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Receive goods" });
          const form = el("form", {
            class: "card stack-gap",
            noValidate: true,
            onSubmit: async (ev) => {
              ev.preventDefault();
              if (!validateForm(form, errorBox)) return;
              recBtn.disabled = true;
              try {
                const updated = await apiRequest(`/api/pharmacy/purchase-orders/${cur.id}/receive`, {
                  method: "POST",
                  body: {
                    items: [
                      {
                        po_line_id: Number(fLine.querySelector("#gr-line").value),
                        qty: Number(fQty.querySelector("#gr-qty").value),
                        batch_no: fBatch.querySelector("#gr-batch").value.trim(),
                        expiry_date: fExp.querySelector("#gr-exp").value || null,
                      },
                    ],
                  },
                });
                showToast("Goods received into stock.");
                draw(updated);
                if (onUpdated) await onUpdated();
              } catch (err) {
                applyFormApiErrors(form, err, errorBox);
              } finally {
                recBtn.disabled = false;
              }
            },
          }, [el("h4", { class: "section-heading", text: "Receive goods" }), errorBox, fLine, el("div", { class: "form-grid" }, [fQty, fBatch, fExp]), recBtn]);
          bodyHost.appendChild(form);
        }
      }
    }

    draw(po);
  }

  function renderPOsTab(host) {
    let statusFilter = "";
    clear(host);
    const statusSel = el("select", {
      class: "form-control",
      onChange: () => {
        statusFilter = statusSel.value;
        load();
      },
    }, [
      el("option", { value: "", text: "All statuses" }),
      el("option", { value: "draft", text: "Draft" }),
      el("option", { value: "ordered", text: "Ordered" }),
      el("option", { value: "part_received", text: "Part received" }),
      el("option", { value: "received", text: "Received" }),
      el("option", { value: "cancelled", text: "Cancelled" }),
    ]);

    const toolbar = el("div", { class: "toolbar" }, [
      el("div", { class: "toolbar-group" }, [statusSel]),
      canEdit
        ? el("button", {
            type: "button",
            class: "btn btn-primary",
            text: "New purchase order",
            onClick: () => openNewPOModal(load),
          })
        : null,
    ]);
    const tableSlot = el("div");
    host.append(toolbar, tableSlot);

    async function load() {
      renderLoading(tableSlot, "Loading purchase orders...");
      try {
        const qs = statusFilter ? `?status=${encodeURIComponent(statusFilter)}` : "";
        const rows = await apiRequest(`/api/pharmacy/purchase-orders${qs}`);
        clear(tableSlot);
        tableSlot.appendChild(
          createTable({
            columns: [
              { label: "PO Code", render: (r) => el("span", { class: "mono", text: r.code }) },
              { label: "Supplier", key: "supplier_name" },
              { label: "Lines", render: (r) => String((r.lines || []).length) },
              { label: "Total", render: (r) => `Rs. ${r.total_rupees}` },
              { label: "Status", render: (r) => statusBadge(r.status) },
              { label: "Created", render: (r) => formatDateTime(r.created_at) },
            ],
            rows: rows || [],
            onRowClick: (r) => openPODrawer(r, load),
            emptyText: "No purchase orders created yet.",
          })
        );
      } catch (err) {
        renderError(tableSlot, err.message || "Could not load purchase orders.", load);
      }
    }

    load();
  }

  // ---- Tab 4: Items & Suppliers ----
  function renderItemsSuppliersTab(host) {
    let sub = "items";
    clear(host);

    const subBar = el("div", { class: "toolbar" });
    const tableSlot = el("div");
    host.append(subBar, tableSlot);

    function openItemModal(existing = null, onSaved = null) {
      const errorBox = el("div", { class: "error-box hidden" });
      const fName = createFormField({ id: "it-name", fieldName: "name", label: "Item name", rule: "short_text", value: existing?.name || "", required: true });
      const fKind = createFormField({
        id: "it-kind",
        fieldName: "kind",
        label: "Kind",
        type: "select",
        value: existing?.kind || "medicine",
        required: true,
        options: [
          { value: "medicine", label: "Medicine" },
          { value: "supply", label: "Supply" },
          { value: "equipment", label: "Equipment" },
        ],
      });
      const fUnit = createFormField({ id: "it-unit", fieldName: "unit", label: "Unit", rule: "short_text", value: existing?.unit || "tab", required: true });
      const fReorder = createFormField({ id: "it-reorder", fieldName: "reorder_level", label: "Reorder level", type: "number", value: String(existing?.reorder_level ?? 10), rule: "reorder_level" });
      const fMrp = createFormField({ id: "it-mrp", fieldName: "mrp_rupees", label: "MRP (Rs.)", rule: "money", value: existing?.mrp_rupees || "0.00", required: true });
      const fTaxOn = createFormField({ id: "it-taxon", fieldName: "tax_enabled", label: "Tax enabled", type: "checkbox", value: existing?.tax_enabled || false });
      const fBps = createFormField({ id: "it-bps", fieldName: "tax_basis_points", label: "Tax basis points", type: "number", value: String(existing?.tax_basis_points ?? 0), rule: "tax_basis_points" });
      const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Save item" });
      const form = el("form", {
        noValidate: true,
        onSubmit: async (ev) => {
          ev.preventDefault();
          if (!validateForm(form, errorBox)) return;
          submitBtn.disabled = true;
          const body = {
            name: fName.querySelector("#it-name").value.trim(),
            kind: fKind.querySelector("#it-kind").value,
            unit: fUnit.querySelector("#it-unit").value.trim(),
            reorder_level: Number(fReorder.querySelector("#it-reorder").value || "0"),
            mrp_rupees: fMrp.querySelector("#it-mrp").value.trim(),
            tax_enabled: fTaxOn.querySelector("#it-taxon").checked,
            tax_basis_points: Number(fBps.querySelector("#it-bps").value || "0"),
          };
          try {
            if (existing) {
              await apiRequest(`/api/pharmacy/items/${existing.id}`, { method: "PUT", body });
            } else {
              await apiRequest("/api/pharmacy/items", { method: "POST", body });
            }
            modal.close();
            showToast("Item saved.");
            if (onSaved) await onSaved();
          } catch (err) {
            applyFormApiErrors(form, err, errorBox);
          } finally {
            submitBtn.disabled = false;
          }
        },
      }, [errorBox, fName, el("div", { class: "form-grid" }, [fKind, fUnit, fReorder, fMrp]), fTaxOn, fBps, submitBtn]);
      const modal = openModal({ title: existing ? `Edit ${existing.code}` : "New inventory item", body: form });
    }

    function openSupplierModal(existing = null, onSaved = null) {
      const errorBox = el("div", { class: "error-box hidden" });
      const fName = createFormField({ id: "sup-name", fieldName: "name", label: "Supplier name", rule: "short_text", value: existing?.name || "", required: true });
      const fPhone = createFormField({ id: "sup-phone", fieldName: "phone", label: "Phone", rule: "phone_org", value: existing?.phone || "" });
      const fEmail = createFormField({ id: "sup-email", fieldName: "email", label: "Email", type: "email", rule: "email", value: existing?.email || "" });
      const fAddr = createFormField({ id: "sup-addr", fieldName: "address", label: "Address", type: "textarea", rule: "long_text", value: existing?.address || "" });
      const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Save supplier" });
      const form = el("form", {
        noValidate: true,
        onSubmit: async (ev) => {
          ev.preventDefault();
          if (!validateForm(form, errorBox)) return;
          submitBtn.disabled = true;
          const body = {
            name: fName.querySelector("#sup-name").value.trim(),
            phone: fPhone.querySelector("#sup-phone").value.trim() || null,
            email: fEmail.querySelector("#sup-email").value.trim() || null,
            address: fAddr.querySelector("#sup-addr").value.trim() || null,
          };
          try {
            if (existing) {
              await apiRequest(`/api/pharmacy/suppliers/${existing.id}`, { method: "PUT", body });
            } else {
              await apiRequest("/api/pharmacy/suppliers", { method: "POST", body });
            }
            modal.close();
            showToast("Supplier saved.");
            if (onSaved) await onSaved();
          } catch (err) {
            applyFormApiErrors(form, err, errorBox);
          } finally {
            submitBtn.disabled = false;
          }
        },
      }, [errorBox, fName, el("div", { class: "form-grid" }, [fPhone, fEmail]), fAddr, submitBtn]);
      const modal = openModal({ title: existing ? "Edit supplier" : "New supplier", body: form });
    }

    function drawBar() {
      clear(subBar);
      subBar.append(
        el("div", { class: "toolbar-group" }, [
          el("button", {
            type: "button",
            class: `chip-btn ${sub === "items" ? "active" : ""}`,
            text: "Items",
            onClick: () => { sub = "items"; drawBar(); load(); },
          }),
          el("button", {
            type: "button",
            class: `chip-btn ${sub === "suppliers" ? "active" : ""}`,
            text: "Suppliers",
            onClick: () => { sub = "suppliers"; drawBar(); load(); },
          }),
        ]),
        canEdit
          ? el("button", {
              type: "button",
              class: "btn btn-primary",
              text: sub === "items" ? "New item" : "New supplier",
              onClick: () => (sub === "items" ? openItemModal(null, load) : openSupplierModal(null, load)),
            })
          : null
      );
    }

    async function load() {
      renderLoading(tableSlot, "Loading...");
      try {
        if (sub === "items") {
          const rows = await apiRequest("/api/pharmacy/items");
          clear(tableSlot);
          tableSlot.appendChild(
            createTable({
              columns: [
                { label: "Code", render: (r) => el("span", { class: "mono", text: r.code }) },
                { label: "Name", key: "name" },
                { label: "Kind", key: "kind" },
                { label: "Unit", key: "unit" },
                { label: "MRP", render: (r) => `Rs. ${r.mrp_rupees}` },
                { label: "Status", render: (r) => statusBadge(r.is_active ? "active" : "inactive") },
                {
                  label: "Actions",
                  render: (r) =>
                    canEdit
                      ? createMoreMenu([
                          { label: "Edit", onClick: () => openItemModal(r, load) },
                          r.is_active
                            ? {
                                label: "Deactivate",
                                danger: true,
                                onClick: async () => {
                                  await apiRequest(`/api/pharmacy/items/${r.id}/deactivate`, { method: "POST" });
                                  showToast("Item deactivated.");
                                  await load();
                                },
                              }
                            : null,
                        ])
                      : "-",
                },
              ],
              rows: rows || [],
              emptyText: "No inventory items configured.",
            })
          );
        } else {
          const rows = await apiRequest("/api/pharmacy/suppliers");
          clear(tableSlot);
          tableSlot.appendChild(
            createTable({
              columns: [
                { label: "Name", key: "name" },
                { label: "Phone", key: "phone" },
                { label: "Email", key: "email" },
                { label: "Status", render: (r) => statusBadge(r.is_active ? "active" : "inactive") },
                {
                  label: "Actions",
                  render: (r) =>
                    canEdit
                      ? createMoreMenu([
                          { label: "Edit", onClick: () => openSupplierModal(r, load) },
                          r.is_active
                            ? {
                                label: "Deactivate",
                                danger: true,
                                onClick: async () => {
                                  await apiRequest(`/api/pharmacy/suppliers/${r.id}/deactivate`, { method: "POST" });
                                  showToast("Supplier deactivated.");
                                  await load();
                                },
                              }
                            : null,
                        ])
                      : "-",
                },
              ],
              rows: rows || [],
              emptyText: "No suppliers configured.",
            })
          );
        }
      } catch (err) {
        renderError(tableSlot, err.message || "Could not load records.", load);
      }
    }

    drawBar();
    load();
  }

  function renderBody() {
    if (activeTab === "Dispense Queue") renderDispenseTab(tabHost);
    else if (activeTab === "Stock & Batches") renderStockTab(tabHost);
    else if (activeTab === "Purchase Orders") renderPOsTab(tabHost);
    else renderItemsSuppliersTab(tabHost);
  }

  renderTabs();
  renderBody();
}
