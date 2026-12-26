from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime


class ProviderError(Exception):
    """Sanitised provider failure (never contains URLs or credentials)."""


class ProviderRateLimited(ProviderError):
    pass


@dataclass
class ScoreLine:
    inning: str   # provider text, e.g. "India Inning 1"
    team: str
    runs: int
    wickets: int
    overs: float


@dataclass
class LiveMatchData:
    provider_id: str
    name: str
    match_type: str | None
    status: str | None
    venue: str | None
    teams: list[str]
    score: list[ScoreLine] = field(default_factory=list)
    started: bool = False
    ended: bool = False
    date_time_gmt: datetime | None = None


class CricketProvider(ABC):
    name: str = "base"

    @abstractmethod
    def fetch_live_matches(self) -> tuple[list[LiveMatchData], dict]:
        """Return (matches, meta). meta may contain rate-limit info: hits_today, hits_limit, rejected."""
