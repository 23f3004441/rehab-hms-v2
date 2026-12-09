#!/usr/bin/env node
// Browser-less smoke test for C-1 Fix 4 (Reassign doctor or therapist dialog usability).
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
    if (this.tagName === "SELECT" && ch.tagName === "OPTION" && (ch.selected || this.children.length === 1)) this.value = ch.value;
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
let serverErrorMode = ""; // "", "conflict", "same"
let episodesState = [
  {
    id: 10,
    code: "EP-000001",
    status: "open",
    opened_at: "2026-12-08T09:00:00Z",
    clinicians: [
      { id: 1, staff_id: 1, staff_name: "DocOne", role: "assessing_doctor" },
      { id: 2, staff_id: 2, staff_name: "DocTwo", role: "owner_doctor" },
      { id: 3, staff_id: 3, staff_name: "TherOne", role: "treating_therapist" },
    ],
    upcoming_booked_appointments: [],
  },
];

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
  if (url === "/api/calendar/bookable-staff?kind=assessment") {
    return makeResp([
      { id: 1, code: "ST-1", full_name: "DocOne" },
      { id: 2, code: "ST-2", full_name: "DocTwo" },
    ]);
  }
  if (url === "/api/calendar/bookable-staff?kind=session") {
    return makeResp([{ id: 3, code: "ST-3", full_name: "TherOne" }]);
  }
  if (url === "/api/episodes/10/reassign-preview?role=assessing_doctor") {
    return makeResp({
      episode_id: 10,
      episode_code: "EP-000001",
      role: "assessing_doctor",
      current_staff_id: 1,
      current_staff_name: "DocOne",
      upcoming_booked_appointments: [
        { id: 101, code: "AP-000101", staff_id: 1, kind: "follow_up", local_date: "2026-12-10", local_start_time: "10:00", local_end_time: "10:20" },
      ],
      arrived_today_count: 1,
    });
  }
  if (url === "/api/episodes/10/reassign-preview?role=owner_doctor") {
    return makeResp({
      episode_id: 10,
      episode_code: "EP-000001",
      role: "owner_doctor",
      current_staff_id: 2,
      current_staff_name: "DocTwo",
      upcoming_booked_appointments: [],
      arrived_today_count: 0,
    });
  }
  if (url === "/api/episodes/10/reassign-preview?role=treating_therapist") {
    return makeResp({
      episode_id: 10,
      episode_code: "EP-000001",
      role: "treating_therapist",
      current_staff_id: 3,
      current_staff_name: "TherOne",
      upcoming_booked_appointments: [],
      arrived_today_count: 0,
    });
  }
  if (url === "/api/episodes/20/reassign-preview?role=assessing_doctor") {
    return makeResp({
      episode_id: 20,
      episode_code: "EP-000002",
      role: "assessing_doctor",
      current_staff_id: 2,
      current_staff_name: "DocTwo",
      upcoming_booked_appointments: [],
      arrived_today_count: 0,
    });
  }
  if (url === "/api/patients/5" || url.startsWith("/api/patients/5?")) {
    return makeResp({
      id: 5,
      code: "PT-000001",
      full_name: "Asha",
      date_of_birth: "1992-01-01",
      age: 34,
      sex: "female",
      phone: "9876543210",
      address_line: "1 Road",
      city: "BLR",
      status: "active",
      guardians: [],
      allergies: [],
    });
  }
  if (url === "/api/patients/5/episodes") {
    return makeResp(episodesState);
  }
  if (url === "/api/episodes/10/reassign") {
    if (serverErrorMode === "conflict") {
      return makeResp(
        {
          error: {
            code: "REASSIGN_APPOINTMENT_CONFLICT",
            message: "One or more selected appointments cannot be moved to the new clinician.",
            conflicts: [{ appointment_id: 101, code: "AP-000101", local_date: "2026-12-10", local_start_time: "10:00", reason: "DocTwo is on approved leave." }],
          },
        },
        409
      );
    }
    if (serverErrorMode === "same") {
      return makeResp(
        { error: { code: "REASSIGN_SAME_CLINICIAN", message: "DocOne already holds the assessing doctor role for this episode." } },
        409
      );
    }
    episodesState = [
      {
        ...episodesState[0],
        clinicians: [
          { id: 4, staff_id: 2, staff_name: "DocTwo", role: "assessing_doctor" },
          { id: 2, staff_id: 2, staff_name: "DocTwo", role: "owner_doctor" },
          { id: 3, staff_id: 3, staff_name: "TherOne", role: "treating_therapist" },
        ],
      },
    ];
    return makeResp({
      episode: episodesState[0],
      moved_appointment_ids: [101],
      kept_appointment_ids: [],
      unmoved_appointments: [],
    });
  }
  return makeResp({});
};

