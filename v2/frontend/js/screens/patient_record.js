import { apiRequest } from "../api.js";
import { APPOINTMENT_KIND_PROSE_LABELS, formatAppointmentKindLabel, formatEpisodeRoleLabel } from "../labels.js";
import { buildRegistrationFeeCard } from "../billing_forms.js";
import { buildPatientExtraFields, patientExtraSummaryItems } from "../patient_extras.js";
import { openSellPackageModal } from "../billing_packages.js";
import { openBookingDrawer, openRescheduleModal } from "./calendar_booking.js";
import {
  clear,
  confirmDialog,
  createFormField,
  createMoreMenu,
  el,
  formatApiErrorMessage,
  formatMoney,
  hasPermission,
  openDrawer,
  openModal,
  renderError,
  renderLoading,
  showToast,
} from "../ui.js";
import {
  applyFormApiErrors,
  applyRuleAttributes,
  clearFieldError,
  getValidationRule,
  normalizeControlValue,
  validateForm,
} from "../validate.js";

export const screenMeta = {
  id: "PatientRecord",
  sidebarGroup: "Patients",
  label: "Patient record",
  route: "#/patients/:id",
  permission: "patients.list",
  isDefaultForGroup: false,
};

export function render(container, ctx, params = {}) {
  return renderPatientRecordScreen(container, ctx, Number(params?.id));
}

