"""BDB's text, last step: other misread letters, geresh behind its word, HTML codes decoded."""

from __future__ import annotations

import gzip
import json
import shutil
import sqlite3
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest

import scripts.repair_bdb_hebrew as letters_repair
import scripts.repair_bdb_tidy as repair
import scripts.repair_bdb_word_order as order_repair
import study_bible_mcp.parsers.bdb_tidy as bdb_tidy
import study_bible_mcp.parsers.bdb_word_order as bdb_word_order
import study_bible_mcp.parsers.lexicon as lexicon
from study_bible_mcp.database import create_schema
from study_bible_mcp.parsers.bdb_tidy import (
    bdb_words,
    decode_html_codes,
    load_bdb_misreadings,
    move_geresh,
    tidy_bdb_hebrew,
)
from study_bible_mcp.parsers.lexicon import parse_bdb_lexicon
from study_bible_mcp.tools import clean_lexicon_text


def _heb(text: str) -> str:
    return f'<heb><ref0 class="word" entry="{text}"><font class=\'c3\'>{text}</font></ref0></heb>&#x200E;'


# Parts of real entries, as data/DictBDB.json has them.
SOURCE = [
    # Nothing to correct but the codes for direction marks.
    {"top": "H1", "def": f"<div><p><b>H1. ab</b></p><p> {_heb('אָב')} <b>noun masculine</b> "
     f"<b>father</b>; suffix {_heb('אָבִי')} Gen 19:34</p></div>"},
    # Vav for zayin, and a lone abbreviation.
    {"top": "H235", "def": f"<div><p><b>H235. azal</b></p><p> {_heb('אָזַל')} <b>verb</b> <b>go</b> "
     f"&#8212; {_heb('אֲוַלְנָא')} Ezra 5:8 &amp; ({_heb('׳א')})</p></div>"},
    # The word order too.
    {"top": "H1007", "def": "<div><p><b>H1007. Beyth</b></p><p> 'Aven "
     f"{_heb('אָ֫וֶן בֵּית')} <b>proper name, of a location</b></p></div>"},
    # Mem with dagesh for pe, which repair_bdb_hebrew.py corrects.
    {"top": "H6508", "def": f"<div><p><b>H6508. pardes</b></p><p> {_heb('מַּרְדֵּס')} "
     "<b>noun [masculine]</b> <b>preserve, park</b></p></div>"},
    # A headword: he for het in the second form.
    {"top": "H7356", "def": f"<div><p><b>H7356. racham</b></p><p> {_heb('רַ֫הַם רֶ֫חֶם,')} "
     "<b>noun masculine</b> <b>womb</b></p></div>"},
    # No Hebrew and no code.
    {"top": "H9999", "def": "<div><p><b>H9999. x</b></p><p> <b>see above</b></p></div>"},
]


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """The source above, with the curated lists cut down to what it holds."""
    path = tmp_path / "data"
    path.mkdir()
    (path / "DictBDB.json").write_text(json.dumps(SOURCE, ensure_ascii=False), encoding="utf-8")
    pardes = lexicon.load_bdb_corrections()["corrections"]["H6508"]
    words = load_bdb_misreadings()["words"]
    lists = {
        (lexicon, "BDB_CORRECTIONS_PATH"): {
            "corrections": {"H6508": {"מַּרְדֵּס": pardes["מַּרְדֵּס"]}}, "undecided": [],
        },
        (bdb_word_order, "BDB_WORD_ORDER_PATH"): {"runs": {}, "undecided": []},
        (bdb_tidy, "BDB_MISREADINGS_PATH"): {
            "words": {
                "H0235": {"אֲוַלְנָא": words["H0235"]["אֲוַלְנָא"]},
                "H7356": {"רַ֫הַם": words["H7356"]["רַ֫הַם"]},
            },
            "kept": {},
        },
    }
    for (module, name), content in lists.items():
        curated = tmp_path / f"{name}.json"
        curated.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
        monkeypatch.setattr(module, name, curated)
    return path


