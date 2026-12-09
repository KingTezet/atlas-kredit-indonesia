"""Entry Vercel (Python runtime): ekspor WSGI dari app.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import server as app  # noqa: E402,F401
