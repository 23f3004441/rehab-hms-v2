#!/usr/bin/env node
// Browser-less smoke test for DB-2B: patient extra fields, new admin catalogues, equipment due list, staff HR fields.
import assert from "node:assert/strict";
import path from "node:path";
import { pathToFileURL, fileURLToPath } from "node:url";

const JS_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "frontend", "js");

class FakeEl {
  constructor(tag) {
    this.tagName = tag.toUpperCase(); this.children = []; this.parentElement = null;
    this.attrs = {}; this.dataset = {}; this.style = {}; this.listeners = {}; this._cls = new Set();
    this.id = ""; this.name = ""; this.type = ""; this.value = ""; this.disabled = false; this.required = false; this._text = "";
    const self = this;
    this.classList = {
      add: (...c) => c.forEach((x) => x && self._cls.add(x)), remove: (...c) => c.forEach((x) => self._cls.delete(x)),
      toggle: (x, f) => { const on = f === undefined ? !self._cls.has(x) : Boolean(f); on ? self._cls.add(x) : self._cls.delete(x); return on; },
      contains: (x) => self._cls.has(x),
    };
  }
  get className() { return [...this._cls].join(" "); }
  set className(v) { this._cls = new Set(String(v || "").split(" ").filter(Boolean)); }
  get textContent() { return this._text || this.children.map((c) => c.textContent || "").join(" "); }
  set textContent(v) { this._text = String(v ?? ""); this.children = []; }
  get firstChild() { return this.children[0] || null; }
  setAttribute(k, v) { this.attrs[k] = String(v); if (k === "id") this.id = String(v); if (k === "name") this.name = String(v); if (k === "type") this.type = String(v); if (k === "value") this.value = String(v); }
  removeAttribute(k) { delete this.attrs[k]; }
  getAttribute(k) { return this.attrs[k] ?? null; }
  appendChild(ch) { ch.parentElement = this; this.children.push(ch); if (this.tagName === "SELECT" && ch.tagName === "OPTION" && this.children.length === 1) this.value = ch.value; return ch; }
  append(...items) { items.forEach((x) => this.appendChild(typeof x === "string" ? doc.createTextNode(x) : x)); }
  removeChild(ch) { const i = this.children.indexOf(ch); if (i >= 0) { this.children.splice(i, 1); ch.parentElement = null; } return ch; }
  remove() { if (this.parentElement) this.parentElement.removeChild(this); }
  addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); }
  removeEventListener(ev, fn) { this.listeners[ev] = (this.listeners[ev] || []).filter((x) => x !== fn); }
  async dispatchEvent(ev) { ev.target = ev.target || this; ev.preventDefault ||= () => {}; ev.stopPropagation ||= () => {}; for (const fn of [...(this.listeners[ev.type] || [])]) await fn(ev); }
  click() { if (this.disabled) return Promise.resolve(); return this.dispatchEvent({ type: "click" }); }
  focus() { this.focused = true; }
  closest(sel) { for (let p = this; p; p = p.parentElement) if (p.matches && p.matches(sel)) return p; return null; }
  matches(part) {
    if (part.startsWith("#")) return this.id === part.slice(1);
    if (part.startsWith(".")) return this._cls.has(part.slice(1));
    return this.tagName.toLowerCase() === part;
  }
  querySelectorAll(sel) {
    const parts = sel.split(",").map((s) => s.trim());
    const out = [];
    const walk = (n) => { for (const c of n.children || []) { if (c.tagName !== "#TEXT") { if (parts.some((p) => c.matches(p))) out.push(c); walk(c); } } };
    walk(this); return out;
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
}

