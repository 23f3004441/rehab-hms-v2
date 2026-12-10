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

const TABS = ["Lab Orders", "External Referrals", "Test Catalogue"];

function formatDateTime(isoStr) {
  if (!isoStr) return "-";
  const d = new Date(isoStr);
  return Number.isNaN(d.getTime()) ? String(isoStr) : d.toLocaleString();
}

function statusBadge(status) {
  const map = {
    requested: "badge-notice",
    collected: "badge-soft",
    resulted: "badge-soft",
    released: "badge-active",
    cancelled: "badge-inactive",
    sent: "badge-notice",
    received: "badge-active",
    normal: "badge-active",
    low: "badge-notice",
    high: "badge-danger",
    abnormal: "badge-danger",
    active: "badge-active",
    inactive: "badge-inactive",
  };
  return el("span", {
    class: `badge ${map[status] || "badge-soft"}`,
    text: String(status || "-").replace("_", " "),
  });
}

export function renderLabScreen(container, ctx) {
  const perms = ctx.me.permissions || {};
  const canEdit = (perms.lab || "none") === "edit";
  const canListPatients = ["view", "edit", "yes"].includes(perms["patients.list"] || "none");
  const canOrder = canListPatients && (
    canEdit ||
    (perms.assessment || "none") === "edit" ||
    (perms["careplan.clinical"] || "none") === "edit"
  );

  let activeTab = TABS.includes(ctx.labTab) ? ctx.labTab : "Lab Orders";

  clear(container);
  const header = el("div", { class: "page-header" }, [
    el("h1", { class: "page-title", text: "Lab" }),
  ]);
  const tabBar = el("div", { class: "tab-bar", role: "tablist" });
  const tabHost = el("div");
  container.append(header, tabBar, tabHost);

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
            ctx.labTab = tabName;
            renderTabs();
            renderBody();
          },
        })
      );
    }
  }

  async function openNewOrderModal(onCreated) {
    const tests = await apiRequest("/api/lab/tests?active_only=true");
    const errorBox = el("div", { class: "error-box hidden" });
    let pickedPatient = null;

    const ptSearch = createInput({
      id: "lr-pt-search",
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

    const testChecks = new Map();
    const testsWrap = el("div", { class: "checkbox-list" },
      (tests || []).map((t) => {
        const cb = el("input", { type: "checkbox", value: String(t.id) });
        testChecks.set(t.id, cb);
        return el("label", { class: "checkbox-row" }, [cb, el("span", { text: `${t.name} (Rs. ${t.price_rupees})` })]);
      })
    );
    const fExt = createFormField({ id: "lr-ext", label: "Send externally", type: "checkbox", value: false });
    const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Create lab order" });

    const form = el("form", {
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        if (!pickedPatient) {
          errorBox.textContent = "Please select a patient.";
          errorBox.classList.remove("hidden");
          return;
        }
        const isExt = fExt.querySelector("#lr-ext").checked;
        const selected = [];
        for (const [tid, cb] of testChecks.entries()) {
          if (cb.checked) selected.push({ test_id: tid, is_external: isExt });
        }
        if (!selected.length) {
          errorBox.textContent = "Select at least one lab test.";
          errorBox.classList.remove("hidden");
          return;
        }
        submitBtn.disabled = true;
        try {
          const created = await apiRequest("/api/lab/requests", {
            method: "POST",
            body: { patient_id: pickedPatient.id, tests: selected },
          });
          modal.close();
          showToast(`Created ${created.code}.`);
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
        el("label", { for: "lr-pt-search", text: "Patient *" }),
        el("div", { class: "inline-gap" }, [ptSearch, el("button", { type: "button", class: "btn btn-sm", text: "Find", onClick: searchPts })]),
        ptSelected,
        ptResults,
      ]),
      el("div", { class: "form-field" }, [el("label", { text: "Lab tests *" }), testsWrap]),
      fExt,
      submitBtn,
    ]);
    const modal = openModal({ title: "New lab order", body: form });
  }

  function openRequestDrawer(reqId, onUpdated) {
    const bodyHost = el("div", { class: "stack-gap" });
    openDrawer({ title: "Lab Order", body: bodyHost });

    async function refresh() {
      renderLoading(bodyHost, "Loading lab order...");
      try {
        const req = await apiRequest(`/api/lab/requests/${reqId}`);
        renderDetail(req);
      } catch (err) {
        renderError(bodyHost, err.message || "Could not load lab order.", refresh);
      }
    }

    function renderDetail(req) {
      clear(bodyHost);

      const more = canEdit && (req.status === "requested" || req.status === "collected")
        ? createMoreMenu([
            {
              label: "Cancel order",
              danger: true,
              onClick: async () => {
                const ans = await confirmDialog({
                  title: `Cancel ${req.code}`,
                  message: "Enter cancellation reason (10 to 500 characters):",
                  confirmLabel: "Cancel order",
                  danger: true,
                  requireReason: true,
                  reasonRule: "reason_500",
                });
                if (!ans.confirmed) return;
                try {
                  await apiRequest(`/api/lab/requests/${req.id}/cancel`, {
                    method: "POST",
                    body: { reason: ans.reason },
                  });
                  showToast("Lab order cancelled.");
                  await refresh();
                  if (onUpdated) await onUpdated();
                } catch (err) {
                  showToast(err.message || "Could not cancel lab order.", "error");
                }
              },
            },
          ])
        : null;

      bodyHost.appendChild(
        el("div", { class: "soft-panel stack-gap" }, [
          el("div", { class: "toolbar" }, [
            el("div", { class: "inline-gap" }, [el("strong", { class: "mono", text: req.code }), statusBadge(req.status)]),
            more,
          ]),
          el("div", { text: `Patient: ${req.patient_name} (${req.patient_code})` }),
          el("div", { class: "form-help", text: `Ordered by: ${req.ordered_by_name} | At: ${formatDateTime(req.created_at)}` }),
          req.collected_at
            ? el("div", { class: "form-help", text: `Collected by ${req.collected_by_staff_name || "Staff"} at ${formatDateTime(req.collected_at)}` })
            : null,
          req.cancel_reason ? el("div", { class: "error-box", text: `Cancel reason: ${req.cancel_reason}` }) : null,
        ])
      );

      if (canEdit && req.status === "requested") {
        bodyHost.appendChild(
          el("button", {
            type: "button",
            class: "btn btn-primary",
            text: "Collect sample & bill",
            onClick: async () => {
              try {
                await apiRequest(`/api/lab/requests/${req.id}/collect`, { method: "POST" });
                showToast("Sample collected and billed to patient draft invoice.");
                await refresh();
                if (onUpdated) await onUpdated();
              } catch (err) {
                showToast(err.message || "Could not collect sample.", "error");
              }
            },
          })
        );
      }

      const resultInputs = [];
      const errorBox = el("div", { class: "error-box hidden" });
      const testsHost = el("div", { class: "stack-gap" });

      for (const lrt of req.tests || []) {
        const card = el("div", { class: "card stack-gap" }, [
          el("div", { class: "toolbar" }, [
            el("div", { class: "inline-gap" }, [
              el("strong", { text: `${lrt.test_name} (${lrt.test_code})` }),
              lrt.is_external ? el("span", { class: "badge badge-notice", text: "External" }) : null,
            ]),
            canEdit && req.status !== "cancelled" && req.status !== "released"
              ? el("button", {
                  type: "button",
                  class: "btn btn-sm",
                  text: "Send external",
                  onClick: () => {
                    const eb = el("div", { class: "error-box hidden" });
                    const fLab = createFormField({ id: "ext-lab-name", fieldName: "external_lab_name", label: "External lab name", rule: "short_text", required: true });
                    const sBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Record referral" });
                    const fm = el("form", {
                      noValidate: true,
                      onSubmit: async (ev) => {
                        ev.preventDefault();
                        if (!validateForm(fm, eb)) return;
                        sBtn.disabled = true;
                        try {
                          await apiRequest(`/api/lab/requests/${req.id}/external-referrals`, {
                            method: "POST",
                            body: { lab_request_test_id: lrt.id, external_lab_name: fLab.querySelector("#ext-lab-name").value.trim() },
                          });
                          modal.close();
                          showToast("External referral recorded.");
                          await refresh();
                        } catch (err) {
                          applyFormApiErrors(fm, err, eb);
                        } finally {
                          sBtn.disabled = false;
                        }
                      },
                    }, [eb, fLab, sBtn]);
                    const modal = openModal({ title: `Refer ${lrt.test_name}`, body: fm });
                  },
                })
              : null,
          ]),
        ]);

        if (req.status === "collected" || req.status === "resulted") {
          for (const res of lrt.results || []) {
            const refInfo =
              res.ref_low !== null || res.ref_high !== null
                ? `Ref: ${res.ref_low ?? ""} - ${res.ref_high ?? ""} ${res.unit || ""}`
                : (res.ref_text || res.unit || "");
            const fNum = createFormField({
              id: `res-num-${lrt.id}-${res.parameter_id}`,
              label: `${res.parameter_name} (numeric${refInfo ? `, ${refInfo}` : ""})`,
              rule: "clinical_decimal",
              value: res.value_numeric || "",
            });
            const fTxt = createFormField({
              id: `res-txt-${lrt.id}-${res.parameter_id}`,
              label: `${res.parameter_name} (text / note)`,
              rule: "short_text",
              value: res.value_text || "",
            });
            resultInputs.push({ lrtId: lrt.id, paramId: res.parameter_id, fNum, fTxt });
            card.appendChild(el("div", { class: "form-grid" }, [fNum, fTxt]));
          }
        } else {
          card.appendChild(
            createTable({
              columns: [
                { label: "Parameter", key: "parameter_name" },
                {
                  label: "Value",
                  render: (r) => `${r.value_numeric ?? r.value_text ?? "-"} ${r.unit || ""}`.trim(),
                },
                {
                  label: "Reference",
                  render: (r) =>
                    r.ref_low !== null || r.ref_high !== null ? `${r.ref_low ?? ""} - ${r.ref_high ?? ""}` : (r.ref_text || "-"),
                },
                { label: "Flag", render: (r) => (r.flag_snapshot ? statusBadge(r.flag_snapshot) : "-") },
              ],
              rows: lrt.results || [],
              emptyText: "No parameters configured for this test.",
            })
          );
        }
        testsHost.appendChild(card);
      }

      if (canEdit && resultInputs.length > 0 && (req.status === "collected" || req.status === "resulted")) {
        const saveResBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Save results" });
        const form = el("form", {
          class: "stack-gap",
          noValidate: true,
          onSubmit: async (ev) => {
            ev.preventDefault();
            if (!validateForm(form, errorBox)) return;
            const entries = [];
            for (const ri of resultInputs) {
              const nv = ri.fNum.querySelector(`#res-num-${ri.lrtId}-${ri.paramId}`).value.trim();
              const tv = ri.fTxt.querySelector(`#res-txt-${ri.lrtId}-${ri.paramId}`).value.trim();
              if (nv || tv) {
                entries.push({
                  lab_request_test_id: ri.lrtId,
                  parameter_id: ri.paramId,
                  value_numeric: nv || null,
                  value_text: tv || null,
                });
              }
            }
            if (!entries.length) {
              errorBox.textContent = "Enter at least one result value.";
              errorBox.classList.remove("hidden");
              return;
            }
            saveResBtn.disabled = true;
            try {
              await apiRequest(`/api/lab/requests/${req.id}/results`, {
                method: "PUT",
                body: { results: entries },
              });
              showToast("Results saved.");
              await refresh();
              if (onUpdated) await onUpdated();
            } catch (err) {
              applyFormApiErrors(form, err, errorBox);
            } finally {
              saveResBtn.disabled = false;
            }
          },
        }, [errorBox, testsHost, saveResBtn]);
        bodyHost.appendChild(form);
      } else {
        bodyHost.appendChild(testsHost);
      }

      if (canEdit && req.status === "resulted") {
        bodyHost.appendChild(
          el("button", {
            type: "button",
            class: "btn",
            text: "Verify & release results",
            onClick: async () => {
              try {
                await apiRequest(`/api/lab/requests/${req.id}/release`, { method: "POST" });
                showToast("Lab results verified and released.");
                await refresh();
                if (onUpdated) await onUpdated();
              } catch (err) {
                showToast(err.message || "Could not release results.", "error");
              }
            },
          })
        );
      }
    }

    refresh();
  }

  function renderOrdersTab(host) {
    let q = "";
    let statusFilter = "";
    clear(host);

    const searchInput = createInput({
      type: "search",
      fieldName: "q",
      rule: "search_query",
      placeholder: "Search LR code, patient name, or code",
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
      el("option", { value: "requested", text: "Requested" }),
      el("option", { value: "collected", text: "Collected" }),
      el("option", { value: "resulted", text: "Resulted" }),
      el("option", { value: "released", text: "Released" }),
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
      canOrder
        ? el("button", {
            type: "button",
            class: "btn btn-primary",
            text: "New lab order",
            onClick: () => openNewOrderModal(load),
          })
        : null,
    ]);
    const tableSlot = el("div");
    host.append(toolbar, tableSlot);

    async function load() {
      renderLoading(tableSlot, "Loading lab orders...");
      try {
        const params = new URLSearchParams();
        if (q) params.set("q", q);
        if (statusFilter) params.set("status", statusFilter);
        const res = await apiRequest(`/api/lab/requests?${params.toString()}`);
        clear(tableSlot);
        tableSlot.appendChild(
          createTable({
            columns: [
              { label: "Order", render: (r) => el("span", { class: "mono", text: r.code }) },
              { label: "Patient", render: (r) => `${r.patient_name} (${r.patient_code})` },
              { label: "Tests", render: (r) => (r.tests || []).map((t) => t.test_name).join(", ") || "-" },
              { label: "Ordered by", key: "ordered_by_name" },
              { label: "Status", render: (r) => statusBadge(r.status) },
              { label: "Created", render: (r) => formatDateTime(r.created_at) },
            ],
            rows: res.items || [],
            onRowClick: (r) => openRequestDrawer(r.id, load),
            emptyText: "No lab orders sent to laboratory.",
          })
        );
      } catch (err) {
        renderError(tableSlot, err.message || "Could not load lab orders.", load);
      }
    }

    load();
  }

  function renderReferralsTab(host) {
    clear(host);
    const tableSlot = el("div");
    host.appendChild(tableSlot);

    async function load() {
      renderLoading(tableSlot, "Loading external referrals...");
      try {
        const rows = await apiRequest("/api/lab/external-referrals");
        clear(tableSlot);
        tableSlot.appendChild(
          createTable({
            columns: [
              { label: "Order", render: (r) => el("span", { class: "mono", text: r.request_code }) },
              { label: "Patient", render: (r) => `${r.patient_name} (${r.patient_code})` },
              { label: "Test", key: "test_name" },
              { label: "External lab", key: "external_lab_name" },
              { label: "Sent", render: (r) => formatDateTime(r.sent_at) },
              { label: "Status", render: (r) => statusBadge(r.status) },
              {
                label: "Action",
                render: (r) =>
                  canEdit && r.status === "sent"
                    ? el("button", {
                        type: "button",
                        class: "btn btn-sm",
                        text: "Mark received",
                        onClick: async () => {
                          await apiRequest(`/api/lab/external-referrals/${r.id}/receive`, { method: "POST", body: {} });
                          showToast("External report marked received.");
                          await load();
                        },
                      })
                    : "-",
              },
            ],
            rows: rows || [],
            emptyText: "No external lab referrals recorded.",
          })
        );
      } catch (err) {
        renderError(tableSlot, err.message || "Could not load external referrals.", load);
      }
    }

    load();
  }

  function renderCatalogueTab(host) {
    clear(host);
    const toolbar = el("div", { class: "toolbar" }, [
      el("span", { class: "form-help", text: "Branch laboratory tests and parameter ranges." }),
      canEdit
        ? el("button", {
            type: "button",
            class: "btn btn-primary",
            text: "New lab test",
            onClick: () => {
              const eb = el("div", { class: "error-box hidden" });
              const fName = createFormField({ id: "lt-name", fieldName: "name", label: "Test name", rule: "short_text", required: true });
              const fGrp = createFormField({ id: "lt-grp", fieldName: "group_name", label: "Group", rule: "short_text" });
              const fPrice = createFormField({ id: "lt-price", fieldName: "price_rupees", label: "Price (Rs.)", rule: "money", required: true });
              const fPName = createFormField({ id: "lt-pname", fieldName: "param_name", label: "Parameter name", rule: "short_text", required: true });
              const fPUnit = createFormField({ id: "lt-punit", fieldName: "unit", label: "Unit", rule: "short_text" });
              const fPLow = createFormField({ id: "lt-plow", fieldName: "ref_low", label: "Ref low", rule: "clinical_decimal" });
              const fPHigh = createFormField({ id: "lt-phigh", fieldName: "ref_high", label: "Ref high", rule: "clinical_decimal" });
              const sBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Create lab test" });
              const form = el("form", {
                noValidate: true,
                onSubmit: async (ev) => {
                  ev.preventDefault();
                  if (!validateForm(form, eb)) return;
                  sBtn.disabled = true;
                  try {
                    await apiRequest("/api/lab/tests", {
                      method: "POST",
                      body: {
                        name: fName.querySelector("#lt-name").value.trim(),
                        group_name: fGrp.querySelector("#lt-grp").value.trim() || null,
                        price_rupees: fPrice.querySelector("#lt-price").value.trim(),
                        parameters: [
                          {
                            name: fPName.querySelector("#lt-pname").value.trim(),
                            unit: fPUnit.querySelector("#lt-punit").value.trim() || null,
                            ref_low: fPLow.querySelector("#lt-plow").value.trim() || null,
                            ref_high: fPHigh.querySelector("#lt-phigh").value.trim() || null,
                            sort_order: 1,
                          },
                        ],
                      },
                    });
                    modal.close();
                    showToast("Lab test created.");
                    await load();
                  } catch (err) {
                    applyFormApiErrors(form, err, eb);
                  } finally {
                    sBtn.disabled = false;
                  }
                },
              }, [eb, fName, el("div", { class: "form-grid" }, [fGrp, fPrice]), fPName, el("div", { class: "form-grid" }, [fPUnit, fPLow, fPHigh]), sBtn]);
              const modal = openModal({ title: "New lab test", body: form });
            },
          })
        : null,
    ]);
    const tableSlot = el("div");
    host.append(toolbar, tableSlot);

    async function load() {
      renderLoading(tableSlot, "Loading lab tests...");
      try {
        const rows = await apiRequest("/api/lab/tests");
        clear(tableSlot);
        tableSlot.appendChild(
          createTable({
            columns: [
              { label: "Code", render: (r) => el("span", { class: "mono", text: r.code }) },
              { label: "Name", key: "name" },
              { label: "Group", key: "group_name" },
              { label: "Parameters", render: (r) => (r.parameters || []).map((p) => p.name).join(", ") || "-" },
              { label: "Price", render: (r) => `Rs. ${r.price_rupees}` },
              { label: "Status", render: (r) => statusBadge(r.is_active ? "active" : "inactive") },
            ],
            rows: rows || [],
            emptyText: "No lab tests configured.",
          })
        );
      } catch (err) {
        renderError(tableSlot, err.message || "Could not load lab tests.", load);
      }
    }

    load();
  }

  function renderBody() {
    if (activeTab === "Lab Orders") renderOrdersTab(tabHost);
    else if (activeTab === "External Referrals") renderReferralsTab(tabHost);
    else renderCatalogueTab(tabHost);
  }

  renderTabs();
  renderBody();
}
