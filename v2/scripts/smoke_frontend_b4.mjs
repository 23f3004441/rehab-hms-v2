#!/usr/bin/env node
// Browser-less smoke test for Billing B-4: expense form, day close screen and dashboard.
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
const state = { checkReason: false, closeFails: false };
const MODES = [
  { mode: "Cash", label: "Cash", is_cash: true, collected_paise: 30000, refunds_paise: 0, expense_paise: 5000, net_paise: 25000, expected_paise: 25000 },
  { mode: "UPI", label: "UPI", is_cash: false, collected_paise: 20000, refunds_paise: 0, expense_paise: 0, net_paise: 20000, expected_paise: 20000 },
];
const PREVIEW = { business_date: "2026-06-08", modes: MODES, opening_cash_paise: 0, default_opening_cash_paise: 0, expected_cash_paise: 25000, total_collected_paise: 50000, total_refunds_paise: 0, total_expense_paise: 5000, warnings: [{ kind: "draft_invoices", count: 1, message: "1 draft invoice(s) dated this day are not issued yet.", items: ["INV-000001"] }], close: null, can_close: true, is_future: false };
const KPIS = ["collected_today", "collections", "outstanding", "advance_held", "refunds", "waivers", "expenses", "payables", "net_cash"].map((key, i) => ({ key, label: key, paise: (i + 1) * 10000, link: { tab: ["payments", "payments", "receivables", "payments", "refunds", "invoices", "expenses", "payables", "dayclose"][i] } }));
const DASH = {
  range: "month", date_from: "2026-06-01", date_to: "2026-06-08", as_of: "2026-06-08", kpis: KPIS,
  charts: {
    collections_by_day: [{ date: "2026-06-07", collections_paise: 1000 }, { date: "2026-06-08", collections_paise: 5000 }], collections_by_mode: [{ mode: "Cash", paise: 3000 }, { mode: "UPI", paise: 3000 }],
    ageing: [{ bucket: "0-30", balance_paise: 100, count: 1 }, { bucket: "31-60", balance_paise: 0, count: 0 }, { bucket: "61-90", balance_paise: 0, count: 0 }, { bucket: "90+", balance_paise: 0, count: 0 }],
    top_services: [{ service: "Therapy session", revenue_paise: 9000 }], receivables_vs_payables: { receivables_paise: 100, payables_paise: 50 },
  },
};

globalThis.fetch = async (url, init = {}) => {
  const method = (init.method || "GET").toUpperCase();
  const json = (data, status = 200) => ({ ok: status < 300, status, headers: { get: () => "application/json" }, json: async () => data });
  const body = init.body ? JSON.parse(init.body) : null;
  calls.push({ method, url, body });
  if (url.startsWith("/api/expense-categories")) return json([{ id: 3, name: "Rent", kind: "rent", is_active: true }]);
  if (url === "/api/receivables/filters") return json({ departments: [{ id: 1, name: "Physiotherapy" }], buckets: [] });
  if (url === "/api/billing/options") return json({ payment_methods: [{ value: "Cash", label: "Cash" }], discount_reasons: [] });
  if (url === "/api/expenses" && method === "POST") return json({ id: 9, code: "EXP-000009" }, 201);
  if (url.startsWith("/api/day-close/preview")) return json(PREVIEW);
  if (url === "/api/day-close/check") {
    const counted = body.counted;
    const modes = MODES.map((m) => ({ ...m, counted_paise: Math.round(Number(counted[m.mode] ?? 0) * 100), difference_paise: Math.round(Number(counted[m.mode] ?? 0) * 100) - m.expected_paise }));
    const total = modes.reduce((a, m) => a + m.difference_paise, 0);
    return json({ business_date: body.business_date, modes, total_difference_paise: total, reason_required: total !== 0, expected_cash_negative: false });
  }
  if (url === "/api/day-close" && method === "POST") return json({ id: 1, status: "closed" }, 201);
  if (url === "/api/day-close") return json({ items: [], total: 0 });
  if (url.startsWith("/api/billing/dashboard")) return json({ ...DASH, range: new URL(url, "http://x").searchParams.get("range") });
  return json({});
};

const ui = await import(pathToFileURL(path.join(JS_ROOT, "ui.js")).href);
const expenses = await import(pathToFileURL(path.join(JS_ROOT, "billing_expenses.js")).href);
const dayclose = await import(pathToFileURL(path.join(JS_ROOT, "billing_dayclose.js")).href);
const dashboard = await import(pathToFileURL(path.join(JS_ROOT, "billing_dashboard.js")).href);

