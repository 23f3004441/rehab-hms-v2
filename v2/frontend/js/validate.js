import { formatApiErrorMessage } from "./ui.js";

let _catalogue = {
  max_body_bytes: 1048576,
  rules: {},
};

export function setValidationCatalogue(data) {
  if (data && typeof data === "object" && data.rules && typeof data.rules === "object") {
    _catalogue = data;
  }
}

export function getValidationRule(ruleKey) {
  if (!ruleKey) return null;
  return _catalogue.rules?.[ruleKey] || null;
}

function getErrorNode(control) {
  const fieldWrap = control.closest(".form-field");
  if (fieldWrap) {
    let err = fieldWrap.querySelector(".field-error");
    if (!err) {
      err = document.createElement("div");
      err.className = "field-error hidden";
      err.setAttribute("role", "alert");
      fieldWrap.appendChild(err);
    }
    return err;
  }
  const next = control.nextElementSibling;
  if (next && next.classList.contains("field-error")) return next;
  return null;
}

export function clearFieldError(control) {
  if (!control) return;
  control.classList.remove("input-invalid");
  control.removeAttribute("aria-invalid");
  const err = getErrorNode(control);
  if (err) {
    err.textContent = "";
    err.classList.add("hidden");
  }
}

export function setFieldError(control, message) {
  if (!control) return;
  control.classList.add("input-invalid");
  control.setAttribute("aria-invalid", "true");
  const err = getErrorNode(control);
  if (err) {
    err.textContent = message;
    err.classList.remove("hidden");
  }
}

function stripIndiaPrefixPasted(raw, allowLandline = false) {
  const trimmed = String(raw || "").trim();
  const compact = trimmed.replace(/[\s-]+/g, "");
  const m10 = /^(?:\+91|91|0)([0-9]{10})$/.exec(compact);
  if (m10) {
    return m10[1];
  }
  if (allowLandline) {
    return compact.replace(/[^0-9]/g, "");
  }
  return null;
}

export function fixedDigits(control, { length, firstDigit = null, stripIndiaPrefixOnPaste = false, allowLandline = false, message = "" } = {}) {
  if (!control) return;
  control.type = "tel";
  control.inputMode = "numeric";
  if (typeof length === "number" && length > 0) {
    control.maxLength = length;
  }
  control.dataset.fixedLength = String(length || "");
  control.dataset.firstDigit = firstDigit || "";
  control.dataset.stripIndiaPaste = stripIndiaPrefixOnPaste ? "1" : "";
  control.dataset.allowLandline = allowLandline ? "1" : "";
  if (message) {
    control.dataset.fixedMessage = message;
  }
}

export function timeField(control, { message = "" } = {}) {
  if (!control) return;
  control.type = "text";
  control.inputMode = "numeric";
  control.maxLength = 5;
  if (message) {
    control.dataset.fixedMessage = message;
  }
}

function cleanTimeHhmm(raw) {
  let out = "";
  let colonSeen = false;
  for (const ch of raw) {
    if (ch >= "0" && ch <= "9") {
      if (out.length >= 5) break;
      out += ch;
    } else if (ch === ":" && !colonSeen && out.length > 0 && out.length <= 2) {
      colonSeen = true;
      out += ":";
    }
  }
  return out.slice(0, 5);
}

