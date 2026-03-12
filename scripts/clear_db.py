#!/usr/bin/env python3
"""Clear all jobs and leads from the database."""

import sys
from pathlib import Path

_project_root = Path(__file__).resolve().parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from src.db import clear_db

if __name__ == "__main__":
    clear_db()
    print("Database cleared (all jobs and leads removed).")
