# Cricket Intelligence AI
**AI-Powered Cricket Predictions, Live Analytics & Tournament Intelligence**

A full-stack data-science project: leakage-safe ODI match prediction, in-play win probability, SHAP explanations,
Monte Carlo tournament simulation, player forecasts, live data integration, monitoring, and a public website.
Stack: Python · FastAPI · PostgreSQL · SQLAlchemy/Alembic · scikit-learn · XGBoost · SHAP · pandas/NumPy ·
HTML5/CSS3/vanilla JS · Bootstrap 5 · Chart.js (no React/TypeScript).

> **Status:** code complete for all phases; ML core, simulator, provider parsing and frontend layout were tested in a
> sandbox. The FastAPI/PostgreSQL integration, real Chart.js rendering, live provider and the actual Render/Neon
> deployment have **not** been verified yet - see [docs/acceptance_checklist.md](docs/acceptance_checklist.md).
> No metric is hard-coded: accuracy/log-loss numbers appear only after you train on real data.

## Features
* Pre-match prediction: Logistic Regression vs Random Forest vs XGBoost, chronological validation, tuning, calibration, model versioning, promotion rules.
* In-play prediction (innings 1 & 2) with timestamps; tie/no-result honestly marked "not modelled".
* Explainable AI: per-prediction and global SHAP.
* Monte Carlo tournament simulator (qualification / final / champion), clearly labelled as simulated vs actual standings.
* Player forecasts only where a model beats a baseline.
* Provider-independent live-data layer: auth, retries, validation, caching, daily-budget awareness, sync logs, SSE, graceful degradation.
* Public site (10 pages) + protected admin area; append-only prediction history; monitoring (accuracy, Brier, log loss, drift, failures).
* Security: server-side secrets, admin bearer auth with lockout, rate limiting, timeouts, security headers, host checks, sanitised errors.

## Screenshots
Add your own after running the site: `docs/img/overview.png`, `predictor.png`, `simulator.png` (none are shipped because
screenshots made without real data/charts would be misleading).

## Architecture
See [docs/architecture.md](docs/architecture.md). Short version: browser → FastAPI (web) → PostgreSQL; sync/training run as
separate processes (GitHub Actions cron, a Render worker, or your PC); models are stored in PostgreSQL.

## Quick start (local)
```bash
python -m venv .venv && .venv\Scripts\activate           # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
copy .env.example .env                                   # set ADMIN_SECRET (24+ chars); sqlite is fine locally
python -m pytest -q
alembic upgrade head
python scripts/download_cricsheet.py && python scripts/build_dataset.py
python -m app.jobs load-csv
python scripts/train_local.py                            # real metrics printed here
python -m app.jobs push-models models\20261209-193012        # store models in the DB
uvicorn app.main:app --reload                            # http://127.0.0.1:8000
```
Details: [docs/PHASE2_SETUP.md](docs/PHASE2_SETUP.md), [docs/data_pipeline.md](docs/data_pipeline.md).

## Documentation
[Architecture](docs/architecture.md) · [Data pipeline](docs/data_pipeline.md) · [ML methodology](docs/ml_methodology.md) ·
[API](docs/api_documentation.md) · [Deployment (+costs/limits)](docs/deployment.md) · [User guide](docs/user_guide.md) ·
[Git setup](docs/git_setup.md) · [Acceptance checklist](docs/acceptance_checklist.md)

## Data sources and licences
* Historical ball-by-ball ODI data: [Cricsheet](https://cricsheet.org). Check their current licence/attribution terms and
  credit them (the site footer links to them). Data is downloaded by you; it is not redistributed in this repo.
* Live data: your configured provider; respect its terms and rate limits. Do not redistribute their data.
* No team flags/logos are included (licensing); badges use initials.

## Known limitations
* Cricket is high-variance; expect modest edge over baselines. Models ignore injuries, squads, weather and pitch.
* Men's ODIs only. Simulator supports group/league → semi-final → final; NRR is approximated.
* CricAPI adapter is unverified against the live API; live feed lacks ball-by-ball in this build.
* Single-instance in-memory rate limiter/cache; free hosting tiers sleep and have small memory.
* In-play models must be trained locally (ball-by-ball states are not stored in the database).

## Tests
`python -m pytest -q` - ML pipeline (leakage, chronological split, promotion, calibration bundle round-trip, in-play,
players, simulator), provider parsing, limiter/cache/host checks, and API integration tests (need fastapi/sqlalchemy installed).

## Project layout
`app/` (ml, sim, services, pipeline, providers, api, web) · `migrations/` · `scripts/` · `data/tournaments/` · `tests/` · `docs/` · `render.yaml` · `.github/workflows/`
