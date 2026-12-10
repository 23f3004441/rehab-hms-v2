import { apiRequest } from "../api.js";
import {
  clear,
  confirmDialog,
  createFormField,
  createMoreMenu,
  el,
  formatApiErrorMessage,
  openModal,
  renderError,
  renderLoading,
  showToast,
} from "../ui.js";
import { applyFormApiErrors, validateForm } from "../validate.js";

export function renderAdminRolesTab(container, ctx) {
  let roles = [];
  let catalogue = [];
  let selectedRoleId = null;
  const canEdit = (ctx.me.permissions?.admin || "none") === "edit";

  const leftList = el("div", { class: "split-list" });
  const rightPanel = el("div", { class: "card" });

  function openNewRoleModal() {
    const errorBox = el("div", { class: "error-box hidden" });
    const fName = createFormField({ id: "nr-name", fieldName: "name", label: "Role name", rule: "short_text", required: true });
    const fDesc = createFormField({ id: "nr-desc", fieldName: "description", label: "Description", type: "textarea", rule: "long_text" });
    const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Create role" });

    const form = el("form", {
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        if (!validateForm(form, errorBox)) return;
        const name = fName.querySelector("#nr-name").value.trim();
        submitBtn.disabled = true;
        try {
          const created = await apiRequest("/api/roles", {
            method: "POST",
            body: { name, description: fDesc.querySelector("#nr-desc").value.trim() || null },
          });
          modal.close();
          selectedRoleId = created.id;
          showToast(`Created role ${created.name}.`);
          await loadAll();
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        } finally {
          submitBtn.disabled = false;
        }
      },
    }, [errorBox, fName, fDesc, submitBtn]);

    const modal = openModal({ title: "Create custom role", body: form });
  }

  function openEditRoleModal(role) {
    const errorBox = el("div", { class: "error-box hidden" });
    const fName = createFormField({
      id: "er-name",
      fieldName: "name",
      label: "Role name",
      rule: "short_text",
      value: role.name,
      required: true,
      disabled: role.is_system,
      help: role.is_system ? "System roles cannot be renamed." : "",
    });
    const fDesc = createFormField({ id: "er-desc", fieldName: "description", label: "Description", type: "textarea", rule: "long_text", value: role.description || "" });
    const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Save role" });

    const form = el("form", {
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        if (!validateForm(form, errorBox)) return;
        submitBtn.disabled = true;
        try {
          await apiRequest(`/api/roles/${role.id}`, {
            method: "PATCH",
            body: {
              name: role.is_system ? undefined : fName.querySelector("#er-name").value.trim(),
              description: fDesc.querySelector("#er-desc").value.trim() || null,
            },
          });
          modal.close();
          showToast("Role updated.");
          await loadAll();
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        } finally {
          submitBtn.disabled = false;
        }
      },
    }, [errorBox, fName, fDesc, submitBtn]);

    const modal = openModal({ title: `Edit role: ${role.name}`, body: form });
  }

  function renderRoleList() {
    clear(leftList);
    if (roles.length === 0) {
      leftList.appendChild(el("div", { class: "empty-state", text: "No roles found." }));
      return;
    }
    for (const r of roles) {
      leftList.appendChild(
        el("button", {
          type: "button",
          class: `split-list-btn ${r.id === selectedRoleId ? "active" : ""}`,
          onClick: () => {
            selectedRoleId = r.id;
            renderRoleList();
            renderPermissionGrid();
          },
        }, [
          el("span", { text: r.name }),
          el("span", {
            class: `badge ${r.is_active ? "badge-active" : "badge-inactive"}`,
            text: r.is_active ? `${r.assigned_staff_count}` : "inactive",
          }),
        ])
      );
    }
  }

  function renderPermissionGrid() {
    clear(rightPanel);
    const role = roles.find((r) => r.id === selectedRoleId);
    if (!role) {
      rightPanel.appendChild(el("div", { class: "empty-state", text: "Select a role to view permissions." }));
      return;
    }

    const isAdminRole = role.name === "Admin";
    const readOnly = isAdminRole || !canEdit;
    const draft = { ...(role.permissions || {}) };
    const errorBox = el("div", { class: "error-box hidden" });

    const accessPerms = catalogue.filter((p) => p.kind === "access");
    const specialPerms = catalogue.filter((p) => p.kind === "approval" || p.kind === "scope");

    const accessRows = [];
    let currentArea = "";
    for (const perm of accessPerms) {
      if (perm.area !== currentArea) {
        currentArea = perm.area;
        accessRows.push(
          el("tr", {}, [
            el("td", { colspan: "4", class: "soft-panel", text: currentArea.toUpperCase() }),
          ])
        );
      }
      const cur = draft[perm.key] || "none";
      const radioName = `perm-${perm.key}`;
      const makeRadio = (lvl) =>
        el("input", {
          type: "radio",
          name: radioName,
          value: lvl,
          checked: cur === lvl,
          disabled: readOnly || (lvl === "edit" && perm.max_level === "view"),
          onChange: () => {
            if (lvl === "none") {
              delete draft[perm.key];
            } else {
              draft[perm.key] = lvl;
            }
          },
        });
      accessRows.push(
        el("tr", {}, [
          el("td", {}, [
            el("div", { text: perm.label }),
            el("div", { class: "form-help mono", text: perm.key }),
          ]),
          el("td", {}, [makeRadio("none")]),
          el("td", {}, [makeRadio("view")]),
          el("td", {}, [makeRadio("edit")]),
        ])
      );
    }

    const specialRows = specialPerms.map((perm) => {
      const checked = draft[perm.key] === "yes";
      return el("tr", {}, [
        el("td", {}, [
          el("div", { text: perm.label }),
          el("div", { class: "form-help mono", text: `${perm.kind}: ${perm.key}` }),
        ]),
        el("td", {}, [
          el("input", {
            type: "checkbox",
            checked,
            disabled: readOnly,
            onChange: (ev) => {
              if (ev.target.checked) {
                draft[perm.key] = "yes";
              } else {
                delete draft[perm.key];
              }
            },
          }),
        ]),
      ]);
    });

    const moreMenu = canEdit && !isAdminRole
      ? createMoreMenu([
          { label: "Edit details", onClick: () => openEditRoleModal(role) },
          role.is_active && !role.is_system
            ? {
                label: "Deactivate role",
                danger: true,
                onClick: async () => {
                  const res = await confirmDialog({
                    title: "Deactivate role",
                    message: `Deactivate role ${role.name}? Roles with assigned staff cannot be deactivated.`,
                    confirmLabel: "Deactivate",
                    danger: true,
                  });
                  if (!res.confirmed) return;
                  try {
                    await apiRequest(`/api/roles/${role.id}/deactivate`, { method: "POST" });
                    showToast("Role deactivated.");
                    await loadAll();
                  } catch (err) {
                    errorBox.textContent = formatApiErrorMessage(err, "Could not deactivate role.");
                    errorBox.classList.remove("hidden");
                  }
                },
              }
            : null,
          !role.is_active
            ? {
                label: "Reactivate role",
                onClick: async () => {
                  try {
                    await apiRequest(`/api/roles/${role.id}/reactivate`, { method: "POST" });
                    showToast("Role reactivated.");
                    await loadAll();
                  } catch (err) {
                    errorBox.textContent = formatApiErrorMessage(err, "Could not reactivate role.");
                    errorBox.classList.remove("hidden");
                  }
                },
              }
            : null,
        ])
      : null;

    const saveGridBtn = !readOnly
      ? el("button", {
          type: "button",
          class: "btn btn-sm",
          text: "Save permissions",
          onClick: async () => {
            errorBox.classList.add("hidden");
            const grants = catalogue.map((p) => ({
              permission_key: p.key,
              level: draft[p.key] || "none",
            }));
            try {
              await apiRequest(`/api/roles/${role.id}/permissions`, {
                method: "PUT",
                body: { grants },
              });
              showToast(`Saved permissions for ${role.name}.`);
              await loadAll();
            } catch (err) {
              errorBox.textContent = formatApiErrorMessage(err, "Failed to save permissions.");
              errorBox.classList.remove("hidden");
            }
          },
        })
      : null;

    rightPanel.appendChild(
      el("div", { class: "stack-gap" }, [
        el("div", { class: "toolbar" }, [
          el("div", {}, [
            el("h2", { class: "section-heading", text: role.name }),
            el("div", { class: "muted-text", text: role.description || "Editable default or custom role." }),
          ]),
          el("div", { class: "inline-gap" }, [saveGridBtn, moreMenu]),
        ]),
        errorBox,
        isAdminRole
          ? el("div", {
              class: "notice-box",
              text: "The Admin role always retains every access, approval, and scope permission. Its grid is read-only.",
            })
          : null,
        el("div", { class: "table-wrap" }, [
          el("table", { class: "data-table" }, [
            el("thead", {}, [
              el("tr", {}, [
                el("th", { text: "Access permission" }),
                el("th", { text: "None" }),
                el("th", { text: "View" }),
                el("th", { text: "Edit" }),
              ]),
            ]),
            el("tbody", {}, accessRows),
          ]),
        ]),
        el("div", { class: "table-wrap" }, [
          el("table", { class: "data-table" }, [
            el("thead", {}, [
              el("tr", {}, [
                el("th", { text: "Approvals & Scope switches" }),
                el("th", { text: "Allowed" }),
              ]),
            ]),
            el("tbody", {}, specialRows),
          ]),
        ]),
      ])
    );
  }

  async function loadAll() {
    renderLoading(rightPanel, "Loading roles and permissions...");
    try {
      const [rolesRes, permsRes] = await Promise.all([
        apiRequest("/api/roles"),
        apiRequest("/api/permissions"),
      ]);
      roles = rolesRes;
      catalogue = permsRes;
      if (selectedRoleId === null && roles.length > 0) {
        selectedRoleId = roles[0].id;
      }
      renderRoleList();
      renderPermissionGrid();
    } catch (err) {
      renderError(rightPanel, err.message || "Failed to load roles.", loadAll);
    }
  }

  clear(container);
  container.appendChild(
    el("div", { class: "stack-gap" }, [
      el("div", { class: "toolbar" }, [
        el("div", { class: "muted-text", text: "Editable default roles can be tuned per area; Admin is always full access." }),
        canEdit
          ? el("button", { type: "button", class: "btn btn-primary", text: "Add role", onClick: openNewRoleModal })
          : null,
      ]),
      el("div", { class: "split-layout" }, [leftList, rightPanel]),
    ])
  );
  loadAll();
}
