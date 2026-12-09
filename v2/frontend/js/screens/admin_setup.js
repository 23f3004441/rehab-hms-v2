import { apiRequest } from "../api.js";
import {
  clear,
  confirmDialog,
  createFormField,
  createInput,
  createTable,
  el,
  renderError,
  renderLoading,
  showToast,
} from "../ui.js";
import { applyFormApiErrors, clearFieldError, setFieldError, validateForm } from "../validate.js";

const GROUP_ORDER = ["Appointments", "Follow-ups", "Money rules", "Printing"];
const WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];

export function renderAdminSetupTab(container, ctx) {
  const canEdit = (ctx.me.permissions?.admin || "none") === "edit";
  const body = el("div", { class: "stack-gap" });
  clear(container);
  container.appendChild(body);

  let settings = [];
  let holidays = [];
  let autocorrect = [];

  function renderSettingControl(item, getters) {
    if (item.key === "refund_policy") {
      const modeVal = item.value?.mode || "partial";
      const pctVal = item.value?.partial_percent ?? 100;
      const fMode = createFormField({
        id: "set-refund-mode",
        fieldName: "refund_policy.mode",
        label: `${item.label} - mode`,
        type: "select",
        value: modeVal,
        options: [
          { value: "full", label: "Full refund" },
          { value: "partial", label: "Partial percentage" },
          { value: "none", label: "No refunds" },
        ],
        disabled: !canEdit,
      });
      const fPct = createFormField({
        id: "set-refund-pct",
        fieldName: "value.partial_percent",
        label: "Partial refund percent (0-100)",
        type: "number",
        rule: "percent_int",
        value: pctVal,
        disabled: !canEdit,
        help: item.help_text,
      });
      getters[item.key] = () => ({
        mode: fMode.querySelector("#set-refund-mode").value,
        partial_percent: Number(fPct.querySelector("#set-refund-pct").value),
      });
      return el("div", { class: "form-grid" }, [fMode, fPct]);
    }

    if (item.key === "centre_hours") {
      const hrs = item.value || {};
      const dayInputs = {};
      const grid = el("div", { class: "stack-gap" }, [
        el("div", { class: "centre-hours-row centre-hours-head" }, [
          el("div", { text: "Day" }),
          el("div", { text: "Opens" }),
          el("div", { text: "Closes" }),
          el("div", { text: "Closed" }),
        ]),
      ]);
      for (const day of WEEKDAYS) {
        const cur = hrs[day] || { open: null, close: null };
        const isClosed = !cur.open && !cur.close;
        const openIn = createInput({
          fieldName: `value.${day}.open`,
          rule: "time_hhmm",
          placeholder: "HH:MM",
          value: isClosed ? "" : cur.open || "",
          disabled: !canEdit || isClosed,
        });
        const closeIn = createInput({
          fieldName: `value.${day}.close`,
          rule: "time_hhmm",
          placeholder: "HH:MM",
          value: isClosed ? "" : cur.close || "",
          disabled: !canEdit || isClosed,
        });
        const closedChk = el("input", {
          type: "checkbox",
          checked: isClosed,
          disabled: !canEdit,
          "aria-label": `${day} closed`,
          onChange: () => {
            if (closedChk.checked) {
              openIn.value = "";
              closeIn.value = "";
              openIn.disabled = true;
              closeIn.disabled = true;
              clearFieldError(openIn);
              clearFieldError(closeIn);
            } else {
              openIn.disabled = !canEdit;
              closeIn.disabled = !canEdit;
            }
          },
        });
        dayInputs[day] = { openIn, closeIn, closedChk };
        grid.appendChild(
          el("div", { class: "centre-hours-row" }, [
            el("div", { text: day.charAt(0).toUpperCase() + day.slice(1) }),
            el("div", { class: "form-field" }, [openIn]),
            el("div", { class: "form-field" }, [closeIn]),
            el("label", { class: "checkbox-row" }, [closedChk, el("span", { text: "Closed" })]),
          ])
        );
      }
      getters[item.key] = () => {
        const result = {};
        for (const day of WEEKDAYS) {
          const d = dayInputs[day];
          if (d.closedChk.checked) {
            result[day] = { open: null, close: null };
          } else {
            result[day] = {
              open: d.openIn.value.trim() || null,
              close: d.closeIn.value.trim() || null,
            };
          }
        }
        return result;
      };
      getters._validateCentreHours = () => {
        let ok = true;
        for (const day of WEEKDAYS) {
          const { openIn, closeIn, closedChk } = dayInputs[day];
          if (closedChk.checked) continue;
          const op = openIn.value.trim();
          const cl = closeIn.value.trim();
          if (!op || !cl) {
            if (!op) setFieldError(openIn, "Enter opening time (HH:MM) or tick Closed.");
            if (!cl) setFieldError(closeIn, "Enter closing time (HH:MM) or tick Closed.");
            ok = false;
            continue;
          }
          if (cl <= op) {
            setFieldError(closeIn, "Closing time must be after opening time.");
            ok = false;
          }
        }
        return ok;
      };
      return el("div", { class: "form-field" }, [
        el("label", { text: item.label }),
        el("span", { class: "form-help", text: item.help_text }),
        grid,
      ]);
    }

    if (item.value_type === "list[int]") {
      const f = createFormField({
        id: `set-${item.key}`,
        fieldName: "value",
        label: item.label,
        rule: "short_text",
        value: Array.isArray(item.value) ? item.value.join(", ") : "",
        disabled: !canEdit,
        help: `${item.help_text} (comma-separated integers)`,
      });
      getters[item.key] = () =>
        f.querySelector(`#set-${item.key}`).value
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean)
          .map((s) => Number(s));
      return f;
    }

    if (item.value_type === "list[str]") {
      const f = createFormField({
        id: `set-${item.key}`,
        fieldName: "value",
        label: item.label,
        type: "textarea",
        rule: "long_text",
        value: Array.isArray(item.value) ? item.value.join("\n") : "",
        disabled: !canEdit,
        help: `${item.help_text} (one line per item)`,
      });
      getters[item.key] = () =>
        f.querySelector(`#set-${item.key}`).value
          .split("\n")
          .map((s) => s.trimEnd())
          .filter((s) => s.length > 0);
      return f;
    }

    if (item.value_type === "int" || item.value_type === "int|null") {
      const f = createFormField({
        id: `set-${item.key}`,
        fieldName: "value",
        label: item.label,
        type: "number",
        rule: item.value_type === "int|null" ? "positive_id" : "sort_order",
        value: item.value ?? "",
        disabled: !canEdit,
        help: item.help_text,
      });
      getters[item.key] = () => {
        const raw = f.querySelector(`#set-${item.key}`).value.trim();
        if (item.value_type === "int|null" && raw === "") return null;
        return Number(raw);
      };
      return f;
    }

    const f = createFormField({
      id: `set-${item.key}`,
      fieldName: "value",
      label: item.label,
      rule: "short_text",
      value: item.value ?? "",
      disabled: !canEdit,
      help: item.help_text,
    });
    getters[item.key] = () => f.querySelector(`#set-${item.key}`).value;
    return f;
  }

  function renderAll() {
    clear(body);

    for (const groupName of GROUP_ORDER) {
      const groupItems = settings.filter((s) => s.group === groupName);
      if (groupItems.length === 0) continue;
      const getters = {};
      const errorBox = el("div", { class: "error-box hidden" });
      const controls = groupItems.map((item) => renderSettingControl(item, getters));
      const saveBtn = canEdit
        ? el("button", {
            type: "submit",
            class: "btn btn-primary",
            text: "Save",
          })
        : null;

      const groupForm = el("form", {
        class: "card stack-gap",
        noValidate: true,
        onSubmit: async (ev) => {
          ev.preventDefault();
          if (!validateForm(groupForm, errorBox)) return;
          if (typeof getters._validateCentreHours === "function" && !getters._validateCentreHours()) {
            return;
          }
          if (saveBtn) saveBtn.disabled = true;
          try {
            for (const item of groupItems) {
              const newVal = getters[item.key]();
              await apiRequest(`/api/settings/${item.key}`, {
                method: "PUT",
                body: { value: newVal },
              });
            }
            showToast(`Saved ${groupName} settings.`);
            await loadAll();
          } catch (err) {
            applyFormApiErrors(groupForm, err, errorBox);
          } finally {
            if (saveBtn) saveBtn.disabled = false;
          }
        },
      }, [
        el("div", { class: "toolbar" }, [
          el("h2", { class: "section-heading", text: groupName }),
          saveBtn,
        ]),
        errorBox,
        ...controls,
      ]);

      body.appendChild(groupForm);
    }

    // Holidays section
    const holError = el("div", { class: "error-box hidden" });
    const holDate = createInput({
      type: "date",
      fieldName: "holiday_date",
      rule: "holiday_date",
      required: true,
      disabled: !canEdit,
    });
    const holName = createInput({
      type: "text",
      fieldName: "name",
      rule: "short_text",
      required: true,
      placeholder: "Holiday name",
      disabled: !canEdit,
    });
    const holForm = canEdit
      ? el("form", {
          noValidate: true,
          onSubmit: async (ev) => {
            ev.preventDefault();
            if (!validateForm(holForm, holError)) return;
            try {
              await apiRequest("/api/holidays", {
                method: "POST",
                body: { holiday_date: holDate.value, name: holName.value.trim() },
              });
              showToast("Holiday added.");
              await loadAll();
            } catch (err) {
              applyFormApiErrors(holForm, err, holError);
            }
          },
        }, [
          el("div", { class: "toolbar-group" }, [
            el("div", { class: "form-field" }, [holDate]),
            el("div", { class: "form-field" }, [holName]),
            el("button", { type: "submit", class: "btn btn-primary", text: "Add holiday" }),
          ]),
        ])
      : null;

    const holSection = el("section", { class: "card stack-gap" }, [
      el("h2", { class: "section-heading", text: "Branch holidays" }),
      holError,
      holForm,
      createTable({
        columns: [
          { label: "Date", key: "holiday_date" },
          { label: "Holiday", key: "name" },
          {
            label: "Action",
            render: (r) =>
              canEdit
                ? el("button", {
                    type: "button",
                    class: "btn btn-sm btn-danger",
                    text: "Remove",
                    onClick: async () => {
                      const res = await confirmDialog({
                        title: "Remove holiday",
                        message: `Remove holiday ${r.name} (${r.holiday_date})?`,
                        confirmLabel: "Remove",
                        danger: true,
                      });
                      if (!res.confirmed) return;
                      try {
                        await apiRequest(`/api/holidays/${r.id}`, { method: "DELETE" });
                        showToast("Holiday removed.");
                        await loadAll();
                      } catch (err) {
                        applyFormApiErrors(holSection, err, holError);
                      }
                    },
                  })
                : "-",
          },
        ],
        rows: holidays,
        emptyText: "No holidays configured for this branch.",
      }),
    ]);
    body.appendChild(holSection);

    // Autocorrect section
    const acError = el("div", { class: "error-box hidden" });
    const acTyped = createInput({
      type: "text",
      fieldName: "typed",
      rule: "autocorrect_typed",
      required: true,
      placeholder: "Typed shortcut (e.g. c/o)",
      disabled: !canEdit,
    });
    const acReplacement = createInput({
      type: "text",
      fieldName: "replacement",
      rule: "autocorrect_replacement",
      required: true,
      placeholder: "Replacement phrase",
      disabled: !canEdit,
    });
    const acForm = canEdit
      ? el("form", {
          noValidate: true,
          onSubmit: async (ev) => {
            ev.preventDefault();
            if (!validateForm(acForm, acError)) return;
            try {
              await apiRequest("/api/autocorrect", {
                method: "POST",
                body: { typed: acTyped.value.trim(), replacement: acReplacement.value.trim() },
              });
              showToast("Autocorrect entry added.");
              await loadAll();
            } catch (err) {
              applyFormApiErrors(acForm, err, acError);
            }
          },
        }, [
          el("div", { class: "toolbar-group" }, [
            el("div", { class: "form-field" }, [acTyped]),
            el("div", { class: "form-field" }, [acReplacement]),
            el("button", { type: "submit", class: "btn btn-primary", text: "Add shortcut" }),
          ]),
        ])
      : null;

    const acSection = el("section", { class: "card stack-gap" }, [
      el("h2", { class: "section-heading", text: "Clinical autocorrect shortcuts" }),
      acError,
      acForm,
      createTable({
        columns: [
          { label: "Typed", render: (r) => el("span", { class: "mono", text: r.typed }) },
          { label: "Replacement", key: "replacement" },
          {
            label: "Action",
            render: (r) =>
              canEdit
                ? el("button", {
                    type: "button",
                    class: "btn btn-sm btn-danger",
                    text: "Remove",
                    onClick: async () => {
                      try {
                        await apiRequest(`/api/autocorrect/${r.id}`, { method: "DELETE" });
                        showToast("Autocorrect entry removed.");
                        await loadAll();
                      } catch (err) {
                        applyFormApiErrors(acSection, err, acError);
                      }
                    },
                  })
                : "-",
          },
        ],
        rows: autocorrect,
        emptyText: "No autocorrect shortcuts configured yet.",
      }),
    ]);
    body.appendChild(acSection);
  }

  async function loadAll() {
    renderLoading(body, "Loading branch setup...");
    try {
      const [sRes, hRes, aRes] = await Promise.all([
        apiRequest("/api/settings"),
        apiRequest("/api/holidays"),
        apiRequest("/api/autocorrect"),
      ]);
      settings = sRes;
      holidays = hRes;
      autocorrect = aRes;
      renderAll();
    } catch (err) {
      renderError(body, err.message || "Failed to load setup.", loadAll);
    }
  }

  loadAll();
}
