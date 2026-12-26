#!/usr/bin/env python3
"""Restore word order and maqqef in an existing database's BDB entries.

The BDB source (data/DictBDB.json) stores each Hebrew phrase as it is printed from
left to right, so it reads backwards: Beth-aven was headed 'אָ֫וֶן בֵּית', and a verse
quoted in a definition began with its last word. It also has maqqef as a rafe on
the next letter, with the two words run together: 'בֶּןזֿוֺחֵת' for 'בֶּן־זוֺחֵת'. A
fresh build puts both right (parse_bdb_lexicon, by the rule in
src/study_bible_mcp/parsers/bdb_word_order.py and its exceptions in
bdb_word_order.json). This script brings an existing database into line, changing
only the word and full_definition of Hebrew lexicon rows.

Two modes, both idempotent:

  repair_bdb_word_order.py DB [--data-dir data] [--write-patch PATCH]
      Re-parse data/DictBDB.json, check that every listed exception is there, and
      update the rows. --write-patch also saves the changes, so a copy of the
      same database elsewhere (the Fly volume) can be repaired without the
      source.

  repair_bdb_word_order.py DB --apply-patch PATCH
      Apply a saved patch. Needs only the standard library, so it runs on the
      server from a copy of this script.

The database may or may not have had the misread letters corrected by
repair_bdb_hebrew.py. Both states are accepted, row by row, and both end the
same: where the letters are still the source's, this script corrects them too,
and says so. Afterwards repair_bdb_hebrew.py has nothing left to do, and refuses
the database.

repair_bdb_tidy.py makes the last corrections of a fresh build. It includes this
script's, so a database needs only that one, and this script refuses it afterwards.

A row is updated only while it holds one of those two texts; a row already
restored is skipped. If any row holds something else, or is missing, nothing is
changed and the conflicts are listed.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sqlite3
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PATCH_VERSION = 1
PATCH_KIND = "bdb_word_order"
FIELDS = ("word", "full_definition")


def compute_changes(data_dir: Path) -> dict:
    """The patch from the source's text, with or without corrected letters, to the right order."""
    sys.path.insert(0, str(PROJECT_ROOT / "src"))
    from study_bible_mcp.parsers.bdb_word_order import load_bdb_word_order
    from study_bible_mcp.parsers.lexicon import bdb_stored_runs, parse_bdb_lexicon

    source_path = data_dir / "DictBDB.json"
    if not source_path.exists():
        raise SystemExit(f"No {source_path}")

    curated = load_bdb_word_order()
    listed = {(strongs, run) for strongs, runs in curated["runs"].items() for run in runs}
    listed |= {(item["strongs"], item["stored"]) for item in curated["undecided"]}
    stale = sorted(listed - bdb_stored_runs(source_path))
    if stale:
        examples = ", ".join(f"{strongs} {run}" for strongs, run in stale[:10])
        raise SystemExit(
            f"{len(stale)} listed runs are not in {source_path}: {examples}; nothing was changed"
        )

    updates = []
    for source, corrected, restored in zip(
        parse_bdb_lexicon(source_path, corrections={}, word_order={}, tidy=False),
        parse_bdb_lexicon(source_path, word_order={}, tidy=False),
        parse_bdb_lexicon(source_path, tidy=False),
        strict=True,
    ):
        old = [[entry[field] for field in FIELDS] for entry in (source, corrected)]
        new = [restored[field] for field in FIELDS]
        if old != [new, new]:
            updates.append({"strongs": restored["strongs"], "old": old, "new": new})
    return {"version": PATCH_VERSION, "kind": PATCH_KIND, "update": updates}


def apply_changes(conn: sqlite3.Connection, changes: dict) -> tuple[int, int, list[str]]:
    """Apply a patch in one transaction.

    Returns the rows updated, how many of those still had misread letters, and
    the conflicts.
    """
    if changes.get("version") != PATCH_VERSION or changes.get("kind") != PATCH_KIND:
        raise SystemExit(f"Not a {PATCH_KIND} patch (version {changes.get('version')!r})")
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'lexicon'").fetchone():
        return 0, 0, ["the database has no lexicon table"]
    if not conn.in_transaction:
        conn.execute("BEGIN")
    updated = misread = 0
    conflicts = []
    for change in changes["update"]:
        strongs, (source, corrected), new = change["strongs"], change["old"], change["new"]
        found = conn.execute(
            f"SELECT {', '.join(FIELDS)} FROM lexicon WHERE language = 'hebrew' AND strongs = ?",
            (strongs,),
        ).fetchall()
        if len(found) != 1:
            conflicts.append(f"{strongs}: {len(found)} Hebrew lexicon rows, expected 1")
            continue
        values = list(found[0])
        if values == new:
            continue
        if values not in (source, corrected):
            changed = [
                field
                for field, value, *known in zip(FIELDS, values, source, corrected, new)
                if value not in known
            ]
            conflicts.append(
                f"{strongs}: {', '.join(changed)} is not a text this script knows"
                if changed
                else f"{strongs}: word and full_definition are at different stages of repair"
            )
            continue
        conn.execute(
            f"UPDATE lexicon SET {', '.join(f'{field} = ?' for field in FIELDS)} "
            "WHERE language = 'hebrew' AND strongs = ?",
            [*new, strongs],
        )
        updated += 1
        misread += values != corrected
    return updated, misread, conflicts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("db", type=Path)
    parser.add_argument("--data-dir", type=Path, default=PROJECT_ROOT / "data")
    parser.add_argument("--write-patch", type=Path)
    parser.add_argument("--apply-patch", type=Path)
    args = parser.parse_args()
    if not args.db.exists():
        raise SystemExit(f"No database at {args.db}")

    conn = sqlite3.connect(args.db)
    try:
        if args.apply_patch:
            with gzip.open(args.apply_patch, "rt", encoding="utf-8") as handle:
                changes = json.load(handle)
        else:
            changes = compute_changes(args.data_dir)
            if args.write_patch:
                with gzip.open(args.write_patch, "wt", encoding="utf-8") as handle:
                    json.dump(changes, handle, ensure_ascii=False, separators=(",", ":"))

        updated, misread, conflicts = apply_changes(conn, changes)
        if conflicts:
            conn.rollback()
            for conflict in conflicts[:20]:
                print(f"ERROR: {conflict}", file=sys.stderr)
            if len(conflicts) > 20:
                print(f"ERROR: and {len(conflicts) - 20} more", file=sys.stderr)
            print("Nothing was changed", file=sys.stderr)
            return 1
        conn.commit()
    finally:
        conn.close()

    source = f"the patch {args.apply_patch}" if args.apply_patch else f"the source in {args.data_dir}"
    rows = changes["update"]
    # Rows that repair_bdb_hebrew.py alone completes are done once their letters are right
    done = sum(row["old"][1] == row["new"] for row in rows)
    print(
        f"{args.db}, from {source}: {len(rows) - done} BDB entries with word order or maqqef "
        f"to restore, {done} with misread letters only"
    )
    if not updated:
        print("   the database already held them all")
    else:
        print(f"   updated {updated} rows; {len(rows) - updated} already held the restored text")
        if misread:
            print(f"   {misread} of them still had misread letters, which were corrected too")
        else:
            print("   repair_bdb_hebrew.py had already corrected the misread letters")
    if args.write_patch:
        print(f"   patch written to {args.write_patch}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
