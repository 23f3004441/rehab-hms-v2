import { apiRequest } from "../api.js";
import {
  clear,
  confirmDialog,
  createFormField,
  createInput,
  el,
  formatApiErrorMessage,
  openModal,
  renderError,
  renderLoading,
  showToast,
} from "../ui.js";
import { applyFormApiErrors, clearFieldError, setFieldError, validateForm } from "../validate.js";

const WEEKDAY_CHIPS = [
  { value: 0, label: "Mon", full: "Monday" },
  { value: 1, label: "Tue", full: "Tuesday" },
  { value: 2, label: "Wed", full: "Wednesday" },
  { value: 3, label: "Thu", full: "Thursday" },
  { value: 4, label: "Fri", full: "Friday" },
  { value: 5, label: "Sat", full: "Saturday" },
  { value: 6, label: "Sun", full: "Sunday" },
];

function groupWorkingHoursForEditor(rows) {
  const groups = [];
  const byKey = new Map();
  for (const r of rows || []) {
    const key = [
      r.start_time || "",
      r.end_time || "",
      r.break_start || "",
      r.break_end || "",
      r.shift_label || "",
      r.valid_from || "",
      r.valid_to || "",
    ].join("|");
    let grp = byKey.get(key);
    if (!grp) {
      grp = {
        weekdays: new Set(),
        start_time: r.start_time || "09:00",
        end_time: r.end_time || "17:00",
        break_start: r.break_start || "",
        break_end: r.break_end || "",
        shift_label: r.shift_label || "",
        valid_from: r.valid_from || "",
        valid_to: r.valid_to || "",
      };
      byKey.set(key, grp);
      groups.push(grp);
    }
    grp.weekdays.add(Number(r.weekday));
  }
  return groups;
}

