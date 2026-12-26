"""Model registry: versions live in PostgreSQL (Render's disk is ephemeral). Only the ACTIVE
prematch/in-play bundles are kept in memory; player models use a tiny LRU."""
from __future__ import annotations

import threading
from collections import OrderedDict
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.models import ModelVersion
from app.ml.common import dump_bytes, load_bytes

_lock = threading.Lock()
_core: dict[str, tuple[int, dict]] = {}
_players: OrderedDict[str, tuple[int, dict]] = OrderedDict()
CORE = {"prematch", "inplay_1", "inplay_2"}


def active_row(db: Session, kind: str) -> ModelVersion | None:
    return db.execute(select(ModelVersion).where(ModelVersion.kind == kind, ModelVersion.status == "active")
                      .order_by(ModelVersion.id.desc()).limit(1).execution_options(populate_existing=True)).scalar()


def get_active(db: Session, kind: str):
    """Return (ModelVersion-meta, bundle) or (None, None). Loads the artifact only when the active id changes."""
    vid = db.execute(select(ModelVersion.id).where(ModelVersion.kind == kind, ModelVersion.status == "active")
                     .order_by(ModelVersion.id.desc()).limit(1)).scalar()
    if vid is None:
        return None, None
    store = _core if kind in CORE else _players
    with _lock:
        hit = store.get(kind)
        if hit and hit[0] == vid:
            if store is _players:
                store.move_to_end(kind)
            return vid, hit[1]
    row = db.get(ModelVersion, vid)
    if row is None or not row.artifact:
        return None, None
    bundle = load_bytes(row.artifact)
    with _lock:
        store[kind] = (vid, bundle)
        if store is _players:
            while len(store) > 2:
                store.popitem(last=False)
    return vid, bundle


def forget_cache():
    with _lock:
        _core.clear(); _players.clear()


def save_model(db: Session, kind: str, bundle: dict | None, report: dict, algorithm: str,
               eligible: bool) -> ModelVersion:
    """Persist a trained version. Eligible -> becomes active (previous active is archived, never deleted);
    not eligible -> stored as 'rejected' with its report so admins can inspect/compare it."""
    version = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    blob = dump_bytes(bundle) if bundle is not None else None
    if bundle is not None:  # artifact only needs the model, not the training report twice
        pass
    row = ModelVersion(kind=kind, version=version, algorithm=algorithm, report=report, artifact=blob,
                       size_bytes=len(blob or b""), status="rejected")
    db.add(row)
    db.flush()
    if eligible and blob:
        db.execute(update(ModelVersion).where(ModelVersion.kind == kind, ModelVersion.status == "active")
                   .values(status="archived"))
        row.status, row.activated_at = "active", datetime.now(timezone.utc)
    db.flush()
    forget_cache()
    return row


def activate(db: Session, version_id: int, force: bool = False) -> ModelVersion:
    row = db.get(ModelVersion, version_id)
    if row is None or not row.artifact:
        raise ValueError("model version not found or has no artifact")
    if row.status == "rejected" and not force:
        raise ValueError("version was rejected by promotion criteria; pass force=true to override")
    db.execute(update(ModelVersion).where(ModelVersion.kind == row.kind, ModelVersion.status == "active")
               .values(status="archived"))
    row.status, row.activated_at = "active", datetime.now(timezone.utc)
    db.flush()
    forget_cache()
    return row
