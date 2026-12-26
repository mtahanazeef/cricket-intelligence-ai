"""Train all models from data/processed/*.csv and save to models/<timestamp>/ (phase 1, file based)."""
import json, sys, time
from pathlib import Path
import joblib, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.ml.features import build_prematch_table
from app.ml.train import train_prematch
from app.ml.inplay import build_state_table, train_inplay
from app.ml.players import TARGETS, train_player_target


def run(data="data/processed", out_root="models") -> dict:
    d = Path(data)
    matches = pd.read_csv(d / "matches.csv")
    table, _ = build_prematch_table(matches)
    out = Path(out_root) / time.strftime("%Y%m%d-%H%M%S"); out.mkdir(parents=True, exist_ok=True)
    summary = {}
    pre = train_prematch(table)
    joblib.dump(pre["bundle"], out / "prematch.joblib", compress=3)
    summary["prematch"] = pre["report"]
    states = pd.read_csv(d / "states.csv")
    st = build_state_table(states, table)
    for inn in (1, 2):
        r = train_inplay(st, inn)
        joblib.dump(r["bundle"], out / f"inplay_{inn}.joblib", compress=3)
        summary[f"inplay_{inn}"] = r["report"]
    bat, bowl = pd.read_csv(d / "batting.csv"), pd.read_csv(d / "bowling.csv")
    for tgt, (kind, _, _) in TARGETS.items():
        r = train_player_target(bat if kind == "batting" else bowl, tgt)
        if r["bundle"]:
            joblib.dump(r["bundle"], out / f"player_{tgt}.joblib", compress=3)
        summary[f"player_{tgt}"] = r["report"]
    (out / "report.json").write_text(json.dumps(summary, indent=2, default=str))
    print("Saved to", out); return summary


if __name__ == "__main__":
    s = run()
    p = s["prematch"]
    print("Selected:", p["selected"], "| test (calibrated):", p["candidates"][p["selected"]]["test_calibrated"])
    print("Baselines:", p["baselines"]); print("Promotion:", p["promotion"])
