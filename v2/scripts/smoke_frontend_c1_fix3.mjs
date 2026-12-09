#!/usr/bin/env node
// Browser-less smoke test for C-1 Fix 3 flows: Reschedule (A), Reassign (B), Cancel (C).
import assert from "node:assert/strict";
import path from "node:path";
import { pathToFileURL, fileURLToPath } from "node:url";

const JS_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "frontend", "js");

class FakeClassList {
  constructor(node) { this.node = node; this.set = new Set(); }
  _sync() { this.node._class = Array.from(this.set).join(" "); }
  add(...c) { c.forEach((x) => x && this.set.add(x)); this._sync(); }
  remove(...c) { c.forEach((x) => this.set.delete(x)); this._sync(); }
  toggle(x, f) { const on = f === undefined ? !this.set.has(x) : Boolean(f); on ? this.set.add(x) : this.set.delete(x); this._sync(); return on; }
  contains(x) { return this.set.has(x); }
}

function matchSel(el, sel) {
  if (sel.startsWith("#")) return el.id === sel.slice(1);
  if (sel.startsWith(".")) return el.classList.contains(sel.slice(1));
  const mAttr = /^\[([^=\]]+)="([^"]*)"\]$/.exec(sel);
  if (mAttr) return el.attrs[mAttr[1]] === mAttr[2];
  return sel.split(",").map((s) => s.trim()).some((part) => (part.startsWith(".") || part.startsWith("#") || part.startsWith("[") ? matchSel(el, part) : el.tagName.toLowerCase() === part));
}

class FakeEl {
  constructor(tag) {
    this.tagName = tag.toUpperCase(); this.children = []; this.parentElement = null;
    this.attrs = {}; this.dataset = {}; this.style = {}; this.listeners = {};
    this.classList = new FakeClassList(this);
    this.id = ""; this.name = ""; this.type = ""; this.value = "";
    this.disabled = false; this.required = false; this.checked = false; this.selected = false;
    this._text = "";
  }
  get className() { return this._class || ""; }
  set className(v) { this.classList.set = new Set(String(v || "").split(/\s+/).filter(Boolean)); this._class = String(v || ""); }
  get textContent() { return this._text || this.children.map((c) => c.textContent || "").join(""); }
  set textContent(v) { this._text = String(v ?? ""); this.children = []; }
  get firstChild() { return this.children[0] || null; }
  get nextElementSibling() {
    if (!this.parentElement) return null;
    const idx = this.parentElement.children.indexOf(this);
    return this.parentElement.children[idx + 1] || null;
  }
  setAttribute(k, v) {
    this.attrs[k] = String(v);
    if (k === "id") this.id = String(v);
    if (k === "name") this.name = String(v);
    if (k === "type") this.type = String(v);
    if (k === "value") this.value = String(v);
  }
  removeAttribute(k) { delete this.attrs[k]; }
  appendChild(ch) {
    ch.parentElement = this;
    this.children.push(ch);
    if (this.tagName === "SELECT" && ch.tagName === "OPTION" && (ch.selected || !this.value)) this.value = ch.value;
    return ch;
  }
  append(...items) { items.forEach((x) => this.appendChild(typeof x === "string" ? doc.createTextNode(x) : x)); }
  removeChild(ch) { const i = this.children.indexOf(ch); if (i >= 0) { this.children.splice(i, 1); ch.parentElement = null; } return ch; }
  remove() { if (this.parentElement) this.parentElement.removeChild(this); }
  addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); }
  removeEventListener(ev, fn) { this.listeners[ev] = (this.listeners[ev] || []).filter((x) => x !== fn); }
  async dispatchEvent(ev) {
    ev.target = ev.target || this; ev.preventDefault ||= () => {}; ev.stopPropagation ||= () => {};
    for (const fn of [...(this.listeners[ev.type] || [])]) await fn(ev);
  }
  click() { return this.dispatchEvent({ type: "click" }); }
  focus() { this.focused = true; }
  closest(sel) { for (let p = this; p; p = p.parentElement) if (matchSel(p, sel)) return p; return null; }
  querySelectorAll(sel) {
    const out = [];
    const walk = (n) => { for (const c of n.children || []) { if (c.tagName !== "#TEXT" && matchSel(c, sel)) out.push(c); walk(c); } };
    walk(this); return out;
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
}

