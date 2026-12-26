(async function () {
  const { $, api, h, clear, state, pct } = CI;
  const A = $("#team_a"), B = $("#team_b"), TW = $("#toss_winner"), out = $("#result");
  try {
    const teams = await api("/api/teams?min_matches=20");
    CI.fillTeamSelect(A, teams, "Select Team A"); CI.fillTeamSelect(B, teams, "Select Team B");
  } catch (e) { clear(out).append(h("div", { class: "ci-card" }, h("div", { class: "state error", text: e.message }))); return; }
  const syncToss = () => { clear(TW).append(h("option", { value: "", text: "Unknown" })); [A.value, B.value].filter(Boolean).forEach((t) => TW.append(h("option", { value: t, text: t }))); };
  A.addEventListener("change", syncToss); B.addEventListener("change", syncToss);

  $("#pf").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (!A.value || !B.value) return CI.state(out, "error", "Please choose both teams.");
    if (A.value === B.value) return CI.state(out, "error", "Choose two different teams.");
    const body = { team_a: A.value, team_b: B.value };
    for (const k of ["venue", "toss_winner", "toss_decision", "match_date"]) { const v = $("#" + k).value.trim(); if (v) body[k] = v; }
    const btn = $("#go"); btn.disabled = true;
    clear(out).append(h("div", { class: "ci-card" })); state(out.firstChild, "loading", "Running the model…");
    try { render(await api("/api/predict", { method: "POST", body })); }
    catch (e) { clear(out).append(h("div", { class: "ci-card" }, h("div", { class: "state error", role: "alert", text: e.message }))); }
    finally { btn.disabled = false; }
  });

  function render(r) {
    const a = r.prob_a, b = r.prob_b;
    const card = h("div", { class: "ci-card" },
      h("div", { class: "d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3" },
        h("div", { class: "d-flex align-items-center gap-3" }, CI.team(r.team_a), h("span", { class: "text-secondary", text: "vs" }), CI.team(r.team_b)),
        h("span", { class: "badge badge-soft", text: `Confidence: ${r.confidence.label}` })),
      h("div", { class: "prob-bar mb-1", role: "img", "aria-label": `${r.team_a} ${pct(a)}, ${r.team_b} ${pct(b)}` },
        h("div", { class: "prob-a", style: `width:${(a * 100).toFixed(1)}%`, text: pct(a) }), h("div", { class: "prob-b", style: `width:${(b * 100).toFixed(1)}%`, text: pct(b) })),
      h("div", { class: "d-flex justify-content-between small text-secondary mb-3" }, h("span", { text: r.team_a }), h("span", { text: r.team_b })),
      ...(r.warnings || []).map((w) => CI.notice("warning", w)));
    if (r.explanation && r.explanation.top?.length) {
      card.append(h("h3", { text: "Why this prediction?" }),
        h("div", { class: "chart-box" }, h("canvas", { id: "c-shap", role: "img", "aria-label": "Feature contributions" })),
        h("div", { class: "small text-secondary mt-2", text: `Blue bars favour ${r.team_a}; amber bars favour ${r.team_b}. Method: ${r.explanation.method}. Units are model log-odds / margin.` }));
    } else card.append(h("div", { class: "small text-secondary", text: "Explanation unavailable for this prediction." }));
    card.append(h("hr"), h("div", { class: "small text-secondary" }, `Model: ${(r.model.algorithm || "").replace(/_/g, " ")} (v${r.model.id}) · generated ${CI.dt(r.generated_at)} · `, h("span", { text: r.disclaimer })));
    clear(out).append(card);
    if (r.explanation?.top?.length) {
      const t = r.explanation.top;
      CI.chart("c-shap", { type: "bar", data: { labels: t.map((x) => x.label), datasets: [{ data: t.map((x) => x.contribution), backgroundColor: t.map((x) => (x.contribution >= 0 ? CI.PALETTE.blue : CI.PALETTE.amber)), borderRadius: 4 }] },
        options: { indexAxis: "y", plugins: { legend: { display: false }, tooltip: { callbacks: { afterLabel: (c) => "Value: " + Number(t[c.dataIndex].value).toFixed(3) } } } } });
    }
  }
})();
