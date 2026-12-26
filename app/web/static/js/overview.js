(async function () {
  const { $, api, pct, h, clear, state } = CI;
  api("/api/meta").then((m) => ($("#k-matches").textContent = (m.matches ?? 0).toLocaleString())).catch(() => {});
  api("/api/monitoring").then((m) => ($("#k-preds").textContent = (m.predictions?.total ?? 0).toLocaleString())).catch(() => {});
  api("/api/models").then((r) => {
    const m = (r.models || []).find((x) => x.kind === "prematch" && x.status === "active");
    if (!m) { $("#k-model").textContent = "Not trained yet"; return; }
    const c = m.candidates?.[m.algorithm];
    $("#k-model").textContent = (m.algorithm || "").replace(/_/g, " ");
    $("#k-acc").textContent = pct(c?.test_calibrated?.accuracy);
  }).catch(() => {});
  const live = $("#live-preview"); state(live, "loading");
  api("/api/live").then((s) => {
    clear(live);
    const on = (s.matches || []).filter((m) => m.started && !m.ended).slice(0, 4);
    if (!on.length) { live.append(h("div", { class: "state", text: s.stale ? "No live data right now (provider offline or not configured)." : "No matches in progress." })); return; }
    on.forEach((m) => live.append(h("div", { class: "score-line" }, h("span", {}, h("span", { class: "live-dot me-2" }), m.name), h("span", { class: "text-secondary small", text: (m.score || []).map((x) => `${x.runs}/${x.wickets}`).join(" · ") }))));
  }).catch((e) => state(live, "error", e.message));
  try {
    const teams = (await api("/api/teams?min_matches=20")).slice(0, 10);
    if (!teams.length) { state($("#elo-state"), "empty", "No team data yet."); return; }
    CI.chart("c-elo", { type: "bar", data: { labels: teams.map((t) => t.team), datasets: [{ label: "Elo rating", data: teams.map((t) => t.elo), backgroundColor: CI.PALETTE.blue, borderRadius: 6 }] },
      options: { indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: { min: 1400 } } } });
  } catch (e) { state($("#elo-state"), "error", e.message); }
})();
