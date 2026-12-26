(function () {
  const { $, api, h, clear, state, pct } = CI;
  const list = $("#live-list"), banner = $("#live-banner"), meta = $("#live-meta");
  state(list, "loading", "Loading live matches…");

  function card(m) {
    const [t1, t2] = m.teams;
    const lines = (m.score || []).length ? m.score.map((s) => h("div", { class: "score-line" }, CI.team(s.team || "?"), h("span", { class: "s", text: `${s.runs}/${s.wickets} (${s.overs} ov)` })))
      : [h("div", { class: "text-secondary small", text: "No score yet." })];
    const p = m.prediction;
    let pred;
    if (p && p.available) {
      pred = h("div", { class: "mt-3" }, h("div", { class: "small text-secondary mb-1", text: "In-play win probability" }),
        h("div", { class: "prob-bar" }, h("div", { class: "prob-a", style: `width:${(p.team_a_win * 100).toFixed(1)}%`, text: pct(p.team_a_win, 0) }), h("div", { class: "prob-b", style: `width:${(p.team_b_win * 100).toFixed(1)}%`, text: pct(p.team_b_win, 0) })),
        h("div", { class: "d-flex justify-content-between small text-secondary mt-1" }, h("span", { text: p.team_a }), h("span", { text: p.team_b })),
        h("div", { class: "small text-secondary mt-2", text: `Updated ${CI.dt(p.predicted_at)} · tie/no-result not modelled` }),
        p.limitations?.length ? h("details", { class: "small text-secondary" }, h("summary", { text: "Limitations" }), h("ul", { class: "mb-0" }, p.limitations.map((l) => h("li", { text: l })))) : null);
    } else pred = h("div", { class: "small text-secondary mt-3", text: p?.reason || "No prediction for this match." });
    const status = m.ended ? h("span", { class: "badge badge-soft", text: "Completed" }) : m.started ? h("span", { class: "badge text-bg-danger" }, h("span", { class: "live-dot me-1" }), "LIVE") : h("span", { class: "badge badge-soft", text: "Upcoming" });
    return h("div", { class: "col-md-6 col-xl-4" }, h("div", { class: "ci-card" },
      h("div", { class: "d-flex justify-content-between gap-2 mb-2" }, h("div", { class: "fw-semibold", text: m.name }), status),
      h("div", { class: "small text-secondary mb-2", text: [m.type ? m.type.toUpperCase() : null, m.venue].filter(Boolean).join(" · ") }),
      ...lines, h("div", { class: "small mt-2", text: m.status || "" }), pred));
  }

  function render(s) {
    clear(banner);
    if (s.stale) banner.append(CI.notice("warning", (s.message || "Data may be out of date.") + (s.last_updated ? ` Last verified update: ${CI.dt(s.last_updated)}.` : " No verified data has been stored yet.")));
    meta.textContent = `Source: ${s.source || "—"} · last updated ${CI.dt(s.last_updated)} · provider status: ${s.provider_status}`;
    clear(list);
    if (!s.matches?.length) return list.append(h("div", { class: "col-12" }, h("div", { class: "ci-card" }, h("div", { class: "state", text: "No live matches to show. If you run this site, check the live provider configuration in the admin area." }))));
    s.matches.forEach((m) => list.append(card(m)));
  }

  let poll = null;
  const startPolling = () => { if (poll) return; poll = setInterval(() => api("/api/live").then(render).catch(() => {}), 30000); };
  api("/api/live").then(render).catch((e) => state(list, "error", e.message));
  if ("EventSource" in window) {
    const es = new EventSource("/api/live/stream");
    es.addEventListener("snapshot", (e) => { try { render(JSON.parse(e.data)); } catch (_) {} });
    es.onerror = () => { startPolling(); };  // EventSource retries by itself; polling is a safety net
  } else startPolling();
})();
