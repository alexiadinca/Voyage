"""Export deduplicated, labeled real training examples from Supabase to ``ml/data/``.

Uses the exact same column layout as ``synthetic_destination_examples_v1.csv`` so training
pipelines can concatenate both CSVs directly while preserving provenance (``data_origin``).

User IDs are deterministically pseudonymized (UUIDv5) so ``GroupKFold(user_id)`` grouping is
preserved without committing raw ``auth.users`` UUIDs to version control.

Run from the repository root:

    python ml/data/export_real_examples.py
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_DNS, uuid5

from sqlalchemy import text

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import get_engine  # noqa: E402
from app.repositories.ml_example_repository import EXAMPLE_COLUMNS  # noqa: E402

DEFAULT_OUTPUT_PATH = REPO_ROOT / "ml" / "data" / "real_destination_examples_v1.csv"

OUTPUT_COLUMNS: tuple[str, ...] = (
    "data_origin",
    "persona_slug",
    "persona_label",
    *EXAMPLE_COLUMNS,
)

# Newest row per (user_id, destination_id) wins; exclude NULL labels ONLY after that selection
# (matches migration 20261202233000_create_destination_ratings_and_ml_examples.sql).
_EXPORT_SQL = text(
    f"""
    with latest as (
        select distinct on (user_id, destination_id)
            {", ".join(EXAMPLE_COLUMNS)}
        from public.ml_destination_examples
        order by user_id, destination_id, created_at desc, id desc
    )
    select {", ".join(EXAMPLE_COLUMNS)}
    from latest
    where label is not null
    order by user_id, destination_slug
    """
)


def _pseudonymize_user_id(raw_user_id: str) -> str:
    return str(uuid5(NAMESPACE_DNS, f"voyage.real.user.export.v1.{raw_user_id}"))


def _format_cell(value: Any) -> Any:
    if value is None:
        return ""
    return value


def export_real_examples(
    output_path: Path = DEFAULT_OUTPUT_PATH,
    *,
    keep_raw_user_id: bool = False,
) -> tuple[int, int, int]:
    """Fetch deduplicated labeled rows from Supabase and write them to CSV."""
    engine = get_engine()
    try:
        with engine.connect() as conn:
            raw_rows = conn.execute(_EXPORT_SQL).mappings().all()
    finally:
        engine.dispose()

    user_index: dict[str, int] = {}
    out_rows: list[dict[str, Any]] = []
    dests: set[str] = set()

    for row in raw_rows:
        raw_uid = str(row["user_id"])
        if raw_uid not in user_index:
            user_index[raw_uid] = len(user_index) + 1
        uid_num = user_index[raw_uid]
        exported_uid = raw_uid if keep_raw_user_id else _pseudonymize_user_id(raw_uid)

        record: dict[str, Any] = {
            "data_origin": "real_supabase",
            "persona_slug": f"real_user_{uid_num:02d}",
            "persona_label": f"Real User {uid_num:02d}",
        }
        for col in EXAMPLE_COLUMNS:
            if col == "user_id":
                record[col] = exported_uid
            elif col == "destination_id":
                record[col] = str(row[col])
            else:
                record[col] = _format_cell(row[col])

        dests.add(str(row["destination_slug"]))
        out_rows.append(record)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        writer.writerows(out_rows)

    return len(out_rows), len(user_index), len(dests)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Export deduplicated labeled ML destination examples from Supabase."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help=f"Output CSV path (default: {DEFAULT_OUTPUT_PATH}).",
    )
    parser.add_argument(
        "--keep-raw-user-id",
        action="store_true",
        help="Write raw Supabase user_id UUIDs instead of pseudonymized UUIDv5 values.",
    )
    args = parser.parse_args(argv)

    n_rows, n_users, n_dests = export_real_examples(
        args.output, keep_raw_user_id=args.keep_raw_user_id
    )
    print(f"Exported {n_rows} real labeled examples -> {args.output}")
    print(f"  Users: {n_users} | Destinations: {n_dests}/35")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