def _entries(data_dir: Path, **kwargs) -> dict[str, dict]:
    return {e["strongs"]: e for e in parse_bdb_lexicon(data_dir / "DictBDB.json", **kwargs)}


# ---------------------------------------------------------------------------
# The rules
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "stored, moved",
    [
        ("׳א", "א׳"),
        ("׳הַשּׁ", "הַשּׁ׳"),
        ("׳א,", "א׳,"),
        ("(׳א)", "(א׳)"),
        ("[׳א", "[א׳"),
        (" ׳א ", " א׳ "),
    ],
)
def test_a_geresh_goes_behind_a_word_that_stands_alone(stored, moved):
    assert move_geresh(stored) == moved


@pytest.mark.parametrize(
    "run",
    [
        "א׳",  # already in place
        "אָב",
        "׳",
        "׳י׳פ",  # two abbreviations: not decided
        "׳אשׁהַל׳ר",
        "אָב ׳א",  # phrases are bdb_word_order.py's
        "׳א אָב",
        "א׳׳ל",
        "בֵּית־א׳",
    ],
)
def test_other_runs_keep_their_geresh(run):
    assert move_geresh(run) == run


def test_only_whole_words_of_hebrew_tags_are_corrected():
    words = {"חד": "הד"}
    html = f"{_heb('חד חדש־חד, חַד')} חד <b>חד</b>"
    assert tidy_bdb_hebrew(html, words) == html.replace(">חד חדש־חד, חַד<", ">הד חדש־הד, חַד<")


@pytest.mark.parametrize(
    "text, decoded",
    [
        ("a &amp; b", "a & b"),
        ("&gt; Co reads &lt;", "> Co reads <"),
        ("אָב&#x200E; &#8212; x", "אָב — x"),
        ("&amp;gt; x", "> x"),
        ("&quot;x&quot; AT&T; &m;d", '"x" AT&T; &m;d'),
    ],
)
def test_html_codes_are_decoded_as_the_tools_show_them(text, decoded):
    assert decode_html_codes(text) == decoded == clean_lexicon_text(text)


# ---------------------------------------------------------------------------
# The import
# ---------------------------------------------------------------------------


def test_import_corrects_letters_geresh_and_codes(data_dir):
    entries = _entries(data_dir)
    assert entries["H0235"]["full_definition"] == (
        "H235. azal אָזַל verb go — אֲזַלְנָא Ezra 5:8 & (א׳)"
    )
    assert entries["H7356"]["word"] == "רֶ֫חֶם, רַ֫חַם"
    assert entries["H1007"]["word"] == "בֵּית אָ֫וֶן"


def test_the_text_before_this_step_is_still_available(data_dir):
    before = _entries(data_dir, tidy=False)
    assert before["H7356"]["word"] == "רֶ֫חֶם, רַ֫הַם"
    assert "אֲוַלְנָא&#x200E; Ezra 5:8 &amp; (׳א&#x200E;)" in before["H0235"]["full_definition"]


# ---------------------------------------------------------------------------
# The curated list
# ---------------------------------------------------------------------------


def _letters_and_points(word: str) -> tuple[str, str]:
    signs = unicodedata.normalize("NFKD", word)
    letters = "".join(s for s in signs if "\u05d0" <= s <= "\u05ea")
    # Holem on vav has a code point of its own
    return letters, "".join(s for s in signs if s not in letters).replace("\u05ba", "\u05b9")


def test_corrections_change_one_or_two_letters_and_no_point():
    sheva_added = 0
    for strongs, words in load_bdb_misreadings()["words"].items():
        for stored, corrected in words.items():
            (old, old_points), (new, new_points) = map(_letters_and_points, (stored, corrected))
            assert len(old) == len(new), (strongs, stored)
            assert 1 <= sum(a != b for a, b in zip(old, new)) <= 2, (strongs, stored)
            if new_points != old_points:
                # Final kaf with sheva, read as het
                assert old[-1] == "ח" and new[-1] == "ך", (strongs, stored)
                assert new_points.replace("\u05b0", "") == old_points.replace("\u05b0", "")
                sheva_added += 1
    assert sheva_added


