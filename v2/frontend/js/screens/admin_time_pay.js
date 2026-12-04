import { apiRequest } from "../api.js";
import {
  clear,
  confirmDialog,
  createFormField,
  createInput,
  createMoreMenu,
  createTable,
  el,
  openModal,
  renderError,
  renderLoading,
  showToast,
} from "../ui.js";
import { applyFormApiErrors, validateForm } from "../validate.js";

const WEEKDAY_LABELS = [
  { value: 0, label: "Monday" },
  { value: 1, label: "Tuesday" },
  { value: 2, label: "Wednesday" },
  { value: 3, label: "Thursday" },
  { value: 4, label: "Friday" },
  { value: 5, label: "Saturday" },
  { value: 6, label: "Sunday" },
];

export function renderAdminTimePayTab(container, ctx) {
  const canEdit = (ctx.me.permissions?.admin || "none") === "edit";
  clear(container);

  const host = el("div", { class: "stack-gap" });
  container.appendChild(host);

  let staffList = [];
  let selectedStaffId = null;
  let whRows = [];
  let leaveRows = [];
  let leaveTypes = [];

  const whCard = el("section", { class: "card stack-gap" });
  const leaveCard = el("section", { class: "card stack-gap" });

  let leaveFilterStaff = "";
  let leaveFilterFrom = "";
  let leaveFilterTo = "";
  let leaveFilterStatus = "";

  async function loadInitial() {
    renderLoading(host, "Loading working hours and leave...");
    try {
      const [stRes, ltRes] = await Promise.all([
        apiRequest("/api/staff?status=active"),
        apiRequest("/api/catalogues/ref-items?list_key=leave_type"),
      ]);
      staffList = stRes;
      leaveTypes = (ltRes || []).filter((x) => x.is_active).map((x) => ({ value: x.value, label: x.label }));
      if (staffList.length > 0 && selectedStaffId === null) {
        selectedStaffId = staffList[0].id;
      }
      clear(host);
      host.append(
        el("div", {
          class: "notice-box",
          text: "Working hours and approved leave are active now. Attendance and pay arrive in a later phase.",
        }),
        whCard,
        leaveCard
      );
      await Promise.all([loadWorkingHours(), loadLeaves()]);
    } catch (err) {
      renderError(host, err.message || "Could not load time and pay data.", loadInitial);
    }
  }

  async function loadWorkingHours() {
    if (!selectedStaffId) {
      clear(whCard);
      whCard.appendChild(el("div", { class: "empty-state", text: "No active staff found." }));
      return;
    }
    try {
      whRows = await apiRequest(`/api/staff/${selectedStaffId}/working-hours`);
      renderWorkingHoursCard();
    } catch (err) {
      renderError(whCard, err.message || "Failed to load working hours.", loadWorkingHours);
    }
  }

  function renderWorkingHoursCard(warnings = []) {
    clear(whCard);
    const errorBox = el("div", { class: "error-box hidden" });
    const warningBox =
      warnings.length > 0
        ? el("div", { class: "notice-box stack-gap" }, [
            el("strong", { text: "Existing booked appointments fall outside the new working hours:" }),
            ...warnings.map((w) =>
              el("div", { text: `${w.code} (${w.patient_name}) on ${w.local_date} at ${w.local_start_time} - ${w.local_end_time}` })
            ),
          ])
        : null;

    const staffSel = el(
      "select",
      {
        class: "form-control",
        "aria-label": "Select staff member",
        onChange: () => {
          selectedStaffId = Number(staffSel.value);
          loadWorkingHours();
        },
      },
      staffList.map((st) =>
        el("option", { value: String(st.id), text: `${st.full_name} (${st.code})`, selected: st.id === selectedStaffId })
      )
    );

    const rowsHost = el("div", { class: "stack-gap" });
    const draftRows = whRows.map((r) => ({ ...r }));

    function drawShiftRows() {
      clear(rowsHost);
      if (draftRows.length === 0) {
        rowsHost.appendChild(el("div", { class: "muted-text", text: "No shifts configured. Add a shift to enable booking." }));
        return;
      }
      draftRows.forEach((row, idx) => {
        const wdSel = el(
          "select",
          {
            class: "form-control",
            disabled: !canEdit,
            onChange: (ev) => {
              row.weekday = Number(ev.target.value);
            },
          },
          WEEKDAY_LABELS.map((w) => el("option", { value: String(w.value), text: w.label, selected: w.value === row.weekday }))
        );
        const startIn = createInput({
          fieldName: `rows.${idx}.start_time`,
          rule: "time_hhmm",
          value: row.start_time || "09:00",
          required: true,
          disabled: !canEdit,
          placeholder: "09:00",
          onInput: (e) => { row.start_time = e.target.value; },
        });
        const endIn = createInput({
          fieldName: `rows.${idx}.end_time`,
          rule: "time_hhmm",
          value: row.end_time || "17:00",
          required: true,
          disabled: !canEdit,
          placeholder: "17:00",
          onInput: (e) => { row.end_time = e.target.value; },
        });
        const labelIn = createInput({
          fieldName: `rows.${idx}.shift_label`,
          rule: "short_text",
          value: row.shift_label || "",
          disabled: !canEdit,
          placeholder: "Shift label (optional)",
          onInput: (e) => { row.shift_label = e.target.value; },
        });
        const vfIn = createInput({
          type: "date",
          fieldName: `rows.${idx}.valid_from`,
          rule: "working_hours_date",
          value: row.valid_from || "",
          required: true,
          disabled: !canEdit,
          onChange: (e) => { row.valid_from = e.target.value; },
        });
        const vtIn = createInput({
          type: "date",
          fieldName: `rows.${idx}.valid_to`,
          rule: "working_hours_date",
          value: row.valid_to || "",
          disabled: !canEdit,
          onChange: (e) => { row.valid_to = e.target.value; },
        });

        rowsHost.appendChild(
          el("div", { class: "wh-row-card" }, [
            el("div", { class: "form-field" }, [el("label", { text: "Weekday" }), wdSel]),
            el("div", { class: "form-field" }, [el("label", { text: "Start" }), startIn]),
            el("div", { class: "form-field" }, [el("label", { text: "End" }), endIn]),
            el("div", { class: "form-field" }, [el("label", { text: "Label" }), labelIn]),
            el("div", { class: "form-field" }, [el("label", { text: "Valid from" }), vfIn]),
            el("div", { class: "form-field" }, [el("label", { text: "Valid to" }), vtIn]),
            canEdit
              ? el("button", {
                  type: "button",
                  class: "btn btn-sm btn-danger",
                  text: "Remove",
                  onClick: () => {
                    draftRows.splice(idx, 1);
                    drawShiftRows();
                  },
                })
              : null,
          ])
        );
      });
    }

    drawShiftRows();

    const saveBtn = canEdit
      ? el("button", { type: "submit", class: "btn btn-primary", text: "Save working hours" })
      : null;

    const form = el("form", {
      class: "stack-gap",
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        if (!validateForm(form, errorBox)) return;
        if (saveBtn) saveBtn.disabled = true;
        try {
          const payloadRows = draftRows.map((r) => ({
            weekday: Number(r.weekday),
            start_time: String(r.start_time || "").trim(),
            end_time: String(r.end_time || "").trim(),
            shift_label: String(r.shift_label || "").trim() || null,
            valid_from: r.valid_from,
            valid_to: r.valid_to || null,
          }));
          const res = await apiRequest(`/api/staff/${selectedStaffId}/working-hours`, {
            method: "PUT",
            body: { rows: payloadRows },
          });
          whRows = res.rows || [];
          showToast("Working hours saved.");
          renderWorkingHoursCard(res.warnings || []);
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        } finally {
          if (saveBtn) saveBtn.disabled = false;
        }
      },
    }, [
      errorBox,
      warningBox,
      rowsHost,
      canEdit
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
                } catch (_e) {
                  todayStr = new Date().toISOString().slice(0, 10);
                }
                draftRows.push({
                  weekday: 0,
                  start_time: "09:00",
                  end_time: "17:00",
                  shift_label: "",
                  valid_from: todayStr,
                  valid_to: "",
                });
                drawShiftRows();
              },
            }),
            saveBtn,
          ])
        : null,
    ]);

    whCard.append(
      el("div", { class: "toolbar" }, [
        el("h2", { class: "section-heading", text: "Working hours" }),
        el("div", { class: "toolbar-group" }, [staffSel]),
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
      options: staffList.map((st) => ({ value: String(st.id), label: `${st.full_name} (${st.code})` })),
    });
    const fType = createFormField({
      id: "lv-type",
      fieldName: "leave_type_value",
      label: "Leave type",
      type: "select",
      required: true,
      options: [{ value: "", label: "Select leave type" }, ...leaveTypes],
    });
    const fFrom = createFormField({ id: "lv-from", fieldName: "from_date", label: "From date", type: "date", rule: "working_hours_date", required: true });
    const fTo = createFormField({ id: "lv-to", fieldName: "to_date", label: "To date", type: "date", rule: "working_hours_date", required: true });
    const fReason = createFormField({ id: "lv-reason", fieldName: "reason", label: "Reason", type: "textarea", rule: "reason_500", required: true });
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
      if (leaveFilterStaff) params.set("staff_id", leaveFilterStaff);
      if (leaveFilterFrom) params.set("from", leaveFilterFrom);
      if (leaveFilterTo) params.set("to", leaveFilterTo);
      if (leaveFilterStatus) params.set("status", leaveFilterStatus);
      leaveRows = await apiRequest(`/api/leave${params.toString() ? "?" + params.toString() : ""}`);
      renderLeaveCard(clashes);
    } catch (err) {
      renderError(leaveCard, err.message || "Failed to load leave records.", loadLeaves);
    }
  }

  function renderLeaveCard(clashes = []) {
    clear(leaveCard);

    const filterStaffSel = el(
      "select",
      {
        class: "form-control",
        onChange: (ev) => {
          leaveFilterStaff = ev.target.value;
          loadLeaves();
        },
      },
      [
        el("option", { value: "", text: "All staff", selected: !leaveFilterStaff }),
        ...staffList.map((st) =>
          el("option", { value: String(st.id), text: st.full_name, selected: String(st.id) === leaveFilterStaff })
        ),
      ]
    );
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

    const clashBox =
      clashes.length > 0
        ? el("div", { class: "notice-box stack-gap" }, [
            el("strong", { text: "Booked appointments clashing with the added leave (not automatically cancelled):" }),
            ...clashes.map((c) =>
              el("div", { text: `${c.code} (${c.patient_name}) on ${c.local_date} at ${c.local_start_time} - ${c.local_end_time}` })
            ),
          ])
        : null;

    leaveCard.append(
      el("div", { class: "toolbar" }, [
        el("h2", { class: "section-heading", text: "Leave" }),
        canEdit
          ? el("button", { type: "button", class: "btn btn-primary", text: "Add leave", onClick: openAddLeaveModal })
          : null,
      ]),
      el("div", { class: "toolbar-group" }, [
        filterStaffSel,
        el("div", { class: "form-field" }, [filterFromIn]),
        el("div", { class: "form-field" }, [filterToIn]),
        filterStatusSel,
      ]),
      clashBox,
      createTable({
        columns: [
          { label: "Staff", key: "staff_name" },
          { label: "Type", key: "leave_type_value" },
          { label: "From", key: "from_date" },
          { label: "To", key: "to_date" },
          {
            label: "Status",
            render: (r) =>
              el("span", {
                class: `badge ${r.status === "approved" ? "badge-active" : "badge-inactive"}`,
                text: r.status,
              }),
          },
          { label: "Reason", key: "reason" },
          {
            label: "More",
            render: (r) =>
              canEdit && r.status === "approved"
                ? createMoreMenu([
                    {
                      label: "Cancel leave",
                      danger: true,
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
                        try {
                          await apiRequest(`/api/leave/${r.id}/cancel`, {
                            method: "POST",
                            body: { reason: res.reason },
                          });
                          showToast("Leave cancelled.");
                          await loadLeaves();
                        } catch (err) {
                          showToast(err.message || "Could not cancel leave.", "error");
                        }
                      },
                    },
                  ])
                : "-",
          },
        ],
        rows: leaveRows,
        emptyText: "No leave entries match the current filters.",
      })
    );
  }

  loadInitial();
}
