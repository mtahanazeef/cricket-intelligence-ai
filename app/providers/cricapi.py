"""CricAPI / cricketdata.org adapter.

UNVERIFIED AGAINST LIVE API: written from the provider's publicly documented v1 format as I
remember it (GET {base}/currentMatches?apikey=KEY&offset=0 -> {"data":[...],"status":"success",
"info":{"hitsToday":..,"hitsLimit":..}}). Before relying on it, confirm against the current
docs and your plan, and run `python -m app.jobs sync-live` once with a real key.
The API key is sent server-side only and is never logged.
"""
from __future__ import annotations

import logging
import re
import time
from datetime import datetime, timezone

from .base import CricketProvider, LiveMatchData, ProviderError, ProviderRateLimited, ScoreLine

log = logging.getLogger(__name__)
_INN = re.compile(r"\s+inning[s]?\s*\d*\s*$", re.I)


def _num(v, lo, hi):
    x = float(v)
    if not (lo <= x <= hi):
        raise ValueError("out of range")
    return x


def parse_current_matches(payload: dict) -> tuple[list[LiveMatchData], dict]:
    """Validate and normalise a currentMatches payload. Invalid rows are dropped and counted."""
    if not isinstance(payload, dict):
        raise ProviderError("unexpected response shape")
    if str(payload.get("status", "")).lower() != "success":
        raise ProviderError(f"provider reported failure: {str(payload.get('reason', 'unknown'))[:120]}")
    info = payload.get("info") or {}
    meta = {"hits_today": info.get("hitsToday"), "hits_limit": info.get("hitsLimit"), "rejected": 0}
    out: list[LiveMatchData] = []
    for row in payload.get("data") or []:
        try:
            pid, name = str(row["id"]).strip(), str(row["name"]).strip()
            if not pid or not name:
                raise ValueError("empty id/name")
            teams = [str(t).strip() for t in (row.get("teams") or [])]
            lines = []
            for s in row.get("score") or []:
                inning = str(s.get("inning", "")).strip()
                team = _INN.sub("", inning).strip()
                lines.append(ScoreLine(inning, team, int(_num(s["r"], 0, 1000)),
                                       int(_num(s["w"], 0, 10)), _num(s["o"], 0, 50)))
            dt = None
            if row.get("dateTimeGMT"):
                dt = datetime.fromisoformat(str(row["dateTimeGMT"]).replace("Z", "")).replace(tzinfo=timezone.utc)
            out.append(LiveMatchData(pid, name, (str(row["matchType"]).lower() if row.get("matchType") else None),
                                     row.get("status"), row.get("venue"), teams, lines,
                                     bool(row.get("matchStarted")), bool(row.get("matchEnded")), dt))
        except (KeyError, ValueError, TypeError) as e:
            meta["rejected"] += 1
            log.warning("dropping invalid provider row: %s", type(e).__name__)
    return out, meta


class CricApiProvider(CricketProvider):
    name = "cricapi"

    def __init__(self, api_key: str, base_url: str, timeout: float = 10.0, retries: int = 3) -> None:
        if not api_key:
            raise ProviderError("CRICKET_API_KEY is not configured")
        self.api_key, self.base_url, self.timeout, self.retries = api_key, base_url.rstrip("/"), timeout, retries

    def _get(self, path: str, **params) -> dict:
        import httpx  # local import keeps module importable without httpx for tests
        last = "unknown"
        for attempt in range(self.retries):
            try:
                r = httpx.get(f"{self.base_url}/{path}", params={"apikey": self.api_key, **params},
                              timeout=self.timeout)
                if r.status_code == 429:
                    raise ProviderRateLimited("provider rate limit reached")
                if r.status_code >= 500:
                    last = f"http {r.status_code}"
                elif r.status_code >= 400:
                    raise ProviderError(f"provider rejected request (http {r.status_code})")
                else:
                    return r.json()
            except ProviderError:
                raise
            except Exception as e:  # network/JSON errors: avoid str(e) - it can embed the URL with the key
                last = type(e).__name__
            time.sleep(2 ** attempt)
        raise ProviderError(f"provider unavailable after {self.retries} attempts ({last})")

    def fetch_live_matches(self):
        return parse_current_matches(self._get("currentMatches", offset=0))
