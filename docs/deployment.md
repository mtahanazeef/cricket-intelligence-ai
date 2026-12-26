# Deployment guide (Render + Neon + GitHub)

> Not production-proven. This guide and `render.yaml` were written without access to Render/Neon from the authoring
> environment. Treat the first deploy as a test, verify each step below, and check provider docs for current limits and prices.

## 0. Prerequisites
Accounts: GitHub, Neon, Render (+ a cricket data provider key, optional). A domain name (optional).

## 1. GitHub
Follow `docs/git_setup.md`. Never commit `.env`; `.gitignore` already excludes it, plus `data/raw`, `data/processed`, `models/`.

## 2. Neon (PostgreSQL)
1. Create a project and database; copy the connection string (needs `sslmode=require`).
2. Put it in your local `.env` as `DATABASE_URL`.
3. Create the schema with migrations: `alembic upgrade head`. (Never edit production tables by hand; add a new Alembic revision.)
4. Load data and models from your PC (see `docs/data_pipeline.md`): `load-csv`, `train_local.py`, `push-models`.
   Confirm: `python -m app.jobs train` is optional; the site needs at least an active `prematch` model to serve predictions.

## 3. Render web service
1. Render dashboard -> New -> Blueprint -> select the repo (uses `render.yaml`), or create a Web Service manually with:
   build `pip install -r requirements.txt`, start `bash scripts/start.sh`, health check path `/health`.
2. Set environment variables (dashboard, never in git):

| Variable | Value |
|---|---|
| `ENVIRONMENT` | `production` |
| `DATABASE_URL` | Neon string |
| `ADMIN_SECRET` | 24+ random chars (`python -c "import secrets;print(secrets.token_urlsafe(48))"`) |
| `CRICKET_API_KEY` | provider key (optional) |
| `ALLOWED_HOSTS` | `yourdomain.com,www.yourdomain.com,your-service.onrender.com` (wildcards like `*.onrender.com` work) |
| `CORS_ORIGINS` | empty (same-origin site) unless another site calls the API |
| `PYTHON_VERSION` | e.g. `3.12.7` |

3. Deploy. `scripts/start.sh` runs `alembic upgrade head` then gunicorn/uvicorn. Open `/health`, `/health/ready`, `/docs`.

## 4. Custom domain + HTTPS
Render -> service -> Settings -> Custom Domains -> add domain, create the DNS record Render shows (CNAME for subdomains,
A/ALIAS for apex as instructed). TLS certificates are issued by Render automatically. Then add the domain to `ALLOWED_HOSTS`.
The app sends HSTS in production.

## 5. Scheduled jobs
* **Free option:** GitHub Actions (`.github/workflows/sync.yml`). Add repository secrets `DATABASE_URL`, `CRICKET_API_KEY`,
  `ADMIN_SECRET`. Live job every 15 min, history pipeline daily. Cron may be delayed; minutes are metered on private repos.
* **Paid option:** uncomment the `worker` block in `render.yaml` (`python -m app.worker`).
* Training memory: if retraining runs out of memory on the host, run `train_local.py` + `push-models` from your PC instead.

## 6. Verification checklist (do this on the real deployment)
- [ ] `/health` 200 and `/health/ready` 200
- [ ] Home page loads over HTTPS on desktop and mobile
- [ ] Teams table shows real data; a prediction works and appears in Prediction History
- [ ] `/api/admin/status` returns 401 without the token and 200 with it
- [ ] `sync-live` run logged in Admin -> logs; `/live` shows source + timestamp (or a clear "unavailable" notice)
- [ ] Rate limit returns 429 when hammered; no secrets in logs (`ADMIN_SECRET`, `DATABASE_URL`, API key)
- [ ] Redeploy keeps models (they are in Postgres)

## 7. Backups and recovery
Neon offers branch/point-in-time restore (window depends on plan - check Neon). Independent copy:
`python scripts/backup_db.py` (needs `pg_dump`), restore with `pg_restore --clean --no-owner -d <URL> <file>`.
Model artifacts are in the DB, so a DB restore restores models. Take a backup before running new migrations.

## 8. Costs, limits, free-tier restrictions (verify current terms; these change)
| Item | Typical situation |
|---|---|
| Render free web service | Sleeps after inactivity (cold start of tens of seconds), small RAM (~512 MB), ephemeral disk, limited free hours. |
| Render background worker / cron | Not on the free plan; paid. Use GitHub Actions instead. |
| Memory | pandas + scikit-learn + XGBoost + SHAP can approach 512 MB. If the service restarts with out-of-memory errors, move to a larger paid instance or remove SHAP from runtime (explanations then fall back for linear models only). |
| Neon free | Small storage allowance (~0.5 GB), compute auto-suspends when idle (first query after idle is slower), limited history/restore window. The schema stores no ball-by-ball rows to stay within this. |
| Cricket data provider | Free plans have a small daily request cap and may not include ball-by-ball data. The job honours the reported limit. Paid plans are required for heavy/ball-by-ball use. |
| GitHub Actions | Free for public repos; private repos have a monthly minutes quota. |
| Domain | Yearly registrar fee. TLS via Render is free. |
Do not describe the site as production-ready until section 6 has been completed on the actual deployment.

## 9. Troubleshooting
* `invalid_host` 400 -> add the hostname to `ALLOWED_HOSTS`.
* 503 "No active prediction model" -> push/train a model and make sure its status is `active` (Admin -> Model versions).
* Admin 503 -> `ADMIN_SECRET` missing/too short. Admin 401 -> wrong token. 429 -> too many failed attempts.
* Live page says unavailable -> check Admin -> logs for `sync-live` errors; verify the provider key/plan and the adapter against current provider docs.
