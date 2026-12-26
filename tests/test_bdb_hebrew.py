"""BDB's Hebrew: the source's pe+dagesh, misread as mem+dagesh, is corrected on import."""

from __future__ import annotations

import gzip
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest

import scripts.repair_bdb_hebrew as repair
import study_bible_mcp.parsers.lexicon as lexicon
import study_bible_mcp.server as server
from study_bible_mcp.database import StudyBibleDB, create_schema
from study_bible_mcp.parsers.lexicon import HEBREW_WORD, load_bdb_corrections, parse_bdb_lexicon

DAGESH = "\u05bc"


def _heb(word: str) -> str:
    """The source's markup of a word; it has shin and sin as single precomposed letters."""
    word = re.sub("ש([\u05b0-\u05bb]*)\u05c1", "\ufb2a\\1", word)
    word = re.sub("ש([\u05b0-\u05bb]*)\u05c2", "\ufb2b\\1", word)
    return f'<heb><ref0 class="word" entry="{word}"><font class=\'c3\'>{word}</font></ref0></heb>&#x200E;'


# Openings of real entries, as data/DictBDB.json has them.
SOURCE = [
    {"top": "H324", "def": "<div><p><b>H324. achashdarpenin</b></p><p> "
     f"[{_heb('אֲחַשְׁדַּרְמְּנִרן')}] <b>noun masculine plural</b> <b>satraps</b></p></div>"},
    # Genuine mem+dagesh in the headword's own forms beside a misread one.
    {"top": "H4057", "def": "<div><p><b>H4057. midbar</b></p><p> II. "
     f"{_heb('מִדְבָּר')} <b>noun masculine</b> <b>wilderness</b>; {_heb('הַמִּדְבָּר')} Gen 14:6</p></div>"},
    {"top": "H4940", "def": "<div><p><b>H4940. mishpachah</b></p><p> "
     f"{_heb('מִשְׁמָּחָה')}: 303 <b>noun feminine</b> <b>clan</b>; construct {_heb('מִשְׁמַּ֫חַת')} "
     "Judg 9:1</p></div>"},
    {"top": "H6440", "def": "<div><p><b>H6440. panim</b></p><p> or paneh "
     f"[{_heb('מָּנֶה')}], plural {_heb('מָּנִים')}<sub>2123</sub> <b>noun masculine</b> <b>face</b>"
     "</p></div>"},
    {"top": "H6508", "def": "<div><p><b>H6508. pardes</b></p><p> "
     f"{_heb('מַּרְדֵּס')} <b>noun [masculine]</b> <b>preserve, park</b></p></div>"},
    {"top": "H8312", "def": "<div><p><b>H8312. sarappim</b></p><p> "
     f"[{_heb('שַׂרְעַמִּים')}] <b>noun [masculine] plural</b> <b>disquieting thoughts</b>; "
     f"suffix {_heb('שַׂרְעַמַּי')} Psa 94:19</p></div>"},
]
HEADWORDS = {
    "H0324": "אֲחַשְׁדַּרְפְּנִין",
    "H4057": "מִדְבָּר",
    "H4940": "מִשְׁפָּחָה",
    "H6440": "פָּנֶה",
    "H6508": "פַּרְדֵּס",
    "H8312": "שַׂרְעַפִּים",
}


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


@pytest.fixture
def data_dir(tmp_path):
    path = tmp_path / "data"
    path.mkdir()
    (path / "DictBDB.json").write_text(json.dumps(SOURCE, ensure_ascii=False), encoding="utf-8")
    return path


def _entries(data_dir: Path, **kwargs) -> dict[str, dict]:
    """The entries with the source's word order, which tests/test_bdb_word_order.py covers."""
    path = data_dir / "DictBDB.json"
    return {e["strongs"]: e for e in parse_bdb_lexicon(path, word_order={}, tidy=False, **kwargs)}


# ---------------------------------------------------------------------------
# The import
# ---------------------------------------------------------------------------


