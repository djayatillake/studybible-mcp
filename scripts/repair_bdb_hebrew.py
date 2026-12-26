#!/usr/bin/env python3
"""Correct the misread Hebrew letters in an existing database's BDB entries.

The BDB source (data/DictBDB.json) was scanned with pe+dagesh read as
mem+dagesh: it has no pe+dagesh at all, so word_study headed H6440 (face)
'מָּנֶה' for 'פָּנֶה' and H8312 'שַׂרְעַמִּים' for 'שַׂרְעַפִּים', and the Hebrew quoted
inside the definitions had the same fault. Genuine mem+dagesh is common too,
so the letters cannot simply be swapped. Each wrong word is listed with its
correction in src/study_bible_mcp/parsers/bdb_corrections.json, with a few
headwords that have another letter misread (H0324's yod as resh); words the
evidence does not settle are listed there as undecided and left alone. A fresh
build applies the corrections (parse_bdb_lexicon). This script brings an
existing database into line, changing only the word and full_definition of the
listed Hebrew lexicon rows.

Two modes, both idempotent:

  repair_bdb_hebrew.py DB [--data-dir data] [--write-patch PATCH]
      Re-parse data/DictBDB.json, check that every listed word is there, and
      update the rows. --write-patch also saves the changes, so a copy of the
      same database elsewhere (the Fly volume) can be repaired without the
      source.

  repair_bdb_hebrew.py DB --apply-patch PATCH
      Apply a saved patch. Needs only the standard library, so it runs on the
      server from a copy of this script.

A row is updated only while both fields still hold the source's text; a row
already corrected is skipped. If any row holds something else, or is missing,
nothing is changed and the conflicts are listed. That includes a database whose
word order has been restored: repair_bdb_word_order.py makes these corrections
too, so there is nothing left for this script to do after it.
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
PATCH_KIND = "bdb_hebrew"
FIELDS = ("word", "full_definition")


def compute_changes(data_dir: Path) -> dict:
    """The patch of bdb_corrections.json, checked against the BDB source."""
    sys.path.insert(0, str(PROJECT_ROOT / "src"))
    from study_bible_mcp.parsers.lexicon import (
        HEBREW_WORD,
        load_bdb_corrections,
        parse_bdb_lexicon,
    )

    source_path = data_dir / "DictBDB.json"
    if not source_path.exists():
        raise SystemExit(f"No {source_path}")
    curated = load_bdb_corrections()
    corrections = curated["corrections"]
    # Letters only: repair_bdb_word_order.py and repair_bdb_tidy.py do the rest afterwards
    source = {
        entry["strongs"]: entry
        for entry in parse_bdb_lexicon(source_path, corrections={}, word_order={}, tidy=False)
    }

    listed = [(strongs, word) for strongs, words in corrections.items() for word in words]
    listed += [(item["strongs"], item["stored"]) for item in curated["undecided"]]
    words = {
        strongs: {
            word
            for field in FIELDS
            for word in HEBREW_WORD.findall(source.get(strongs, {}).get(field, ""))
        }
        for strongs, _ in listed
    }
    stale = [f"{strongs} {word}" for strongs, word in listed if word not in words[strongs]]
    if stale:
        raise SystemExit(
            f"{len(stale)} listed words are not in {source_path}: {', '.join(stale[:10])}; "
            "nothing was changed"
        )

    updates = []
    for entry in parse_bdb_lexicon(
        source_path, corrections=corrections, word_order={}, tidy=False
    ):
        strongs = entry["strongs"]
        changed = {
            field: [source[strongs][field], entry[field]]
            for field in FIELDS
            if source[strongs][field] != entry[field]
        }
        if changed:
            updates.append({"strongs": strongs, "set": changed})
    return {"version": PATCH_VERSION, "kind": PATCH_KIND, "update": updates}


def apply_changes(conn: sqlite3.Connection, changes: dict) -> tuple[int, list[str]]:
    """Apply a patch in one transaction; return (rows updated, conflicts)."""
    if changes.get("version") != PATCH_VERSION or changes.get("kind") != PATCH_KIND:
        raise SystemExit(f"Not a {PATCH_KIND} patch (version {changes.get('version')!r})")
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'lexicon'").fetchone():
        return 0, ["the database has no lexicon table"]
    if not conn.in_transaction:
        conn.execute("BEGIN")
    updated = 0
    conflicts = []
    for change in changes["update"]:
        strongs = change["strongs"]
        fields = [field for field in FIELDS if field in change["set"]]
        found = conn.execute(
            f"SELECT {', '.join(fields)} FROM lexicon WHERE language = 'hebrew' AND strongs = ?",
            (strongs,),
        ).fetchall()
        if len(found) != 1:
            conflicts.append(f"{strongs}: {len(found)} Hebrew lexicon rows, expected 1")
            continue
        values = list(found[0])
        old = [change["set"][field][0] for field in fields]
        new = [change["set"][field][1] for field in fields]
        if values == new:
            continue
        if values != old:
            changed = [f for f, value, expected in zip(fields, values, old) if value != expected]
            conflicts.append(f"{strongs}: {', '.join(changed)} is not the source's text")
            continue
        conn.execute(
            f"UPDATE lexicon SET {', '.join(f'{field} = ?' for field in fields)} "
            "WHERE language = 'hebrew' AND strongs = ?",
            [*new, strongs],
        )
        updated += 1
    return updated, conflicts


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

        updated, conflicts = apply_changes(conn, changes)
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
    counts = {field: sum(field in change["set"] for change in rows) for field in FIELDS}
    print(
        f"{args.db}, from {source}: {len(rows)} BDB entries to correct "
        f"({counts['word']} headwords, {counts['full_definition']} definitions)"
    )
    if not updated:
        print("   the database already held every correction")
    elif updated < len(rows):
        print(f"   updated {updated} rows; the rest already held the corrections")
    else:
        print(f"   updated {updated} rows")
    if args.write_patch:
        print(f"   patch written to {args.write_patch}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
