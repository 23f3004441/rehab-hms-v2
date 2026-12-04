import { apiRequest } from "../api.js";
import {
  clear,
  closeDrawer,
  createFormField,
  createInput,
  el,
  openDrawer,
  showToast,
} from "../ui.js";
import { applyFormApiErrors, validateControl, validateForm } from "../validate.js";

export function openBookingDrawer(
  ctx,
  {
    patient = null,
    kind = "assessment",
    staffId = null,
    date = null,
    startTime = null,
    followup = null,
    onBooked = null,
  } = {}
) {
  let selectedPatient = patient
    ? {
        id: patient.id,
        code: patient.code,
        full_name: patient.full_name,
        age: patient.age,
        sex: patient.sex,
        masked_phone: patient.masked_phone || patient.phone || "",
      }
    : null;
  let selectedKind = followup ? "follow_up" : kind;
  let selectedStaffId = staffId ? Number(staffId) : null;
  let selectedDate = date || "";
  let selectedStartTime = startTime || "";
  let hasEarlierEpisodes = false;
  let bookableStaff = [];
  let freeSlots = [];
  let searchResults = [];

  const body = el("div", { class: "stack-gap" });
  const errorBox = el("div", { class: "error-box hidden" });
  const noticeBox = el("div", { class: "notice-box hidden" });

  // Step 1: Patient search / selection
  const patientSection = el("section", { class: "soft-panel stack-gap" });
  const patientSearchIn = createInput({
    type: "search",
    fieldName: "patient_q",
    rule: "search_query",
    placeholder: "Search active patient name, code, or phone",
    onKeydown: (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        runPatientSearch();
      }
    },
  });
  const patientSearchResultsHost = el("div", { class: "stack-gap" });

  // Step 2: Kind
  const kindSection = el("section", { class: "soft-panel stack-gap" });
  const fKind = createFormField({
    id: "bk-kind",
    fieldName: "kind",
    label: "Step 2: Appointment kind",
    type: "select",
    value: selectedKind,
    required: true,
    disabled: Boolean(followup),
    options: followup
      ? [{ value: "follow_up", label: "Follow-up" }]
      : [
          { value: "assessment", label: "Assessment" },
          { value: "reconsultation", label: "Reconsultation" },
        ],
  });
  const kindSelect = fKind.querySelector("#bk-kind");
  const kindHint = el("div", { class: "form-help" });

  // Step 3: Staff and date
  const staffField = createFormField({
    id: "bk-staff",
    fieldName: "staff_id",
    label: "Step 3: Clinician",
    type: "select",
    required: true,
    options: [{ value: "", label: "Loading..." }],
  });
  const staffSelect = staffField.querySelector("#bk-staff");

  const dateField = createFormField({
    id: "bk-date",
    fieldName: "date",
    label: "Booking date",
    type: "date",
    rule: "booking_date",
    value: selectedDate,
    required: true,
  });
  const dateInput = dateField.querySelector("#bk-date");

  // Step 4: Free slots + Next available
  const slotsSection = el("section", { class: "soft-panel stack-gap" });
  const slotsHost = el("div", { class: "cal-slot-grid" });
  const nextAvailBtn = el("button", {
    type: "button",
    class: "btn btn-sm",
    text: "Next available",
    onClick: async () => {
      if (!selectedStaffId) {
        noticeBox.textContent = "Select a clinician first.";
        noticeBox.classList.remove("hidden");
        return;
      }
      noticeBox.classList.add("hidden");
      nextAvailBtn.disabled = true;
      try {
        const params = new URLSearchParams({
          staff_id: String(selectedStaffId),
          kind: selectedKind,
        });
        if (dateInput.value) params.set("from_date", dateInput.value);
        const slot = await apiRequest(`/api/calendar/next-available?${params.toString()}`);
        if (!slot) {
          noticeBox.textContent = "No free slots found within the booking horizon.";
          noticeBox.classList.remove("hidden");
          return;
        }
        selectedDate = slot.date;
        dateInput.value = slot.date;
        selectedStartTime = slot.start_time;
        await loadSlots();
        renderSummary();
      } catch (err) {
        applyFormApiErrors(formEl, err, errorBox);
      } finally {
        nextAvailBtn.disabled = false;
      }
    },
  });

  // Step 5: Summary and submit
  const summaryBox = el("div", { class: "soft-panel" });
  const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Confirm booking" });

  function renderPatientSection() {
    clear(patientSection);
    patientSection.appendChild(el("strong", { text: "Step 1: Patient" }));
    if (selectedPatient) {
      patientSection.appendChild(
        el("div", { class: "toolbar" }, [
          el("div", {}, [
            el("div", { text: `${selectedPatient.full_name} (${selectedPatient.code})` }),
            el("div", {
              class: "form-help",
              text: `${selectedPatient.age ?? "-"}y | ${selectedPatient.masked_phone || ""}`,
            }),
          ]),
          !followup
            ? el("button", {
                type: "button",
                class: "btn-link",
                text: "Change",
                onClick: () => {
                  selectedPatient = null;
                  hasEarlierEpisodes = false;
                  renderPatientSection();
                  syncReconsultationState();
                  renderSummary();
                },
              })
            : null,
        ])
      );
      if (followup) {
        patientSection.appendChild(
          el("div", { class: "notice-box", text: `Linked follow-up: ${followup.check_label} (due ${followup.due_on})` })
        );
      }
      return;
    }

    patientSection.append(
      el("div", { class: "toolbar-group" }, [
        el("div", { class: "form-field" }, [patientSearchIn]),
        el("button", {
          type: "button",
          class: "btn",
          text: "Find patient",
          onClick: runPatientSearch,
        }),
      ]),
      patientSearchResultsHost
    );
  }

  async function runPatientSearch() {
    if (!validateControl(patientSearchIn)) return;
    const q = patientSearchIn.value.trim();
    clear(patientSearchResultsHost);
    patientSearchResultsHost.appendChild(el("div", { class: "muted-text", text: "Searching..." }));
    try {
      const params = new URLSearchParams({ status: "active", page: "1", page_size: "10" });
      if (q) params.set("q", q);
      const res = await apiRequest(`/api/patients?${params.toString()}`);
      searchResults = res.items || [];
      clear(patientSearchResultsHost);
      if (searchResults.length === 0) {
        patientSearchResultsHost.appendChild(el("div", { class: "muted-text", text: "No active patients found." }));
        return;
      }
      for (const p of searchResults) {
        patientSearchResultsHost.appendChild(
          el("button", {
            type: "button",
            class: "split-list-btn",
            onClick: async () => {
              selectedPatient = p;
              renderPatientSection();
              await refreshPatientEpisodes();
              renderSummary();
            },
          }, [
            el("span", { text: `${p.full_name} (${p.code})` }),
            el("span", { class: "muted-text", text: `${p.age}y | ${p.masked_phone}` }),
          ])
        );
      }
    } catch (err) {
      clear(patientSearchResultsHost);
      patientSearchResultsHost.appendChild(el("div", { class: "muted-text", text: err.message || "Search failed." }));
    }
  }

  async function refreshPatientEpisodes() {
    hasEarlierEpisodes = false;
    if (selectedPatient) {
      try {
        const eps = await apiRequest(`/api/patients/${selectedPatient.id}/episodes`);
        hasEarlierEpisodes = Array.isArray(eps) && eps.length > 0;
      } catch (_e) {
        hasEarlierEpisodes = false;
      }
    }
    syncReconsultationState();
  }

  function syncReconsultationState() {
    if (followup) return;
    const recOpt = kindSelect.querySelector("option[value='reconsultation']");
    if (recOpt) {
      const disableRec = Boolean(selectedPatient) && !hasEarlierEpisodes;
      recOpt.disabled = disableRec;
      if (disableRec && kindSelect.value === "reconsultation") {
        kindSelect.value = "assessment";
        selectedKind = "assessment";
        loadBookableStaff();
      }
      kindHint.textContent = disableRec
        ? "Reconsultation is disabled because this patient has no earlier episode."
        : "";
    }
  }

  async function loadBookableStaff() {
    clear(staffSelect);
    staffSelect.appendChild(el("option", { value: "", text: "Select clinician" }));
    try {
      bookableStaff = await apiRequest(`/api/calendar/bookable-staff?kind=${encodeURIComponent(selectedKind)}`);
      for (const st of bookableStaff) {
        staffSelect.appendChild(
          el("option", {
            value: String(st.id),
            text: `${st.full_name} (${(st.roles || []).join(", ") || st.code})`,
            selected: selectedStaffId !== null && st.id === selectedStaffId,
          })
        );
      }
      if (selectedStaffId && !bookableStaff.some((s) => s.id === selectedStaffId)) {
        selectedStaffId = null;
      }
      if (!selectedStaffId && bookableStaff.length === 1) {
        selectedStaffId = bookableStaff[0].id;
        staffSelect.value = String(selectedStaffId);
      }
      await loadSlots();
    } catch (err) {
      noticeBox.textContent = err.message || "Could not load bookable clinicians.";
      noticeBox.classList.remove("hidden");
    }
  }

  async function loadSlots() {
    clear(slotsHost);
    if (!selectedStaffId || !dateInput.value) {
      slotsHost.appendChild(el("div", { class: "muted-text", text: "Choose a clinician and date to view free slots." }));
      return;
    }
    slotsHost.appendChild(el("div", { class: "muted-text", text: "Loading free slots..." }));
    try {
      const res = await apiRequest(
        `/api/calendar/availability?staff_id=${selectedStaffId}&kind=${encodeURIComponent(selectedKind)}&date=${encodeURIComponent(dateInput.value)}`
      );
      freeSlots = res.days?.[0]?.slots || [];
      clear(slotsHost);
      if (freeSlots.length === 0) {
        slotsHost.appendChild(el("div", { class: "muted-text", text: "No free slots on this date. Try Next available." }));
        selectedStartTime = "";
        renderSummary();
        return;
      }
      if (selectedStartTime && !freeSlots.some((s) => s.start_time === selectedStartTime)) {
        selectedStartTime = "";
      }
      for (const slot of freeSlots) {
        const pill = el("button", {
          type: "button",
          class: `cal-slot-pill ${slot.start_time === selectedStartTime ? "selected" : ""}`,
          text: slot.start_time,
          onClick: () => {
            selectedStartTime = slot.start_time;
            for (const b of slotsHost.querySelectorAll(".cal-slot-pill")) {
              b.classList.toggle("selected", b.textContent === selectedStartTime);
            }
            renderSummary();
          },
        });
        slotsHost.appendChild(pill);
      }
      renderSummary();
    } catch (err) {
      clear(slotsHost);
      slotsHost.appendChild(el("div", { class: "muted-text", text: err.message || "Failed to load availability." }));
    }
  }

  function renderSummary() {
    clear(summaryBox);
    const stObj = bookableStaff.find((s) => s.id === selectedStaffId);
    summaryBox.appendChild(el("strong", { text: "Step 5: Booking summary" }));
    summaryBox.appendChild(
      el("div", {
        class: "form-help",
        text: [
          selectedPatient ? `${selectedPatient.full_name} (${selectedPatient.code})` : "No patient selected",
          selectedKind.replace("_", " "),
          stObj ? stObj.full_name : "No clinician selected",
          dateInput.value || "No date",
          selectedStartTime || "No time selected",
        ].join(" | "),
      })
    );
  }

  kindSection.append(fKind, kindHint);
  slotsSection.append(
    el("div", { class: "toolbar" }, [
      el("strong", { text: "Step 4: Available start times" }),
      nextAvailBtn,
    ]),
    slotsHost
  );

  kindSelect.addEventListener("change", async () => {
    selectedKind = kindSelect.value;
    selectedStartTime = "";
    await loadBookableStaff();
    renderSummary();
  });
  staffSelect.addEventListener("change", async () => {
    selectedStaffId = staffSelect.value ? Number(staffSelect.value) : null;
    selectedStartTime = "";
    await loadSlots();
    renderSummary();
  });
  dateInput.addEventListener("change", async () => {
    selectedDate = dateInput.value;
    selectedStartTime = "";
    await loadSlots();
    renderSummary();
  });

  const formEl = el("form", {
    class: "stack-gap",
    noValidate: true,
    onSubmit: async (ev) => {
      ev.preventDefault();
      noticeBox.classList.add("hidden");
      if (!selectedPatient) {
        noticeBox.textContent = "Step 1: Search and select an active patient.";
        noticeBox.classList.remove("hidden");
        return;
      }
      if (!validateForm(formEl, errorBox)) return;
      if (!selectedStartTime) {
        noticeBox.textContent = "Step 4: Select a free start time slot.";
        noticeBox.classList.remove("hidden");
        return;
      }

      submitBtn.disabled = true;
      try {
        const created = await apiRequest("/api/appointments", {
          method: "POST",
          body: {
            patient_id: selectedPatient.id,
            kind: selectedKind,
            staff_id: Number(staffSelect.value),
            date: dateInput.value,
            start_time: selectedStartTime,
            location: "opd",
            followup_id: followup ? followup.id : null,
          },
        });
        closeDrawer();
        if (created.missed_warning) {
          showToast(`${created.code} booked. ${created.missed_warning}`);
        } else {
          showToast(`Booked ${created.code} for ${created.patient_name}.`);
        }
        if (onBooked) await onBooked(created);
      } catch (err) {
        if (err.code === "SLOT_TAKEN") {
          noticeBox.textContent = "That slot was just taken. Available times have been refreshed.";
          noticeBox.classList.remove("hidden");
          selectedStartTime = "";
          await loadSlots();
          renderSummary();
          return;
        }
        if (err.code === "ALREADY_BOOKED") {
          const ex = err.details?.appointment;
          noticeBox.textContent = ex
            ? `${err.message} (${ex.code} on ${ex.local_date} at ${ex.local_start_time} with ${ex.staff_name}).`
            : err.message;
          noticeBox.classList.remove("hidden");
          return;
        }
        applyFormApiErrors(formEl, err, errorBox);
      } finally {
        submitBtn.disabled = false;
      }
    },
  }, [
    errorBox,
    noticeBox,
    patientSection,
    kindSection,
    el("div", { class: "form-grid" }, [staffField, dateField]),
    slotsSection,
    summaryBox,
    submitBtn,
  ]);

  body.appendChild(formEl);
  openDrawer({
    title: followup ? "Book follow-up appointment" : "Book appointment",
    body,
  });

  renderPatientSection();
  refreshPatientEpisodes();
  loadBookableStaff().then(() => {
    if (!dateInput.value) {
      apiRequest("/api/calendar/today")
        .then((t) => {
          if (!dateInput.value && t?.local_date) {
            dateInput.value = t.local_date;
            selectedDate = t.local_date;
            loadSlots();
          }
        })
        .catch(() => {});
    }
    renderSummary();
  });
}
