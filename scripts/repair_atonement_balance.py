#!/usr/bin/env python3
"""Install the atonement-balance text edits in an existing database.

The owner's rule (30 Nov 2026): wherever the non-penal reading of atonement
(Milgrom, Rillera, Moffitt) is stated, the penal-substitution reading (Stott,
Owen) stands beside it, and forgiveness said to be God's own prerogative is tied
to the cross (Rom 3:25-26; Heb 9:15). Fifteen curated cells were edited in the
source files so they attribute the non-penal claims and give the answer. This
script brings an existing database into line without rebuilding it. It touches
only the text columns of these rows:

- ane_entries summary / detail / interpretive_significance for the ids in ANE;
- theology_content content_summary / content_detail for the synthesis notes in
  SYNTHESIS.

Two modes, both idempotent:

  repair_atonement_balance.py DB [--before-ref REF] [--write-patch PATCH]
      Read each row's values before the edit from the source files at git REF
      (default origin/main) and after it from the working tree, and install the
      new values. --write-patch also saves both sets, so a copy of the database
      elsewhere (the Fly volume) can be repaired without the sources or git.

  repair_atonement_balance.py DB --apply-patch PATCH
      Apply a saved patch. Needs only the standard library, so it runs on the
      server from a copy of this script.

Every row is checked first. A row is changed only while it holds exactly the
values from before the edit; a row already holding the new values is left
alone. If any row holds anything else, the whole run rolls back and nothing is
changed.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

ANE_FILES = {
    "cosmo_015": "01_cosmology_worldview.json",
    "relig_008": "02_religious_practices.json",
    "relig_012": "02_religious_practices.json",
    "relig_013": "02_religious_practices.json",
    "relig_014": "02_religious_practices.json",
    "relig_017": "02_religious_practices.json",
    "relig_019": "02_religious_practices.json",
    "relig_021": "02_religious_practices.json",
    "legal_009": "04_legal_covenant.json",
    "death_008": "10_death_afterlife.json",
    "method_006": "13_methodology.json",
    "method_007": "13_methodology.json",
    "method_008": "13_methodology.json",
}
ANE_COLUMNS = ("summary", "detail", "interpretive_significance")
SYNTHESIS_FILE = "synthesis/content/atonement_models.json"
SYNTHESIS = (
    "Substitution and Representation: Two Readings of 'In Our Place'",
    "The Ransom Saying (Matthew 20:28; Mark 10:45): Liberation at a Price, Not Penalty Borne",
)
CONTENT_COLUMNS = ("content_summary", "content_detail")


# --- Reading the edit from the sources (write mode only) ----------------------

def _source(rel_path: str, ref: str | None) -> dict:
    """A data file as of git REF, or from the working tree when REF is None."""
    if ref is None:
        return json.loads((PROJECT_ROOT / "data" / rel_path).read_text(encoding="utf-8"))
    shown = subprocess.run(
        ["git", "-C", str(PROJECT_ROOT), "show", f"{ref}:data/{rel_path}"],
        check=True, capture_output=True, text=True,
    )
    return json.loads(shown.stdout)


def _ane_values(ref: str | None) -> dict[str, dict]:
    values = {}
    for entry_id, file_name in ANE_FILES.items():
        entries = _source(f"ane_context/{file_name}", ref)["entries"]
        entry = next(e for e in entries if e["id"] == entry_id)
        values[entry_id] = {column: entry.get(column) for column in ANE_COLUMNS}
    return values


def _synthesis_values(ref: str | None) -> dict[str, dict]:
    entries = _source(SYNTHESIS_FILE, ref)["entries"]
    by_title = {e["title"]: e for e in entries}
    return {t: {column: by_title[t].get(column) for column in CONTENT_COLUMNS} for t in SYNTHESIS}


def build_patch(ref: str) -> list[dict]:
    """The rows to change: each with its key and its values before and after."""
    rows = []
    before, after = _ane_values(ref), _ane_values(None)
    for entry_id in ANE_FILES:
        if before[entry_id] != after[entry_id]:
            rows.append({"kind": "ane", "key": entry_id,
                         "before": before[entry_id], "after": after[entry_id]})
    before, after = _synthesis_values(ref), _synthesis_values(None)
    for title in SYNTHESIS:
        if before[title] != after[title]:
            rows.append({"kind": "synthesis", "key": title,
                         "before": before[title], "after": after[title]})
    return rows


# --- Applying (stdlib only) ---------------------------------------------------

def _select(conn: sqlite3.Connection, row: dict) -> dict | None:
    columns = list(row["after"])
    if row["kind"] == "ane":
        sql = f"SELECT {', '.join(columns)} FROM ane_entries WHERE id = ?"
        args = (row["key"],)
    else:
        sql = (f"SELECT {', '.join(columns)} FROM theology_content "
               "WHERE source_author = 'synthesis' AND title = ?")
        args = (row["key"],)
    found = conn.execute(sql, args).fetchall()
    if len(found) != 1:
        return None
    return dict(zip(columns, found[0]))


def _update(conn: sqlite3.Connection, row: dict) -> None:
    columns = list(row["after"])
    assignments = ", ".join(f"{c} = ?" for c in columns)
    values = [row["after"][c] for c in columns]
    if row["kind"] == "ane":
        conn.execute(f"UPDATE ane_entries SET {assignments} WHERE id = ?", (*values, row["key"]))
    else:
        conn.execute(
            f"UPDATE theology_content SET {assignments} "
            "WHERE source_author = 'synthesis' AND title = ?",
            (*values, row["key"]),
        )


def apply_rows(conn: sqlite3.Connection, rows: list[dict]) -> tuple[int, int]:
    """Install the rows in one transaction. Returns (changed, already current)."""
    changed = current = 0
    problems = []
    for row in rows:
        held = _select(conn, row)
        if held == row["after"]:
            current += 1
        elif held == row["before"]:
            changed += 1
        else:
            problems.append(f"{row['kind']} {row['key']!r}: " +
                            ("missing or duplicated" if held is None else "holds unexpected text"))
    if problems:
        raise SystemExit("Nothing changed; rows differ from what this repair expects:\n  "
                         + "\n  ".join(problems))
    with conn:
        for row in rows:
            if _select(conn, row) == row["before"]:
                _update(conn, row)
    return changed, current


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("db", type=Path)
    parser.add_argument("--before-ref", default="origin/main",
                        help="git ref holding the source files before the edit")
    parser.add_argument("--write-patch", type=Path)
    parser.add_argument("--apply-patch", type=Path)
    args = parser.parse_args(argv)

    if args.apply_patch and args.write_patch:
        parser.error("--apply-patch and --write-patch cannot be combined")
    if args.apply_patch:
        rows = json.loads(gzip.decompress(args.apply_patch.read_bytes()))
    else:
        rows = build_patch(args.before_ref)
        if args.write_patch:
            args.write_patch.write_bytes(gzip.compress(json.dumps(rows, ensure_ascii=False).encode()))
    if not args.db.exists():
        raise SystemExit(f"No database at {args.db}")
    conn = sqlite3.connect(args.db)
    try:
        changed, current = apply_rows(conn, rows)
    finally:
        conn.close()
    print(f"{len(rows)} rows: {changed} changed, {current} already current")
    return 0


if __name__ == "__main__":
    sys.exit(main())
