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
  renderEmpty,
  renderError,
  renderLoading,
  showToast,
} from "../ui.js";
import { applyFormApiErrors, validateControl, validateForm } from "../validate.js";
import { openBookingDrawer } from "./calendar_booking.js";

const DAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];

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

export function renderCalendarScreen(container, ctx) {
  const perms = ctx.me.permissions || {};
  const canEdit = (perms["calendar.book"] || "none") === "edit";
  let activeTab = ctx.calendarTab === "Follow-ups due" ? "Follow-ups due" : "Week";

  clear(container);
  const header = el("div", { class: "page-header" }, [
    el("h1", { class: "page-title", text: "Calendar" }),
  ]);
  const tabBar = el("div", { class: "tab-bar", role: "tablist" });
  const tabHost = el("div");
  container.append(header, tabBar, tabHost);

  function renderTabs() {
    clear(tabBar);
    for (const tabName of ["Week", "Follow-ups due"]) {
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
      renderWeekTab(tabHost);
    } else {
      renderFollowupsTab(tabHost);
    }
  }

  function renderWeekTab(host) {
    let weekStart = null;
    let selectedStaffId = null;
    let staffInitialized = false;
    let weekData = null;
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
            await loadWeekAndToday();
          } catch (err) {
            errorBox.textContent = err.message || "Check-in failed.";
            errorBox.classList.remove("hidden");
          } finally {
            submitBtn.disabled = false;
          }
        },
      }, [errorBox, radioGroup, submitBtn]);

      const modal = openModal({ title: "Select episode for check in", body: form });
    }

    async function runCheckIn(appt) {
      try {
        const res = await apiRequest(`/api/appointments/${appt.id}/check-in`, {
          method: "POST",
          body: {},
        });
        closeDrawer();
        showToast(res.message || "Patient checked in and waiting for vitals.");
        await loadWeekAndToday();
      } catch (err) {
        if (err.code === "EPISODE_CHOICE_REQUIRED" && err.details) {
          openEpisodeChoiceModal(appt, err.details);
          return;
        }
        showToast(err.message || "Check-in failed.", "error");
      }
    }

    function openRescheduleModal(appt) {
      const errorBox = el("div", { class: "error-box hidden" });
      const noticeBox = el("div", { class: "notice-box hidden" });
      let newStaffId = appt.staff_id;
      let newTime = "";
      let slots = [];

      const fStaff = createFormField({
        id: "rs-staff",
        fieldName: "staff_id",
        label: "Clinician",
        type: "select",
        required: true,
        options: (weekData?.staff || []).map((s) => ({ value: String(s.id), label: s.full_name })),
        value: String(appt.staff_id),
      });
      const staffSel = fStaff.querySelector("#rs-staff");
      const fDate = createFormField({
        id: "rs-date",
        fieldName: "date",
        label: "New date",
        type: "date",
        rule: "booking_date",
        value: appt.local_date,
        required: true,
      });
      const dateIn = fDate.querySelector("#rs-date");
      const slotGrid = el("div", { class: "cal-slot-grid" });
      const fReason = createFormField({
        id: "rs-reason",
        fieldName: "reason",
        label: "Reason for reschedule",
        type: "textarea",
        rule: "reason_500",
        required: true,
      });
      const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Save reschedule" });

      async function loadRescheduleSlots() {
        clear(slotGrid);
        if (!newStaffId || !dateIn.value) return;
        slotGrid.appendChild(el("div", { class: "muted-text", text: "Loading free slots..." }));
        try {
          const res = await apiRequest(
            `/api/calendar/availability?staff_id=${newStaffId}&kind=${encodeURIComponent(appt.kind)}&date=${encodeURIComponent(dateIn.value)}`
          );
          slots = res.days?.[0]?.slots || [];
          clear(slotGrid);
          if (slots.length === 0) {
            slotGrid.appendChild(el("div", { class: "muted-text", text: "No free slots on this date." }));
            newTime = "";
            return;
          }
          for (const sl of slots) {
            const pill = el("button", {
              type: "button",
              class: `cal-slot-pill ${sl.start_time === newTime ? "selected" : ""}`,
              text: sl.start_time,
              onClick: () => {
                newTime = sl.start_time;
                for (const b of slotGrid.querySelectorAll(".cal-slot-pill")) {
                  b.classList.toggle("selected", b.textContent === newTime);
                }
              },
            });
            slotGrid.appendChild(pill);
          }
        } catch (err) {
          clear(slotGrid);
          slotGrid.appendChild(el("div", { class: "muted-text", text: err.message || "Could not load slots." }));
        }
      }

      staffSel.addEventListener("change", () => {
        newStaffId = Number(staffSel.value);
        newTime = "";
        loadRescheduleSlots();
      });
      dateIn.addEventListener("change", () => {
        newTime = "";
        loadRescheduleSlots();
      });

      const form = el("form", {
        class: "stack-gap",
        noValidate: true,
        onSubmit: async (ev) => {
          ev.preventDefault();
          noticeBox.classList.add("hidden");
          if (!validateForm(form, errorBox)) return;
          if (!newTime) {
            noticeBox.textContent = "Select a free time slot.";
            noticeBox.classList.remove("hidden");
            return;
          }
          submitBtn.disabled = true;
          try {
            await apiRequest(`/api/appointments/${appt.id}/reschedule`, {
              method: "POST",
              body: {
                staff_id: Number(staffSel.value),
                date: dateIn.value,
                start_time: newTime,
                reason: fReason.querySelector("#rs-reason").value.trim(),
              },
            });
            modal.close();
            closeDrawer();
            showToast(`Rescheduled ${appt.code}.`);
            await loadWeekAndToday();
          } catch (err) {
            if (err.code === "SLOT_TAKEN") {
              noticeBox.textContent = "That slot was just taken. Refreshing free times.";
              noticeBox.classList.remove("hidden");
              newTime = "";
              await loadRescheduleSlots();
              return;
            }
            applyFormApiErrors(form, err, errorBox);
          } finally {
            submitBtn.disabled = false;
          }
        },
      }, [
        errorBox,
        noticeBox,
        el("div", { class: "form-grid" }, [fStaff, fDate]),
        el("div", { class: "form-field" }, [el("label", { text: "New start time" }), slotGrid]),
        fReason,
        submitBtn,
      ]);

      const modal = openModal({ title: `Reschedule ${appt.code}`, body: form });
      loadRescheduleSlots();
    }

    async function openAppointmentDrawer(apptOrId) {
      const id = typeof apptOrId === "number" ? apptOrId : apptOrId.id;
      const body = el("div", { class: "stack-gap" });
      const headerMore = el("span");
      openDrawer({ title: "Appointment details", headerExtra: headerMore, body });
      renderLoading(body, "Loading appointment...");

      try {
        const appt = await apiRequest(`/api/appointments/${id}`);
        clear(body);
        clear(headerMore);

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

        const isToday = weekData?.branch_today === appt.local_date || todayData?.local_date === appt.local_date;
        const canCheckIn = canEdit && isToday && (appt.status === "booked" || appt.status === "no_show");

        const moreItems = [];
        if (canEdit && appt.status === "booked") {
          moreItems.push({ label: "Reschedule", onClick: () => openRescheduleModal(appt) });
          moreItems.push({
            label: "Cancel",
            danger: true,
            onClick: async () => {
              const res = await confirmDialog({
                title: `Cancel ${appt.code}`,
                message: `Cancel ${appt.kind.replace("_", " ")} appointment for ${appt.patient_name}?`,
                confirmLabel: "Cancel appointment",
                danger: true,
                requireReason: true,
                reasonRule: "reason_500",
              });
              if (!res.confirmed) return;
              try {
                await apiRequest(`/api/appointments/${appt.id}/cancel`, {
                  method: "POST",
                  body: { reason: res.reason },
                });
                closeDrawer();
                showToast(`Cancelled ${appt.code}.`);
                await loadWeekAndToday();
              } catch (err) {
                showToast(err.message || "Cancel failed.", "error");
              }
            },
          });
          if (appt.not_arrived_yet) {
            moreItems.push({
              label: "Mark no-show",
              onClick: async () => {
                const res = await confirmDialog({
                  title: `Mark no-show (${appt.code})`,
                  message: `Mark ${appt.patient_name} as no-show? (You can still check in later today if they arrive late.)`,
                  confirmLabel: "Mark no-show",
                });
                if (!res.confirmed) return;
                try {
                  await apiRequest(`/api/appointments/${appt.id}/no-show`, {
                    method: "POST",
                    body: {},
                  });
                  closeDrawer();
                  showToast(`${appt.code} marked no-show.`);
                  await loadWeekAndToday();
                } catch (err) {
                  showToast(err.message || "Could not mark no-show.", "error");
                }
              },
            });
          }
        }
        const menu = createMoreMenu(moreItems);
        if (menu) headerMore.appendChild(menu);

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
            el("li", { text: `Kind: ${appt.kind.replace("_", " ")}` }),
            el("li", { text: `Clinician: ${appt.staff_name}` }),
            el("li", { text: `Date: ${appt.local_date}` }),
            el("li", { text: `Time: ${appt.local_start_time} - ${appt.local_end_time}` }),
            el("li", { text: `Status: ${appt.status.replace("_", " ")}` }),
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

        if (canCheckIn) {
          body.appendChild(
            el("button", {
              type: "button",
              class: "btn btn-primary",
              text: "Check in",
              onClick: () => runCheckIn(appt),
            })
          );
        }
      } catch (err) {
        renderError(body, err.message || "Failed to load appointment details.");
      }
    }

    function renderToolbar() {
      clear(toolbar);
      const staffSelect = el(
        "select",
        {
          class: "form-control",
          "aria-label": "Filter clinician",
          onChange: () => {
            selectedStaffId = staffSelect.value ? Number(staffSelect.value) : null;
            loadWeekAndToday();
          },
        },
        [
          el("option", { value: "", text: "All staff", selected: selectedStaffId === null }),
          ...(weekData?.staff || []).map((st) =>
            el("option", {
              value: String(st.id),
              text: st.full_name,
              selected: selectedStaffId === st.id,
            })
          ),
        ]
      );

      toolbar.append(
        ...[
          el("div", { class: "toolbar-group" }, [
            el("button", {
              type: "button",
              class: "btn",
              text: "Previous week",
              onClick: () => {
                weekStart = addDaysIso(weekStart || weekData.week_start, -7);
                loadWeekAndToday();
              },
            }),
            el("button", {
              type: "button",
              class: "btn",
              text: "Today",
              onClick: () => {
                weekStart = mondayOfIso(todayData?.local_date || weekData.branch_today);
                loadWeekAndToday();
              },
            }),
            el("button", {
              type: "button",
              class: "btn",
              text: "Next week",
              onClick: () => {
                weekStart = addDaysIso(weekStart || weekData.week_start, 7);
                loadWeekAndToday();
              },
            }),
            staffSelect,
          ]),
          canEdit
            ? el("button", {
                type: "button",
                class: "btn btn-primary",
                text: "Book appointment",
                onClick: () =>
                  openBookingDrawer(ctx, {
                    staffId: selectedStaffId,
                    onBooked: loadWeekAndToday,
                  }),
              })
            : null,
        ].filter(Boolean)
      );
    }

    function renderWeekGrid() {
      clear(gridCard);
      if (!weekData) return;

      let minStart = 9 * 60;
      let maxEnd = 18 * 60;
      let anyOpen = false;
      for (const wd of WEEKDAYS) {
        const cfg = weekData.centre_hours?.[wd];
        if (cfg && cfg.open && cfg.close) {
          const op = hhmmToMinutes(cfg.open);
          const cl = hhmmToMinutes(cfg.close);
          if (!anyOpen) {
            minStart = op;
            maxEnd = cl;
            anyOpen = true;
          } else {
            minStart = Math.min(minStart, op);
            maxEnd = Math.max(maxEnd, cl);
          }
        }
      }

      const gridMin = weekData.grid_minutes || 15;
      const holidayByDate = new Map((weekData.holidays || []).map((h) => [h.holiday_date, h]));
      const dayDates = Array.from({ length: 7 }, (_, i) => addDaysIso(weekData.week_start, i));

      const thead = el("thead", {}, [
        el("tr", {}, [
          el("th", { class: "cal-time-col", text: "Time" }),
          ...dayDates.map((d, idx) => {
            const hol = holidayByDate.get(d);
            const isToday = d === weekData.branch_today;
            return el("th", {
              class: `cal-day-header ${isToday ? "cal-today" : ""} ${hol ? "cal-holiday" : ""}`,
            }, [
              el("div", { text: `${DAY_LABELS[idx]} ${d.slice(5)}` }),
              hol ? el("div", { class: "cal-appt-meta", text: `Holiday: ${hol.name}` }) : null,
            ]);
          }),
        ]),
      ]);

      const tbody = el("tbody");
      const singleStaff = selectedStaffId !== null ? Number(selectedStaffId) : null;

      for (let m = minStart; m < maxEnd; m += gridMin) {
        const tLabel = minutesToHhmm(m);
        const cells = dayDates.map((d, wd) => {
          const hol = holidayByDate.get(d);
          const leave =
            singleStaff !== null
              ? (weekData.leave_blocks || []).find(
                  (lv) => lv.staff_id === singleStaff && lv.from_date <= d && lv.to_date >= d
                )
              : null;

          const cfg = weekData.centre_hours?.[WEEKDAYS[wd]];
          const centreOpen = cfg?.open ? hhmmToMinutes(cfg.open) : null;
          const centreClose = cfg?.close ? hhmmToMinutes(cfg.close) : null;
          const inCentre = centreOpen !== null && centreClose !== null && m >= centreOpen && m < centreClose;

          const staffWinBlocks = (weekData.working_hours_blocks || []).filter(
            (wh) => wh.weekday === wd && (singleStaff === null || wh.staff_id === singleStaff)
          );
          const inStaffHours = staffWinBlocks.some(
            (wh) => m >= hhmmToMinutes(wh.start_time) && m < hhmmToMinutes(wh.end_time)
          );
          const isWorking = inCentre && inStaffHours && !hol && !leave;

          const apptsHere = (weekData.appointments || []).filter((a) => {
            if (a.local_date !== d) return false;
            const sMin = hhmmToMinutes(a.local_start_time);
            return sMin >= m && sMin < m + gridMin;
          });
          const hasActiveSpanHere = (weekData.appointments || []).some((a) => {
            if (a.local_date !== d || a.status === "cancelled" || a.status === "no_show") return false;
            const sMin = hhmmToMinutes(a.local_start_time);
            const eMin = hhmmToMinutes(a.local_end_time);
            return sMin < m + gridMin && eMin > m;
          });

          const cellClasses = ["cal-cell"];
          if (hol) cellClasses.push("cal-holiday");
          else if (leave) cellClasses.push("cal-leave");
          else if (!isWorking) cellClasses.push("cal-nonworking");

          const children = [];
          if (leave && m === minStart) {
            children.push(el("div", { class: "cal-appt-meta", text: `On leave (${leave.leave_type_value})` }));
          }
          for (const a of apptsHere) {
            let statusCls = "";
            if (a.status === "arrived") statusCls = "cal-appt-arrived";
            else if (a.status === "no_show" || a.status === "cancelled") statusCls = "cal-appt-muted";

            const kindBadge =
              a.kind !== "assessment"
                ? el("div", { class: "cal-appt-meta", text: a.kind.replace("_", " ") })
                : null;

            children.push(
              el("button", {
                type: "button",
                class: `cal-appt-block ${statusCls}`,
                onClick: () => openAppointmentDrawer(a),
              }, [
                el("div", { text: a.is_busy ? "Busy" : a.patient_name }),
                el("div", {
                  class: "cal-appt-meta",
                  text: `${a.local_start_time} ${singleStaff === null ? a.staff_name + " | " : ""}${a.status.replace("_", " ")}`,
                }),
                kindBadge,
              ])
            );
          }

          const canClickSlot =
            canEdit &&
            singleStaff !== null &&
            isWorking &&
            apptsHere.length === 0 &&
            !hasActiveSpanHere &&
            (d > weekData.branch_today || (d === weekData.branch_today && tLabel > weekData.branch_time));

          if (canClickSlot) {
            children.push(
              el("button", {
                type: "button",
                class: "cal-slot-btn",
                text: "+",
                "aria-label": `Book ${d} at ${tLabel}`,
                onClick: () =>
                  openBookingDrawer(ctx, {
                    staffId: singleStaff,
                    date: d,
                    startTime: tLabel,
                    onBooked: loadWeekAndToday,
                  }),
              })
            );
          }

          return el("td", { class: cellClasses.join(" ") }, children);
        });

        tbody.appendChild(el("tr", {}, [el("td", { class: "cal-time-col", text: tLabel }), ...cells]));
      }

      gridCard.appendChild(el("table", { class: "cal-week-table" }, [thead, tbody]));
    }

    function renderTodayPanel() {
      clear(todayCard);
      todayCard.appendChild(
        el("div", { class: "toolbar" }, [
          el("h2", { class: "section-heading", text: "Today" }),
          el("span", { class: "muted-text mono", text: todayData ? `${todayData.local_date} ${todayData.local_time}` : "" }),
        ])
      );
      if (!todayData) return;

      const groups = [
        { title: "Booked", rows: todayData.booked || [] },
        { title: "Arrived", rows: todayData.arrived || [] },
        { title: "No-show", rows: todayData.no_show || [] },
        { title: "Cancelled", rows: todayData.cancelled || [] },
      ];
      const totalToday = groups.reduce((acc, g) => acc + g.rows.length, 0);
      if (totalToday === 0) {
        todayCard.appendChild(el("div", { class: "muted-text", text: "No appointments scheduled today." }));
        return;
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
              el("div", { class: "cal-appt-meta", text: `${row.kind.replace("_", " ")} | ${row.staff_name}` }),
              row.not_arrived_yet
                ? el("div", { class: "stack-gap" }, [
                    el("span", { class: "badge badge-notice", text: "Not arrived yet" }),
                    canEdit
                      ? el("div", { class: "inline-gap" }, [
                          el("button", {
                            type: "button",
                            class: "btn btn-sm",
                            text: "Check in",
                            onClick: () => runCheckIn(row),
                          }),
                          el("button", {
                            type: "button",
                            class: "btn btn-sm",
                            text: "No-show",
                            onClick: async () => {
                              try {
                                await apiRequest(`/api/appointments/${row.id}/no-show`, { method: "POST", body: {} });
                                showToast(`${row.code} marked no-show.`);
                                await loadWeekAndToday();
                              } catch (err) {
                                showToast(err.message || "Could not mark no-show.", "error");
                              }
                            },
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

    async function loadWeekAndToday() {
      renderLoading(gridCard, "Loading schedule...");
      try {
        const params = new URLSearchParams();
        if (weekStart) params.set("start", weekStart);
        if (selectedStaffId !== null) params.set("staff_id", String(selectedStaffId));

        const tParams = new URLSearchParams();
        if (selectedStaffId !== null) tParams.set("staff_id", String(selectedStaffId));

        const [wRes, tRes] = await Promise.all([
          apiRequest(`/api/calendar/week${params.toString() ? "?" + params.toString() : ""}`),
          apiRequest(`/api/calendar/today${tParams.toString() ? "?" + tParams.toString() : ""}`),
        ]);
        weekData = wRes;
        todayData = tRes;
        weekStart = wRes.week_start;

        if (!staffInitialized) {
          staffInitialized = true;
          const isSeeAll = ctx.me.roles?.some((r) => r.name === "Admin") || ctx.me.permissions?.["patients.see_all"] === "yes";
          const ownEntry = (wRes.staff || []).find((s) => s.id === ctx.me.staff_id);
          if (!isSeeAll && ownEntry) {
            selectedStaffId = ownEntry.id;
            await loadWeekAndToday();
            return;
          }
        }

        renderToolbar();
        renderWeekGrid();
        renderTodayPanel();
      } catch (err) {
        renderError(gridCard, err.message || "Failed to load calendar.", loadWeekAndToday);
      }
    }

    loadWeekAndToday();
  }

  function renderFollowupsTab(host) {
    let statusFilter = "";
    let overdueOnly = false;
    let q = "";
    let page = 1;

    clear(host);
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
    host.append(toolbar, listArea);

    function openReminderModal(row) {
      const errorBox = el("div", { class: "error-box hidden" });
      const fNote = createFormField({
        id: "fu-rem-note",
        fieldName: "note",
        label: "Call summary note (recorded manually, no message is sent)",
        type: "textarea",
        rule: "reason_500",
        required: true,
      });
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
              body: { note: fNote.querySelector("#fu-rem-note").value.trim() },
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
      const fDate = createFormField({
        id: "fu-move-date",
        fieldName: "due_on",
        label: "New due date",
        type: "date",
        rule: "due_date",
        value: row.due_on,
        required: true,
      });
      const fReason = createFormField({
        id: "fu-move-reason",
        fieldName: "reason",
        label: "Reason",
        type: "textarea",
        rule: "reason_500",
        required: true,
      });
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
                due_on: fDate.querySelector("#fu-move-date").value,
                reason: fReason.querySelector("#fu-move-reason").value.trim(),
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
                        try {
                          await apiRequest(`/api/followups/${r.id}/unreachable`, {
                            method: "POST",
                            body: { reason: res.reason },
                          });
                          showToast("Marked unreachable.");
                          await loadFollowups();
                        } catch (err) {
                          showToast(err.message || "Update failed.", "error");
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
        renderError(listArea, err.message || "Failed to load follow-ups.", loadFollowups);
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