const { setValidationCatalogue } = await import(pathToFileURL(path.join(JS_ROOT, "validate.js")).href);
setValidationCatalogue({
  max_body_bytes: 1048576,
  rules: {
    reason_500: {
      kind: "reason",
      min_length: 10,
      max_length: 500,
      multiline: true,
      reject_repeated_char: true,
      message: "Please enter a clear reason between 10 and 500 characters.",
    },
  },
});

const { renderPatientRecordScreen } = await import(pathToFileURL(path.join(JS_ROOT, "screens", "patient_record.js")).href);
const flush = () => new Promise((r) => setImmediate(r));
const ctx = {
  me: {
    staff_id: 99,
    permissions: { "calendar.book": "edit", "patients.register": "edit", "patients.list": "view", admin: "edit" },
    roles: [{ name: "Admin" }],
  },
  navigate: () => {},
};

const ptHost = new FakeEl("div");
renderPatientRecordScreen(ptHost, ctx, 5);
for (let i = 0; i < 6; i += 1) await flush();

const openBtn = ptHost.querySelectorAll("button").find((b) => b.textContent === "Reassign doctor or therapist");
assert(openBtn, "Reassign menu action rendered");
await openBtn.click();
for (let i = 0; i < 6; i += 1) await flush();

const form = roots["modal-root"].querySelector("form");
assert(form, "Reassign modal form rendered");

// R1: Single episode plain text + role options show current holder + help text
assert(!form.querySelector("#ra-ep"), "Single episode must render as plain text, not dropdown");
assert(form.querySelector("#ra-ep-text")?.textContent.includes("EP-000001"), "Episode plain text rendered");
const roleSel = form.querySelector("#ra-role");
assert(roleSel, "Multiple role choices render dropdown");
const roleOptLabels = roleSel.querySelectorAll("option").map((o) => o.textContent);
assert(roleOptLabels.includes("Assessing doctor (currently DocOne)"), "Assessing doctor option shows current holder");
assert(roleOptLabels.includes("Owner doctor (currently DocTwo)"), "Owner doctor option shows current holder");
assert(roleOptLabels.includes("Treating therapist (currently TherOne)"), "Treating therapist option shows current holder");
assert(
  form.textContent.includes("Assessing doctor: who examined the patient first. Owner doctor: who is responsible for the care now. Therapist roles: who delivers the sessions."),
  "Role help line displayed"
);

// R2: New clinician excludes current holder (DocOne excluded for assessing_doctor)
const staffSel = form.querySelector("#ra-staff");
const staffVals1 = staffSel.querySelectorAll("option").map((o) => o.value);
assert(!staffVals1.includes("1") && staffVals1.includes("2"), "Current assessing_doctor DocOne excluded from New clinician list");

// R5: Appointments section lists upcoming booked appointments + arrived today note + no default selected
assert(form.textContent.includes("Arrived appointments today are never touched"), "Arrived today note shown");
assert(form.textContent.includes("2026-12-10 10:00 - 10:20 | follow up (AP-000101)"), "Upcoming appointment date/time/kind listed");
const keepRadio = form.querySelector("#ra-appt-keep");
const moveRadio = form.querySelector("#ra-appt-move");
assert(keepRadio && moveRadio && !keepRadio.checked && !moveRadio.checked, "No default selected on keep/move radios");
assert(form.textContent.includes("Keep them with DocOne") && form.textContent.includes("Move them to new clinician"), "Keep/Move labels shown");

// Selecting staff updates Move label
staffSel.value = "2";
await staffSel.dispatchEvent({ type: "change" });
assert(form.textContent.includes("Move them to DocTwo"), "Move label updates with selected clinician");

// R5: Confirm blocked with inline error when no radio choice selected
const reasonTa = form.querySelector("#ra-reason");
reasonTa.value = "Valid reassignment reason over ten chars";
await form.dispatchEvent({ type: "submit" });
await flush();
assert(!calls.some((c) => c.method === "POST" && c.url.includes("/reassign")), "Confirm blocked when appointment choice missing");
assert(form.querySelector("#ra-appts-error")?.textContent.includes("Choose whether to keep or move"), "Inline error shown when choice missing");

// R2 + R6: Switching to owner_doctor rebuilds clinician list (DocTwo excluded, DocOne included) and shows Nothing to move
roleSel.value = "owner_doctor";
await roleSel.dispatchEvent({ type: "change" });
for (let i = 0; i < 6; i += 1) await flush();
const staffVals2 = staffSel.querySelectorAll("option").map((o) => o.value);
assert(!staffVals2.includes("2") && staffVals2.includes("1"), "Rebuilt New clinician list excludes DocTwo and includes DocOne");
assert(form.textContent.includes("No upcoming booked appointments with DocTwo. Nothing to move."), "Empty appointments message shown for owner_doctor");

