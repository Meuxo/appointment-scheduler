"""Run the real app against a throwaway database: python serve.py PORT DB_PATH"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import database  # noqa: E402

database.DB_PATH = Path(sys.argv[2])  # must be set before main creates the tables

import uvicorn  # noqa: E402

from main import app  # noqa: E402

uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
