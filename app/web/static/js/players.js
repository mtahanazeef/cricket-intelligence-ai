(function () {
  const { $, api, h, clear, state } = CI;
  const res = $("#presults"), det = $("#pdetail");
  $("#psearch").addEventListener("submit", async (e) => {
    e.preventDefault();
    const q = $("#pq").value.trim();
    if (q.length < 2) return state(res, "error", "Type at least 2 letters.");
    state(res, "loading");
    try {
      const r = await api("/api/players?q=" + encodeURIComponent(q));
      if (!r.items.length) return state(res, "empty", "No players found.");
      clear(res).append(h("div", { class: "list-group" }, r.items.map((p) => h("button", { class: "list-group-item list-group-item-action bg-transparent text-light border-secondary-subtle", type: "button", onclick: () => open(p.player) }, h("div", { class: "fw-semibold", text: p.player }), h("div", { class: "small text-secondary", text: p.team })))));
    } catch (err) { state(res, "error", err.message); }
  });
  const LBL = { runs: "Expected runs", wickets: "Expected wickets", strike_rate: "Expected strike rate", economy: "Expected economy" };
  async function open(name) {
    clear(det).append(h("div", { class: "ci-card" })); state(det.firstChild, "loading");
    try {
      const p = await api("/api/players/" + encodeURIComponent(name)), c = p.career;
      const avg = c.dismissals ? (c.runs / c.dismissals).toFixed(2) : "—", sr = c.balls_faced ? (100 * c.runs / c.balls_faced).toFixed(1) : "—", econ = c.balls_bowled ? (c.runs_conceded / (c.balls_bowled / 6)).toFixed(2) : "—";
      const fc = Object.entries(p.forecasts).map(([k, f]) => h("div", { class: "col-6 col-md-3" }, h("div", { class: "ci-card kpi" }, h("div", { class: "l", text: LBL[k] }), h("div", { class: "v", text: f.expected.toFixed(k === "wickets" ? 2 : 1) }), h("div", { class: "small text-secondary", text: `typical error ±${f.model_test_mae.toFixed(1)} · ${f.based_on_innings} innings` }))));
      const na = Object.entries(p.forecasts_unavailable).map(([k, why]) => h("li", { text: `${LBL[k]}: not available (${why})` }));
      clear(det).append(h("div", { class: "ci-card" }, h("h2", { text: p.player }), h("div", { class: "small text-secondary mb-3", text: p.teams.join(", ") }),
        h("div", { class: "row g-3 mb-3" }, [["Runs", c.runs], ["Batting avg", avg], ["Strike rate", sr], ["Wickets", c.wickets], ["Economy", econ], ["Batting inns", c.batting_innings]].map(([l, v]) => h("div", { class: "col-6 col-md-4" }, h("div", { class: "kpi" }, h("div", { class: "l", text: l }), h("div", { class: "v", style: "font-size:1.4rem", text: v }))))),
        h("h3", { text: "Recent batting scores" }), h("div", { class: "chart-box" }, h("canvas", { id: "c-recent", role: "img", "aria-label": "Recent runs" })),
        h("h3", { class: "mt-3", text: "Next-match forecast" }), fc.length ? h("div", { class: "row g-3" }, fc) : null,
        na.length ? h("ul", { class: "small text-secondary mt-2" }, na) : null, h("div", { class: "small text-secondary", text: p.note })));
      if (p.recent_runs.length) CI.chart("c-recent", { type: "bar", data: { labels: p.recent_runs.map((_, i) => i + 1), datasets: [{ data: p.recent_runs, backgroundColor: CI.PALETTE.blue, borderRadius: 4 }] }, options: { plugins: { legend: { display: false } } } });
    } catch (err) { clear(det).append(h("div", { class: "ci-card" }, h("div", { class: "state error", text: err.message }))); }
  }
})();
