# Final acceptance checklist (honest status)
"Code" = implemented in this repository. "Needs you" = can only be proven on your accounts/data.

| # | Criterion | Status |
|---|---|---|
| 1 | Website publicly accessible | Needs you: deploy (docs/deployment.md) |
| 2 | Visitors use dashboard without registration | Code: all public pages/APIs have no login |
| 3 | Backend works in production | Needs you: not run in production; API tests (`tests/test_api.py`) need to be run |
| 4 | PostgreSQL works in production | Needs you: Alembic migration written; untested on Neon |
| 5 | Historical data processed | Needs you: run download/build/load-csv on real Cricsheet data |
| 6 | At least one ML model trained and evaluated | Code ready; run `train_local.py`. Metrics only exist after you run it on real data |
| 7 | Predictions use actual trained models | Code: `/api/predict` returns 503 if no active model (no fake fallback) |
| 8 | Live data connected to a verified provider | Needs you: API key; adapter is unverified against the live API |
| 9 | Live probabilities update when data changes | Code: sync job + SSE; needs working provider + in-play models pushed |
| 10 | Tournament simulations work | Code + tests on the engine; add real fixture JSON; only an example tournament ships |
| 11 | SHAP explanations work | Code; SHAP path not executed in the authoring environment (fallback for linear models tested) |
| 12 | Prediction history stored | Code (append-only table + trigger on PostgreSQL) |
| 13 | Automated tests pass | 18 tests passed in the authoring environment (ML, simulator, providers, limiter, host checks); the API test module (6 tests) was skipped there - run it |
| 14 | API credentials protected | Code: server-side only, never logged or returned; admin shows presence only |
| 15 | Deployment & install docs complete | Done (this folder) |
