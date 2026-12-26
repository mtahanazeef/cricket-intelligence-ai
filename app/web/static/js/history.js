(function () {
  const { $, api, h, clear, state, pct } = CI;
  const LIM = 20;
  function pager(box, total, offset, go) {
    clear(box).append(h("button", { class: "btn btn-ghost btn-sm", disabled: offset <= 0, onclick: () => go(Math.max(0, offset - LIM)), text: "← Newer" }),
      h("span", { class: "small text-secondary align-self-center", text: `${total ? offset + 1 : 0}–${Math.min(offset + LIM, total)} of ${total}` }),
      h("button", { class: "btn btn-ghost btn-sm", disabled: offset + LIM >= total, onclick: () => go(offset + LIM), text: "Older →" }));
  }
  async function preds(offset = 0) {
    const out = $("#pred-out"); state(out, "loading");
    try {
      const r = await api(`/api/predictions?limit=${LIM}&offset=${offset}`);
      if (!r.items.length) { clear($("#pred-pager")); return state(out, "empty", "No predictions yet. Make one on the Match Predictor page."); }
      clear(out).append(CI.table([
        { label: "Made", fn: (x) => CI.dt(x.created_at) }, { label: "Match", fn: (x) => `${x.team_a} vs ${x.team_b}` }, { label: "P(A wins)", fn: (x) => pct(x.prob_a), align: "end" },
        { label: "Result", fn: (x) => (x.outcome ? h("span", { class: "badge " + (x.outcome.correct ? "badge-actual" : "badge-sim"), text: `${x.outcome.winner} · ${x.outcome.correct ? "correct" : "wrong"}` }) : h("span", { class: "text-secondary", text: "pending" })) }], r.items));
      pager($("#pred-pager"), r.total, offset, preds);
    } catch (e) { state(out, "error", e.message); }
  }
  async function matches(offset = 0) {
    const out = $("#match-out"); state(out, "loading");
    const team = $("#mh_team").value;
    try {
      const r = await api(`/api/matches?limit=${LIM}&offset=${offset}` + (team ? "&team=" + encodeURIComponent(team) : ""));
      if (!r.items.length) { clear($("#match-pager")); return state(out, "empty", "No matches found."); }
      clear(out).append(CI.table([{ label: "Date", key: "date" }, { label: "Match", fn: (x) => `${x.team1} vs ${x.team2}` }, { label: "Winner", fn: (x) => x.winner || x.result }, { label: "Venue", key: "venue" }, { label: "Event", key: "event" }], r.items));
      pager($("#match-pager"), r.total, offset, matches);
    } catch (e) { state(out, "error", e.message); }
  }
  preds();
  api("/api/teams?min_matches=20").then((t) => { CI.fillTeamSelect($("#mh_team"), t, "All teams"); }).catch(() => {});
  $("#mh_team").addEventListener("change", () => matches(0));
  document.querySelector('[data-bs-target="#tab-match"]').addEventListener("shown.bs.tab", () => matches(0), { once: true });
})();