const roots = { "drawer-root": new FakeEl("div"), "modal-root": new FakeEl("div"), "toast-root": new FakeEl("div") };
const doc = {
  createElement: (t) => new FakeEl(t),
  createTextNode: (t) => ({ tagName: "#TEXT", textContent: String(t ?? ""), children: [] }),
  getElementById: (id) => roots[id] || null,
  addEventListener: () => {}, removeEventListener: () => {},
};
globalThis.document = doc;
globalThis.window = { location: { origin: "http://localhost:8010", href: "http://localhost:8010/" } };
globalThis.setTimeout = () => 0;

const calls = [];
let conflictMode = false;
const makeResp = (data, status = 200) => ({
  ok: status < 400,
  status,
  headers: new Headers({ "content-type": "application/json" }),
  json: async () => data,
  text: async () => JSON.stringify(data),
});

globalThis.fetch = async (url, opts = {}) => {
  const method = (opts.method || "GET").toUpperCase();
  const body = opts.body ? JSON.parse(opts.body) : null;
  calls.push({ url: String(url), method, body });
  const ok = makeResp;
  if (url.startsWith("/api/calendar/bookable-staff")) return ok([{ id: 2, code: "ST-2", full_name: "Dr. New" }, { id: 1, code: "ST-1", full_name: "Dr. Old" }]);
  if (url.startsWith("/api/calendar/availability")) return ok({ days: [{ date: "2026-12-10", slots: [{ date: "2026-12-10", start_time: "10:00", end_time: "10:45" }] }] });
  if (url.startsWith("/api/calendar/week")) return ok({ week_start: "2026-12-07", week_end: "2026-12-13", branch_today: "2026-12-09", branch_time: "09:00", grid_minutes: 15, centre_hours: { monday: { open: "09:00", close: "18:00" } }, staff: [{ id: 1, full_name: "Dr. Old" }], holidays: [], leave_blocks: [], working_hours_blocks: [], appointments: [] });
  if (url.startsWith("/api/calendar/today")) return ok({ local_date: "2026-12-09", local_time: "09:00", booked: [], arrived: [], no_show: [], cancelled: [] });
  if (url === "/api/appointments/1") return ok({ id: 1, code: "AP-000001", kind: "assessment", staff_id: 1, staff_name: "Dr. Old", patient_id: 5, patient_code: "PT-000001", patient_name: "Asha", patient_age: 34, patient_sex: "female", patient_masked_phone: "******3210", local_date: "2026-12-10", local_start_time: "10:00", local_end_time: "10:45", status: "booked", is_busy: false });
  if (url === "/api/appointments/2") return ok({ id: 2, code: "AP-000002", kind: "assessment", staff_id: 1, staff_name: "Dr. Old", patient_id: 5, patient_code: "PT-000001", patient_name: "Asha", patient_age: 34, patient_sex: "female", patient_masked_phone: "******3210", local_date: "2026-12-09", local_start_time: "11:00", local_end_time: "11:45", status: "arrived", is_busy: false });
  if (url === "/api/appointments/1/reschedule") return ok({ id: 1, code: "AP-000001", local_start_time: "10:00" });
  if (url === "/api/appointments/1/cancel") return ok({ id: 1, code: "AP-000001", status: "cancelled" });
  if (url.startsWith("/api/patients/5?")) return ok({ id: 5, code: "PT-000001", full_name: "Asha", date_of_birth: "1992-01-01", age: 34, sex: "female", phone: "9876543210", address_line: "1 Road", city: "BLR", status: "active", guardians: [], allergies: [] });
  if (url === "/api/patients/5") return ok({ id: 5, code: "PT-000001", full_name: "Asha", date_of_birth: "1992-01-01", age: 34, sex: "female", phone: "9876543210", address_line: "1 Road", city: "BLR", status: "active", guardians: [], allergies: [] });
  if (url === "/api/patients/5/episodes") return ok([{ id: 10, code: "EP-000001", status: "open", opened_at: "2026-12-08T09:00:00Z", clinicians: [{ id: 1, staff_id: 1, staff_name: "Dr. Old", role: "assessing_doctor" }], upcoming_booked_appointments: [{ id: 1, code: "AP-000001", staff_id: 1, kind: "assessment", local_date: "2026-12-10", local_start_time: "10:00", local_end_time: "10:45" }] }]);
  if (url.startsWith("/api/episodes/10/reassign-preview")) return ok({ episode_id: 10, episode_code: "EP-000001", role: "assessing_doctor", current_staff_id: 1, current_staff_name: "Dr. Old", upcoming_booked_appointments: [{ id: 1, code: "AP-000001", staff_id: 1, kind: "assessment", local_date: "2026-12-10", local_start_time: "10:00", local_end_time: "10:45" }], arrived_today_count: 0 });
  if (url === "/api/episodes/10/reassign") {
    if (conflictMode) return ok({ error: { code: "REASSIGN_APPOINTMENT_CONFLICT", message: "Conflict on moved slot.", conflicts: [{ appointment_id: 1, reason: "Dr. New is busy at 10:00." }] } }, 409);
    return ok({ moved_appointment_ids: [1], unmoved_appointments: [] });
  }
  return ok({});
};

