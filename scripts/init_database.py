"""Create or upgrade the SQLite schema and seed demonstration data."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from sqlalchemy import func, select  # noqa: E402

from app.core import paths  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.models import User  # noqa: E402
from app.services.logging_service import configure_logging, log_info  # noqa: E402
from app.services.migrations import ensure_schema  # noqa: E402
from app.services.seed import seed_database  # noqa: E402
from app.utils.settings_store import ensure_default_settings  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Initialise the AITMS database")
    parser.add_argument("--no-seed", action="store_true", help="Create the schema without demo data")
    parser.add_argument(
        "--force-seed",
        action="store_true",
        help="Run the idempotent seeding routine even if users already exist",
    )
    args = parser.parse_args()

    paths.ensure_runtime_directories()
    action = ensure_schema()
    configure_logging(settings.log_level)
    print(f"Schema: {action}")
    print(f"Database: {paths.project_relative(paths.DATABASE_PATH)}")

    with SessionLocal() as db:
        ensure_default_settings(db)
        user_count = db.execute(select(func.count(User.id))).scalar_one() or 0
        if args.no_seed:
            print("Demo seeding skipped (--no-seed).")
        elif user_count == 0 or args.force_seed:
            summary = seed_database(db)
            log_info("Database initialisation completed", **summary)
            print("Seeded:")
            for key, value in summary.items():
                print(f"  {key}: {value}")
        else:
            print(f"Existing data preserved ({user_count} user accounts found).")
            print("Use --force-seed only if you deliberately want to add missing demo rows.")
    print("Database initialisation complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
