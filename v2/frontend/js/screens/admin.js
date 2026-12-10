import { clear, closeDrawer, el } from "../ui.js";
import { renderPlaceholderScreen } from "./placeholder.js";
import { renderAdminStaffTab } from "./admin_staff.js";
import { renderAdminRolesTab } from "./admin_roles.js";
import { renderAdminCataloguesTab } from "./admin_catalogues.js";
import { renderAdminSetupTab } from "./admin_setup.js";
import { renderAdminAuditTab } from "./admin_audit.js";
import { renderAdminTimePayTab } from "./admin_time_pay.js";

const ADMIN_TABS = [
  { id: "Staff", perm: "admin", minLevel: "view", render: renderAdminStaffTab },
  { id: "Roles", perm: "admin", minLevel: "view", render: renderAdminRolesTab },
  { id: "Time and pay", perm: "admin", minLevel: "view", render: renderAdminTimePayTab },
  { id: "Catalogues", perm: "admin", minLevel: "view", render: renderAdminCataloguesTab },
  { id: "Setup", perm: "admin", minLevel: "view", render: renderAdminSetupTab },
  { id: "Audit log", perm: "admin", minLevel: "view", render: renderAdminAuditTab },
];

const RANK = { none: 0, view: 1, edit: 2, yes: 3 };

function canAccess(me, perm, minLevel) {
  const actual = me.permissions?.[perm] || "none";
  return (RANK[actual] || 0) >= (RANK[minLevel] || 99);
}

export const screenMeta = {
  id: "Admin",
  sidebarGroup: "Admin",
  label: "Admin",
  route: null,
  permission: "admin",
  isDefaultForGroup: true,
};

export function render(container, ctx) {
  return renderAdminScreen(container, ctx);
}

export function renderAdminScreen(container, ctx) {
  clear(container);
  const visibleTabs = ADMIN_TABS.filter((tab) => canAccess(ctx.me, tab.perm, tab.minLevel));
  if (visibleTabs.length === 0) {
    container.appendChild(el("div", { class: "error-box", text: "You do not have permission to view Admin." }));
    return;
  }

  if (!visibleTabs.some((t) => t.id === ctx.activeAdminTab)) {
    ctx.activeAdminTab = visibleTabs[0].id;
  }

  const tabBar = el("div", { class: "tab-bar", role: "tablist" });
  const tabBody = el("div");

  function drawTabs() {
    clear(tabBar);
    for (const tab of visibleTabs) {
      const btn = el("button", {
        type: "button",
        role: "tab",
        "aria-selected": String(ctx.activeAdminTab === tab.id),
        class: `tab-btn ${ctx.activeAdminTab === tab.id ? "active" : ""}`,
        text: tab.id,
        onClick: () => {
          closeDrawer();
          ctx.activeAdminTab = tab.id;
          drawTabs();
          tab.render(tabBody, ctx);
        },
      });
      tabBar.appendChild(btn);
    }
  }

  drawTabs();
  const active = visibleTabs.find((t) => t.id === ctx.activeAdminTab) || visibleTabs[0];
  active.render(tabBody, ctx);

  container.appendChild(
    el("div", { class: "stack-gap" }, [
      el("div", { class: "page-header" }, [
        el("h1", { class: "page-title", text: "Administration" }),
      ]),
      tabBar,
      tabBody,
    ])
  );
}
