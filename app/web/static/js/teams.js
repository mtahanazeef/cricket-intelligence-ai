(async function () {
  const { $, api, h, clear, state, pct } = CI;
  const tbl = $("#teams-table"), det = $("#team-detail"), cmp = $("#cmp-out");
  state(tbl, "loading");
  let teams = [];
  const form = (arr) => h("span", {}, (arr || []).slice(-10).map((x) => h("span", { class: "form-dot " + (x ? "w" : "l"), title: x ? "Win" : "Loss" })));
  function draw(filter = "") {
    const rows = teams.filter((t) => t.team.toLowerCase().includes(filter.toLowerCase()));
    if (!rows.length) return state(tbl, "empty", "No teams match.");
    clear(tbl).append(CI.table([
      { label: "Team", fn: (r) => CI.team(r.team), sort: true, sortVal: (r) => r.team },
      { label: "Elo", key: "elo", sort: true, align: "end" },
      { label: "Matches", key: "matches", sort: true, align: "end" },
      { label: "Win %", fn: (r) => (r.win_pct == null ? "—" : r.win_pct + "%"), sort: true, sortVal: (r) => r.win_pct, align: "end" },
      { label: "Form", fn: (r) => form(r.form_last10) }], rows, { sort: "Elo", onRow: (r) => detail(r.team) }));
  }
  async function detail(name) {
    state(det, "loading");
    try {
      const d = await api("/api/teams/" + encodeURIComponent(name));
      clear(det).append(h("h2", {}, CI.team(d.team)), h("dl", { class: "kv" }, h("dt", { text: "Elo" }), h("dd", { text: d.elo }), h("dt", { text: "Matches" }), h("dd", { text: d.matches })),
        h("h3", { class: "mt-3", text: "Win rate by year" }), h("div", { class: "chart-box" }, h("canvas", { id: "c-year", role: "img", "aria-label": "Win rate by year" })),
        h("h3", { class: "mt-3", text: "Most frequent opponents" }), CI.table([{ label: "Opponent", key: "opponent" }, { label: "P", key: "played", align: "end" }, { label: "W", key: "wins", align: "end" }, { label: "Win %", fn: (r) => pct(r.wins / r.played, 0), align: "end" }], d.by_opponent));
      const yrs = d.by_year.filter((y) => y.played >= 3);
      CI.chart("c-year", { type: "line", data: { labels: yrs.map((y) => y.year), datasets: [{ label: "Win rate %", data: yrs.map((y) => +(100 * y.wins / y.played).toFixed(1)), borderColor: CI.PALETTE.cyan, backgroundColor: CI.PALETTE.cyan + "33", fill: true, tension: .25 }] }, options: { plugins: { legend: { display: false } }, scales: { y: { min: 0, max: 100 } } } });
    } catch (e) { state(det, "error", e.message); }
  }
  try {
    teams = await api("/api/teams?min_matches=1");
    CI.fillTeamSelect($("#cmp_a"), teams, "Team A"); CI.fillTeamSelect($("#cmp_b"), teams, "Team B");
    teams.length ? draw() : state(tbl, "empty", "No team data yet. An administrator needs to load historical data.");
  } catch (e) { state(tbl, "error", e.message); }
  $("#team-search").addEventListener("input", (e) => draw(e.target.value));
  $("#cmp_go").addEventListener("click", async () => {
    const a = $("#cmp_a").value, b = $("#cmp_b").value;
    if (!a || !b || a === b) return state(cmp, "error", "Choose two different teams.");
    state(cmp, "loading");
    try {
      const r = await api(`/api/teams/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`);
      const hh = r.head_to_head;
      clear(cmp).append(h("div", { class: "row g-3" },
        h("div", { class: "col-md-6" }, h("h3", { text: "Head to head" }), hh.played ? h("p", {}, `${hh.played} decided ODIs: `, h("b", { text: `${a} ${hh.a_wins}` }), " – ", h("b", { text: `${b} ${hh.b_wins}` })) : h("p", { class: "text-secondary", text: "These teams have no recorded decided matches." }),
          CI.table([{ label: "Date", key: "date" }, { label: "Winner", key: "winner" }, { label: "Venue", key: "venue" }], hh.recent)),
        h("div", { class: "col-md-6" }, h("h3", { text: "Model estimate" }), r.prediction ? h("div", {}, h("div", { class: "prob-bar" }, h("div", { class: "prob-a", style: `width:${r.prediction.prob_a * 100}%`, text: pct(r.prediction.prob_a, 0) }), h("div", { class: "prob-b", style: `width:${r.prediction.prob_b * 100}%`, text: pct(r.prediction.prob_b, 0) })),
          h("div", { class: "small text-secondary mt-2", text: "Neutral venue, no toss information." }), h("a", { class: "btn btn-ghost btn-sm mt-2", href: "/predictor", text: "Full prediction with explanation" })) : h("p", { class: "text-secondary", text: "No active model available." }))));
    } catch (e) { state(cmp, "error", e.message); }
  });
})();