export function renderAdminTimePayTab(container, ctx) {
  const canEdit = (ctx.me.permissions?.admin || "none") === "edit";
  clear(container);

  const host = el("div", { class: "stack-gap" });
  container.appendChild(host);

  let allStaff = [];
  let schedulableStaff = [];
  let showAllStaff = false;
  let showAllLeave = false;
  let selectedStaffId = null;
  let whRows = [];
  let leaveRows = [];
  let leaveTypes = [];
  let copySummary = null;

  const whCard = el("section", { class: "card stack-gap" });
  const leaveCard = el("section", { class: "card stack-gap" });

  let leaveFilterFrom = "";
  let leaveFilterTo = "";
  let leaveFilterStatus = "";

  function activeStaffOptions() {
    return showAllStaff ? allStaff : schedulableStaff;
  }

  function ensureValidSelectedStaff() {
    const opts = activeStaffOptions();
    if (opts.length === 0) {
      selectedStaffId = null;
      return;
    }
    if (!opts.some((s) => s.id === selectedStaffId)) {
      selectedStaffId = opts[0].id;
    }
  }

  async function loadInitial() {
    renderLoading(host, "Loading working hours and leave...");
    try {
      const [stRes, ltRes, docRes, therRes] = await Promise.all([
        apiRequest("/api/staff?status=active"),
        apiRequest("/api/catalogues/ref-items?list_key=leave_type"),
        apiRequest("/api/calendar/bookable-staff?kind=assessment"),
        apiRequest("/api/calendar/bookable-staff?kind=session"),
      ]);
      allStaff = stRes || [];
      const schedMap = new Map();
      for (const s of [...(docRes || []), ...(therRes || [])]) {
        schedMap.set(s.id, s);
      }
      schedulableStaff = Array.from(schedMap.values()).sort((a, b) =>
        a.full_name.localeCompare(b.full_name)
      );
      leaveTypes = (ltRes || [])
        .filter((x) => x.is_active)
        .map((x) => ({ value: x.value, label: x.label }));

      ensureValidSelectedStaff();

      clear(host);
      host.append(
        el("div", {
          class: "notice-box",
          text: "Working hours and approved leave are active now. Attendance and pay arrive in a later phase.",
        }),
        whCard,
        leaveCard
      );
      await loadSelectedPersonData();
    } catch (err) {
      renderError(host, err.message || "Could not load time and pay data.", loadInitial);
    }
  }

  async function loadSelectedPersonData() {
    await Promise.all([loadWorkingHours(), loadLeaves()]);
  }

  async function loadWorkingHours(warnings = [], summary = copySummary) {
    if (!selectedStaffId) {
      whRows = [];
      renderWorkingHoursCard(warnings, summary);
      return;
    }
    try {
      whRows = await apiRequest(`/api/staff/${selectedStaffId}/working-hours`);
      renderWorkingHoursCard(warnings, summary);
    } catch (err) {
      renderError(whCard, err.message || "Failed to load working hours.", () => loadWorkingHours());
    }
  }

  function openCopyShiftsModal() {
    if (!selectedStaffId) return;
    if (!whRows || whRows.length === 0) {
      showToast("Save at least one shift before copying to other staff.", "error");
      return;
    }
    const candidates = schedulableStaff.filter((s) => s.id !== selectedStaffId);
    if (candidates.length === 0) {
      showToast("No other schedulable clinicians available to copy shifts to.", "error");
      return;
    }

    const errorBox = el("div", { class: "error-box hidden" });
    const selectedTargets = new Set();
    let mode = "replace";

    const staffCheckList = el(
      "div",
      { class: "checkbox-list" },
      candidates.map((st) =>
        el("label", { class: "checkbox-row" }, [
          el("input", {
            type: "checkbox",
            value: String(st.id),
            onChange: (ev) => {
              if (ev.target.checked) selectedTargets.add(st.id);
              else selectedTargets.delete(st.id);
            },
          }),
          el("span", { text: `${st.full_name} (${(st.roles || []).join(", ") || st.code})` }),
        ])
      )
    );

    const modeRadios = el("div", { class: "stack-gap" }, [
      el("label", { class: "checkbox-row" }, [
        el("input", {
          type: "radio",
          name: "copy-wh-mode",
          value: "replace",
          checked: true,
          onChange: () => {
            mode = "replace";
          },
        }),
        el("span", { text: "Replace their shifts" }),
      ]),
      el("label", { class: "checkbox-row" }, [
        el("input", {
          type: "radio",
          name: "copy-wh-mode",
          value: "add",
          onChange: () => {
            mode = "add";
          },
        }),
        el("span", { text: "Add to their shifts" }),
      ]),
    ]);

    const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Copy shifts" });
    const form = el("form", {
      class: "stack-gap",
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        errorBox.classList.add("hidden");
        if (selectedTargets.size === 0) {
          errorBox.textContent = "Select at least one target staff member.";
          errorBox.classList.remove("hidden");
          return;
        }
        submitBtn.disabled = true;
        try {
          const res = await apiRequest("/api/hr/working-hours/copy", {
            method: "POST",
            body: {
              from_staff_id: selectedStaffId,
              to_staff_ids: Array.from(selectedTargets),
              mode,
            },
          });
          modal.close();
          copySummary = res;
          showToast(`Copied shifts to ${res.targets.length} staff member(s).`);
          renderWorkingHoursCard([], copySummary);
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        } finally {
          submitBtn.disabled = false;
        }
      },
    }, [
      errorBox,
      el("div", { class: "form-field" }, [el("label", { text: "Target schedulable clinicians" }), staffCheckList]),
      el("div", { class: "form-field" }, [el("label", { text: "Copy mode" }), modeRadios]),
      submitBtn,
    ]);

    const sourceObj = activeStaffOptions().find((s) => s.id === selectedStaffId);
    const modal = openModal({
      title: `Copy shifts from ${sourceObj ? sourceObj.full_name : "staff"}`,
      body: form,
    });
  }

  function renderWorkingHoursCard(warnings = [], summary = null) {
    clear(whCard);
    const opts = activeStaffOptions();
    const errorBox = el("div", { class: "error-box hidden" });

    const warningBox =
      warnings.length > 0
        ? el("div", { class: "notice-box stack-gap" }, [
            el("strong", { text: "Existing booked appointments fall outside the new working hours:" }),
            ...warnings.map((w) =>
              el("div", {
                text: `${w.code} (${w.patient_name}) on ${w.local_date} at ${w.local_start_time} - ${w.local_end_time}`,
              })
            ),
          ])
        : null;

    const copySummaryBox =
      summary && Array.isArray(summary.targets) && summary.targets.length > 0
        ? el("div", { class: "success-box stack-gap" }, [
            el("strong", {
              text: `Copied shifts (${summary.mode}) to ${summary.targets.length} staff member(s):`,
            }),
            ...summary.targets.map((t) =>
              el("div", {
                text:
                  t.warnings && t.warnings.length > 0
                    ? `${t.staff_name}: ${t.copied_count} shift(s) copied (${t.warnings.length} future appointment clash warning(s))`
                    : `${t.staff_name}: ${t.copied_count} shift(s) copied`,
              })
            ),
          ])
        : null;

    const staffSel = el(
      "select",
      {
        class: "form-control",
        "aria-label": "Select staff member",
        disabled: opts.length === 0,
        onChange: () => {
          selectedStaffId = staffSel.value ? Number(staffSel.value) : null;
          copySummary = null;
          loadSelectedPersonData();
        },
      },
      opts.length === 0
        ? [el("option", { value: "", text: "No schedulable clinicians" })]
        : opts.map((st) =>
            el("option", {
              value: String(st.id),
              text: `${st.full_name} (${st.code})`,
              selected: st.id === selectedStaffId,
            })
          )
    );

    const showAllSwitch = el("label", { class: "checkbox-row" }, [
      el("input", {
        type: "checkbox",
        checked: showAllStaff,
        onChange: (ev) => {
          showAllStaff = ev.target.checked;
          ensureValidSelectedStaff();
          copySummary = null;
          loadSelectedPersonData();
        },
      }),
      el("span", { text: "Show all staff" }),
    ]);

    const rowsHost = el("div", { class: "stack-gap" });
    const draftGroups = groupWorkingHoursForEditor(whRows);

    function drawShiftRows() {
      clear(rowsHost);
      if (!selectedStaffId) {
        rowsHost.appendChild(
          el("div", {
            class: "muted-text",
            text: "No schedulable staff found. Toggle Show all staff or assign a Doctor/Therapist role.",
          })
        );
        return;
      }
      if (draftGroups.length === 0) {
        rowsHost.appendChild(
          el("div", {
            class: "muted-text",
            text: "No shifts configured. Add a shift to enable booking.",
          })
        );
        return;
      }
      draftGroups.forEach((grp, idx) => {
        const chipError = el("div", { class: "field-error hidden", role: "alert" });
        const chipsWrap = el(
          "div",
          { class: "wh-weekday-chips" },
          WEEKDAY_CHIPS.map((w) => {
            const btn = el("button", {
              type: "button",
              class: `chip-btn ${grp.weekdays.has(w.value) ? "active" : ""}`,
              text: w.label,
              disabled: !canEdit,
              "aria-pressed": String(grp.weekdays.has(w.value)),
              onClick: () => {
                if (grp.weekdays.has(w.value)) {
                  grp.weekdays.delete(w.value);
                } else {
                  grp.weekdays.add(w.value);
                }
                const active = grp.weekdays.has(w.value);
                btn.classList.toggle("active", active);
                btn.setAttribute("aria-pressed", String(active));
                if (grp.weekdays.size > 0) {
                  chipError.textContent = "";
                  chipError.classList.add("hidden");
                }
              },
            });
            return btn;
          })
        );
        grp._showChipError = (msg) => {
          chipError.textContent = msg;
          chipError.classList.remove("hidden");
        };
        grp._clearChipError = () => {
          chipError.textContent = "";
          chipError.classList.add("hidden");
        };

        const startIn = createInput({
          fieldName: `rows.${idx}.start_time`,
          rule: "time_hhmm",
          value: grp.start_time || "09:00",
          required: true,
          disabled: !canEdit,
          placeholder: "HH:MM",
          onInput: (e) => {
            grp.start_time = e.target.value;
          },
        });
        const endIn = createInput({
          fieldName: `rows.${idx}.end_time`,
          rule: "time_hhmm",
          value: grp.end_time || "17:00",
          required: true,
          disabled: !canEdit,
          placeholder: "HH:MM",
          onInput: (e) => {
            grp.end_time = e.target.value;
          },
        });
        const brStartIn = createInput({
          fieldName: `rows.${idx}.break_start`,
          rule: "time_hhmm",
          value: grp.break_start || "",
          disabled: !canEdit,
          placeholder: "HH:MM",
          onInput: (e) => {
            grp.break_start = e.target.value;
          },
        });
        const brEndIn = createInput({
          fieldName: `rows.${idx}.break_end`,
          rule: "time_hhmm",
          value: grp.break_end || "",
          disabled: !canEdit,
          placeholder: "HH:MM",
          onInput: (e) => {
            grp.break_end = e.target.value;
          },
        });
        const labelIn = createInput({
          fieldName: `rows.${idx}.shift_label`,
          rule: "short_text",
          value: grp.shift_label || "",
          disabled: !canEdit,
          placeholder: "Shift label (optional)",
          onInput: (e) => {
            grp.shift_label = e.target.value;
          },
        });
        const vfIn = createInput({
          type: "date",
          fieldName: `rows.${idx}.valid_from`,
          rule: "working_hours_date",
          value: grp.valid_from || "",
          required: true,
          disabled: !canEdit,
          onChange: (e) => {
            grp.valid_from = e.target.value;
          },
        });
        const vtIn = createInput({
          type: "date",
          fieldName: `rows.${idx}.valid_to`,
          rule: "working_hours_date",
          value: grp.valid_to || "",
          disabled: !canEdit,
          onChange: (e) => {
            grp.valid_to = e.target.value;
          },
        });
        grp._endIn = endIn;
        grp._brStartIn = brStartIn;
        grp._brEndIn = brEndIn;
        grp._vtIn = vtIn;

        rowsHost.appendChild(
          el("div", { class: "wh-row-card" }, [
            el("div", { class: "stack-gap" }, [chipsWrap, chipError]),
            el("div", { class: "wh-row-fields" }, [
              el("div", { class: "form-field" }, [el("label", { text: "Start" }), startIn]),
              el("div", { class: "form-field" }, [el("label", { text: "End" }), endIn]),
              el("div", { class: "form-field" }, [el("label", { text: "Lunch break from" }), brStartIn]),
              el("div", { class: "form-field" }, [el("label", { text: "Lunch break to" }), brEndIn]),
              el("div", { class: "form-field" }, [el("label", { text: "Label" }), labelIn]),
              el("div", { class: "form-field" }, [el("label", { text: "Valid from" }), vfIn]),
              el("div", { class: "form-field" }, [el("label", { text: "Valid to" }), vtIn]),
              canEdit
                ? el("button", {
                    type: "button",
                    class: "btn btn-sm btn-danger",
                    text: "Remove",
                    onClick: () => {
                      draftGroups.splice(idx, 1);
                      drawShiftRows();
                    },
                  })
                : null,
            ]),
          ])
        );
      });
    }

    drawShiftRows();

    const saveBtn =
      canEdit && selectedStaffId
        ? el("button", { type: "submit", class: "btn btn-primary", text: "Save working hours" })
        : null;

    const form = el("form", {
      class: "stack-gap",
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        if (!selectedStaffId) return;
        if (!validateForm(form, errorBox)) return;

        let validGroups = true;
        const expandedRows = [];
        for (const grp of draftGroups) {
          if (grp.weekdays.size === 0) {
            grp._showChipError("Select at least one weekday.");
            validGroups = false;
            continue;
          }
          grp._clearChipError();
          const st = String(grp.start_time || "").trim();
          const en = String(grp.end_time || "").trim();
          if (en <= st) {
            setFieldError(grp._endIn, "End time must be after start time.");
            validGroups = false;
            continue;
          }
          clearFieldError(grp._endIn);
          const brS = String(grp.break_start || "").trim();
          const brE = String(grp.break_end || "").trim();
          clearFieldError(grp._brStartIn);
          clearFieldError(grp._brEndIn);
          if ((brS && !brE) || (!brS && brE)) {
            setFieldError(
              brS ? grp._brEndIn : grp._brStartIn,
              "Enter both lunch break start and end times, or leave both blank."
            );
            validGroups = false;
            continue;
          }
          if (brS && brE) {
            if (brS <= st) {
              setFieldError(grp._brStartIn, "Lunch break must start after shift start.");
              validGroups = false;
              continue;
            }
            if (brE <= brS) {
              setFieldError(grp._brEndIn, "Lunch break to must be after lunch break from.");
              validGroups = false;
              continue;
            }
            if (brE >= en) {
              setFieldError(grp._brEndIn, "Lunch break must end before shift end.");
              validGroups = false;
              continue;
            }
          }
          if (grp.valid_to && grp.valid_to < grp.valid_from) {
            setFieldError(grp._vtIn, "Valid to must be on or after valid from.");
            validGroups = false;
            continue;
          }
          clearFieldError(grp._vtIn);
          for (const wd of Array.from(grp.weekdays).sort((a, b) => a - b)) {
            expandedRows.push({
              weekday: wd,
              start_time: st,
              end_time: en,
              break_start: brS || null,
              break_end: brE || null,
              shift_label: String(grp.shift_label || "").trim() || null,
              valid_from: grp.valid_from,
              valid_to: grp.valid_to || null,
            });
          }
        }
        if (!validGroups) return;

        if (saveBtn) saveBtn.disabled = true;
        try {
          const res = await apiRequest(`/api/staff/${selectedStaffId}/working-hours`, {
            method: "PUT",
            body: { rows: expandedRows },
          });
          whRows = res.rows || [];
          copySummary = null;
          showToast("Working hours saved.");
          renderWorkingHoursCard(res.warnings || [], null);
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        } finally {
          if (saveBtn) saveBtn.disabled = false;
        }
      },
    }, [
      errorBox,
      warningBox,
      copySummaryBox,
      rowsHost,
      canEdit && selectedStaffId
        ? el("div", { class: "inline-gap" }, [
            el("button", {
              type: "button",
              class: "btn",
              text: "Add shift",
              onClick: async () => {
                let todayStr = "";
                try {
                  const t = await apiRequest("/api/calendar/today");
                  todayStr = t?.local_date || "";
                } catch (err) {
                  errorBox.textContent = formatApiErrorMessage(err, "Could not load today's branch date.");
                  errorBox.classList.remove("hidden");
                  return;
                }
                draftGroups.push({
                  weekdays: new Set([0, 1, 2, 3, 4]),
                  start_time: "09:00",
                  end_time: "17:00",
                  break_start: "",
                  break_end: "",
                  shift_label: "",
                  valid_from: todayStr,
                  valid_to: "",
                });
                drawShiftRows();
              },
            }),
            el("button", {
              type: "button",
              class: "btn",
              text: "Copy these shifts to other staff",
              onClick: openCopyShiftsModal,
            }),
            saveBtn,
          ])
        : null,
    ]);

    whCard.append(
      el("div", { class: "toolbar" }, [
        el("h2", { class: "section-heading", text: "Working hours" }),
        el("div", { class: "toolbar-group" }, [staffSel, showAllSwitch]),
      ]),
      form
    );
  }

  function openAddLeaveModal() {
    const errorBox = el("div", { class: "error-box hidden" });
    const fStaff = createFormField({
      id: "lv-staff",
      fieldName: "staff_id",
      label: "Staff member",
      type: "select",
      required: true,
      value: selectedStaffId ? String(selectedStaffId) : "",
      options: allStaff.map((st) => ({ value: String(st.id), label: `${st.full_name} (${st.code})` })),
    });
    const fType = createFormField({
      id: "lv-type",
      fieldName: "leave_type_value",
      label: "Leave type",
      type: "select",
      required: true,
      options: [{ value: "", label: "Select leave type" }, ...leaveTypes],
    });
    const fFrom = createFormField({
      id: "lv-from",
      fieldName: "from_date",
      label: "From date",
      type: "date",
      rule: "working_hours_date",
      required: true,
    });
    const fTo = createFormField({
      id: "lv-to",
      fieldName: "to_date",
      label: "To date",
      type: "date",
      rule: "working_hours_date",
      required: true,
    });
    const fReason = createFormField({
      id: "lv-reason",
      fieldName: "reason",
      label: "Reason",
      type: "textarea",
      rule: "reason_500",
      required: true,
    });
    const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Save leave" });

    const form = el("form", {
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        if (!validateForm(form, errorBox)) return;
        submitBtn.disabled = true;
        try {
          const res = await apiRequest("/api/leave", {
            method: "POST",
            body: {
              staff_id: Number(fStaff.querySelector("#lv-staff").value),
              leave_type_value: fType.querySelector("#lv-type").value,
              from_date: fFrom.querySelector("#lv-from").value,
              to_date: fTo.querySelector("#lv-to").value,
              reason: fReason.querySelector("#lv-reason").value.trim(),
            },
          });
          modal.close();
          showToast("Approved leave saved.");
          await loadLeaves(res.clashing_appointments || []);
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        } finally {
          submitBtn.disabled = false;
        }
      },
    }, [errorBox, fStaff, fType, el("div", { class: "form-grid" }, [fFrom, fTo]), fReason, submitBtn]);

    const modal = openModal({ title: "Add leave", body: form });
  }

  async function loadLeaves(clashes = []) {
    try {
      const params = new URLSearchParams();
      if (!showAllLeave && selectedStaffId) {
        params.set("staff_id", String(selectedStaffId));
      }
      if (leaveFilterFrom) params.set("from", leaveFilterFrom);
      if (leaveFilterTo) params.set("to", leaveFilterTo);
      if (leaveFilterStatus) params.set("status", leaveFilterStatus);
      leaveRows = await apiRequest(`/api/leave${params.toString() ? "?" + params.toString() : ""}`);
      renderLeaveCard(clashes);
    } catch (err) {
      renderError(leaveCard, err.message || "Failed to load leave records.", () => loadLeaves());
    }
  }

  function renderLeaveCard(clashes = []) {
    clear(leaveCard);

    const everyoneSwitch = el("label", { class: "checkbox-row" }, [
      el("input", {
        type: "checkbox",
        checked: showAllLeave,
        onChange: (ev) => {
          showAllLeave = ev.target.checked;
          loadLeaves();
        },
      }),
      el("span", { text: "Show everyone's leave" }),
    ]);

    const filterFromIn = createInput({
      type: "date",
      fieldName: "from",
      rule: "working_hours_date",
      value: leaveFilterFrom,
      onChange: (ev) => {
        leaveFilterFrom = ev.target.value;
        loadLeaves();
      },
    });
    const filterToIn = createInput({
      type: "date",
      fieldName: "to",
      rule: "working_hours_date",
      value: leaveFilterTo,
      onChange: (ev) => {
        leaveFilterTo = ev.target.value;
        loadLeaves();
      },
    });
    const filterStatusSel = el(
      "select",
      {
        class: "form-control",
        onChange: (ev) => {
          leaveFilterStatus = ev.target.value;
          loadLeaves();
        },
      },
      [
        el("option", { value: "", text: "All statuses", selected: !leaveFilterStatus }),
        el("option", { value: "approved", text: "Approved", selected: leaveFilterStatus === "approved" }),
        el("option", { value: "cancelled", text: "Cancelled", selected: leaveFilterStatus === "cancelled" }),
      ]
    );

    const leaveError = el("div", { class: "error-box hidden" });
    const clashBox =
      clashes.length > 0
        ? el("div", { class: "notice-box stack-gap" }, [
            el("strong", { text: "Booked appointments clashing with the added leave (not automatically cancelled):" }),
            ...clashes.map((c) =>
              el("div", {
                text: `${c.code} (${c.patient_name}) on ${c.local_date} at ${c.local_start_time} - ${c.local_end_time}`,
              })
            ),
          ])
        : null;

    const tableBody = el(
      "tbody",
      {},
      leaveRows.map((r) =>
        el("tr", {}, [
          el("td", { text: r.staff_name }),
          el("td", { text: r.leave_type_value }),
          el("td", { text: r.from_date }),
          el("td", { text: r.to_date }),
          el("td", {}, [
            el("span", {
              class: `badge ${r.status === "approved" ? "badge-active" : "badge-inactive"}`,
              text: r.status,
            }),
          ]),
          el("td", { text: r.reason || "-" }),
          el("td", {}, [
            canEdit && r.status === "approved"
              ? el("button", {
                  type: "button",
                  class: "btn btn-sm btn-danger",
                  text: "Cancel leave",
                  onClick: async () => {
                    const res = await confirmDialog({
                      title: "Cancel approved leave",
                      message: `Cancel ${r.leave_type_value} leave for ${r.staff_name} (${r.from_date} to ${r.to_date})?`,
                      confirmLabel: "Cancel leave",
                      danger: true,
                      requireReason: true,
                      reasonRule: "reason_500",
                    });
                    if (!res.confirmed) return;
                    leaveError.classList.add("hidden");
                    try {
                      await apiRequest(`/api/leave/${r.id}/cancel`, {
                        method: "POST",
                        body: { reason: res.reason },
                      });
                      showToast("Leave cancelled.");
                      await loadLeaves();
                    } catch (err) {
                      applyFormApiErrors(leaveCard, err, leaveError);
                    }
                  },
                })
              : "-",
          ]),
        ])
      )
    );

    const leaveTableSection =
      leaveRows.length === 0
        ? el("div", { class: "empty-state", text: "No leave entries match the current filters." })
        : el("div", { class: "table-flow" }, [
            el("table", { class: "data-table" }, [
              el("thead", {}, [
                el("tr", {}, [
                  el("th", { text: "Staff" }),
                  el("th", { text: "Type" }),
                  el("th", { text: "From" }),
                  el("th", { text: "To" }),
                  el("th", { text: "Status" }),
                  el("th", { text: "Reason" }),
                  el("th", { text: "Actions" }),
                ]),
              ]),
              tableBody,
            ]),
          ]);

    const selectedObj = activeStaffOptions().find((s) => s.id === selectedStaffId);
    const leaveTitle =
      showAllLeave || !selectedObj ? "Leave (everyone)" : `Leave: ${selectedObj.full_name}`;

    const leaveChildren = [
      el("div", { class: "toolbar" }, [
        el("h2", { class: "section-heading", text: leaveTitle }),
        el("div", { class: "toolbar-group" }, [
          everyoneSwitch,
          canEdit
            ? el("button", { type: "button", class: "btn btn-primary", text: "Add leave", onClick: openAddLeaveModal })
            : null,
        ].filter(Boolean)),
      ]),
      el("div", { class: "toolbar-group" }, [
        el("div", { class: "form-field" }, [filterFromIn]),
        el("div", { class: "form-field" }, [filterToIn]),
        filterStatusSel,
      ]),
      leaveError,
      clashBox,
      leaveTableSection,
    ].filter(Boolean);

    leaveCard.append(...leaveChildren);
  }

  loadInitial();
}
