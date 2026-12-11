/**
 * Billing dashboard tab: KPI cards and hand built SVG charts.
 * Every number comes from the dashboard endpoint (views and base tables). Nothing is added up here;
 * the only arithmetic is the drawing scale of a bar.
 */
import { apiRequest } from "./api.js";
import { kpiCard, formatDay } from "./billing_ui.js";
import { AGEING_BUCKET_LABELS, DASHBOARD_RANGE_LABELS, labelFor } from "./labels.js";
import { clear, createFormField, el, formatApiErrorMessage, formatMoney, renderError, renderLoading } from "./ui.js";
import { validateForm } from "./validate.js";

// An XML namespace name, not a web address: nothing is fetched from it.
const SVG_NS = ["http:", "", "www.w3.org", "2000", "svg"].join("/");
const TAB_FOR = { payments: "Payments", receivables: "Receivables", refunds: "Refunds", invoices: "Invoices", expenses: "Expenses", payables: "Payables", dayclose: "Day close" };
const CHIPS = { collected_today: "Td", collections: "Co", outstanding: "Du", advance_held: "Ad", refunds: "Rf", waivers: "Wv", expenses: "Ex", payables: "Pb", net_cash: "Nc" };
const TONES = { outstanding: "kpi-chip-warn", payables: "kpi-chip-warn", collected_today: "kpi-chip-teal", collections: "kpi-chip-teal", net_cash: "kpi-chip-teal" };

function svg(tag, attrs = {}, children = []) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "text") node.textContent = String(v);
    else node.setAttribute(k, String(v));
  }
  for (const c of children) node.appendChild(c);
  return node;
}

function compact(paise) {
  const text = formatMoney(paise);
  return text.endsWith(".00") ? text.slice(0, -3) : text;
}

/** Vertical bars. items: [{label, value, tone}] */
export function barChart(items, { width = 460, height = 200, emptyText = "Nothing to show for this period." } = {}) {
  const top = 22;
  const bottom = 34;
  const max = Math.max(1, ...items.map((i) => i.value));
  const slot = (width - 20) / Math.max(items.length, 1);
  const bw = Math.max(4, Math.min(36, slot * 0.7));
  const root = svg("svg", { viewBox: `0 0 ${width} ${height}`, class: "chart-svg", role: "img", "aria-label": "Bar chart" });
  if (items.every((i) => i.value === 0)) {
    root.appendChild(svg("text", { x: width * 0.5, y: height * 0.5, "text-anchor": "middle", class: "chart-label", text: emptyText }));
    return root;
  }
  root.appendChild(svg("line", { x1: 10, x2: width - 10, y1: height - bottom, y2: height - bottom, class: "chart-axis" }));
  const every = Math.ceil(items.length / 10);
  items.forEach((item, i) => {
    const h = (item.value / max) * (height - top - bottom);
    const x = 10 + i * slot + (slot - bw) / 2;
    const bar = svg("rect", { x, y: height - bottom - h, width: bw, height: Math.max(h, item.value > 0 ? 1 : 0), rx: 2, class: item.tone || "chart-bar" });
    bar.appendChild(svg("title", { text: `${item.label}: ${formatMoney(item.value)}` }));
    root.appendChild(bar);
    if (items.length <= 12 && item.value > 0) root.appendChild(svg("text", { x: x + bw / 2, y: height - bottom - h - 4, "text-anchor": "middle", class: "chart-value", text: compact(item.value) }));
    if (i % every === 0) root.appendChild(svg("text", { x: x + bw / 2, y: height - 14, "text-anchor": "middle", class: "chart-label", text: item.label }));
  });
  return root;
}

