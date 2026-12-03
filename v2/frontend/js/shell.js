import { apiRequest } from "./api.js";
import { clear, closeDrawer, el, showToast } from "./ui.js";
import { renderHomeScreen } from "./screens/home.js";
import { renderPlaceholderScreen } from "./screens/placeholder.js";
import { renderChangePasswordScreen } from "./screens/change_password.js";
import { renderAdminScreen } from "./screens/admin.js";

const SCREEN_REGISTRY = {
  Home: (container, ctx) => renderHomeScreen(container, ctx),
  Patients: (container) => renderPlaceholderScreen(container, "Patients"),
  Calendar: (container) => renderPlaceholderScreen(container, "Calendar"),
  Inpatient: (container) => renderPlaceholderScreen(container, "Inpatient"),
  Billing: (container) => renderPlaceholderScreen(container, "Billing"),
  Pharmacy: (container) => renderPlaceholderScreen(container, "Pharmacy"),
  Lab: (container) => renderPlaceholderScreen(container, "Lab"),
  Reports: (container) => renderPlaceholderScreen(container, "Reports"),
  Admin: (container, ctx) => renderAdminScreen(container, ctx),
};

const state = {
  me: null,
  activeMenu: "Home",
  activeAdminTab: "Staff",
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
  }
  renderSidebar(allowed);
  const renderer = SCREEN_REGISTRY[state.activeMenu] || SCREEN_REGISTRY.Home;
  renderer(root, state);
}

async function bootWorkspace() {
  const root = document.getElementById("page-root");
  try {
    const me = await apiRequest("/api/me");
    state.me = me;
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

setupUserMenu();
bootWorkspace();
