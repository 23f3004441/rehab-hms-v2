import { apiRequest } from "../api.js";
import {
  clear,
  closeDrawer,
  confirmDialog,
  createFormField,
  createMoreMenu,
  createTable,
  el,
  openDrawer,
  renderError,
  renderLoading,
  showToast,
} from "../ui.js";
import { applyFormApiErrors, validateForm } from "../validate.js";

const TABS = ["Overview", "My Attendance & Leave", "My Payslips"];

function formatDateTime(isoStr) {
  if (!isoStr) return "-";
  const d = new Date(isoStr);
  return Number.isNaN(d.getTime()) ? String(isoStr) : d.toLocaleString();
}

function attendanceStatusBadge(status) {
  const map = {
    present: "badge-active",
    half_day: "badge-soft",
    leave: "badge-notice",
    absent: "badge-inactive",
    holiday: "badge-soft",
  };
  return el("span", {
    class: `badge ${map[status] || "badge-soft"}`,
    text: status ? String(status).replace("_", " ") : "Not marked",
  });
}

function leaveStatusBadge(status) {
  const map = {
    requested: "badge-notice",
    approved: "badge-active",
    rejected: "badge-inactive",
    cancelled: "badge-inactive",
  };
  return el("span", {
    class: `badge ${map[status] || "badge-soft"}`,
    text: String(status || "-"),
  });
}

