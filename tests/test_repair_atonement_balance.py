"""scripts/repair_atonement_balance.py installs the balanced text and nothing else."""

import gzip
import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import repair_atonement_balance as repair  # noqa: E402

ANE_ROW = {
    "kind": "ane", "key": "relig_019",
    "before": {"summary": "old s", "detail": "old d", "interpretive_significance": "old i"},
    "after": {"summary": "new s", "detail": "new d", "interpretive_significance": "old i"},
}
SYNTHESIS_ROW = {
    "kind": "synthesis", "key": repair.SYNTHESIS[0],
    "before": {"content_summary": "old cs", "content_detail": "old cd"},
    "after": {"content_summary": "new cs", "content_detail": "old cd"},
}


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "t.db"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE ane_entries (id TEXT PRIMARY KEY, summary TEXT, detail TEXT, "
                 "interpretive_significance TEXT)")
    conn.execute("CREATE TABLE theology_content (id INTEGER PRIMARY KEY, source_author TEXT, "
                 "title TEXT, content_summary TEXT, content_detail TEXT)")
    conn.execute("INSERT INTO ane_entries VALUES ('relig_019', 'old s', 'old d', 'old i')")
    conn.execute("INSERT INTO ane_entries VALUES ('relig_020', 'other', 'other', 'other')")
    conn.execute("INSERT INTO theology_content VALUES (1, 'synthesis', ?, 'old cs', 'old cd')",
                 (repair.SYNTHESIS[0],))
    conn.commit()
    yield conn
    conn.close()


def test_installs_the_new_text_and_leaves_other_rows(db):
    assert repair.apply_rows(db, [ANE_ROW, SYNTHESIS_ROW]) == (2, 0)
    assert db.execute("SELECT summary, detail, interpretive_significance FROM ane_entries "
                      "WHERE id = 'relig_019'").fetchone() == ("new s", "new d", "old i")
    assert db.execute("SELECT summary FROM ane_entries WHERE id = 'relig_020'").fetchone() == ("other",)
    assert db.execute("SELECT content_summary FROM theology_content").fetchone() == ("new cs",)


def test_second_run_changes_nothing(db):
    repair.apply_rows(db, [ANE_ROW, SYNTHESIS_ROW])
    assert repair.apply_rows(db, [ANE_ROW, SYNTHESIS_ROW]) == (0, 2)


def test_drifted_row_rolls_back_everything(db):
    db.execute("UPDATE theology_content SET content_summary = 'edited elsewhere'")
    db.commit()
    with pytest.raises(SystemExit, match="unexpected text"):
        repair.apply_rows(db, [ANE_ROW, SYNTHESIS_ROW])
    assert db.execute("SELECT summary FROM ane_entries WHERE id = 'relig_019'").fetchone() == ("old s",)


def test_patch_round_trip(db, tmp_path):
    patch = tmp_path / "p.gz"
    patch.write_bytes(gzip.compress(json.dumps([ANE_ROW]).encode()))
    db.close()
    assert repair.main([str(tmp_path / "t.db"), "--apply-patch", str(patch)]) == 0
    conn = sqlite3.connect(tmp_path / "t.db")
    assert conn.execute("SELECT summary FROM ane_entries WHERE id = 'relig_019'").fetchone() == ("new s",)
    conn.close()


def test_repair_covers_exactly_the_edited_source_cells():
    """Every cell listed is one of the counterweighted cells, so none is edited unpaired."""
    from study_bible_mcp import counterweights

    paired = counterweights.load()
    assert set(repair.ANE_FILES) <= set(paired["ane"])
    for title in repair.SYNTHESIS:
        assert counterweights.theology_key("synthesis", title) in paired["theology"]
