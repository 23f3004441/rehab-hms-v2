export function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") {
      node.className = String(v);
    } else if (k === "text") {
      node.textContent = String(v);
    } else if (k.startsWith("on") && typeof v === "function") {
      node.addEventListener(k.slice(2).toLowerCase(), v);
    } else if (k === "checked" || k === "disabled" || k === "required" || k === "readOnly" || k === "selected") {
      node[k] = Boolean(v);
    } else {
      node.setAttribute(k, String(v));
    }
  }
  const items = Array.isArray(children) ? children : [children];
  for (const child of items) {
    if (child === undefined || child === null || child === false) continue;
    node.appendChild(typeof child === "string" || typeof child === "number" ? document.createTextNode(String(child)) : child);
  }
  return node;
}

export function clear(node) {
  while (node.firstChild) {
    node.removeChild(node.firstChild);
  }
}

export function showToast(message, kind = "success") {
  const root = document.getElementById("toast-root");
  if (!root) return;
  const item = el("div", { class: `toast ${kind === "error" ? "toast-error" : "toast-success"}`, text: message });
  root.appendChild(item);
  setTimeout(() => {
    item.remove();
  }, 3500);
}

export function renderLoading(container, text = "Loading...") {
  clear(container);
  container.appendChild(el("div", { class: "card empty-state", text }));
}

export function renderEmpty(container, text, actionButton = null) {
  clear(container);
  container.appendChild(
    el("div", { class: "card empty-state stack-gap" }, [
      el("div", { text }),
      actionButton ? el("div", {}, [actionButton]) : null,
    ])
  );
}

export function renderError(container, message, onRetry = null) {
  clear(container);
  const box = el("div", { class: "error-box", role: "alert" }, [el("div", { text: message })]);
  if (onRetry) {
    box.appendChild(el("div", { class: "inline-gap" }, [el("button", { type: "button", class: "btn btn-sm", text: "Retry", onClick: onRetry })]));
  }
  container.appendChild(box);
}

export function createTable({ columns, rows, onRowClick = null, selectedId = null, emptyText = "No records found." }) {
  if (!rows || rows.length === 0) {
    return el("div", { class: "card empty-state", text: emptyText });
  }
  const thead = el("thead", {}, [
    el(
      "tr",
      {},
      columns.map((col) => el("th", { text: col.label }))
    ),
  ]);
  const tbody = el(
    "tbody",
    {},
    rows.map((row) => {
      const classes = [];
      if (onRowClick) classes.push("clickable");
      if (selectedId !== null && row.id === selectedId) classes.push("selected");
      const tr = el(
        "tr",
        {
          class: classes.join(" "),
          onClick: onRowClick ? () => onRowClick(row) : null,
        },
        columns.map((col) => {
          const val = typeof col.render === "function" ? col.render(row) : row[col.key];
          return el("td", {}, val === undefined || val === null ? "-" : val);
        })
      );
      return tr;
    })
  );
  return el("div", { class: "table-wrap" }, [el("table", { class: "data-table" }, [thead, tbody])]);
}

export function createFormField({ id, label, type = "text", value = "", required = false, options = [], help = "", disabled = false, step = null, placeholder = "" }) {
  let control;
  if (type === "select") {
    control = el(
      "select",
      { id, name: id, class: "form-control", required, disabled },
      options.map((opt) =>
        el("option", {
          value: opt.value,
          text: opt.label,
          selected: String(opt.value) === String(value ?? ""),
        })
      )
    );
  } else if (type === "textarea") {
    control = el("textarea", { id, name: id, class: "form-control", rows: "3", required, disabled, placeholder }, [value ?? ""]);
  } else if (type === "checkbox") {
    control = el("label", { class: "checkbox-row" }, [
      el("input", { id, name: id, type: "checkbox", checked: Boolean(value), disabled }),
      el("span", { text: label }),
    ]);
    return el("div", { class: "form-field" }, [control, help ? el("span", { class: "form-help", text: help }) : null]);
  } else {
    control = el("input", {
      id,
      name: id,
      class: "form-control",
      type,
      value: value ?? "",
      required,
      disabled,
      step,
      placeholder,
    });
  }
  return el("div", { class: "form-field" }, [
    el("label", { for: id, text: required ? `${label} *` : label }),
    control,
    help ? el("span", { class: "form-help", text: help }) : null,
  ]);
}

