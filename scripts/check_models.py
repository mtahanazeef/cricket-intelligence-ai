"""Show which models are stored in the database you are pointing at, and why any were rejected.
Usage: python scripts/check_models.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import func, select
from app.core.config import get_settings
from app.db.models import Match, ModelVersion
from app.db.session import session_scope

s = get_settings()
print("Database:", s.db_url.split("@")[-1] if "@" in s.db_url else s.db_url)
with session_scope() as db:
    print("Matches in DB:", db.execute(select(func.count()).select_from(Match)).scalar())
    rows = db.execute(select(ModelVersion).order_by(ModelVersion.id)).scalars().all()
    if not rows:
        print("NO MODELS STORED. Run: python scripts/train_local.py  then  python -m app.jobs push-models latest")
    for r in rows:
        print(f"#{r.id} {r.kind:<16} {r.version} {r.algorithm:<22} status={r.status:<9} artifact={'yes' if r.artifact else 'no'}")
        if r.kind == "prematch":
            p = (r.report or {}).get("promotion", {})
            print("     promotion:", p.get("eligible"), "|", "; ".join(p.get("reasons", [])))
            sel = (r.report or {}).get("selected")
            c = ((r.report or {}).get("candidates") or {}).get(sel, {}).get("test_calibrated")
            if c: print("     test (calibrated):", {k: round(v, 4) if isinstance(v, float) else v for k, v in c.items()})