const { setValidationCatalogue } = await import(pathToFileURL(path.join(JS_ROOT, "validate.js")).href);
setValidationCatalogue({
  max_body_bytes: 1048576,
  rules: {
    reason_500: { kind: "reason", min_length: 10, max_length: 500, multiline: true, reject_repeated_char: true, message: "Please enter a clear reason between 10 and 500 characters." },
    booking_date: { kind: "date" },
    search_query: { max_length: 100 },
  },
});

const { openRescheduleModal } = await import(pathToFileURL(path.join(JS_ROOT, "screens", "calendar_booking.js")).href);
const { renderCalendarScreen } = await import(pathToFileURL(path.join(JS_ROOT, "screens", "calendar.js")).href);
const { renderPatientRecordScreen } = await import(pathToFileURL(path.join(JS_ROOT, "screens", "patient_record.js")).href);

const flush = () => new Promise((r) => setImmediate(r));
const ctx = { me: { staff_id: 99, permissions: { "calendar.book": "edit", "patients.register": "edit", "patients.list": "view", admin: "edit" }, roles: [{ name: "Admin" }] }, navigate: () => {} };

// Flow A: Reschedule opens without ReferenceError, excludes own slot, and saves POST .../reschedule
openRescheduleModal(ctx, { id: 1, code: "AP-000001", kind: "assessment", staff_id: 1, staff_name: "Dr. Old", local_date: "2026-12-10", local_start_time: "10:00" });
for (let i = 0; i < 6; i += 1) await flush();
assert(calls.some((c) => c.url.includes("/api/calendar/availability") && c.url.includes("exclude_appointment_id=1")), "availability should exclude own slot");
const rsForm = roots["modal-root"].querySelector("form");
assert(rsForm, "reschedule form rendered");
rsForm.querySelector("#rs-reason").value = "Patient asked to move time slot";
await rsForm.dispatchEvent({ type: "submit" });
assert(calls.some((c) => c.method === "POST" && c.url === "/api/appointments/1/reschedule"), "POST /reschedule called");

// Flow B: Reassign opens without fReason error, shows keep/move, handles 409 conflict & success
const ptHost = new FakeEl("div");
renderPatientRecordScreen(ptHost, ctx, 5);
for (let i = 0; i < 6; i += 1) await flush();
const raBtn = ptHost.querySelectorAll("button").find((b) => b.textContent === "Reassign doctor or therapist");
assert(raBtn, "reassign menu button rendered");
await raBtn.click();
for (let i = 0; i < 6; i += 1) await flush();
const raForm = roots["modal-root"].querySelector("form");
assert(raForm && raForm.querySelector("#ra-reason"), "reassign modal renders fReason");
assert(raForm.textContent.includes("Keep them with Dr. Old") && raForm.textContent.includes("Move them to Dr. New"), "keep/move choices rendered");
raForm.querySelector("#ra-staff").value = "2";
await raForm.querySelector("#ra-staff").dispatchEvent({ type: "change" });
const moveRadio = raForm.querySelector("#ra-appt-move");
assert(moveRadio, "move radio rendered");
moveRadio.checked = true;
await moveRadio.dispatchEvent({ type: "change" });
raForm.querySelector("#ra-reason").value = "Doctor reassignment requested by patient";
conflictMode = true;
await raForm.dispatchEvent({ type: "submit" });
for (let i = 0; i < 4; i += 1) await flush();
assert(raForm.textContent.includes("Conflict on moved slot."), "409 conflict rendered");
conflictMode = false;
await raForm.dispatchEvent({ type: "submit" });
for (let i = 0; i < 4; i += 1) await flush();
assert(calls.some((c) => c.method === "POST" && c.url === "/api/episodes/10/reassign"), "POST /reassign called");

