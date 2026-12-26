from __future__ import annotations

import json
from pathlib import Path

DIR = Path(__file__).resolve().parents[2] / "data" / "tournaments"


def validate_config(cfg: dict) -> None:
    for k in ("id", "name", "groups", "fixtures"):
        if k not in cfg:
            raise ValueError(f"tournament config missing '{k}'")
    teams = {t for g in cfg["groups"].values() for t in g}
    for f in cfg["fixtures"]:
        if f["team_a"] not in teams or f["team_b"] not in teams:
            raise ValueError(f"fixture {f.get('id')} references unknown team")
        if f.get("status") == "completed" and f.get("winner") not in (f["team_a"], f["team_b"], "tie", "no_result"):
            raise ValueError(f"fixture {f.get('id')} completed without valid winner")


def load_all(directory: Path = DIR) -> dict[str, dict]:
    out = {}
    for p in sorted(directory.glob("*.json")):
        cfg = json.loads(p.read_text(encoding="utf-8"))
        validate_config(cfg)
        out[cfg["id"]] = cfg
    return out