export function renderPatientRecordScreen(container, ctx, patientId) {
  // Billing summary (allowed Billing exception): read from the billing owner, never calculated here.
  function buildBillingCard() {
    const viewKeys = ["billing.view", "billing.collect", "billing.catalogue", "billing.reconcile"];
    const card = el("div", { class: "card stack-gap" });
    if (!viewKeys.some((k) => hasPermission(ctx, k, "view"))) return null;
    card.appendChild(el("h2", { class: "section-heading", text: "Billing" }));
    apiRequest(`/api/billing/patients/${patientId}/account`)
      .then((acct) => {
        card.append(
          el("div", { class: "kv-grid" }, [
            el("div", {}, [el("div", { class: "muted-text", text: "Billed" }), el("strong", { text: formatMoney(acct.billed_paise) })]),
            el("div", {}, [el("div", { class: "muted-text", text: "Paid" }), el("strong", { text: formatMoney(acct.paid_paise) })]),
            el("div", {}, [el("div", { class: "muted-text", text: "Dues" }), el("strong", { text: formatMoney(acct.dues_paise) })]),
          ]),
          el("div", { class: "inline-gap" }, [
            el("button", { type: "button", class: "btn btn-sm", text: "Billing account", onClick: () => ctx.navigate({ route: `#/billing/patient/${patientId}`, params: {} }) }),
          ])
        );
        const chip = container.querySelector("#fee-chip");
        if (chip && acct.registration_fee_status === "due") chip.classList.remove("hidden");
        buildRegistrationFeeCard(ctx, { patient: { id: patientId }, onChange: () => loadPatient() })
          .then((feeCard) => card.appendChild(feeCard))
          .catch(() => {});
        apiRequest(`/api/packages/patients/${patientId}`)
          .then((pk) => {
            const live = pk.purchases.filter((p) => p.effective_status === "active");
            const lines = live.length
              ? live.map((p) => el("div", {}, [el("strong", { text: p.package.name }), el("span", { class: "muted-text", text: ` ${p.sessions_remaining} of ${p.sessions_total} sessions left, valid until ${p.valid_to}` })]))
              : [el("div", { class: "muted-text", text: "No active package." })];
            const actions = [];
            if (hasPermission(ctx, "billing.collect", "edit")) {
              actions.push(el("button", { type: "button", class: "btn btn-sm", text: "Sell a package", onClick: () => openSellPackageModal(ctx, { patient: { id: patientId, full_name: patient ? patient.full_name : "this patient" }, onDone: () => loadPatient() }) }));
            }
            pk.purchases.slice(0, 1).forEach((p) => actions.push(el("button", { type: "button", class: "btn btn-sm", text: "Package details", onClick: () => ctx.navigate({ route: `#/billing/package/${p.id}`, params: {} }) })));
            card.appendChild(el("div", { class: "soft-panel stack-gap" }, [el("div", { class: "section-heading", text: "Package" }), ...lines, el("div", { class: "inline-gap" }, actions)]));
          })
          .catch(() => {});
      })
      .catch((err) => {
        card.appendChild(el("div", { class: "muted-text", text: formatApiErrorMessage(err, "Billing summary is not available.") }));
      });
    return card;
  }

  const canRegister = hasPermission(ctx, "patients.register", "edit");
  const canBook = hasPermission(ctx, "calendar.book", "edit");
  const isAdminEdit = hasPermission(ctx, "admin", "edit");
  let options = null;
  let patient = null;
  let episodes = [];
  let episodesLoadError = "";
  let showRemovedGuardians = false;

  async function ensureOptions() {
    if (options) return options;
    options = await apiRequest("/api/patients/options");
    return options;
  }

  async function loadOptionsOrToast() {
    try {
      return await ensureOptions();
    } catch (err) {
      showToast(formatApiErrorMessage(err, "Could not load form options."), "error");
      return null;
    }
  }

  async function loadPatient() {
    renderLoading(container, "Loading patient record...");
    episodesLoadError = "";
    try {
      const suffix = showRemovedGuardians ? "?include_inactive_guardians=true" : "";
      const [ptRes, epRes] = await Promise.all([
        apiRequest(`/api/patients/${patientId}${suffix}`),
        apiRequest(`/api/patients/${patientId}/episodes`).catch((err) => {
          if (err?.status !== 403) {
            episodesLoadError = formatApiErrorMessage(err, "Could not load episodes.");
          }
          return [];
        }),
      ]);
      patient = ptRes;
      episodes = Array.isArray(epRes) ? epRes : [];
      renderRecord();
      if (episodesLoadError) {
        showToast(episodesLoadError, "error");
      }
    } catch (err) {
      if (err.code === "OUT_OF_SCOPE") {
        renderOutOfScope(Boolean(err.details?.can_break_glass));
        return;
      }
      renderError(container, formatApiErrorMessage(err, "Could not load patient record."), loadPatient);
    }
  }

  function renderOutOfScope(canBreakGlass) {
    clear(container);
    const openBreakGlassModal = () => {
      const errorBox = el("div", { class: "error-box hidden" });
      const fReason = createFormField({
        id: "bg-reason",
        fieldName: "reason",
        label: "Reason for emergency access",
        type: "textarea",
        rule: "reason_long",
        required: true,
      });
      const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Confirm access" });
      const form = el("form", {
        noValidate: true,
        onSubmit: async (ev) => {
          ev.preventDefault();
          if (!validateForm(form, errorBox)) return;
          const reason = fReason.querySelector("#bg-reason").value.trim();
          submitBtn.disabled = true;
          try {
            await apiRequest(`/api/patients/${patientId}/break-glass`, {
              method: "POST",
              body: { reason },
            });
            modal.close();
            showToast("Temporary break-glass access granted and recorded.");
            await loadPatient();
          } catch (err) {
            applyFormApiErrors(form, err, errorBox);
          } finally {
            submitBtn.disabled = false;
          }
        },
      }, [errorBox, fReason, submitBtn]);
      const modal = openModal({ title: "Open with a reason", body: form });
    };

    container.append(
      el("div", { class: "page-header" }, [
        el("h1", { class: "page-title", text: "Patient record" }),
        el("button", {
          type: "button",
          class: "btn-link",
          text: "Back to Patients",
          onClick: () => ctx.navigate({ view: "patients" }),
        }),
      ]),
      el("div", { class: "card stack-gap single-col-form" }, [
        el("div", {
          class: "notice-box",
          text: "This patient is outside your assigned patients.",
        }),
        el("div", {
          class: "form-help",
          text: "If you open this patient using emergency access, the access and reason are recorded in the audit log for 30 minutes.",
        }),
        el("div", { class: "inline-gap" }, [
          canBreakGlass
            ? el("button", {
                type: "button",
                class: "btn btn-primary",
                text: "Open with a reason",
                onClick: openBreakGlassModal,
              })
            : null,
        ]),
      ])
    );
  }

  async function openEditDrawer() {
    const opts = await loadOptionsOrToast();
    if (!opts) return;
    const errorBox = el("div", { class: "error-box hidden" });
    const fName = createFormField({ id: "ed-pt-name", fieldName: "full_name", label: "Full name", rule: "person_name", value: patient.full_name, required: true });
    const fDob = createFormField({ id: "ed-pt-dob", fieldName: "date_of_birth", label: "Date of birth", type: "date", rule: "dob", value: patient.date_of_birth, required: true });
    const fSex = createFormField({
      id: "ed-pt-sex",
      fieldName: "sex",
      label: "Sex",
      type: "select",
      value: patient.sex,
      required: true,
      options: opts.sexes || [],
    });
    const fPhone = createFormField({ id: "ed-pt-phone", fieldName: "phone", label: "Phone", rule: "phone_person", value: patient.phone, required: true });
    const fAddr = createFormField({ id: "ed-pt-addr", fieldName: "address_line", label: "Address line", type: "textarea", rule: "long_text", value: patient.address_line || "", required: true });
    const fCity = createFormField({ id: "ed-pt-city", fieldName: "city", label: "City", rule: "short_text", value: patient.city || "", required: true });
    const fState = createFormField({ id: "ed-pt-state", fieldName: "state", label: "State", rule: "short_text", value: patient.state || "" });
    const fPin = createFormField({ id: "ed-pt-pin", fieldName: "pincode", label: "Pincode", rule: "pincode", value: patient.pincode || "" });
    const fIdType = createFormField({
      id: "ed-pt-id-type",
      fieldName: "id_type_value",
      label: "ID type",
      type: "select",
      value: patient.id_type_value || "",
      options: [{ value: "", label: "None" }, ...(opts.id_types || [])],
    });
    const fIdNum = createFormField({ id: "ed-pt-id-num", fieldName: "id_number", label: "ID number", rule: "short_text", value: patient.id_number || "" });
    const fRefSrc = createFormField({
      id: "ed-pt-ref-src",
      fieldName: "referral_source_value",
      label: "Referral source",
      type: "select",
      value: patient.referral_source_value || "",
      options: [{ value: "", label: "None" }, ...(opts.referral_sources || [])],
    });
    const fRefBy = createFormField({ id: "ed-pt-ref-by", fieldName: "referred_by", label: "Referred by", rule: "short_text", value: patient.referred_by || "" });
    const extras = buildPatientExtraFields("ed-pt-x", patient);
    const fReason = createFormField({
      id: "ed-pt-reason",
      fieldName: "reason",
      label: "Reason for change (required if editing ID or date of birth)",
      type: "textarea",
      rule: "reason_long",
    });

    const idTypeCtrl = fIdType.querySelector("#ed-pt-id-type");
    const idNumCtrl = fIdNum.querySelector("#ed-pt-id-num");
    const syncEditIdRule = () => {
      const idTypeVal = idTypeCtrl.value.trim().toLowerCase();
      if (!idTypeVal) {
        applyRuleAttributes(idNumCtrl, "short_text", { required: false });
        clearFieldError(idNumCtrl);
        return;
      }
      const nextRule = idTypeVal === "aadhaar" ? "aadhaar" : "other_id";
      applyRuleAttributes(idNumCtrl, nextRule, { required: true });
      const ruleObj = getValidationRule(nextRule);
      if (ruleObj) {
        idNumCtrl.value = normalizeControlValue(idNumCtrl.value, ruleObj);
      }
    };
    idTypeCtrl.addEventListener("change", syncEditIdRule);
    syncEditIdRule();

    const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Save changes" });
    const form = el("form", {
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        if (!validateForm(form, errorBox)) return;
        submitBtn.disabled = true;
        try {
          patient = await apiRequest(`/api/patients/${patient.id}`, {
            method: "PUT",
            body: {
              full_name: fName.querySelector("#ed-pt-name").value.trim(),
              date_of_birth: fDob.querySelector("#ed-pt-dob").value,
              sex: fSex.querySelector("#ed-pt-sex").value,
              phone: fPhone.querySelector("#ed-pt-phone").value.trim(),
              address_line: fAddr.querySelector("#ed-pt-addr").value.trim(),
              city: fCity.querySelector("#ed-pt-city").value.trim(),
              state: fState.querySelector("#ed-pt-state").value.trim() || null,
              pincode: fPin.querySelector("#ed-pt-pin").value.trim() || null,
              id_type_value: idTypeCtrl.value || null,
              id_number: idNumCtrl.value.trim() || null,
              referral_source_value: fRefSrc.querySelector("#ed-pt-ref-src").value || null,
              referred_by: fRefBy.querySelector("#ed-pt-ref-by").value.trim() || null,
              ...extras.read(),
              reason: fReason.querySelector("#ed-pt-reason").value.trim() || null,
            },
          });
          drawer.close();
          showToast("Patient details updated.");
          renderRecord();
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        } finally {
          submitBtn.disabled = false;
        }
      },
    }, [errorBox, fName, fDob, fSex, fPhone, fAddr, fCity, fState, fPin, fIdType, fIdNum, fRefSrc, fRefBy, extras.node, fReason, submitBtn]);

    const drawer = openDrawer({ title: "Edit patient details", body: form });
  }

  async function openAddAllergyModal() {
    const opts = await loadOptionsOrToast();
    if (!opts) return;
    const errorBox = el("div", { class: "error-box hidden" });
    const fSub = createFormField({ id: "al-sub", fieldName: "substance", label: "Substance", rule: "short_text", required: true });
    const fReact = createFormField({ id: "al-react", fieldName: "reaction", label: "Reaction", rule: "short_text" });
    const fSev = createFormField({
      id: "al-sev",
      fieldName: "severity",
      label: "Severity",
      type: "select",
      required: true,
      options: opts.allergy_severities || [],
    });
    const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Save allergy" });
    const form = el("form", {
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        if (!validateForm(form, errorBox)) return;
        submitBtn.disabled = true;
        try {
          await apiRequest(`/api/patients/${patient.id}/allergies`, {
            method: "POST",
            body: {
              substance: fSub.querySelector("#al-sub").value.trim(),
              reaction: fReact.querySelector("#al-react").value.trim() || null,
              severity: fSev.querySelector("#al-sev").value,
            },
          });
          modal.close();
          showToast("Allergy recorded.");
          await loadPatient();
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        } finally {
          submitBtn.disabled = false;
        }
      },
    }, [errorBox, fSub, fReact, fSev, submitBtn]);
    const modal = openModal({ title: "Add allergy", body: form });
  }

  async function openEditAllergyModal(allergy) {
    const opts = await loadOptionsOrToast();
    if (!opts) return;
    const errorBox = el("div", { class: "error-box hidden" });
    const fSub = createFormField({ id: "edal-sub", fieldName: "substance", label: "Substance", rule: "short_text", value: allergy.substance, required: true });
    const fReact = createFormField({ id: "edal-react", fieldName: "reaction", label: "Reaction", rule: "short_text", value: allergy.reaction || "" });
    const fSev = createFormField({
      id: "edal-sev",
      fieldName: "severity",
      label: "Severity",
      type: "select",
      value: allergy.severity,
      required: true,
      options: opts.allergy_severities || [],
    });
    const fActive = createFormField({ id: "edal-active", fieldName: "is_active", label: "Active", type: "checkbox", value: allergy.is_active });
    const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Save allergy" });
    const form = el("form", {
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        if (!validateForm(form, errorBox)) return;
        submitBtn.disabled = true;
        try {
          await apiRequest(`/api/patients/${patient.id}/allergies/${allergy.id}`, {
            method: "PUT",
            body: {
              substance: fSub.querySelector("#edal-sub").value.trim(),
              reaction: fReact.querySelector("#edal-react").value.trim() || null,
              severity: fSev.querySelector("#edal-sev").value,
              is_active: fActive.querySelector("#edal-active").checked,
            },
          });
          modal.close();
          showToast("Allergy updated.");
          await loadPatient();
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        } finally {
          submitBtn.disabled = false;
        }
      },
    }, [errorBox, fSub, fReact, fSev, fActive, submitBtn]);
    const modal = openModal({ title: "Edit allergy", body: form });
  }

  async function openGuardianModal(existing = null) {
    const opts = await loadOptionsOrToast();
    if (!opts) return;
    const errorBox = el("div", { class: "error-box hidden" });
    const fName = createFormField({ id: "gd-name", fieldName: "name", label: "Name", rule: "person_name", value: existing?.name || "", required: true });
    const fPhone = createFormField({ id: "gd-phone", fieldName: "phone", label: "Phone", rule: "phone_person", value: existing?.phone || "", required: true });
    const fRel = createFormField({
      id: "gd-rel",
      fieldName: "relationship_value",
      label: "Relationship",
      type: "select",
      value: existing?.relationship_value || "",
      required: true,
      options: [{ value: "", label: "Select relationship" }, ...(opts.guardian_relationships || [])],
    });
    const fPrimary = createFormField({
      id: "gd-primary",
      fieldName: "is_primary",
      label: "Primary guardian",
      type: "checkbox",
      value: existing ? existing.is_primary : false,
    });
    let modal = null;
    const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Save guardian" });
    const form = el("form", {
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        if (!validateForm(form, errorBox)) return;
        submitBtn.disabled = true;
        const body = {
          name: fName.querySelector("#gd-name").value.trim(),
          phone: fPhone.querySelector("#gd-phone").value.trim(),
          relationship_value: fRel.querySelector("#gd-rel").value,
          is_primary: fPrimary.querySelector("#gd-primary").checked,
        };
        try {
          if (existing) {
            await apiRequest(`/api/patients/${patient.id}/guardians/${existing.id}`, { method: "PUT", body });
          } else {
            await apiRequest(`/api/patients/${patient.id}/guardians`, { method: "POST", body });
          }
          modal.close();
          showToast(existing ? "Guardian updated." : "Guardian added.");
          await loadPatient();
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        } finally {
          submitBtn.disabled = false;
        }
      },
    }, [errorBox, fName, fPhone, fRel, fPrimary, submitBtn]);
    modal = openModal({ title: existing ? "Edit guardian" : "Add guardian", body: form });
  }

  function openReassignModal() {
    if (!episodes || episodes.length === 0) {
      showToast("No episodes recorded yet to reassign.", "error");
      return;
    }
    const REASSIGNABLE_ROLES = ["owner_doctor", "treating_therapist"];
    const ROLE_HELP_TEXT =
      "Responsible doctor: the doctor in charge of this patient's care now. Therapist: who delivers the sessions.";
    const roleBaseLabel = (roleKey) => formatEpisodeRoleLabel(roleKey);

    const roleOptionLabel = (ep, roleKey) => {
      const base = roleBaseLabel(roleKey);
      const holder = (ep?.clinicians || []).find((c) => c.role === roleKey);
      return holder ? `${base} (currently ${holder.staff_name})` : `${base} (currently unassigned)`;
    };

    const errorBox = el("div", { class: "error-box hidden", role: "alert" });

    let selectedEpisodeId = episodes[0].id;
    let epSel = null;
    let fEp = null;
    if (episodes.length === 1) {
      fEp = el("div", { class: "form-field" }, [
        el("label", { text: "Episode" }),
        el("div", { id: "ra-ep-text", text: `${episodes[0].code} (${episodes[0].status})` }),
      ]);
    } else {
      fEp = createFormField({
        id: "ra-ep",
        fieldName: "episode_id",
        label: "Episode",
        type: "select",
        required: true,
        value: String(selectedEpisodeId),
        options: episodes.map((e) => ({ value: String(e.id), label: `${e.code} (${e.status})` })),
      });
      epSel = fEp.querySelector("#ra-ep");
    }

    function currentEpisode() {
      const epId = epSel ? Number(epSel.value) : selectedEpisodeId;
      return episodes.find((e) => e.id === epId) || episodes[0];
    }

    let selectedRole = REASSIGNABLE_ROLES[0];
    let roleSel = null;
    let fRole = null;
    if (REASSIGNABLE_ROLES.length === 1) {
      fRole = el("div", { class: "form-field" }, [
        el("label", { text: "Role to reassign" }),
        el("div", { id: "ra-role-text", text: roleOptionLabel(currentEpisode(), selectedRole) }),
        el("span", { class: "form-help", text: ROLE_HELP_TEXT }),
      ]);
    } else {
      fRole = createFormField({
        id: "ra-role",
        fieldName: "role",
        label: "Role to reassign",
        type: "select",
        required: true,
        value: selectedRole,
        help: ROLE_HELP_TEXT,
        options: REASSIGNABLE_ROLES.map((roleKey) => ({
          value: roleKey,
          label: roleOptionLabel(currentEpisode(), roleKey),
        })),
      });
      roleSel = fRole.querySelector("#ra-role");
    }

    const fStaff = createFormField({
      id: "ra-staff",
      fieldName: "new_staff_id",
      label: "New clinician",
      type: "select",
      required: true,
      options: [{ value: "", label: "Loading..." }],
    });
    const staffSel = fStaff.querySelector("#ra-staff");
    const noEligibleNotice = el("div", { class: "form-help hidden", id: "ra-staff-empty" });
    fStaff.appendChild(noEligibleNotice);

    const apptsHost = el("div", { class: "stack-gap", id: "ra-appts-host" });
    const fReason = createFormField({
      id: "ra-reason",
      fieldName: "reason",
      label: "Reason",
      type: "textarea",
      rule: "reason_500",
      required: true,
    });
    let modal = null;
    const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Confirm reassignment" });

    let staffList = [];
    let previewData = null;
    let previewError = "";
    let bulkChoice = null;
    let hasEligibleClinicians = false;
    let loadSeq = 0;

    function activeRoleValue() {
      return roleSel ? roleSel.value : selectedRole;
    }

    function currentRoleClinician(ep) {
      const r = activeRoleValue();
      return (ep?.clinicians || []).find((c) => c.role === r) || null;
    }

    function syncRoleOptions() {
      const ep = currentEpisode();
      if (roleSel) {
        for (const opt of roleSel.querySelectorAll("option")) {
          opt.textContent = roleOptionLabel(ep, opt.value);
        }
      } else {
        const txt = fRole.querySelector("#ra-role-text");
        if (txt) txt.textContent = roleOptionLabel(ep, selectedRole);
      }
    }

    function syncSubmitButton() {
      submitBtn.disabled = !hasEligibleClinicians;
    }

    function renderUpcomingAppts(conflictsById = new Map()) {
      clear(apptsHost);
      const ep = currentEpisode();
      const roleKey = activeRoleValue();
      const oldClin = currentRoleClinician(ep);
      const oldLabel = previewData?.current_staff_name || (oldClin ? oldClin.staff_name : "");
      const newStaffObj = staffList.find((s) => s.id === Number(staffSel.value));
      const newLabel = newStaffObj ? newStaffObj.full_name : "new clinician";

      apptsHost.appendChild(el("strong", { text: "Upcoming booked appointments" }));

      if (previewError) {
        apptsHost.appendChild(el("div", { class: "error-box", role: "alert", text: previewError }));
        return;
      }

      if (!previewData) {
        apptsHost.appendChild(el("div", { class: "form-help", text: "Loading upcoming booked appointments..." }));
        return;
      }

      if (previewData.arrived_today_count > 0) {
        apptsHost.appendChild(
          el("div", {
            class: "form-help",
            text: "Arrived appointments today are never touched by reassignment.",
          })
        );
      }

      const upcoming = previewData.upcoming_booked_appointments || [];
      if (upcoming.length === 0) {
        const emptyLine = oldLabel
          ? `No upcoming booked appointments with ${oldLabel}. Nothing to move.`
          : `No clinician currently holds ${roleBaseLabel(roleKey)}. Nothing to move.`;
        apptsHost.appendChild(el("div", { class: "form-help", text: emptyLine }));
        return;
      }

      const listPanel = el("div", { class: "soft-panel stack-gap" });
      for (const appt of upcoming) {
        const conflictReason = conflictsById.get(appt.id) || "";
        const conflictArea = el("div", {
          class: conflictReason ? "error-box stack-gap" : "error-box stack-gap hidden",
        });
        if (conflictReason) {
          conflictArea.appendChild(el("div", { text: `${appt.code} (${appt.local_date} ${appt.local_start_time}): ${conflictReason}` }));
          conflictArea.appendChild(
            el("button", {
              type: "button",
              class: "btn btn-sm",
              text: "Pick a new time",
              onClick: () => {
                openRescheduleModal(ctx, appt, {
                  initialStaffId: Number(staffSel.value) || appt.staff_id,
                  onRescheduled: async () => {
                    await loadPatient();
                  },
                });
              },
            })
          );
        }
        const kindLabel = APPOINTMENT_KIND_PROSE_LABELS[appt.kind] || "appointment";
        listPanel.appendChild(
          el("div", { class: "stack-gap" }, [
            el("div", {
              text: `${appt.local_date} ${appt.local_start_time} - ${appt.local_end_time} | ${kindLabel} (${appt.code})`,
            }),
            conflictArea,
          ])
        );
      }
      apptsHost.appendChild(listPanel);

      const apptsError = el("div", { class: "field-error hidden", id: "ra-appts-error", role: "alert" });
      const oldChoiceLabel = oldLabel ? `Keep them with ${oldLabel}` : "Keep them with current clinician";
      const choiceRow = el("div", { class: "inline-gap" }, [
        el("label", { class: "checkbox-row" }, [
          el("input", {
            type: "radio",
            id: "ra-appt-keep",
            name: "ra-appt-choice",
            value: "keep",
            checked: bulkChoice === "keep",
            onChange: () => {
              bulkChoice = "keep";
              apptsError.textContent = "";
              apptsError.classList.add("hidden");
            },
          }),
          el("span", { text: oldChoiceLabel }),
        ]),
        el("label", { class: "checkbox-row" }, [
          el("input", {
            type: "radio",
            id: "ra-appt-move",
            name: "ra-appt-choice",
            value: "move",
            checked: bulkChoice === "move",
            onChange: () => {
              bulkChoice = "move";
              apptsError.textContent = "";
              apptsError.classList.add("hidden");
            },
          }),
          el("span", { text: `Move them to ${newLabel}` }),
        ]),
      ]);
      apptsHost.appendChild(choiceRow);
      apptsHost.appendChild(apptsError);
    }

    function rebuildStaffSelect() {
      const ep = currentEpisode();
      const oldClin = currentRoleClinician(ep);
      const excludeId = oldClin ? oldClin.staff_id : null;
      const eligible = staffList.filter((st) => excludeId === null || st.id !== excludeId);

      clear(staffSel);
      staffSel.value = "";
      clearFieldError(staffSel);

      if (eligible.length === 0) {
        staffSel.appendChild(el("option", { value: "", text: "No other eligible clinician available" }));
        staffSel.disabled = true;
        noEligibleNotice.textContent = "No other eligible clinician available";
        noEligibleNotice.classList.remove("hidden");
        hasEligibleClinicians = false;
      } else {
        staffSel.disabled = false;
        noEligibleNotice.textContent = "";
        noEligibleNotice.classList.add("hidden");
        hasEligibleClinicians = true;
        staffSel.appendChild(el("option", { value: "", text: "Select clinician" }));
        for (const st of eligible) {
          staffSel.appendChild(el("option", { value: String(st.id), text: `${st.full_name} (${st.code})` }));
        }
      }
      syncSubmitButton();
    }

    async function loadRoleData() {
      const seq = ++loadSeq;
      const ep = currentEpisode();
      const roleKey = activeRoleValue();
      const kind = roleKey === "treating_therapist" ? "session" : "assessment";

      syncRoleOptions();
      bulkChoice = null;
      previewData = null;
      previewError = "";
      clear(staffSel);
      staffSel.value = "";
      staffSel.appendChild(el("option", { value: "", text: "Loading..." }));
      staffSel.disabled = true;
      noEligibleNotice.textContent = "";
      noEligibleNotice.classList.add("hidden");
      hasEligibleClinicians = false;
      syncSubmitButton();
      renderUpcomingAppts();

      try {
        const [loadedStaff, loadedPreview] = await Promise.all([
          apiRequest(`/api/calendar/bookable-staff?kind=${kind}`),
          apiRequest(`/api/episodes/${ep.id}/reassign-preview?role=${encodeURIComponent(roleKey)}`),
        ]);
        if (seq !== loadSeq) return;
        staffList = Array.isArray(loadedStaff) ? loadedStaff : [];
        previewData = loadedPreview;
        rebuildStaffSelect();
        renderUpcomingAppts();
      } catch (err) {
        if (seq !== loadSeq) return;
        previewError = formatApiErrorMessage(err, "Could not load reassignment preview.");
        applyFormApiErrors(form, err, errorBox);
        renderUpcomingAppts();
      }
    }

    if (epSel) {
      epSel.addEventListener("change", () => {
        selectedEpisodeId = Number(epSel.value);
        loadRoleData();
      });
    }
    if (roleSel) {
      roleSel.addEventListener("change", () => {
        selectedRole = roleSel.value;
        loadRoleData();
      });
    }
    staffSel.addEventListener("change", () => {
      clearFieldError(staffSel);
      renderUpcomingAppts();
    });

    const form = el("form", {
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        errorBox.classList.add("hidden");
        const validFields = validateForm(form, errorBox);
        const upcoming = previewData?.upcoming_booked_appointments || [];
        if (upcoming.length > 0 && !bulkChoice) {
          const apptsError = apptsHost.querySelector("#ra-appts-error");
          if (apptsError) {
            apptsError.textContent = "Choose whether to keep or move the upcoming booked appointments.";
            apptsError.classList.remove("hidden");
          }
          if (validFields) {
            const firstRadio = apptsHost.querySelector("#ra-appt-keep");
            if (firstRadio) firstRadio.focus();
          }
          return;
        }
        if (!validFields) return;
        if (!hasEligibleClinicians) return;

        submitBtn.disabled = true;
        try {
          const ep = currentEpisode();
          const roleKey = activeRoleValue();
          const oldClin = currentRoleClinician(ep);
          const newStaffObj = staffList.find((s) => s.id === Number(staffSel.value));
          const newLabel = newStaffObj ? newStaffObj.full_name : "new clinician";
          const apptsPayload = upcoming.map((a) => ({
            appointment_id: a.id,
            action: bulkChoice || "keep",
          }));
          const res = await apiRequest(`/api/episodes/${ep.id}/reassign`, {
            method: "POST",
            body: {
              role: roleKey,
              new_staff_id: Number(staffSel.value),
              reason: fReason.querySelector("#ra-reason").value.trim(),
              move_future_appointments: false,
              appointments: apptsPayload,
            },
          });
          modal.close();
          const movedCount = (res.moved_appointment_ids || []).length;
          const keptCount = Array.isArray(res.kept_appointment_ids)
            ? res.kept_appointment_ids.length
            : Math.max(0, upcoming.length - movedCount);
          const roleTitle = roleBaseLabel(roleKey);
          const movedWord = movedCount === 1 ? "appointment" : "appointments";
          const oldName = previewData?.current_staff_name || (oldClin ? oldClin.staff_name : "");
          const transition = oldName
            ? `${roleTitle} changed from ${oldName} to ${newLabel}.`
            : `${roleTitle} assigned to ${newLabel}.`;
          showToast(`${transition} ${movedCount} ${movedWord} moved, ${keptCount} kept.`);
          await loadPatient();
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
          if (err.code === "REASSIGN_APPOINTMENT_CONFLICT" && Array.isArray(err.details?.conflicts)) {
            const byId = new Map(err.details.conflicts.map((c) => [c.appointment_id, c.reason]));
            renderUpcomingAppts(byId);
            const summary = err.details.conflicts
              .map((c) => `${c.code || "#" + c.appointment_id}: ${c.reason}`)
              .join(" | ");
            if (summary) {
              errorBox.textContent = `${formatApiErrorMessage(err, "Could not reassign.")} (${summary})`;
              errorBox.classList.remove("hidden");
            }
          }
        } finally {
          syncSubmitButton();
        }
      },
    }, [errorBox, fEp, fRole, fStaff, apptsHost, fReason, submitBtn]);

    modal = openModal({ title: "Reassign doctor or therapist", body: form });
    loadRoleData();
  }

  function renderRecord() {
    clear(container);

    const moreMenu = createMoreMenu([
      canBook
        ? {
            label: "Book appointment",
            onClick: () => openBookingDrawer(ctx, { patient, onBooked: loadPatient }),
          }
        : null,
      canBook && episodes.length > 0
        ? { label: "Reassign doctor or therapist", onClick: openReassignModal }
        : null,
      canRegister ? { label: "Add allergy", onClick: openAddAllergyModal } : null,
      canRegister ? { label: "Add guardian", onClick: () => openGuardianModal(null) } : null,
      {
        label: showRemovedGuardians ? "Hide removed guardians" : "Show removed guardians",
        onClick: async () => {
          showRemovedGuardians = !showRemovedGuardians;
          await loadPatient();
        },
      },
      isAdminEdit
        ? {
            label: patient.status === "active" ? "Deactivate patient" : "Reactivate patient",
            danger: patient.status === "active",
            onClick: async () => {
              const activating = patient.status !== "active";
              const res = await confirmDialog({
                title: activating ? "Reactivate patient" : "Deactivate patient",
                message: `${activating ? "Reactivate" : "Deactivate"} ${patient.full_name} (${patient.code})?`,
                confirmLabel: activating ? "Reactivate" : "Deactivate",
                danger: !activating,
                requireReason: true,
              });
              if (!res.confirmed) return;
              try {
                patient = await apiRequest(`/api/patients/${patient.id}/${activating ? "reactivate" : "deactivate"}`, {
                  method: "POST",
                  body: { reason: res.reason },
                });
                showToast(activating ? "Patient reactivated." : "Patient deactivated.");
                renderRecord();
              } catch (err) {
                showToast(formatApiErrorMessage(err, "Status update failed."), "error");
              }
            },
          }
        : null,
    ]);

    const activeAllergies = (patient.allergies || []).filter((a) => a.is_active);
    const headerCard = el("section", { class: "card patient-header-card" }, [
      el("div", { class: "stack-gap" }, [
        el("div", { class: "inline-gap" }, [
          el("h1", { class: "page-title", text: patient.full_name }),
          el("span", { class: "badge badge-soft mono", text: patient.code }),
          el("span", {
            class: `badge ${patient.status === "active" ? "badge-active" : "badge-inactive"}`,
            text: patient.status,
          }),
          el("span", { id: "fee-chip", class: "badge badge-notice hidden", text: "Registration fee due" }),
          patient.has_severe_allergy
            ? el("span", { class: "badge badge-danger", text: "Severe allergy" })
            : activeAllergies.length > 0
              ? el("span", { class: "badge badge-notice", text: `Allergies (${activeAllergies.length})` })
              : null,
        ]),
        el("div", {
          class: "muted-text",
          text: `${patient.age}y${patient.dob_is_approximate ? " (approximate)" : ""}, ${patient.sex} | Phone: ${patient.phone}`,
        }),
        !canBook
          ? el("div", {
              class: "muted-text",
              text: "You do not have permission to book or change appointments.",
            })
          : null,
      ]),
      el("div", { class: "inline-gap" }, [
        canRegister
          ? el("button", { type: "button", class: "btn btn-primary", text: "Edit details", onClick: openEditDrawer })
          : null,
        moreMenu,
      ]),
    ]);

    // Reserved structured workspace slot for future clinical stepper tabs
    const workspaceSlot = el("div", { id: "patient-workspace-stepper", class: "workspace-slot" }, [
      el("div", { class: "tab-bar" }, [
        el("button", { type: "button", class: "tab-btn active", text: "Record" }),
      ]),
    ]);

    const demoCard = el("section", { class: "card" }, [
      el("h2", { class: "section-heading", text: "Demographics" }),
      el("ul", { class: "kv-list" }, [
        el("li", {
          text: `Date of birth: ${patient.date_of_birth} (${patient.age} years${patient.dob_is_approximate ? ", approximate" : ""})`,
        }),
        el("li", { text: `Sex: ${patient.sex}` }),
        el("li", { text: `Phone: ${patient.phone}` }),
        el("li", { text: `Address: ${[patient.address_line, patient.city, patient.state, patient.pincode].filter(Boolean).join(", ")}` }),
        el("li", { text: `Branch: ${patient.home_branch_name || patient.home_branch_id}` }),
        el("li", { text: `Referral source: ${patient.referral_source_value || "-"}` }),
        el("li", { text: `Referred by: ${patient.referred_by || "-"}` }),
        ...patientExtraSummaryItems(patient),
        patient.deactivated_reason ? el("li", { text: `Deactivation reason: ${patient.deactivated_reason}` }) : null,
      ]),
    ]);

    const idCard = el("section", { class: "card" }, [
      el("h2", { class: "section-heading", text: "Identity" }),
      el("ul", { class: "kv-list" }, [
        el("li", { text: `ID type: ${patient.id_type_value || (patient.no_id_basis ? "Child without ID" : "-")}` }),
        el("li", { text: `ID number: ${patient.id_number || "-"}` }),
        patient.no_id_basis ? el("li", { text: `Basis: ${patient.no_id_basis}` }) : null,
      ]),
    ]);

    const guardianCard = el("section", { class: "card" }, [
      el("h2", { class: "section-heading", text: "Guardians" }),
    ]);
    if (!patient.guardians || patient.guardians.length === 0) {
      guardianCard.appendChild(el("div", { class: "muted-text", text: "No guardians recorded." }));
    } else {
      for (const g of patient.guardians) {
        guardianCard.appendChild(
          el("div", { class: "record-item-row" }, [
            el("div", { class: "inline-gap" }, [
              el("strong", { text: g.name }),
              el("span", { text: `${g.relationship_value} | ${g.phone}` }),
              g.is_primary ? el("span", { class: "badge badge-active", text: "Primary" }) : null,
              !g.is_active ? el("span", { class: "badge badge-inactive", text: "Inactive" }) : null,
            ]),
            canRegister && g.is_active
              ? el("div", { class: "inline-gap" }, [
                  el("button", {
                    type: "button",
                    class: "btn btn-sm",
                    text: "Edit",
                    onClick: () => openGuardianModal(g),
                  }),
                  el("button", {
                    type: "button",
                    class: "btn btn-sm",
                    text: "Deactivate",
                    onClick: async () => {
                      const res = await confirmDialog({
                        title: "Deactivate guardian",
                        message: `Deactivate guardian ${g.name}?`,
                        confirmLabel: "Deactivate",
                        danger: true,
                      });
                      if (!res.confirmed) return;
                      try {
                        await apiRequest(`/api/patients/${patient.id}/guardians/${g.id}/deactivate`, {
                          method: "POST",
                          body: {},
                        });
                        showToast("Guardian deactivated.");
                        await loadPatient();
                      } catch (err) {
                        showToast(formatApiErrorMessage(err, "Could not deactivate guardian."), "error");
                      }
                    },
                  }),
                ])
              : null,
          ])
        );
      }
    }

    const allergyCard = el("section", { class: "card" }, [
      el("h2", { class: "section-heading", text: "Allergies" }),
    ]);
    if (!patient.allergies || patient.allergies.length === 0) {
      allergyCard.appendChild(el("div", { class: "muted-text", text: "No allergies recorded." }));
    } else {
      for (const a of patient.allergies) {
        allergyCard.appendChild(
          el("div", { class: "record-item-row" }, [
            el("div", { class: "inline-gap" }, [
              el("strong", { text: a.substance }),
              el("span", {
                class: `badge ${a.severity === "severe" ? "badge-danger" : "badge-notice"}`,
                text: a.severity,
              }),
              a.reaction ? el("span", { text: a.reaction }) : null,
              !a.is_active ? el("span", { class: "badge badge-inactive", text: "Inactive" }) : null,
            ]),
            canRegister
              ? el("button", {
                  type: "button",
                  class: "btn btn-sm",
                  text: "Edit",
                  onClick: () => openEditAllergyModal(a),
                })
              : null,
          ])
        );
      }
    }

    const episodesCard = el("section", { class: "card" }, [
      el("h2", { class: "section-heading", text: "Episodes" }),
      episodesLoadError ? el("div", { class: "error-box", text: episodesLoadError }) : null,
    ]);
    if (!episodes || episodes.length === 0) {
      episodesCard.appendChild(el("div", { class: "muted-text", text: "No episodes opened yet. Episodes open automatically on check-in." }));
    } else {
      for (const ep of episodes) {
        const assessing = (ep.clinicians || []).find((c) => c.role === "assessing_doctor");
        const owner = (ep.clinicians || []).find((c) => c.role === "owner_doctor");
        const therapist = (ep.clinicians || []).find((c) => c.role === "treating_therapist");
        const clinParts = [];
        if (assessing) {
          clinParts.push(`Assessed by ${assessing.staff_name}`);
        }
        if (owner) {
          clinParts.push(`${formatEpisodeRoleLabel("owner_doctor")}: ${owner.staff_name}`);
        }
        if (therapist) {
          clinParts.push(`${formatEpisodeRoleLabel("treating_therapist")}: ${therapist.staff_name}`);
        }
        const clinText = clinParts.join(" | ");
        episodesCard.appendChild(
          el("div", { class: "record-item-row" }, [
            el("div", { class: "stack-gap" }, [
              el("div", { class: "inline-gap" }, [
                el("strong", { text: ep.code }),
                el("span", {
                  class: `badge ${ep.status === "open" ? "badge-active" : "badge-inactive"}`,
                  text: ep.status,
                }),
                el("span", { class: "form-help", text: `Opened: ${String(ep.opened_at).slice(0, 10)}${ep.closed_at ? " | Closed: " + String(ep.closed_at).slice(0, 10) : ""}` }),
              ]),
              el("div", { class: "form-help", text: clinText || "No active clinicians assigned." }),
            ]),
          ])
        );
      }
    }

    workspaceSlot.append(
      el("div", { class: "kv-grid" }, [demoCard, idCard]),
      episodesCard,
      guardianCard,
      allergyCard,
      ...[buildBillingCard()].filter(Boolean)
    );

    container.append(
      el("div", {}, [
        el("button", {
          type: "button",
          class: "btn-link",
          text: "Back to Patients",
          onClick: () => ctx.navigate({ view: "patients" }),
        }),
      ]),
      headerCard,
      workspaceSlot
    );
  }

  loadPatient();
}