def test_final_letters_stand_only_at_the_end_of_a_corrected_word():
    for words in load_bdb_misreadings()["words"].values():
        for corrected in words.values():
            letters = _letters_and_points(corrected)[0]
            assert not set(letters[:-1]) & set("ךםןףץ"), corrected
            assert letters[-1] not in "כמנצ", corrected


def test_each_key_is_one_word_and_no_word_is_both_corrected_and_kept():
    curated = load_bdb_misreadings()
    for section in ("words", "kept"):
        for strongs, words in curated[section].items():
            assert all(bdb_words(word) == [word] for word in words), strongs
    for strongs, words in curated["kept"].items():
        assert not set(words) & set(curated["words"].get(strongs, {})), strongs


@pytest.mark.parametrize(
    "strongs, word",
    [
        ("H4062", "מַרְהֵבָה"),  # BDB's own reading, against the Masoretic text's dalet
        ("H2561", "חֶמֶר"),
    ],
)
def test_words_that_only_look_misread_are_kept(strongs, word):
    curated = load_bdb_misreadings()
    assert word in curated["kept"][strongs]


# ---------------------------------------------------------------------------
# The repair script
# ---------------------------------------------------------------------------


def _database(path: Path, entries: dict[str, dict]) -> Path:
    conn = sqlite3.connect(path)
    create_schema(conn)
    conn.executemany(
        "INSERT INTO lexicon (strongs, language, word, short_definition, full_definition) "
        "VALUES (?, 'hebrew', ?, 'gloss', ?)",
        [(e["strongs"], e["word"], e["full_definition"]) for e in entries.values()],
    )
    # A Greek row that no repair of the Hebrew may touch
    conn.execute(
        "INSERT INTO lexicon (strongs, language, word, short_definition, full_definition) "
        "VALUES ('G0001', 'greek', 'Α', 'alpha', 'from ׳א &amp; אֲוַלְנָא')"
    )
    conn.commit()
    conn.close()
    return path


STATES = {
    "raw": {"corrections": {}, "word_order": {}, "tidy": False},
    "lettered": {"word_order": {}, "tidy": False},
    "ordered": {"tidy": False},
}


@pytest.fixture
def databases(data_dir, tmp_path) -> dict[str, Path]:
    """A database at each earlier stage, and one freshly built."""
    return {
        name: _database(tmp_path / f"{name}.db", _entries(data_dir, **kwargs))
        for name, kwargs in {**STATES, "fresh": {}}.items()
    }


def _rows(db: Path) -> list[tuple]:
    conn = sqlite3.connect(db)
    rows = conn.execute("SELECT * FROM lexicon ORDER BY strongs").fetchall()
    conn.close()
    return rows


def _execute(db: Path, sql: str) -> None:
    conn = sqlite3.connect(db)
    conn.execute(sql)
    conn.commit()
    conn.close()


def _run(monkeypatch, script, *argv) -> int:
    monkeypatch.setattr("sys.argv", [script.__file__, *map(str, argv)])
    return script.main()


@pytest.mark.parametrize(
    "state, missed",
    [
        ("raw", {"1 of them had not had repair_bdb_hebrew.py",
                 "2 of them had not had repair_bdb_word_order.py"}),
        ("lettered", {"2 of them had not had repair_bdb_word_order.py"}),
        ("ordered", set()),
    ],
)
def test_repair_matches_a_fresh_import_from_every_stage_and_is_idempotent(
    state, missed, databases, data_dir, monkeypatch, capsys
):
    db, fresh = databases[state], _rows(databases["fresh"])
    assert _rows(db) != fresh
    assert _run(monkeypatch, repair, db, "--data-dir", data_dir) == 0
    out = capsys.readouterr().out
    assert "updated 5 rows; 0 already held" in out
    assert _rows(db) == fresh
    assert {line.strip().split(",")[0] for line in out.splitlines() if "had not had" in line} == missed

    assert _run(monkeypatch, repair, db, "--data-dir", data_dir) == 0
    assert "already held them all" in capsys.readouterr().out
    assert _rows(db) == fresh


