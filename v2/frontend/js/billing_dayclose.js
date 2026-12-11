/**
 * Day close tab (B-4): expected collections by payment mode, counted amounts, differences, close and reopen.
 * Expected amounts and differences are worked out by the server; the screen only shows them.
 */
import { apiRequest } from "./api.js";
import { formatDay, kpiCard, moneyCell } from "./billing_ui.js";
import { rupeesText, withApprover } from "./billing_forms.js";
import { DAY_CLOSE_STATUS_LABELS, labelFor } from "./labels.js";
import { clear, createFormField, createTable, el, formatApiErrorMessage, formatMoney, hasPermission, openModal, renderError, renderLoading, showToast } from "./ui.js";
import { applyFormApiErrors, clearFormErrors, validateForm } from "./validate.js";

const REOPEN_APPROVAL = { codes: ["DAY_REOPEN_APPROVAL_REQUIRED"], title: "Approver needed", message: "Someone who can approve reopening a day must enter their username and password." };

function post(url, body) {
  return apiRequest(url, { method: "POST", body });
}

export function differenceCell(paise) {
  if (paise === 0) return el("span", { text: formatMoney(0) });
  return el("span", { class: paise < 0 ? "money-cell diff-neg" : "money-cell diff-pos", text: `${paise > 0 ? "+" : ""}${formatMoney(paise)}` });
}

function modeTable(rows, { withCounted }) {
  const columns = [
    { label: "Payment mode", render: (m) => m.label },
    { label: "Collected", render: (m) => moneyCell(m.collected_paise) },
    { label: "Refunds paid", render: (m) => moneyCell(m.refunds_paise) },
    { label: "Expenses paid", render: (m) => moneyCell(m.expense_paise) },
    { label: "Expected", render: (m) => moneyCell(m.expected_paise) },
  ];
  if (withCounted) {
    columns.push({ label: "Counted", render: (m) => moneyCell(m.counted_paise) }, { label: "Difference", render: (m) => differenceCell(m.difference_paise) });
  }
  return createTable({ columns, rows: rows.map((m) => ({ ...m, id: m.mode })), emptyText: "No payment modes." });
}

function openReopen(row, onDone) {
  const errorBox = el("div", { class: "error-box hidden" });
  const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
    el("p", { text: `Reopen ${formatDay(row.business_date)}? Payments, refunds and expense payments can then be recorded for that day again. It must be closed again afterwards.` }),
    errorBox,
    createFormField({ id: "ro-reason", fieldName: "reason", label: "Reason", type: "textarea", rule: "reason_500", required: true }),
    el("div", { class: "inline-gap" }, [el("button", { type: "submit", class: "btn btn-primary", text: "Reopen day" })]),
  ]);
  const modal = openModal({ title: "Reopen a closed day", body: form });
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    clearFormErrors(form, errorBox);
    if (!validateForm(form, errorBox)) return;
    const reason = form.querySelector("#ro-reason").value.trim();
    try {
      const done = await withApprover((approver) => post(`/api/day-close/${row.id}/reopen`, { reason, approver }), REOPEN_APPROVAL);
      if (!done) return;
      modal.close();
      showToast("The day is open again.");
      if (onDone) await onDone();
    } catch (err) {
      applyFormApiErrors(form, err, errorBox);
    }
  });
}

