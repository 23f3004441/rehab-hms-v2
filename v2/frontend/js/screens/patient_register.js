import { apiRequest } from "../api.js";
import {
  clear,
  createFormField,
  createInput,
  el,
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
import { openRegistrationFeePrompt } from "../billing_reg_fee_prompt.js";
import { buildPatientExtraFields } from "../patient_extras.js";

function calcAgeOnToday(dobStr) {
  if (!dobStr) return null;
  const parts = dobStr.split("-").map(Number);
  if (parts.length !== 3 || parts.some(Number.isNaN)) return null;
  const [y, m, d] = parts;
  const today = new Date();
  let age = today.getFullYear() - y;
  if (today.getMonth() + 1 < m || (today.getMonth() + 1 === m && today.getDate() < d)) {
    age -= 1;
  }
  return age;
}

export function renderPrimaryPostSaveAction(patient, ctx) {
  return el("button", {
    type: "button",
    class: "btn btn-primary",
    text: "Book assessment",
    onClick: () => ctx.navigate({ view: "calendar-book", patient }),
  });
}

export const screenMeta = {
  id: "PatientRegister",
  sidebarGroup: "Patients",
  label: "Register patient",
  route: "#/patients/register",
  permission: "patients.register",
  isDefaultForGroup: false,
};

export function render(container, ctx, params = {}) {
  return renderPatientRegisterScreen(container, ctx, params?.prefill || null);
}

export function renderPatientRegisterScreen(container, ctx, prefill = null) {
  let options = null;

  async function init() {
    renderLoading(container, "Loading registration form...");
    try {
      options = await apiRequest("/api/patients/options");
      renderForm();
    } catch (err) {
      renderError(container, err.message || "Could not load registration options.", init);
    }
  }

  function renderForm() {
    clear(container);

    const header = el("div", { class: "page-header" }, [
      el("h1", {
        class: "page-title",
        text: prefill?.enquiry_code ? `Register patient (from ${prefill.enquiry_code})` : "Register patient",
      }),
    ]);

    const errorBox = el("div", { class: "error-box hidden" });
    const blurNotice = el("div", { class: "notice-box hidden" });

    // Card 1: Who
    const fName = createFormField({
      id: "reg-name",
      fieldName: "full_name",
      label: "Full name",
      rule: "person_name",
      value: prefill?.full_name || "",
      required: true,
    });
    const useAgeChk = el("input", { id: "reg-use-age", type: "checkbox" });
    const approxBadge = el("span", { class: "badge badge-notice hidden", text: "approximate" });
    const fDob = createFormField({
      id: "reg-dob",
      fieldName: "date_of_birth",
      label: "Date of birth",
      type: "date",
      rule: "dob",
      required: true,
    });
    const fAge = createFormField({
      id: "reg-age",
      fieldName: "age_years",
      label: "Age (years)",
      type: "number",
      rule: "age_years",
      step: "1",
      placeholder: "Converts to 1 Jan birth date",
    });
    fAge.classList.add("hidden");

    const fSex = createFormField({
      id: "reg-sex",
      fieldName: "sex",
      label: "Sex",
      type: "select",
      required: true,
      options: [{ value: "", label: "Select sex" }, ...(options.sexes || [])],
    });
    const fPhone = createFormField({
      id: "reg-phone",
      fieldName: "phone",
      label: "Phone (Indian mobile)",
      rule: "phone_person",
      value: prefill?.phone || "",
      required: true,
      placeholder: "10 digits starting 6 to 9",
    });

    const cardWho = el("section", { class: "card" }, [
      el("h2", { class: "section-heading", text: "Who" }),
      fName,
      el("div", { class: "inline-gap" }, [
        el("label", { class: "checkbox-row" }, [useAgeChk, el("span", { text: "Enter age instead" })]),
        approxBadge,
      ]),
      el("div", { class: "form-grid" }, [fDob, fAge, fSex, fPhone]),
    ]);

    // Card 2: Where
    const fAddr = createFormField({
      id: "reg-addr",
      fieldName: "address_line",
      label: "Address line",
      type: "textarea",
      rule: "long_text",
      required: true,
    });
    const fCity = createFormField({ id: "reg-city", fieldName: "city", label: "City", rule: "short_text", required: true });
    const fState = createFormField({ id: "reg-state", fieldName: "state", label: "State", rule: "short_text" });
    const fPincode = createFormField({ id: "reg-pincode", fieldName: "pincode", label: "Pincode", rule: "pincode" });

    const cardWhere = el("section", { class: "card" }, [
      el("h2", { class: "section-heading", text: "Where" }),
      fAddr,
      el("div", { class: "form-grid" }, [fCity, fState, fPincode]),
    ]);

    // Card 3: Identity and guardian
    const childNoIdWrap = el("div", { class: "form-field hidden" });
    const childNoIdChk = el("input", { id: "reg-child-no-id", type: "checkbox" });
    childNoIdWrap.appendChild(
      el("label", { class: "checkbox-row" }, [childNoIdChk, el("span", { text: "Child without ID" })])
    );

    const idFieldsWrap = el("div", { class: "form-grid" });
    const fIdType = createFormField({
      id: "reg-id-type",
      fieldName: "id_type_value",
      label: "ID type",
      type: "select",
      options: [{ value: "", label: "Select ID type" }, ...(options.id_types || [])],
    });
    const fIdNumber = createFormField({
      id: "reg-id-number",
      fieldName: "id_number",
      label: "ID number",
      rule: "short_text",
      placeholder: "12-digit Aadhaar (digits only) or 5-20 char ID",
    });
    idFieldsWrap.append(fIdType, fIdNumber);

    const guardianBlock = el("div", { class: "soft-panel hidden stack-gap" }, [
      el("h3", { class: "section-heading", text: "Guardian details (required under 18)" }),
    ]);
    const fGuardName = createFormField({ id: "reg-guard-name", fieldName: "guardians.0.name", label: "Guardian name", rule: "person_name" });
    const fGuardPhone = createFormField({ id: "reg-guard-phone", fieldName: "guardians.0.phone", label: "Guardian phone", rule: "phone_person" });
    const fGuardRel = createFormField({
      id: "reg-guard-rel",
      fieldName: "guardians.0.relationship_value",
      label: "Relationship",
      type: "select",
      options: [{ value: "", label: "Select relationship" }, ...(options.guardian_relationships || [])],
    });
    guardianBlock.appendChild(el("div", { class: "form-grid" }, [fGuardName, fGuardPhone, fGuardRel]));

    const fRefSource = createFormField({
      id: "reg-ref-source",
      fieldName: "referral_source_value",
      label: "Referral source",
      type: "select",
      value: prefill?.referral_source_value || "",
      options: [{ value: "", label: "Select referral source" }, ...(options.referral_sources || [])],
    });
    const fReferredBy = createFormField({ id: "reg-referred-by", fieldName: "referred_by", label: "Referred by", rule: "short_text" });

    const extras = buildPatientExtraFields("reg-x", prefill || {});

    // Optional allergies list
    const allergyRowsHost = el("div", { class: "stack-gap" });
    const allergyRows = [];

    function addAllergyRow() {
      const idx = allergyRows.length;
      const subIn = createInput({
        fieldName: `allergies.${idx}.substance`,
        rule: "short_text",
        placeholder: "Substance",
      });
      const reactIn = createInput({
        fieldName: `allergies.${idx}.reaction`,
        rule: "short_text",
        placeholder: "Reaction",
      });
      const sevSel = el(
        "select",
        { class: "form-control" },
        (options.allergy_severities || []).map((s) => el("option", { value: s.value, text: s.label }))
      );
      const rowObj = { subIn, reactIn, sevSel, node: null };
      const removeBtn = el("button", {
        type: "button",
        class: "btn-link",
        text: "Remove",
        onClick: () => {
          const i = allergyRows.indexOf(rowObj);
          if (i >= 0) allergyRows.splice(i, 1);
          rowObj.node.remove();
        },
      });
      rowObj.node = el("div", { class: "form-grid" }, [
        el("div", { class: "form-field" }, [subIn]),
        el("div", { class: "form-field" }, [reactIn]),
        sevSel,
        removeBtn,
      ]);
      allergyRows.push(rowObj);
      allergyRowsHost.appendChild(rowObj.node);
    }

    const cardIdentity = el("section", { class: "card stack-gap" }, [
      el("h2", { class: "section-heading", text: "Identity and guardian" }),
      childNoIdWrap,
      idFieldsWrap,
      guardianBlock,
      el("div", { class: "form-grid" }, [fRefSource, fReferredBy]),
      el("div", { class: "stack-gap" }, [
        el("div", { class: "inline-gap" }, [
          el("strong", { text: "Allergies (optional)" }),
          el("button", { type: "button", class: "btn-link", text: "Add allergy", onClick: addAllergyRow }),
        ]),
        allergyRowsHost,
      ]),
    ]);

    const dobInput = fDob.querySelector("#reg-dob");
    const ageInput = fAge.querySelector("#reg-age");
    const nameInput = fName.querySelector("#reg-name");
    const phoneInput = fPhone.querySelector("#reg-phone");
    const idTypeSelect = fIdType.querySelector("#reg-id-type");
    const idNumberInput = fIdNumber.querySelector("#reg-id-number");
    const guardNameInput = fGuardName.querySelector("#reg-guard-name");
    const guardPhoneInput = fGuardPhone.querySelector("#reg-guard-phone");
    const guardRelSelect = fGuardRel.querySelector("#reg-guard-rel");

    function syncIdRule() {
      const idTypeVal = idTypeSelect.value.trim().toLowerCase();
      if (childNoIdChk.checked || !idTypeVal) {
        applyRuleAttributes(idNumberInput, "short_text", { required: false });
        clearFieldError(idNumberInput);
        return;
      }
      const nextRule = idTypeVal === "aadhaar" ? "aadhaar" : "other_id";
      applyRuleAttributes(idNumberInput, nextRule, { required: true });
      const ruleObj = getValidationRule(nextRule);
      if (ruleObj) {
        idNumberInput.value = normalizeControlValue(idNumberInput.value, ruleObj);
      }
    }

    function updateDobFromAge() {
      const val = ageInput.value.trim();
      if (!val) {
        dobInput.value = "";
        syncMinorState();
        return;
      }
      const n = Number(val);
      const maxAge = getValidationRule("age_years")?.max ?? 120;
      if (!Number.isNaN(n) && n >= 0 && n <= maxAge) {
        const birthYear = new Date().getFullYear() - Math.floor(n);
        dobInput.value = `${birthYear}-01-01`;
      }
      syncMinorState();
    }

    function syncMinorState() {
      const age = calcAgeOnToday(dobInput.value);
      const isMinor = age !== null && age < 18;
      if (isMinor) {
        childNoIdWrap.classList.remove("hidden");
        guardianBlock.classList.remove("hidden");
        guardNameInput.required = true;
        guardPhoneInput.required = true;
        guardRelSelect.required = true;
      } else {
        childNoIdChk.checked = false;
        childNoIdWrap.classList.add("hidden");
        guardianBlock.classList.add("hidden");
        guardNameInput.required = false;
        guardPhoneInput.required = false;
        guardRelSelect.required = false;
      }
      if (childNoIdChk.checked && isMinor) {
        idFieldsWrap.classList.add("hidden");
        idTypeSelect.value = "";
        idNumberInput.value = "";
      } else {
        idFieldsWrap.classList.remove("hidden");
      }
      syncIdRule();
    }

    useAgeChk.addEventListener("change", () => {
      if (useAgeChk.checked) {
        fDob.classList.add("hidden");
        dobInput.required = false;
        fAge.classList.remove("hidden");
        ageInput.required = true;
        approxBadge.classList.remove("hidden");
        updateDobFromAge();
      } else {
        fAge.classList.add("hidden");
        ageInput.required = false;
        fDob.classList.remove("hidden");
        dobInput.required = true;
        approxBadge.classList.add("hidden");
        syncMinorState();
      }
    });

    ageInput.addEventListener("input", updateDobFromAge);
    dobInput.addEventListener("change", syncMinorState);
    childNoIdChk.addEventListener("change", syncMinorState);
    idTypeSelect.addEventListener("change", syncIdRule);
    syncIdRule();

    function collectPayload(confirmOverride = false) {
      const age = calcAgeOnToday(dobInput.value);
      const isMinor = age !== null && age < 18;
      const guardians = [];
      if (isMinor && (guardNameInput.value.trim() || guardPhoneInput.value.trim() || guardRelSelect.value)) {
        guardians.push({
          name: guardNameInput.value.trim(),
          phone: guardPhoneInput.value.trim(),
          relationship_value: guardRelSelect.value,
          is_primary: true,
        });
      }
      const allergies = [];
      for (const r of allergyRows) {
        const sub = r.subIn.value.trim();
        if (sub) {
          allergies.push({
            substance: sub,
            reaction: r.reactIn.value.trim() || null,
            severity: r.sevSel.value,
          });
        }
      }
      return {
        full_name: nameInput.value.trim(),
        date_of_birth: dobInput.value || null,
        dob_is_approximate: Boolean(useAgeChk.checked),
        sex: fSex.querySelector("#reg-sex").value,
        phone: phoneInput.value.trim(),
        address_line: fAddr.querySelector("#reg-addr").value.trim(),
        city: fCity.querySelector("#reg-city").value.trim(),
        state: fState.querySelector("#reg-state").value.trim() || null,
        pincode: fPincode.querySelector("#reg-pincode").value.trim() || null,
        id_type_value: childNoIdChk.checked ? null : (idTypeSelect.value || null),
        id_number: childNoIdChk.checked ? null : (idNumberInput.value.trim() || null),
        no_id_basis: isMinor && childNoIdChk.checked ? "child_with_guardian" : null,
        referral_source_value: fRefSource.querySelector("#reg-ref-source").value || null,
        referred_by: fReferredBy.querySelector("#reg-referred-by").value.trim() || null,
        ...extras.read(),
        guardians,
        allergies,
        confirm_not_duplicate: confirmOverride,
        enquiry_id: prefill?.enquiry_id || null,
      };
    }

    async function runBlurCheck() {
      const payload = collectPayload(false);
      if (!payload.phone && !payload.id_number) return;
      try {
        const res = await apiRequest("/api/patients/check-duplicate", {
          method: "POST",
          body: {
            full_name: payload.full_name || null,
            date_of_birth: payload.date_of_birth || null,
            phone: payload.phone || null,
            id_type_value: payload.id_type_value || null,
            id_number: payload.id_number || null,
            guardians: payload.guardians || [],
          },
        });
        const candidates = [];
        if (res.already_registered) candidates.push(res.already_registered);
        for (const p of res.possible_duplicates || []) {
          if (!candidates.some((c) => c.id === p.id)) candidates.push(p);
        }
        if (candidates.length === 0) {
          blurNotice.classList.add("hidden");
          clear(blurNotice);
          return;
        }
        clear(blurNotice);
        blurNotice.appendChild(el("strong", { text: "This patient may already be registered" }));
        for (const c of candidates) {
          blurNotice.appendChild(
            el("div", { class: "inline-gap" }, [
              el("span", {
                text: `${c.full_name} (${c.code}, ${c.age}y${c.dob_is_approximate ? " (approximate)" : ""} ${c.sex}, ${c.masked_phone})`,
              }),
              el("button", {
                type: "button",
                class: "btn-link",
                text: "Open patient",
                onClick: () => ctx.navigate({ view: "patient-record", patientId: c.id }),
              }),
            ])
          );
        }
        blurNotice.classList.remove("hidden");
      } catch (_err) {
        // Silent best-effort on blur
      }
    }

    phoneInput.addEventListener("blur", runBlurCheck);
    idNumberInput.addEventListener("blur", runBlurCheck);
    guardPhoneInput.addEventListener("blur", runBlurCheck);

    const saveBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Save patient" });
    const formEl = el("form", {
      class: "stack-gap single-col-form",
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        if (!validateForm(formEl, errorBox)) return;
        const payload = collectPayload(false);
        await submitPatient(payload);
      },
    }, [
      errorBox,
      blurNotice,
      cardWho,
      cardWhere,
      cardIdentity,
      el("section", { class: "card stack-gap" }, [el("h2", { class: "section-heading", text: "More details (optional)" }), extras.node]),
      el("div", { class: "inline-gap" }, [
        saveBtn,
        el("button", {
          type: "button",
          class: "btn-link",
          text: "Cancel",
          onClick: () => ctx.navigate({ view: "patients" }),
        }),
      ]),
    ]);

    async function submitPatient(payload) {
      saveBtn.disabled = true;
      try {
        const created = await apiRequest("/api/patients", { method: "POST", body: payload });
        showToast(`Registered ${created.full_name} (${created.code}).`);
        renderSuccessView(created);
      } catch (err) {
        if (err.code === "ALREADY_REGISTERED" && err.details?.patient) {
          renderAlreadyRegisteredView(err.details.patient);
          return;
        }
        if (err.code === "POSSIBLE_DUPLICATE" && Array.isArray(err.details?.candidates)) {
          renderPossibleDuplicateView(err.details.candidates, payload);
          return;
        }
        applyFormApiErrors(formEl, err, errorBox);
      } finally {
        saveBtn.disabled = false;
      }
    }

    function renderFormHolder() {
      clear(container);
      container.append(header, formEl);
    }

    function renderSuccessView(patient) {
      clear(container);
      container.append(
        el("div", { class: "page-header" }, [el("h1", { class: "page-title", text: "Patient registered" })]),
        el("div", { class: "single-col-form stack-gap" }, [
          el("div", { class: "success-box", text: "Patient record saved successfully." }),
          el("div", { class: "card stack-gap" }, [
            el("h2", { class: "section-heading", text: patient.full_name }),
            el("div", { text: `Code: ${patient.code}` }),
            el("div", {
              text: `Age / Sex: ${patient.age}y${patient.dob_is_approximate ? " (approximate)" : ""}, ${patient.sex}`,
            }),
            el("div", { text: `Phone: ${patient.phone}` }),
            el("div", { class: "inline-gap" }, [
              renderPrimaryPostSaveAction(patient, ctx),
              el("button", {
                type: "button",
                class: "btn-link",
                text: "Open patient",
                onClick: () => ctx.navigate({ view: "patient-record", patientId: patient.id }),
              }),
              el("button", {
                type: "button",
                class: "btn-link",
                text: "Register another",
                onClick: () => renderPatientRegisterScreen(container, ctx, null),
              }),
            ]),
          ]),
        ])
      );
      openRegistrationFeePrompt(ctx, { patient })
        .then((shown) => {
          if (shown) ctx.navigate({ view: "patient-record", patientId: patient.id });
        })
        .catch(() => {});
    }

    function renderAlreadyRegisteredView(existing) {
      clear(container);
      container.append(
        el("div", { class: "page-header" }, [el("h1", { class: "page-title", text: "Already registered" })]),
        el("div", { class: "single-col-form stack-gap" }, [
          el("div", { class: "notice-box", text: "This person is already registered. Nothing was saved." }),
          el("div", { class: "card stack-gap" }, [
            el("h2", { class: "section-heading", text: existing.full_name }),
            el("div", { text: `Code: ${existing.code}` }),
            el("div", {
              text: `Age / Sex: ${existing.age}y${existing.dob_is_approximate ? " (approximate)" : ""}, ${existing.sex}`,
            }),
            el("div", { text: `Phone: ${existing.masked_phone}` }),
            el("div", { class: "inline-gap" }, [
              el("button", {
                type: "button",
                class: "btn btn-primary",
                text: "Open patient",
                onClick: () => ctx.navigate({ view: "patient-record", patientId: existing.id }),
              }),
              el("button", {
                type: "button",
                class: "btn-link",
                text: "Back",
                onClick: renderFormHolder,
              }),
            ]),
          ]),
        ])
      );
    }

    function renderPossibleDuplicateView(candidates, pendingPayload) {
      clear(container);
      const confirmBtn = el("button", {
        type: "button",
        class: "btn btn-primary",
        text: "This is a different person, save",
        onClick: async () => {
          confirmBtn.disabled = true;
          try {
            const created = await apiRequest("/api/patients", {
              method: "POST",
              body: { ...pendingPayload, confirm_not_duplicate: true },
            });
            showToast(`Registered ${created.full_name} (${created.code}).`);
            renderSuccessView(created);
          } catch (err) {
            if (err.code === "ALREADY_REGISTERED" && err.details?.patient) {
              renderAlreadyRegisteredView(err.details.patient);
              return;
            }
            renderFormHolder();
            applyFormApiErrors(formEl, err, errorBox);
          } finally {
            confirmBtn.disabled = false;
          }
        },
      });

      container.append(
        el("div", { class: "page-header" }, [el("h1", { class: "page-title", text: "Possible duplicate" })]),
        el("div", { class: "single-col-form stack-gap" }, [
          el("div", {
            class: "notice-box",
            text: "A patient with the same phone number and a similar name already exists. Open an existing patient or confirm this is a different person.",
          }),
          el("div", { class: "card stack-gap" }, [
            ...candidates.map((c) =>
              el("div", { class: "record-item-row" }, [
                el("span", {
                  text: `${c.full_name} (${c.code}, ${c.age}y${c.dob_is_approximate ? " (approximate)" : ""} ${c.sex}, ${c.masked_phone})`,
                }),
                el("button", {
                  type: "button",
                  class: "btn-link",
                  text: "Open",
                  onClick: () => ctx.navigate({ view: "patient-record", patientId: c.id }),
                }),
              ])
            ),
            el("div", { class: "inline-gap" }, [
              confirmBtn,
              el("button", {
                type: "button",
                class: "btn-link",
                text: "Back",
                onClick: renderFormHolder,
              }),
            ]),
          ]),
        ])
      );
    }

    renderFormHolder();
  }

  init();
}
