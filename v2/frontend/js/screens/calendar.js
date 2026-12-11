import { apiRequest } from "../api.js";
import { formatAppointmentKindLabel, formatAppointmentStatusLabel } from "../labels.js";
import {
  clear,
  closeDrawer,
  confirmDialog,
  createInput,
  createMoreMenu,
  el,
  formatApiErrorMessage,
  hasPermission,
  openDrawer,
  openModal,
  renderEmpty,
  renderError,
  renderLoading,
  showToast,
} from "../ui.js";
import { applyFormApiErrors, validateControl, validateForm } from "../validate.js";
import { openBookingDrawer, openRescheduleModal } from "./calendar_booking.js";

const DAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];
const PX_PER_MIN = 2;
const NO_BOOK_PERMISSION_NOTE = "You do not have permission to book or change appointments.";

function formatBreakBandText(staffId, showDoctorName, staffNameById) {
  if (!showDoctorName) return "Break";
  const docName = staffNameById.get(Number(staffId));
  return docName ? `Break (${docName})` : "Break";
}

function parseIsoDate(iso) {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}

function addDaysIso(iso, delta) {
  const dt = parseIsoDate(iso);
  dt.setUTCDate(dt.getUTCDate() + delta);
  return dt.toISOString().slice(0, 10);
}

function mondayOfIso(iso) {
  const dt = parseIsoDate(iso);
  const wd = (dt.getUTCDay() + 6) % 7;
  dt.setUTCDate(dt.getUTCDate() - wd);
  return dt.toISOString().slice(0, 10);
}

function hhmmToMinutes(hhmm) {
  if (!hhmm) return 0;
  const [h, m] = hhmm.split(":").map(Number);
  return h * 60 + m;
}

function minutesToHhmm(total) {
  const h = Math.floor(total / 60);
  const m = total % 60;
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
}

function buildStaffColorMap(staffList) {
  const map = new Map();
  (staffList || []).forEach((st, idx) => {
    map.set(st.id, idx % 6);
  });
  return map;
}

function renderCalendarLegend(staffList, colorMap) {
  const items = [
    ...(staffList || []).map((st) => {
      const idx = colorMap.get(st.id) ?? 0;
      return el("span", { class: "cal-legend-item" }, [
        el("span", { class: `cal-legend-swatch cal-doc-${idx}` }),
        el("span", { text: st.full_name }),
      ]);
    }),
    el("span", { class: "cal-legend-item" }, [
      el("span", { class: "cal-legend-swatch cal-break" }),
      el("span", { text: "Break" }),
    ]),
    el("span", { class: "cal-legend-item" }, [
      el("span", { class: "cal-legend-swatch cal-leave" }),
      el("span", { text: "Leave" }),
    ]),
    el("span", { class: "cal-legend-item" }, [
      el("span", { class: "cal-legend-swatch cal-holiday" }),
      el("span", { text: "Holiday" }),
    ]),
  ];
  return el("div", { class: "cal-legend" }, items);
}

function layoutOverlappingEvents(appts) {
  const sorted = [...(appts || [])]
    .map((a) => ({
      appt: a,
      sMin: hhmmToMinutes(a.local_start_time),
      eMin: Math.max(hhmmToMinutes(a.local_end_time), hhmmToMinutes(a.local_start_time) + 15),
    }))
    .sort((a, b) => a.sMin - b.sMin || a.eMin - b.eMin || a.appt.staff_id - b.appt.staff_id || a.appt.id - b.appt.id);

  const clusters = [];
  let current = [];
  let clusterEnd = -1;
  for (const item of sorted) {
    if (current.length === 0 || item.sMin < clusterEnd) {
      current.push(item);
      clusterEnd = Math.max(clusterEnd, item.eMin);
    } else {
      clusters.push(current);
      current = [item];
      clusterEnd = item.eMin;
    }
  }
  if (current.length > 0) clusters.push(current);

  const laidOut = [];
  for (const cluster of clusters) {
    const laneEnds = [];
    for (const item of cluster) {
      let assigned = -1;
      for (let i = 0; i < laneEnds.length; i++) {
        if (laneEnds[i] <= item.sMin) {
          assigned = i;
          laneEnds[i] = item.eMin;
          break;
        }
      }
      if (assigned === -1) {
        assigned = laneEnds.length;
        laneEnds.push(item.eMin);
      }
      item.lane = assigned;
    }
    const laneCount = Math.max(1, laneEnds.length);
    for (const item of cluster) {
      laidOut.push({ ...item, laneCount });
    }
  }
  return laidOut;
}

export const screenMeta = {
  id: "Calendar",
  sidebarGroup: "Calendar",
  label: "Calendar",
  route: "#/calendar",
  permission: "calendar.book",
  isDefaultForGroup: true,
};

export function render(container, ctx) {
  return renderCalendarScreen(container, ctx);
}

