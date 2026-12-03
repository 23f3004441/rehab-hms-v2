import { clear, el } from "../ui.js";

export function renderPlaceholderScreen(container, moduleName) {
  clear(container);
  container.appendChild(
    el("div", { class: "stack-gap" }, [
      el("div", { class: "page-header" }, [
        el("h1", { class: "page-title", text: moduleName }),
      ]),
      el("div", { class: "card empty-state" }, [
        el("p", { text: `${moduleName} arrives in a later build phase.` }),
      ]),
    ])
  );
}