const ctx = { me: { permissions: { "billing.view": "edit", "billing.expenses": "edit", "billing.reconcile": "edit" } }, navigate: () => {} };
const rootText = () => roots["modal-root"].textContent;
const tick = () => new Promise((r) => setImmediate(r));
const settle = async () => { for (let i = 0; i < 6; i++) await tick(); };
const only = (url, method = "POST") => calls.filter((c) => c.url === url && c.method === method);
let passed = 0;
async function test(name, fn) { calls.length = 0; ui.clear(roots["modal-root"]); await fn(); passed += 1; console.log(`ok  ${name}`); }

await test("expense form refuses an empty save and sends the right body once when filled", async () => {
  await expenses.openExpenseForm(ctx, { onDone: async () => {} });
  const form = roots["modal-root"].querySelector("form");
  assert.match(rootText(), /Add expense/);
  assert.match(rootText(), /Attachments for bills will be added in a later release/);
  await form.dispatchEvent({ type: "submit" });
  assert.equal(only("/api/expenses").length, 0, "nothing sent while required fields are empty");
  const set = (id, v) => { form.querySelector(id).value = v; };
  set("#ex-date", "2026-06-08"); set("#ex-cat", "3"); set("#ex-payee", "Sample Landlord"); set("#ex-amount", "10000"); set("#ex-desc", "Monthly rent"); set("#ex-bill", "B-77");
  await form.dispatchEvent({ type: "submit" });
  await settle();
  const sent = only("/api/expenses");
  assert.equal(sent.length, 1);
  assert.deepEqual(sent[0].body, { expense_date: "2026-06-08", category_id: 3, payee_name: "Sample Landlord", description: "Monthly rent", amount_rupees: "10000", bill_reference: "B-77", due_date: null, department_id: null });
});

await test("day close shows expected by mode, differences, asks for a reason and closes once", async () => {
  const host = new FakeEl("div");
  dayclose.renderDayCloseTab(host, ctx);
  await settle();
  assert.match(host.textContent, /Daily cash close/);
  assert.match(host.textContent, /1 draft invoice/);
  assert.match(host.textContent, /Expected cash in hand/);
  const form = host.querySelector("form");
  form.querySelector("#dc-count-0").value = "240";
  form.querySelector("#dc-count-1").value = "200";
  const checkBtn = form.querySelectorAll("button").find((b) => b.textContent === "Check differences");
  await checkBtn.click();
  await settle();
  assert.equal(only("/api/day-close/check").length, 1);
  assert.match(host.textContent, /Total difference/);
  assert.ok(!form.querySelector("#dc-reason").closest(".hidden") && !form.querySelector("#dc-reason").parentElement.classList.contains("hidden"), "reason box is shown for a difference");
  form.querySelector("#dc-reason").value = "Ten rupees short in the drawer";
  await Promise.all([form.dispatchEvent({ type: "submit" }), form.dispatchEvent({ type: "submit" })]);
  await settle();
  const closes = only("/api/day-close");
  assert.equal(closes.length, 1, "double submit closes once");
  assert.match(closes[0].body.business_date, /^\d{4}-\d{2}-\d{2}$/);
  assert.deepEqual(closes[0].body, { business_date: closes[0].body.business_date, counted: { Cash: "240", UPI: "200" }, opening_cash_rupees: "0.00", reason: "Ten rupees short in the drawer" });
});

await test("dashboard draws nine cards, five charts and changes the range", async () => {
  const host = new FakeEl("div");
  let opened = null;
  dashboard.renderDashboardTab(host, ctx, (tab) => { opened = tab; });
  await settle();
  assert.equal(host.querySelectorAll(".kpi-card").length, 9);
  assert.equal(host.querySelectorAll(".chart-card").length, 5);
  assert.ok(host.querySelectorAll("svg").length >= 5, "svg charts are drawn");
  assert.ok(host.querySelectorAll("rect").length > 0 && host.querySelectorAll("path").length > 0, "bars and donut slices exist");
  assert.equal(calls.filter((c) => c.url.startsWith("/api/billing/dashboard"))[0].url, "/api/billing/dashboard?range=month");
  const weekBtn = host.querySelectorAll("button").find((b) => b.textContent === "This week");
  await weekBtn.click();
  await settle();
  assert.ok(calls.some((c) => c.url === "/api/billing/dashboard?range=week"));
  const links = host.querySelectorAll(".kpi-link");
  await links[2].click();
  assert.equal(opened, "Receivables");
  assert.ok(host.querySelectorAll("a").some((a) => a.attrs.href.startsWith("/api/exports/collections_by_mode?format=csv")));
});

console.log(`${passed} checks passed`);
