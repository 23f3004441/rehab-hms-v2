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
  formatApiErrorMessage,
  formatMoney,
  openDrawer,
  openModal,
  renderError,
  renderLoading,
  showToast,
} from "../ui.js";
import { applyFormApiErrors, validateControl, validateForm } from "../validate.js";
import { EMPLOYMENT_TYPE_LABELS, PAY_COMPONENT_KIND_LABELS, WEEKDAY_LABELS, optionsFromLabels } from "../labels.js";

function renderTempPasswordBanner(username, tempPassword) {
  return el("div", { class: "temp-password-box" }, [
    el("div", { class: "section-heading", text: `Temporary password for ${username}` }),
    el("div", { text: "Copy this password now. It will not be shown again." }),
    el("div", { class: "temp-password-value", text: tempPassword }),
    el("button", {
      type: "button",
      class: "btn btn-sm",
      text: "Copy password",
      onClick: async () => {
        try {
          await navigator.clipboard.writeText(tempPassword);
          showToast("Temporary password copied.");
        } catch (_err) {
          showToast("Select and copy the password box text.", "error");
        }
      },
    }),
  ]);
}

function buildCheckboxGroup(label, items, selectedIds, itemLabelFn) {
  const list = el(
    "div",
    { class: "checkbox-list" },
    items.map((item) =>
      el("label", { class: "checkbox-row" }, [
        el("input", { type: "checkbox", value: String(item.id), checked: selectedIds.includes(item.id) }),
        el("span", { text: itemLabelFn(item) }),
      ])
    )
  );
  return {
    node: el("div", { class: "form-field" }, [el("label", { text: label }), list]),
    getSelected: () =>
      Array.from(list.querySelectorAll("input[type='checkbox']:checked")).map((cb) => Number(cb.value)),
  };
}

function buildWeekdayGroup(selected, disabled) {
  const list = el(
    "div",
    { class: "checkbox-list" },
    Object.entries(WEEKDAY_LABELS).map(([key, label]) =>
      el("label", { class: "checkbox-row" }, [
        el("input", { type: "checkbox", value: key, checked: selected.includes(key), disabled }),
        el("span", { text: label }),
      ])
    )
  );
  return {
    node: el("div", { class: "form-field" }, [el("label", { text: "Weekly off days" }), list]),
    getSelected: () => Array.from(list.querySelectorAll("input[type='checkbox']:checked")).map((cb) => cb.value),
  };
}

function departmentOptions(departments) {
  return [{ value: "", label: "Not assigned" }].concat(departments);
}

function buildPayComponentsPanel(staffId, canEdit) {
  let lines = [];
  const body = el("div", { class: "stack-gap" });
  const msg = el("div", { class: "error-box hidden" });
  const totals = el("div", { class: "muted" });
  function draw() {
    clear(body);
    if (!lines.length) body.appendChild(el("div", { class: "muted", text: "No allowances or deductions set." }));
    lines.forEach((line, idx) => {
      const kind = el("select", { class: "form-control", disabled: !canEdit, onChange: (e) => { line.kind = e.target.value; } },
        optionsFromLabels(PAY_COMPONENT_KIND_LABELS).map((o) => el("option", { value: o.value, text: o.label, selected: o.value === line.kind })));
      const name = createInput({ fieldName: `components.${idx}.name`, rule: "short_text", placeholder: "Name (for example House rent)", value: line.name, disabled: !canEdit, onInput: (e) => { line.name = e.target.value; } });
      const amount = createInput({ fieldName: `components.${idx}.amount_rupees`, rule: "money", placeholder: "Amount (Rupees)", value: line.amount_rupees, disabled: !canEdit, onInput: (e) => { line.amount_rupees = e.target.value; } });
      const rem = canEdit ? el("button", { type: "button", class: "btn btn-sm btn-danger", text: "Remove", onClick: () => { lines.splice(idx, 1); draw(); } }) : null;
      body.appendChild(el("div", { class: "soft-panel stack-gap" }, [el("div", { class: "form-grid" }, [el("div", { class: "form-field" }, [kind]), el("div", { class: "form-field" }, [name]), el("div", { class: "form-field" }, [amount])]), rem]));
    });
  }
  async function load() {
    try {
      const res = await apiRequest(`/api/staff/${staffId}/pay-components`);
      lines = res.components.map((c) => ({ kind: c.kind, name: c.name, amount_rupees: c.amount_rupees }));
      totals.textContent = `Allowances total ${formatMoney(res.total_allowance_paise)}. Default deductions total ${formatMoney(res.total_deduction_paise)}.`;
      draw();
    } catch (err) {
      msg.textContent = formatApiErrorMessage(err, "Could not load allowances and deductions.");
      msg.classList.remove("hidden");
    }
  }
  const saveBtn = canEdit
    ? el("button", {
        type: "button",
        class: "btn btn-sm btn-primary",
        text: "Save allowances and deductions",
        onClick: async () => {
          if (lines.some((l) => !String(l.name).trim() || !String(l.amount_rupees).trim())) {
            msg.textContent = "Give every row a name and an amount, or remove the empty rows.";
            msg.classList.remove("hidden");
            return;
          }
          saveBtn.disabled = true;
          msg.classList.add("hidden");
          try {
            await apiRequest(`/api/staff/${staffId}/pay-components`, {
              method: "PUT",
              body: { components: lines.map((l) => ({ kind: l.kind, name: l.name.trim(), amount_rupees: String(l.amount_rupees).trim() })) },
            });
            showToast("Allowances and deductions saved.");
            await load();
          } catch (err) {
            msg.textContent = formatApiErrorMessage(err, "Could not save allowances and deductions.");
            msg.classList.remove("hidden");
          } finally {
            saveBtn.disabled = false;
          }
        },
      })
    : null;
  const addBtn = canEdit ? el("button", { type: "button", class: "btn btn-sm", text: "Add allowance or deduction", onClick: () => { lines.push({ kind: "allowance", name: "", amount_rupees: "" }); draw(); } }) : null;
  load();
  return el("div", { class: "stack-gap" }, [el("div", { class: "section-heading", text: "Allowances and default deductions" }), msg, body, totals, addBtn, saveBtn]);
}

