import { apiRequest } from "./api.js";
import { clear, closeDrawer, el, showToast } from "./ui.js";
import { setValidationCatalogue } from "./validate.js";
import { renderHomeScreen } from "./screens/home.js";
import { renderPlaceholderScreen } from "./screens/placeholder.js";
import { renderChangePasswordScreen } from "./screens/change_password.js";
import { renderAdminScreen } from "./screens/admin.js";
import { renderPatientsScreen } from "./screens/patients.js";
import { renderPatientRegisterScreen } from "./screens/patient_register.js";
import { renderPatientRecordScreen } from "./screens/patient_record.js";
import { renderCalendarScreen } from "./screens/calendar.js";
import { renderBillingScreen } from "./screens/billing.js";
import { renderPharmacyScreen } from "./screens/pharmacy.js";
import { renderLabScreen } from "./screens/lab.js";
import { renderReportsScreen } from "./screens/reports.js";

const SCREEN_REGISTRY = {
  Home: (container, ctx) => renderHomeScreen(container, ctx),
  Patients: (container, ctx) => renderPatientsScreen(container, ctx),
  Calendar: (container, ctx) => renderCalendarScreen(container, ctx),
  Inpatient: (container) => renderPlaceholderScreen(container, "Inpatient"),
  Billing: (container, ctx) => renderBillingScreen(container, ctx),
  Pharmacy: (container, ctx) => renderPharmacyScreen(container, ctx),
  Lab: (container, ctx) => renderLabScreen(container, ctx),
  Reports: (container, ctx) => renderReportsScreen(container, ctx),
  Admin: (container, ctx) => renderAdminScreen(container, ctx),
};

const state = {
  me: null,
  activeMenu: "Home",
  activeAdminTab: "Staff",
  patientTab: "Patients",
  patientRoute: null,
  navigate(target) {
    closeDrawer();
    if (!target || target.view === "patients") {
      state.activeMenu = "Patients";
      state.patientRoute = null;
      window.location.hash = "#/patients";
    } else if (target.view === "patient-register") {
      state.activeMenu = "Patients";
      state.patientRoute = { view: "register", prefill: target.prefill || null };
      window.location.hash = "#/patients/register";
    } else if (target.view === "patient-record") {
      state.activeMenu = "Patients";
      state.patientRoute = { view: "record", patientId: target.patientId };
      window.location.hash = `#/patients/${target.patientId}`;
    } else if (target.view === "calendar-book") {
      state.activeMenu = "Calendar";
      state.patientRoute = null;
      state.pendingBookingPatient = target.patient || null;
      window.location.hash = "#/calendar";
    } else if (target.view === "calendar") {
      state.activeMenu = "Calendar";
      state.patientRoute = null;
      if (target.tab) state.calendarTab = target.tab;
      window.location.hash = "#/calendar";
    } else if (target.view === "billing") {
      state.activeMenu = "Billing";
      state.patientRoute = null;
      state.pendingBillingPatientId = target.patientId || null;
      if (target.tab) state.billingTab = target.tab;
      window.location.hash = "#/billing";
    } else if (target.view === "pharmacy") {
      state.activeMenu = "Pharmacy";
      state.patientRoute = null;
      if (target.tab) state.pharmacyTab = target.tab;
      window.location.hash = "#/pharmacy";
    } else if (target.view === "lab") {
      state.activeMenu = "Lab";
      state.patientRoute = null;
      if (target.tab) state.labTab = target.tab;
      window.location.hash = "#/lab";
    } else if (target.view === "reports") {
      state.activeMenu = "Reports";
      state.patientRoute = null;
      if (target.tab) state.reportsTab = target.tab;
      window.location.hash = "#/reports";
    } else if (target.view === "admin") {
      state.activeMenu = "Admin";
      state.patientRoute = null;
      if (target.tab) state.activeAdminTab = target.tab;
      window.location.hash = "#/admin";
    } else if (target.view === "home") {
      state.activeMenu = "Home";
      state.patientRoute = null;
      if (target.tab) state.homeTab = target.tab;
      window.location.hash = "";
    }
    renderActiveScreen();
  },
};

function renderTopbar(me) {
  document.getElementById("branch-badge").textContent = me.branch_name || "Branch";
  document.getElementById("topbar-user-name").textContent = me.full_name || me.username;
  const roleNames = (me.roles || []).map((r) => r.name).join(", ");
  document.getElementById("topbar-user-roles").textContent = roleNames || "No active roles";
}

