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

const TABS = ["Invoices", "Payments & Advances", "Patient Dues", "Refunds & Waivers", "Day Close"];

function formatDateTime(isoStr) {
  if (!isoStr) return "-";
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return String(isoStr);
  return d.toLocaleString();
}

function statusBadge(status) {
  const map = {
    issued: "badge-active",
    valid: "badge-active",
    approved: "badge-active",
    closed: "badge-active",
    draft: "badge-soft",
    open: "badge-soft",
    reopened: "badge-notice",
    void: "badge-inactive",
    reversed: "badge-inactive",
  };
  return el("span", {
    class: `badge ${map[status] || "badge-soft"}`,
    text: String(status || "-").replace("_", " "),
  });
}

function moneyText(rupeesStr) {
  return `Rs. ${rupeesStr ?? "0.00"}`;
}

export function openReceiptModal(receipt) {
  const letterhead = (receipt.letterhead_lines || []).map((line) =>
    el("div", { class: "receipt-letterhead-line", text: line })
  );

  const linesSection =
    receipt.lines && receipt.lines.length > 0
      ? createTable({
          columns: [
            { label: "Description", key: "description" },
            { label: "Qty", key: "qty" },
            { label: "Rate", render: (r) => moneyText(r.unit_price_rupees) },
            { label: "Tax", render: (r) => (r.tax_basis_points > 0 ? `${moneyText(r.tax_rupees)} (${(r.tax_basis_points / 100).toFixed(2)}%)` : "-") },
            { label: "Total", render: (r) => moneyText(r.line_total_rupees) },
          ],
          rows: receipt.lines,
        })
      : null;

  const allocSection =
    receipt.allocations && receipt.allocations.length > 0
      ? createTable({
          columns: [
            { label: "Applied to invoice", render: (r) => el("span", { class: "mono", text: r.invoice_code }) },
            { label: "Amount", render: (r) => moneyText(r.amount_rupees) },
          ],
          rows: receipt.allocations,
        })
      : null;

  const sheet = el("div", { class: "receipt-sheet stack-gap" }, [
    el("div", { class: "receipt-header" }, [
      el("div", { class: "stack-gap" }, [
        el("strong", { class: "receipt-org-name", text: receipt.branch_name }),
        receipt.branch_address ? el("div", { class: "form-help", text: receipt.branch_address }) : null,
        receipt.branch_phone || receipt.branch_email
          ? el("div", {
              class: "form-help",
              text: [receipt.branch_phone, receipt.branch_email].filter(Boolean).join(" | "),
            })
          : null,
        ...letterhead,
      ]),
      el("div", { class: "receipt-meta" }, [
        el("div", { class: "receipt-title", text: receipt.title }),
        el("div", {
          class: "mono",
          text: `${receipt.print_prefix ? `${receipt.print_prefix} ` : ""}${receipt.code}`,
        }),
        statusBadge(receipt.status),
      ]),
    ]),
    el("ul", { class: "kv-list" }, [
      el("li", {
        text: `Patient: ${receipt.patient_name}${receipt.patient_code ? ` (${receipt.patient_code})` : ""}`,
      }),
      receipt.patient_phone ? el("li", { text: `Phone: ${receipt.patient_phone}` }) : null,
      el("li", { text: `Date: ${formatDateTime(receipt.issued_at)}` }),
      receipt.business_date ? el("li", { text: `Business date: ${receipt.business_date}` }) : null,
      receipt.method_value ? el("li", { text: `Mode: ${receipt.method_value}` }) : null,
      receipt.reference ? el("li", { text: `Reference: ${receipt.reference}` }) : null,
      el("li", { text: `Amount: ${moneyText(receipt.amount_rupees)}` }),
      receipt.paid_rupees !== null && receipt.paid_rupees !== undefined
        ? el("li", { text: `Paid: ${moneyText(receipt.paid_rupees)} | Balance: ${moneyText(receipt.balance_rupees)}` })
        : null,
      receipt.reason ? el("li", { text: `Note / Reason: ${receipt.reason}` }) : null,
      el("li", { text: `Handled by: ${receipt.staff_name}` }),
    ]),
    linesSection,
    allocSection,
    receipt.receipt_footer
      ? el("div", { class: "receipt-footer muted-text", text: receipt.receipt_footer })
      : null,
    el("div", { class: "inline-gap receipt-actions-row" }, [
      el("button", {
        type: "button",
        class: "btn btn-primary",
        text: "Print receipt",
        onClick: () => window.print(),
      }),
    ]),
  ]);

  openModal({ title: `${receipt.title} (${receipt.code})`, body: sheet });
}