export function renderAdminStaffTab(container, ctx) {
  let staffRows = [];
  let roles = [];
  let branches = [];
  let departments = [];
  let searchText = "";
  let statusFilter = "";
  let lastCreatedBanner = null;
  const canEdit = (ctx.me.permissions?.admin || "none") === "edit";

  const listContainer = el("div");
  const bannerSlot = el("div");

  function openAddStaffModal() {
    const errorBox = el("div", { class: "error-box hidden" });
    const fName = createFormField({ id: "st-name", fieldName: "full_name", label: "Full name", rule: "person_name", required: true });
    const fUser = createFormField({ id: "st-user", fieldName: "username", label: "Username", rule: "username", required: true });
    const fPhone = createFormField({ id: "st-phone", fieldName: "phone", label: "Phone", rule: "phone_person" });
    const fEmail = createFormField({ id: "st-email", fieldName: "email", label: "Email", type: "email", rule: "email" });
    const fDesig = createFormField({ id: "st-desig", fieldName: "designation", label: "Designation", rule: "short_text" });
    const fReg = createFormField({ id: "st-reg", fieldName: "registration_no", label: "Registration no.", rule: "registration_no" });
    const fDept = createFormField({ id: "st-dept", fieldName: "department_id", label: "Department", type: "select", value: "", options: departmentOptions(departments) });
    const fEmp = createFormField({ id: "st-emp", fieldName: "employment_type", label: "Employment type", type: "select", value: "", options: optionsFromLabels(EMPLOYMENT_TYPE_LABELS, { blank: "Not specified" }) });
    const offGroup = buildWeekdayGroup([], false);
    const roleGroup = buildCheckboxGroup("Roles", roles.filter((r) => r.is_active), [], (r) => r.name);
    const defaultBranchIds = branches.length > 0 ? [branches[0].id] : [];
    const branchGroup = buildCheckboxGroup("Branches", branches.filter((b) => b.is_active), defaultBranchIds, (b) => b.name);

    const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Create staff" });
    const form = el("form", {
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        if (!validateForm(form, errorBox)) return;
        const fullName = fName.querySelector("#st-name").value.trim();
        const username = fUser.querySelector("#st-user").value.trim();
        submitBtn.disabled = true;
        try {
          const res = await apiRequest("/api/staff", {
            method: "POST",
            body: {
              full_name: fullName,
              username,
              phone: fPhone.querySelector("#st-phone").value.trim() || null,
              email: fEmail.querySelector("#st-email").value.trim() || null,
              designation: fDesig.querySelector("#st-desig").value.trim() || null,
              registration_no: fReg.querySelector("#st-reg").value.trim() || null,
              department_id: fDept.querySelector("#st-dept").value ? Number(fDept.querySelector("#st-dept").value) : null,
              employment_type: fEmp.querySelector("#st-emp").value || null,
              weekly_off: offGroup.getSelected(),
              role_ids: roleGroup.getSelected(),
              branch_ids: branchGroup.getSelected(),
            },
          });
          modal.close();
          lastCreatedBanner = renderTempPasswordBanner(res.staff.username, res.temporary_password);
          clear(bannerSlot);
          bannerSlot.appendChild(lastCreatedBanner);
          showToast(`Created staff ${res.staff.code}.`);
          await loadData();
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        } finally {
          submitBtn.disabled = false;
        }
      },
    }, [errorBox, fName, fUser, fPhone, fEmail, fDesig, fReg, fDept, fEmp, offGroup.node, roleGroup.node, branchGroup.node, submitBtn]);

    const modal = openModal({ title: "Add staff member", body: form });
  }

  function openStaffDrawer(staff) {
    const errorBox = el("div", { class: "error-box hidden" });
    const bannerBox = el("div");
    const fName = createFormField({ id: "ed-name", fieldName: "full_name", label: "Full name", rule: "person_name", value: staff.full_name, required: true, disabled: !canEdit });
    const fPhone = createFormField({ id: "ed-phone", fieldName: "phone", label: "Phone", rule: "phone_person", value: staff.phone || "", disabled: !canEdit });
    const fEmail = createFormField({ id: "ed-email", fieldName: "email", label: "Email", type: "email", rule: "email", value: staff.email || "", disabled: !canEdit });
    const fDesig = createFormField({ id: "ed-desig", fieldName: "designation", label: "Designation", rule: "short_text", value: staff.designation || "", disabled: !canEdit });
    const fDept = createFormField({ id: "ed-dept", fieldName: "department_id", label: "Department", type: "select", value: staff.department_id ? String(staff.department_id) : "", options: departmentOptions(departments), disabled: !canEdit });
    const fEmp = createFormField({ id: "ed-emp", fieldName: "employment_type", label: "Employment type", type: "select", value: staff.employment_type || "", options: optionsFromLabels(EMPLOYMENT_TYPE_LABELS, { blank: "Not specified" }), disabled: !canEdit });
    const offGroup = buildWeekdayGroup(staff.weekly_off || [], !canEdit);
    const fReg = createFormField({ id: "ed-reg", fieldName: "registration_no", label: "Registration no.", rule: "registration_no", value: staff.registration_no || "", disabled: !canEdit });
    const roleGroup = buildCheckboxGroup(
      "Roles",
      roles.filter((r) => r.is_active || staff.roles.some((sr) => sr.id === r.id)),
      staff.roles.map((r) => r.id),
      (r) => r.name
    );
    const branchGroup = buildCheckboxGroup(
      "Branches",
      branches.filter((b) => b.is_active),
      staff.branches.map((b) => b.id),
      (b) => b.name
    );

    const saveBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Save changes" });
    const form = el("form", {
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        if (!validateForm(form, errorBox)) return;
        saveBtn.disabled = true;
        try {
          await apiRequest(`/api/staff/${staff.id}`, {
            method: "PATCH",
            body: {
              full_name: fName.querySelector("#ed-name").value.trim(),
              phone: fPhone.querySelector("#ed-phone").value.trim() || null,
              email: fEmail.querySelector("#ed-email").value.trim() || null,
              designation: fDesig.querySelector("#ed-desig").value.trim() || null,
              registration_no: fReg.querySelector("#ed-reg").value.trim() || null,
              department_id: fDept.querySelector("#ed-dept").value ? Number(fDept.querySelector("#ed-dept").value) : null,
              employment_type: fEmp.querySelector("#ed-emp").value || null,
              weekly_off: offGroup.getSelected(),
              role_ids: roleGroup.getSelected(),
              branch_ids: branchGroup.getSelected(),
            },
          });
          showToast("Staff updated.");
          closeDrawer();
          await loadData();
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        } finally {
          saveBtn.disabled = false;
        }
      },
    }, [
      errorBox,
      bannerBox,
      el("div", { class: "soft-panel form-field" }, [
        el("div", { text: `Code: ${staff.code} | Username: ${staff.username || "-"}` }),
        el("div", { class: "form-help", text: `Status: ${staff.status}${staff.deactivated_reason ? " (" + staff.deactivated_reason + ")" : ""}` }),
      ]),
      fName,
      fPhone,
      fEmail,
      fDesig,
      fReg,
      fDept,
      fEmp,
      offGroup.node,
      roleGroup.node,
      branchGroup.node,
      canEdit ? saveBtn : null,
      buildPayComponentsPanel(staff.id, canEdit),
    ]);

    const moreMenu = canEdit
      ? createMoreMenu([
          {
            label: "Reset password",
            onClick: async () => {
              const resConfirm = await confirmDialog({
                title: "Reset password",
                message: `Generate a new temporary password for ${staff.full_name}? All active sessions for this user will be revoked.`,
                confirmLabel: "Reset password",
              });
              if (!resConfirm.confirmed) return;
              try {
                const res = await apiRequest(`/api/staff/${staff.id}/reset-password`, { method: "POST" });
                clear(bannerBox);
                bannerBox.appendChild(renderTempPasswordBanner(staff.username || staff.code, res.temporary_password));
                showToast("Temporary password issued.");
              } catch (err) {
                errorBox.textContent = formatApiErrorMessage(err, "Password reset failed.");
                errorBox.classList.remove("hidden");
              }
            },
          },
          staff.status === "active"
            ? {
                label: "Deactivate staff",
                danger: true,
                onClick: async () => {
                  const resConfirm = await confirmDialog({
                    title: "Deactivate staff member",
                    message: `Deactivate ${staff.full_name} and revoke all active sessions?`,
                    confirmLabel: "Deactivate",
                    danger: true,
                    requireReason: true,
                  });
                  if (!resConfirm.confirmed) return;
                  try {
                    await apiRequest(`/api/staff/${staff.id}/deactivate`, {
                      method: "POST",
                      body: { reason: resConfirm.reason },
                    });
                    showToast("Staff deactivated.");
                    closeDrawer();
                    await loadData();
                  } catch (err) {
                    errorBox.textContent = formatApiErrorMessage(err, "Could not deactivate staff.");
                    errorBox.classList.remove("hidden");
                  }
                },
              }
            : {
                label: "Reactivate staff",
                onClick: async () => {
                  const resConfirm = await confirmDialog({
                    title: "Reactivate staff member",
                    message: `Reactivate ${staff.full_name}?`,
                    confirmLabel: "Reactivate",
                    requireReason: true,
                  });
                  if (!resConfirm.confirmed) return;
                  try {
                    await apiRequest(`/api/staff/${staff.id}/reactivate`, {
                      method: "POST",
                      body: { reason: resConfirm.reason },
                    });
                    showToast("Staff reactivated.");
                    closeDrawer();
                    await loadData();
                  } catch (err) {
                    errorBox.textContent = formatApiErrorMessage(err, "Could not reactivate staff.");
                    errorBox.classList.remove("hidden");
                  }
                },
              },
        ])
      : null;

    openDrawer({
      title: staff.full_name,
      headerExtra: moreMenu,
      body: form,
    });
  }

  function renderTable() {
    clear(listContainer);
    listContainer.appendChild(
      createTable({
        columns: [
          { label: "Code", key: "code", render: (r) => el("span", { class: "mono", text: r.code }) },
          { label: "Name", key: "full_name" },
          { label: "Username", key: "username" },
          { label: "Roles", render: (r) => (r.roles || []).map((x) => x.name).join(", ") || "-" },
          {
            label: "Status",
            render: (r) =>
              el("span", {
                class: `badge ${r.status === "active" ? "badge-active" : "badge-inactive"}`,
                text: r.status,
              }),
          },
        ],
        rows: staffRows,
        onRowClick: openStaffDrawer,
        emptyText: "No staff members match the current filters.",
      })
    );
  }

  async function loadData() {
    renderLoading(listContainer, "Loading staff...");
    try {
      const params = new URLSearchParams();
      if (searchText) params.set("q", searchText);
      if (statusFilter) params.set("status", statusFilter);
      const queryStr = params.toString() ? `?${params.toString()}` : "";
      const [staffRes, rolesRes, branchRes, optionsRes] = await Promise.all([
        apiRequest(`/api/staff${queryStr}`),
        apiRequest("/api/roles"),
        apiRequest("/api/branches"),
        apiRequest("/api/catalogues/db2b-options"),
      ]);
      departments = optionsRes.departments;
      staffRows = staffRes;
      roles = rolesRes;
      branches = branchRes;
      renderTable();
    } catch (err) {
      renderError(listContainer, err.message || "Failed to load staff list.", loadData);
    }
  }

  const searchInput = createInput({
    type: "search",
    fieldName: "q",
    rule: "search_query",
    placeholder: "Search name, code, username, phone",
    onInput: (ev) => {
      if (!validateControl(ev.target)) return;
      searchText = ev.target.value.trim();
      loadData();
    },
  });

  const statusSelect = el(
    "select",
    {
      class: "form-control",
      onChange: (ev) => {
        statusFilter = ev.target.value;
        loadData();
      },
    },
    [
      el("option", { value: "", text: "All statuses" }),
      el("option", { value: "active", text: "Active" }),
      el("option", { value: "inactive", text: "Inactive" }),
    ]
  );

  clear(container);
  container.appendChild(
    el("div", { class: "stack-gap" }, [
      bannerSlot,
      el("div", { class: "toolbar" }, [
        el("div", { class: "toolbar-group" }, [searchInput, statusSelect]),
        canEdit
          ? el("button", { type: "button", class: "btn btn-primary", text: "Add staff", onClick: openAddStaffModal })
          : null,
      ]),
      listContainer,
    ])
  );
  loadData();
}