export function renderCalendarScreen(container, ctx) {
  const canEdit = hasPermission(ctx, "calendar.book", "edit");
  let activeTab = ["Week", "Day", "Follow-ups due"].includes(ctx.calendarTab) ? ctx.calendarTab : "Week";

  clear(container);
  const header = el("div", { class: "page-header" }, [
    el("h1", { class: "page-title", text: "Calendar" }),
  ]);
  const tabBar = el("div", { class: "tab-bar", role: "tablist" });
  const tabHost = el("div");
  container.append(header, tabBar, tabHost);

  function renderTabs() {
    clear(tabBar);
    for (const tabName of ["Week", "Day", "Follow-ups due"]) {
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
            ctx.calendarTab = tabName;
            renderTabs();
            renderBody();
          },
        })
      );
    }
  }

  function renderBody() {
    if (activeTab === "Week") {
      renderScheduleTab(tabHost, "week");
    } else if (activeTab === "Day") {
      renderScheduleTab(tabHost, "day");
    } else {
      renderFollowupsTab(tabHost);
    }
  }

  function renderScheduleTab(host, mode) {
    let weekStart = null;
    let dayDate = null;
    let selectedStaffId = null;
    let staffInitialized = false;
    let allDocs = [];
    let scheduleData = null;
    let todayData = null;

    clear(host);
    const toolbar = el("div", { class: "toolbar" });
    const mainLayout = el("div", { class: "cal-layout" });
    const gridCard = el("div", { class: "cal-grid-wrap" });
    const todayCard = el("aside", { class: "card stack-gap" });
    mainLayout.append(gridCard, todayCard);
    host.append(toolbar, mainLayout);

    function openEpisodeChoiceModal(appt, details) {
      const errorBox = el("div", { class: "error-box hidden" });
      const opts = details.options || [];
      let chosen = details.suggested || (opts[0] && opts[0].choice) || "new";

      const radioGroup = el(
        "div",
        { class: "stack-gap" },
        opts.map((opt) =>
          el("label", { class: "followup-item inline-gap" }, [
            el("input", {
              type: "radio",
              name: "ep-choice",
              value: opt.choice,
              checked: opt.choice === chosen,
              onChange: () => {
                chosen = opt.choice;
              },
            }),
            el("span", { text: opt.label + (opt.suggested ? " (Suggested)" : "") }),
          ])
        )
      );

      const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Confirm check in" });
      const form = el("form", {
        class: "stack-gap",
        onSubmit: async (ev) => {
          ev.preventDefault();
          errorBox.classList.add("hidden");
          submitBtn.disabled = true;
          try {
            const res = await apiRequest(`/api/appointments/${appt.id}/check-in`, {
              method: "POST",
              body: { episode_choice: chosen },
            });
            modal.close();
            closeDrawer();
            showToast(res.message || "Checked in. Patient is now waiting for vitals.");
            await loadScheduleAndToday();
          } catch (err) {
            errorBox.textContent = formatApiErrorMessage(err, "Check-in failed.");
            errorBox.classList.remove("hidden");
          } finally {
            submitBtn.disabled = false;
          }
        },
      }, [errorBox, radioGroup, submitBtn]);

      const modal = openModal({ title: "Select episode for check in", body: form });
    }

    async function runCheckIn(appt, targetErrorBox = null) {
      try {
        const res = await apiRequest(`/api/appointments/${appt.id}/check-in`, {
          method: "POST",
          body: {},
        });
        closeDrawer();
        showToast(res.message || "Patient checked in and waiting for vitals.");
        await loadScheduleAndToday();
      } catch (err) {
        if (err.code === "EPISODE_CHOICE_REQUIRED" && err.details) {
          openEpisodeChoiceModal(appt, err.details);
          return;
        }
        const msg = formatApiErrorMessage(err, "Check-in failed.");
        if (targetErrorBox) {
          targetErrorBox.textContent = msg;
          targetErrorBox.classList.remove("hidden");
        }
        showToast(msg, "error");
      }
    }

    async function runMarkNoShow(appt, targetErrorBox = null) {
      const res = await confirmDialog({
        title: `Mark no-show (${appt.code})`,
        message: `Mark ${appt.patient_name} as no-show?`,
        confirmLabel: "Confirm no-show",
        cancelLabel: "Keep booked",
        requireReason: true,
        reasonRule: "reason_500",
      });
      if (!res.confirmed) return;
      if (targetErrorBox) targetErrorBox.classList.add("hidden");
      try {
        await apiRequest(`/api/appointments/${appt.id}/no-show`, {
          method: "POST",
          body: { reason: res.reason },
        });
        closeDrawer();
        showToast(`${appt.code} marked no-show.`);
        await loadScheduleAndToday();
      } catch (err) {
        const fieldMsgs = Object.values(err?.details?.fields || {}).join(" ");
        const msg = fieldMsgs || formatApiErrorMessage(err, "Could not mark no-show.");
        if (targetErrorBox) {
          targetErrorBox.textContent = msg;
          targetErrorBox.classList.remove("hidden");
        }
        showToast(msg, "error");
      }
    }

    async function openAppointmentDrawer(apptOrId) {
      const id = typeof apptOrId === "number" ? apptOrId : apptOrId.id;
      const body = el("div", { class: "stack-gap" });
      openDrawer({ title: "Appointment details", body });
      renderLoading(body, "Loading appointment...");

      try {
        const appt = await apiRequest(`/api/appointments/${id}`);
        clear(body);

        if (appt.is_busy) {
          body.append(
            el("div", { class: "soft-panel stack-gap" }, [
              el("strong", { text: "Busy" }),
              el("div", { text: `${appt.staff_name} | ${appt.local_date} ${appt.local_start_time} - ${appt.local_end_time}` }),
              el("div", { class: "muted-text", text: "Patient details are hidden outside your scope." }),
            ])
          );
          return;
        }

        const drawerError = el("div", { class: "error-box hidden" });
        body.appendChild(drawerError);

        const isToday = scheduleData?.branch_today === appt.local_date || todayData?.local_date === appt.local_date;
        const canCheckIn = canEdit && isToday && appt.status === "booked";

        body.appendChild(
          el("div", { class: "soft-panel stack-gap" }, [
            el("div", { class: "toolbar" }, [
              el("strong", { text: `${appt.patient_name} (${appt.patient_code})` }),
              el("button", {
                type: "button",
                class: "btn-link",
                text: "Open patient",
                onClick: () => {
                  closeDrawer();
                  ctx.navigate({ view: "patient-record", patientId: appt.patient_id });
                },
              }),
            ]),
            el("div", { class: "form-help", text: `${appt.patient_age}y, ${appt.patient_sex} | Phone: ${appt.patient_masked_phone}` }),
          ])
        );

        if (appt.missed_warning) {
          body.appendChild(el("div", { class: "notice-box", text: appt.missed_warning }));
        }

        body.appendChild(
          el("ul", { class: "kv-list soft-panel" }, [
            el("li", { text: `Code: ${appt.code}` }),
            el("li", { text: `Kind: ${formatAppointmentKindLabel(appt.kind, { prose: true })}` }),
            el("li", { text: `Clinician: ${appt.staff_name}` }),
            el("li", { text: `Date: ${appt.local_date}` }),
            el("li", { text: `Time: ${appt.local_start_time} - ${appt.local_end_time}` }),
            el("li", { text: `Status: ${formatAppointmentStatusLabel(appt.status, { lowercase: true })}` }),
            appt.cancel_reason ? el("li", { text: `Cancel reason: ${appt.cancel_reason}` }) : null,
          ])
        );

        if (appt.status === "arrived") {
          body.appendChild(
            el("div", {
              class: "success-box",
              text: "Patient has checked in and is waiting for vitals.",
            })
          );
        }

        if (appt.status === "arrived" || appt.status === "in_progress" || appt.status === "completed") {
          body.appendChild(
            el("div", {
              class: "notice-box",
              text: "Checked-in appointments cannot be cancelled. Undo check-in is not available yet.",
            })
          );
        }

        if (canEdit && appt.status === "booked") {
          const actionRow = el("div", { class: "inline-gap" }, [
            canCheckIn
              ? el("button", {
                  type: "button",
                  class: "btn btn-primary",
                  text: "Check in",
                  onClick: () => runCheckIn(appt, drawerError),
                })
              : null,
            el("button", {
              type: "button",
              class: "btn",
              text: "Reschedule",
              onClick: () =>
                openRescheduleModal(ctx, appt, {
                  staffOptions: allDocs.length ? allDocs : scheduleData?.staff || [],
                  onRescheduled: async () => {
                    closeDrawer();
                    await loadScheduleAndToday();
                  },
                }),
            }),
            el("button", {
              type: "button",
              class: "btn btn-danger",
              text: "Cancel appointment",
              onClick: async () => {
                const res = await confirmDialog({
                  title: `Cancel ${appt.code}`,
                  message: `Cancel ${formatAppointmentKindLabel(appt.kind, { prose: true })} appointment for ${appt.patient_name}?`,
                  confirmLabel: "Confirm cancellation",
                  cancelLabel: "Keep appointment",
                  danger: true,
                  requireReason: true,
                  reasonRule: "reason_500",
                });
                if (!res.confirmed) return;
                drawerError.classList.add("hidden");
                try {
                  await apiRequest(`/api/appointments/${appt.id}/cancel`, {
                    method: "POST",
                    body: { reason: res.reason },
                  });
                  closeDrawer();
                  showToast(`Cancelled ${appt.code}.`);
                  await loadScheduleAndToday();
                } catch (err) {
                  const fieldMsgs = Object.values(err?.details?.fields || {}).join(" ");
                  const msg = fieldMsgs || formatApiErrorMessage(err, "Cancel failed.");
                  drawerError.textContent = msg;
                  drawerError.classList.remove("hidden");
                  showToast(msg, "error");
                }
              },
            }),
            el("button", {
              type: "button",
              class: "btn",
              text: "Mark no-show",
              onClick: () => runMarkNoShow(appt, drawerError),
            }),
          ].filter(Boolean));
          body.appendChild(actionRow);
        } else if (!canEdit && appt.status === "booked") {
          body.appendChild(el("div", { class: "muted-text", text: NO_BOOK_PERMISSION_NOTE }));
        }
        if (canEdit && (appt.status === "arrived" || appt.status === "in_progress")) {
          body.appendChild(
            el("button", {
              type: "button",
              class: "btn btn-primary",
              text: "Mark visit completed",
              onClick: async () => {
                try {
                  await apiRequest(`/api/appointments/${appt.id}/complete`, { method: "POST", body: {} });
                  closeDrawer();
                  showToast(`${appt.code} completed.`);
                  await loadScheduleAndToday();
                } catch (err) {
                  showToast(formatApiErrorMessage(err, "Could not complete the visit."), "error");
                }
              },
            })
          );
        }
      } catch (err) {
        renderError(body, formatApiErrorMessage(err, "Failed to load appointment details."));
      }
    }

    function renderToolbar() {
      clear(toolbar);
      const filterStaffList = allDocs.length > 0 ? allDocs : scheduleData?.staff || [];
      const staffSelect = el(
        "select",
        {
          class: "form-control",
          "aria-label": "Filter clinician",
          onChange: () => {
            selectedStaffId = staffSelect.value ? Number(staffSelect.value) : null;
            loadScheduleAndToday();
          },
        },
        [
          el("option", { value: "", text: "All staff", selected: selectedStaffId === null }),
          ...filterStaffList.map((st) =>
            el("option", {
              value: String(st.id),
              text: st.full_name,
              selected: selectedStaffId === st.id,
            })
          ),
        ]
      );

      const navGroup =
        mode === "week"
          ? [
              el("button", {
                type: "button",
                class: "btn",
                text: "Previous week",
                onClick: () => {
                  weekStart = addDaysIso(weekStart || scheduleData.week_start, -7);
                  loadScheduleAndToday();
                },
              }),
              el("button", {
                type: "button",
                class: "btn",
                text: "Today",
                onClick: () => {
                  weekStart = mondayOfIso(todayData?.local_date || scheduleData.branch_today);
                  loadScheduleAndToday();
                },
              }),
              el("button", {
                type: "button",
                class: "btn",
                text: "Next week",
                onClick: () => {
                  weekStart = addDaysIso(weekStart || scheduleData.week_start, 7);
                  loadScheduleAndToday();
                },
              }),
              staffSelect,
            ]
          : [
              el("button", {
                type: "button",
                class: "btn",
                text: "Previous day",
                onClick: () => {
                  dayDate = addDaysIso(dayDate || scheduleData.date, -1);
                  loadScheduleAndToday();
                },
              }),
              el("button", {
                type: "button",
                class: "btn",
                text: "Today",
                onClick: () => {
                  dayDate = todayData?.local_date || scheduleData.branch_today;
                  loadScheduleAndToday();
                },
              }),
              el("button", {
                type: "button",
                class: "btn",
                text: "Next day",
                onClick: () => {
                  dayDate = addDaysIso(dayDate || scheduleData.date, 1);
                  loadScheduleAndToday();
                },
              }),
              el("span", {
                class: "badge badge-soft mono",
                text: scheduleData?.date || dayDate || "",
              }),
              staffSelect,
            ];

      toolbar.append(
        ...[
          el("div", { class: "toolbar-group" }, navGroup),
          canEdit
            ? el("button", {
                type: "button",
                class: "btn btn-primary",
                text: "Book appointment",
                onClick: () =>
                  openBookingDrawer(ctx, {
                    staffId: selectedStaffId,
                    date: mode === "day" ? dayDate || scheduleData?.date : undefined,
                    onBooked: loadScheduleAndToday,
                  }),
              })
            : el("span", { class: "muted-text", text: NO_BOOK_PERMISSION_NOTE }),
        ]
      );
    }

    function computeTimeBounds(centreConfigs, workingBlocks, appts) {
      let minStart = 9 * 60;
      let maxEnd = 18 * 60;
      let anyBound = false;
      const expand = (sM, eM) => {
        if (!anyBound) {
          minStart = sM;
          maxEnd = eM;
          anyBound = true;
        } else {
          minStart = Math.min(minStart, sM);
          maxEnd = Math.max(maxEnd, eM);
        }
      };
      for (const cfg of centreConfigs) {
        if (cfg && cfg.open && cfg.close) {
          expand(hhmmToMinutes(cfg.open), hhmmToMinutes(cfg.close));
        }
      }
      for (const wh of workingBlocks || []) {
        expand(hhmmToMinutes(wh.start_time), hhmmToMinutes(wh.end_time));
      }
      for (const a of appts || []) {
        expand(hhmmToMinutes(a.local_start_time), hhmmToMinutes(a.local_end_time));
      }
      minStart = Math.floor(minStart / 60) * 60;
      maxEnd = Math.ceil(maxEnd / 60) * 60;
      if (maxEnd <= minStart) maxEnd = minStart + 8 * 60;
      return { minStart, maxEnd };
    }

    function buildTimeAxis(minStart, maxEnd, gridMin, totalPx) {
      const axis = el("div", { class: "cal-timeline-axis" });
      axis.style.height = `${totalPx}px`;
      const step = gridMin >= 30 ? gridMin : 30;
      for (let m = minStart; m < maxEnd; m += step) {
        const tick = el("div", { class: "cal-timeline-tick", text: minutesToHhmm(m) });
        tick.style.top = `${(m - minStart) * PX_PER_MIN}px`;
        axis.appendChild(tick);
      }
      return axis;
    }

    function makeAppointmentBlockEl(laidOutItem, minStart, colorMap, showStaffName) {
      const { appt: a, sMin, eMin, lane, laneCount } = laidOutItem;
      const docIdx = colorMap.get(a.staff_id) ?? 0;
      let statusCls = `cal-doc-${docIdx}`;
      if (a.status === "arrived") statusCls = "cal-appt-arrived";
      else if (a.status === "no_show" || a.status === "cancelled") statusCls = "cal-appt-muted";

      const btn = el("button", {
        type: "button",
        class: `cal-appt-block cal-appt-abs ${statusCls}`,
        onClick: () => openAppointmentDrawer(a),
      }, [
        el("div", { text: a.is_busy ? "Busy" : a.patient_name }),
        el("div", {
          class: "cal-appt-meta",
          text: `${a.local_start_time}-${a.local_end_time} | ${showStaffName ? a.staff_name + " | " : ""}${formatAppointmentStatusLabel(a.status, { lowercase: true })}`,
        }),
        a.kind !== "assessment"
          ? el("div", { class: "cal-appt-meta", text: formatAppointmentKindLabel(a.kind, { prose: true }) })
          : null,
      ]);
      btn.style.top = `${(sMin - minStart) * PX_PER_MIN}px`;
      btn.style.height = `${Math.max((eMin - sMin) * PX_PER_MIN - 2, 24)}px`;
      btn.style.left = `calc(${(lane / laneCount) * 100}% + 2px)`;
      btn.style.width = `calc(${100 / laneCount}% - 4px)`;
      return btn;
    }

    function renderWeekGrid() {
      clear(gridCard);
      if (!scheduleData) return;
      const weekData = scheduleData;
      const colorMap = buildStaffColorMap(allDocs.length ? allDocs : weekData.staff);
      gridCard.appendChild(renderCalendarLegend(allDocs.length ? allDocs : weekData.staff, colorMap));

      const { minStart, maxEnd } = computeTimeBounds(
        WEEKDAYS.map((wd) => weekData.centre_hours?.[wd]),
        weekData.working_hours_blocks,
        weekData.appointments
      );
      const totalPx = (maxEnd - minStart) * PX_PER_MIN;
      const gridMin = weekData.grid_minutes || 15;
      const holidayByDate = new Map((weekData.holidays || []).map((h) => [h.holiday_date, h]));
      const dayDates = Array.from({ length: 7 }, (_, i) => addDaysIso(weekData.week_start, i));
      const singleStaff = selectedStaffId !== null ? Number(selectedStaffId) : null;
      const weekStaffDocs = weekData.staff || [];
      const staffNameById = new Map([...allDocs, ...weekStaffDocs].map((s) => [Number(s.id), s.full_name]));
      const showDocOnBreak = singleStaff === null && weekStaffDocs.length > 1;

      const wrap = el("div", { class: "cal-timeline-wrap" });
      const head = el("div", { class: "cal-timeline-head" }, [
        el("div", { class: "cal-timeline-hcell", text: "Time" }),
        ...dayDates.map((d, idx) => {
          const hol = holidayByDate.get(d);
          const isToday = d === weekData.branch_today;
          return el("div", {
            class: `cal-timeline-hcell ${isToday ? "cal-today" : ""} ${hol ? "cal-holiday" : ""}`,
          }, [
            el("div", { text: `${DAY_LABELS[idx]} ${d.slice(5)}` }),
            hol ? el("div", { class: "cal-appt-meta", text: `Holiday: ${hol.name}` }) : null,
          ]);
        }),
      ]);
      head.style.gridTemplateColumns = "64px repeat(7, minmax(110px, 1fr))";

      const bodyRow = el("div", { class: "cal-timeline-body" }, [
        buildTimeAxis(minStart, maxEnd, gridMin, totalPx),
      ]);
      bodyRow.style.gridTemplateColumns = "64px repeat(7, minmax(110px, 1fr))";

      dayDates.forEach((d, wd) => {
        const col = el("div", { class: "cal-timeline-col" });
        col.style.height = `${totalPx}px`;
        const hol = holidayByDate.get(d);
        const leave =
          singleStaff !== null
            ? (weekData.leave_blocks || []).find(
                (lv) => lv.staff_id === singleStaff && lv.from_date <= d && lv.to_date >= d
              )
            : null;
        const cfg = weekData.centre_hours?.[WEEKDAYS[wd]];
        const cOpen = cfg?.open ? hhmmToMinutes(cfg.open) : null;
        const cClose = cfg?.close ? hhmmToMinutes(cfg.close) : null;
        const staffWinBlocks = (weekData.working_hours_blocks || []).filter(
          (wh) => wh.weekday === wd && (singleStaff === null || wh.staff_id === singleStaff)
        );
        const dayAppts = (weekData.appointments || []).filter((a) => a.local_date === d);

        if (hol) {
          col.classList.add("cal-holiday");
          col.appendChild(el("div", { class: "cal-band-label", text: `Holiday: ${hol.name}` }));
        } else if (leave) {
          col.classList.add("cal-leave");
          col.appendChild(el("div", { class: "cal-band-label", text: `On leave (${leave.leave_type_value})` }));
        } else if (cOpen !== null && cClose !== null) {
          for (const wh of staffWinBlocks) {
            const ws = Math.max(hhmmToMinutes(wh.start_time), cOpen);
            const we = Math.min(hhmmToMinutes(wh.end_time), cClose);
            if (we > ws) {
              const band = el("div", { class: "cal-band-working" });
              band.style.top = `${(ws - minStart) * PX_PER_MIN}px`;
              band.style.height = `${(we - ws) * PX_PER_MIN}px`;
              col.appendChild(band);
            }
            if (wh.break_start && wh.break_end) {
              const bs = Math.max(hhmmToMinutes(wh.break_start), cOpen);
              const be = Math.min(hhmmToMinutes(wh.break_end), cClose);
              if (be > bs) {
                const brBand = el("div", {
                  class: "cal-band-break cal-break",
                  text: formatBreakBandText(wh.staff_id, showDocOnBreak, staffNameById),
                });
                brBand.style.top = `${(bs - minStart) * PX_PER_MIN}px`;
                brBand.style.height = `${(be - bs) * PX_PER_MIN}px`;
                col.appendChild(brBand);
              }
            }
          }

          if (canEdit && singleStaff !== null) {
            for (let m = cOpen; m < cClose; m += gridMin) {
              const tLabel = minutesToHhmm(m);
              if (!(d > weekData.branch_today || (d === weekData.branch_today && tLabel > weekData.branch_time))) {
                continue;
              }
              const insideShift = staffWinBlocks.some((wh) => {
                const ws = Math.max(hhmmToMinutes(wh.start_time), cOpen);
                const we = Math.min(hhmmToMinutes(wh.end_time), cClose);
                const inBreak =
                  wh.break_start &&
                  wh.break_end &&
                  m >= hhmmToMinutes(wh.break_start) &&
                  m < hhmmToMinutes(wh.break_end);
                return m >= ws && m + gridMin <= we && !inBreak;
              });
              if (!insideShift) continue;
              const overlapsActive = dayAppts.some(
                (a) =>
                  a.status !== "cancelled" &&
                  a.status !== "no_show" &&
                  hhmmToMinutes(a.local_start_time) < m + gridMin &&
                  hhmmToMinutes(a.local_end_time) > m
              );
              if (overlapsActive) continue;
              const slotBtn = el("button", {
                type: "button",
                class: "cal-slot-overlay",
                text: "+",
                "aria-label": `Book ${d} at ${tLabel}`,
                onClick: () =>
                  openBookingDrawer(ctx, {
                    staffId: singleStaff,
                    date: d,
                    startTime: tLabel,
                    onBooked: loadScheduleAndToday,
                  }),
              });
              slotBtn.style.top = `${(m - minStart) * PX_PER_MIN}px`;
              slotBtn.style.height = `${Math.max(gridMin * PX_PER_MIN - 2, 18)}px`;
              col.appendChild(slotBtn);
            }
          }
        }

        for (const item of layoutOverlappingEvents(dayAppts)) {
          col.appendChild(makeAppointmentBlockEl(item, minStart, colorMap, singleStaff === null));
        }
        bodyRow.appendChild(col);
      });

      wrap.append(head, bodyRow);
      gridCard.appendChild(wrap);
    }

    function renderDayGrid() {
      clear(gridCard);
      if (!scheduleData) return;
      const dData = scheduleData;
      const docs = dData.staff || [];
      if (docs.length === 0) {
        renderEmpty(gridCard, "No doctors have shifts configured on this date.");
        return;
      }

      const colorMap = buildStaffColorMap(allDocs.length ? allDocs : docs);
      gridCard.appendChild(renderCalendarLegend(docs, colorMap));
      const dayStaffNameById = new Map(docs.map((s) => [Number(s.id), s.full_name]));
      const showDocOnBreak = selectedStaffId === null && docs.length > 1;

      const { minStart, maxEnd } = computeTimeBounds(
        [dData.centre_hours],
        dData.working_hours_blocks,
        dData.appointments
      );
      const totalPx = (maxEnd - minStart) * PX_PER_MIN;
      const gridMin = dData.grid_minutes || 15;
      const cOpen = dData.centre_hours?.open ? hhmmToMinutes(dData.centre_hours.open) : null;
      const cClose = dData.centre_hours?.close ? hhmmToMinutes(dData.centre_hours.close) : null;

      const wrap = el("div", { class: "cal-timeline-wrap" });
      const head = el("div", { class: "cal-timeline-head" }, [
        el("div", { class: "cal-timeline-hcell", text: "Time" }),
        ...docs.map((doc) =>
          el("div", { class: `cal-timeline-hcell ${dData.is_holiday ? "cal-holiday" : ""}` }, [
            el("div", { text: doc.full_name }),
            dData.is_holiday ? el("div", { class: "cal-appt-meta", text: `Holiday: ${dData.holiday_name}` }) : null,
          ])
        ),
      ]);
      head.style.gridTemplateColumns = `64px repeat(${docs.length}, minmax(160px, 1fr))`;

      const bodyRow = el("div", { class: "cal-timeline-body" }, [
        buildTimeAxis(minStart, maxEnd, gridMin, totalPx),
      ]);
      bodyRow.style.gridTemplateColumns = `64px repeat(${docs.length}, minmax(160px, 1fr))`;

      for (const doc of docs) {
        const col = el("div", { class: "cal-timeline-col" });
        col.style.height = `${totalPx}px`;
        const leave = (dData.leave_blocks || []).find((lv) => lv.staff_id === doc.id);
        const docShifts = (dData.working_hours_blocks || []).filter((wh) => wh.staff_id === doc.id);
        const docAppts = (dData.appointments || []).filter((a) => a.staff_id === doc.id);

        if (dData.is_holiday) {
          col.classList.add("cal-holiday");
          col.appendChild(el("div", { class: "cal-band-label", text: `Holiday: ${dData.holiday_name}` }));
        } else if (leave) {
          col.classList.add("cal-leave");
          col.appendChild(el("div", { class: "cal-band-label", text: `On leave (${leave.leave_type_value})` }));
        } else if (cOpen !== null && cClose !== null) {
          for (const wh of docShifts) {
            const ws = Math.max(hhmmToMinutes(wh.start_time), cOpen);
            const we = Math.min(hhmmToMinutes(wh.end_time), cClose);
            if (we > ws) {
              const band = el("div", { class: "cal-band-working" });
              band.style.top = `${(ws - minStart) * PX_PER_MIN}px`;
              band.style.height = `${(we - ws) * PX_PER_MIN}px`;
              col.appendChild(band);
            }
            if (wh.break_start && wh.break_end) {
              const bs = Math.max(hhmmToMinutes(wh.break_start), cOpen);
              const be = Math.min(hhmmToMinutes(wh.break_end), cClose);
              if (be > bs) {
                const brBand = el("div", {
                  class: "cal-band-break cal-break",
                  text: formatBreakBandText(doc.id, showDocOnBreak, dayStaffNameById),
                });
                brBand.style.top = `${(bs - minStart) * PX_PER_MIN}px`;
                brBand.style.height = `${(be - bs) * PX_PER_MIN}px`;
                col.appendChild(brBand);
              }
            }
          }

          if (canEdit) {
            for (let m = cOpen; m < cClose; m += gridMin) {
              const tLabel = minutesToHhmm(m);
              if (!(dData.date > dData.branch_today || (dData.date === dData.branch_today && tLabel > dData.branch_time))) {
                continue;
              }
              const insideShift = docShifts.some((wh) => {
                const ws = Math.max(hhmmToMinutes(wh.start_time), cOpen);
                const we = Math.min(hhmmToMinutes(wh.end_time), cClose);
                const inBreak =
                  wh.break_start &&
                  wh.break_end &&
                  m >= hhmmToMinutes(wh.break_start) &&
                  m < hhmmToMinutes(wh.break_end);
                return m >= ws && m + gridMin <= we && !inBreak;
              });
              if (!insideShift) continue;
              const overlapsActive = docAppts.some(
                (a) =>
                  a.status !== "cancelled" &&
                  a.status !== "no_show" &&
                  hhmmToMinutes(a.local_start_time) < m + gridMin &&
                  hhmmToMinutes(a.local_end_time) > m
              );
              if (overlapsActive) continue;
              const slotBtn = el("button", {
                type: "button",
                class: "cal-slot-overlay",
                text: "+",
                "aria-label": `Book ${doc.full_name} on ${dData.date} at ${tLabel}`,
                onClick: () =>
                  openBookingDrawer(ctx, {
                    staffId: doc.id,
                    date: dData.date,
                    startTime: tLabel,
                    onBooked: loadScheduleAndToday,
                  }),
              });
              slotBtn.style.top = `${(m - minStart) * PX_PER_MIN}px`;
              slotBtn.style.height = `${Math.max(gridMin * PX_PER_MIN - 2, 18)}px`;
              col.appendChild(slotBtn);
            }
          }
        }

        for (const item of layoutOverlappingEvents(docAppts)) {
          col.appendChild(makeAppointmentBlockEl(item, minStart, colorMap, false));
        }
        bodyRow.appendChild(col);
      }

      wrap.append(head, bodyRow);
      gridCard.appendChild(wrap);
    }

    function renderTodayPanel() {
      clear(todayCard);
      const todayError = el("div", { class: "error-box hidden" });
      todayCard.append(
        el("div", { class: "toolbar" }, [
          el("h2", { class: "section-heading", text: "Today" }),
          el("span", { class: "muted-text mono", text: todayData ? `${todayData.local_date} ${todayData.local_time}` : "" }),
        ]),
        todayError
      );
      if (!todayData) return;

      const groups = [
        { title: formatAppointmentStatusLabel("booked"), rows: todayData.booked || [] },
        { title: formatAppointmentStatusLabel("arrived"), rows: todayData.arrived || [] },
        { title: formatAppointmentStatusLabel("no_show"), rows: todayData.no_show || [] },
        { title: formatAppointmentStatusLabel("cancelled"), rows: todayData.cancelled || [] },
      ];
      const totalToday = groups.reduce((acc, g) => acc + g.rows.length, 0);
      if (totalToday === 0) {
        todayCard.appendChild(el("div", { class: "muted-text", text: "No appointments scheduled today." }));
        return;
      }
      if (!canEdit && (todayData.booked || []).length > 0) {
        todayCard.appendChild(el("div", { class: "muted-text", text: NO_BOOK_PERMISSION_NOTE }));
      }

      for (const grp of groups) {
        if (grp.rows.length === 0) continue;
        todayCard.appendChild(el("div", { class: "form-help", text: `${grp.title} (${grp.rows.length})` }));
        for (const row of grp.rows) {
          todayCard.appendChild(
            el("div", { class: "cal-queue-item" }, [
              el("div", { class: "toolbar" }, [
                el("strong", { text: `${row.local_start_time} ${row.patient_name}` }),
                el("button", {
                  type: "button",
                  class: "btn-link",
                  text: "Open",
                  onClick: () => openAppointmentDrawer(row),
                }),
              ]),
              el("div", { class: "cal-appt-meta", text: `${formatAppointmentKindLabel(row.kind, { prose: true })} | ${row.staff_name}` }),
              row.not_arrived_yet
                ? el("div", { class: "stack-gap" }, [
                    el("span", { class: "badge badge-notice", text: "Not arrived yet" }),
                    canEdit
                      ? el("div", { class: "inline-gap" }, [
                          el("button", {
                            type: "button",
                            class: "btn btn-sm",
                            text: "Check in",
                            onClick: () => runCheckIn(row, todayError),
                          }),
                          el("button", {
                            type: "button",
                            class: "btn btn-sm",
                            text: formatAppointmentStatusLabel("no_show"),
                            onClick: () => runMarkNoShow(row, todayError),
                          }),
                        ])
                      : null,
                  ])
                : null,
            ])
          );
        }
      }
    }

    async function loadScheduleAndToday() {
      renderLoading(gridCard, "Loading schedule...");
      try {
        if (allDocs.length === 0) {
          allDocs = await apiRequest("/api/calendar/bookable-staff?kind=assessment");
        }
        const params = new URLSearchParams();
        if (mode === "week" && weekStart) params.set("start", weekStart);
        if (mode === "day" && dayDate) params.set("date", dayDate);
        if (selectedStaffId !== null) params.set("staff_id", String(selectedStaffId));

        const tParams = new URLSearchParams();
        if (selectedStaffId !== null) tParams.set("staff_id", String(selectedStaffId));

        const endpoint = mode === "week" ? "/api/calendar/week" : "/api/calendar/day";
        const [sRes, tRes] = await Promise.all([
          apiRequest(`${endpoint}${params.toString() ? "?" + params.toString() : ""}`),
          apiRequest(`/api/calendar/today${tParams.toString() ? "?" + tParams.toString() : ""}`),
        ]);
        scheduleData = sRes;
        todayData = tRes;
        if (mode === "week") weekStart = sRes.week_start;
        else dayDate = sRes.date;

        if (!staffInitialized) {
          staffInitialized = true;
          const isSeeAll = ctx.me.roles?.some((r) => r.name === "Admin") || ctx.me.permissions?.["patients.see_all"] === "yes";
          const ownEntry = allDocs.find((s) => s.id === ctx.me.staff_id);
          if (!isSeeAll && ownEntry) {
            selectedStaffId = ownEntry.id;
            await loadScheduleAndToday();
            return;
          }
        }

        renderToolbar();
        if (mode === "week") renderWeekGrid();
        else renderDayGrid();
        renderTodayPanel();
      } catch (err) {
        renderError(gridCard, formatApiErrorMessage(err, "Failed to load calendar."), loadScheduleAndToday);
      }
    }

    loadScheduleAndToday();
  }

  function renderFollowupsTab(host) {
    let statusFilter = "";
    let overdueOnly = false;
    let q = "";
    let page = 1;

    clear(host);
    const fuError = el("div", { class: "error-box hidden" });
    const searchInput = createInput({
      type: "search",
      fieldName: "q",
      rule: "search_query",
      placeholder: "Search patient name or code",
      onKeydown: (ev) => {
        if (ev.key === "Enter") {
          if (!validateControl(searchInput)) return;
          q = searchInput.value.trim();
          page = 1;
          loadFollowups();
        }
      },
    });
    const statusSel = el("select", {
      class: "form-control",
      onChange: () => {
        statusFilter = statusSel.value;
        page = 1;
        loadFollowups();
      },
    }, [
      el("option", { value: "", text: "All statuses" }),
      el("option", { value: "due", text: "Due" }),
      el("option", { value: "rescheduled", text: "Rescheduled" }),
      el("option", { value: "unreachable", text: "Unreachable" }),
      el("option", { value: "done", text: "Done" }),
      el("option", { value: "cancelled", text: "Cancelled" }),
    ]);
    const fromIn = createInput({ type: "date", fieldName: "date_from", rule: "due_date", onChange: () => { page = 1; loadFollowups(); } });
    const toIn = createInput({ type: "date", fieldName: "date_to", rule: "due_date", onChange: () => { page = 1; loadFollowups(); } });
    const overdueChip = el("button", {
      type: "button",
      class: "chip-btn",
      text: "Overdue only",
      onClick: () => {
        overdueOnly = !overdueOnly;
        overdueChip.classList.toggle("active", overdueOnly);
        page = 1;
        loadFollowups();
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
            page = 1;
            loadFollowups();
          },
        }),
        statusSel,
        overdueChip,
        el("div", { class: "form-field" }, [fromIn]),
        el("div", { class: "form-field" }, [toIn]),
      ]),
    ]);
    const listArea = el("div");
    host.append(toolbar, fuError, listArea);

    function openReminderModal(row) {
      const errorBox = el("div", { class: "error-box hidden" });
      const fNote = el("div");
      clear(fNote);
      const remInput = createInput({
        id: "fu-rem-note",
        fieldName: "note",
        type: "textarea",
        rule: "reason_500",
        required: true,
      });
      fNote.className = "form-field";
      fNote.append(
        el("label", { htmlFor: "fu-rem-note", text: "Call summary note (recorded manually, no message is sent)" }),
        remInput
      );
      const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Save reminder" });
      const form = el("form", {
        noValidate: true,
        onSubmit: async (ev) => {
          ev.preventDefault();
          if (!validateForm(form, errorBox)) return;
          submitBtn.disabled = true;
          try {
            await apiRequest(`/api/followups/${row.id}/reminders`, {
              method: "POST",
              body: { note: remInput.value.trim() },
            });
            modal.close();
            showToast("Reminder recorded.");
            await loadFollowups();
          } catch (err) {
            applyFormApiErrors(form, err, errorBox);
          } finally {
            submitBtn.disabled = false;
          }
        },
      }, [errorBox, fNote, submitBtn]);
      const modal = openModal({ title: `Record reminder: ${row.patient_name}`, body: form });
    }

    function openMoveDueDateModal(row) {
      const errorBox = el("div", { class: "error-box hidden" });
      const dateIn = createInput({
        id: "fu-move-date",
        fieldName: "due_on",
        type: "date",
        rule: "due_date",
        value: row.due_on,
        required: true,
      });
      const reasonIn = createInput({
        id: "fu-move-reason",
        fieldName: "reason",
        type: "textarea",
        rule: "reason_500",
        required: true,
      });
      const fDate = el("div", { class: "form-field" }, [
        el("label", { htmlFor: "fu-move-date", text: "New due date" }),
        dateIn,
      ]);
      const fReason = el("div", { class: "form-field" }, [
        el("label", { htmlFor: "fu-move-reason", text: "Reason" }),
        reasonIn,
      ]);
      const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Save due date" });
      const form = el("form", {
        noValidate: true,
        onSubmit: async (ev) => {
          ev.preventDefault();
          if (!validateForm(form, errorBox)) return;
          submitBtn.disabled = true;
          try {
            await apiRequest(`/api/followups/${row.id}/move-due-date`, {
              method: "POST",
              body: {
                due_on: dateIn.value,
                reason: reasonIn.value.trim(),
              },
            });
            modal.close();
            showToast("Due date updated.");
            await loadFollowups();
          } catch (err) {
            applyFormApiErrors(form, err, errorBox);
          } finally {
            submitBtn.disabled = false;
          }
        },
      }, [errorBox, fDate, fReason, submitBtn]);
      const modal = openModal({ title: `Move due date: ${row.patient_name}`, body: form });
    }

    async function loadFollowups() {
      fuError.classList.add("hidden");
      renderLoading(listArea, "Loading follow-ups due...");
      try {
        const params = new URLSearchParams({ page: String(page), page_size: "25" });
        if (statusFilter) params.set("status", statusFilter);
        if (overdueOnly) params.set("overdue", "true");
        if (fromIn.value) params.set("date_from", fromIn.value);
        if (toIn.value) params.set("date_to", toIn.value);
        if (q) params.set("q", q);

        const data = await apiRequest(`/api/followups?${params.toString()}`);
        clear(listArea);
        if (!data.items || data.items.length === 0) {
          renderEmpty(
            listArea,
            "No follow-ups match the filters. Follow-ups appear automatically after a patient is discharged."
          );
          return;
        }

        const tbody = el("tbody");
        for (const r of data.items) {
          const canBookRow = canEdit && !r.appointment_id && (r.status === "due" || r.status === "rescheduled");
          const more = canEdit
            ? createMoreMenu([
                { label: "Record reminder", onClick: () => openReminderModal(r) },
                r.status !== "done" && r.status !== "cancelled"
                  ? { label: "Move due date", onClick: () => openMoveDueDateModal(r) }
                  : null,
                r.status === "due" || r.status === "rescheduled"
                  ? {
                      label: "Mark unreachable",
                      danger: true,
                      onClick: async () => {
                        const res = await confirmDialog({
                          title: "Mark follow-up unreachable",
                          message: `Record why ${r.patient_name} could not be reached for ${r.check_label}.`,
                          confirmLabel: "Mark unreachable",
                          danger: true,
                          requireReason: true,
                          reasonRule: "reason_500",
                        });
                        if (!res.confirmed) return;
                        fuError.classList.add("hidden");
                        try {
                          await apiRequest(`/api/followups/${r.id}/unreachable`, {
                            method: "POST",
                            body: { reason: res.reason },
                          });
                          showToast("Marked unreachable.");
                          await loadFollowups();
                        } catch (err) {
                          const msg = formatApiErrorMessage(err, "Update failed.");
                          fuError.textContent = msg;
                          fuError.classList.remove("hidden");
                          showToast(msg, "error");
                        }
                      },
                    }
                  : null,
              ])
            : null;

          tbody.appendChild(
            el("tr", { class: r.overdue ? "row-overdue" : "" }, [
              el("td", {}, [
                el("button", {
                  type: "button",
                  class: "btn-link",
                  text: `${r.patient_name} (${r.patient_code})`,
                  onClick: () => ctx.navigate({ view: "patient-record", patientId: r.patient_id }),
                }),
                el("div", { class: "form-help", text: r.patient_masked_phone }),
              ]),
              el("td", { text: `${r.check_label} (${r.episode_code})` }),
              el("td", {}, [
                el("span", { text: r.due_on }),
                r.overdue ? el("span", { class: "badge badge-notice", text: "Overdue" }) : null,
              ]),
              el("td", { text: r.status }),
              el("td", { text: String(r.reminder_count) }),
              el("td", { text: r.last_reminder_at ? String(r.last_reminder_at).slice(0, 10) : "-" }),
              el("td", {}, [
                el("div", { class: "inline-gap" }, [
                  canBookRow
                    ? el("button", {
                        type: "button",
                        class: "btn btn-sm",
                        text: "Book",
                        onClick: () =>
                          openBookingDrawer(ctx, {
                            patient: {
                              id: r.patient_id,
                              code: r.patient_code,
                              full_name: r.patient_name,
                              masked_phone: r.patient_masked_phone,
                            },
                            kind: "follow_up",
                            followup: r,
                            onBooked: loadFollowups,
                          }),
                      })
                    : null,
                  more,
                ]),
              ]),
            ])
          );
        }

        if (!canEdit) {
          listArea.appendChild(el("div", { class: "muted-text", text: NO_BOOK_PERMISSION_NOTE }));
        }
        listArea.appendChild(
          el("div", { class: "table-wrap" }, [
            el("table", { class: "data-table" }, [
              el("thead", {}, [
                el("tr", {}, [
                  el("th", { text: "Patient" }),
                  el("th", { text: "Check" }),
                  el("th", { text: "Due date" }),
                  el("th", { text: "Status" }),
                  el("th", { text: "Reminders" }),
                  el("th", { text: "Last reminder" }),
                  el("th", { text: "Actions" }),
                ]),
              ]),
              tbody,
            ]),
          ])
        );

        const totalPages = Math.max(1, Math.ceil((data.total || 0) / (data.page_size || 25)));
        if (data.total > data.page_size) {
          listArea.appendChild(
            el("div", { class: "toolbar" }, [
              el("span", {
                class: "muted-text",
                text: `Page ${data.page} of ${totalPages} (${data.total} total)`,
              }),
              el("div", { class: "inline-gap" }, [
                el("button", {
                  type: "button",
                  class: "btn btn-sm",
                  text: "Previous",
                  disabled: page <= 1,
                  onClick: () => {
                    page -= 1;
                    loadFollowups();
                  },
                }),
                el("button", {
                  type: "button",
                  class: "btn btn-sm",
                  text: "Next",
                  disabled: page >= totalPages,
                  onClick: () => {
                    page += 1;
                    loadFollowups();
                  },
                }),
              ]),
            ])
          );
        }
      } catch (err) {
        renderError(listArea, formatApiErrorMessage(err, "Failed to load follow-ups."), loadFollowups);
      }
    }

    loadFollowups();
  }

  renderTabs();
  renderBody();
  if (ctx.pendingBookingPatient && canEdit) {
    const pt = ctx.pendingBookingPatient;
    ctx.pendingBookingPatient = null;
    openBookingDrawer(ctx, {
      patient: pt,
      kind: "assessment",
      onBooked: renderBody,
    });
  }
}
