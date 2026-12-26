# Architecture

```
 Browser (HTML/CSS/vanilla JS, Bootstrap 5, Chart.js)
        │  REST + Server-Sent Events
        ▼
 FastAPI web service (Render) ──────────────► PostgreSQL (Neon)
   public API · admin API · Jinja pages           matches, player_stats, model_versions (artifacts),
   in-memory: active model(s), rating state,      predictions (append-only), prediction_outcomes,
   TTL cache, rate limiter                        sync_logs, live_matches (cache)
        ▲                                                  ▲
        │ separate OS processes (never inside the web server)
 Jobs / worker: sync-live · sync-history · train · pipeline · push-models
   (GitHub Actions cron, or an always-on Render worker, or run from your PC)
        ▲
 Providers: Cricsheet (history ZIP) · live provider adapter (CricAPI) behind a provider-independent interface
```

## Key decisions
* **Training and inference are separate.** The web process only runs `predict_proba` on the *active* model. Training
  runs as a subprocess/job. Live scores are fetched by the sync job, which also computes in-play predictions and
  stores them; browsers read cached rows. A provider outage therefore never breaks the site.
* **Models live in PostgreSQL**, compressed, one row per version (`model_versions`). Render's disk is ephemeral.
  Only the active prematch/in-play bundles are held in memory; player models use a 2-item LRU.
* **Ball-by-ball states are not stored in the database** (hundreds of thousands of rows would crowd a free Neon plan).
  In-play models are trained on your PC from the CSVs and uploaded with `push-models`.
* **Immutability:** `predictions` is append-only (PostgreSQL trigger); results are written to `prediction_outcomes`.
* **Leakage control:** `RatingState` computes features before applying each match's result; one code path serves
  training and live prediction.
* **Order symmetry:** predictions average (A,B) and (B,A) orderings so the result does not depend on which team is "A".
* **Single-instance assumptions:** the rate limiter and caches are in-process. Scale out only after moving them to Redis.

## Code map
| Path | Purpose |
|---|---|
| `app/ml/` | Cricsheet parser, features, training, in-play, players, SHAP (no web/DB imports) |
| `app/sim/` | Monte Carlo engine and tournament config loader |
| `app/services/` | registry, ratings, predictor, stats, live sync, monitoring |
| `app/pipeline/` | ingestion and DB training jobs |
| `app/providers/` | provider interface + CricAPI adapter |
| `app/api/` | public, live, admin routers and auth |
| `app/web/` | Jinja templates, CSS, JS |
| `migrations/` | Alembic migrations |
