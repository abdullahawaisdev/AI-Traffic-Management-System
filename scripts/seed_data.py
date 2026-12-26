"""Re-run the idempotent demonstration data seeder."""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.core import paths  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.services.migrations import ensure_schema  # noqa: E402
from app.services.seed import seed_database  # noqa: E402


def main() -> int:
    paths.ensure_runtime_directories()
    ensure_schema()
    with SessionLocal() as db:
        summary = seed_database(db)
    print("Seed routine completed. Existing rows were not modified or deleted.")
    for key, value in summary.items():
        print(f"  {key}: {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
