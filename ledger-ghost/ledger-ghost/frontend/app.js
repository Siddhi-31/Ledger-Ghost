"use strict";
const $ = (s) => document.querySelector(s);
const state = { data: null, currency: "USD" };
const CYCLE = { weekly: "Every week", biweekly: "Every 2 weeks", monthly: "Every month", quarterly: "Every 3 months", yearly: "Every year" };

const money = (n, digits = 2) =>
  new Intl.NumberFormat(undefined, { style: "currency", currency: state.currency, minimumFractionDigits: digits, maximumFractionDigits: digits }).format(n);
const parseISO = (s) => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
const isoOf = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const fmtDate = (s, o = { month: "short", day: "numeric", year: "numeric" }) => parseISO(s).toLocaleDateString(undefined, o);

// Tiny DOM helper. Strings become text nodes, so CSV content can never inject HTML.
function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) k === "class" ? (el.className = v) : el.setAttribute(k, v);
  el.append(...kids.filter((k) => k != null));
  return el;
}

function setBusy(busy) {
  $("#sample").disabled = busy;
  $("#sample").textContent = busy ? "Reading…" : "Try sample data";
}
function showError(msg) { const e = $("#error"); e.textContent = msg || ""; e.hidden = !msg; }

async function request(url, options) {
  showError(""); setBusy(true);
  try {
    const res = await fetch(url, options);
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body.detail || `Request failed (${res.status}).`);
    state.data = body;
    render();
  } catch (err) {
    showError(err instanceof TypeError ? "Can't reach the server. Is uvicorn still running?" : err.message);
  } finally { setBusy(false); }
}

function uploadFile(file) {
  if (!file) return;
  if (!/\.(csv|txt)$/i.test(file.name)) return showError("Please choose a .csv file.");
  const fd = new FormData(); fd.append("file", file);
  request("/api/analyze", { method: "POST", body: fd });
}

function countUp(el, to) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) { el.textContent = money(to); return; }
  const t0 = performance.now(), dur = 900;
  const tick = (t) => {
    const p = Math.min(1, (t - t0) / dur);
    el.textContent = money(to * (1 - Math.pow(1 - p, 3)));
    if (p < 1) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

function subRow(s) {
  const left = h("div", {}, h("div", { class: "name" }, s.merchant),
    h("div", { class: "meta" }, `${CYCLE[s.cycle]} · ${s.charges} charges`));
  if (s.price_hike) {
    const p = s.price_hike;
    left.append(h("span", { class: "badge" },
      `Up ${p.pct}% since ${fmtDate(p.since, { month: "short", year: "numeric" })}: ${money(p.old)} to ${money(p.new)}, ${money(p.extra_per_year, 0)} more a year`));
  }
  const when = s.status === "active"
    ? h("div", {}, h("div", { class: "meta" }, "Next charge"), h("div", {}, fmtDate(s.next_charge)))
    : h("div", {}, h("div", { class: "meta" }, "Last charge"), h("div", {}, fmtDate(s.last_charge)));
  const conf = h("div", { class: "conf", title: "How regular the timing and amounts are" },
    h("div", { class: "meta" }, `${Math.round(s.confidence * 100)}% confident`),
    h("div", { class: "bar" }, h("i", { style: `width:${Math.round(s.confidence * 100)}%` })));
  const cost = h("div", { class: "money" }, h("b", {}, money(s.amount)), h("span", { class: "meta" }, `${money(s.annual_cost, 0)} / year`));
  return h("div", { class: `row${s.price_hike ? " hike" : ""}${s.status === "stopped" ? " stopped" : ""}` }, left, when, conf, cost);
}

function renderCalendar(d) {
  const box = $("#cal"); box.replaceChildren();
  ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].forEach((x) => box.append(h("div", { class: "dow" }, x)));
  const start = parseISO(d.as_of); start.setDate(start.getDate() + 1);
  const byDay = {};
  d.forecast.forEach((f) => (byDay[f.date] ||= []).push(f));
  for (let i = 0; i < start.getDay(); i++) box.append(h("div", { class: "pad" }));
  for (let i = 0; i < d.horizon_days; i++) {
    const day = new Date(start); day.setDate(start.getDate() + i);
    const items = byDay[isoOf(day)] || [];
    const label = i === 0 || day.getDate() === 1 ? day.toLocaleDateString(undefined, { month: "short", day: "numeric" }) : String(day.getDate());
    const cell = h("div", { class: `day${items.length ? " has" : ""}` }, h("span", {}, label));
    if (items.length) {
      cell.append(h("span", { class: "amt" }, money(items.reduce((s, x) => s + x.amount, 0), 0)));
      cell.title = items.map((x) => `${x.merchant}: ${money(x.amount)}`).join("\n");
      cell.tabIndex = 0;
    }
    box.append(cell);
  }
  const up = $("#upcoming"); up.replaceChildren();
  d.forecast.forEach((f) => up.append(h("li", {}, h("span", {}, `${fmtDate(f.date, { weekday: "short", month: "short", day: "numeric" })}  ${f.merchant}`), h("b", {}, money(f.amount)))));
}

function render() {
  const d = state.data, sm = d.summary;
  const active = d.subscriptions.filter((s) => s.status === "active");
  const stopped = d.subscriptions.filter((s) => s.status === "stopped");

  $("#results").hidden = false;
  countUp($("#cost"), sm.annual_cost);
  $("#ghost-caption").textContent = active.length
    ? `That's ${money(sm.monthly_cost)} a month across ${active.length} recurring charges.` +
      (sm.price_hikes ? ` ${sm.price_hikes} raised their price, adding ${money(sm.hike_extra_per_year, 0)} a year.` : "")
    : "No active recurring charges found in this file.";

  const warn = $("#warn"); warn.textContent = (d.warnings || []).join(" "); warn.hidden = !d.warnings?.length;
  $("#subs-note").textContent = `Read ${sm.transactions.toLocaleString()} transactions from ${fmtDate(sm.from)} to ${fmtDate(d.as_of)}.`;

  const subs = $("#subs"); subs.replaceChildren();
  if (active.length) active.forEach((s) => subs.append(subRow(s)));
  else subs.append(h("div", { class: "empty" }, "Nothing repeated on a regular schedule. Try a file that covers at least three months of spending."));

  $("#cal-note").textContent = sm.forecast_total
    ? `${money(sm.forecast_total)} is due after ${fmtDate(d.as_of)}. Hover a highlighted day to see what.`
    : "No charges are expected in this window.";
  renderCalendar(d);

  $("#stopped-sec").hidden = !stopped.length;
  const st = $("#stopped"); st.replaceChildren(); stopped.forEach((s) => st.append(subRow(s)));
}

$("#sample").addEventListener("click", () => request("/api/sample"));
$("#file").addEventListener("change", (e) => { uploadFile(e.target.files[0]); e.target.value = ""; });
$("#currency").addEventListener("change", (e) => { state.currency = e.target.value; if (state.data) render(); });
const drop = $("#drop");
drop.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); $("#file").click(); } });
["dragover", "dragenter"].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave", "drop"].forEach((t) => drop.addEventListener(t, () => drop.classList.remove("over")));
drop.addEventListener("drop", (e) => { e.preventDefault(); uploadFile(e.dataTransfer.files[0]); });
