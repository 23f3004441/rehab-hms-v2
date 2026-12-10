import { EPISODE_ROLE_LABELS, formatEpisodeRoleLabel } from "./labels.js";
import { applyRuleAttributes, validateControl } from "./validate.js";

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

export const PERMISSION_DENIED_MESSAGE =
  "You do not have permission to do this. Sign in with an account that can.";

const PERM_LEVEL_RANK = {
  none: 0,
  view: 1,
  edit: 2,
  yes: 3,
};

export function hasPermission(ctxOrMe, key, minLevel = "view") {
  const me = ctxOrMe?.me || ctxOrMe;
  const actual = me?.permissions?.[key] || "none";
  return (PERM_LEVEL_RANK[actual] ?? 0) >= (PERM_LEVEL_RANK[minLevel] ?? 99);
}

export function formatApiErrorMessage(err, fallback = "Something went wrong. Please try again.") {
  const code = err?.code || err?.details?.code || "";
  if (
    code === "PERMISSION_DENIED" ||
    code === "APPROVAL_REQUIRED" ||
    code === "SCOPE_DENIED"
  ) {
    return PERMISSION_DENIED_MESSAGE;
  }
  const rawMsg = typeof err === "string" ? err : err?.message;
  if (
    typeof rawMsg === "string" &&
    (rawMsg.startsWith("Missing permission ") ||
      rawMsg.startsWith("Missing approval permission ") ||
      rawMsg.startsWith("Missing scope permission "))
  ) {
    return PERMISSION_DENIED_MESSAGE;
  }
  return rawMsg || fallback;
}

export function showToast(message, kind = "success") {
  const root = document.getElementById("toast-root");
  if (!root) return;
  const text = formatApiErrorMessage(message, "Done.");
  const item = el("div", { class: `toast ${kind === "error" ? "toast-error" : "toast-success"}`, text });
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
  const text = formatApiErrorMessage(message, "Something went wrong.");
  const box = el("div", { class: "error-box", role: "alert" }, [el("div", { text })]);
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

function defaultRuleForType(type) {
  if (type === "email") return "email";
  if (type === "search") return "search_query";
  if (type === "password") return "password";
  if (type === "textarea") return "long_text";
  if (type === "date" || type === "number") return "";
  return "short_text";
}

export function createInput({
  id = null,
  name = null,
  fieldName = null,
  type = "text",
  value = "",
  required = false,
  disabled = false,
  step = null,
  placeholder = "",
  rule = null,
  className = "form-control",
  onInput = null,
  onChange = null,
  onBlur = null,
  onKeydown = null,
} = {}) {
  const attrs = {
    id,
    name: name || id,
    class: className,
    type,
    value: value ?? "",
    required,
    disabled,
    step,
    placeholder,
    onInput,
    onChange,
    onBlur,
    onKeydown,
  };
  if (fieldName) attrs["data-field-name"] = fieldName;
  const input = el("input", attrs);
  const resolvedRule = rule !== null && rule !== undefined ? rule : defaultRuleForType(type);
  applyRuleAttributes(input, resolvedRule, { required });
  return input;
}

export function createTextarea({
  id = null,
  name = null,
  fieldName = null,
  value = "",
  required = false,
  disabled = false,
  placeholder = "",
  rows = "3",
  rule = "long_text",
  className = "form-control",
  onInput = null,
} = {}) {
  const attrs = {
    id,
    name: name || id,
    class: className,
    rows,
    required,
    disabled,
    placeholder,
    onInput,
  };
  if (fieldName) attrs["data-field-name"] = fieldName;
  const ta = el("textarea", attrs, [value ?? ""]);
  applyRuleAttributes(ta, rule || "long_text", { required });
  return ta;
}

export function createFormField({
  id,
  label,
  type = "text",
  value = "",
  required = false,
  options = [],
  help = "",
  disabled = false,
  step = null,
  placeholder = "",
  rule = null,
  fieldName = null,
}) {
  let control;
  if (type === "select") {
    const selAttrs = { id, name: id, class: "form-control", required, disabled };
    if (fieldName) selAttrs["data-field-name"] = fieldName;
    control = el(
      "select",
      selAttrs,
      options.map((opt) =>
        el("option", {
          value: opt.value,
          text: opt.label,
          selected: String(opt.value) === String(value ?? ""),
        })
      )
    );
  } else if (type === "textarea") {
    control = createTextarea({
      id,
      fieldName,
      value,
      required,
      disabled,
      placeholder,
      rule: rule || "long_text",
    });
  } else if (type === "checkbox") {
    control = el("label", { class: "checkbox-row" }, [
      el("input", { id, name: id, type: "checkbox", checked: Boolean(value), disabled }),
      el("span", { text: label }),
    ]);
    return el("div", { class: "form-field" }, [control, help ? el("span", { class: "form-help", text: help }) : null]);
  } else {
    control = createInput({
      id,
      fieldName,
      type,
      value,
      required,
      disabled,
      step,
      placeholder,
      rule,
    });
  }
  return el("div", { class: "form-field" }, [
    el("label", { for: id, text: required ? `${label} *` : label }),
    control,
    help ? el("span", { class: "form-help", text: help }) : null,
    el("div", { class: "field-error hidden", role: "alert" }),
  ]);
}

export function createMoreMenu(actions) {
  const valid = actions.filter(Boolean);
  if (valid.length === 0) return null;
  const dropdown = el("div", { class: "menu-dropdown hidden", role: "menu" });
  const wrap = el("div", { class: "menu-wrap" });
  const onDocClick = (ev) => {
    if (!wrap.contains(ev.target)) {
      dropdown.classList.add("hidden");
      document.removeEventListener("click", onDocClick);
    }
  };
  const btn = el("button", {
    type: "button",
    class: "btn btn-sm",
    text: "More",
    onClick: (ev) => {
      ev.stopPropagation();
      const willOpen = dropdown.classList.contains("hidden");
      dropdown.classList.toggle("hidden");
      if (willOpen) {
        document.addEventListener("click", onDocClick);
      } else {
        document.removeEventListener("click", onDocClick);
      }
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
          document.removeEventListener("click", onDocClick);
          act.onClick();
        },
      })
    );
  }
  wrap.appendChild(btn);
  wrap.appendChild(dropdown);
  return wrap;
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

