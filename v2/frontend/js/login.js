import { apiRequest } from "./api.js";

const form = document.getElementById("login-form");
const errorBox = document.getElementById("login-error");
const submitBtn = document.getElementById("login-submit");

function showError(msg) {
  errorBox.textContent = msg;
  errorBox.classList.remove("hidden");
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  errorBox.classList.add("hidden");
  const username = document.getElementById("username").value.trim();
  const password = document.getElementById("password").value;

  if (!username || !password) {
    showError("Please enter both username and password.");
    return;
  }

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
    showError(err.message || "Sign in failed.");
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = "Sign in";
  }
});