/** Horizontal bars with the value at the end. */
export function hBarChart(items, { width = 460, emptyText = "Nothing to show for this period." } = {}) {
  const row = 30;
  const height = Math.max(row * items.length + 10, 60);
  const max = Math.max(1, ...items.map((i) => i.value));
  const root = svg("svg", { viewBox: `0 0 ${width} ${height}`, class: "chart-svg", role: "img", "aria-label": "Bar chart" });
  if (items.length === 0 || items.every((i) => i.value === 0)) {
    root.appendChild(svg("text", { x: width / 2, y: 30, "text-anchor": "middle", class: "chart-label", text: emptyText }));
    return root;
  }
  items.forEach((item, i) => {
    const y = 6 + i * row;
    const w = (item.value / max) * (width - 250);
    root.appendChild(svg("text", { x: 4, y: y + 15, class: "chart-label", text: item.label.length > 26 ? `${item.label.slice(0, 25)}...` : item.label }));
    const bar = svg("rect", { x: 160, y, width: Math.max(w, item.value > 0 ? 2 : 0), height: 20, rx: 3, class: item.tone || "chart-bar-teal" });
    bar.appendChild(svg("title", { text: `${item.label}: ${formatMoney(item.value)}` }));
    root.appendChild(bar);
    root.appendChild(svg("text", { x: 164 + w, y: y + 15, class: "chart-value", text: compact(item.value) }));
  });
  return root;
}

/** Donut chart with a legend. items: [{label, value}] */
export function donutChart(items, { size = 200 } = {}) {
  const wrap = el("div");
  const total = items.reduce((a, i) => a + i.value, 0);
  const root = svg("svg", { viewBox: `0 0 ${size} ${size}`, class: "chart-svg", role: "img", "aria-label": "Donut chart" });
  root.style.maxWidth = `${size}px`;
  if (total === 0) {
    root.appendChild(svg("text", { x: size * 0.5, y: size * 0.5, "text-anchor": "middle", class: "chart-label", text: "No collections yet." }));
    wrap.appendChild(root);
    return wrap;
  }
  const r = size / 2 - 10;
  const cx = size / 2;
  const cy = size / 2;
  let angle = -Math.PI / 2;
  items.forEach((item, i) => {
    const sweep = (item.value / total) * Math.PI * 2;
    const end = angle + sweep;
    const large = sweep > Math.PI ? 1 : 0;
    const point = (a, rad) => `${cx + rad * Math.cos(a)} ${cy + rad * Math.sin(a)}`;
    const inner = r * 0.58;
    const d = items.length === 1
      ? `M ${cx} ${cy - r} A ${r} ${r} 0 1 1 ${cx - 0.01} ${cy - r} L ${cx - 0.01} ${cy - inner} A ${inner} ${inner} 0 1 0 ${cx} ${cy - inner} Z`
      : `M ${point(angle, r)} A ${r} ${r} 0 ${large} 1 ${point(end, r)} L ${point(end, inner)} A ${inner} ${inner} 0 ${large} 0 ${point(angle, inner)} Z`;
    const slice = svg("path", { d, class: `chart-slice-${i % 5}` });
    slice.appendChild(svg("title", { text: `${item.label}: ${formatMoney(item.value)}` }));
    root.appendChild(slice);
    angle = end;
  });
  wrap.appendChild(root);
  const legend = el("div", { class: "chart-legend" });
  items.forEach((item, i) => {
    const swatch = el("span", { class: "swatch" });
    swatch.style.background = ["var(--primary)", "var(--accent)", "var(--chart-2)", "#E0883A", "#7A8CA0"][i % 5];
    legend.appendChild(el("div", {}, [swatch, `${item.label}: ${formatMoney(item.value)}`]));
  });
  wrap.appendChild(legend);
  return wrap;
}

function card(title, body, extra = null) {
  return el("div", { class: "chart-card" }, [el("div", { class: "toolbar" }, [el("h3", { text: title }), extra]), body]);
}

