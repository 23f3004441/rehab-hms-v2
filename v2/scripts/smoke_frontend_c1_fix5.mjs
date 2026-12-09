#!/usr/bin/env node
// Browser-less smoke test for C-1 Fix 5: simplified roles (Responsible doctor, Therapist), shared role map, and Episodes card.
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
  {
    id: 11,
    code: "EP-000002",
    status: "closed",
    opened_at: "2026-11-01T09:00:00Z",
    closed_at: "2026-11-20T09:00:00Z",
    clinicians: [
      { id: 4, staff_id: 1, staff_name: "DocOne", role: "assessing_doctor" },
      { id: 5, staff_id: 2, staff_name: "DocTwo", role: "owner_doctor" },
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

globalThis.fetch = async (url) => {
  if (url === "/api/calendar/bookable-staff?kind=assessment") {
    return makeResp([
      { id: 1, code: "ST-1", full_name: "DocOne" },
      { id: 2, code: "ST-2", full_name: "DocTwo" },
    ]);
  }
  if (url === "/api/calendar/bookable-staff?kind=session") {
    return makeResp([
      { id: 3, code: "ST-3", full_name: "TherOne" },
      { id: 4, code: "ST-4", full_name: "TherTwo" },
    ]);
  }
  if (url === "/api/episodes/10/reassign-preview?role=owner_doctor") {
    return makeResp({
      episode_id: 10,
      episode_code: "EP-000001",
      role: "owner_doctor",
      current_staff_id: 2,
      current_staff_name: "DocTwo",
      upcoming_booked_appointments: [
        { id: 101, code: "AP-000101", staff_id: 2, kind: "follow_up", local_date: "2026-12-10", local_start_time: "10:00", local_end_time: "10:20" },
        { id: 102, code: "AP-000102", staff_id: 2, kind: "reconsultation", local_date: "2026-12-11", local_start_time: "11:00", local_end_time: "11:45" },
      ],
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
    episodesState = [
      {
        ...episodesState[0],
        clinicians: [
          { id: 1, staff_id: 1, staff_name: "DocOne", role: "assessing_doctor" },
          { id: 6, staff_id: 1, staff_name: "DocOne", role: "owner_doctor" },
          { id: 3, staff_id: 3, staff_name: "TherOne", role: "treating_therapist" },
        ],
      },
      episodesState[1],
    ];
    return makeResp({
      episode: episodesState[0],
      moved_appointment_ids: [101, 102],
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

const { EPISODE_ROLE_LABELS, formatEpisodeRoleLabel } = await import(pathToFileURL(path.join(JS_ROOT, "ui.js")).href);
assert.equal(EPISODE_ROLE_LABELS.assessing_doctor, "Assessing doctor");
assert.equal(EPISODE_ROLE_LABELS.owner_doctor, "Responsible doctor");
assert.equal(EPISODE_ROLE_LABELS.treating_therapist, "Therapist");
assert.equal(formatEpisodeRoleLabel("owner_doctor"), "Responsible doctor");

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

// R3: Episodes card shows Assessed by, Responsible doctor, and Therapist (only when present)
assert(ptHost.textContent.includes("Assessed by DocOne | Responsible doctor: DocTwo | Therapist: TherOne"), "Episode 1 shows all three read-only clinician labels");
assert(ptHost.textContent.includes("Assessed by DocOne | Responsible doctor: DocTwo"), "Episode 2 omits Therapist when unassigned");
assert(!ptHost.textContent.includes("Therapist: undefined"), "No undefined therapist shown");

// R2: No raw role keys on screen
for (const rawKey of ["assessing_doctor", "owner_doctor", "treating_therapist"]) {
  assert(!ptHost.textContent.includes(rawKey), `Raw key ${rawKey} must not appear in Episodes card`);
}

// Open Reassign dialog
const openBtn = ptHost.querySelectorAll("button").find((b) => b.textContent === "Reassign doctor or therapist");
assert(openBtn, "Reassign menu button present");
await openBtn.click();
for (let i = 0; i < 6; i += 1) await flush();

const form = roots["modal-root"].querySelector("form");
const roleSel = form.querySelector("#ra-role");
const opts = roleSel.querySelectorAll("option");

// R1: Dialog offers ONLY Responsible doctor and Therapist
assert.equal(opts.length, 2, "Only 2 roles offered in Reassign dialog");
assert.deepEqual(opts.map((o) => o.value), ["owner_doctor", "treating_therapist"]);
assert.equal(opts[0].textContent, "Responsible doctor (currently DocTwo)");
assert.equal(opts[1].textContent, "Therapist (currently TherOne)");
assert(
  form.textContent.includes("Responsible doctor: the doctor in charge of this patient's care now. Therapist: who delivers the sessions."),
  "Updated role help text shown"
);

// R2: No raw role keys in dialog text
for (const rawKey of ["assessing_doctor", "owner_doctor", "treating_therapist"]) {
  assert(!form.textContent.includes(rawKey), `Raw key ${rawKey} must not appear in dialog`);
}

// Submit reassign of Responsible doctor from DocTwo to DocOne moving 2 appointments
const staffSel = form.querySelector("#ra-staff");
staffSel.value = "1";
await staffSel.dispatchEvent({ type: "change" });
const moveRadio = form.querySelector("#ra-appt-move");
moveRadio.checked = true;
await moveRadio.dispatchEvent({ type: "change" });
form.querySelector("#ra-reason").value = "Handing over care to DocOne";
await form.dispatchEvent({ type: "submit" });
for (let i = 0; i < 8; i += 1) await flush();

const toastText = roots["toast-root"].textContent;
assert(
  toastText.includes("Responsible doctor changed from DocTwo to DocOne. 2 appointments moved, 0 kept."),
  `Expected exact success toast, got: ${toastText}`
);
for (const rawKey of ["assessing_doctor", "owner_doctor", "treating_therapist"]) {
  assert(!toastText.includes(rawKey), `Raw key ${rawKey} must not appear in toast`);
}
assert(ptHost.textContent.includes("Assessed by DocOne | Responsible doctor: DocOne | Therapist: TherOne"), "Episodes card updated while Assessed by remained DocOne");

console.log("C-1 Fix 5 browser-less smoke tests passed.");