function stripDisallowedChars(raw, mode, rule = null) {
  if (!mode) return raw;
  if (mode === "digits" || mode === "fixed_digits" || mode === "phone" || mode === "phone_org") {
    let d = raw.replace(/[^0-9]/g, "");
    if (typeof rule?.max_length === "number") {
      d = d.slice(0, rule.max_length);
    }
    return d;
  }
  if (mode === "time_hhmm") {
    return cleanTimeHhmm(raw);
  }
  if (mode === "aadhaar") {
    return raw.replace(/[^0-9]/g, "").slice(0, 12);
  }
  if (mode === "alnum") {
    return raw.replace(/[^A-Za-z0-9]/g, "");
  }
  if (mode === "money") {
    let out = "";
    let dotSeen = false;
    let decCount = 0;
    const maxLen = typeof rule?.max_length === "number" ? rule.max_length : 10;
    for (const ch of raw) {
      if (out.length >= maxLen) break;
      if (ch >= "0" && ch <= "9") {
        if (dotSeen) {
          if (decCount >= 2) continue;
          decCount += 1;
        }
        out += ch;
      } else if (ch === "." && !dotSeen) {
        dotSeen = true;
        out += out.length === 0 ? "0." : ".";
      }
    }
    return out.slice(0, maxLen);
  }
  if (mode === "signed_decimal") {
    let out = "";
    let dotSeen = false;
    let decCount = 0;
    for (let i = 0; i < raw.length; i += 1) {
      const ch = raw[i];
      if (ch === "-" && i === 0 && out === "") {
        out += "-";
      } else if (ch >= "0" && ch <= "9") {
        if (dotSeen) {
          if (decCount >= 2) continue;
          decCount += 1;
        }
        out += ch;
      } else if (ch === "." && !dotSeen) {
        dotSeen = true;
        out += ".";
      }
    }
    return out;
  }
  if (mode === "person_name") {
    return raw.replace(/[^\p{L}\p{M} .'-]/gu, "");
  }
  if (mode === "username") {
    return raw.toLowerCase().replace(/[^a-z0-9._-]/g, "");
  }
  if (mode === "reg_no") {
    return raw.replace(/[^A-Za-z0-9/-]/g, "");
  }
  if (mode === "no_spaces") {
    return raw.replace(/\s+/g, "");
  }
  return raw;
}

function hasControlChars(str, multiline) {
  for (let i = 0; i < str.length; i += 1) {
    const code = str.charCodeAt(i);
    if (code === 0 || code === 127) return true;
    if (code < 32) {
      if (multiline && (code === 10 || code === 13)) continue;
      return true;
    }
  }
  return false;
}

export function normalizeControlValue(raw, rule) {
  if (typeof raw !== "string") return "";
  if (rule?.multiline) {
    return raw.replace(/\r\n/g, "\n").trim();
  }
  const collapsed = raw.trim().replace(/ +/g, " ");
  return rule?.lowercase ? collapsed.toLowerCase() : collapsed;
}

export function validateValueAgainstRule(rawValue, ruleKey, { required = false } = {}) {
  const rule = getValidationRule(ruleKey);
  const raw = rawValue === undefined || rawValue === null ? "" : String(rawValue);
  const multiline = Boolean(rule?.multiline);

  if (hasControlChars(raw, multiline)) {
    return "Contains invalid control characters or tabs.";
  }

  const val = normalizeControlValue(raw, rule);
  if (!val) {
    return required ? "This field is required." : null;
  }
  if (!rule) return null;

  if (typeof rule.min_length === "number" && val.length < rule.min_length) {
    return rule.message || `Enter at least ${rule.min_length} characters.`;
  }
  if (typeof rule.max_length === "number" && val.length > rule.max_length) {
    return rule.message || `Enter ${rule.max_length} characters or fewer.`;
  }

  if (rule.kind === "person_name") {
    const re = new RegExp(rule.pattern, rule.flags || "u");
    if (!re.test(val)) return rule.message;
    const letters = val.match(/\p{L}/gu) || [];
    if (letters.length < (rule.min_letters || 2)) return rule.message;
    return null;
  }

  if (rule.kind === "phone_person" || rule.kind === "phone_org" || rule.kind === "aadhaar") {
    if (rule.pattern) {
      const re = new RegExp(rule.pattern);
      if (!re.test(val)) return rule.message;
    }
    const digitsOnly = val.replace(/[^0-9]/g, "");
    if (rule.reject_all_identical && digitsOnly.length > 0) {
      const checkSet = rule.kind === "phone_person" ? digitsOnly.slice(-10) : digitsOnly;
      if (new Set(checkSet.split("")).size <= 1) return rule.message;
    }
    return null;
  }

  if (rule.pattern) {
    const re = new RegExp(rule.pattern, rule.flags || "");
    if (!re.test(val)) return rule.message || "Invalid format.";
  }

  if (rule.kind === "integer") {
    if (!/^[0-9]+$/.test(val)) return rule.message;
    const num = Number(val);
    if (!Number.isSafeInteger(num)) return rule.message;
    if (typeof rule.min === "number" && num < rule.min) return rule.message;
    if (typeof rule.max === "number" && num > rule.max) return rule.message;
  }

  if (rule.kind === "decimal") {
    const num = Number(val);
    if (!Number.isFinite(num)) return rule.message;
    if (rule.allow_zero === false && num <= 0) return rule.message;
    if (typeof rule.min === "number" && num < rule.min) return rule.message;
    if (typeof rule.max === "number" && num > rule.max) return rule.message;
  }

  if (rule.kind === "date") {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(val)) return rule.message || "Enter a valid date (YYYY-MM-DD).";
    const parsed = new Date(`${val}T00:00:00Z`);
    if (Number.isNaN(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== val) {
      return rule.message || "Enter a valid calendar date.";
    }
    if (rule.min && val < rule.min) return rule.message;
    if (rule.max && val > rule.max) return rule.message;
  }

  if (rule.reject_repeated_char) {
    const compact = val.replace(/\s+/g, "").toLowerCase();
    if (new Set(compact.split("")).size <= 1) {
      return rule.message || "Please enter a meaningful value.";
    }
  }

  return null;
}

export function applyRuleAttributes(control, ruleKey, { required } = {}) {
  if (!control) return;
  control.dataset.ruleKey = ruleKey || "";
  const rule = getValidationRule(ruleKey);
  const tag = control.tagName.toLowerCase();

  if (required !== undefined) {
    control.required = Boolean(required);
  }

  if (!rule) return;

  if (tag === "input") {
    if (rule.html_type && control.type !== "password" && control.type !== "hidden") {
      control.type = rule.html_type;
    }
    if (rule.input_mode) {
      control.inputMode = rule.input_mode;
    } else {
      control.removeAttribute("inputmode");
    }
    if (rule.autocomplete) {
      control.setAttribute("autocomplete", rule.autocomplete);
    }
    if (rule.html_type === "number" || rule.html_type === "date") {
      if (rule.min !== undefined) control.min = String(rule.min);
      else control.removeAttribute("min");
      if (rule.max !== undefined) control.max = String(rule.max);
      else control.removeAttribute("max");
      if (rule.step !== undefined) control.step = String(rule.step);
      else control.removeAttribute("step");
    } else {
      control.removeAttribute("min");
      control.removeAttribute("max");
      control.removeAttribute("step");
    }
  }

  if (typeof rule.max_length === "number" && (tag === "textarea" || control.type !== "number")) {
    control.maxLength = rule.max_length;
  } else if (tag === "input" && control.type === "number") {
    control.removeAttribute("maxlength");
  }

  if (tag === "input" && (rule.filter_mode === "phone" || rule.filter_mode === "phone_org" || rule.filter_mode === "fixed_digits")) {
    fixedDigits(control, {
      length: rule.max_length,
      firstDigit: rule.first_digit || null,
      stripIndiaPrefixOnPaste: Boolean(rule.strip_india_prefix_on_paste),
      allowLandline: rule.filter_mode === "phone_org",
      message: rule.message || "",
    });
  } else if (tag === "input" && rule.filter_mode === "time_hhmm") {
    timeField(control, { message: rule.message || "" });
  }

  if (control.dataset.valBound === "1") return;
  control.dataset.valBound = "1";

  control.addEventListener("input", () => {
    const activeRule = getValidationRule(control.dataset.ruleKey);
    const mode = activeRule?.filter_mode;
    if (mode && control.tagName.toLowerCase() !== "select") {
      const cleaned = stripDisallowedChars(control.value, mode, activeRule);
      if (cleaned !== control.value) {
        control.value = cleaned;
        setFieldError(control, activeRule.message || "Invalid character removed.");
        return;
      }
      if (activeRule?.first_digit && cleaned.length >= 1) {
        const fdRe = new RegExp(`^${activeRule.first_digit}`);
        if (!fdRe.test(cleaned[0])) {
          setFieldError(control, activeRule.message || "Invalid starting digit.");
          return;
        }
      }
    }
    clearFieldError(control);
  });

  control.addEventListener("paste", (ev) => {
    const activeRule = getValidationRule(control.dataset.ruleKey);
    const mode = activeRule?.filter_mode;
    if (!mode || !ev.clipboardData) return;
    const text = ev.clipboardData.getData("text");
    if (activeRule?.strip_india_prefix_on_paste) {
      const strippedPrefix = stripIndiaPrefixPasted(text, mode === "phone_org");
      if (strippedPrefix !== null) {
        const clamped = typeof activeRule.max_length === "number" ? strippedPrefix.slice(0, activeRule.max_length) : strippedPrefix;
        ev.preventDefault();
        control.value = clamped;
        validateControl(control);
        return;
      }
    }
    if (activeRule?.kind === "aadhaar") {
      const compactAadhaar = text.replace(/\s+/g, "");
      if (/^[0-9]+$/.test(compactAadhaar)) {
        ev.preventDefault();
        control.value = compactAadhaar.slice(0, 12);
        validateControl(control);
        return;
      }
    }
    const cleaned = stripDisallowedChars(text, mode, activeRule);
    if (cleaned !== text) {
      ev.preventDefault();
      if (typeof control.setRangeText === "function") {
        control.setRangeText(cleaned, control.selectionStart ?? control.value.length, control.selectionEnd ?? control.value.length, "end");
      } else {
        control.value = cleaned;
      }
      control.value = stripDisallowedChars(control.value, mode, activeRule);
      setFieldError(control, activeRule?.message || "Pasted text contained invalid characters.");
    }
  });

  control.addEventListener("blur", () => {
    const activeKey = control.dataset.ruleKey;
    const activeRule = getValidationRule(activeKey);
    if (activeRule && control.tagName.toLowerCase() === "input" && !["password", "date", "number"].includes(control.type)) {
      control.value = normalizeControlValue(control.value, activeRule);
    }
    validateControl(control);
  });
}

export function validateControl(control) {
  if (!control || control.disabled) return true;
  if (control.closest(".hidden")) return true;
  const tag = control.tagName.toLowerCase();
  if (tag === "select") {
    if (control.required && !control.value) {
      setFieldError(control, "Please choose an option.");
      return false;
    }
    clearFieldError(control);
    return true;
  }
  const msg = validateValueAgainstRule(control.value, control.dataset.ruleKey, {
    required: control.required,
  });
  if (msg) {
    setFieldError(control, msg);
    return false;
  }
  clearFieldError(control);
  return true;
}

export function clearFormErrors(formEl, globalErrorBox = null) {
  if (globalErrorBox) {
    globalErrorBox.textContent = "";
    globalErrorBox.classList.add("hidden");
  }
  if (!formEl) return;
  for (const ctrl of formEl.querySelectorAll("input, select, textarea")) {
    clearFieldError(ctrl);
  }
}

export function validateForm(formEl, globalErrorBox = null) {
  clearFormErrors(formEl, globalErrorBox);
  if (!formEl) return true;
  let firstInvalid = null;
  const controls = Array.from(formEl.querySelectorAll("input, select, textarea"));
  for (const ctrl of controls) {
    if (ctrl.type === "checkbox" || ctrl.type === "radio" || ctrl.type === "hidden") continue;
    const ok = validateControl(ctrl);
    if (!ok && !firstInvalid) {
      firstInvalid = ctrl;
    }
  }
  if (firstInvalid) {
    firstInvalid.focus();
    return false;
  }
  return true;
}

export function applyFormApiErrors(formEl, err, globalErrorBox = null) {
  clearFormErrors(formEl, globalErrorBox);
  const fields = err?.details?.fields;
  if (fields && typeof fields === "object" && formEl) {
    const remaining = [];
    let firstCtrl = null;
    for (const [key, msg] of Object.entries(fields)) {
      const leaf = key.split(".").pop();
      const ctrl =
        formEl.querySelector(`[data-field-name="${key}"]`) ||
        formEl.querySelector(`[data-field-name="${leaf}"]`) ||
        formEl.querySelector(`[name="${key}"]`) ||
        formEl.querySelector(`[name="${leaf}"]`);
      if (ctrl && !ctrl.closest(".hidden")) {
        setFieldError(ctrl, String(msg));
        if (!firstCtrl) firstCtrl = ctrl;
      } else {
        remaining.push(String(msg));
      }
    }
    if (firstCtrl) {
      firstCtrl.focus();
    }
    if (globalErrorBox && remaining.length > 0) {
      globalErrorBox.textContent = remaining.join(" ");
      globalErrorBox.classList.remove("hidden");
    }
    return;
  }
  if (globalErrorBox) {
    globalErrorBox.textContent = formatApiErrorMessage(err, "Please check the entered details.");
    globalErrorBox.classList.remove("hidden");
  }
}