function renderSidebar(menuItems) {
  const nav = document.getElementById("sidebar-nav");
  clear(nav);
  for (const label of menuItems) {
    const btn = el("button", {
      type: "button",
      class: `nav-item-btn ${state.activeMenu === label ? "active" : ""}`,
      text: label,
      onClick: () => {
        closeDrawer();
        state.activeMenu = label;
        state.patientRoute = null;
        if (label === "Patients") {
          window.location.hash = "#/patients";
        } else if (label === "Calendar") {
          window.location.hash = "#/calendar";
        } else if (label === "Billing") {
          window.location.hash = "#/billing";
        } else if (label === "Pharmacy") {
          window.location.hash = "#/pharmacy";
        } else if (label === "Lab") {
          window.location.hash = "#/lab";
        } else if (label === "Reports") {
          window.location.hash = "#/reports";
        } else if (label === "Admin") {
          window.location.hash = "#/admin";
        } else if (
          window.location.hash.startsWith("#/patients") ||
          window.location.hash.startsWith("#/calendar") ||
          window.location.hash.startsWith("#/billing") ||
          window.location.hash.startsWith("#/pharmacy") ||
          window.location.hash.startsWith("#/lab") ||
          window.location.hash.startsWith("#/reports") ||
          window.location.hash.startsWith("#/admin")
        ) {
          window.location.hash = "";
        }
        renderSidebar(state.me.menu || []);
        renderActiveScreen();
      },
    });
    nav.appendChild(el("li", {}, [btn]));
  }
}

function renderActiveScreen() {
  const root = document.getElementById("page-root");
  if (!state.me) return;
  if (state.me.must_change_password) {
    renderSidebar([]);
    renderChangePasswordScreen(root, state, {
      forced: true,
      onSuccess: async (updatedMe) => {
        state.me = updatedMe;
        state.activeMenu = "Home";
        await bootWorkspace();
      },
    });
    return;
  }

  const allowed = state.me.menu || [];
  if (!allowed.includes(state.activeMenu)) {
    state.activeMenu = allowed[0] || "Home";
    state.patientRoute = null;
  }
  renderSidebar(allowed);
  if (state.activeMenu === "Patients" && state.patientRoute?.view === "register") {
    renderPatientRegisterScreen(root, state, state.patientRoute.prefill || null);
    return;
  }
  if (state.activeMenu === "Patients" && state.patientRoute?.view === "record") {
    renderPatientRecordScreen(root, state, state.patientRoute.patientId);
    return;
  }
  const renderer = SCREEN_REGISTRY[state.activeMenu] || SCREEN_REGISTRY.Home;
  renderer(root, state);
}

function applyHashRoute() {
  const hash = window.location.hash || "";
  if (hash === "#/calendar" || hash === "#calendar") {
    state.activeMenu = "Calendar";
    state.patientRoute = null;
  } else if (hash === "#/billing" || hash === "#billing") {
    state.activeMenu = "Billing";
    state.patientRoute = null;
  } else if (hash === "#/patients" || hash === "#patients") {
    state.activeMenu = "Patients";
    state.patientRoute = null;
  } else if (hash === "#/patients/register" || hash === "#patients/register") {
    state.activeMenu = "Patients";
    state.patientRoute = { view: "register", prefill: state.patientRoute?.prefill || null };
  } else if (hash.startsWith("#/patients/") || hash.startsWith("#patients/")) {
    const idText = hash.split("/").slice(1).join("/");
    const num = Number(idText);
    if (Number.isInteger(num) && num > 0 && String(num) === idText) {
      state.activeMenu = "Patients";
      state.patientRoute = { view: "record", patientId: num };
    }
  }
}

async function bootWorkspace() {
  const root = document.getElementById("page-root");
  try {
    const [me, rules] = await Promise.all([
      apiRequest("/api/me"),
      apiRequest("/api/validation-rules"),
    ]);
    setValidationCatalogue(rules);
    state.me = me;
    state.validationRules = rules;
    applyHashRoute();
    renderTopbar(me);
    renderActiveScreen();
  } catch (err) {
    if (err.status !== 401) {
      clear(root);
      root.appendChild(el("div", { class: "error-box", text: err.message || "Failed to load workspace." }));
    }
  }
}

function setupUserMenu() {
  const btn = document.getElementById("user-menu-btn");
  const dropdown = document.getElementById("user-menu-dropdown");
  const changePwBtn = document.getElementById("menu-change-pw");
  const logoutBtn = document.getElementById("menu-logout");

  btn.addEventListener("click", (ev) => {
    ev.stopPropagation();
    const hidden = dropdown.classList.toggle("hidden");
    btn.setAttribute("aria-expanded", String(!hidden));
  });

  document.addEventListener("click", () => {
    dropdown.classList.add("hidden");
    btn.setAttribute("aria-expanded", "false");
  });

  changePwBtn.addEventListener("click", () => {
    dropdown.classList.add("hidden");
    closeDrawer();
    const root = document.getElementById("page-root");
    renderChangePasswordScreen(root, state, {
      forced: Boolean(state.me?.must_change_password),
      onSuccess: async (updatedMe) => {
        state.me = updatedMe;
        renderTopbar(updatedMe);
        renderActiveScreen();
      },
    });
  });

  logoutBtn.addEventListener("click", async () => {
    dropdown.classList.add("hidden");
    try {
      await apiRequest("/api/auth/logout", { method: "POST", skipAuthRedirect: true });
      showToast("Signed out.");
    } catch (_err) {
      // Redirect even if session already expired
    } finally {
      window.location.assign("/login.html");
    }
  });
}

window.addEventListener("hashchange", () => {
  if (!state.me || state.me.must_change_password) return;
  applyHashRoute();
  renderActiveScreen();
});

setupUserMenu();
bootWorkspace();
