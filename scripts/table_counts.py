"""Count the rows in every table of the WSK database. Read-only: it opens a read-only transaction and only counts.

It prints table names and numbers, nothing else, so the output is safe to paste into a chat.
Run: bash scripts/table_counts.sh
"""
import sys

from sqlalchemy import text

from core.db import get_session


def main() -> int:
    with get_session() as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        names = [r[0] for r in db.execute(text(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_type = 'BASE TABLE' ORDER BY table_name"))]
        width = max((len(n) for n in names), default=5)
        print(f"{'table'.ljust(width)}  rows")
        for n in names:
            count = db.execute(text(f'SELECT count(*) FROM "{n}"')).scalar_one()
            print(f"{n.ljust(width)}  {count}")
        db.rollback()
    return 0


if __name__ == "__main__":
    sys.exit(main())
