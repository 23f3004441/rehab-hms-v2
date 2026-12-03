import { apiRequest } from "../api.js";
import { clear, createFormField, el, showToast } from "../ui.js";
import { applyFormApiErrors, setFieldError, validateForm } from "../validate.js";

export function renderChangePasswordScreen(container, ctx, { forced = false, onSuccess = null } = {}) {
  clear(container);
  const errorBox = el("div", { class: "error-box hidden", role: "alert" });
  const currentField = createFormField({
    id: "cp-current",
    fieldName: "current_password",
    label: "Current password",
    type: "password",
    rule: "password_login",
    required: true,
  });
  const newField = createFormField({
    id: "cp-new",
    fieldName: "new_password",
    label: "New password",
    type: "password",
    rule: "password",
    required: true,
    help: "Different from your current password and username.",
  });
  const confirmField = createFormField({
    id: "cp-confirm",
    fieldName: "confirm_password",
    label: "Confirm new password",
    type: "password",
    rule: "password",
    required: true,
  });
  const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Update password" });

  const form = el("form", {
    noValidate: true,
    onSubmit: async (ev) => {
      ev.preventDefault();
      if (!validateForm(form, errorBox)) return;

      const currentInput = currentField.querySelector("#cp-current");
      const newInput = newField.querySelector("#cp-new");
      const confirmInput = confirmField.querySelector("#cp-confirm");
      const currentPassword = currentInput.value;
      const newPassword = newInput.value;
      const confirmPassword = confirmInput.value;

      if (newPassword.trim().toLowerCase() === ctx.me.username.trim().toLowerCase()) {
        setFieldError(newInput, "New password must not match your username.");
        errorBox.textContent = "New password must not match your username.";
        errorBox.classList.remove("hidden");
        newInput.focus();
        return;
      }
      if (newPassword !== confirmPassword) {
        setFieldError(confirmInput, "New password and confirmation do not match.");
        errorBox.textContent = "New password and confirmation do not match.";
        errorBox.classList.remove("hidden");
        confirmInput.focus();
        return;
      }

      submitBtn.disabled = true;
      try {
        const updatedMe = await apiRequest("/api/auth/change-password", {
          method: "POST",
          body: { current_password: currentPassword, new_password: newPassword },
        });
        showToast("Password updated.");
        if (onSuccess) await onSuccess(updatedMe);
      } catch (err) {
        applyFormApiErrors(form, err, errorBox);
      } finally {
        submitBtn.disabled = false;
      }
    },
  }, [currentField, newField, confirmField, submitBtn]);

  container.appendChild(
    el("div", { class: "stack-gap" }, [
      el("div", { class: "page-header" }, [
        el("h1", { class: "page-title", text: forced ? "Password change required" : "Change password" }),
      ]),
      forced
        ? el("div", {
            class: "notice-box",
            text: "Your account uses a temporary password. You must set a new password before opening other pages.",
          })
        : null,
      el("div", { class: "card" }, [errorBox, form]),
    ])
  );
}
