import { clear, el } from "../ui.js";

export const screenMeta = {
  id: "Home",
  sidebarGroup: "Home",
  label: "Home",
  route: null,
  permission: null,
  isDefaultForGroup: true,
};

export function render(container, ctx) {
  return renderHomeScreen(container, ctx);
}

export function renderHomeScreen(container, ctx) {
  clear(container);
  container.appendChild(
    el("div", { class: "stack-gap" }, [
      el("div", { class: "page-header" }, [
        el("h1", { class: "page-title", text: "Home" }),
      ]),
      el("div", { class: "card" }, [
        el("p", {
          text: `Welcome back, ${ctx.me.full_name}. Active branch: ${ctx.me.branch_name}.`,
        }),
        el("p", {
          class: "muted-text",
          text: "Use the left navigation menu to open available workspace areas.",
        }),
      ]),
    ])
  );
}
