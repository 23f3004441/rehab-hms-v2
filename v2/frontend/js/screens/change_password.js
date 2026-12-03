import { apiRequest } from "../api.js";
import { clear, createFormField, el, showToast } from "../ui.js";

export function renderChangePasswordScreen(container, ctx, { forced = false, onSuccess = null } = {}) {
  clear(container);
  const errorBox = el("div", { class: "error-box hidden", role: "alert" });
  const currentField = createFormField({
    id: "cp-current",
    label: "Current password",
    type: "password",
    required: true,
  });
  const newField = createFormField({
    id: "cp-new",
    label: "New password",
    type: "password",
    required: true,
    help: "At least 8 characters and different from your username.",
  });
  const confirmField = createFormField({
    id: "cp-confirm",
    label: "Confirm new password",
    type: "password",
    required: true,
  });
  const submitBtn = el("button", { type: "submit", class: "btn btn-primary", text: "Update password" });

  const form = el("form", {
    onSubmit: async (ev) => {
      ev.preventDefault();
      errorBox.classList.add("hidden");
      const currentPassword = currentField.querySelector("#cp-current").value;
      const newPassword = newField.querySelector("#cp-new").value;
      const confirmPassword = confirmField.querySelector("#cp-confirm").value;

      if (!currentPassword || !newPassword) {
        errorBox.textContent = "All password fields are required.";
        errorBox.classList.remove("hidden");
        return;
      }
      if (newPassword.length < 8) {
        errorBox.textContent = "New password must be at least 8 characters.";
        errorBox.classList.remove("hidden");
        return;
      }
      if (newPassword.trim().toLowerCase() === ctx.me.username.trim().toLowerCase()) {
        errorBox.textContent = "New password must not match your username.";
        errorBox.classList.remove("hidden");
        return;
      }
      if (newPassword !== confirmPassword) {
        errorBox.textContent = "New password and confirmation do not match.";
        errorBox.classList.remove("hidden");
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
        errorBox.textContent = err.message || "Failed to update password.";
        errorBox.classList.remove("hidden");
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
