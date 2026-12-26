(function () {
  const { $, api, h, clear, state } = CI;
  const KEY = "ci_admin";
  const tok = () => { try { return sessionStorage.getItem(KEY) || ""; } catch (_) { return ""; } };
  const A = (path, opts = {}) => api("/api/admin" + path, Object.assign({}, opts, { headers: { Authorization: "Bearer " + tok() } }));
  const show = (on) => { $("#panel").hidden = !on; $("#login").hidden = on; };
  $("#lf").addEventListener("submit", async (e) => {
    e.preventDefault();
    try { sessionStorage.setItem(KEY, $("#tok").value); } catch (_) {}
    $("#tok").value = "";
    try { await load(); show(true); clear($("#login-msg")); } catch (err) { try { sessionStorage.removeItem(KEY); } catch (_) {} clear($("#login-msg")).append(CI.notice("danger", err.message)); }
  });
  $("#logout").addEventListener("click", () => { try { sessionStorage.removeItem(KEY); } catch (_) {} show(false); });
  const JOBS = [["sync-live", "Sync live"], ["sync-history", "Sync history"], ["train", "Train models"], ["pipeline", "Full pipeline"]];
  JOBS.forEach(([j, l]) => $("#jobs").append(h("button", { class: "btn btn-ghost btn-sm", onclick: async () => { try { const r = await A("/jobs/" + j, { method: "POST" }); clear($("#job-msg")).append(CI.notice("success", `Started ${r.started}. ${r.note}`)); } catch (e) { clear($("#job-msg")).append(CI.notice("danger", e.message)); } }, text: l })));
  [["prune_sync_logs", "Prune old sync logs"], ["prune_live_matches", "Prune old live cache"], ["analyze", "ANALYZE (PostgreSQL)"]].forEach(([a, l]) => $("#maint").append(h("button", { class: "btn btn-ghost btn-sm", onclick: async () => { if (!confirm(l + "?")) return; try { const r = await A("/maintenance", { method: "POST", body: { action: a, days: 30 } }); clear($("#job-msg")).append(CI.notice("success", `${r.action}: ${r.rows_affected} rows`)); } catch (e) { clear($("#job-msg")).append(CI.notice("danger", e.message)); } }, text: l })));
  async function activate(id, force) {
    if (!confirm(`Activate model version ${id}?`)) return;
    try { await A(`/models/${id}/activate`, { method: "POST", body: { force } }); await load(); } catch (e) { alert(e.message); }
  }
  async function load() {
    const [s, m, l, c] = await Promise.all([A("/status"), A("/models"), A("/logs?limit=30"), A("/config")]);
    clear($("#sys")).append(h("dl", { class: "kv mb-0" }, h("dt", { text: "Environment" }), h("dd", { text: s.environment }), h("dt", { text: "Database" }), h("dd", { text: s.database }),
      ...Object.entries(s.counts).flatMap(([k, v]) => [h("dt", { text: k.replace(/_/g, " ") }), h("dd", { text: v })]),
      h("dt", { text: "Active models" }), h("dd", { text: s.active_models.map((x) => `${x.kind} (${x.algorithm}, ${x.size_kb} KB)`).join("; ") || "none" })));
    clear($("#models")).append(CI.table([{ label: "ID", key: "id" }, { label: "Kind", key: "kind" }, { label: "Version", key: "version" }, { label: "Algorithm", key: "algorithm" },
      { label: "Status", key: "status" }, { label: "Size", fn: (r) => r.size_kb + " KB" },
      { label: "Test logloss", fn: (r) => { const c0 = r.report?.candidates?.[r.report?.selected]?.test_calibrated; return c0 ? c0.log_loss.toFixed(4) : "—"; }, align: "end" },
      { label: "", fn: (r) => (r.status === "active" || !r.size_kb ? "" : h("button", { class: "btn btn-ghost btn-sm", onclick: () => activate(r.id, r.status === "rejected"), text: r.status === "rejected" ? "Force activate" : "Activate" })) }], m.models));
    clear($("#logs")).append(CI.table([{ label: "#", key: "id" }, { label: "Job", key: "job" }, { label: "Status", key: "status" }, { label: "Started", fn: (r) => CI.dt(r.started_at) }, { label: "Detail", fn: (r) => r.error || JSON.stringify(r.detail).slice(0, 140) }], l.items));
    clear($("#cfg")).append(h("dl", { class: "kv" }, ...Object.entries(c).filter(([k]) => k !== "note").flatMap(([k, v]) => [h("dt", { text: k.replace(/_/g, " ") }), h("dd", { text: Array.isArray(v) ? v.join(", ") || "—" : String(v) })])), h("div", { class: "small text-secondary", text: c.note }));
  }
  if (tok()) load().then(() => show(true)).catch(() => show(false));
})();
