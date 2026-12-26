"""Background worker loop (Render background worker, or any always-on process).
Free alternative: run `python -m app.jobs sync-live|pipeline` from GitHub Actions cron (see Phase 4)."""
import logging
import time

from app.core.config import get_settings
from app.jobs import job_sync_history, job_sync_live, job_train, run_job

DAY = 86400
log = logging.getLogger("worker")


def main():
    logging.basicConfig(level=logging.INFO)
    s = get_settings()
    last_live = last_hist = 0.0
    while True:
        now = time.monotonic()
        if now - last_live >= s.live_sync_seconds:
            run_job("sync-live", job_sync_live); last_live = now
        if now - last_hist >= DAY or last_hist == 0.0:
            status, detail, _ = run_job("sync-history", job_sync_history); last_hist = now
            if status == "success" and detail.get("retrain", {}).get("recommended"):
                run_job("train", job_train)  # blocking is fine: this is the worker, not the web server
        time.sleep(15)


if __name__ == "__main__":
    main()
