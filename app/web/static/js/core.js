/* Shared helpers. No inline scripts anywhere (CSP). All dynamic text goes through textContent. */
(function () {
  const CI = (window.CI = {});
  const PALETTE = { blue: "#2f8bff", cyan: "#19d3ff", amber: "#ffb020", rose: "#ff6b81", green: "#35d39a", grid: "#23427a", text: "#9db3d8" };
  CI.PALETTE = PALETTE;

  CI.h = function (tag, attrs, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k === "class") el.className = v;
      else if (k === "text") el.textContent = v;
      else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
    return el;
  };
  const $ = (CI.$ = (sel, root) => (root || document).querySelector(sel));
  CI.$$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  CI.clear = (el) => { while (el.firstChild) el.removeChild(el.firstChild); return el; };

  CI.pct = (x, d = 1) => (x == null || isNaN(x) ? "—" : (100 * x).toFixed(d) + "%");
  CI.num = (x, d = 3) => (x == null || isNaN(x) ? "—" : Number(x).toFixed(d));
  CI.dt = (iso) => { if (!iso) return "—"; const d = new Date(iso); return isNaN(d) ? "—" : d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }); };

  CI.api = async function (path, opts = {}) {
    const headers = Object.assign({ Accept: "application/json" }, opts.headers || {});
    let body = opts.body;
    if (body && typeof body !== "string") { body = JSON.stringify(body); headers["Content-Type"] = "application/json"; }
    let res;
    try { res = await fetch(path, { method: opts.method || "GET", headers, body }); }
    catch (e) { throw new Error("Network error. Please check your connection and try again."); }
    let data = null;
    try { data = await res.json(); } catch (_) { /* non-JSON */ }
    if (!res.ok) {
      let msg = (data && (data.message || data.detail)) || `Request failed (${res.status}).`;
      if (Array.isArray(msg)) msg = "Please check your input.";
      if (res.status === 429) msg = "Too many requests. Please wait a moment.";
      const err = new Error(msg); err.status = res.status; throw err;
    }
    return data;
  };

  CI.state = function (container, kind, msg) {
    CI.clear(container);
    const inner = kind === "loading" ? [CI.h("span", { class: "spinner-ci", role: "status", "aria-label": "Loading" }), CI.h("div", { class: "mt-2", text: msg || "Loading…" })]
      : [CI.h("div", { text: msg || (kind === "error" ? "Something went wrong." : "Nothing to show yet.") })];
    container.append(CI.h("div", { class: "state " + kind, role: kind === "error" ? "alert" : null }, inner));
  };

  CI.badge = function (name, size) {
    let hash = 0; for (const c of name || "?") hash = (hash * 31 + c.charCodeAt(0)) >>> 0;
    const initials = (name || "?").split(/\s+/).map((w) => w[0]).join("").slice(0, 3).toUpperCase();
    const el = CI.h("span", { class: "team-badge", "aria-hidden": "true", text: initials, title: name });
    el.style.background = `hsl(${hash % 360} 55% 38%)`;
    if (size) { el.style.width = el.style.height = size + "px"; }
    return el;
  };
  CI.team = (name) => CI.h("span", { class: "d-inline-flex align-items-center gap-2" }, CI.badge(name), name);

  /* Chart.js wrapper: one chart per canvas, themed defaults. */
  const charts = {};
  CI.chart = function (id, config) {
    const canvas = document.getElementById(id);
    if (!canvas) return null;
    if (typeof Chart === "undefined") { canvas.replaceWith(CI.h("div", { class: "state error", text: "Chart library could not be loaded." })); return null; }
    if (charts[id]) charts[id].destroy();
    Chart.defaults.color = PALETTE.text; Chart.defaults.borderColor = PALETTE.grid; Chart.defaults.font.family = "system-ui, sans-serif";
    config.options = Object.assign({ responsive: true, maintainAspectRatio: false }, config.options || {});
    charts[id] = new Chart(canvas, config);
    return charts[id];
  };

  /* Generic table: columns = [{key|fn, label, sort?, align?}] */
  CI.table = function (columns, rows, opts = {}) {
    const state = { sort: opts.sort || null, dir: -1 };
    const wrap = CI.h("div", { class: "table-responsive" });
    const render = () => {
      let data = rows.slice();
      if (state.sort) { const c = columns.find((c) => c.label === state.sort); const val = (r) => (c.sortVal ? c.sortVal(r) : r[c.key]); data.sort((a, b) => ((val(a) ?? -Infinity) > (val(b) ?? -Infinity) ? 1 : -1) * state.dir); }
      const thead = CI.h("thead", {}, CI.h("tr", {}, columns.map((c) => {
        const th = CI.h("th", { scope: "col", class: (c.sort ? "sortable " : "") + (c.align === "end" ? "text-end" : ""), text: c.label + (state.sort === c.label ? (state.dir < 0 ? " ▼" : " ▲") : "") });
        if (c.sort) { th.tabIndex = 0; const go = () => { state.dir = state.sort === c.label ? -state.dir : -1; state.sort = c.label; render(); }; th.addEventListener("click", go); th.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); }); }
        return th; })));
      const tbody = CI.h("tbody", {}, data.map((r) => { const tr = CI.h("tr", opts.onRow ? { class: "cursor-pointer", style: "cursor:pointer", tabindex: 0 } : {}, columns.map((c) => CI.h("td", { class: c.align === "end" ? "text-end" : "" }, c.fn ? c.fn(r) : (r[c.key] ?? "—"))));
        if (opts.onRow) { tr.addEventListener("click", () => opts.onRow(r)); tr.addEventListener("keydown", (e) => { if (e.key === "Enter") opts.onRow(r); }); } return tr; }));
      CI.clear(wrap).append(CI.h("table", { class: "table table-hover align-middle mb-0" }, thead, tbody));
    };
    render();
    return wrap;
  };

  CI.fillTeamSelect = function (sel, teams, placeholder) {
    CI.clear(sel).append(CI.h("option", { value: "", text: placeholder || "Select team…" }));
    teams.forEach((t) => sel.append(CI.h("option", { value: t.team, text: t.team })));
  };

  CI.notice = (kind, text) => CI.h("div", { class: `alert alert-${kind} py-2 small mb-3`, role: kind === "danger" ? "alert" : "status", text });

  /* Footer: data source + last updated */
  CI.loadMeta = async function () {
    const box = document.getElementById("data-meta"); if (!box) return null;
    try {
      const m = await CI.api("/api/meta");
      CI.clear(box).append("Historical data: ", CI.h("a", { href: "https://cricsheet.org", target: "_blank", rel: "noopener noreferrer", text: "Cricsheet" }),
        ` · ${m.matches ?? 0} matches · latest match ${m.latest_match_date || "—"} · synced ${m.history_last_synced ? CI.dt(m.history_last_synced) : "never"}`);
      return m;
    } catch (e) { box.textContent = "Data sources: unavailable right now."; return null; }
  };
  document.addEventListener("DOMContentLoaded", () => { CI.loadMeta(); });
})();
