#!/usr/bin/env node
// Browser-less smoke test for the registration fee prompt shown right after a patient is saved.
import assert from "node:assert/strict";
import fs from "node:fs";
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
      add: (...c) => c.forEach((x) => x && self._cls.add(x)),
      remove: (...c) => c.forEach((x) => self._cls.delete(x)),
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
  appendChild(ch) {
    ch.parentElement = this; this.children.push(ch);
    if (this.tagName === "SELECT" && ch.tagName === "OPTION" && this.children.length === 1) this.value = ch.value;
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
const docListeners = {};
const doc = {
  createElement: (t) => new FakeEl(t),
  createTextNode: (t) => ({ tagName: "#TEXT", textContent: String(t ?? ""), children: [] }),
  getElementById: (id) => roots[id] || null,
  addEventListener: (ev, fn) => { (docListeners[ev] ||= []).push(fn); },
  removeEventListener: (ev, fn) => { docListeners[ev] = (docListeners[ev] || []).filter((x) => x !== fn); },
};
globalThis.document = doc;
globalThis.window = { location: { origin: "http://localhost:8010", href: "http://localhost:8010/" } };
globalThis.setTimeout = () => 0;

const state = { account: null, calls: [], collectError: null };
globalThis.fetch = async (url, init = {}) => {
  const method = (init.method || "GET").toUpperCase();
  const json = (data, status = 200) => ({ ok: status < 300, status, headers: { get: () => "application/json" }, json: async () => data });
  if (method === "GET" && url.endsWith("/account")) return json(state.account);
  if (url === "/api/billing/options") {
    return json({ payment_methods: [{ value: "Cash", label: "Cash" }, { value: "UPI", label: "UPI" }], discount_reasons: [{ value: "Staff", label: "Staff" }] });
  }
  if (url.endsWith("/registration-fee")) {
    state.calls.push({ url, body: JSON.parse(init.body) });
    if (state.collectError) return json({ error: { code: "REGISTRATION_FEE_SETTLED", message: state.collectError } }, 409);
    return json({ status: "paid", payment_id: 77, receipt_number: "RCT-000077" });
  }
  return json({});
};

const ui = await import(pathToFileURL(path.join(JS_ROOT, "ui.js")).href);
const prompt = await import(pathToFileURL(path.join(JS_ROOT, "billing_reg_fee_prompt.js")).href);

const patient = { id: 5, code: "PT-000005", full_name: "Asha Rao" };
const rootText = () => roots["modal-root"].textContent;
const buttons = () => roots["modal-root"].querySelectorAll("button");
const button = (text) => buttons().find((b) => b.textContent === text);
const tick = () => new Promise((r) => setImmediate(r));
const ctxWith = (perms) => ({ me: { permissions: perms }, navigate: (t) => { ctxWith.last = t; } });
const account = (over = {}) => ({ registration_fee_status: "not_charged", registration_fee_price_paise: 50000, ...over });
let passed = 0;
async function test(name, fn) {
  state.calls = []; state.collectError = null; ctxWith.last = null; ui.clear(roots["modal-root"]);
  await fn();
  passed += 1;
  console.log(`ok  ${name}`);
}

await test("modal appears after save for a user with billing access", async () => {
  state.account = account();
  const p = prompt.openRegistrationFeePrompt(ctxWith({ "billing.collect": "edit", "billing.view": "view" }), { patient });
  await tick(); await tick();
  assert.match(rootText(), /Registration fee/);
  assert.match(rootText(), /Asha Rao/);
  assert.match(rootText(), /PT-000005/);
  assert.match(rootText(), /500/);
  assert.match(rootText(), /Not charged/);
  for (const label of ["Collect now", "Bill to account", "Waive", "Skip for now"]) assert.ok(button(label), label);
  assert.doesNotMatch(rootText(), /billing\.collect/);
  await button("Skip for now").click();
  assert.equal(await p, true);
});

await test("modal does not appear without billing access", async () => {
  state.account = account();
  const shown = await prompt.openRegistrationFeePrompt(ctxWith({ "patients.register": "edit" }), { patient });
  assert.equal(shown, false);
  assert.equal(rootText(), "");
});

await test("Collect now calls the registration fee endpoint once and offers the receipt", async () => {
  state.account = account();
  const p = prompt.openRegistrationFeePrompt(ctxWith({ "billing.collect": "edit", "billing.view": "view" }), { patient });
  await tick(); await tick();
  await button("Collect now").click();
  await tick(); await tick();
  const form = roots["modal-root"].querySelector("form");
  assert.ok(form, "collect form");
  form.querySelector("#fee-mode").value = "Cash";
  await Promise.all([form.dispatchEvent({ type: "submit" }), form.dispatchEvent({ type: "submit" })]);
  await tick(); await tick();
  assert.equal(state.calls.length, 1, "exactly one collect request");
  assert.equal(state.calls[0].url, "/api/billing/patients/5/registration-fee");
  assert.equal(state.calls[0].body.action, "collect");
  assert.equal(state.calls[0].body.payment.method_value, "Cash");
  assert.match(rootText(), /RCT-000077/);
  assert.ok(button("Print receipt") && button("Continue"));
  await button("Continue").click();
  assert.equal(await p, true);
});

await test("Skip for now finishes so the caller opens the record", async () => {
  state.account = account({ registration_fee_status: "due" });
  const p = prompt.openRegistrationFeePrompt(ctxWith({ "billing.collect": "edit" }), { patient });
  await tick(); await tick();
  assert.ok(!button("Bill to account"), "already billed, so no bill button");
  await doc.getElementById("modal-root").children[0]; // modal is open
  for (const fn of docListeners.keydown || []) fn({ key: "Escape" });
  assert.equal(await p, true, "Escape behaves as Skip for now");
  assert.equal(state.calls.length, 0);
});

await test("no service price shows the administrator message", async () => {
  state.account = account({ registration_fee_price_paise: null });
  const p = prompt.openRegistrationFeePrompt(ctxWith({ "billing.collect": "edit" }), { patient });
  await tick(); await tick();
  assert.match(rootText(), /administrator must add the Registration fee/);
  assert.ok(button("Continue") && !button("Collect now"));
  await button("Continue").click();
  assert.equal(await p, true);
});

await test("a server refusal is shown in plain words with Continue", async () => {
  state.account = account();
  state.collectError = "The registration fee is already settled for this patient.";
  const p = prompt.openRegistrationFeePrompt(ctxWith({ "billing.collect": "edit" }), { patient });
  await tick(); await tick();
  await button("Collect now").click();
  await tick(); await tick();
  const form = roots["modal-root"].querySelector("form");
  form.querySelector("#fee-mode").value = "Cash";
  await form.dispatchEvent({ type: "submit" });
  await tick(); await tick();
  assert.match(rootText(), /already settled/);
  await button("Continue").click();
  assert.equal(await p, true);
});

const registerSource = fs.readFileSync(path.join(JS_ROOT, "screens", "patient_register.js"), "utf8");
assert.ok(registerSource.includes("openRegistrationFeePrompt(ctx, { patient })"), "register screen opens the prompt after save");
assert.ok(registerSource.includes('view: "patient-record"'), "register screen continues to the record");
passed += 1;
console.log("ok  registration screen wires the prompt");
console.log(`${passed} checks passed`);