// R3: Switching to treating_therapist (only TherOne exists) -> No other eligible clinician available + Confirm disabled
roleSel.value = "treating_therapist";
await roleSel.dispatchEvent({ type: "change" });
for (let i = 0; i < 6; i += 1) await flush();
const submitBtn = form.querySelectorAll("button").find((b) => b.type === "submit");
assert(form.textContent.includes("No other eligible clinician available"), "Empty eligible clinician message shown");
assert(submitBtn.disabled === true, "Confirm button disabled when no other eligible clinician");

// Switch back to assessing_doctor for validation, conflict, same-clinician, and success tests
roleSel.value = "assessing_doctor";
await roleSel.dispatchEvent({ type: "change" });
for (let i = 0; i < 6; i += 1) await flush();
assert(submitBtn.disabled === false, "Confirm re-enabled when eligible clinician exists");

// R10: Reason < 10 and > 500 refused inline without POST
staffSel.value = "2";
await staffSel.dispatchEvent({ type: "change" });
const moveRadio2 = form.querySelector("#ra-appt-move");
moveRadio2.checked = true;
await moveRadio2.dispatchEvent({ type: "change" });

reasonTa.value = "too short";
await form.dispatchEvent({ type: "submit" });
await flush();
assert(!calls.some((c) => c.method === "POST" && c.url.includes("/reassign")), "Short reason must not POST");
assert(reasonTa.closest(".form-field")?.querySelector(".field-error")?.textContent.length > 0, "Inline error shown for short reason");

reasonTa.value = "Reason text ".repeat(45); // 540 chars > 500
await form.dispatchEvent({ type: "submit" });
await flush();
assert(!calls.some((c) => c.method === "POST" && c.url.includes("/reassign")), "Over-500 reason must not POST");
assert(reasonTa.closest(".form-field")?.querySelector(".field-error")?.textContent.length > 0, "Inline error shown for >500 reason");

// C: Server 409 REASSIGN_SAME_CLINICIAN shown inside dialog
reasonTa.value = "Transferring assessing doctor due to schedule change";
serverErrorMode = "same";
await form.dispatchEvent({ type: "submit" });
for (let i = 0; i < 4; i += 1) await flush();
assert(form.querySelector(".error-box")?.textContent.includes("already holds"), "REASSIGN_SAME_CLINICIAN shown inside dialog");

// R8: 409 REASSIGN_APPOINTMENT_CONFLICT lists clashing appointment and why
serverErrorMode = "conflict";
await form.dispatchEvent({ type: "submit" });
for (let i = 0; i < 4; i += 1) await flush();
assert(form.textContent.includes("AP-000101") && form.textContent.includes("DocTwo is on approved leave."), "Conflict lists appointment code and reason");
assert(form.querySelectorAll("button").some((b) => b.textContent === "Pick a new time"), "Reschedule action offered on conflict");

// R11: Success toast names change + counts and Episodes card refreshes
serverErrorMode = "";
await form.dispatchEvent({ type: "submit" });
for (let i = 0; i < 8; i += 1) await flush();
assert(roots["toast-root"].textContent.includes("Assessing doctor changed from DocOne to DocTwo. 1 appointment moved, 0 kept."), "Success toast names role, clinicians, and counts");
assert(ptHost.textContent.includes("assessing doctor: DocTwo"), "Episodes card refreshed with new clinician");

// Multi-episode test: 2 episodes renders #ra-ep dropdown
episodesState = [
  episodesState[0],
  { id: 20, code: "EP-000002", status: "open", opened_at: "2026-12-09T09:00:00Z", clinicians: [{ id: 5, staff_id: 2, staff_name: "DocTwo", role: "assessing_doctor" }] },
];
const ptHost2 = new FakeEl("div");
renderPatientRecordScreen(ptHost2, ctx, 5);
for (let i = 0; i < 6; i += 1) await flush();
const openBtn2 = ptHost2.querySelectorAll("button").find((b) => b.textContent === "Reassign doctor or therapist");
await openBtn2.click();
for (let i = 0; i < 6; i += 1) await flush();
const form2 = roots["modal-root"].querySelector("form");
const epSel2 = form2.querySelector("#ra-ep");
assert(epSel2, "Multiple episodes render #ra-ep dropdown");
epSel2.value = "20";
await epSel2.dispatchEvent({ type: "change" });
for (let i = 0; i < 6; i += 1) await flush();
assert(form2.querySelector("#ra-role").querySelectorAll("option")[0].textContent === "Assessing doctor (currently DocTwo)", "Changing episode updates role holder label");

console.log("C-1 Fix 4 browser-less smoke tests passed.");
