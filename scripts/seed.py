"""Load the synthetic seed household: `make seed` (or `python scripts/seed.py`).

Only ever run by hand. The database comes from DATABASE_URL. The whole seed is one
transaction: on any failure nothing is saved and the exit code is non-zero. Running it
again inserts nothing (see `seed_writer`).
"""

import sys

from seed_generator import generate_seed_data
from seed_writer import SEED_TABLES, write_seed
from sqlalchemy import Engine, inspect
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from budgeter.core.config import get_settings
from budgeter.core.database import build_engine


def run(engine: Engine) -> int:
    """Seed the database behind `engine`; return the process exit code."""
    try:
        with engine.connect() as conn:
            existing = set(inspect(conn).get_table_names())
    except OperationalError as exc:
        # The URL is never printed, so the password cannot leak into the output.
        print(f"Cannot reach the database ({type(exc).__name__}). Is it running?", file=sys.stderr)
        return 1

    missing = [table for table in SEED_TABLES if table not in existing]
    if missing:
        print(
            f"The database is not migrated (missing tables: {', '.join(missing)}). "
            "Run `make migrate` first.",
            file=sys.stderr,
        )
        return 1

    data = generate_seed_data()
    try:
        with Session(engine) as session, session.begin():
            counts = write_seed(session, data)
    except SQLAlchemyError as exc:
        print(f"Seeding failed, nothing was saved ({type(exc).__name__}).", file=sys.stderr)
        return 1

    for table, count in counts.items():
        print(f"{table}: {count.created} created, {count.existing} already existed")
    return 0


def main() -> int:
    engine = build_engine(get_settings().database_url)
    try:
        return run(engine)
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