export function renderDayCloseTab(host, ctx) {
  const canClose = hasPermission(ctx, "billing.reconcile", "edit");
  const state = { date: ctx.dayCloseDate || "", opening: "" };
  const controlHost = el("div", { class: "toolbar-group" });
  const bodyHost = el("div", { class: "stack-gap" });
  const historyHost = el("div");
  clear(host);
  host.append(el("div", { class: "toolbar" }, [el("h2", { class: "section-heading", text: "Daily cash close" })]), controlHost, bodyHost, el("h3", { class: "section-heading", text: "Day close history" }), historyHost);

  function today() {
    const d = new Date();
    const pad = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  }
  if (!state.date) state.date = today();

  function drawControls() {
    clear(controlHost);
    const date = el("input", { type: "date", class: "form-control", id: "dc-date", value: state.date, "aria-label": "Business date" });
    controlHost.append(
      date,
      el("button", { type: "button", class: "btn btn-primary", text: "Show this day", onClick: () => { state.date = date.value || today(); state.opening = ""; ctx.dayCloseDate = state.date; loadDay(); } })
    );
  }

  async function loadDay() {
    renderLoading(bodyHost);
    try {
      const extra = state.opening ? `&opening_cash_rupees=${encodeURIComponent(state.opening)}` : "";
      const p = await apiRequest(`/api/day-close/preview?business_date=${state.date}${extra}`);
      drawDay(p);
    } catch (err) {
      renderError(bodyHost, formatApiErrorMessage(err, "Could not load the day."), loadDay);
    }
  }

  function drawDay(p) {
    clear(bodyHost);
    if (p.close && p.close.status === "closed") {
      const c = p.close;
      bodyHost.append(
        el("div", { class: "success-box", text: `${formatDay(c.business_date)} is closed (closed by ${c.closed_by || "-"}).` }),
        el("div", { class: "kpi-row" }, [
          kpiCard({ label: "Expected cash", value: formatMoney(c.expected_cash_paise), chip: "Ex" }),
          kpiCard({ label: "Counted cash", value: formatMoney(c.counted_cash_paise), chip: "Ct", tone: "kpi-chip-teal" }),
          kpiCard({ label: "Total difference", value: formatMoney(c.total_difference_paise), chip: "Df", tone: c.total_difference_paise === 0 ? "kpi-chip-teal" : "kpi-chip-warn" }),
        ]),
        modeTable(c.modes, { withCounted: true }),
        c.reason ? el("div", { class: "notice-box", text: `Reason for the difference: ${c.reason}` }) : null,
        el("div", { class: "inline-gap" }, [
          el("button", { type: "button", class: "btn", text: "Open report", onClick: () => ctx.navigate({ route: `#/billing/dayclose/${c.id}`, params: {} }) }),
          canClose ? el("button", { type: "button", class: "btn", text: "Reopen this day", onClick: () => openReopen(c, async () => { await loadDay(); await loadHistory(); }) }) : null,
        ])
      );
      return;
    }
    if (p.is_future) {
      bodyHost.appendChild(el("div", { class: "notice-box", text: "A day that has not happened yet cannot be closed." }));
      return;
    }
    if (p.close && p.close.status === "reopened") bodyHost.appendChild(el("div", { class: "notice-box", text: `This day was reopened (${p.close.reopen_reason}). Close it again when the entries are done.` }));
    for (const w of p.warnings) bodyHost.appendChild(el("div", { class: "notice-box", text: `${w.message} ${w.items.join(", ")}` }));
    bodyHost.append(
      el("div", { class: "kpi-row" }, [
        kpiCard({ label: "Collected", value: formatMoney(p.total_collected_paise), chip: "Co", tone: "kpi-chip-teal" }),
        kpiCard({ label: "Refunds paid", value: formatMoney(p.total_refunds_paise), chip: "Rf" }),
        kpiCard({ label: "Expenses paid", value: formatMoney(p.total_expense_paise), chip: "Ex" }),
        kpiCard({ label: "Expected cash in hand", value: formatMoney(p.expected_cash_paise), chip: "Rs", tone: "kpi-chip-warn" }),
      ]),
      modeTable(p.modes, { withCounted: false })
    );
    drawCountForm(p);
  }

  function drawCountForm(p) {
    const errorBox = el("div", { class: "error-box hidden" });
    const resultHost = el("div", { class: "stack-gap" });
    const reasonField = createFormField({ id: "dc-reason", fieldName: "reason", label: "Reason for the difference", type: "textarea", rule: "reason_500" });
    reasonField.classList.add("hidden");
    const opening = createFormField({ id: "dc-opening", fieldName: "opening_cash_rupees", label: "Opening cash in the drawer (Rs.)", rule: "money", value: rupeesText(p.opening_cash_paise), help: "Starts from the cash counted at the last close." });
    const fields = p.modes.map((m, i) => createFormField({ id: `dc-count-${i}`, fieldName: `counted.${m.mode}`, label: `Counted ${m.label} (Rs.)`, rule: "money", required: m.is_cash }));
    const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
      errorBox,
      el("h3", { class: "section-heading", text: "Counted amounts" }),
      el("div", { class: "form-grid" }, [opening, ...fields]),
      resultHost,
      reasonField,
      el("div", { class: "inline-gap" }, [
        el("button", { type: "button", class: "btn", text: "Update opening cash", onClick: () => { state.opening = form.querySelector("#dc-opening").value.trim(); loadDay(); } }),
        el("button", { type: "button", class: "btn", text: "Check differences", onClick: () => check() }),
        canClose ? el("button", { type: "submit", class: "btn btn-primary", text: "Close this day" }) : null,
      ]),
    ]);
    bodyHost.appendChild(form);

    function payload() {
      const counted = {};
      p.modes.forEach((m, i) => {
        const v = form.querySelector(`#dc-count-${i}`).value.trim();
        if (v) counted[m.mode] = v;
      });
      const body = { business_date: state.date, counted, opening_cash_rupees: form.querySelector("#dc-opening").value.trim() || null };
      const reason = form.querySelector("#dc-reason").value.trim();
      if (reason) body.reason = reason;
      return body;
    }

    async function check() {
      clearFormErrors(form, errorBox);
      if (!validateForm(form, errorBox)) return null;
      try {
        const r = await post("/api/day-close/check", payload());
        clear(resultHost);
        resultHost.append(modeTable(r.modes, { withCounted: true }), el("div", { class: "inline-gap" }, [el("strong", { text: "Total difference: " }), differenceCell(r.total_difference_paise)]));
        reasonField.classList.toggle("hidden", !r.reason_required);
        return r;
      } catch (err) {
        applyFormApiErrors(form, err, errorBox);
        return null;
      }
    }

    let busy = false;
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      if (busy) return;
      busy = true;
      try {
        const r = await check();
        if (!r) return;
        try {
          await post("/api/day-close", payload());
          showToast("The day is closed.");
          await loadDay();
          await loadHistory();
        } catch (err) {
          reasonField.classList.remove("hidden");
          applyFormApiErrors(form, err, errorBox);
        }
      } finally {
        busy = false;
      }
    });
  }

  async function loadHistory() {
    renderLoading(historyHost);
    try {
      const data = await apiRequest("/api/day-close");
      clear(historyHost);
      historyHost.append(
        el("div", { class: "inline-gap" }, ["csv", "xlsx"].map((f) => el("a", { class: "btn btn-sm", text: f === "csv" ? "Download CSV" : "Download Excel", href: `/api/exports/day_close?format=${f}` }))),
        createTable({
          columns: [
            { label: "Business date", render: (r) => formatDay(r.business_date) }, { label: "Status", render: (r) => labelFor(DAY_CLOSE_STATUS_LABELS, r.status) },
            { label: "Expected cash", render: (r) => moneyCell(r.expected_cash_paise) }, { label: "Counted cash", render: (r) => moneyCell(r.counted_cash_paise) },
            { label: "Total difference", render: (r) => differenceCell(r.total_difference_paise) }, { label: "Closed by", render: (r) => r.closed_by || "-" },
            { label: "", render: (r) => el("div", { class: "inline-gap" }, [
              el("button", { type: "button", class: "btn btn-sm", text: "Report", onClick: () => ctx.navigate({ route: `#/billing/dayclose/${r.id}`, params: {} }) }),
              canClose && r.status === "closed" ? el("button", { type: "button", class: "btn btn-sm", text: "Reopen", onClick: () => openReopen(r, async () => { await loadHistory(); await loadDay(); }) }) : null,
            ]) },
          ],
          rows: data.items, emptyText: "No day has been closed yet.",
        })
      );
    } catch (err) {
      renderError(historyHost, formatApiErrorMessage(err, "Could not load the history."), loadHistory);
    }
  }

  drawControls();
  loadDay();
  loadHistory();
}
