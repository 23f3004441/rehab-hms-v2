import { apiRequest } from "../api.js";
import { clear, el, renderError, renderLoading } from "../ui.js";

function renderKeyValueList(title, obj) {
  const entries = obj && typeof obj === "object" ? Object.entries(obj) : [];
  if (entries.length === 0) {
    return el("div", { class: "soft-panel" }, [
      el("div", { class: "section-heading", text: title }),
      el("div", { class: "muted-text", text: "No data recorded." }),
    ]);
  }
  return el("div", { class: "soft-panel" }, [
    el("div", { class: "section-heading", text: title }),
    el(
      "ul",
      { class: "kv-list" },
      entries.map(([k, v]) => {
        const display = v === null || v === undefined ? "-" : typeof v === "object" ? JSON.stringify(v) : String(v);
        return el("li", {}, [
          el("strong", { text: `${k}: ` }),
          el("span", { text: display }),
        ]);
      })
    ),
  ]);
}

export function renderAdminAuditTab(container) {
  let page = 1;
  let expandedId = null;
  let staffList = [];
  let data = { items: [], total: 0, page: 1, page_size: 50 };

  const fFrom = el("input", { type: "date", class: "form-control" });
  const fTo = el("input", { type: "date", class: "form-control" });
  const fStaff = el("select", { class: "form-control" }, [el("option", { value: "", text: "All staff" })]);
  const fEntity = el("input", { type: "text", class: "form-control", placeholder: "Entity type (e.g. staff)" });
  const fPatient = el("input", { type: "number", class: "form-control", placeholder: "Patient ID" });
  const fAction = el("input", { type: "text", class: "form-control", placeholder: "Action" });
  const fQuery = el("input", { type: "search", class: "form-control", placeholder: "Free text search" });

  const tableArea = el("div");
  const pagerArea = el("div", { class: "toolbar" });

  function renderRows() {
    clear(tableArea);
    if (!data.items || data.items.length === 0) {
      tableArea.appendChild(el("div", { class: "card empty-state", text: "No audit entries match the current filters." }));
      return;
    }

    const tbody = el("tbody");
    for (const row of data.items) {
      const tr = el(
        "tr",
        {
          class: `clickable ${expandedId === row.id ? "selected" : ""}`,
          onClick: () => {
            expandedId = expandedId === row.id ? null : row.id;
            renderRows();
          },
        },
        [
          el("td", { class: "mono", text: new Date(row.at).toLocaleString() }),
          el("td", { text: row.staff_name || (row.staff_id ? `Staff #${row.staff_id}` : "System") }),
          el("td", { class: "mono", text: row.action }),
          el("td", { text: `${row.entity_type}${row.entity_id ? " #" + row.entity_id : ""}` }),
          el("td", { text: row.patient_id ? String(row.patient_id) : "-" }),
          el("td", { text: row.reason || "-" }),
        ]
      );
      tbody.appendChild(tr);

      if (expandedId === row.id) {
        tbody.appendChild(
          el("tr", {}, [
            el("td", { colspan: "6" }, [
              el("div", { class: "kv-grid" }, [
                renderKeyValueList("Before", row.before_json),
                renderKeyValueList("After", row.after_json),
              ]),
            ]),
          ])
        );
      }
    }

    tableArea.appendChild(
      el("div", { class: "table-wrap" }, [
        el("table", { class: "data-table" }, [
          el("thead", {}, [
            el("tr", {}, [
              el("th", { text: "Timestamp" }),
              el("th", { text: "Actor" }),
              el("th", { text: "Action" }),
              el("th", { text: "Entity" }),
              el("th", { text: "Patient" }),
              el("th", { text: "Reason" }),
            ]),
          ]),
          tbody,
        ]),
      ])
    );

    clear(pagerArea);
    const maxPage = Math.max(1, Math.ceil(data.total / data.page_size));
    pagerArea.appendChild(el("span", { class: "muted-text", text: `Showing page ${data.page} of ${maxPage} (${data.total} events)` }));
    pagerArea.appendChild(
      el("div", { class: "inline-gap" }, [
        el("button", {
          type: "button",
          class: "btn btn-sm",
          text: "Previous",
          disabled: page <= 1,
          onClick: () => {
            page -= 1;
            loadAudit();
          },
        }),
        el("button", {
          type: "button",
          class: "btn btn-sm",
          text: "Next",
          disabled: page >= maxPage,
          onClick: () => {
            page += 1;
            loadAudit();
          },
        }),
      ])
    );
  }

  async function loadAudit() {
    renderLoading(tableArea, "Loading audit log...");
    try {
      if (staffList.length === 0) {
        staffList = await apiRequest("/api/staff");
        clear(fStaff);
        fStaff.appendChild(el("option", { value: "", text: "All staff" }));
        for (const st of staffList) {
          fStaff.appendChild(el("option", { value: String(st.id), text: `${st.full_name} (${st.code})` }));
        }
      }

      const params = new URLSearchParams();
      params.set("page", String(page));
      params.set("page_size", "50");
      if (fFrom.value) params.set("date_from", fFrom.value);
      if (fTo.value) params.set("date_to", fTo.value);
      if (fStaff.value) params.set("staff_id", fStaff.value);
      if (fEntity.value.trim()) params.set("entity_type", fEntity.value.trim());
      if (fPatient.value.trim()) params.set("patient_id", fPatient.value.trim());
      if (fAction.value.trim()) params.set("action", fAction.value.trim());
      if (fQuery.value.trim()) params.set("q", fQuery.value.trim());

      data = await apiRequest(`/api/audit?${params.toString()}`);
      renderRows();
    } catch (err) {
      renderError(tableArea, err.message || "Failed to load audit log.", loadAudit);
    }
  }

  const filterForm = el("form", {
    class: "card stack-gap",
    onSubmit: (ev) => {
      ev.preventDefault();
      page = 1;
      expandedId = null;
      loadAudit();
    },
  }, [
    el("div", { class: "form-grid" }, [
      el("div", { class: "form-field" }, [el("label", { text: "From date" }), fFrom]),
      el("div", { class: "form-field" }, [el("label", { text: "To date" }), fTo]),
      el("div", { class: "form-field" }, [el("label", { text: "Staff" }), fStaff]),
      el("div", { class: "form-field" }, [el("label", { text: "Entity type" }), fEntity]),
      el("div", { class: "form-field" }, [el("label", { text: "Patient ID" }), fPatient]),
      el("div", { class: "form-field" }, [el("label", { text: "Action" }), fAction]),
      el("div", { class: "form-field" }, [el("label", { text: "Free text" }), fQuery]),
    ]),
    el("div", { class: "inline-gap" }, [
      el("button", { type: "submit", class: "btn btn-primary", text: "Apply filters" }),
      el("button", {
        type: "button",
        class: "btn",
        text: "Reset",
        onClick: () => {
          fFrom.value = "";
          fTo.value = "";
          fStaff.value = "";
          fEntity.value = "";
          fPatient.value = "";
          fAction.value = "";
          fQuery.value = "";
          page = 1;
          expandedId = null;
          loadAudit();
        },
      }),
    ]),
  ]);

  clear(container);
  container.appendChild(
    el("div", { class: "stack-gap" }, [
      el("div", { class: "muted-text", text: "Audit entries are append-only. Click any row to inspect before and after snapshots." }),
      filterForm,
      tableArea,
      pagerArea,
    ])
  );
  loadAudit();
}