export function createMoreMenu(actions) {
  const valid = actions.filter(Boolean);
  if (valid.length === 0) return null;
  const dropdown = el("div", { class: "menu-dropdown hidden", role: "menu" });
  const btn = el("button", {
    type: "button",
    class: "btn btn-sm",
    text: "More",
    onClick: (ev) => {
      ev.stopPropagation();
      dropdown.classList.toggle("hidden");
    },
  });
  for (const act of valid) {
    dropdown.appendChild(
      el("button", {
        type: "button",
        class: `menu-dropdown-item ${act.danger ? "danger" : ""}`,
        role: "menuitem",
        text: act.label,
        onClick: (ev) => {
          ev.stopPropagation();
          dropdown.classList.add("hidden");
          act.onClick();
        },
      })
    );
  }
  document.addEventListener("click", () => dropdown.classList.add("hidden"), { once: true });
  return el("div", { class: "menu-wrap" }, [btn, dropdown]);
}

export function openDrawer({ title, body, headerExtra = null, onClose = null }) {
  const root = document.getElementById("drawer-root");
  clear(root);
  const close = () => {
    clear(root);
    if (onClose) onClose();
  };
  const backdrop = el("div", { class: "drawer-backdrop", onClick: (ev) => { if (ev.target === backdrop) close(); } }, [
    el("div", { class: "drawer-panel", role: "dialog", "aria-modal": "true", "aria-label": title }, [
      el("div", { class: "drawer-header" }, [
        el("h2", { class: "page-title", text: title }),
        el("div", { class: "inline-gap" }, [
          headerExtra,
          el("button", { type: "button", class: "btn btn-sm", text: "Close", onClick: close }),
        ]),
      ]),
      body,
    ]),
  ]);
  root.appendChild(backdrop);
  return { close };
}

export function closeDrawer() {
  const root = document.getElementById("drawer-root");
  if (root) clear(root);
}

export function openModal({ title, body, onClose = null }) {
  const root = document.getElementById("modal-root");
  clear(root);
  const close = () => {
    clear(root);
    if (onClose) onClose();
  };
  const backdrop = el("div", { class: "modal-backdrop", onClick: (ev) => { if (ev.target === backdrop) close(); } }, [
    el("div", { class: "modal-panel", role: "dialog", "aria-modal": "true", "aria-label": title }, [
      el("div", { class: "drawer-header" }, [
        el("h2", { class: "page-title", text: title }),
        el("button", { type: "button", class: "btn btn-sm", text: "Close", onClick: close }),
      ]),
      body,
    ]),
  ]);
  root.appendChild(backdrop);
  return { close };
}

export function confirmDialog({ title, message, confirmLabel = "Confirm", danger = false, requireReason = false }) {
  return new Promise((resolve) => {
    let reasonInput = null;
    const errorEl = el("div", { class: "error-box hidden" });
    const body = el("div", { class: "stack-gap" }, [
      el("p", { text: message }),
      errorEl,
      requireReason
        ? (() => {
            const field = createFormField({ id: "confirm-reason", label: "Reason", type: "textarea", required: true });
            reasonInput = field.querySelector("#confirm-reason");
            return field;
          })()
        : null,
      el("div", { class: "inline-gap" }, [
        el("button", {
          type: "button",
          class: `btn ${danger ? "btn-danger" : "btn-primary"}`,
          text: confirmLabel,
          onClick: () => {
            const reason = reasonInput ? reasonInput.value.trim() : null;
            if (requireReason && (!reason || reason.length < 3)) {
              errorEl.textContent = "Please enter a reason (at least 3 characters).";
              errorEl.classList.remove("hidden");
              return;
            }
            close();
            resolve({ confirmed: true, reason });
          },
        }),
        el("button", {
          type: "button",
          class: "btn",
          text: "Cancel",
          onClick: () => {
            close();
            resolve({ confirmed: false, reason: null });
          },
        }),
      ]),
    ]);
    const { close } = openModal({
      title,
      body,
      onClose: () => resolve({ confirmed: false, reason: null }),
    });
  });
}
