#!/usr/bin/env node
// Browser-less smoke tests for C-1 Fix 6 (Parts B & C): hidden below-edit controls, muted reason notes,
// plain permission error text, and doctor-named Break bands in All staff Week/Day views.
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

function matchSingleSel(el, part) {
  if (part.startsWith("#")) return el.id === part.slice(1);
  if (part.startsWith(".")) return el.classList.contains(part.slice(1));
  if (part.startsWith("[") && part.endsWith("]")) {
    const inner = part.slice(1, -1);
    const eq = inner.indexOf("=");
    if (eq > 0) {
      const attrName = inner.slice(0, eq);
      let attrVal = inner.slice(eq + 1);
      if (attrVal.startsWith('"') && attrVal.endsWith('"')) attrVal = attrVal.slice(1, -1);
      return el.attrs[attrName] === attrVal;
    }
    return Object.prototype.hasOwnProperty.call(el.attrs, inner);
  }
  return el.tagName.toLowerCase() === part;
}

function matchSel(el, sel) {
  return sel.split(",").map((s) => s.trim()).some((part) => matchSingleSel(el, part));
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
  set className(v) {
    this.classList.set = new Set(String(v || "").split(" ").map((s) => s.trim()).filter(Boolean));
    this._class = String(v || "");
  }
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

const STAFF_LIST = [
  { id: 1, code: "STF-000001", full_name: "DocOne", designation: "Physiatrist", roles: ["Doctor"] },
  { id: 2, code: "STF-000002", full_name: "DocTwo", designation: "Physiatrist", roles: ["Doctor"] },
];

const SAMPLE_APPT = {
  id: 501,
  code: "AP-000501",
  patient_id: 101,
  patient_name: "Meera Patient",
  patient_code: "PT-000101",
  staff_id: 1,
  staff_name: "DocOne",
  kind: "assessment",
  status: "booked",
  local_date: "2026-06-08",
  local_start_time: "10:00",
  local_end_time: "10:45",
  starts_at: "2026-06-08T04:30:00Z",
  ends_at: "2026-06-08T05:15:00Z",
  not_arrived_yet: true,
  is_masked: false,
};

let force403OnWrite = false;

function buildFetchMock() {
  return async (url, init = {}) => {
    const method = (init.method || "GET").toUpperCase();
    const jsonResp = (data, status = 200) => ({
      ok: status >= 200 && status < 300,
      status,
      headers: { get: () => "application/json" },
      json: async () => data,
    });

    if (force403OnWrite && ["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
      return jsonResp(
        { error: { code: "PERMISSION_DENIED", message: "Missing permission calendar.book (edit)" } },
        403
      );
    }

    if (url.startsWith("/api/calendar/bookable-staff")) {
      return jsonResp(STAFF_LIST);
    }
    if (url.startsWith("/api/calendar/week")) {
      const qs = new URLSearchParams(url.split("?")[1] || "");
      const sf = qs.get("staff_id") ? Number(qs.get("staff_id")) : null;
      const filteredStaff = sf ? STAFF_LIST.filter((s) => s.id === sf) : STAFF_LIST;
      return jsonResp({
        week_start: "2026-06-08",
        week_end: "2026-06-14",
        branch_today: "2026-06-08",
        branch_time: "09:00",
        grid_minutes: 15,
        centre_hours: {
          monday: { open: "09:00", close: "17:00" },
          tuesday: { open: "09:00", close: "17:00" },
          wednesday: { open: "09:00", close: "17:00" },
          thursday: { open: "09:00", close: "17:00" },
          friday: { open: "09:00", close: "17:00" },
          saturday: { open: "09:00", close: "17:00" },
          sunday: { open: null, close: null },
        },
        staff: filteredStaff,
        holidays: [{ id: 1, holiday_date: "2026-06-10", name: "Founder Day" }],
        leave_blocks: [{ id: 1, staff_id: 1, staff_name: "DocOne", leave_type_value: "Casual Leave", from_date: "2026-06-09", to_date: "2026-06-09", status: "approved" }],
        working_hours_blocks: [
          { staff_id: 1, weekday: 0, start_time: "09:00", end_time: "17:00", break_start: "13:00", break_end: "13:30" },
          { staff_id: 2, weekday: 0, start_time: "09:00", end_time: "17:00", break_start: "14:00", break_end: "14:30" },
        ].filter((b) => sf === null || b.staff_id === sf),
        appointments: [SAMPLE_APPT].filter((a) => sf === null || a.staff_id === sf),
      });
    }
    if (url.startsWith("/api/calendar/day")) {
      const qs = new URLSearchParams(url.split("?")[1] || "");
      const sf = qs.get("staff_id") ? Number(qs.get("staff_id")) : null;
      const filteredStaff = sf ? STAFF_LIST.filter((s) => s.id === sf) : STAFF_LIST;
      return jsonResp({
        date: "2026-06-08",
        branch_today: "2026-06-08",
        branch_time: "09:00",
        grid_minutes: 15,
        centre_hours: { open: "09:00", close: "17:00" },
        is_holiday: false,
        holiday_name: null,
        staff: filteredStaff,
        leave_blocks: [],
        working_hours_blocks: [
          { staff_id: 1, start_time: "09:00", end_time: "17:00", break_start: "13:00", break_end: "13:30" },
          { staff_id: 2, start_time: "09:00", end_time: "17:00", break_start: "14:00", break_end: "14:30" },
        ].filter((b) => sf === null || b.staff_id === sf),
        appointments: [SAMPLE_APPT].filter((a) => sf === null || a.staff_id === sf),
      });
    }
    if (url === "/api/calendar/today") {
      return jsonResp({
        local_date: "2026-06-08",
        local_time: "10:15",
        booked: [SAMPLE_APPT],
        arrived: [],
        no_show: [],
        cancelled: [],
      });
    }
    if (url.startsWith("/api/calendar/availability")) {
      return jsonResp({
        staff_id: 1,
        kind: "assessment",
        days: [{ date: "2026-06-08", slots: [{ date: "2026-06-08", start_time: "11:00", end_time: "11:45" }] }],
      });
    }
    if (url === `/api/appointments/${SAMPLE_APPT.id}`) {
      return jsonResp(SAMPLE_APPT);
    }
    if (url.startsWith("/api/followups")) {
      return jsonResp({
        items: [
          {
            id: 71,
            patient_id: 101,
            patient_code: "PT-000101",
            patient_name: "Meera Patient",
            patient_masked_phone: "******2101",
            episode_code: "EP-000001",
            check_label: "Week 2 review",
            due_on: "2026-06-12",
            overdue: false,
            status: "due",
            reminder_count: 0,
            last_reminder_at: null,
            appointment_id: null,
          },
        ],
        total: 1,
        page: 1,
        page_size: 25,
      });
    }
    if (url === "/api/patients/options") {
      return jsonResp({ id_type: [], referral_source: [], guardian_relationship: [], sex: ["female", "male", "other"], no_id_basis: [] });
    }
    if (url.startsWith("/api/patients/101/episodes")) {
      return jsonResp([
        {
          id: 10,
          code: "EP-000001",
          status: "open",
          opened_at: "2026-06-08T04:00:00Z",
          closed_at: null,
          clinicians: [
            { id: 1, staff_id: 1, staff_name: "DocOne", role: "assessing_doctor" },
            { id: 2, staff_id: 1, staff_name: "DocOne", role: "owner_doctor" },
          ],
        },
      ]);
    }
    if (url.startsWith("/api/patients/101")) {
      return jsonResp({
        id: 101,
        code: "PT-000101",
        full_name: "Meera Patient",
        age: 35,
        dob_is_approximate: false,
        date_of_birth: "1991-01-01",
        sex: "female",
        phone: "9876542101",
        home_branch_id: 1,
        home_branch_name: "Main Centre",
        status: "active",
        guardians: [],
        allergies: [],
        has_severe_allergy: false,
      });
    }
    if (url.startsWith("/api/patients?status=active")) {
      return jsonResp({
        items: [{ id: 101, code: "PT-000101", full_name: "Meera Patient", age: 35, masked_phone: "******2101" }],
      });
    }
    if (url.startsWith("/api/episodes/10/reassign-preview")) {
      return jsonResp({
        episode_id: 10,
        role: "owner_doctor",
        current_staff_id: 1,
        current_staff_name: "DocOne",
        upcoming_booked_appointments: [],
        arrived_today_count: 0,
      });
    }
    if (url.startsWith("/api/staff")) {
      return jsonResp({ items: STAFF_LIST });
    }
    return jsonResp({});
  };
}

globalThis.fetch = buildFetchMock();

const tick = () => new Promise((r) => setTimeout(r, 0));
async function settle() {
  for (let i = 0; i < 8; i += 1) await new Promise((r) => Promise.resolve().then(r));
}

const uiMod = await import(pathToFileURL(path.join(JS_ROOT, "ui.js")).href);
const validateMod = await import(pathToFileURL(path.join(JS_ROOT, "validate.js")).href);
const calMod = await import(pathToFileURL(path.join(JS_ROOT, "screens", "calendar.js")).href);
const ptRecMod = await import(pathToFileURL(path.join(JS_ROOT, "screens", "patient_record.js")).href);
const bookingMod = await import(pathToFileURL(path.join(JS_ROOT, "screens", "calendar_booking.js")).href);

validateMod.setValidationCatalogue({
  max_body_bytes: 1048576,
  rules: {
    booking_date: { kind: "date", html_type: "date", min: "2026-06-08", max: "2026-09-06", message: "Pick booking date." },
    reason_long: { kind: "text", multiline: true, min_length: 10, max_length: 2000, message: "Enter 10+ chars." },
    reason_500: { kind: "text", multiline: true, min_length: 10, max_length: 500, message: "Enter 10..500 chars." },
    search_query: { kind: "text", max_length: 100 },
  },
});

function makeCtx(calLevel, { roles = [{ id: 2, name: "Doctor" }] } = {}) {
  return {
    me: {
      staff_id: 1,
      username: "user1",
      full_name: "Test User",
      roles,
      permissions: {
        "patients.list": "view",
        "patients.register": "view",
        "patients.see_all": "yes",
        "calendar.book": calLevel,
      },
      menu: ["Home", "Patients", "Calendar"],
    },
    calendarTab: "Week",
    navigate: () => {},
  };
}

function resetOverlays() {
  uiMod.clear(roots["drawer-root"]);
  uiMod.clear(roots["modal-root"]);
  uiMod.clear(roots["toast-root"]);
}

const expectedMuted = "You do not have permission to book or change appointments.";
const expectedDenied = "You do not have permission to do this. Sign in with an account that can.";

async function testR4ControlsHiddenBelowEditAndShownForEdit() {
  force403OnWrite = false;
  const host = new FakeEl("div");

  // Read-only on calendar.book ("view") even if role is "Doctor" -> hidden controls
  resetOverlays();
  calMod.renderCalendarScreen(host, makeCtx("view"));
  await settle();
  assert.equal(host.querySelectorAll("button").some((b) => b.textContent === "Book appointment"), false);
  assert.equal(host.querySelectorAll(".cal-slot-overlay").length, 0);
  assert.equal(host.querySelectorAll("button").some((b) => b.textContent === "Check in" || b.textContent === "No-show"), false);

  // Switch to Day tab with "view"
  const dayTab = host.querySelectorAll(".tab-btn").find((b) => b.textContent === "Day");
  await dayTab.click();
  await settle();
  assert.equal(host.querySelectorAll("button").some((b) => b.textContent === "Book appointment"), false);
  assert.equal(host.querySelectorAll(".cal-slot-overlay").length, 0);

  // Open appointment drawer with "view" -> no Check in / Reschedule / Cancel appointment / Mark no-show
  const openBtn = host.querySelectorAll("button").find((b) => b.textContent === "Open");
  assert.ok(openBtn, "Open button must exist in Today queue");
  await openBtn.click();
  await settle();
  const drawerBtnsView = roots["drawer-root"].querySelectorAll("button").map((b) => b.textContent);
  for (const hiddenLabel of ["Check in", "Reschedule", "Cancel appointment", "Mark no-show"]) {
    assert.equal(drawerBtnsView.includes(hiddenLabel), false, `${hiddenLabel} must be hidden below edit`);
  }

  // Patient record with "view" -> More menu omits Book appointment & Reassign doctor or therapist
  resetOverlays();
  ptRecMod.renderPatientRecordScreen(host, makeCtx("view"), 101);
  await settle();
  const recItemsView = host.querySelectorAll(".menu-dropdown-item").map((b) => b.textContent);
  assert.equal(recItemsView.includes("Book appointment"), false);
  assert.equal(recItemsView.includes("Reassign doctor or therapist"), false);

  // Now calendar.book === "edit" -> controls appear in Calendar + Drawer + Patient Record
  resetOverlays();
  const ctxEdit = makeCtx("edit", { roles: [{ id: 5, name: "Custom Clerk" }] });
  calMod.renderCalendarScreen(host, ctxEdit);
  await settle();
  assert.ok(host.querySelectorAll("button").some((b) => b.textContent === "Book appointment"));
  assert.ok(host.querySelectorAll("button").some((b) => b.textContent === "Check in"));
  const openBtnEdit = host.querySelectorAll("button").find((b) => b.textContent === "Open");
  await openBtnEdit.click();
  await settle();
  const drawerBtnsEdit = roots["drawer-root"].querySelectorAll("button").map((b) => b.textContent);
  for (const visibleLabel of ["Check in", "Reschedule", "Cancel appointment", "Mark no-show"]) {
    assert.equal(drawerBtnsEdit.includes(visibleLabel), true, `${visibleLabel} must be shown for edit`);
  }

  // Select single doctor on Week view -> "+" slot buttons rendered
  resetOverlays();
  const staffSel = host.querySelector('[aria-label="Filter clinician"]');
  staffSel.value = "1";
  await staffSel.dispatchEvent({ type: "change" });
  await settle();
  assert.ok(host.querySelectorAll(".cal-slot-overlay").length > 0, "+ slot buttons expected for single doctor with edit");

  // Patient record with "edit" -> More menu includes both Book appointment & Reassign doctor or therapist
  resetOverlays();
  ptRecMod.renderPatientRecordScreen(host, ctxEdit, 101);
  await settle();
  const recItemsEdit = host.querySelectorAll(".menu-dropdown-item").map((b) => b.textContent);
  assert.equal(recItemsEdit.includes("Book appointment"), true);
  assert.equal(recItemsEdit.includes("Reassign doctor or therapist"), true);
}

async function testR5MutedReasonShownWhereHidden() {
  force403OnWrite = false;
  const host = new FakeEl("div");

  resetOverlays();
  calMod.renderCalendarScreen(host, makeCtx("view"));
  await settle();
  const calMuted = host.querySelectorAll(".muted-text").map((n) => n.textContent);
  assert.ok(calMuted.includes(expectedMuted), "Calendar Week/Today must display muted permission note");

  const openBtn = host.querySelectorAll("button").find((b) => b.textContent === "Open");
  await openBtn.click();
  await settle();
  const drawerMuted = roots["drawer-root"].querySelectorAll(".muted-text").map((n) => n.textContent);
  assert.ok(drawerMuted.includes(expectedMuted), "Appointment drawer must display muted permission note");

  const fuTab = host.querySelectorAll(".tab-btn").find((b) => b.textContent === "Follow-ups due");
  await fuTab.click();
  await settle();
  const fuMuted = host.querySelectorAll(".muted-text").map((n) => n.textContent);
  assert.ok(fuMuted.includes(expectedMuted), "Follow-ups tab must display muted permission note");

  resetOverlays();
  ptRecMod.renderPatientRecordScreen(host, makeCtx("view"), 101);
  await settle();
  const recMuted = host.querySelectorAll(".muted-text").map((n) => n.textContent);
  assert.ok(recMuted.includes(expectedMuted), "Patient record must display muted permission note");

  // Edit user must NOT see the muted refusal line
  resetOverlays();
  calMod.renderCalendarScreen(host, makeCtx("edit"));
  await settle();
  assert.equal(host.querySelectorAll(".muted-text").some((n) => n.textContent === expectedMuted), false);
}

async function testR6RawPermissionKeyNeverReachesScreen() {
  // 1. Direct shared helper tests in ui.js
  assert.equal(
    uiMod.formatApiErrorMessage({ code: "PERMISSION_DENIED", message: "Missing permission calendar.book (edit)" }),
    expectedDenied
  );
  assert.equal(
    uiMod.formatApiErrorMessage({ code: "APPROVAL_REQUIRED", message: "Missing approval permission approve.refund" }),
    expectedDenied
  );
  assert.equal(
    uiMod.formatApiErrorMessage({ code: "SCOPE_DENIED", message: "Missing scope permission patients.see_all" }),
    expectedDenied
  );

  // 2. Live stale-screen flow: UI thinks user has edit, backend refuses 403 PERMISSION_DENIED
  force403OnWrite = true;
  const host = new FakeEl("div");
  const ctxEdit = makeCtx("edit");

  // Check-in button in Today queue fails with 403 -> toast & error-box show plain sentence, never "calendar.book"
  resetOverlays();
  calMod.renderCalendarScreen(host, ctxEdit);
  await settle();
  const ciBtn = host.querySelectorAll("button").find((b) => b.textContent === "Check in");
  assert.ok(ciBtn);
  await ciBtn.click();
  await settle();
  const todayErrText = host.querySelector(".error-box")?.textContent || "";
  const toastErrText = roots["toast-root"].textContent || "";
  assert.equal(todayErrText, expectedDenied);
  assert.equal(toastErrText, expectedDenied);
  assert.equal(todayErrText.includes("calendar.book"), false);

  // Booking drawer submit fails with 403 -> applyFormApiErrors in validate.js delegates to ui.js plain sentence
  resetOverlays();
  bookingMod.openBookingDrawer(ctxEdit, {
    patient: { id: 101, code: "PT-000101", full_name: "Meera Patient", age: 35, masked_phone: "******2101" },
    staffId: 1,
    date: "2026-06-08",
    startTime: "11:00",
  });
  await settle();
  const slotBtn = roots["drawer-root"].querySelectorAll(".slot-pill").find((b) => b.textContent === "11:00");
  if (slotBtn) await slotBtn.click();
  const form = roots["drawer-root"].querySelector("form");
  await form.dispatchEvent({ type: "submit" });
  await settle();
  const bookErr = roots["drawer-root"].querySelector(".error-box")?.textContent || "";
  assert.equal(bookErr, expectedDenied);
  assert.equal(bookErr.includes("calendar.book"), false);
  assert.equal(bookErr.includes("(edit)"), false);

  force403OnWrite = false;
}

async function testR7BreakBandNamesDoctorInAllStaffAndPlainForOneDoctor() {
  force403OnWrite = false;
  const host = new FakeEl("div");

  // Week view, All staff (2 doctors): breaks name each doctor; holiday/leave unchanged
  resetOverlays();
  calMod.renderCalendarScreen(host, makeCtx("edit"));
  await settle();
  const weekAllBreaks = host.querySelectorAll(".cal-band-break").map((n) => n.textContent);
  assert.deepEqual(weekAllBreaks, ["Break (DocOne)", "Break (DocTwo)"]);
  const weekHolidays = host.querySelectorAll(".cal-holiday").map((n) => n.textContent);
  assert.ok(weekHolidays.some((t) => t.includes("Holiday: Founder Day")));

  // Week view, one doctor selected -> plain "Break" + "On leave (...)" unchanged
  const staffSel = host.querySelector('[aria-label="Filter clinician"]');
  staffSel.value = "1";
  await staffSel.dispatchEvent({ type: "change" });
  await settle();
  const weekOneBreaks = host.querySelectorAll(".cal-band-break").map((n) => n.textContent);
  assert.deepEqual(weekOneBreaks, ["Break"]);
  const weekLeaves = host.querySelectorAll(".cal-leave").map((n) => n.textContent);
  assert.ok(weekLeaves.some((t) => t.includes("On leave (Casual Leave)")));

  // Day view, All staff (2 doctors): each break band names its doctor
  resetOverlays();
  calMod.renderCalendarScreen(host, makeCtx("edit"));
  await settle();
  const dayTab = host.querySelectorAll(".tab-btn").find((b) => b.textContent === "Day");
  await dayTab.click();
  await settle();
  const dayAllBreaks = host.querySelectorAll(".cal-band-break").map((n) => n.textContent);
  assert.deepEqual(dayAllBreaks, ["Break (DocOne)", "Break (DocTwo)"]);

  // Day view, one doctor selected -> plain "Break"
  const dayStaffSel = host.querySelector('[aria-label="Filter clinician"]');
  dayStaffSel.value = "1";
  await dayStaffSel.dispatchEvent({ type: "change" });
  await settle();
  const dayOneBreaks = host.querySelectorAll(".cal-band-break").map((n) => n.textContent);
  assert.deepEqual(dayOneBreaks, ["Break"]);
}

const caseArg = process.argv.find((a) => a.startsWith("--case="))?.slice(7) || "all";
const runners = {
  r4: testR4ControlsHiddenBelowEditAndShownForEdit,
  r5: testR5MutedReasonShownWhereHidden,
  r6: testR6RawPermissionKeyNeverReachesScreen,
  r7: testR7BreakBandNamesDoctorInAllStaffAndPlainForOneDoctor,
};

if (caseArg === "all") {
  for (const [name, fn] of Object.entries(runners)) {
    await fn();
  }
  console.log("C-1 Fix 6 frontend smoke suite passed (R4, R5, R6, R7).");
} else if (runners[caseArg]) {
  await runners[caseArg]();
  console.log(`C-1 Fix 6 frontend smoke case ${caseArg} passed.`);
} else {
  throw new Error(`Unknown --case=${caseArg}`);
}
