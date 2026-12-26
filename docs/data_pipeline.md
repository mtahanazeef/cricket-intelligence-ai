# Data pipeline

`python -m app.jobs pipeline` runs steps 1-12 below; `sync-history` covers 1-7 and `train` covers 8-12.

| # | Step | Where |
|---|---|---|
| 1 | Retrieve new results: download the configured Cricsheet ZIP (`HISTORY_ZIP_URL`, default "recently added 7 days") | `pipeline/ingest.download_zip` |
| 2 | Validate records (date, distinct teams, winner is a participant, non-negative totals, men's ODI only) | `validate_match`, `cricsheet.parse_match` |
| 3 | Remove duplicates (by Cricsheet match id; existing ids are skipped) | `ingest_zip` |
| 4 | Insert matches and per-player innings rows in chunks | `_bulk` |
| 5 | Recalculate team statistics (Elo, form, head-to-head are rebuilt from matches; cached 10 min) | `services/ratings` |
| 6 | Update player statistics (player_stats rows; forecasts use prior innings only) | `ingest`, `ml/players` |
| 7 | Resolve outcomes for stored predictions (same teams, date +/- 1 day) | `resolve_outcomes` |
| 8 | Decide whether to retrain: new decisive matches since the last model >= `RETRAIN_MIN_NEW_MATCHES` (default 100) | `retrain_recommended` |
| 9 | Train candidates (LR / RF / XGBoost; players) on chronological splits | `ml/train`, `pipeline/training` |
| 10 | Validate on the held-out test block + baselines | `ml/train.train_prematch` |
| 11 | Promote only if criteria pass (see ml_methodology.md); otherwise store as `rejected` | `registry.save_model` |
| 12 | Previous versions are archived, never deleted; admins can re-activate | `registry.activate` |

## First-time load (recommended, from your PC)
```
python scripts/download_cricsheet.py        # full ODI archive
python scripts/build_dataset.py             # parse -> data/processed/*.csv
set DATABASE_URL=<neon url>                 # PowerShell: $env:DATABASE_URL="..."
alembic upgrade head
python -m app.jobs load-csv                 # matches + player rows into Postgres
python scripts/train_local.py               # trains everything, prints real metrics
python -m app.jobs push-models models/<timestamp>
```
## Live data
`python -m app.jobs sync-live` fetches current matches, validates each row (bad rows are dropped and counted),
upserts `live_matches`, and writes ODI in-play probabilities. It stops early when the provider's daily request
budget is nearly used (`PROVIDER_DAILY_RESERVE`) or when rate-limited, keeping the last verified data.
Every run is recorded in `sync_logs` (status, counts, sanitised error).

## Never
Retraining per ball or per score update is not done. Live inference only evaluates a stored model.
