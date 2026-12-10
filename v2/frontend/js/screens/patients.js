import { apiRequest } from "../api.js";
import {
  clear,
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

function formatShortDate(isoStr) {
  if (!isoStr) return "-";
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return String(isoStr).slice(0, 10);
  return d.toISOString().slice(0, 10);
}

function formatDateTime(isoStr) {
  if (!isoStr) return "-";
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return String(isoStr);
  return d.toLocaleString();
}

export const screenMeta = {
  id: "Patients",
  sidebarGroup: "Patients",
  label: "Patients",
  route: "#/patients",
  permission: "patients.list",
  isDefaultForGroup: true,
};

export function render(container, ctx) {
  return renderPatientsScreen(container, ctx);
}

export function renderPatientsScreen(container, ctx) {
  const perms = ctx.me.permissions || {};
  const canList = ["view", "edit", "yes"].includes(perms["patients.list"] || "none");
  const canRegister = (perms["patients.register"] || "none") === "edit";

  if (!canList && canRegister) {
    ctx.navigate({ view: "patient-register", replace: true });
    return;
  }

  let activeTab = ctx.patientTab === "Enquiries" ? "Enquiries" : "Patients";
  let options = null;

  clear(container);
  const header = el("div", { class: "page-header" }, [
    el("h1", { class: "page-title", text: "Patients" }),
  ]);
  const tabBar = el("div", { class: "tab-bar" });
  const bodyHost = el("div");
  container.append(header, tabBar, bodyHost);

  async function ensureOptions() {
    if (options) return options;
    options = await apiRequest("/api/patients/options");
    return options;
  }

  function renderTabs() {
    clear(tabBar);
    for (const tabName of ["Patients", "Enquiries"]) {
      tabBar.appendChild(
        el("button", {
          type: "button",
          class: `tab-btn ${activeTab === tabName ? "active" : ""}`,
          text: tabName,
          onClick: () => {
            activeTab = tabName;
            ctx.patientTab = tabName;
            renderTabs();
            renderTabBody();
          },
        })
      );
    }
  }

  function renderTabBody() {
    if (activeTab === "Patients") {
      renderPatientsTab(bodyHost);
    } else {
      renderEnquiriesTab(bodyHost);
    }
  }

  function renderPatientsTab(host) {
    let q = "";
    let statusFilter = "";
    let notYetBooked = false;
    let page = 1;

    clear(host);
    const searchInput = createInput({
      type: "search",
      fieldName: "q",
      rule: "search_query",
      placeholder: "Search name, phone, PT code, or last ID digits",
      onKeydown: (ev) => {
        if (ev.key === "Enter") {
          if (!validateControl(searchInput)) return;
          q = searchInput.value.trim();
          page = 1;
          loadPatients();
        }
      },
    });
    const statusSelect = el("select", {
      class: "form-control",
      onChange: () => {
        statusFilter = statusSelect.value;
        page = 1;
        loadPatients();
      },
    }, [el("option", { value: "", text: "All statuses" })]);

    const nybChip = el("button", {
      type: "button",
      class: "chip-btn",
      text: "Registered, not yet booked (0)",
      onClick: () => {
        notYetBooked = !notYetBooked;
        nybChip.classList.toggle("active", notYetBooked);
        page = 1;
        loadPatients();
      },
    });

    const leftTools = el("div", { class: "toolbar-group" }, [
      el("div", { class: "form-field" }, [searchInput]),
      el("button", {
        type: "button",
        class: "btn",
        text: "Search",
        onClick: () => {
          if (!validateControl(searchInput)) return;
          q = searchInput.value.trim();
          page = 1;
          loadPatients();
        },
      }),
      statusSelect,
      nybChip,
    ]);

    const rightTools = el("div", { class: "toolbar-group" }, [
      canRegister
        ? el("button", {
            type: "button",
            class: "btn btn-primary",
            text: "Register patient",
            onClick: () => ctx.navigate({ view: "patient-register" }),
          })
        : null,
    ]);

    const toolbar = el("div", { class: "toolbar" }, [leftTools, rightTools]);
    const listArea = el("div");
    host.append(toolbar, listArea);

    async function loadPatients() {
      renderLoading(listArea, "Loading patients...");
      try {
        const opts = await ensureOptions();
        if (statusSelect.options.length === 1 && opts.patient_statuses) {
          for (const st of opts.patient_statuses) {
            statusSelect.appendChild(el("option", { value: st.value, text: st.label }));
          }
          statusSelect.value = statusFilter;
        }

        const params = new URLSearchParams();
        if (q) params.set("q", q);
        if (statusFilter) params.set("status", statusFilter);
        if (notYetBooked) params.set("not_yet_booked", "true");
        params.set("page", String(page));
        params.set("page_size", "25");

        const data = await apiRequest(`/api/patients?${params.toString()}`);
        nybChip.textContent = `Registered, not yet booked (${data.not_yet_booked_count})`;

        clear(listArea);
        if (!data.items || data.items.length === 0) {
          const isFiltered = Boolean(q || statusFilter || notYetBooked);
          renderEmpty(
            listArea,
            isFiltered
              ? "No patients match the current filters."
              : "No patients registered yet. Click Register patient to register the first patient."
          );
          return;
        }

        listArea.appendChild(
          createTable({
            columns: [
              { label: "Code", key: "code" },
              { label: "Name", key: "full_name" },
              {
                label: "Age / Sex",
                render: (r) => `${r.age}y${r.dob_is_approximate ? " (approximate)" : ""}, ${r.sex}`,
              },
              { label: "Phone", key: "masked_phone" },
              { label: "Registered", render: (r) => formatShortDate(r.registered_at) },
              {
                label: "Flags",
                render: (r) =>
                  el("div", { class: "inline-gap" }, [
                    el("span", {
                      class: `badge ${r.status === "active" ? "badge-active" : "badge-inactive"}`,
                      text: r.status,
                    }),
                    r.not_yet_booked ? el("span", { class: "badge badge-notice", text: "Not yet booked" }) : null,
                    r.has_severe_allergy ? el("span", { class: "badge badge-danger", text: "Severe allergy" }) : null,
                  ]),
              },
            ],
            rows: data.items,
            onRowClick: (row) => ctx.navigate({ view: "patient-record", patientId: row.id }),
          })
        );

        const totalPages = Math.max(1, Math.ceil(data.total / data.page_size));
        if (data.total > data.page_size || page > 1) {
          listArea.appendChild(
            el("div", { class: "pagination-bar" }, [
              el("span", { class: "muted-text", text: `Page ${data.page} of ${totalPages} (${data.total} patients)` }),
              el("div", { class: "inline-gap" }, [
                el("button", {
                  type: "button",
                  class: "btn btn-sm",
                  text: "Previous",
                  disabled: page <= 1,
                  onClick: () => {
                    page -= 1;
                    loadPatients();
                  },
                }),
                el("button", {
                  type: "button",
                  class: "btn btn-sm",
                  text: "Next",
                  disabled: page >= totalPages,
                  onClick: () => {
                    page += 1;
                    loadPatients();
                  },
                }),
              ]),
            ])
          );
        }
      } catch (err) {
        renderError(listArea, err.message || "Could not load patients.", loadPatients);
      }
    }

    loadPatients();
  }

  function renderEnquiriesTab(host) {
    let q = "";
    let statusFilter = "";
    let page = 1;

    clear(host);
    const searchInput = createInput({
      type: "search",
      fieldName: "q",
      rule: "search_query",
      placeholder: "Search enquiry code, name, or phone",
      onKeydown: (ev) => {
        if (ev.key === "Enter") {
          if (!validateControl(searchInput)) return;
          q = searchInput.value.trim();
          page = 1;
          loadEnquiries();
        }
      },
    });
    const statusSelect = el("select", {
      class: "form-control",
      onChange: () => {
        statusFilter = statusSelect.value;
        page = 1;
        loadEnquiries();
      },
    }, [el("option", { value: "", text: "All statuses" })]);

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
            loadEnquiries();
          },
        }),
        statusSelect,
      ]),
      el("div", { class: "toolbar-group" }, [
        canRegister
          ? el("button", {
              type: "button",
              class: "btn btn-primary",
              text: "Add enquiry",
              onClick: () => openAddEnquiryModal(),
            })
          : null,
      ]),
    ]);

    const listArea = el("div");
    host.append(toolbar, listArea);

    async function openAddEnquiryModal() {
      const opts = await ensureOptions();
      const errorBox = el("div", { class: "error-box hidden" });
      const fName = createFormField({ id: "enq-name", fieldName: "name", label: "Name", rule: "person_name", required: true });
      const fPhone = createFormField({ id: "enq-phone", fieldName: "phone", label: "Phone (10-digit mobile)", rule: "phone_person", required: true });
      const fSource = createFormField({
        id: "enq-source",
        fieldName: "source_value",
        label: "Source",
        type: "select",
        options: [{ value: "", label: "Select source" }, ...(opts.referral_sources || [])],
      });
      const fNeed = createFormField({ id: "enq-need", fieldName: "need", label: "Clinical need / query", type: "textarea", rule: "long_text" });
      const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Save enquiry" });

      const form = el("form", {
        noValidate: true,
        onSubmit: async (ev) => {
          ev.preventDefault();
          if (!validateForm(form, errorBox)) return;
          submitBtn.disabled = true;
          try {
            const created = await apiRequest("/api/enquiries", {
              method: "POST",
              body: {
                name: fName.querySelector("#enq-name").value.trim(),
                phone: fPhone.querySelector("#enq-phone").value.trim(),
                source_value: fSource.querySelector("#enq-source").value || null,
                need: fNeed.querySelector("#enq-need").value.trim() || null,
              },
            });
            modal.close();
            showToast(`Added enquiry ${created.code}.`);
            await loadEnquiries();
          } catch (err) {
            applyFormApiErrors(form, err, errorBox);
          } finally {
            submitBtn.disabled = false;
          }
        },
      }, [errorBox, fName, fPhone, fSource, fNeed, submitBtn]);

      const modal = openModal({ title: "Add enquiry", body: form });
    }

    async function openEnquiryDrawer(row) {
      const body = el("div", { class: "stack-gap" });
      let detail = null;
      const moreSlot = el("span");
      const drawer = openDrawer({
        title: `${row.code} - ${row.name}`,
        headerExtra: moreSlot,
        body,
      });

      async function loadDetail() {
        renderLoading(body, "Loading enquiry...");
        try {
          detail = await apiRequest(`/api/enquiries/${row.id}`);
          renderDetail();
        } catch (err) {
          renderError(body, err.message || "Could not load enquiry.", loadDetail);
        }
      }

      function renderDetail() {
        clear(body);
        clear(moreSlot);
        const isOpen = detail.status === "open" || detail.status === "follow_up";

        if (canRegister && isOpen) {
          const menu = createMoreMenu([
            {
              label: "Mark lost",
              danger: true,
              onClick: async () => {
                const res = await confirmDialog({
                  title: "Mark enquiry lost",
                  message: `Record why enquiry ${detail.code} was lost.`,
                  confirmLabel: "Mark lost",
                  danger: true,
                  requireReason: true,
                });
                if (!res.confirmed) return;
                try {
                  await apiRequest(`/api/enquiries/${detail.id}/lost`, {
                    method: "POST",
                    body: { reason: res.reason },
                  });
                  showToast("Enquiry marked lost.");
                  await loadDetail();
                  await loadEnquiries();
                } catch (err) {
                  showToast(err.message || "Could not mark enquiry lost.", "error");
                }
              },
            },
          ]);
          if (menu) moreSlot.appendChild(menu);
        }

        const infoCard = el("div", { class: "soft-panel stack-gap" }, [
          el("div", { class: "inline-gap" }, [
            el("span", { class: "badge badge-soft", text: detail.status.replace("_", " ") }),
            detail.source_value ? el("span", { class: "badge badge-soft", text: detail.source_value }) : null,
          ]),
          el("div", { text: `Phone: ${detail.phone}` }),
          detail.need ? el("div", { text: `Need: ${detail.need}` }) : null,
          detail.lost_reason ? el("div", { text: `Lost reason: ${detail.lost_reason}` }) : null,
          detail.converted_patient_id
            ? el("div", {}, [
                el("button", {
                  type: "button",
                  class: "btn-link",
                  text: `Open converted patient (${detail.converted_patient_code || detail.converted_patient_id})`,
                  onClick: () => {
                    drawer.close();
                    ctx.navigate({ view: "patient-record", patientId: detail.converted_patient_id });
                  },
                }),
              ])
            : null,
        ]);
        body.appendChild(infoCard);

        if (canRegister && isOpen) {
          body.appendChild(
            el("div", {}, [
              el("button", {
                type: "button",
                class: "btn btn-primary",
                text: "Convert to patient",
                onClick: () => {
                  drawer.close();
                  ctx.navigate({
                    view: "patient-register",
                    prefill: {
                      enquiry_id: detail.id,
                      enquiry_code: detail.code,
                      full_name: detail.name,
                      phone: detail.phone,
                      referral_source_value: detail.source_value || "",
                    },
                  });
                },
              }),
            ])
          );

          const noteError = el("div", { class: "error-box hidden" });
          const noteField = createFormField({
            id: "fu-note",
            fieldName: "note",
            label: "Add follow up",
            type: "textarea",
            rule: "long_text",
            required: true,
            placeholder: "Call summary or next step",
          });
          const addFuBtn = el("button", { type: "submit", class: "btn", text: "Save follow up" });
          const noteForm = el("form", {
            class: "card",
            noValidate: true,
            onSubmit: async (ev) => {
              ev.preventDefault();
              if (!validateForm(noteForm, noteError)) return;
              const noteText = noteField.querySelector("#fu-note").value.trim();
              addFuBtn.disabled = true;
              try {
                await apiRequest(`/api/enquiries/${detail.id}/followups`, {
                  method: "POST",
                  body: { note: noteText },
                });
                showToast("Follow-up saved.");
                await loadDetail();
                await loadEnquiries();
              } catch (err) {
                applyFormApiErrors(noteForm, err, noteError);
              } finally {
                addFuBtn.disabled = false;
              }
            },
          }, [noteError, noteField, addFuBtn]);
          body.appendChild(noteForm);
        }

        const fuSection = el("div", { class: "stack-gap" }, [
          el("h3", { class: "section-heading", text: `Follow-up notes (${detail.followups.length})` }),
        ]);
        if (detail.followups.length === 0) {
          fuSection.appendChild(el("div", { class: "muted-text", text: "No follow-up notes recorded yet." }));
        } else {
          for (const fu of detail.followups) {
            fuSection.appendChild(
              el("div", { class: "followup-item" }, [
                el("div", { class: "form-help", text: `${formatDateTime(fu.at)} - ${fu.by_staff_name || "Staff"}` }),
                el("div", { text: fu.note }),
              ])
            );
          }
        }
        body.appendChild(fuSection);
      }

      loadDetail();
    }

    async function loadEnquiries() {
      renderLoading(listArea, "Loading enquiries...");
      try {
        const opts = await ensureOptions();
        if (statusSelect.options.length === 1 && opts.enquiry_statuses) {
          for (const st of opts.enquiry_statuses) {
            statusSelect.appendChild(el("option", { value: st.value, text: st.label }));
          }
          statusSelect.value = statusFilter;
        }
        const params = new URLSearchParams();
        if (q) params.set("q", q);
        if (statusFilter) params.set("status", statusFilter);
        params.set("page", String(page));
        params.set("page_size", "25");

        const data = await apiRequest(`/api/enquiries?${params.toString()}`);
        clear(listArea);
        if (!data.items || data.items.length === 0) {
          renderEmpty(
            listArea,
            q || statusFilter
              ? "No enquiries match the current filters."
              : "No enquiries logged yet. Click Add enquiry to capture the first lead."
          );
          return;
        }

        listArea.appendChild(
          createTable({
            columns: [
              { label: "Code", key: "code" },
              { label: "Name", key: "name" },
              { label: "Phone", key: "phone" },
              { label: "Source", render: (r) => r.source_value || "-" },
              {
                label: "Status",
                render: (r) => el("span", { class: "badge badge-soft", text: r.status.replace("_", " ") }),
              },
              {
                label: "Last follow up",
                render: (r) => (r.last_followup_at ? `${formatShortDate(r.last_followup_at)} (${r.followup_count})` : "-"),
              },
            ],
            rows: data.items,
            onRowClick: openEnquiryDrawer,
          })
        );
      } catch (err) {
        renderError(listArea, err.message || "Could not load enquiries.", loadEnquiries);
      }
    }

    loadEnquiries();
  }

  renderTabs();
  renderTabBody();
}
