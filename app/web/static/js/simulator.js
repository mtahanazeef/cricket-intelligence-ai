(async function () {
  const { $, api, h, clear, state, pct } = CI;
  const sel = $("#sim_t"), out = $("#sim-out");
  try {
    const t = await api("/api/tournaments");
    if (!t.items.length) return state(out, "empty", "No tournaments configured. Add a JSON file in data/tournaments/.");
    t.items.forEach((x) => sel.append(h("option", { value: x.id, text: x.name })));
  } catch (e) { return state(out, "error", e.message); }
  $("#sim_go").addEventListener("click", async () => {
    const btn = $("#sim_go"); btn.disabled = true; state(out, "loading", "Simulating… this can take a few seconds.");
    try { render(await api(`/api/tournaments/${encodeURIComponent(sel.value)}/simulate`, { method: "POST", body: { n: +$("#sim_n").value } })); }
    catch (e) { state(out, "error", e.message); } finally { btn.disabled = false; }
  });
  function render(r) {
    const P = r.simulated_probabilities;
    clear(out).append(
      h("div", { class: "alert alert-warning py-2 small", role: "note" }, h("span", { class: "badge badge-sim me-2", text: "SIMULATED" }), r.label, r.is_example ? " This is an EXAMPLE tournament with placeholder teams." : ""),
      h("div", { class: "row g-3 mb-3" },
        h("div", { class: "col-lg-7" }, h("div", { class: "ci-card" }, h("h2", { text: "Simulated stage probabilities" }), h("div", { class: "chart-box tall" }, h("canvas", { id: "c-sim", role: "img", "aria-label": "Simulated qualification, final and champion probabilities" })))),
        h("div", { class: "col-lg-5" }, h("div", { class: "ci-card" }, h("h2", { text: "Team ranking (simulated)" }), CI.table([
          { label: "Team", fn: (x) => CI.team(x.team), sort: true, sortVal: (x) => x.team }, { label: "Qualify", fn: (x) => pct(x.qualification), sort: true, sortVal: (x) => x.qualification, align: "end" },
          { label: "Final", fn: (x) => pct(x.final), sort: true, sortVal: (x) => x.final, align: "end" }, { label: "Win", fn: (x) => pct(x.champion), sort: true, sortVal: (x) => x.champion, align: "end" }], P, { sort: "Win" })))),
      h("div", { class: "ci-card" }, h("div", { class: "d-flex align-items-center gap-2 mb-2" }, h("h2", { class: "mb-0", text: "Actual standings so far" }), h("span", { class: "badge badge-actual", text: "ACTUAL" })), standingsTables(r.actual_standings)),
      h("div", { class: "small text-secondary mt-2", text: `${r.n_simulations.toLocaleString()} simulations · ${r.simulated_fixtures} remaining fixtures simulated · model v${r.model_version_id} · ${CI.dt(r.generated_at)} · net run rate is approximated.` }));
    CI.chart("c-sim", { type: "bar", data: { labels: P.map((x) => x.team), datasets: [
      { label: "Qualify", data: P.map((x) => +(100 * x.qualification).toFixed(1)), backgroundColor: CI.PALETTE.blue + "99" },
      { label: "Final", data: P.map((x) => +(100 * x.final).toFixed(1)), backgroundColor: CI.PALETTE.cyan },
      { label: "Champion", data: P.map((x) => +(100 * x.champion).toFixed(1)), backgroundColor: CI.PALETTE.amber }] },
      options: { scales: { y: { max: 100, title: { display: true, text: "Probability (%)" } } } } });
  }
  function standingsTables(st) { return h("div", {}, Object.entries(st).map(([g, rows]) => h("div", { class: "mb-3" }, h("h3", { class: "h6", text: "Group " + g }), CI.table([
    { label: "Team", fn: (x) => CI.team(x.team) }, { label: "P", key: "played", align: "end" }, { label: "W", key: "won", align: "end" }, { label: "L", key: "lost", align: "end" }, { label: "Pts", key: "points", align: "end" }], rows)))); }
})();
