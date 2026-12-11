/**
 * Registration fee prompt shown right after a patient is saved.
 * The amount and status come from the server (patient billing account). All actions use the B-2 registration
 * fee endpoint through the shared helpers in billing_forms.js, so no billing rule is repeated here.
 */
import { apiRequest } from "./api.js";
import { REGISTRATION_FEE_LABELS, labelFor } from "./labels.js";
import {
  feeCollectBody,
  feeCollectFields,
  feeWaiveBody,
  feeWaiveFields,
  loadBillingOptions,
  sendRegistrationFee,
} from "./billing_forms.js";
import { clear, el, formatApiErrorMessage, formatMoney, hasPermission, openModal, showToast } from "./ui.js";
import { applyFormApiErrors, clearFormErrors, validateForm } from "./validate.js";

export function canSeeRegistrationFeePrompt(ctx) {
  return hasPermission(ctx, "billing.collect", "edit") || hasPermission(ctx, "billing.view", "view");
}

/**
 * Resolves true when the prompt was shown and finished (the caller then opens the patient record),
 * and false when it was not shown (no access or the status could not be read) or the user went to the receipt.
 */
export async function openRegistrationFeePrompt(ctx, { patient }) {
  if (!canSeeRegistrationFeePrompt(ctx)) return false;
  let account;
  try {
    account = await apiRequest(`/api/billing/patients/${patient.id}/account`);
  } catch (err) {
    return false;
  }
  const canCollect = hasPermission(ctx, "billing.collect", "edit");

  return new Promise((resolve) => {
    let settled = false;
    let busy = false;

    function finish(result) {
      if (settled) return;
      settled = true;
      document.removeEventListener("keydown", onKey);
      clear(document.getElementById("modal-root"));
      resolve(result);
    }

    function onKey(ev) {
      if (ev.key === "Escape" && !busy) finish(true);
    }
    document.addEventListener("keydown", onKey);

    function show(title, body, focusSelector) {
      if (settled) return;
      openModal({ title, body, onClose: () => finish(true) });
      const target = body.querySelector(focusSelector || "button, select, input");
      if (target && target.focus) target.focus();
    }

    function header(status) {
      const price = account.registration_fee_price_paise;
      return [
        el("div", { class: "card stack-gap" }, [
          el("div", { class: "section-heading", text: patient.full_name }),
          el("div", { text: `Code: ${patient.code}` }),
          price == null ? null : el("div", { text: `Fee: ${formatMoney(price)}` }),
          el("div", {}, [
            el("span", { text: "Status: " }),
            el("span", { class: `badge ${status === "due" ? "badge-notice" : status === "not_charged" ? "badge-soft" : "badge-active"}`, text: labelFor(REGISTRATION_FEE_LABELS, status) }),
          ]),
        ]),
      ];
    }

    function continueButton(text = "Continue") {
      return el("button", { type: "button", class: "btn btn-primary", text, onClick: () => finish(true) });
    }

    function messageView(message, status) {
      show("Registration fee", el("div", { class: "stack-gap" }, [...header(status), el("div", { class: "notice-box", text: message }), el("div", { class: "inline-gap" }, [continueButton()])]));
    }

    function guard(button, fn) {
      return async () => {
        if (busy) return;
        busy = true;
        button.disabled = true;
        try {
          await fn();
        } finally {
          busy = false;
          button.disabled = false;
        }
      };
    }

    async function quickAction(body, doneMessage, button) {
      try {
        const done = await sendRegistrationFee(patient.id, body);
        if (!done) return;
        showToast(doneMessage);
        finish(true);
      } catch (err) {
        messageView(formatApiErrorMessage(err, "Could not update the registration fee."), account.registration_fee_status);
      }
    }

    async function collectView() {
      const options = await loadBillingOptions();
      const errorBox = el("div", { class: "error-box hidden" });
      const submit = el("button", { type: "submit", class: "btn btn-primary", text: "Collect fee" });
      const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
        errorBox,
        ...feeCollectFields(options),
        el("div", { class: "inline-gap" }, [submit, el("button", { type: "button", class: "btn", text: "Back", onClick: () => mainView() })]),
      ]);
      form.addEventListener("submit", async (ev) => {
        ev.preventDefault();
        if (busy) return;
        clearFormErrors(form, errorBox);
        if (!validateForm(form, errorBox)) return;
        busy = true;
        submit.disabled = true;
        try {
          const res = await apiRequest(`/api/billing/patients/${patient.id}/registration-fee`, { method: "POST", body: feeCollectBody(form) });
          showCollected(res);
        } catch (err) {
          if (err.status === 409) messageView(formatApiErrorMessage(err, "The registration fee cannot be collected."), account.registration_fee_status);
          else applyFormApiErrors(form, err, errorBox);
        } finally {
          busy = false;
          submit.disabled = false;
        }
      });
      show("Collect registration fee", form, "#fee-mode");
    }

    function showCollected(res) {
      const receipt = el("button", {
        type: "button",
        class: "btn",
        text: "Print receipt",
        onClick: () => {
          finish(false);
          ctx.navigate({ route: `#/billing/receipt/${res.payment_id}`, params: {} });
        },
      });
      show(
        "Registration fee",
        el("div", { class: "stack-gap" }, [
          el("div", { class: "success-box", text: `Registration fee collected. Receipt ${res.receipt_number}.` }),
          el("div", { class: "inline-gap" }, [receipt, continueButton()]),
        ]),
        "button"
      );
    }

    async function waiveView() {
      const options = await loadBillingOptions();
      const errorBox = el("div", { class: "error-box hidden" });
      const submit = el("button", { type: "submit", class: "btn btn-primary", text: "Waive fee" });
      const form = el("form", { class: "stack-gap", novalidate: "novalidate" }, [
        errorBox,
        ...feeWaiveFields(options),
        el("div", { class: "inline-gap" }, [submit, el("button", { type: "button", class: "btn", text: "Back", onClick: () => mainView() })]),
      ]);
      form.addEventListener("submit", async (ev) => {
        ev.preventDefault();
        if (busy) return;
        clearFormErrors(form, errorBox);
        if (!validateForm(form, errorBox)) return;
        busy = true;
        submit.disabled = true;
        try {
          const done = await sendRegistrationFee(patient.id, feeWaiveBody(form));
          if (done) {
            showToast("Registration fee waived.");
            finish(true);
          }
        } catch (err) {
          if (err.status === 409) messageView(formatApiErrorMessage(err, "The registration fee cannot be waived."), account.registration_fee_status);
          else applyFormApiErrors(form, err, errorBox);
        } finally {
          busy = false;
          submit.disabled = false;
        }
      });
      show("Waive registration fee", form, "#fee-reason");
    }

    function mainView() {
      const status = account.registration_fee_status;
      if (status === "paid" || status === "waived") {
        messageView("The registration fee is already settled for this patient.", status);
        return;
      }
      if (account.registration_fee_price_paise == null && status === "not_charged") {
        messageView("No registration fee has been set up. An administrator must add the Registration fee service price.", status);
        return;
      }
      if (!canCollect) {
        show("Registration fee", el("div", { class: "stack-gap" }, [...header(status), el("div", { class: "inline-gap" }, [continueButton()])]));
        return;
      }
      const collect = el("button", { type: "button", class: "btn btn-primary", text: "Collect now" });
      collect.addEventListener("click", guard(collect, collectView));
      const actions = [collect];
      if (status === "not_charged") {
        const bill = el("button", { type: "button", class: "btn", text: "Bill to account" });
        bill.addEventListener("click", guard(bill, () => quickAction({ action: "bill" }, "Registration fee due: added to the account.", bill)));
        actions.push(bill);
      }
      const waive = el("button", { type: "button", class: "btn", text: "Waive" });
      waive.addEventListener("click", guard(waive, waiveView));
      actions.push(waive, el("button", { type: "button", class: "btn-link", text: "Skip for now", onClick: () => finish(true) }));
      show("Registration fee", el("div", { class: "stack-gap" }, [...header(status), el("div", { class: "inline-gap" }, actions)]));
    }

    mainView();
  });
}
