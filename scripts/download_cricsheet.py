"""Download Cricsheet ODI ball-by-ball JSON (run on your PC; needs internet).

Data: https://cricsheet.org/downloads/  (check the site for current licence/attribution terms;
Cricsheet states its data is open and requires attribution - verify before publishing).
"""
import sys, urllib.request, zipfile
from pathlib import Path

URL = "https://cricsheet.org/downloads/odis_json.zip"
dest = Path("data/raw"); dest.mkdir(parents=True, exist_ok=True)
zpath = dest / "odis_json.zip"
print("Downloading", URL)
req = urllib.request.Request(URL, headers={"User-Agent": "cricket-intelligence-ai/1.0"})
with urllib.request.urlopen(req, timeout=120) as r, open(zpath, "wb") as f:
    f.write(r.read())
print("Saved", zpath, zpath.stat().st_size // 1024, "KB")
with zipfile.ZipFile(zpath) as z:
    print("Files in archive:", sum(n.endswith(".json") for n in z.namelist()))
