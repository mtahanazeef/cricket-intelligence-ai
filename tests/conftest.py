import os
import sys
from pathlib import Path

# Tests must never touch a real database or depend on a developer's .env.
# Environment variables take precedence over .env, so set them before the app is imported.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["ADMIN_SECRET"] = "x" * 40
os.environ["ENVIRONMENT"] = "development"
os.environ["ALLOWED_HOSTS"] = "testserver,localhost,127.0.0.1"
os.environ["CRICKET_API_KEY"] = ""
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
