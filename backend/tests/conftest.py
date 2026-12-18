import os
import sys
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))
os.environ["DATABASE_URL"] = "sqlite:///:memory:"

# Several legacy tests prepend backend/backend, so load the active app package first.
import app  # noqa: E402,F401