def test_the_earlier_repairs_lead_up_to_this_one_and_refuse_after_it(
    databases, data_dir, monkeypatch, capsys
):
    db, fresh = databases["raw"], _rows(databases["fresh"])
    for script, state in ((letters_repair, "lettered"), (order_repair, "ordered")):
        assert _run(monkeypatch, script, db, "--data-dir", data_dir) == 0
        assert _rows(db) == _rows(databases[state])
    assert _run(monkeypatch, repair, db, "--data-dir", data_dir) == 0
    capsys.readouterr()
    for script in (letters_repair, order_repair):
        assert _run(monkeypatch, script, db, "--data-dir", data_dir) == 1
        assert "Nothing was changed" in capsys.readouterr().err
        assert _rows(db) == fresh


def test_patch_repairs_a_copy_at_every_stage_with_the_standard_library_only(
    databases, data_dir, tmp_path, monkeypatch
):
    server_dir = tmp_path / "server"
    server_dir.mkdir()
    for state in STATES:
        shutil.copy(databases[state], server_dir)
    patch = server_dir / "patch.gz"
    assert _run(
        monkeypatch, repair, databases["raw"], "--data-dir", data_dir, "--write-patch", patch
    ) == 0
    with gzip.open(patch, "rt", encoding="utf-8") as handle:
        changes = json.load(handle)["update"]
    assert [c["strongs"] for c in changes] == ["H0001", "H0235", "H1007", "H6508", "H7356"]

    script = shutil.copy(Path(repair.__file__), server_dir)
    for state in (*STATES, "raw"):  # the last run is a no-op
        result = subprocess.run(
            [sys.executable, "-I", "-S", script, f"{state}.db", "--apply-patch", "patch.gz"],
            capture_output=True, text=True, cwd=server_dir,
        )
        assert result.returncode == 0, result.stderr
        assert _rows(server_dir / f"{state}.db") == _rows(databases["fresh"])


@pytest.mark.parametrize(
    "sql, message",
    [
        ("UPDATE lexicon SET word = 'edited' WHERE strongs = 'H7356'",
         "H7356: word is not a text this script knows"),
        ("UPDATE lexicon SET word = NULL WHERE strongs = 'H7356'",
         "H7356: word is not a text this script knows"),
        ("UPDATE lexicon SET word = 'אָ֫וֶן בֵּית' WHERE strongs = 'H1007'",
         "H1007: word and full_definition are at different stages of repair"),
        ("DELETE FROM lexicon WHERE strongs = 'H0235'", "H0235: 0 Hebrew lexicon rows, expected 1"),
    ],
)
def test_an_unexpected_row_stops_the_whole_repair(
    sql, message, databases, data_dir, monkeypatch, capsys
):
    db = databases["ordered"]
    _execute(db, sql)
    before = _rows(db)
    assert _run(monkeypatch, repair, db, "--data-dir", data_dir) == 1
    err = capsys.readouterr().err
    assert message in err and "Nothing was changed" in err
    assert _rows(db) == before


def test_repair_refuses_a_source_without_the_listed_words(databases, data_dir, monkeypatch):
    path = bdb_tidy.BDB_MISREADINGS_PATH
    curated = json.loads(path.read_text(encoding="utf-8"))
    curated["kept"]["H0001"] = ["אָח"]
    path.write_text(json.dumps(curated, ensure_ascii=False), encoding="utf-8")
    before = _rows(databases["ordered"])
    with pytest.raises(SystemExit, match="1 listed words are not in"):
        _run(monkeypatch, repair, databases["ordered"], "--data-dir", data_dir)
    assert _rows(databases["ordered"]) == before


def test_repair_refuses_another_scripts_patch(databases, data_dir, tmp_path, monkeypatch):
    patch = tmp_path / "order.gz"
    assert _run(
        monkeypatch, order_repair, databases["lettered"], "--data-dir", data_dir, "--write-patch", patch
    ) == 0
    before = _rows(databases["ordered"])
    with pytest.raises(SystemExit, match="Not a bdb_tidy patch"):
        _run(monkeypatch, repair, databases["ordered"], "--apply-patch", patch)
    assert _rows(databases["ordered"]) == before
