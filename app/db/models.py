from datetime import date, datetime, timezone

from sqlalchemy import (JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, LargeBinary, String,
                        Text, UniqueConstraint)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Match(Base):
    __tablename__ = "matches"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    team1: Mapped[str] = mapped_column(String(80), index=True)
    team2: Mapped[str] = mapped_column(String(80), index=True)
    winner: Mapped[str | None] = mapped_column(String(80), nullable=True)
    result: Mapped[str] = mapped_column(String(16))
    toss_winner: Mapped[str | None] = mapped_column(String(80), nullable=True)
    toss_decision: Mapped[str | None] = mapped_column(String(8), nullable=True)
    bat_first: Mapped[str | None] = mapped_column(String(80), nullable=True)
    venue: Mapped[str | None] = mapped_column(String(200), nullable=True)
    event: Mapped[str | None] = mapped_column(String(200), nullable=True)
    overs: Mapped[int | None] = mapped_column(Integer, nullable=True)
    inn1_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    inn2_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reduced_overs: Mapped[bool] = mapped_column(Boolean, default=False)


class PlayerStat(Base):
    __tablename__ = "player_stats"
    __table_args__ = (UniqueConstraint("source_id", "player", "kind", "innings", name="uq_player_stat"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[str] = mapped_column(String(64), index=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    player: Mapped[str] = mapped_column(String(120), index=True)
    team: Mapped[str] = mapped_column(String(80))
    opponent: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(4))  # 'bat' | 'bowl'
    innings: Mapped[int] = mapped_column(Integer)
    runs: Mapped[int] = mapped_column(Integer, default=0)
    balls: Mapped[int] = mapped_column(Integer, default=0)
    outs: Mapped[int] = mapped_column(Integer, default=0)
    wickets: Mapped[int] = mapped_column(Integer, default=0)
    runs_conceded: Mapped[int] = mapped_column(Integer, default=0)


class ModelVersion(Base):
    __tablename__ = "model_versions"
    __table_args__ = (UniqueConstraint("kind", "version", name="uq_model_kind_version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(32), index=True)  # prematch|inplay_1|inplay_2|player_<target>
    version: Mapped[str] = mapped_column(String(40))
    algorithm: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(16), index=True)  # candidate|active|archived|rejected
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    report: Mapped[dict] = mapped_column(JSON, default=dict)
    artifact: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)


class Prediction(Base):
    """Append-only. A DB trigger (PostgreSQL) blocks UPDATE/DELETE. Outcomes live in PredictionOutcome."""
    __tablename__ = "predictions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    kind: Mapped[str] = mapped_column(String(16), default="prematch")
    model_version_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id"), index=True)
    team_a: Mapped[str] = mapped_column(String(80), index=True)
    team_b: Mapped[str] = mapped_column(String(80), index=True)
    match_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    venue: Mapped[str | None] = mapped_column(String(200), nullable=True)
    inputs: Mapped[dict] = mapped_column(JSON, default=dict)
    features: Mapped[dict] = mapped_column(JSON, default=dict)
    prob_a: Mapped[float] = mapped_column(Float)
    explanation: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class PredictionOutcome(Base):
    __tablename__ = "prediction_outcomes"
    prediction_id: Mapped[str] = mapped_column(ForeignKey("predictions.id"), primary_key=True)
    winner: Mapped[str] = mapped_column(String(80))
    source_id: Mapped[str] = mapped_column(String(64))
    resolved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    correct: Mapped[bool] = mapped_column(Boolean)
    brier: Mapped[float] = mapped_column(Float)
    log_loss: Mapped[float] = mapped_column(Float)


class SyncLog(Base):
    __tablename__ = "sync_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    job: Mapped[str] = mapped_column(String(40), index=True)
    status: Mapped[str] = mapped_column(String(16), index=True)  # running|success|failed|skipped
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class LiveMatch(Base):
    __tablename__ = "live_matches"
    id: Mapped[int] = mapped_column(primary_key=True)
    provider_id: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    provider: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(300))
    match_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    status: Mapped[str | None] = mapped_column(Text, nullable=True)
    venue: Mapped[str | None] = mapped_column(String(300), nullable=True)
    team1: Mapped[str | None] = mapped_column(String(80), nullable=True)
    team2: Mapped[str | None] = mapped_column(String(80), nullable=True)
    score: Mapped[list] = mapped_column(JSON, default=list)
    started: Mapped[bool] = mapped_column(Boolean, default=False)
    ended: Mapped[bool] = mapped_column(Boolean, default=False)
    match_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    prediction: Mapped[dict | None] = mapped_column(JSON, nullable=True)
