"""Parse the Cricsheet zip into flat CSVs in data/processed/ (matches, batting, bowling, states)."""
import json, sys, zipfile
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.ml.cricsheet import parse_match


def build(zip_path: str, out_dir: str = "data/processed", gender: str = "male") -> dict:
    M, B, W, S, skipped = [], [], [], [], 0
    with zipfile.ZipFile(zip_path) as z:
        for name in sorted(n for n in z.namelist() if n.endswith(".json")):
            try:
                parsed = parse_match(json.loads(z.read(name)), Path(name).stem, gender=gender)
            except (KeyError, ValueError, TypeError) as e:
                print("skip (invalid)", name, e); skipped += 1; continue
            if parsed is None:
                skipped += 1; continue
            M.append(parsed["match"]); B += parsed["batting"]; W += parsed["bowling"]; S += parsed["states"]
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    m = pd.DataFrame(M).drop_duplicates("source_id")
    for df, n in ((m, "matches"), (pd.DataFrame(B), "batting"), (pd.DataFrame(W), "bowling"), (pd.DataFrame(S), "states")):
        df.to_csv(out / f"{n}.csv", index=False)
    return {"matches": len(m), "batting_rows": len(B), "bowling_rows": len(W), "state_rows": len(S), "skipped": skipped}


if __name__ == "__main__":
    print(build(sys.argv[1] if len(sys.argv) > 1 else "data/raw/odis_json.zip"))
