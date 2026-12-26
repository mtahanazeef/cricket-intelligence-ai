"""CLI jobs:  python -m app.jobs <sync-live|sync-history|train|pipeline|load-csv|push-models> [arg]"""
from __future__ import annotations

import logging
import sys
from datetime import datetime, timezone

from app.core.config import get_settings
from app.db.models import SyncLog
from app.db.session import session_scope

log = logging.getLogger("jobs")


def run_job(name: str, fn):
    with session_scope() as db:
        entry = SyncLog(job=name, status="running", detail={})
        db.add(entry)
        db.flush()
        lid = entry.id
    try:
        with session_scope() as db:
            detail = fn(db) or {}
        status = "skipped" if "skipped" in detail else "success"
        err = None
    except Exception as e:  # sanitised: type + truncated message only
        detail, status, err = {}, "failed", f"{type(e).__name__}: {str(e)[:400]}"
        log.error("job %s failed: %s", name, err)
    with session_scope() as db:
        e2 = db.get(SyncLog, lid)
        e2.status, e2.detail, e2.error, e2.finished_at = status, detail, err, datetime.now(timezone.utc)
    return status, detail, err


def job_sync_live(db):
    from app.providers.factory import get_provider
    from app.services.live import sync_live
    s = get_settings()
    return sync_live(db, get_provider(s), s.provider_daily_reserve)


def job_sync_history(db):
    from app.pipeline.ingest import sync_history
    s = get_settings()
    return sync_history(db, s.history_zip_url, s.retrain_min_new_matches)


def job_train(db):
    from app.pipeline.training import train_from_db
    return train_from_db(db)


def main(argv):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "sync-live":
        r = run_job("sync-live", job_sync_live)
    elif cmd == "sync-history":
        r = run_job("sync-history", job_sync_history)
    elif cmd == "train":
        r = run_job("train", job_train)
    elif cmd == "pipeline":  # sync history, then train only if enough new data
        r = run_job("sync-history", job_sync_history)
        if r[0] == "success" and r[1].get("retrain", {}).get("recommended"):
            r = run_job("train", job_train)
    elif cmd == "load-csv":
        from app.pipeline.ingest import load_processed_csv
        r = run_job("load-csv", lambda db: load_processed_csv(db, argv[2] if len(argv) > 2 else "data/processed"))
    elif cmd == "push-models":
        from app.pipeline.training import push_models
        from pathlib import Path
        arg = argv[2] if len(argv) > 2 else "latest"
        if arg == "latest":  # newest folder under models/
            dirs = sorted(p for p in Path("models").glob("*") if (p / "report.json").exists())
            if not dirs:
                print("No trained models found in models/. Run: python scripts/train_local.py first."); return 2
            arg = str(dirs[-1])
        if not (Path(arg) / "report.json").exists():
            print(f"'{arg}' is not a trained-model folder (no report.json). Use 'latest' or a real folder from the models directory."); return 2
        print("Pushing models from", arg)
        r = run_job("push-models", lambda db: push_models(db, arg))
    else:
        print(__doc__); return 2
    print(r[0], r[1] or r[2])
    return 0 if r[0] in ("success", "skipped") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