// Flow C: Cancel booked rejects invalid reason inline with zero fetch, accepts valid reason & sends POST /cancel; arrived hides cancel
const calHost = new FakeEl("div");
renderCalendarScreen(calHost, ctx);
for (let i = 0; i < 6; i += 1) await flush();
const apptBlock = calHost.querySelectorAll("button").find((b) => b.classList.contains("cal-slot-overlay") || true);
// Open booked appointment drawer via Today queue or trigger direct drawer flow via mocked week appointment
calls.length = 0;
const calHost2 = new FakeEl("div");
globalThis.fetch = ((orig) => async (url, opts) => {
  if (url.startsWith("/api/calendar/week")) {
    return makeResp({ week_start: "2026-12-07", week_end: "2026-12-13", branch_today: "2026-12-09", branch_time: "09:00", grid_minutes: 15, centre_hours: { thursday: { open: "09:00", close: "18:00" } }, staff: [{ id: 1, full_name: "Dr. Old" }], holidays: [], leave_blocks: [], working_hours_blocks: [], appointments: [{ id: 1, code: "AP-000001", kind: "assessment", staff_id: 1, staff_name: "Dr. Old", patient_name: "Asha", local_date: "2026-12-10", local_start_time: "10:00", local_end_time: "10:45", status: "booked", is_busy: false }, { id: 2, code: "AP-000002", kind: "assessment", staff_id: 1, staff_name: "Dr. Old", patient_name: "Asha", local_date: "2026-12-09", local_start_time: "11:00", local_end_time: "11:45", status: "arrived", is_busy: false }] });
  }
  return orig(url, opts);
})(globalThis.fetch);
renderCalendarScreen(calHost2, ctx);
for (let i = 0; i < 6; i += 1) await flush();
const bookedBtn = calHost2.querySelectorAll(".cal-appt-block").find((b) => b.textContent.includes("10:00"));
assert(bookedBtn, "booked block rendered");
await bookedBtn.click();
for (let i = 0; i < 6; i += 1) await flush();
const cancelBtn = roots["drawer-root"].querySelectorAll("button").find((b) => b.textContent === "Cancel appointment");
assert(cancelBtn, "Cancel appointment button present");
cancelBtn.click();
await flush();
const confirmBtn = roots["modal-root"].querySelectorAll("button").find((b) => b.textContent === "Confirm cancellation");
const reasonTa = roots["modal-root"].querySelector("#confirm-reason");
assert(confirmBtn && reasonTa, "confirm dialog opened with reason field");
reasonTa.value = "short";
confirmBtn.click();
await flush();
assert(!calls.some((c) => c.url.includes("/cancel")), "invalid reason must not POST cancel");
assert(roots["modal-root"].querySelector(".field-error")?.textContent.length > 0, "inline error shown for short reason");
reasonTa.value = "Patient cancelled due to unexpected travel";
confirmBtn.click();
for (let i = 0; i < 6; i += 1) await flush();
assert(calls.some((c) => c.method === "POST" && c.url === "/api/appointments/1/cancel" && c.body.reason === "Patient cancelled due to unexpected travel"), "valid reason sends POST /cancel");

const arrivedBtn = calHost2.querySelectorAll(".cal-appt-block").find((b) => b.textContent.includes("11:00"));
await arrivedBtn.click();
for (let i = 0; i < 6; i += 1) await flush();
assert(!roots["drawer-root"].querySelectorAll("button").some((b) => b.textContent === "Cancel appointment"), "arrived hides cancel button");
assert(roots["drawer-root"].textContent.includes("Checked-in appointments cannot be cancelled."), "arrived shows notice");

console.log("Browser-less smoke tests A, B, C passed.");
