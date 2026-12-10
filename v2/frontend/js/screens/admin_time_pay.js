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

      const subTabNames = ["Working hours & Leave", "Attendance", "Salary & Payroll"];
      let activeSubTab = subTabNames[0];
      const subTabBar = el("div", { class: "tab-bar", role: "tablist" });
      const whLeavePane = el("div", { class: "stack-gap" }, [whCard, leaveCard]);
      const attendancePane = el("div", { class: "stack-gap hidden" });
      const payrollPane = el("div", { class: "stack-gap hidden" });

      let attendanceDate = new Date().toISOString().slice(0, 10);
      let selectedRunId = null;

      async function loadAttendancePane() {
        renderLoading(attendancePane, "Loading branch attendance...");
        try {
          const rows = await apiRequest(`/api/hr/attendance?attendance_date=${encodeURIComponent(attendanceDate)}`);
          clear(attendancePane);

          const dateInput = createInput({ type: "date", value: attendanceDate });
          const filterBar = el("div", { class: "filter-bar" }, [
            el("div", { class: "filter-field" }, [
              el("label", { text: "Date" }),
              dateInput,
            ]),
            el("button", {
              type: "button",
              class: "btn btn-secondary",
              text: "Load date",
              onClick: () => {
                if (dateInput.value) {
                  attendanceDate = dateInput.value;
                  loadAttendancePane();
                }
              },
            }),
          ]);

          function openMarkAttendanceDrawer(row) {
            const fStatus = createFormField({
              id: "att-status",
              fieldName: "status",
              label: "Attendance status",
              type: "select",
              required: true,
              value: row.status || "present",
              options: [
                { value: "present", label: "Present" },
                { value: "half_day", label: "Half day" },
                { value: "absent", label: "Absent" },
                { value: "leave", label: "On leave" },
                { value: "holiday", label: "Holiday" },
              ],
            });
            const fIn = createFormField({
              id: "att-in",
              fieldName: "check_in_time",
              label: "Check-in time",
              rule: "time_hhmm",
              placeholder: "HH:MM (optional)",
              value: row.check_in ? new Date(row.check_in).toTimeString().slice(0, 5) : "",
            });
            const fOut = createFormField({
              id: "att-out",
              fieldName: "check_out_time",
              label: "Check-out time",
              rule: "time_hhmm",
              placeholder: "HH:MM (optional)",
              value: row.check_out ? new Date(row.check_out).toTimeString().slice(0, 5) : "",
            });
            const errBox = el("div", { class: "error-box hidden" });
            const saveBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Save attendance" });

            const form = el(
              "form",
              {
                class: "stack-gap",
                noValidate: true,
                onSubmit: async (ev) => {
                  ev.preventDefault();
                  if (!validateForm(form, errBox)) return;
                  saveBtn.disabled = true;
                  try {
                    await apiRequest("/api/hr/attendance", {
                      method: "PUT",
                      body: {
                        staff_id: row.staff_id,
                        attendance_date: attendanceDate,
                        status: fStatus.querySelector("#att-status").value,
                        check_in_time: fIn.querySelector("#att-in").value.trim() || null,
                        check_out_time: fOut.querySelector("#att-out").value.trim() || null,
                      },
                    });
                    showToast(`Attendance saved for ${row.staff_name}.`);
                    closeDrawer();
                    loadAttendancePane();
                  } catch (err) {
                    applyFormApiErrors(form, err, errBox);
                  } finally {
                    saveBtn.disabled = false;
                  }
                },
              },
              [
                errBox,
                el("div", { class: "soft-panel" }, [
                  el("strong", { text: `${row.staff_name} (${row.staff_code})` }),
                  el("div", { class: "muted-text", text: `Date: ${attendanceDate}` }),
                ]),
                fStatus,
                fIn,
                fOut,
                el("div", { class: "inline-gap" }, [
                  el("button", { type: "button", class: "btn btn-secondary", text: "Cancel", onClick: closeDrawer }),
                  saveBtn,
                ]),
              ]
            );
            openDrawer({ title: "Mark attendance", body: form });
          }

          attendancePane.appendChild(
            el("section", { class: "card stack-gap" }, [
              el("div", {}, [
                el("h2", { class: "section-heading", text: "Daily attendance roster" }),
                el("p", { class: "muted-text", text: "Staff members check in from Home or attendance can be updated here." }),
              ]),
              filterBar,
              createTable({
                columns: [
                  { label: "Staff", render: (r) => `${r.staff_name} (${r.staff_code})` },
                  { label: "Designation", render: (r) => r.designation || "-" },
                  {
                    label: "Status",
                    render: (r) =>
                      el("span", {
                        class: `badge ${r.status === "present" ? "badge-active" : r.status === "absent" ? "badge-inactive" : "badge-soft"}`,
                        text: r.status ? String(r.status).replace("_", " ") : "unmarked",
                      }),
                  },
                  { label: "Check in", render: (r) => (r.check_in ? new Date(r.check_in).toLocaleTimeString() : "-") },
                  { label: "Check out", render: (r) => (r.check_out ? new Date(r.check_out).toLocaleTimeString() : "-") },
                  {
                    label: "Actions",
                    render: (r) =>
                      canEdit
                        ? el("button", {
                            type: "button",
                            class: "btn btn-secondary",
                            text: "Mark",
                            onClick: () => openMarkAttendanceDrawer(r),
                          })
                        : "-",
                  },
                ],
                rows,
                emptyText: "No active staff assigned to this branch.",
              }),
            ])
          );
        } catch (err) {
          renderError(attendancePane, err.message || "Failed to load attendance.", loadAttendancePane);
        }
      }

      async function loadPayrollPane() {
        renderLoading(payrollPane, "Loading salary structures and payroll runs...");
        try {
          const [structures, runs] = await Promise.all([
            apiRequest("/api/hr/salary-structures"),
            apiRequest("/api/hr/payroll-runs"),
          ]);
          clear(payrollPane);

          function openSalaryStructureDrawer() {
            const fStaff = createFormField({
              id: "sal-staff",
              fieldName: "staff_id",
              label: "Staff member",
              type: "select",
              required: true,
              value: staffList[0] ? String(staffList[0].id) : "",
              options: staffList.map((s) => ({ value: String(s.id), label: `${s.full_name} (${s.staff_code})` })),
            });
            const fBase = createFormField({
              id: "sal-base",
              fieldName: "base_rupees",
              label: "Monthly base salary (Rs.)",
              rule: "money_nonzero",
              required: true,
              placeholder: "e.g. 45000.00",
            });
            const fFrom = createFormField({
              id: "sal-from",
              fieldName: "valid_from",
              label: "Valid from",
              type: "date",
              rule: "working_hours_date",
              required: true,
              value: new Date().toISOString().slice(0, 10),
            });
            const fTo = createFormField({
              id: "sal-to",
              fieldName: "valid_to",
              label: "Valid to (optional)",
              type: "date",
            });
            const errBox = el("div", { class: "error-box hidden" });
            const saveBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Save salary structure" });

            const form = el(
              "form",
              {
                class: "stack-gap",
                noValidate: true,
                onSubmit: async (ev) => {
                  ev.preventDefault();
                  if (!validateForm(form, errBox)) return;
                  saveBtn.disabled = true;
                  try {
                    await apiRequest("/api/hr/salary-structures", {
                      method: "POST",
                      body: {
                        staff_id: Number(fStaff.querySelector("#sal-staff").value),
                        base_rupees: fBase.querySelector("#sal-base").value.trim(),
                        valid_from: fFrom.querySelector("#sal-from").value,
                        valid_to: fTo.querySelector("#sal-to").value || null,
                      },
                    });
                    showToast("Salary structure added.");
                    closeDrawer();
                    loadPayrollPane();
                  } catch (err) {
                    applyFormApiErrors(form, err, errBox);
                  } finally {
                    saveBtn.disabled = false;
                  }
                },
              },
              [
                errBox,
                fStaff,
                fBase,
                fFrom,
                fTo,
                el("div", { class: "inline-gap" }, [
                  el("button", { type: "button", class: "btn btn-secondary", text: "Cancel", onClick: closeDrawer }),
                  saveBtn,
                ]),
              ]
            );
            openDrawer({ title: "Set salary structure", body: form });
          }

          function openGenerateRunModal() {
            const fMonth = createFormField({
              id: "pay-month",
              fieldName: "month",
              label: "Payroll month",
              type: "month",
              required: true,
              value: new Date().toISOString().slice(0, 7),
            });
            const errBox = el("div", { class: "error-box hidden" });
            const runBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Generate run" });
            const form = el(
              "form",
              {
                class: "stack-gap",
                noValidate: true,
                onSubmit: async (ev) => {
                  ev.preventDefault();
                  const m = (fMonth.querySelector("#pay-month").value || "").trim();
                  const yPart = Number(m.slice(0, 4));
                  const mPart = Number(m.slice(5, 7));
                  if (m.length !== 7 || m[4] !== "-" || !Number.isInteger(yPart) || !Number.isInteger(mPart) || mPart < 1 || mPart > 12) {
                    errBox.textContent = "Select a valid YYYY-MM month.";
                    errBox.classList.remove("hidden");
                    return;
                  }
                  runBtn.disabled = true;
                  try {
                    const created = await apiRequest("/api/hr/payroll-runs", {
                      method: "POST",
                      body: { month: m },
                    });
                    selectedRunId = created.id;
                    modal.close();
                    showToast(`Draft payroll run created for ${created.month}.`);
                    loadPayrollPane();
                  } catch (err) {
                    applyFormApiErrors(form, err, errBox);
                  } finally {
                    runBtn.disabled = false;
                  }
                },
              },
              [
                el("p", {
                  class: "muted-text",
                  text: "Generates draft payslips for active branch staff with salary structures and pro-rata absent/unpaid leave deductions.",
                }),
                errBox,
                fMonth,
                el("div", { class: "inline-gap" }, [
                  el("button", { type: "button", class: "btn btn-secondary", text: "Cancel", onClick: () => modal.close() }),
                  runBtn,
                ]),
              ]
            );
            const modal = openModal({ title: "Generate monthly payroll", body: form });
          }

          function openAddPayslipLineDrawer(slip, onUpdated) {
            const fKind = createFormField({
              id: "pl-kind",
              fieldName: "kind",
              label: "Kind",
              type: "select",
              required: true,
              value: "allowance",
              options: [
                { value: "allowance", label: "Allowance (+)" },
                { value: "deduction", label: "Deduction (-)" },
              ],
            });
            const fLabel = createFormField({
              id: "pl-label",
              fieldName: "label",
              label: "Description",
              rule: "short_text",
              required: true,
              placeholder: "e.g. Performance bonus or Advance recovery",
            });
            const fAmt = createFormField({
              id: "pl-amt",
              fieldName: "amount_rupees",
              label: "Amount (Rs.)",
              rule: "money_nonzero",
              required: true,
              placeholder: "e.g. 1500.00",
            });
            const errBox = el("div", { class: "error-box hidden" });
            const saveBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Add line" });

            const form = el(
              "form",
              {
                class: "stack-gap",
                noValidate: true,
                onSubmit: async (ev) => {
                  ev.preventDefault();
                  if (!validateForm(form, errBox)) return;
                  saveBtn.disabled = true;
                  try {
                    await apiRequest(`/api/hr/payslips/${slip.id}/lines`, {
                      method: "POST",
                      body: {
                        kind: fKind.querySelector("#pl-kind").value,
                        label: fLabel.querySelector("#pl-label").value.trim(),
                        amount_rupees: fAmt.querySelector("#pl-amt").value.trim(),
                      },
                    });
                    showToast("Payslip line added.");
                    closeDrawer();
                    onUpdated();
                  } catch (err) {
                    applyFormApiErrors(form, err, errBox);
                  } finally {
                    saveBtn.disabled = false;
                  }
                },
              },
              [
                errBox,
                el("div", { class: "soft-panel" }, [el("strong", { text: `${slip.staff_name} (${slip.month})` })]),
                fKind,
                fLabel,
                fAmt,
                el("div", { class: "inline-gap" }, [
                  el("button", { type: "button", class: "btn btn-secondary", text: "Cancel", onClick: closeDrawer }),
                  saveBtn,
                ]),
              ]
            );
            openDrawer({ title: "Adjust payslip", body: form });
          }

          const salaryCard = el("section", { class: "card stack-gap" }, [
            el("div", { class: "toolbar" }, [
              el("div", {}, [
                el("h2", { class: "section-heading", text: "Salary structures" }),
                el("p", { class: "muted-text", text: "Monthly base pay effective dates per staff member." }),
              ]),
              canEdit
                ? el("button", {
                    type: "button",
                    class: "btn btn-secondary",
                    text: "Set salary",
                    onClick: openSalaryStructureDrawer,
                  })
                : null,
            ]),
            createTable({
              columns: [
                { label: "Staff", render: (r) => `${r.staff_name} (${r.staff_code})` },
                { label: "Base (Rs.)", render: (r) => r.base_rupees },
                { label: "Valid from", render: (r) => r.valid_from },
                { label: "Valid to", render: (r) => r.valid_to || "Current" },
              ],
              rows: structures,
              emptyText: "No salary structures configured yet.",
            }),
          ]);

          if (runs.length > 0 && !runs.some((r) => r.id === selectedRunId)) {
            selectedRunId = runs[0].id;
          }
          const activeRun = runs.find((r) => r.id === selectedRunId) || null;

          const runChildren = [
            el("div", { class: "toolbar" }, [
              el("div", {}, [
                el("h2", { class: "section-heading", text: "Payroll runs" }),
                el("p", { class: "muted-text", text: "Generate monthly runs, add adjustments, finalize, and mark paid." }),
              ]),
              canEdit
                ? el("button", {
                    type: "button",
                    class: "btn btn-primary",
                    text: "Generate payroll",
                    onClick: openGenerateRunModal,
                  })
                : null,
            ]),
            createTable({
              columns: [
                { label: "Month", render: (r) => r.month },
                {
                  label: "Status",
                  render: (r) =>
                    el("span", {
                      class: `badge ${r.status === "final" ? "badge-active" : "badge-notice"}`,
                      text: r.status,
                    }),
                },
                { label: "Staff", render: (r) => String(r.staff_count) },
                { label: "Total Net (Rs.)", render: (r) => r.total_net_rupees },
                { label: "Paid", render: (r) => `${r.paid_count} / ${r.staff_count}` },
                {
                  label: "Actions",
                  render: (r) =>
                    el("button", {
                      type: "button",
                      class: "btn btn-secondary",
                      text: selectedRunId === r.id ? "Selected" : "View slips",
                      onClick: () => {
                        selectedRunId = r.id;
                        loadPayrollPane();
                      },
                    }),
                },
              ],
              rows: runs,
              emptyText: "No payroll runs created yet.",
            }),
          ];

          if (activeRun) {
            runChildren.push(
              el("div", { class: "toolbar" }, [
                el("h3", { class: "section-heading", text: `Payslips for ${activeRun.month} (${activeRun.status})` }),
                canEdit && activeRun.status === "draft"
                  ? el("button", {
                      type: "button",
                      class: "btn btn-secondary",
                      text: "Finalize run",
                      onClick: async () => {
                        const res = await confirmDialog({
                          title: "Finalize payroll run",
                          message: `Finalize ${activeRun.month}? Once finalized, line adjustments lock and payslips become visible to staff.`,
                          confirmLabel: "Finalize",
                        });
                        if (!res.confirmed) return;
                        try {
                          await apiRequest(`/api/hr/payroll-runs/${activeRun.id}/finalize`, { method: "POST" });
                          showToast(`Payroll ${activeRun.month} finalized.`);
                          loadPayrollPane();
                        } catch (err) {
                          showToast(err.message || "Could not finalize payroll.", "error");
                        }
                      },
                    })
                  : null,
              ]),
              createTable({
                columns: [
                  { label: "Staff", render: (s) => `${s.staff_name} (${s.staff_code})` },
                  { label: "Base (Rs.)", render: (s) => s.base_rupees },
                  { label: "Allowances", render: (s) => s.allowances_rupees },
                  { label: "Deductions", render: (s) => s.deductions_rupees },
                  { label: "Net Pay (Rs.)", render: (s) => s.net_rupees },
                  {
                    label: "Status",
                    render: (s) =>
                      el("span", {
                        class: `badge ${s.status === "paid" ? "badge-active" : "badge-soft"}`,
                        text: s.status,
                      }),
                  },
                  {
                    label: "More",
                    render: (s) => {
                      const items = [];
                      if (canEdit && activeRun.status === "draft") {
                        items.push({
                          label: "Add allowance/deduction",
                          onClick: () => openAddPayslipLineDrawer(s, loadPayrollPane),
                        });
                      }
                      if (canEdit && activeRun.status === "final" && s.status !== "paid") {
                        items.push({
                          label: "Mark paid",
                          onClick: async () => {
                            try {
                              await apiRequest(`/api/hr/payslips/${s.id}/pay`, { method: "POST" });
                              showToast(`Marked payslip paid for ${s.staff_name}.`);
                              loadPayrollPane();
                            } catch (err) {
                              showToast(err.message || "Failed to mark payslip paid.", "error");
                            }
                          },
                        });
                      }
                      return items.length > 0 ? createMoreMenu(items) : "-";
                    },
                  },
                ],
                rows: activeRun.payslips || [],
                emptyText: "No payslips in this run.",
              })
            );
          }

          payrollPane.append(salaryCard, el("section", { class: "card stack-gap" }, runChildren));
        } catch (err) {
          renderError(payrollPane, err.message || "Failed to load payroll.", loadPayrollPane);
        }
      }

      function renderSubTabs() {
        clear(subTabBar);
        for (const label of subTabNames) {
          subTabBar.appendChild(
            el("button", {
              type: "button",
              class: `tab-btn${activeSubTab === label ? " active" : ""}`,
              text: label,
              onClick: () => {
                activeSubTab = label;
                renderSubTabs();
                whLeavePane.classList.toggle("hidden", label !== "Working hours & Leave");
                attendancePane.classList.toggle("hidden", label !== "Attendance");
                payrollPane.classList.toggle("hidden", label !== "Salary & Payroll");
                if (label === "Attendance") loadAttendancePane();
                else if (label === "Salary & Payroll") loadPayrollPane();
              },
            })
          );
        }
      }

      renderSubTabs();
      host.append(subTabBar, whLeavePane, attendancePane, payrollPane);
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
                class: `badge ${
                  r.status === "approved"
                    ? "badge-active"
                    : r.status === "requested"
                    ? "badge-notice"
                    : "badge-inactive"
                }`,
                text: r.status,
              }),
          },
          { label: "Reason", key: "reason" },
          {
            label: "More",
            render: (r) =>
              canEdit && r.status === "requested"
                ? createMoreMenu([
                    {
                      label: "Approve leave",
                      onClick: async () => {
                        try {
                          const res = await apiRequest(`/api/hr/leave-requests/${r.id}/approve`, {
                            method: "POST",
                          });
                          if (res.clashing_appointments && res.clashing_appointments.length > 0) {
                            showToast(
                              `Approved with ${res.clashing_appointments.length} clashing appointment(s).`,
                              "error"
                            );
                          } else {
                            showToast(`Approved leave for ${r.staff_name}.`);
                          }
                          await loadLeaves();
                        } catch (err) {
                          showToast(err.message || "Could not approve leave.", "error");
                        }
                      },
                    },
                    {
                      label: "Reject leave",
                      danger: true,
                      onClick: async () => {
                        const res = await confirmDialog({
                          title: "Reject leave request",
                          message: `Reject ${r.leave_type_value} leave for ${r.staff_name} (${r.from_date} to ${r.to_date})?`,
                          confirmLabel: "Reject leave",
                          danger: true,
                          requireReason: true,
                          reasonRule: "reason_500",
                        });
                        if (!res.confirmed) return;
                        try {
                          await apiRequest(`/api/hr/leave-requests/${r.id}/reject`, {
                            method: "POST",
                            body: { reason: res.reason },
                          });
                          showToast("Leave request rejected.");
                          await loadLeaves();
                        } catch (err) {
                          showToast(err.message || "Could not reject leave.", "error");
                        }
                      },
                    },
                  ])
                : canEdit && r.status === "approved"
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
