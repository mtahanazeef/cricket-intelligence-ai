(async function () {
  const { $, api, h, clear, state } = CI;
  const sel = $("#st_t"), out = $("#st-out");
  async function load() {
    state(out, "loading");
    try {
      const r = await api(`/api/tournaments/${encodeURIComponent(sel.value)}/standings`);
      clear(out).append(h("div", { class: "alert alert-success py-2 small" }, h("span", { class: "badge badge-actual me-2", text: "ACTUAL" }), r.label, r.is_example ? " (Example tournament with placeholder teams.)" : ""),
        r.source ? h("div", { class: "small text-secondary mb-3", text: "Source: " + r.source }) : null,
        ...Object.entries(r.standings).map(([g, rows]) => h("div", { class: "ci-card mb-3" }, h("h2", { text: "Group " + g }), CI.table([
          { label: "#", fn: (x) => rows.indexOf(x) + 1 }, { label: "Team", fn: (x) => CI.team(x.team) }, { label: "P", key: "played", align: "end" }, { label: "W", key: "won", align: "end" },
          { label: "L", key: "lost", align: "end" }, { label: "T", key: "tied", align: "end" }, { label: "NR", key: "no_result", align: "end" }, { label: "Pts", key: "points", align: "end" }], rows))));
    } catch (e) { state(out, "error", e.message); }
  }
  try {
    const t = await api("/api/tournaments");
    if (!t.items.length) return state(out, "empty", "No tournaments configured.");
    t.items.forEach((x) => sel.append(h("option", { value: x.id, text: x.name })));
    sel.addEventListener("change", load); load();
  } catch (e) { state(out, "error", e.message); }
})();
