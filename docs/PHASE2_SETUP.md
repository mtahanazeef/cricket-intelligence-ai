# Phase 2 setup (backend) - run on your PC

1. `python -m venv .venv` then activate; `pip install -r requirements-dev.txt`
2. Copy `.env.example` to `.env`. For a first local try you can keep `DATABASE_URL=sqlite:///./local.db`
   (production must be PostgreSQL/Neon). Set `ADMIN_SECRET` to a random string of 24+ characters.
3. Create tables with migrations (do NOT hand-edit the DB): `alembic upgrade head`
4. Load history (best done locally, once):
   `python scripts/download_cricsheet.py && python scripts/build_dataset.py && python -m app.jobs load-csv`
5. Train and store models in the database. Either
   * `python -m app.jobs train` (pre-match + player models from the DB), and for the in-play models
     `python scripts/train_local.py` then `python -m app.jobs push-models models/<timestamp>`; or
   * just run `train_local.py` and push everything with `push-models`.
   To train for the production site, set `DATABASE_URL` to your Neon URL when running these commands.
6. Run: `uvicorn app.main:app --reload` -> http://127.0.0.1:8000/docs
7. Tests: `python -m pytest -q` (API tests run once fastapi/sqlalchemy are installed).

## Live data
Set `CRICKET_API_KEY` (never put it in frontend code). Then `python -m app.jobs sync-live`.
The CricAPI adapter is **unverified** against the live API - check the result of the first run and compare
with the provider's current docs. Without a key the site shows "no live data / cached data" states.

## Admin API (Bearer token = ADMIN_SECRET)
`GET /api/admin/status|config|models|logs`, `POST /api/admin/jobs/{sync-live|sync-history|train|pipeline}`,
`POST /api/admin/models/{id}/activate`, `GET /api/admin/models/compare?a=&b=`, `POST /api/admin/maintenance`.
The Phase 3 admin page will be a UI over these.