export function renderDashboardTab(host, ctx, openTab = () => {}) {
  const state = { range: ctx.dashboardRange || "month", date_from: ctx.dashboardFrom || "", date_to: ctx.dashboardTo || "" };
  const rangeHost = el("div", { class: "range-bar" });
  const kpiHost = el("div", { class: "kpi-row" });
  const chartHost = el("div", { class: "chart-grid" });
  clear(host);
  host.append(el("div", { class: "toolbar" }, [el("h2", { class: "section-heading", text: "Billing dashboard" })]), rangeHost, kpiHost, chartHost);

  function drawRange(data) {
    clear(rangeHost);
    for (const key of Object.keys(DASHBOARD_RANGE_LABELS)) {
      rangeHost.appendChild(
        el("button", {
          type: "button",
          class: `btn btn-sm ${state.range === key ? "active" : ""}`,
          text: labelFor(DASHBOARD_RANGE_LABELS, key),
          onClick: () => {
            state.range = key;
            ctx.dashboardRange = key;
            if (key !== "custom") load();
            else drawRange(data);
          },
        })
      );
    }
    if (state.range === "custom") {
      const errorBox = el("div", { class: "error-box hidden" });
      const form = el("form", { class: "inline-gap", novalidate: "novalidate" }, [
        errorBox,
        createFormField({ id: "dash-from", fieldName: "date_from", label: "From", type: "date", required: true, value: state.date_from }),
        createFormField({ id: "dash-to", fieldName: "date_to", label: "To", type: "date", required: true, value: state.date_to }),
        el("button", { type: "submit", class: "btn btn-primary", text: "Show" }),
      ]);
      form.addEventListener("submit", (ev) => {
        ev.preventDefault();
        if (!validateForm(form, errorBox)) return;
        state.date_from = form.querySelector("#dash-from").value;
        state.date_to = form.querySelector("#dash-to").value;
        ctx.dashboardFrom = state.date_from;
        ctx.dashboardTo = state.date_to;
        load();
      });
      rangeHost.appendChild(form);
    }
    if (data) rangeHost.appendChild(el("span", { class: "muted", text: `${formatDay(data.date_from)} to ${formatDay(data.date_to)}. Balances and ageing are as of ${formatDay(data.as_of)}.` }));
  }

  function query() {
    const p = new URLSearchParams({ range: state.range });
    if (state.range === "custom") {
      p.set("date_from", state.date_from);
      p.set("date_to", state.date_to);
    }
    return p.toString();
  }

  async function load() {
    renderLoading(chartHost);
    try {
      const data = await apiRequest(`/api/billing/dashboard?${query()}`);
      drawRange(data);
      clear(kpiHost);
      for (const k of data.kpis) {
        const node = kpiCard({ label: k.label, value: formatMoney(k.paise), chip: CHIPS[k.key] || "Rs", tone: TONES[k.key] || "" });
        const tab = TAB_FOR[k.link.tab];
        node.appendChild(el("button", { type: "button", class: "kpi-link", text: "Open list", onClick: () => openTab(tab) }));
        kpiHost.appendChild(node);
      }
      clear(chartHost);
      const c = data.charts;
      const exportLinks = el("div", { class: "inline-gap" }, ["csv", "xlsx"].map((f) => el("a", { class: "btn btn-sm", text: f === "csv" ? "CSV" : "Excel", href: `/api/exports/collections_by_mode?format=${f}&${query()}` })));
      chartHost.append(
        card("Collections by day", barChart(c.collections_by_day.map((d) => ({ label: d.date.slice(8), value: d.collections_paise })))),
        card("Collections by payment mode", donutChart(c.collections_by_mode.map((m) => ({ label: m.mode, value: m.paise }))), exportLinks),
        card("Ageing of receivables (as of today)", barChart(c.ageing.map((b) => ({ label: labelFor(AGEING_BUCKET_LABELS, b.bucket), value: b.balance_paise, tone: b.bucket === "0-30" ? "chart-bar-teal" : "chart-bar-warn" })))),
        card("Top 5 services by revenue", hBarChart(c.top_services.map((s) => ({ label: s.service, value: s.revenue_paise })))),
        card("Receivables and payables", hBarChart([
          { label: "Receivables", value: c.receivables_vs_payables.receivables_paise, tone: "chart-bar-teal" },
          { label: "Payables", value: c.receivables_vs_payables.payables_paise, tone: "chart-bar-warn" },
        ]))
      );
    } catch (err) {
      renderError(chartHost, formatApiErrorMessage(err, "Could not load the dashboard."), load);
    }
  }

  drawRange(null);
  load();
}