const roots = { "modal-root": new FakeEl("div"), "toast-root": new FakeEl("div"), "drawer-root": new FakeEl("div") };
const doc = {
  createElement: (t) => new FakeEl(t),
  createElementNS: (_ns, t) => new FakeEl(t),
  createTextNode: (t) => ({ tagName: "#TEXT", textContent: String(t ?? ""), children: [] }),
  getElementById: (id) => roots[id] || null,
  addEventListener: () => {}, removeEventListener: () => {},
};
globalThis.document = doc;
globalThis.window = { location: { origin: "http://localhost:8010", href: "http://localhost:8010/" } };
globalThis.setTimeout = () => 0;


const calls = [];
const CENTRE = { id: 4, code: "DGC-000004", branch_id: 1, name: "Metro Diagnostics", contact_person: "Anil Kumar", phone: "9845012345", email: null, address: null, is_active: true };
const DUE = { today: "2026-12-11", window_days: 14, items: [{ id: 7, code: "ITM-000007", name: "Laser unit", serial_number: "L-1", equipment_status: "in_service", last_service_date: "2026-06-01", next_service_due: "2026-12-05", days_until_due: -6, state: "overdue" }] };
const STAFF = { id: 5, code: "STF-000005", full_name: "Ravi Menon", username: "ravi", phone: null, email: null, designation: null, registration_no: null, joined_on: null, department_id: 2, department_name: "Physiotherapy", employment_type: "full_time", weekly_off: ["sun"], status: "active", must_change_password: false, deactivated_at: null, deactivated_reason: null, roles: [], branches: [] };

globalThis.fetch = async (url, init = {}) => {
  const method = (init.method || "GET").toUpperCase();
  const json = (data, status = 200) => ({ ok: status < 300, status, headers: { get: () => "application/json" }, json: async () => data });
  const body = init.body ? JSON.parse(init.body) : null;
  calls.push({ method, url, body });
  if (url === "/api/catalogues/options") return json({ service_kinds: [], service_pricing: [], inventory_kinds: [{ value: "equipment", label: "Equipment" }, { value: "supply", label: "Supply" }], outcome_directions: [], vital_keys: [], ref_list_keys: [] });
  if (url.startsWith("/api/catalogues/diagnostic-centres") && method === "GET") return json([CENTRE]);
  if (url === "/api/catalogues/diagnostic-centres" && method === "POST") return json({ ...CENTRE, id: 9 }, 201);
  if (url === "/api/catalogues/equipment/due-soon") return json(DUE);
  if (url === "/api/catalogues/db2b-options") return json({ departments: [{ value: "2", label: "Physiotherapy" }] });
  if ((url === "/api/staff" && method === "GET") || url.startsWith("/api/staff?")) return json([STAFF]);
  if (url === "/api/staff/5" && method === "PATCH") return json(STAFF);
  if (url === "/api/staff/5/pay-components" && method === "GET") return json({ staff_id: 5, components: [{ id: 1, kind: "allowance", name: "House rent", amount_paise: 500000, amount_rupees: "5000.00", is_active: true }], total_allowance_paise: 500000, total_deduction_paise: 0 });
  if (url === "/api/staff/5/pay-components" && method === "PUT") return json({ staff_id: 5, components: [], total_allowance_paise: 0, total_deduction_paise: 0 });
  if (url === "/api/roles" || url === "/api/branches") return json([]);
  return json({});
};

const ui = await import(pathToFileURL(path.join(JS_ROOT, "ui.js")).href);
const catalogues = await import(pathToFileURL(path.join(JS_ROOT, "screens", "admin_catalogues.js")).href);
const staffScreen = await import(pathToFileURL(path.join(JS_ROOT, "screens", "admin_staff.js")).href);
const extras = await import(pathToFileURL(path.join(JS_ROOT, "patient_extras.js")).href);

const ctx = { me: { permissions: { admin: "edit" } }, navigate: () => {} };
const tick = () => new Promise((r) => setImmediate(r));
const settle = async () => { for (let i = 0; i < 8; i++) await tick(); };
let passed = 0;
async function test(name, fn) { calls.length = 0; for (const r of Object.values(roots)) ui.clear(r); await fn(); passed += 1; console.log(`ok  ${name}`); }
const buttonByText = (host, text) => host.querySelectorAll("button").find((b) => b.textContent === text);

