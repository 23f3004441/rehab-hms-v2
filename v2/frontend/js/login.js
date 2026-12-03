import { apiRequest } from "./api.js";
import { applyFormApiErrors, applyRuleAttributes, clearFormErrors, validateForm } from "./validate.js";

const form = document.getElementById("login-form");
const errorBox = document.getElementById("login-error");
const submitBtn = document.getElementById("login-submit");
const usernameInput = document.getElementById("username");
const passwordInput = document.getElementById("password");

if (usernameInput) {
  usernameInput.dataset.fieldName = "username";
  applyRuleAttributes(usernameInput, "username_login", { required: true });
}
if (passwordInput) {
  passwordInput.dataset.fieldName = "password";
  applyRuleAttributes(passwordInput, "password_login", { required: true });
}

function showError(msg) {
  errorBox.textContent = msg;
  errorBox.classList.remove("hidden");
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearFormErrors(form, errorBox);
  if (!validateForm(form, errorBox)) {
    showError("Please enter both username and password.");
    return;
  }

  const username = usernameInput.value.trim();
  const password = passwordInput.value;

  submitBtn.disabled = true;
  submitBtn.textContent = "Signing in...";
  try {
    await apiRequest("/api/auth/login", {
      method: "POST",
      body: { username, password },
      skipAuthRedirect: true,
    });
    window.location.assign("/");
  } catch (err) {
    applyFormApiErrors(form, err, errorBox);
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = "Sign in";
  }
});
