from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings


@lru_cache
def get_engine():
    url = get_settings().db_url
    if url.startswith("sqlite"):
        kw = {"connect_args": {"check_same_thread": False}}
        if ":memory:" in url or url in ("sqlite://",):
            kw["poolclass"] = StaticPool
        return create_engine(url, **kw)
    # Connection pooling; pre_ping/recycle matter for Neon (idle connections get closed).
    return create_engine(url, pool_size=5, max_overflow=5, pool_pre_ping=True, pool_recycle=300, pool_timeout=10)


@lru_cache
def _factory():
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_db():
    """FastAPI dependency."""
    db: Session = _factory()()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope():
    db: Session = _factory()()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