await test("patient extra fields read back exactly what was entered and clear to nulls", async () => {
  const built = extras.buildPatientExtraFields("t-x", { email: "a@b.in", blood_group: "O+", priority: "high", known_conditions: "Asthma" });
  const host = new FakeEl("div");
  host.appendChild(built.node);
  host.querySelector("#t-x-blood").value = "O+";
  host.querySelector("#t-x-priority").value = "high";
  host.querySelector("#t-x-known").value = "Asthma";
  assert.deepEqual(built.read(), { email: "a@b.in", blood_group: "O+", marital_status: null, priority: "high", referring_doctor: null, referral_centre: null, known_conditions: "Asthma" });
  host.querySelector("#t-x-email").value = "";
  host.querySelector("#t-x-blood").value = "";
  assert.equal(built.read().email, null);
  assert.equal(built.read().blood_group, null);
  const items = extras.patientExtraSummaryItems({ priority: "urgent", blood_group: "AB-" });
  assert.ok(items.some((i) => i.textContent === "Priority: Urgent") && items.some((i) => i.textContent === "Blood group: AB-"));
});

await test("diagnostic centres list loads and Add posts the entered body once", async () => {
  const host = new FakeEl("div");
  catalogues.renderAdminCataloguesTab(host, ctx);
  await settle();
  await buttonByText(host, "Diagnostic centres").click();
  await settle();
  assert.match(host.textContent, /Metro Diagnostics/);
  await buttonByText(host, "Add").click();
  await settle();
  const form = roots["drawer-root"].querySelector("form");
  form.querySelector("#cat-name").value = "City Scan Centre";
  form.querySelector("#cat-contact").value = "Priya Shah";
  form.querySelector("#cat-phone").value = "9845011111";
  await Promise.all([form.dispatchEvent({ type: "submit" }), form.dispatchEvent({ type: "submit" })]);
  await settle();
  const posts = calls.filter((c) => c.url === "/api/catalogues/diagnostic-centres" && c.method === "POST");
  assert.equal(posts.length, 1, "double submit posts once");
  assert.deepEqual(posts[0].body, { name: "City Scan Centre", contact_person: "Priya Shah", phone: "9845011111", email: null, address: null });
});

await test("equipment due list is read only, shows the window, and has no Add button", async () => {
  const host = new FakeEl("div");
  catalogues.renderAdminCataloguesTab(host, ctx);
  await settle();
  await buttonByText(host, "Equipment service due").click();
  await settle();
  assert.match(host.textContent, /within 14 days/);
  assert.match(host.textContent, /Laser unit/);
  assert.match(host.textContent, /Overdue/);
  assert.equal(buttonByText(host, "Add"), undefined);
});

await test("staff drawer sends department, employment type and weekly off, and lists pay components", async () => {
  const host = new FakeEl("div");
  staffScreen.renderAdminStaffTab(host, ctx);
  await settle();
  const row = host.querySelectorAll("tr").find((r) => r.textContent.includes("Ravi Menon"));
  assert.ok(row, "staff row is listed");
  await row.click();
  await settle();
  const drawer = roots["drawer-root"];
  assert.match(drawer.textContent, /Allowances and default deductions/);
  assert.match(drawer.textContent, /Allowances total/);
  const form = drawer.querySelector("form");
  form.querySelector("#ed-dept").value = "2";
  form.querySelector("#ed-emp").value = "consultant";
  await form.dispatchEvent({ type: "submit" });
  await settle();
  const patch = calls.find((c) => c.url === "/api/staff/5" && c.method === "PATCH");
  assert.ok(patch, "patch sent");
  assert.equal(patch.body.department_id, 2);
  assert.equal(patch.body.employment_type, "consultant");
  assert.ok(Array.isArray(patch.body.weekly_off), "weekly off days are sent as a list");
});

console.log(`${passed} checks passed`);