def test_import_corrects_misread_letters_and_keeps_genuine_mem(data_dir):
    entries = _entries(data_dir)
    assert {s: _nfc(e["word"]) for s, e in entries.items()} == {
        s: _nfc(word) for s, word in HEADWORDS.items()
    }
    assert _nfc("פָּנִים") in _nfc(entries["H6440"]["full_definition"])
    assert _nfc("מִשְׁפַּ֫חַת") in _nfc(entries["H4940"]["full_definition"])
    assert _nfc("הַמִּדְבָּר") in _nfc(entries["H4057"]["full_definition"])
    for strongs in ("H6440", "H6508", "H8312", "H4940"):
        assert "מ" + DAGESH not in re.sub("[\u05b0-\u05bb]", "", entries[strongs]["full_definition"])


def test_the_source_text_is_still_available_uncorrected(data_dir):
    source = _entries(data_dir, corrections={})
    assert source["H6440"]["word"] == "מָּנֶה"
    assert source["H4057"] == _entries(data_dir)["H4057"]


# ---------------------------------------------------------------------------
# The curated list
# ---------------------------------------------------------------------------

# Entries where some word has a letter other than pe restored.
OTHER_LETTERS = {
    "H0324", "H1129", "H1132", "H1323", "H2099", "H2437", "H2646", "H2686", "H4251", "H4301",
    "H4510", "H4635", "H4812", "H5186", "H5208", "H5253", "H5407", "H5465", "H5469", "H5470",
    "H5618", "H5953", "H6344", "H6544", "H6588", "H6684", "H6847", "H7227", "H7304", "H7690",
    "H7808", "H7878", "H7909", "H7931", "H7971", "H8081", "H8104", "H8117", "H8130", "H8645",
    "H8659",
}


def test_every_correction_only_turns_mem_into_pe_but_for_the_listed_entries():
    curated = load_bdb_corrections()
    others = set()
    for strongs, words in curated["corrections"].items():
        assert re.fullmatch(r"H\d{4}[A-Z]?", strongs)
        for stored, corrected in words.items():
            assert HEBREW_WORD.fullmatch(stored) and HEBREW_WORD.fullmatch(corrected)
            assert stored != corrected
            changed = set(zip(stored, corrected)) - {(c, c) for c in stored}
            if len(stored) != len(corrected) or changed != {("מ", "פ")}:
                others.add(strongs)
    assert others == OTHER_LETTERS


def test_undecided_words_are_left_alone():
    curated = load_bdb_corrections()
    assert curated["undecided"]
    for item in curated["undecided"]:
        assert item["note"]
        assert item["stored"] not in curated["corrections"].get(item["strongs"], {})


# ---------------------------------------------------------------------------
# The repair script
# ---------------------------------------------------------------------------