export function confirmDialog({
  title,
  message,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  danger = false,
  requireReason = false,
  reasonRule = "reason_short",
}) {
  return new Promise((resolve) => {
    let reasonInput = null;
    let settled = false;
    let close = () => {};
    const finish = (val) => {
      if (settled) return;
      settled = true;
      close();
      resolve(val);
    };
    const errorEl = el("div", { class: "error-box hidden" });
    const body = el("div", { class: "stack-gap" }, [
      el("p", { text: message }),
      errorEl,
      requireReason
        ? (() => {
            const field = createFormField({
              id: "confirm-reason",
              fieldName: "reason",
              label: "Reason",
              type: "textarea",
              rule: reasonRule,
              required: true,
            });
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
            errorEl.classList.add("hidden");
            if (requireReason && reasonInput && !validateControl(reasonInput)) {
              errorEl.textContent = "Please enter a valid reason below.";
              errorEl.classList.remove("hidden");
              reasonInput.focus();
              return;
            }
            const reason = reasonInput ? reasonInput.value.trim() : null;
            finish({ confirmed: true, reason });
          },
        }),
        el("button", {
          type: "button",
          class: "btn",
          text: cancelLabel,
          onClick: () => finish({ confirmed: false, reason: null }),
        }),
      ]),
    ]);
    const modal = openModal({
      title,
      body,
      onClose: () => finish({ confirmed: false, reason: null }),
    });
    close = modal.close;
    if (reasonInput) {
      reasonInput.focus();
    }
  });
}

export { EPISODE_ROLE_LABELS, formatEpisodeRoleLabel };

const _inrFormatter = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

export function formatMoney(paise) {
  if (typeof paise !== "number" || !Number.isInteger(paise)) {
    throw new TypeError("formatMoney expects integer paise.");
  }
  const sign = paise < 0 ? "-" : "";
  const abs = Math.abs(paise);
  const rem = abs % 100;
  const whole = (abs - rem) / 100;
  return _inrFormatter.format(`${sign}${whole}.${String(rem).padStart(2, "0")}`);
}
