import { apiRequest } from "./api.js";
import {
  buildScreenRegistry,
  canAccessScreen,
  loadScreensFromManifest,
  matchScreenRoute,
} from "./screen_loader.js";
import { clear, closeDrawer, el, formatApiErrorMessage, showToast } from "./ui.js";
import { setValidationCatalogue } from "./validate.js";
import { renderPlaceholderScreen } from "./screens/placeholder.js";
import { renderChangePasswordScreen } from "./screens/change_password.js";

let screenRegistry = buildScreenRegistry([], (container, groupName) =>
  renderPlaceholderScreen(container, groupName)
);

const state = {
  me: null,
  activeMenu: "Home",
  activeAdminTab: "Staff",
  patientTab: "Patients",
  routeMatch: null,
  routeParams: {},
  navigate(target) {
    closeDrawer();
    if (target && target.route) {
      state.routeParams = target.params || {};
      window.location.hash = target.route;
      applyHashRoute();
      renderActiveScreen();
      return;
    }
    if (!target || target.view === "patients") {
      state.activeMenu = "Patients";
      state.routeMatch = null;
      state.routeParams = {};
      window.location.hash = "#/patients";
    } else if (target.view === "patient-register") {
      state.activeMenu = "Patients";
      state.routeParams = { prefill: target.prefill || null };
      window.location.hash = "#/patients/register";
      applyHashRoute();
    } else if (target.view === "patient-record") {
      state.activeMenu = "Patients";
      state.routeParams = {};
      window.location.hash = `#/patients/${target.patientId}`;
      applyHashRoute();
    } else if (target.view === "calendar-book") {
      state.activeMenu = "Calendar";
      state.routeMatch = null;
      state.routeParams = {};
      state.pendingBookingPatient = target.patient || null;
      window.location.hash = "#/calendar";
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
        state.routeMatch = null;
        state.routeParams = {};
        const groupRoute = screenRegistry.groupRoutes[label];
        if (groupRoute) {
          window.location.hash = groupRoute;
        } else if (window.location.hash) {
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
    state.routeMatch = null;
  }
  renderSidebar(allowed);

  if (state.routeMatch && state.routeMatch.meta.sidebarGroup === state.activeMenu) {
    if (canAccessScreen(state.me, state.routeMatch.meta)) {
      state.routeMatch.render(root, state, {
        ...state.routeMatch.params,
        ...state.routeParams,
      });
      return;
    }
  }

  const renderer = screenRegistry.getGroupRenderer(state.activeMenu);
  renderer(root, state, state.routeParams);
}

function applyHashRoute() {
  const hash = window.location.hash || "";
  const match = matchScreenRoute(screenRegistry.routeEntries, hash);
  if (match) {
    state.activeMenu = match.meta.sidebarGroup;
    state.routeMatch = match;
  } else {
    state.routeMatch = null;
  }
}

async function bootWorkspace() {
  const root = document.getElementById("page-root");
  try {
    const [me, rules, screensManifest] = await Promise.all([
      apiRequest("/api/me"),
      apiRequest("/api/validation-rules"),
      apiRequest("/api/ui/screens"),
    ]);
    setValidationCatalogue(rules);
    const loadedScreens = await loadScreensFromManifest(
      screensManifest?.screens || [],
      (modPath) => import(modPath)
    );
    screenRegistry = buildScreenRegistry(loadedScreens, (container, groupName) =>
      renderPlaceholderScreen(container, groupName)
    );
    state.me = me;
    state.validationRules = rules;
    applyHashRoute();
    renderTopbar(me);
    renderActiveScreen();
  } catch (err) {
    if (err.status !== 401) {
      clear(root);
      root.appendChild(el("div", { class: "error-box", text: formatApiErrorMessage(err, "Failed to load workspace.") }));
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