export function renderHomeScreen(container, ctx) {
  clear(container);
  let activeTab = ctx.homeTab && TABS.includes(ctx.homeTab) ? ctx.homeTab : TABS[0];

  const tabBar = el("div", { class: "tab-bar", role: "tablist" });
  const body = el("div", { class: "stack-gap" });
  container.append(
    el("div", { class: "page-header" }, [
      el("div", {}, [
        el("h1", { class: "page-title", text: `Welcome back, ${ctx.me.full_name}` }),
        el("p", {
          class: "muted-text",
          text: `Active branch: ${ctx.me.branch_name} (${ctx.me.role})`,
        }),
      ]),
    ]),
    tabBar,
    body
  );

  function renderTabButtons() {
    clear(tabBar);
    for (const label of TABS) {
      tabBar.appendChild(
        el("button", {
          type: "button",
          class: `tab-btn${activeTab === label ? " active" : ""}`,
          text: label,
          onClick: () => {
            activeTab = label;
            renderTabButtons();
            renderActiveTab();
          },
        })
      );
    }
  }

  async function renderOverviewTab() {
    renderLoading(body, "Loading home summary...");
    try {
      const summary = await apiRequest("/api/home/summary");
      clear(body);

      const att = summary.my_attendance;
      const attActions = [];
      if (!att || !att.check_in) {
        attActions.push(
          el("button", {
            type: "button",
            class: "btn btn-primary",
            text: "Check in",
            onClick: async () => {
              try {
                await apiRequest("/api/hr/my/check-in", { method: "POST" });
                showToast("Checked in for today.");
                renderOverviewTab();
              } catch (err) {
                showToast(err.message || "Unable to check in.", "error");
              }
            },
          })
        );
      } else if (!att.check_out) {
        attActions.push(
          el("button", {
            type: "button",
            class: "btn btn-primary",
            text: "Check out",
            onClick: async () => {
              try {
                await apiRequest("/api/hr/my/check-out", { method: "POST" });
                showToast("Checked out for today.");
                renderOverviewTab();
              } catch (err) {
                showToast(err.message || "Unable to check out.", "error");
              }
            },
          })
        );
      }
      attActions.push(
        el("button", {
          type: "button",
          class: "btn btn-secondary",
          text: "Leave & Payslips",
          onClick: () => {
            activeTab = "My Attendance & Leave";
            renderTabButtons();
            renderActiveTab();
          },
        })
      );

      const strip = el("section", { class: "card home-self-strip" }, [
        el("div", { class: "stack-gap" }, [
          el("div", { class: "toolbar" }, [
            el("strong", { text: `Today (${summary.today})` }),
            attendanceStatusBadge(att?.status || null),
            summary.my_pending_leave_count > 0
              ? el("span", {
                  class: "badge badge-notice",
                  text: `${summary.my_pending_leave_count} pending leave request(s)`,
                })
              : null,
          ]),
          el("p", {
            class: "muted-text",
            text: att
              ? `Check-in: ${formatDateTime(att.check_in)} | Check-out: ${formatDateTime(att.check_out)}`
              : "You have not checked in today.",
          }),
        ]),
        el("div", { class: "inline-gap" }, attActions),
      ]);
      body.appendChild(strip);

      if (!summary.tiles || summary.tiles.length === 0) {
        body.appendChild(
          el("div", { class: "card" }, [
            el("p", {
              class: "muted-text",
              text: "Use the left navigation menu to open available workspace areas.",
            }),
          ])
        );
        return;
      }

      const grid = el("div", { class: "kpi-grid" });
      for (const tile of summary.tiles) {
        const toneClass = tile.tone && tile.tone !== "default" ? ` kpi-tile-${tile.tone}` : "";
        grid.appendChild(
          el(
            "button",
            {
              type: "button",
              class: `kpi-tile${toneClass}`,
              onClick: () => {
                if (tile.nav_view) {
                  ctx.navigate({ view: tile.nav_view, tab: tile.nav_tab || null });
                }
              },
            },
            [
              el("span", { class: "kpi-label", text: tile.label }),
              el("strong", { class: "kpi-value", text: tile.value }),
              el("span", { class: "kpi-sub", text: tile.subtitle }),
            ]
          )
        );
      }
      body.appendChild(grid);
    } catch (err) {
      renderError(body, err.message || "Failed to load home summary.", renderOverviewTab);
    }
  }

  function openLeaveRequestDrawer(leaveOptions, onSaved) {
    const todayIso = new Date().toISOString().slice(0, 10);
    const fType = createFormField({
      id: "self-lv-type",
      fieldName: "leave_type_value",
      label: "Leave type",
      type: "select",
      required: true,
      value: leaveOptions[0]?.value || "",
      options: leaveOptions.map((o) => ({ value: o.value, label: o.label })),
    });
    const fFrom = createFormField({
      id: "self-lv-from",
      fieldName: "from_date",
      label: "From date",
      type: "date",
      value: todayIso,
      rule: "working_hours_date",
      required: true,
    });
    const fTo = createFormField({
      id: "self-lv-to",
      fieldName: "to_date",
      label: "To date",
      type: "date",
      value: todayIso,
      rule: "working_hours_date",
      required: true,
    });
    const fReason = createFormField({
      id: "self-lv-reason",
      fieldName: "reason",
      label: "Reason",
      type: "textarea",
      rule: "reason_500",
      required: true,
      placeholder: "Reason for leave (10 to 500 characters)",
    });

    const errorBanner = el("div", { class: "error-box hidden" });
    const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Submit request" });

    const form = el(
      "form",
      {
        class: "stack-gap",
        noValidate: true,
        onSubmit: async (ev) => {
          ev.preventDefault();
          if (!validateForm(form, errorBanner)) return;
          const fromVal = fFrom.querySelector("#self-lv-from").value;
          const toVal = fTo.querySelector("#self-lv-to").value;
          if (toVal < fromVal) {
            errorBanner.textContent = "To date must be on or after from date.";
            errorBanner.classList.remove("hidden");
            return;
          }
          submitBtn.disabled = true;
          try {
            await apiRequest("/api/hr/my/leave-requests", {
              method: "POST",
              body: {
                leave_type_value: fType.querySelector("#self-lv-type").value,
                from_date: fromVal,
                to_date: toVal,
                reason: fReason.querySelector("#self-lv-reason").value.trim(),
              },
            });
            showToast("Leave request submitted.");
            closeDrawer();
            onSaved();
          } catch (err) {
            applyFormApiErrors(form, err, errorBanner);
          } finally {
            submitBtn.disabled = false;
          }
        },
      },
      [
        errorBanner,
        fType,
        fFrom,
        fTo,
        fReason,
        el("div", { class: "inline-gap" }, [
          el("button", { type: "button", class: "btn btn-secondary", text: "Cancel", onClick: closeDrawer }),
          submitBtn,
        ]),
      ]
    );
    openDrawer({ title: "Request leave", body: form });
  }

  async function openCancelLeaveModal(leaveRow, onSaved) {
    const res = await confirmDialog({
      title: "Cancel leave request",
      message: `Cancel ${leaveRow.leave_type_value} leave from ${leaveRow.from_date} to ${leaveRow.to_date}?`,
      confirmLabel: "Cancel leave",
      danger: true,
      requireReason: true,
      reasonRule: "reason_500",
    });
    if (!res.confirmed) return;
    try {
      await apiRequest(`/api/hr/my/leave-requests/${leaveRow.id}/cancel`, {
        method: "POST",
        body: { reason: res.reason },
      });
      showToast("Leave request cancelled.");
      onSaved();
    } catch (err) {
      showToast(err.message || "Failed to cancel leave request.", "error");
    }
  }

  async function renderMyAttendanceAndLeaveTab() {
    renderLoading(body, "Loading attendance and leave...");
    try {
      const [attRows, leaveRows, leaveOpts] = await Promise.all([
        apiRequest("/api/hr/my/attendance"),
        apiRequest("/api/hr/my/leave-requests"),
        apiRequest("/api/hr/my/leave-options"),
      ]);
      clear(body);

      const attCard = el("section", { class: "card stack-gap" }, [
        el("div", { class: "toolbar" }, [
          el("div", {}, [
            el("h2", { class: "section-heading", text: "My recent attendance" }),
            el("p", { class: "muted-text", text: "Last 14 recorded days." }),
          ]),
          el("div", { class: "inline-gap" }, [
            el("button", {
              type: "button",
              class: "btn btn-secondary",
              text: "Check in",
              onClick: async () => {
                try {
                  await apiRequest("/api/hr/my/check-in", { method: "POST" });
                  showToast("Checked in.");
                  renderMyAttendanceAndLeaveTab();
                } catch (err) {
                  showToast(err.message || "Check-in failed.", "error");
                }
              },
            }),
            el("button", {
              type: "button",
              class: "btn btn-secondary",
              text: "Check out",
              onClick: async () => {
                try {
                  await apiRequest("/api/hr/my/check-out", { method: "POST" });
                  showToast("Checked out.");
                  renderMyAttendanceAndLeaveTab();
                } catch (err) {
                  showToast(err.message || "Check-out failed.", "error");
                }
              },
            }),
          ]),
        ]),
        createTable({
          columns: [
            { label: "Date", render: (r) => r.attendance_date },
            { label: "Status", render: (r) => attendanceStatusBadge(r.status) },
            { label: "Check in", render: (r) => formatDateTime(r.check_in) },
            { label: "Check out", render: (r) => formatDateTime(r.check_out) },
          ],
          rows: attRows,
          emptyText: "No attendance records yet.",
        }),
      ]);

      const leaveCard = el("section", { class: "card stack-gap" }, [
        el("div", { class: "toolbar" }, [
          el("div", {}, [
            el("h2", { class: "section-heading", text: "My leave requests" }),
            el("p", { class: "muted-text", text: "Submit a leave request for admin review." }),
          ]),
          el("button", {
            type: "button",
            class: "btn btn-primary",
            text: "Request leave",
            onClick: () => openLeaveRequestDrawer(leaveOpts, renderMyAttendanceAndLeaveTab),
          }),
        ]),
        createTable({
          columns: [
            { label: "Type", render: (r) => r.leave_type_value },
            { label: "From", render: (r) => r.from_date },
            { label: "To", render: (r) => r.to_date },
            { label: "Status", render: (r) => leaveStatusBadge(r.status) },
            { label: "Reason", render: (r) => r.reason || "-" },
            { label: "Reviewed by", render: (r) => r.decided_by_staff_name || "-" },
            {
              label: "More",
              render: (r) =>
                r.status === "requested" || r.status === "approved"
                  ? createMoreMenu([
                      {
                        label: "Cancel request",
                        danger: true,
                        onClick: () => openCancelLeaveModal(r, renderMyAttendanceAndLeaveTab),
                      },
                    ])
                  : "-",
            },
          ],
          rows: leaveRows,
          emptyText: "No leave requests found.",
        }),
      ]);

      body.append(attCard, leaveCard);
    } catch (err) {
      renderError(body, err.message || "Failed to load attendance and leave.", renderMyAttendanceAndLeaveTab);
    }
  }

  function openPayslipDrawer(payslip) {
    const content = el("div", { class: "stack-gap" }, [
      el("div", { class: "soft-panel stack-gap" }, [
        el("strong", { text: `Month: ${payslip.month}` }),
        el("div", { text: `Staff: ${payslip.staff_name} (${payslip.staff_code})` }),
        el("div", { text: `Status: ${payslip.status}` }),
        payslip.paid_at ? el("div", { text: `Paid at: ${formatDateTime(payslip.paid_at)}` }) : null,
      ]),
      createTable({
        columns: [
          { label: "Kind", render: (l) => l.kind },
          { label: "Description", render: (l) => l.label },
          { label: "Amount (Rs.)", render: (l) => l.amount_rupees },
        ],
        rows: payslip.lines || [],
        emptyText: "No adjustments or deductions on this payslip.",
      }),
      el("div", { class: "card stack-gap-xs" }, [
        el("div", { text: `Base salary: Rs. ${payslip.base_rupees}` }),
        el("div", { text: `Total allowances: Rs. ${payslip.allowances_rupees}` }),
        el("div", { text: `Total deductions: Rs. ${payslip.deductions_rupees}` }),
        el("strong", { text: `Net payable: Rs. ${payslip.net_rupees}` }),
      ]),
    ]);
    openDrawer({ title: `Payslip ${payslip.month}`, body: content });
  }

  async function renderMyPayslipsTab() {
    renderLoading(body, "Loading your payslips...");
    try {
      const slips = await apiRequest("/api/hr/my/payslips");
      clear(body);
      body.appendChild(
        el("section", { class: "card stack-gap" }, [
          el("h2", { class: "section-heading", text: "My finalized payslips" }),
          createTable({
            columns: [
              { label: "Month", render: (r) => r.month },
              { label: "Base (Rs.)", render: (r) => r.base_rupees },
              { label: "Allowances (Rs.)", render: (r) => r.allowances_rupees },
              { label: "Deductions (Rs.)", render: (r) => r.deductions_rupees },
              { label: "Net Pay (Rs.)", render: (r) => r.net_rupees },
              {
                label: "Status",
                render: (r) =>
                  el("span", {
                    class: `badge ${r.status === "paid" ? "badge-active" : "badge-soft"}`,
                    text: r.status,
                  }),
              },
              {
                label: "Actions",
                render: (r) =>
                  el("button", {
                    type: "button",
                    class: "btn btn-secondary",
                    text: "Breakdown",
                    onClick: () => openPayslipDrawer(r),
                  }),
              },
            ],
            rows: slips,
            emptyText: "No finalized payslips available yet.",
          }),
        ])
      );
    } catch (err) {
      renderError(body, err.message || "Failed to load payslips.", renderMyPayslipsTab);
    }
  }

  function renderActiveTab() {
    if (activeTab === "Overview") renderOverviewTab();
    else if (activeTab === "My Attendance & Leave") renderMyAttendanceAndLeaveTab();
    else renderMyPayslipsTab();
  }

  renderTabButtons();
  renderActiveTab();
}