export function renderBillingScreen(container, ctx) {
  const perms = ctx.me.permissions || {};
  const canCollect = (perms["billing.collect"] || "none") === "edit";
  const canApproveRefund = (perms["approve.refund"] || "none") === "yes";
  const canApproveWaiver = (perms["approve.waive_dues"] || "none") === "yes";
  const canApproveReopen = (perms["approve.reopen_day"] || "none") === "yes";

  let activeTab = TABS.includes(ctx.billingTab) ? ctx.billingTab : "Invoices";
  let options = null;

  clear(container);
  const header = el("div", { class: "page-header" }, [
    el("h1", { class: "page-title", text: "Billing" }),
  ]);
  const tabBar = el("div", { class: "tab-bar", role: "tablist" });
  const tabHost = el("div");
  container.append(header, tabBar, tabHost);

  async function ensureOptions() {
    if (options) return options;
    options = await apiRequest("/api/billing/options");
    return options;
  }

  function renderTabs() {
    clear(tabBar);
    for (const tabName of TABS) {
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
            ctx.billingTab = tabName;
            renderTabs();
            renderBody();
          },
        })
      );
    }
  }

  function buildPatientPicker({ idPrefix, initialPatient = null, onSelect }) {
    let selectedPatient = initialPatient;
    const errorEl = el("div", { class: "field-error hidden", role: "alert" });
    const searchInput = createInput({
      id: `${idPrefix}-pt-search`,
      type: "search",
      rule: "search_query",
      placeholder: "Search patient by name, code, or phone...",
    });
    const resultsBox = el("div", { class: "stack-gap hidden" });
    const selectedBadge = el("div", { class: "soft-panel hidden" });

    function updateSelected(pt) {
      selectedPatient = pt;
      clear(resultsBox);
      resultsBox.classList.add("hidden");
      if (pt) {
        clear(selectedBadge);
        selectedBadge.classList.remove("hidden");
        selectedBadge.append(
          el("div", { class: "inline-gap" }, [
            el("strong", { text: `${pt.full_name} (${pt.patient_code || pt.code})` }),
            el("span", {
              class: "badge badge-soft",
              text: `Dues: ${moneyText(pt.dues_rupees)} | Adv: ${moneyText(pt.advance_held_rupees)}`,
            }),
            el("button", {
              type: "button",
              class: "btn btn-sm",
              text: "Change",
              onClick: () => updateSelected(null),
            }),
          ])
        );
      } else {
        selectedBadge.classList.add("hidden");
      }
      if (onSelect) onSelect(pt);
    }

    async function runSearch() {
      const q = searchInput.value.trim();
      if (!q) {
        clear(resultsBox);
        resultsBox.classList.add("hidden");
        return;
      }
      try {
        const list = await apiRequest(`/api/billing/patients/search?q=${encodeURIComponent(q)}`);
        clear(resultsBox);
        resultsBox.classList.remove("hidden");
        if (!list.length) {
          resultsBox.appendChild(el("div", { class: "muted-text", text: "No matching patients." }));
          return;
        }
        for (const row of list.slice(0, 6)) {
          resultsBox.appendChild(
            el("button", {
              type: "button",
              class: "split-list-btn",
              onClick: () => updateSelected(row),
            }, [
              el("span", { text: `${row.full_name} (${row.patient_code})` }),
              el("span", { class: "form-help", text: `Dues ${moneyText(row.dues_rupees)}` }),
            ])
          );
        }
      } catch (_err) {}
    }

    const searchBtn = el("button", { type: "button", class: "btn btn-sm", text: "Find", onClick: runSearch });
    searchInput.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        runSearch();
      }
    });

    const wrap = el("div", { class: "form-field" }, [
      el("label", { for: `${idPrefix}-pt-search`, text: "Patient *" }),
      el("div", { class: "inline-gap" }, [searchInput, searchBtn]),
      selectedBadge,
      resultsBox,
      errorEl,
    ]);

    if (initialPatient) {
      updateSelected(initialPatient);
    }

    return {
      element: wrap,
      getSelected: () => selectedPatient,
      setError: (msg) => {
        errorEl.textContent = msg || "";
        errorEl.classList.toggle("hidden", !msg);
      },
    };
  }

  async function openPaymentModal({ patient = null, invoice = null, defaultKind = "payment", onSaved = null } = {}) {
    const opts = await ensureOptions();
    const errorBox = el("div", { class: "error-box hidden" });
    let pickedPatient = patient;

    const picker = buildPatientPicker({
      idPrefix: "pay-modal",
      initialPatient: patient,
      onSelect: (pt) => {
        pickedPatient = pt;
        syncHint();
      },
    });

    const fKind = createFormField({
      id: "pay-kind",
      fieldName: "kind",
      label: "Receipt type",
      type: "select",
      value: defaultKind,
      required: true,
      options: [
        { value: "payment", label: "Payment against dues" },
        { value: "advance_deposit", label: "Advance deposit" },
      ],
    });
    const fMethod = createFormField({
      id: "pay-method",
      fieldName: "method_value",
      label: "Payment mode",
      type: "select",
      required: true,
      options: (opts.payment_methods || []).map((m) => ({ value: m.value, label: m.label })),
    });
    const defaultAmount = invoice ? invoice.balance_rupees : "";
    const fAmount = createFormField({
      id: "pay-amount",
      fieldName: "amount_rupees",
      label: "Amount (Rs.)",
      rule: "money_nonzero",
      value: defaultAmount,
      required: true,
    });
    const fRef = createFormField({
      id: "pay-ref",
      fieldName: "reference",
      label: "Reference / Transaction ID",
      rule: "short_text",
      placeholder: "Optional UPI / card / bank reference",
    });
    const todayIso = new Date().toISOString().slice(0, 10);
    const fDate = createFormField({
      id: "pay-bdate",
      fieldName: "business_date",
      label: "Business date",
      type: "date",
      rule: "due_date",
      value: todayIso,
      required: true,
    });
    const hintBox = el("div", { class: "form-help" });
    const kindSel = fKind.querySelector("#pay-kind");

    function syncHint() {
      if (!pickedPatient) {
        hintBox.textContent = "Select a patient to view outstanding dues.";
        return;
      }
      if (kindSel.value === "payment") {
        hintBox.textContent = `Current issued dues: ${moneyText(pickedPatient.dues_rupees)}. Excess must be recorded as an Advance deposit.`;
      } else {
        hintBox.textContent = `Current advance held: ${moneyText(pickedPatient.advance_held_rupees)}.`;
      }
    }
    kindSel.addEventListener("change", syncHint);
    syncHint();

    const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Record payment" });
    const form = el("form", {
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        picker.setError("");
        if (!pickedPatient) {
          picker.setError("Please select a patient.");
          return;
        }
        if (!validateForm(form, errorBox)) return;

        const kindVal = kindSel.value;
        const amountStr = fAmount.querySelector("#pay-amount").value.trim();
        const body = {
          patient_id: pickedPatient.patient_id || pickedPatient.id,
          kind: kindVal,
          method_value: fMethod.querySelector("#pay-method").value,
          amount_rupees: amountStr,
          reference: fRef.querySelector("#pay-ref").value.trim() || null,
          business_date: fDate.querySelector("#pay-bdate").value,
          auto_allocate: kindVal === "payment",
        };
        if (kindVal === "payment" && invoice) {
          body.allocations = [{ invoice_id: invoice.id, amount_rupees: amountStr }];
        }

        submitBtn.disabled = true;
        try {
          const created = await apiRequest("/api/billing/payments", { method: "POST", body });
          modal.close();
          showToast(`Recorded ${created.code}.`);
          if (onSaved) await onSaved(created);
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        } finally {
          submitBtn.disabled = false;
        }
      },
    }, [errorBox, picker.element, fKind, fMethod, fAmount, hintBox, fRef, fDate, submitBtn]);

    const modal = openModal({ title: invoice ? `Collect for ${invoice.code}` : "Record payment / advance", body: form });
  }

  async function openApplyAdvanceModal(patientId, invoice, onApplied) {
    const errorBox = el("div", { class: "error-box hidden" });
    const fAmt = createFormField({
      id: "adv-apply-amt",
      fieldName: "amount_rupees",
      label: `Amount to apply (Invoice balance: ${moneyText(invoice.balance_rupees)})`,
      rule: "money_nonzero",
      value: invoice.balance_rupees,
      required: true,
    });
    const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Apply advance" });
    const form = el("form", {
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        if (!validateForm(form, errorBox)) return;
        submitBtn.disabled = true;
        try {
          await apiRequest("/api/billing/advance/apply", {
            method: "POST",
            body: {
              patient_id: patientId,
              invoice_id: invoice.id,
              amount_rupees: fAmt.querySelector("#adv-apply-amt").value.trim(),
            },
          });
          modal.close();
          showToast("Advance credit applied.");
          if (onApplied) await onApplied();
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        } finally {
          submitBtn.disabled = false;
        }
      },
    }, [errorBox, fAmt, submitBtn]);
    const modal = openModal({ title: `Apply advance to ${invoice.code}`, body: form });
  }

  async function openCreateInvoiceModal(initialPatient = null, onCreated = null) {
    const opts = await ensureOptions();
    const errorBox = el("div", { class: "error-box hidden" });
    let pickedPatient = initialPatient;
    const picker = buildPatientPicker({
      idPrefix: "inv-new",
      initialPatient,
      onSelect: (pt) => {
        pickedPatient = pt;
      },
    });

    const fSrv = createFormField({
      id: "inv-srv",
      fieldName: "service_item_id",
      label: "Service item (optional)",
      type: "select",
      options: [
        { value: "", label: "Manual line item" },
        ...(opts.service_items || []).map((s) => ({
          value: String(s.id),
          label: `${s.name} (${moneyText(s.price_rupees)}${s.tax_enabled ? ` + ${(s.tax_basis_points / 100).toFixed(2)}% tax` : ""})`,
        })),
      ],
    });
    const fDesc = createFormField({
      id: "inv-desc",
      fieldName: "description",
      label: "Description",
      rule: "short_text",
      required: true,
    });
    const fQty = createFormField({
      id: "inv-qty",
      fieldName: "qty",
      label: "Qty",
      type: "number",
      value: "1",
      rule: "sessions_count",
      required: true,
    });
    const fPrice = createFormField({
      id: "inv-price",
      fieldName: "unit_price_rupees",
      label: "Unit price (Rs.)",
      rule: "money",
      required: true,
    });
    const fTax = createFormField({
      id: "inv-tax",
      fieldName: "tax_basis_points",
      label: "Tax (basis points, 0 = off)",
      type: "number",
      value: "0",
      rule: "tax_basis_points",
    });
    const fIssueNow = createFormField({
      id: "inv-issue-now",
      fieldName: "issue_now",
      label: "Issue invoice immediately",
      type: "checkbox",
      value: true,
    });

    const srvSel = fSrv.querySelector("#inv-srv");
    srvSel.addEventListener("change", () => {
      const srv = (opts.service_items || []).find((s) => String(s.id) === srvSel.value);
      if (srv) {
        fDesc.querySelector("#inv-desc").value = srv.name;
        fPrice.querySelector("#inv-price").value = srv.price_rupees;
        fTax.querySelector("#inv-tax").value = srv.tax_enabled ? String(srv.tax_basis_points) : "0";
      }
    });

    const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Create invoice" });
    const form = el("form", {
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        picker.setError("");
        if (!pickedPatient) {
          picker.setError("Please select a patient.");
          return;
        }
        if (!validateForm(form, errorBox)) return;
        const line = {
          service_item_id: srvSel.value ? Number(srvSel.value) : null,
          description: fDesc.querySelector("#inv-desc").value.trim(),
          qty: Number(fQty.querySelector("#inv-qty").value),
          unit_price_rupees: fPrice.querySelector("#inv-price").value.trim(),
          tax_basis_points: Number(fTax.querySelector("#inv-tax").value || "0"),
        };
        submitBtn.disabled = true;
        try {
          const created = await apiRequest("/api/billing/invoices", {
            method: "POST",
            body: {
              patient_id: pickedPatient.patient_id || pickedPatient.id,
              issue_now: fIssueNow.querySelector("#inv-issue-now").checked,
              lines: [line],
            },
          });
          modal.close();
          showToast(`Created ${created.code}.`);
          if (onCreated) await onCreated(created);
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        } finally {
          submitBtn.disabled = false;
        }
      },
    }, [errorBox, picker.element, fSrv, fDesc, el("div", { class: "form-grid" }, [fQty, fPrice, fTax]), fIssueNow, submitBtn]);

    const modal = openModal({ title: "New invoice", body: form });
  }

  async function openInvoiceDrawer(invoiceId, onUpdated) {
    const opts = await ensureOptions();
    const bodyHost = el("div", { class: "stack-gap" });
    const drawer = openDrawer({ title: "Invoice details", body: bodyHost });

    async function refresh() {
      renderLoading(bodyHost, "Loading invoice...");
      try {
        const inv = await apiRequest(`/api/billing/invoices/${invoiceId}`);
        renderDetail(inv);
      } catch (err) {
        renderError(bodyHost, err.message || "Could not load invoice.", refresh);
      }
    }

    function renderDetail(inv) {
      clear(bodyHost);

      const moreActions = [
        {
          label: "View / print receipt",
          onClick: async () => {
            const receipt = await apiRequest(`/api/billing/invoices/${inv.id}/receipt`);
            openReceiptModal(receipt);
          },
        },
        canCollect && inv.status !== "void" && inv.paid_paise === 0
          ? {
              label: "Void invoice",
              danger: true,
              onClick: async () => {
                const res = await confirmDialog({
                  title: `Void ${inv.code}`,
                  message: "Voiding cancels this invoice permanently. Enter a reason:",
                  confirmLabel: "Void invoice",
                  danger: true,
                  requireReason: true,
                });
                if (!res.confirmed) return;
                try {
                  await apiRequest(`/api/billing/invoices/${inv.id}/void`, {
                    method: "POST",
                    body: { reason: res.reason },
                  });
                  showToast("Invoice voided.");
                  await refresh();
                  if (onUpdated) await onUpdated();
                } catch (err) {
                  showToast(err.message || "Could not void invoice.", "error");
                }
              },
            }
          : null,
      ];

      const summaryCard = el("div", { class: "soft-panel stack-gap" }, [
        el("div", { class: "toolbar" }, [
          el("div", { class: "inline-gap" }, [
            el("strong", { class: "mono", text: inv.code }),
            statusBadge(inv.status),
          ]),
          createMoreMenu(moreActions),
        ]),
        el("div", {
          text: `Patient: ${inv.patient_name || inv.walk_in_name || "-"}${inv.patient_code ? ` (${inv.patient_code})` : ""}`,
        }),
        el("div", {
          class: "form-help",
          text: `Total: ${moneyText(inv.total_rupees)} | Paid: ${moneyText(inv.paid_rupees)} | Balance: ${moneyText(inv.balance_rupees)}`,
        }),
        inv.void_reason ? el("div", { class: "error-box", text: `Void reason: ${inv.void_reason}` }) : null,
      ]);

      const linesWrap = el("div", { class: "stack-gap" }, [
        el("h3", { class: "section-heading", text: "Line items" }),
        createTable({
          columns: [
            { label: "Description", key: "description" },
            { label: "Source", key: "source_type" },
            { label: "Qty", key: "qty" },
            { label: "Rate", render: (r) => moneyText(r.unit_price_rupees) },
            { label: "Tax", render: (r) => (r.tax_basis_points > 0 ? moneyText(r.tax_rupees) : "-") },
            { label: "Total", render: (r) => moneyText(r.line_total_rupees) },
            ...(canCollect && inv.status === "draft"
              ? [
                  {
                    label: "Action",
                    render: (r) =>
                      el("button", {
                        type: "button",
                        class: "btn btn-sm",
                        text: "Remove",
                        onClick: async () => {
                          try {
                            await apiRequest(`/api/billing/invoices/${inv.id}/lines/${r.id}`, { method: "DELETE" });
                            showToast("Line removed.");
                            await refresh();
                            if (onUpdated) await onUpdated();
                          } catch (err) {
                            showToast(err.message || "Could not remove line.", "error");
                          }
                        },
                      }),
                  },
                ]
              : []),
          ],
          rows: inv.lines || [],
          emptyText: "No lines added yet.",
        }),
      ]);

      bodyHost.append(summaryCard, linesWrap);

      if (canCollect && inv.status === "draft") {
        const errorBox = el("div", { class: "error-box hidden" });
        const fSrv = createFormField({
          id: "dl-srv",
          fieldName: "service_item_id",
          label: "Add from service catalogue",
          type: "select",
          options: [
            { value: "", label: "Manual item" },
            ...(opts.service_items || []).map((s) => ({
              value: String(s.id),
              label: `${s.name} (${moneyText(s.price_rupees)})`,
            })),
          ],
        });
        const fDesc = createFormField({ id: "dl-desc", fieldName: "description", label: "Description", rule: "short_text", required: true });
        const fQty = createFormField({ id: "dl-qty", fieldName: "qty", label: "Qty", type: "number", value: "1", rule: "sessions_count", required: true });
        const fPrice = createFormField({ id: "dl-price", fieldName: "unit_price_rupees", label: "Unit price (Rs.)", rule: "money", required: true });
        const fTax = createFormField({ id: "dl-tax", fieldName: "tax_basis_points", label: "Tax bps", type: "number", value: "0", rule: "tax_basis_points" });
        const srvSel = fSrv.querySelector("#dl-srv");
        srvSel.addEventListener("change", () => {
          const srv = (opts.service_items || []).find((s) => String(s.id) === srvSel.value);
          if (srv) {
            fDesc.querySelector("#dl-desc").value = srv.name;
            fPrice.querySelector("#dl-price").value = srv.price_rupees;
            fTax.querySelector("#dl-tax").value = srv.tax_enabled ? String(srv.tax_basis_points) : "0";
          }
        });
        const addBtn = el("button", { type: "submit", class: "btn", text: "Add line" });
        const addForm = el("form", {
          class: "card stack-gap",
          noValidate: true,
          onSubmit: async (ev) => {
            ev.preventDefault();
            if (!validateForm(addForm, errorBox)) return;
            addBtn.disabled = true;
            try {
              await apiRequest(`/api/billing/invoices/${inv.id}/lines`, {
                method: "POST",
                body: {
                  service_item_id: srvSel.value ? Number(srvSel.value) : null,
                  description: fDesc.querySelector("#dl-desc").value.trim(),
                  qty: Number(fQty.querySelector("#dl-qty").value),
                  unit_price_rupees: fPrice.querySelector("#dl-price").value.trim(),
                  tax_basis_points: Number(fTax.querySelector("#dl-tax").value || "0"),
                },
              });
              showToast("Line added.");
              await refresh();
              if (onUpdated) await onUpdated();
            } catch (err) {
              applyFormApiErrors(addForm, err, errorBox);
            } finally {
              addBtn.disabled = false;
            }
          },
        }, [el("h4", { class: "section-heading", text: "Add line item" }), errorBox, fSrv, fDesc, el("div", { class: "form-grid" }, [fQty, fPrice, fTax]), addBtn]);

        const issueBtn = el("button", {
          type: "button",
          class: "btn btn-primary",
          text: "Issue invoice",
          disabled: !inv.lines || inv.lines.length === 0,
          onClick: async () => {
            try {
              await apiRequest(`/api/billing/invoices/${inv.id}/issue`, { method: "POST" });
              showToast(`Issued ${inv.code}.`);
              await refresh();
              if (onUpdated) await onUpdated();
            } catch (err) {
              showToast(err.message || "Could not issue invoice.", "error");
            }
          },
        });
        bodyHost.append(addForm, el("div", { class: "inline-gap" }, [issueBtn]));
      }

      if (canCollect && inv.status === "issued" && inv.balance_paise > 0 && inv.patient_id) {
        bodyHost.appendChild(
          el("div", { class: "inline-gap" }, [
            el("button", {
              type: "button",
              class: "btn btn-primary",
              text: "Collect payment",
              onClick: async () => {
                const summary = await apiRequest(`/api/billing/patients/${inv.patient_id}/summary`);
                openPaymentModal({
                  patient: summary,
                  invoice: inv,
                  defaultKind: "payment",
                  onSaved: async () => {
                    await refresh();
                    if (onUpdated) await onUpdated();
                  },
                });
              },
            }),
            el("button", {
              type: "button",
              class: "btn",
              text: "Apply advance",
              onClick: () =>
                openApplyAdvanceModal(inv.patient_id, inv, async () => {
                  await refresh();
                  if (onUpdated) await onUpdated();
                }),
            }),
          ])
        );
      }

      if ((inv.allocations && inv.allocations.length > 0) || (inv.credit_applications && inv.credit_applications.length > 0)) {
        const rows = [
          ...(inv.allocations || []).map((a) => ({
            ref: a.payment_code,
            type: `${a.method_value} (${a.payment_status})`,
            amount: moneyText(a.amount_rupees),
          })),
          ...(inv.credit_applications || []).map((c) => ({
            ref: c.payment_code,
            type: "Advance applied",
            amount: moneyText(c.amount_rupees),
          })),
        ];
        bodyHost.appendChild(
          el("div", { class: "stack-gap" }, [
            el("h3", { class: "section-heading", text: "Payments & credits applied" }),
            createTable({
              columns: [
                { label: "Receipt", render: (r) => el("span", { class: "mono", text: r.ref }) },
                { label: "Type / Mode", key: "type" },
                { label: "Amount", key: "amount" },
              ],
              rows,
            }),
          ])
        );
      }
    }

    refresh();
    return drawer;
  }

  async function openPatientSummaryDrawer(patientId, onUpdated) {
    const opts = await ensureOptions();
    const bodyHost = el("div", { class: "stack-gap" });
    openDrawer({ title: "Patient billing account", body: bodyHost });

    async function refresh() {
      renderLoading(bodyHost, "Loading patient account...");
      try {
        const sum = await apiRequest(`/api/billing/patients/${patientId}/summary`);
        renderSummary(sum);
      } catch (err) {
        renderError(bodyHost, err.message || "Could not load patient billing summary.", refresh);
      }
    }

    function renderSummary(sum) {
      clear(bodyHost);
      const headerPanel = el("div", { class: "soft-panel stack-gap" }, [
        el("div", { class: "inline-gap" }, [
          el("strong", { text: sum.full_name }),
          el("span", { class: "badge badge-soft mono", text: sum.patient_code }),
          el("span", { class: "form-help", text: sum.masked_phone }),
        ]),
        el("div", { class: "form-grid" }, [
          el("div", { class: "card" }, [
            el("div", { class: "form-help", text: "Issued dues" }),
            el("strong", { text: moneyText(sum.dues_rupees) }),
          ]),
          el("div", { class: "card" }, [
            el("div", { class: "form-help", text: "Advance held" }),
            el("strong", { text: moneyText(sum.advance_held_rupees) }),
          ]),
          el("div", { class: "card" }, [
            el("div", { class: "form-help", text: "Waived" }),
            el("strong", { text: moneyText(sum.waived_rupees) }),
          ]),
          el("div", { class: "card" }, [
            el("div", { class: "form-help", text: "Net dues" }),
            el("strong", { text: moneyText(sum.net_dues_rupees) }),
          ]),
        ]),
      ]);

      const actionRow = el("div", { class: "inline-gap" });
      if (canCollect) {
        actionRow.appendChild(
          el("button", {
            type: "button",
            class: "btn btn-primary",
            text: sum.dues_paise > 0 ? "Collect payment" : "Record advance",
            onClick: () =>
              openPaymentModal({
                patient: sum,
                defaultKind: sum.dues_paise > 0 ? "payment" : "advance_deposit",
                onSaved: async () => {
                  await refresh();
                  if (onUpdated) await onUpdated();
                },
              }),
          })
        );
        if (!sum.registration_fee_billed && opts.registration_fee_item) {
          actionRow.appendChild(
            el("button", {
              type: "button",
              class: "btn",
              text: `Bill registration fee (${moneyText(opts.registration_fee_item.price_rupees)})`,
              onClick: async () => {
                try {
                  await apiRequest(`/api/billing/patients/${sum.patient_id}/registration-fee`, { method: "POST" });
                  showToast("Registration fee line added to draft invoice.");
                  await refresh();
                  if (onUpdated) await onUpdated();
                } catch (err) {
                  showToast(err.message || "Could not add registration fee.", "error");
                }
              },
            })
          );
        }
      }

      const moreMenu = createMoreMenu([
        canCollect
          ? {
              label: "New invoice",
              onClick: () =>
                openCreateInvoiceModal(sum, async () => {
                  await refresh();
                  if (onUpdated) await onUpdated();
                }),
            }
          : null,
        canApproveRefund && (sum.advance_held_paise > 0 || sum.payments.length > 0)
          ? {
              label: "Approve refund",
              onClick: () =>
                openRefundModal(sum, async () => {
                  await refresh();
                  if (onUpdated) await onUpdated();
                }),
            }
          : null,
        canApproveWaiver && sum.episodes.length > 0 && sum.net_dues_paise > 0
          ? {
              label: "Approve dues waiver",
              onClick: () =>
                openWaiverModal(sum, async () => {
                  await refresh();
                  if (onUpdated) await onUpdated();
                }),
            }
          : null,
      ]);
      if (moreMenu) actionRow.appendChild(moreMenu);

      bodyHost.append(
        headerPanel,
        actionRow,
        el("h3", { class: "section-heading", text: "Invoices" }),
        createTable({
          columns: [
            { label: "Code", render: (r) => el("span", { class: "mono", text: r.code }) },
            { label: "Status", render: (r) => statusBadge(r.status) },
            { label: "Total", render: (r) => moneyText(r.total_rupees) },
            { label: "Balance", render: (r) => moneyText(r.balance_rupees) },
          ],
          rows: sum.invoices || [],
          onRowClick: (r) => openInvoiceDrawer(r.id, refresh),
          emptyText: "No invoices yet.",
        }),
        el("h3", { class: "section-heading", text: "Payments & Advances" }),
        createTable({
          columns: [
            { label: "Receipt", render: (r) => el("span", { class: "mono", text: r.code }) },
            { label: "Type", key: "kind" },
            { label: "Mode", key: "method_value" },
            { label: "Amount", render: (r) => moneyText(r.amount_rupees) },
            { label: "Status", render: (r) => statusBadge(r.status) },
          ],
          rows: sum.payments || [],
          onRowClick: async (r) => {
            const receipt = await apiRequest(`/api/billing/payments/${r.id}/receipt`);
            openReceiptModal(receipt);
          },
          emptyText: "No payments recorded.",
        })
      );
    }

    refresh();
  }

  async function openRefundModal(initialPatient = null, onCreated = null) {
    const opts = await ensureOptions();
    const errorBox = el("div", { class: "error-box hidden" });
    let pickedPatient = initialPatient;
    let summary = null;

    const fTarget = createFormField({
      id: "rf-target",
      fieldName: "target",
      label: "Refund against",
      type: "select",
      required: true,
      options: [{ value: "", label: "Select payment or invoice" }],
    });

    async function loadPatientTargets(pt) {
      const sel = fTarget.querySelector("#rf-target");
      clear(sel);
      if (!pt) {
        sel.appendChild(el("option", { value: "", text: "Select patient first" }));
        return;
      }
      summary = await apiRequest(`/api/billing/patients/${pt.patient_id || pt.id}/summary`);
      const optionsList = [];
      for (const p of summary.payments || []) {
        if (p.status === "valid" && p.unallocated_paise > 0) {
          optionsList.push({
            value: `payment:${p.id}`,
            label: `${p.code} (${p.kind.replace("_", " ")}, unallocated ${moneyText(p.unallocated_rupees)})`,
          });
        }
      }
      for (const inv of summary.invoices || []) {
        if (inv.paid_paise > 0) {
          optionsList.push({
            value: `invoice:${inv.id}`,
            label: `${inv.code} (paid ${moneyText(inv.paid_rupees)})`,
          });
        }
      }
      if (!optionsList.length) {
        sel.appendChild(el("option", { value: "", text: "No refundable payments or paid invoices" }));
      } else {
        for (const o of optionsList) {
          sel.appendChild(el("option", { value: o.value, text: o.label }));
        }
      }
    }

    const picker = buildPatientPicker({
      idPrefix: "rf-new",
      initialPatient,
      onSelect: (pt) => {
        pickedPatient = pt;
        loadPatientTargets(pt);
      },
    });
    const fMethod = createFormField({
      id: "rf-method",
      fieldName: "method_value",
      label: "Refund mode",
      type: "select",
      required: true,
      options: (opts.payment_methods || []).map((m) => ({ value: m.value, label: m.label })),
    });
    const fAmt = createFormField({
      id: "rf-amt",
      fieldName: "amount_rupees",
      label: "Refund amount (Rs.)",
      rule: "money_nonzero",
      required: true,
    });
    const fReason = createFormField({
      id: "rf-reason",
      fieldName: "reason",
      label: "Reason",
      type: "textarea",
      rule: "reason_short",
      required: true,
    });

    const policy = opts.refund_policy || { mode: "partial", partial_percent: 100 };
    const policyLabel =
      policy.mode === "none"
        ? "Branch refund policy: Refunds disabled (none)."
        : policy.mode === "full"
          ? "Branch refund policy: Full refund allowed (100%)."
          : `Branch refund policy: Partial refund up to ${policy.partial_percent}%.`;

    const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Approve & issue refund" });
    const form = el("form", {
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        picker.setError("");
        if (!pickedPatient) {
          picker.setError("Please select a patient.");
          return;
        }
        if (!validateForm(form, errorBox)) return;
        const targetVal = fTarget.querySelector("#rf-target").value;
        if (!targetVal || !targetVal.includes(":")) {
          errorBox.textContent = "Select a payment or invoice to refund against.";
          errorBox.classList.remove("hidden");
          return;
        }
        const [kind, rawId] = targetVal.split(":");
        const body = {
          patient_id: pickedPatient.patient_id || pickedPatient.id,
          payment_id: kind === "payment" ? Number(rawId) : null,
          invoice_id: kind === "invoice" ? Number(rawId) : null,
          method_value: fMethod.querySelector("#rf-method").value,
          amount_rupees: fAmt.querySelector("#rf-amt").value.trim(),
          reason: fReason.querySelector("#rf-reason").value.trim(),
        };
        submitBtn.disabled = true;
        try {
          const created = await apiRequest("/api/billing/refunds", { method: "POST", body });
          modal.close();
          showToast(`Refund ${created.code} approved.`);
          if (onCreated) await onCreated(created);
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        } finally {
          submitBtn.disabled = false;
        }
      },
    }, [el("div", { class: "notice-box", text: policyLabel }), errorBox, picker.element, fTarget, fMethod, fAmt, fReason, submitBtn]);

    if (initialPatient) {
      loadPatientTargets(initialPatient);
    }
    const modal = openModal({ title: "Approve refund", body: form });
  }

  async function openWaiverModal(initialPatient = null, onCreated = null) {
    const errorBox = el("div", { class: "error-box hidden" });
    let pickedPatient = initialPatient;
    const fEp = createFormField({
      id: "wv-ep",
      fieldName: "episode_id",
      label: "Episode",
      type: "select",
      required: true,
      options: [{ value: "", label: "Select patient first" }],
    });

    async function loadEpisodes(pt) {
      const sel = fEp.querySelector("#wv-ep");
      clear(sel);
      if (!pt) {
        sel.appendChild(el("option", { value: "", text: "Select patient first" }));
        return;
      }
      const sum = await apiRequest(`/api/billing/patients/${pt.patient_id || pt.id}/summary`);
      if (!sum.episodes || !sum.episodes.length) {
        sel.appendChild(el("option", { value: "", text: "No episodes found for patient" }));
      } else {
        for (const ep of sum.episodes) {
          sel.appendChild(el("option", { value: String(ep.id), text: `${ep.code} - ${ep.title} (${ep.status})` }));
        }
      }
      const amtInput = fAmt.querySelector("#wv-amt");
      if (amtInput && !amtInput.value && sum.net_dues_paise > 0) {
        amtInput.value = sum.net_dues_rupees;
      }
    }

    const picker = buildPatientPicker({
      idPrefix: "wv-new",
      initialPatient,
      onSelect: (pt) => {
        pickedPatient = pt;
        loadEpisodes(pt);
      },
    });
    const fAmt = createFormField({
      id: "wv-amt",
      fieldName: "amount_rupees",
      label: "Waiver amount (Rs.)",
      rule: "money_nonzero",
      required: true,
    });
    const fReason = createFormField({
      id: "wv-reason",
      fieldName: "reason",
      label: "Reason",
      type: "textarea",
      rule: "reason_short",
      required: true,
    });
    const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Approve waiver" });
    const form = el("form", {
      noValidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        picker.setError("");
        if (!pickedPatient) {
          picker.setError("Please select a patient.");
          return;
        }
        if (!validateForm(form, errorBox)) return;
        const epVal = fEp.querySelector("#wv-ep").value;
        if (!epVal) {
          errorBox.textContent = "Select an episode for this waiver.";
          errorBox.classList.remove("hidden");
          return;
        }
        submitBtn.disabled = true;
        try {
          await apiRequest("/api/billing/waivers", {
            method: "POST",
            body: {
              episode_id: Number(epVal),
              amount_rupees: fAmt.querySelector("#wv-amt").value.trim(),
              reason: fReason.querySelector("#wv-reason").value.trim(),
            },
          });
          modal.close();
          showToast("Dues waiver approved.");
          if (onCreated) await onCreated();
        } catch (err) {
          applyFormApiErrors(form, err, errorBox);
        } finally {
          submitBtn.disabled = false;
        }
      },
    }, [errorBox, picker.element, fEp, fAmt, fReason, submitBtn]);

    if (initialPatient) {
      loadEpisodes(initialPatient);
    }
    const modal = openModal({ title: "Approve dues waiver", body: form });
  }

  // ---- Tab 1: Invoices ----
  function renderInvoicesTab(host) {
    let q = "";
    let statusFilter = "";
    let unpaidOnly = false;
    let page = 1;
    clear(host);

    const searchInput = createInput({
      type: "search",
      fieldName: "q",
      rule: "search_query",
      placeholder: "Search invoice code, patient name, or code",
      onKeydown: (ev) => {
        if (ev.key === "Enter") {
          if (!validateControl(searchInput)) return;
          q = searchInput.value.trim();
          page = 1;
          load();
        }
      },
    });
    const statusSel = el("select", {
      class: "form-control",
      onChange: () => {
        statusFilter = statusSel.value;
        page = 1;
        load();
      },
    }, [
      el("option", { value: "", text: "All statuses" }),
      el("option", { value: "draft", text: "Draft" }),
      el("option", { value: "issued", text: "Issued" }),
      el("option", { value: "void", text: "Void" }),
    ]);
    const unpaidChip = el("button", {
      type: "button",
      class: "chip-btn",
      text: "Unpaid only",
      onClick: () => {
        unpaidOnly = !unpaidOnly;
        unpaidChip.classList.toggle("active", unpaidOnly);
        page = 1;
        load();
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
            load();
          },
        }),
        statusSel,
        unpaidChip,
      ]),
      canCollect
        ? el("button", {
            type: "button",
            class: "btn btn-primary",
            text: "New invoice",
            onClick: () => openCreateInvoiceModal(null, () => load()),
          })
        : null,
    ]);
    const tableSlot = el("div");
    host.append(toolbar, tableSlot);

    async function load() {
      renderLoading(tableSlot, "Loading invoices...");
      try {
        const params = new URLSearchParams({ page: String(page), page_size: "25" });
        if (q) params.set("q", q);
        if (statusFilter) params.set("status", statusFilter);
        if (unpaidOnly) params.set("unpaid_only", "true");
        const res = await apiRequest(`/api/billing/invoices?${params.toString()}`);
        clear(tableSlot);
        tableSlot.appendChild(
          createTable({
            columns: [
              { label: "Code", render: (r) => el("span", { class: "mono", text: r.code }) },
              {
                label: "Patient",
                render: (r) =>
                  r.patient_name
                    ? `${r.patient_name} (${r.patient_code})`
                    : (r.walk_in_name || "-"),
              },
              { label: "Status", render: (r) => statusBadge(r.status) },
              { label: "Total", render: (r) => moneyText(r.total_rupees) },
              { label: "Paid", render: (r) => moneyText(r.paid_rupees) },
              { label: "Balance", render: (r) => moneyText(r.balance_rupees) },
              { label: "Created", render: (r) => formatDateTime(r.created_at) },
            ],
            rows: res.items || [],
            onRowClick: (r) => openInvoiceDrawer(r.id, load),
            emptyText: "No invoices match the current filter.",
          })
        );
      } catch (err) {
        renderError(tableSlot, err.message || "Could not load invoices.", load);
      }
    }

    load();
  }

  // ---- Tab 2: Payments & Advances ----
  function renderPaymentsTab(host) {
    let q = "";
    let kindFilter = "";
    let statusFilter = "";
    let page = 1;
    clear(host);

    const searchInput = createInput({
      type: "search",
      fieldName: "q",
      rule: "search_query",
      placeholder: "Search receipt code, reference, or patient",
      onKeydown: (ev) => {
        if (ev.key === "Enter") {
          if (!validateControl(searchInput)) return;
          q = searchInput.value.trim();
          page = 1;
          load();
        }
      },
    });
    const kindSel = el("select", {
      class: "form-control",
      onChange: () => {
        kindFilter = kindSel.value;
        page = 1;
        load();
      },
    }, [
      el("option", { value: "", text: "All types" }),
      el("option", { value: "payment", text: "Payments" }),
      el("option", { value: "advance_deposit", text: "Advance deposits" }),
    ]);
    const statusSel = el("select", {
      class: "form-control",
      onChange: () => {
        statusFilter = statusSel.value;
        page = 1;
        load();
      },
    }, [
      el("option", { value: "", text: "All statuses" }),
      el("option", { value: "valid", text: "Valid" }),
      el("option", { value: "reversed", text: "Reversed" }),
    ]);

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
            load();
          },
        }),
        kindSel,
        statusSel,
      ]),
      canCollect
        ? el("button", {
            type: "button",
            class: "btn btn-primary",
            text: "Record payment / advance",
            onClick: () => openPaymentModal({ onSaved: () => load() }),
          })
        : null,
    ]);
    const tableSlot = el("div");
    host.append(toolbar, tableSlot);

    async function load() {
      renderLoading(tableSlot, "Loading payments...");
      try {
        const params = new URLSearchParams({ page: String(page), page_size: "25" });
        if (q) params.set("q", q);
        if (kindFilter) params.set("kind", kindFilter);
        if (statusFilter) params.set("status", statusFilter);
        const res = await apiRequest(`/api/billing/payments?${params.toString()}`);
        clear(tableSlot);
        tableSlot.appendChild(
          createTable({
            columns: [
              { label: "Receipt", render: (r) => el("span", { class: "mono", text: r.code }) },
              { label: "Patient", render: (r) => `${r.patient_name} (${r.patient_code})` },
              { label: "Type", render: (r) => (r.kind === "advance_deposit" ? "Advance deposit" : "Payment") },
              { label: "Mode", key: "method_value" },
              { label: "Amount", render: (r) => moneyText(r.amount_rupees) },
              { label: "Unallocated", render: (r) => moneyText(r.unallocated_rupees) },
              { label: "Date", key: "business_date" },
              { label: "Status", render: (r) => statusBadge(r.status) },
              {
                label: "Actions",
                render: (r) =>
                  el("div", { class: "inline-gap" }, [
                    el("button", {
                      type: "button",
                      class: "btn btn-sm",
                      text: "Receipt",
                      onClick: async (ev) => {
                        ev.stopPropagation();
                        const receipt = await apiRequest(`/api/billing/payments/${r.id}/receipt`);
                        openReceiptModal(receipt);
                      },
                    }),
                    canCollect && r.status === "valid"
                      ? createMoreMenu([
                          {
                            label: "Reverse payment",
                            danger: true,
                            onClick: async () => {
                              const ans = await confirmDialog({
                                title: `Reverse ${r.code}`,
                                message: "Enter the reason for reversing this payment:",
                                confirmLabel: "Reverse payment",
                                danger: true,
                                requireReason: true,
                              });
                              if (!ans.confirmed) return;
                              try {
                                await apiRequest(`/api/billing/payments/${r.id}/reverse`, {
                                  method: "POST",
                                  body: { reason: ans.reason },
                                });
                                showToast("Payment reversed.");
                                await load();
                              } catch (err) {
                                showToast(err.message || "Could not reverse payment.", "error");
                              }
                            },
                          },
                        ])
                      : null,
                  ]),
              },
            ],
            rows: res.items || [],
            emptyText: "No payments or advance deposits recorded.",
          })
        );
      } catch (err) {
        renderError(tableSlot, err.message || "Could not load payments.", load);
      }
    }

    load();
  }

  // ---- Tab 3: Patient Dues ----
  function renderDuesTab(host) {
    let q = "";
    let duesOnly = true;
    clear(host);

    const searchInput = createInput({
      type: "search",
      fieldName: "q",
      rule: "search_query",
      placeholder: "Search patient name, code, or phone",
      onKeydown: (ev) => {
        if (ev.key === "Enter") {
          if (!validateControl(searchInput)) return;
          q = searchInput.value.trim();
          load();
        }
      },
    });
    const advChip = el("button", {
      type: "button",
      class: "chip-btn",
      text: "Include advance balances",
      onClick: () => {
        duesOnly = !duesOnly;
        advChip.classList.toggle("active", !duesOnly);
        load();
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
            load();
          },
        }),
        advChip,
      ]),
    ]);
    const tableSlot = el("div");
    host.append(toolbar, tableSlot);

    async function load() {
      renderLoading(tableSlot, "Loading patient dues...");
      try {
        const params = new URLSearchParams({ dues_only: String(duesOnly) });
        if (q) params.set("q", q);
        const res = await apiRequest(`/api/billing/dues?${params.toString()}`);
        clear(tableSlot);
        tableSlot.appendChild(
          createTable({
            columns: [
              { label: "Code", render: (r) => el("span", { class: "mono", text: r.patient_code }) },
              { label: "Patient", key: "full_name" },
              { label: "Phone", key: "masked_phone" },
              { label: "Issued dues", render: (r) => moneyText(r.dues_rupees) },
              { label: "Advance held", render: (r) => moneyText(r.advance_held_rupees) },
              { label: "Waived", render: (r) => moneyText(r.waived_rupees) },
              { label: "Net dues", render: (r) => moneyText(r.net_dues_rupees) },
              { label: "Open invoices", key: "open_invoice_count" },
            ],
            rows: res.items || [],
            onRowClick: (r) => openPatientSummaryDrawer(r.patient_id, load),
            emptyText: duesOnly ? "No patients currently have outstanding dues." : "No patient balances found.",
          })
        );
      } catch (err) {
        renderError(tableSlot, err.message || "Could not load patient dues.", load);
      }
    }

    load();
  }

  // ---- Tab 4: Refunds & Waivers ----
  function renderRefundsWaiversTab(host) {
    let subView = "refunds";
    clear(host);

    const policyBanner = el("div", { class: "notice-box hidden" });
    const subBar = el("div", { class: "toolbar" });
    const tableSlot = el("div");
    host.append(policyBanner, subBar, tableSlot);

    function renderSubBar() {
      clear(subBar);
      const toggleGroup = el("div", { class: "toolbar-group" }, [
        el("button", {
          type: "button",
          class: `chip-btn ${subView === "refunds" ? "active" : ""}`,
          text: "Refunds",
          onClick: () => {
            subView = "refunds";
            renderSubBar();
            load();
          },
        }),
        el("button", {
          type: "button",
          class: `chip-btn ${subView === "waivers" ? "active" : ""}`,
          text: "Dues waivers",
          onClick: () => {
            subView = "waivers";
            renderSubBar();
            load();
          },
        }),
      ]);

      let primaryBtn = null;
      if (subView === "refunds" && canApproveRefund) {
        primaryBtn = el("button", {
          type: "button",
          class: "btn btn-primary",
          text: "New refund",
          onClick: () => openRefundModal(null, () => load()),
        });
      } else if (subView === "waivers" && canApproveWaiver) {
        primaryBtn = el("button", {
          type: "button",
          class: "btn btn-primary",
          text: "New dues waiver",
          onClick: () => openWaiverModal(null, () => load()),
        });
      }
      subBar.append(toggleGroup, primaryBtn || el("span"));
    }

    async function load() {
      renderLoading(tableSlot, "Loading...");
      try {
        const opts = await ensureOptions();
        const pol = opts.refund_policy || { mode: "partial", partial_percent: 100 };
        policyBanner.classList.remove("hidden");
        policyBanner.textContent =
          pol.mode === "none"
            ? "Refund policy: Disabled (no refunds allowed)."
            : pol.mode === "full"
              ? "Refund policy: Full refund (up to 100%)."
              : `Refund policy: Partial refund (up to ${pol.partial_percent}%).`;

        if (subView === "refunds") {
          const res = await apiRequest("/api/billing/refunds");
          clear(tableSlot);
          tableSlot.appendChild(
            createTable({
              columns: [
                { label: "Code", render: (r) => el("span", { class: "mono", text: r.code }) },
                { label: "Patient", render: (r) => `${r.patient_name} (${r.patient_code})` },
                { label: "Source", render: (r) => r.payment_code || r.invoice_code || "-" },
                { label: "Mode", key: "method_value" },
                { label: "Amount", render: (r) => moneyText(r.amount_rupees) },
                { label: "Reason", key: "reason" },
                { label: "Approved by", key: "approved_by_staff_name" },
                { label: "Date", render: (r) => formatDateTime(r.refunded_at) },
                {
                  label: "Receipt",
                  render: (r) =>
                    el("button", {
                      type: "button",
                      class: "btn btn-sm",
                      text: "Receipt",
                      onClick: async () => {
                        const receipt = await apiRequest(`/api/billing/refunds/${r.id}/receipt`);
                        openReceiptModal(receipt);
                      },
                    }),
                },
              ],
              rows: res.items || [],
              emptyText: "No refunds recorded.",
            })
          );
        } else {
          const res = await apiRequest("/api/billing/waivers");
          clear(tableSlot);
          tableSlot.appendChild(
            createTable({
              columns: [
                { label: "Episode", render: (r) => el("span", { class: "mono", text: r.episode_code }) },
                { label: "Patient", render: (r) => `${r.patient_name} (${r.patient_code})` },
                { label: "Amount", render: (r) => moneyText(r.amount_rupees) },
                { label: "Reason", key: "reason" },
                { label: "Approved by", key: "approved_by_staff_name" },
                { label: "Date", render: (r) => formatDateTime(r.at) },
              ],
              rows: res.items || [],
              emptyText: "No dues waivers recorded.",
            })
          );
        }
      } catch (err) {
        renderError(tableSlot, err.message || "Could not load records.", load);
      }
    }

    renderSubBar();
    load();
  }

  // ---- Tab 5: Day Close ----
  function renderDayCloseTab(host) {
    let selectedDate = new Date().toISOString().slice(0, 10);
    clear(host);

    const dateInput = createInput({
      id: "dc-date",
      type: "date",
      rule: "due_date",
      value: selectedDate,
      onChange: () => {
        if (dateInput.value) {
          selectedDate = dateInput.value;
          load();
        }
      },
    });

    const toolbar = el("div", { class: "toolbar" }, [
      el("div", { class: "toolbar-group" }, [
        el("label", { for: "dc-date", text: "Business date" }),
        dateInput,
      ]),
    ]);
    const contentSlot = el("div", { class: "stack-gap" });
    host.append(toolbar, contentSlot);

    async function load() {
      renderLoading(contentSlot, "Loading day close summary...");
      try {
        const data = await apiRequest(`/api/billing/day-close?business_date=${encodeURIComponent(selectedDate)}`);
        clear(contentSlot);

        const statusRow = el("div", { class: "card toolbar" }, [
          el("div", { class: "inline-gap" }, [
            el("strong", { text: `Date: ${data.business_date}` }),
            statusBadge(data.status),
            data.record
              ? el("span", {
                  class: "form-help",
                  text: `Closed by ${data.record.closed_by_staff_name} | Counted: ${moneyText(data.record.counted_cash_rupees)} | Variance: ${moneyText(data.record.variance_rupees)}`,
                })
              : null,
          ]),
          data.status === "closed" && canApproveReopen && data.record
            ? createMoreMenu([
                {
                  label: "Reopen closed day",
                  danger: true,
                  onClick: async () => {
                    const ans = await confirmDialog({
                      title: `Reopen ${data.business_date}`,
                      message: "Reopening allows receipts and refunds for this date again. Previous close figures stay in the audit log.",
                      confirmLabel: "Reopen day",
                      danger: true,
                      requireReason: true,
                      reasonRule: "reason_long",
                    });
                    if (!ans.confirmed) return;
                    try {
                      await apiRequest(`/api/billing/day-close/${data.record.id}/reopen`, {
                        method: "POST",
                        body: { reason: ans.reason },
                      });
                      showToast("Business date reopened.");
                      await load();
                    } catch (err) {
                      showToast(err.message || "Could not reopen day.", "error");
                    }
                  },
                },
              ])
            : null,
        ]);

        const kpis = el("div", { class: "form-grid" }, [
          el("div", { class: "card" }, [
            el("div", { class: "form-help", text: "Expected cash in drawer" }),
            el("strong", { text: moneyText(data.expected_cash_rupees) }),
          ]),
          el("div", { class: "card" }, [
            el("div", { class: "form-help", text: "Total collected (all modes)" }),
            el("strong", { text: moneyText(data.total_collected_rupees) }),
          ]),
          el("div", { class: "card" }, [
            el("div", { class: "form-help", text: "Total refunded" }),
            el("strong", { text: moneyText(data.total_refunded_rupees) }),
          ]),
        ]);

        const modesTable = createTable({
          columns: [
            { label: "Mode", key: "method_value" },
            { label: "Payments", key: "payment_count" },
            { label: "Collected", render: (r) => moneyText(r.collected_rupees) },
            { label: "Refunds", key: "refund_count" },
            { label: "Refunded", render: (r) => moneyText(r.refunded_rupees) },
            { label: "Net", render: (r) => moneyText(r.net_rupees) },
          ],
          rows: data.mode_totals || [],
          emptyText: "No payment modes configured.",
        });

        contentSlot.append(statusRow, kpis, modesTable);

        if (data.status !== "closed" && canCollect) {
          const errorBox = el("div", { class: "error-box hidden" });
          const fCounted = createFormField({
            id: "dc-counted",
            fieldName: "counted_cash_rupees",
            label: `Counted cash (Rs.) (Expected: ${moneyText(data.expected_cash_rupees)})`,
            rule: "money",
            value: data.expected_cash_rupees,
            required: true,
          });
          const varianceText = el("div", { class: "form-help", text: "Variance: Rs. 0.00" });
          const fVarReason = createFormField({
            id: "dc-var-reason",
            fieldName: "variance_reason",
            label: "Variance reason (required if counted differs from expected)",
            type: "textarea",
            rule: "reason_short",
          });
          const countedCtrl = fCounted.querySelector("#dc-counted");
          const updateVariancePreview = () => {
            const raw = Number(countedCtrl.value);
            if (!Number.isFinite(raw)) {
              varianceText.textContent = "Variance: -";
              return;
            }
            const countedPaise = Math.round(raw * 100);
            const diff = countedPaise - data.expected_cash_paise;
            const sign = diff < 0 ? "-" : "";
            const absPaise = Math.abs(diff);
            const whole = Math.floor(absPaise / 100);
            const frac = String(absPaise % 100).padStart(2, "0");
            varianceText.textContent = `Variance: ${sign}Rs. ${whole}.${frac}`;
          };
          countedCtrl.addEventListener("input", updateVariancePreview);
          updateVariancePreview();

          const closeBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Close day" });
          const closeForm = el("form", {
            class: "card stack-gap single-col-form",
            noValidate: true,
            onSubmit: async (ev) => {
              ev.preventDefault();
              if (!validateForm(closeForm, errorBox)) return;
              closeBtn.disabled = true;
              try {
                await apiRequest("/api/billing/day-close", {
                  method: "POST",
                  body: {
                    business_date: data.business_date,
                    counted_cash_rupees: countedCtrl.value.trim(),
                    variance_reason: fVarReason.querySelector("#dc-var-reason").value.trim() || null,
                  },
                });
                showToast(`Closed ${data.business_date}.`);
                await load();
              } catch (err) {
                applyFormApiErrors(closeForm, err, errorBox);
              } finally {
                closeBtn.disabled = false;
              }
            },
          }, [el("h3", { class: "section-heading", text: "Cash count & day close" }), errorBox, fCounted, varianceText, fVarReason, closeBtn]);
          contentSlot.appendChild(closeForm);
        }

        contentSlot.append(
          el("h3", { class: "section-heading", text: "Recent day close history" }),
          createTable({
            columns: [
              { label: "Date", key: "business_date" },
              { label: "Status", render: (r) => statusBadge(r.status) },
              { label: "Expected cash", render: (r) => moneyText(r.expected_cash_rupees) },
              { label: "Counted cash", render: (r) => moneyText(r.counted_cash_rupees) },
              { label: "Variance", render: (r) => moneyText(r.variance_rupees) },
              { label: "Closed by", key: "closed_by_staff_name" },
            ],
            rows: data.history || [],
            emptyText: "No closed days recorded yet.",
          })
        );
      } catch (err) {
        renderError(contentSlot, err.message || "Could not load day close.", load);
      }
    }

    load();
  }

  function renderBody() {
    if (activeTab === "Invoices") {
      renderInvoicesTab(tabHost);
    } else if (activeTab === "Payments & Advances") {
      renderPaymentsTab(tabHost);
    } else if (activeTab === "Patient Dues") {
      renderDuesTab(tabHost);
    } else if (activeTab === "Refunds & Waivers") {
      renderRefundsWaiversTab(tabHost);
    } else {
      renderDayCloseTab(tabHost);
    }
  }

  renderTabs();
  renderBody();

  if (ctx.pendingBillingPatientId) {
    const pid = ctx.pendingBillingPatientId;
    ctx.pendingBillingPatientId = null;
    openPatientSummaryDrawer(pid, () => renderBody());
  }
}