@pytest.fixture
def stale_db(data_dir, tmp_path, monkeypatch):
    """A database imported before the corrections, and a curated list for its entries only."""
    curated = load_bdb_corrections()
    listed = {s: words for s, words in curated["corrections"].items() if s in HEADWORDS}
    text = json.dumps(SOURCE, ensure_ascii=False)
    subset = {
        "corrections": {
            s: {stored: new for stored, new in words.items() if f"'c3'>{stored}<" in text}
            for s, words in listed.items()
        },
        "undecided": [],
    }
    subset["corrections"] = {s: words for s, words in subset["corrections"].items() if words}
    path = tmp_path / "bdb_corrections.json"
    path.write_text(json.dumps(subset, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(lexicon, "BDB_CORRECTIONS_PATH", path)

    db = tmp_path / "study_bible.db"
    conn = sqlite3.connect(db)
    create_schema(conn)
    conn.executemany(
        "INSERT INTO lexicon (strongs, language, word, short_definition, full_definition) "
        "VALUES (?, 'hebrew', ?, 'gloss', ?)",
        [(e["strongs"], e["word"], e["full_definition"])
         for e in _entries(data_dir, corrections={}).values()],
    )
    conn.commit()
    conn.close()
    return db


def _rows(db: Path) -> dict[str, tuple]:
    conn = sqlite3.connect(db)
    rows = conn.execute(
        "SELECT strongs, word, short_definition, full_definition FROM lexicon ORDER BY strongs"
    ).fetchall()
    conn.close()
    return {row[0]: row[1:] for row in rows}


def _run(monkeypatch, *argv) -> int:
    monkeypatch.setattr("sys.argv", ["repair_bdb_hebrew.py", *map(str, argv)])
    return repair.main()


def test_repair_matches_a_fresh_import_and_is_idempotent(stale_db, data_dir, monkeypatch, capsys):
    before = _rows(stale_db)
    assert before["H6440"][0] == "מָּנֶה"
    assert _run(monkeypatch, stale_db, "--data-dir", data_dir) == 0
    assert "5 BDB entries to correct (5 headwords, 5 definitions)" in capsys.readouterr().out
    after = _rows(stale_db)
    assert after == {
        s: (e["word"], "gloss", e["full_definition"]) for s, e in _entries(data_dir).items()
    }
    assert after["H4057"] == before["H4057"]

    assert _run(monkeypatch, stale_db, "--data-dir", data_dir) == 0
    assert "already held every correction" in capsys.readouterr().out
    assert _rows(stale_db) == after


async def test_word_study_shows_the_corrected_hebrew(stale_db, data_dir, monkeypatch):
    assert _run(monkeypatch, stale_db, "--data-dir", data_dir) == 0
    database = StudyBibleDB(stale_db)
    await database.connect()
    monkeypatch.setattr(server, "db", database)
    try:
        for strongs in ("H6440", "H6508", "H8312"):
            study = (await server.handle_word_study({"strongs": strongs}))[0].text
            assert _nfc(HEADWORDS[strongs]) in _nfc(study)
            assert "מ" + DAGESH not in re.sub("[\u05b0-\u05bb]", "", study)
    finally:
        await database.close()


def test_patch_repairs_a_copy_with_the_standard_library_only(
    stale_db, data_dir, tmp_path, monkeypatch
):
    server_dir = tmp_path / "server"
    server_dir.mkdir()
    copy = server_dir / "copy.db"
    shutil.copy(stale_db, copy)
    patch = server_dir / "patch.gz"
    assert _run(monkeypatch, stale_db, "--data-dir", data_dir, "--write-patch", patch) == 0
    with gzip.open(patch, "rt", encoding="utf-8") as handle:
        changes = json.load(handle)["update"]
    assert [change["strongs"] for change in changes] == ["H0324", "H4940", "H6440", "H6508", "H8312"]

    script = shutil.copy(Path(repair.__file__), server_dir / "repair_bdb_hebrew.py")
    for _ in range(2):  # the second run is a no-op
        result = subprocess.run(
            [sys.executable, "-I", "-S", script, "copy.db", "--apply-patch", "patch.gz"],
            capture_output=True, text=True, cwd=server_dir,
        )
        assert result.returncode == 0, result.stderr
    assert _rows(copy) == _rows(stale_db)


def test_a_row_that_differs_from_the_source_stops_the_whole_repair(
    stale_db, data_dir, monkeypatch, capsys
):
    conn = sqlite3.connect(stale_db)
    conn.execute("UPDATE lexicon SET word = 'edited' WHERE strongs = 'H8312'")
    conn.commit()
    conn.close()
    before = _rows(stale_db)
    assert _run(monkeypatch, stale_db, "--data-dir", data_dir) == 1
    assert "H8312: word is not the source's text" in capsys.readouterr().err
    assert _rows(stale_db) == before


def test_repair_refuses_a_source_without_the_listed_words(stale_db, data_dir, monkeypatch):
    path = lexicon.BDB_CORRECTIONS_PATH
    curated = json.loads(path.read_text(encoding="utf-8"))
    curated["corrections"]["H6440"]["מִּים"] = "פִּים"
    path.write_text(json.dumps(curated, ensure_ascii=False), encoding="utf-8")
    before = _rows(stale_db)
    with pytest.raises(SystemExit, match="1 listed words are not in"):
        _run(monkeypatch, stale_db, "--data-dir", data_dir)
    assert _rows(stale_db) == before
