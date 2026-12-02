"""Refresh catalog values and labels of existing ML destination examples (VOY-135, VOY-134).

Run from the backend folder. Without --apply nothing is written:

    python -m app.ml.rebuild_destination_examples
    python -m app.ml.rebuild_destination_examples --apply
"""

import argparse
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_engine, get_session_factory, normalize_database_url
from app.repositories.ml_example_repository import (
    CATALOG_COLUMNS,
    LABEL_COLUMNS,
    MlExampleWriteError,
    catalog_values,
    label_values,
    load_catalog,
)

# Everything else, including the profile snapshot and the raw response, is never written.
REBUILT_COLUMNS: tuple[str, ...] = (*CATALOG_COLUMNS, *LABEL_COLUMNS)

_SELECT_SQL = text(
    "select id, destination_id, answer, stars, season, top_rank, "
    f"{', '.join(REBUILT_COLUMNS)} from ml_destination_examples order by id"
)

_UPDATE_SQL = text(
    f"update ml_destination_examples set "
    f"{', '.join(f'{column} = :{column}' for column in REBUILT_COLUMNS)} where id = :id"
)


@dataclass
class RebuildResult:
    total: int = 0
    changed: int = 0
    changed_columns: Counter[str] = field(default_factory=Counter)


def _differs(stored: Any, rebuilt: Any) -> bool:
    if stored is None or rebuilt is None:
        return stored is not rebuilt
    if isinstance(rebuilt, str):
        return stored != rebuilt
    # The most precise numeric columns keep four decimals.
    return round(float(stored), 4) != round(float(rebuilt), 4)


def rebuild_examples(session: Session, *, apply: bool) -> RebuildResult:
    """Recompute derived columns in one transaction, updating only the rows that changed."""
    result = RebuildResult()
    try:
        rows = session.execute(_SELECT_SQL).mappings().all()
        destination_ids = {str(row["destination_id"]) for row in rows}
        catalog = load_catalog(session, sorted(destination_ids)) if destination_ids else {}

        updates: list[dict[str, Any]] = []
        for row in rows:
            destination_id = str(row["destination_id"])
            if destination_id not in catalog:
                raise MlExampleWriteError(f"Destination {destination_id} has no catalog values.")
            features, climate_by_month = catalog[destination_id]
            rebuilt = {
                **catalog_values(features, climate_by_month, row["season"]),
                **label_values(row["answer"], row["stars"], row["top_rank"]),
            }
            changed = [
                column for column in REBUILT_COLUMNS if _differs(row[column], rebuilt[column])
            ]
            if changed:
                result.changed_columns.update(changed)
                updates.append({"id": row["id"], **rebuilt})

        result.total = len(rows)
        result.changed = len(updates)
        if apply and updates:
            session.execute(_UPDATE_SQL, updates)
        if apply:
            session.commit()
        else:
            session.rollback()
    except Exception:
        session.rollback()
        raise
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rebuild derived ML destination example values.")
    parser.add_argument("--apply", action="store_true", help="Write the changes.")
    args = parser.parse_args(argv)

    engine = get_engine()
    url = make_url(normalize_database_url(settings.database_url))
    print(f"Database: {url.host}/{url.database}")
    try:
        with get_session_factory()() as session:
            result = rebuild_examples(session, apply=args.apply)
    finally:
        engine.dispose()

    print(f"{result.changed} of {result.total} example(s) {'updated' if args.apply else 'differ'}.")
    for column, count in sorted(result.changed_columns.items()):
        print(f"  {column}: {count}")
    if not args.apply and result.changed:
        print("Nothing was written. Run again with --apply to update them.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
