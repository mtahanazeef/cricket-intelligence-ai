"""Logical backup of the PostgreSQL database with pg_dump (needs the PostgreSQL client tools installed).
Neon also offers point-in-time restore on its side; this gives you an independent copy.
Usage: python scripts/backup_db.py   -> backups/cricket-YYYYmmdd-HHMMSS.dump"""
import os, subprocess, sys, time
from pathlib import Path

url = os.environ.get("DATABASE_URL", "")
if not url.startswith(("postgres://", "postgresql")):
    sys.exit("Set DATABASE_URL to your PostgreSQL connection string first.")
url = url.replace("postgresql+psycopg2://", "postgresql://")
Path("backups").mkdir(exist_ok=True)
out = f"backups/cricket-{time.strftime('%Y%m%d-%H%M%S')}.dump"
subprocess.run(["pg_dump", "--format=custom", "--no-owner", "--file", out, url], check=True)
print("Backup written:", out, "| restore with: pg_restore --clean --no-owner -d <URL>", out)
