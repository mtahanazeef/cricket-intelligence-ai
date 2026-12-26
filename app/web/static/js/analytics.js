(async function () {
  const { $, api, h, clear, state, pct, num } = CI;
  let models = [], mon = null;
  try { [models, mon] = await Promise.all([api("/api/models").then((r) => r.models), api("/api/monitoring")]); }
  catch (e) { return state($("#an-top"), "error", e.message); }
  const pre = models.find((m) => m.kind === "prematch" && m.status === "active");
  if (!pre) state($("#an-top"), "empty", "No active pre-match model yet. Train one from the admin area.");
  else {
    const C = pre.candidates, names = Object.keys(C), b = pre.baselines || {};
    const labels = [...names.map((n) => n.replace(/_/g, " ")), "elo only", "coin flip"];
    CI.chart("c-cmp", { type: "bar", data: { labels, datasets: [{ label: "Test log loss", data: [...names.map((n) => C[n].test_calibrated.log_loss), b.elo_only?.log_loss, b.coin_flip?.log_loss],
      backgroundColor: [...names.map((n) => (n === pre.algorithm ? CI.PALETTE.cyan : CI.PALETTE.blue)), CI.PALETTE.amber, "#6b7fa8"], borderRadius: 6 }] }, options: { plugins: { legend: { display: false } }, scales: { y: { beginAtZero: false } } } });
    const g = pre.global_importance;
    if (g?.items?.length) { CI.chart("c-imp", { type: "bar", data: { labels: g.items.map((x) => x.label), datasets: [{ data: g.items.map((x) => x.importance), backgroundColor: CI.PALETTE.cyan, borderRadius: 4 }] }, options: { indexAxis: "y", plugins: { legend: { display: false } } } }); $("#imp-method").textContent = `Mean absolute contribution · method: ${g.method}`; }
    const sel = C[pre.algorithm];
    clear($("#an-top")).append(h("div", { class: "row g-3 mb-3" }, [["Selected model", pre.algorithm.replace(/_/g, " ")], ["Test accuracy", pct(sel.test_calibrated.accuracy)], ["Test log loss", num(sel.test_calibrated.log_loss)], ["Brier score", num(sel.test_calibrated.brier)], ["Test matches", pre.rows?.test]].map(([l, v]) => h("div", { class: "col-6 col-lg" }, h("div", { class: "ci-card kpi" }, h("div", { class: "l", text: l }), h("div", { class: "v", style: "font-size:1.4rem", text: v ?? "—" }))))),
      pre.promotion ? CI.notice("info", "Promotion: " + (pre.promotion.reasons || []).join("; ")) : null);
  }
  const a = mon.accuracy_after_outcomes || {};
  clear($("#mon")).append(h("dl", { class: "kv mb-0" }, h("dt", { text: "Predictions (all time)" }), h("dd", { text: mon.predictions.total }), h("dt", { text: "Last 24 h" }), h("dd", { text: mon.predictions.last_24h }),
    h("dt", { text: "With known outcome" }), h("dd", { text: a.resolved ?? 0 }), h("dt", { text: "Live accuracy" }), h("dd", { text: pct(a.accuracy) }), h("dt", { text: "Live Brier / log loss" }), h("dd", { text: `${num(a.brier)} / ${num(a.log_loss)}` }),
    h("dt", { text: "Provider availability" }), h("dd", { text: mon.provider_availability_last_50 == null ? "no sync yet" : pct(mon.provider_availability_last_50, 0) }), h("dt", { text: "Sync failures (7 d)" }), h("dd", { text: JSON.stringify(mon.sync_failures_7d) === "{}" ? "none" : Object.entries(mon.sync_failures_7d).map(([k, v]) => `${k}: ${v}`).join(", ") })),
    h("div", { class: "small text-secondary mt-2", text: mon.note }));
  const d = mon.feature_drift_psi || {};
  if (d.note) state($("#drift"), "empty", d.note);
  else if (!Object.keys(d).length) state($("#drift"), "empty", "No drift data yet.");
  else clear($("#drift")).append(CI.table([{ label: "Feature", key: "f" }, { label: "PSI", fn: (r) => r.psi, align: "end" }, { label: "Level", fn: (r) => h("span", { class: "badge " + (r.level === "high" ? "text-bg-danger" : r.level === "moderate" ? "text-bg-warning" : "badge-actual"), text: r.level }) }],
    Object.entries(d).map(([f, v]) => ({ f, ...v }))), h("div", { class: "small text-secondary mt-2", text: "PSI < 0.1 stable, 0.1–0.25 moderate shift, > 0.25 significant shift." }));
  clear($("#versions")).append(CI.table([{ label: "Kind", key: "kind" }, { label: "Version", key: "version" }, { label: "Algorithm", key: "algorithm" }, { label: "Status", fn: (m) => h("span", { class: "badge " + (m.status === "active" ? "badge-actual" : "badge-soft"), text: m.status }) }, { label: "Created", fn: (m) => CI.dt(m.created_at) }, { label: "Note", fn: (m) => m.reason || "" }], models));
})();
