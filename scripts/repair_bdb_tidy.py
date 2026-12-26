#!/usr/bin/env python3
"""Correct misread letters, geresh and HTML codes in an existing database's BDB entries.

The BDB source (data/DictBDB.json) confuses Hebrew letters that look alike
('אֲוַלְנָא' for 'אֲזַלְנָא'), puts the geresh of an abbreviation in front of it
('׳א' for 'א׳'), and has HTML codes in the text ('&amp;', and '&#x200E;' after
every Hebrew word). A fresh build puts these right (parse_bdb_lexicon, with
src/study_bible_mcp/parsers/bdb_tidy.py and the words in bdb_misreadings.json).
This script brings an existing database into line, changing only the word and
full_definition of Hebrew lexicon rows.

Two modes, both idempotent:

  repair_bdb_tidy.py DB [--data-dir data] [--write-patch PATCH]
      Re-parse data/DictBDB.json, check that every listed word is there, and
      update the rows. --write-patch also saves the changes, so a copy of the
      same database elsewhere (the Fly volume) can be repaired without the
      source.

  repair_bdb_tidy.py DB --apply-patch PATCH
      Apply a saved patch. Needs only the standard library, so it runs on the
      server from a copy of this script.

It includes the two earlier repairs. A row is accepted as the source has it,
after repair_bdb_hebrew.py, or after repair_bdb_word_order.py, and ends as a
fresh build has it. Afterwards those two scripts have nothing left to do, and
refuse the database.

A row is updated only while it holds one of those texts; a row already corrected
is skipped. If any row holds something else, or is missing, nothing is changed
and the conflicts are listed. The patch holds the earlier texts as hashes, as
nearly every row changes.
"""

from __future__ import annotations

import argparse
import collections
import gzip
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PATCH_VERSION = 1
PATCH_KIND = "bdb_tidy"
FIELDS = ("word", "full_definition")
# The repairs before this one; a row's old texts are the source's, then one after each
EARLIER = ("repair_bdb_hebrew.py", "repair_bdb_word_order.py")


def fingerprint(values) -> list[str]:
    """One hash per field; a missing value has its own."""
    return [
        "null" if value is None else hashlib.sha256(str(value).encode()).hexdigest()
        for value in values
    ]


def compute_changes(data_dir: Path) -> dict:
    """The patch from each earlier stage of the text to a fresh build's."""
    sys.path.insert(0, str(PROJECT_ROOT / "src"))
    from study_bible_mcp.parsers.bdb_tidy import load_bdb_misreadings
    from study_bible_mcp.parsers.lexicon import bdb_restored_words, parse_bdb_lexicon

    source_path = data_dir / "DictBDB.json"
    if not source_path.exists():
        raise SystemExit(f"No {source_path}")

    curated = load_bdb_misreadings()
    listed = {
        (strongs, word)
        for section in ("words", "kept")
        for strongs, words in curated[section].items()
        for word in words
    }
    stale = sorted(listed - bdb_restored_words(source_path))
    if stale:
        examples = ", ".join(f"{strongs} {word}" for strongs, word in stale[:10])
        raise SystemExit(
            f"{len(stale)} listed words are not in {source_path}: {examples}; nothing was changed"
        )

    updates = []
    for *earlier, tidied in zip(
        parse_bdb_lexicon(source_path, corrections={}, word_order={}, tidy=False),
        parse_bdb_lexicon(source_path, word_order={}, tidy=False),
        parse_bdb_lexicon(source_path, tidy=False),
        parse_bdb_lexicon(source_path),
        strict=True,
    ):
        old = [[entry[field] for field in FIELDS] for entry in earlier]
        new = [tidied[field] for field in FIELDS]
        if any(values != new for values in old):
            updates.append(
                {"strongs": tidied["strongs"], "old": [fingerprint(v) for v in old], "new": new}
            )
    return {"version": PATCH_VERSION, "kind": PATCH_KIND, "update": updates}


def apply_changes(
    conn: sqlite3.Connection, changes: dict
) -> tuple[collections.Counter, list[str]]:
    """Apply a patch in one transaction.

    Returns the rows updated, by how many of the EARLIER repairs they had had or
    did not need, and the conflicts.
    """
    if changes.get("version") != PATCH_VERSION or changes.get("kind") != PATCH_KIND:
        raise SystemExit(f"Not a {PATCH_KIND} patch (version {changes.get('version')!r})")
    updated: collections.Counter = collections.Counter()
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'lexicon'").fetchone():
        return updated, ["the database has no lexicon table"]
    if not conn.in_transaction:
        conn.execute("BEGIN")
    conflicts = []
    for change in changes["update"]:
        strongs, old, new = change["strongs"], change["old"], change["new"]
        found = conn.execute(
            f"SELECT {', '.join(FIELDS)} FROM lexicon WHERE language = 'hebrew' AND strongs = ?",
            (strongs,),
        ).fetchall()
        if len(found) != 1:
            conflicts.append(f"{strongs}: {len(found)} Hebrew lexicon rows, expected 1")
            continue
        if list(found[0]) == new:
            continue
        held = fingerprint(found[0])
        if held not in old:
            changed = [
                field
                for field, value, *known in zip(FIELDS, held, *old, fingerprint(new))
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
        updated[max(stage for stage, text in enumerate(old) if text == held)] += 1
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
    rows = len(changes["update"])
    total = sum(updated.values())
    print(f"{args.db}, from {source}: {rows} BDB entries to correct")
    if not updated:
        print("   the database already held them all")
    else:
        print(f"   updated {total} rows; {rows - total} already held the corrected text")
        for stage, script in enumerate(EARLIER):
            if updated[stage]:
                print(f"   {updated[stage]} of them had not had {script}, whose changes were made too")
    if args.write_patch:
        print(f"   patch written to {args.write_patch}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
