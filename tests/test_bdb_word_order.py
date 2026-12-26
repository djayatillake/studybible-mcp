"""BDB's Hebrew phrases: stored back to front and with rafe for maqqef, restored on import."""

from __future__ import annotations

import gzip
import json
import re
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

import scripts.repair_bdb_hebrew as letters_repair
import scripts.repair_bdb_word_order as repair
import study_bible_mcp.parsers.bdb_word_order as bdb_word_order
import study_bible_mcp.parsers.lexicon as lexicon
import study_bible_mcp.server as server
from study_bible_mcp.database import StudyBibleDB, create_schema
from study_bible_mcp.parsers.bdb_word_order import (
    GERESH,
    MAQQEF,
    RAFE,
    load_bdb_word_order,
    restore_run,
    restore_word_order,
    stored_runs,
)
from study_bible_mcp.parsers.lexicon import (
    bdb_stored_runs,
    load_bdb_corrections,
    parse_bdb_lexicon,
)


def _heb(text: str) -> str:
    return f'<heb><ref0 class="word" entry="{text}"><font class=\'c3\'>{text}</font></ref0></heb>&#x200E;'


# Parts of real entries, as data/DictBDB.json has them.
SOURCE = [
    {"top": "H1", "def": f"<div><p><b>H1. ab</b></p><p> {_heb('אָב')} <b>noun masculine</b> "
     f"<b>father</b>; suffix {_heb('אָבִי')} Gen 19:34</p></div>"},
    # An exception to the rule: the cited verse has the abbreviated word first.
    {"top": "H6", "def": f"<div><p><b>H6. abad</b></p><p> {_heb('אָבַד')} <b>verb</b> <b>perish</b>; "
     f"{_heb('׳א חָסִיד מִןהָֿאָרֶץ')} Micah 7:2</p></div>"},
    # Undecided.
    {"top": "H87", "def": f"<div><p><b>H87. Abram</b></p><p> {_heb('אַבְרָם')} <b>proper name</b>, "
     f"{_heb('אברם ֯ רום')}</p></div>"},
    {"top": "H1007", "def": "<div><p><b>H1007. Beyth</b></p><p> 'Aven "
     f"{_heb('אָ֫וֶן בֵּית')} <b>proper name, of a location</b>; 1Sam 13:5 {_heb('׳בֵּיתאֿ')}</p></div>"},
    # The letters are misread too: he for het.
    {"top": "H1132", "def": f"<div><p><b>H1132. Ben</b></p><p>-zocheth {_heb('בֶּןזֿוֺהֵת')} "
     "<b>proper name, masculine</b> <b>one of tribe of Judah</b>, 1Chr 4:20 "
     f"{_heb('וּבֶןוֿוֺהֵת זוֺהֵת יִשְׂעִי וּבְנֵי')}.</p></div>"},
    {"top": "H4956", "def": "<div><p><b>H4956. Misrephoth</b></p><p> Mayim "
     f"{_heb('מַיִם מִשְׂרְפוֺת')} <b>proper name, of a location</b> Josh 11:8</p></div>"},
    # Only misread letters: mem with dagesh for pe.
    {"top": "H6508", "def": f"<div><p><b>H6508. pardes</b></p><p> {_heb('מַּרְדֵּס')} "
     "<b>noun [masculine]</b> <b>preserve, park</b></p></div>"},
]
WORD_ORDER_ROWS = ["H0006", "H1007", "H1132", "H4956"]


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """The source above, with both curated lists cut down to what it holds."""
    path = tmp_path / "data"
    path.mkdir()
    source = path / "DictBDB.json"
    source.write_text(json.dumps(SOURCE, ensure_ascii=False), encoding="utf-8")

    html = {entry["top"][1:].zfill(4): entry["def"] for entry in SOURCE}
    corrections = {
        strongs: {
            stored: new for stored, new in words.items()
            if stored in lexicon.HEBREW_WORD.findall(html[strongs[1:]])
        }
        for strongs, words in load_bdb_corrections()["corrections"].items() if strongs[1:] in html
    }
    letters = {"corrections": {s: w for s, w in corrections.items() if w}, "undecided": []}
    letters_path = tmp_path / "bdb_corrections.json"
    letters_path.write_text(json.dumps(letters, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(lexicon, "BDB_CORRECTIONS_PATH", letters_path)

    present = bdb_stored_runs(source)
    full = load_bdb_word_order()
    runs = {
        strongs: {stored: text for stored, text in listed.items() if (strongs, stored) in present}
        for strongs, listed in full["runs"].items()
    }
    subset = {
        "runs": {strongs: listed for strongs, listed in runs.items() if listed},
        "undecided": [i for i in full["undecided"] if (i["strongs"], i["stored"]) in present],
    }
    assert subset["runs"].keys() >= {"H0006"} and [i["strongs"] for i in subset["undecided"]] == ["H0087"]
    order_path = tmp_path / "bdb_word_order.json"
    order_path.write_text(json.dumps(subset, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(bdb_word_order, "BDB_WORD_ORDER_PATH", order_path)
    return path


def _entries(data_dir: Path, **kwargs) -> dict[str, dict]:
    return {e["strongs"]: e for e in parse_bdb_lexicon(data_dir / "DictBDB.json", tidy=False, **kwargs)}


# ---------------------------------------------------------------------------
# The rule
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "stored, initial, restored",
    [
        # Words of a phrase
        ("אָ֫וֶן בֵּית", "ב", "בֵּית אָ֫וֶן"),
        ("מַיִם מִשְׂרְפוֺת", "מ", "מִשְׂרְפוֺת מַיִם"),
        # A list: the comma stays with the word it follows
        ("אַל לֹא,", "א", "לֹא, אַל"),
        ("אבותיו אבותם,", "א", "אבותם, אבותיו"),
        # Abbreviations: the geresh goes from the front of its word to the end
        ("׳א מַיִם", "א", "א׳ מַיִם"),
        ("א ׳נְאֻם ׳י", "א", "נְאֻם א׳ י׳"),
        ("הָר ׳הַחֹדֶשׁ הָרִאשֹׁן,", "א", "הָרִאשֹׁן, הַחֹדֶשׁ הָר׳"),
        ("ת ׳גַּם שׁ ׳גַּם", "א", "גַּם ת׳ גַּם שׁ׳"),
        # Sigla of the versions stay behind what they witness to
        ("ᵐ5 ׳יְהוֺ,", "י", "יְהוֺ׳, ᵐ5"),
        ("ᵐ5 ׳ד הַקָּדִים", "ד", "ד׳ הַקָּדִים ᵐ5"),
        # Maqqef inside a word, with and without points, and beside a geresh
        ("בֶּןזֿוֺחֵת", "ב", "בֶּן־זוֺחֵת"),
        ("׳בֵּיתאֿ", "ב", "בֵּית־א׳"),
        ("הָא ׳פָּֽצְתָה אֶתפִּֿיהָ", "א", "פָּֽצְתָה הָא׳ אֶת־פִּיהָ"),
        ("צ ׳הִֶין ׳אַבְנֵיצֿ, ׳מאֹזְנֵיצֿ,", "א", "מאֹזְנֵי־צ׳, אַבְנֵי־צ׳, הִֶין צ׳"),
        # Maqqef at the edge of a word that is quoted by itself
        ("כָּלֿ", "א", "כָּל־"),
        ("דָּֿ֑ם", "א", "־דָּ֑ם"),
    ],
)
def test_a_stored_run_is_put_in_reading_order_with_its_maqqefs(stored, initial, restored):
    assert restore_run(stored, initial) == restored


@pytest.mark.parametrize("word", ["אָב", "מִשְׁפָּחָה", "בראשׁית", "יְרוּשָׁלַ֫͏ִם", "אָב,", "(אָב)", "בֶּן־אָדָם", "׳א"])
def test_a_single_word_is_left_alone(word):
    """That includes the place of its geresh, which the source has in front."""
    assert restore_run(word, "א") == word


@pytest.mark.parametrize(
    "word",
    [
        "וְאֻכָֿל",  # after a qibbuts: a letter without the dagesh one would expect
        "אַרְכָֿה",  # after a silent sheva
        "אחֿר",  # Sabean, where the line tells two consonants apart
        "ארחֿ",
        "יתֿעאל",
    ],
)
def test_a_genuine_rafe_stays(word):
    assert restore_run(word, "א") == word


def test_an_undecided_run_keeps_its_order_but_not_a_rafe_for_maqqef():
    assert restore_run("אברם ֯ רום", "א", keep_order=True) == "אברם ֯ רום"
    assert restore_run("אָב בֶּןזֿוֺחֵת", "א", keep_order=True) == "אָב בֶּן־זוֺחֵת"


def test_only_the_text_of_the_hebrew_tags_changes():
    html = f"<p>a b, {_heb('אָ֫וֶן בֵּית')} c <i>d</i> {_heb('אָב')}</p>"
    restored = restore_word_order(html, "H9999", {"runs": {}, "undecided": []})
    assert stored_runs(restored) == ["בֵּית אָ֫וֶן", "אָב"]
    assert restored.replace(">בֵּית אָ֫וֶן<", ">אָ֫וֶן בֵּית<") == html


# ---------------------------------------------------------------------------
# The import
# ---------------------------------------------------------------------------


def test_import_restores_headwords_and_phrases(data_dir):
    entries = _entries(data_dir)
    assert {s: e["word"] for s, e in entries.items()} == {
        "H0001": "אָב",
        "H0006": "אָבַד",
        "H0087": "אַבְרָם",
        "H1007": "בֵּית אָ֫וֶן",
        "H1132": "בֶּן־זוֺחֵת",
        "H4956": "מִשְׂרְפוֺת מַיִם",
        "H6508": "פַּרְדֵּס",
    }
    assert "בֵּית־א׳" in entries["H1007"]["full_definition"]
    assert "וּבְנֵי יִשְׂעִי זוֺחֵת וּבֶן־" in entries["H1132"]["full_definition"]


def test_import_follows_the_list_of_exceptions(data_dir):
    stored = "׳א חָסִיד מִןהָֿאָרֶץ"
    assert "א׳ חָסִיד מִן־הָאָרֶץ" in _entries(data_dir)["H0006"]["full_definition"]
    assert restore_run(stored, "א") != "א׳ חָסִיד מִן־הָאָרֶץ"  # the rule alone gets it wrong


def test_import_leaves_undecided_runs_and_single_words_as_stored(data_dir):
    entries, stored = _entries(data_dir), _entries(data_dir, word_order={})
    changed = [s for s in entries if entries[s] != stored[s]]
    assert changed == WORD_ORDER_ROWS


def test_the_source_order_is_still_available(data_dir):
    source = _entries(data_dir, corrections={}, word_order={})
    assert source["H1007"]["word"] == "אָ֫וֶן בֵּית"
    assert source["H1132"]["word"] == "בֶּןזֿוֺהֵת"
    assert _entries(data_dir, word_order={})["H1132"]["word"] == "בֶּןזֿוֺחֵת"


# ---------------------------------------------------------------------------
# The curated list
# ---------------------------------------------------------------------------


def _signs(text: str) -> list[str]:
    """What an exception must not change: everything but spaces, maqqefs and their rafes."""
    return sorted(re.sub(f"[\\s{MAQQEF}{RAFE}]", "", text))


def test_exceptions_only_reorder_and_never_change_a_letter_or_point():
    word_order = load_bdb_word_order()
    assert word_order["runs"] and word_order["undecided"]
    for strongs, runs in word_order["runs"].items():
        assert re.fullmatch(r"H\d{4}[A-Z]?", strongs)
        for stored, restored in runs.items():
            assert stored == " ".join(stored.split()), (strongs, stored)
            assert restored == " ".join(restored.split()), (strongs, restored)
            assert _signs(stored) == _signs(restored), (strongs, stored)
            assert not re.search(f"(^|[ (]){GERESH}", restored), (strongs, restored)


def test_exceptions_keep_a_rafe_on_he_without_mappiq():
    """BDB marks a suffix without mappiq so; the rule would take it for a maqqef."""
    runs = load_bdb_word_order()["runs"]
    for strongs, word in (
        ("H0585", "אַנְחָתָהֿ"),  # Isa 21:2, "suffix with Raphe"
        ("H1997", "הֲמוֺנָהֿ"),  # a headword
        ("H5728", "עֲדֶ֫נָֿה"),  # a headword; BDB notes the reading with dagesh beside it
        ("H8587", "תַּעֲלֻמָּהֿ"),  # a headword, "with הֿ"
    ):
        assert runs[strongs][word] == word
        assert MAQQEF in restore_run(word)


def test_exceptions_join_a_maqqef_at_the_end_of_a_printed_line_to_the_next_line():
    """The source reverses each printed line by itself, so such a run is not simply reversed."""
    runs = load_bdb_word_order()["runs"]
    for strongs, stored, restored in (
        ("H1401", "גִּבָּרֵיֿ חַיִל", "גִּבָּרֵי־חַיִל"),  # Dan 3:20
        ("H4994", "הִפָּרֶדֿ מֵעָלַי נָא", "הִפָּרֶד־נָא מֵעָלַי"),  # Gen 13:9
        ("H8478", "כָּלֿ תַּחַת הַשָּׁמַיִם", "תַּחַת כָּל־הַשָּׁמַיִם"),  # Gen 7:19
    ):
        assert runs[strongs][stored] == restored


def test_undecided_runs_are_explained_and_not_also_decided():
    word_order = load_bdb_word_order()
    keys = [(item["strongs"], item["stored"]) for item in word_order["undecided"]]
    assert len(keys) == len(set(keys))
    for item in word_order["undecided"]:
        assert item["note"]
        assert item["stored"] not in word_order["runs"].get(item["strongs"], {})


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
        "VALUES ('G0001', 'greek', 'Α', 'alpha', 'from אָ֫וֶן בֵּית')"
    )
    conn.commit()
    conn.close()
    return path


@pytest.fixture
def raw_db(data_dir, tmp_path):
    """Imported before either fault was known."""
    return _database(tmp_path / "raw.db", _entries(data_dir, corrections={}, word_order={}))


@pytest.fixture
def lettered_db(data_dir, tmp_path):
    """As repair_bdb_hebrew.py leaves a database: right letters, the source's word order."""
    return _database(tmp_path / "lettered.db", _entries(data_dir, word_order={}))


@pytest.fixture
def fresh(data_dir, tmp_path) -> list[tuple]:
    return _rows(_database(tmp_path / "fresh.db", _entries(data_dir)))


def _rows(db: Path) -> list[tuple]:
    conn = sqlite3.connect(db)
    rows = conn.execute("SELECT * FROM lexicon ORDER BY strongs").fetchall()
    conn.close()
    return rows


def _execute(db: Path, sql: str, *values) -> None:
    conn = sqlite3.connect(db)
    conn.execute(sql, values)
    conn.commit()
    conn.close()


def _run(monkeypatch, script, *argv) -> int:
    monkeypatch.setattr("sys.argv", [script.__file__, *map(str, argv)])
    return script.main()


@pytest.mark.parametrize(
    "state, updated, letters",
    [
        ("raw_db", 5, "2 of them still had misread letters, which were corrected too"),
        ("lettered_db", 4, "repair_bdb_hebrew.py had already corrected the misread letters"),
    ],
)
def test_repair_matches_a_fresh_import_from_either_state_and_is_idempotent(
    state, updated, letters, request, fresh, data_dir, monkeypatch, capsys
):
    db = request.getfixturevalue(state)
    assert _run(monkeypatch, repair, db, "--data-dir", data_dir) == 0
    out = capsys.readouterr().out
    assert "4 BDB entries with word order or maqqef to restore, 1 with misread letters only" in out
    assert f"updated {updated} rows" in out
    assert letters in out
    assert _rows(db) == fresh

    assert _run(monkeypatch, repair, db, "--data-dir", data_dir) == 0
    assert "already held them all" in capsys.readouterr().out
    assert _rows(db) == fresh


def test_the_letters_repair_works_before_this_one_and_refuses_after_it(
    raw_db, lettered_db, fresh, data_dir, monkeypatch, capsys
):
    assert _run(monkeypatch, letters_repair, raw_db, "--data-dir", data_dir) == 0
    assert _rows(raw_db) == _rows(lettered_db)
    assert _run(monkeypatch, repair, raw_db, "--data-dir", data_dir) == 0
    assert _rows(raw_db) == fresh
    assert _run(monkeypatch, letters_repair, raw_db, "--data-dir", data_dir) == 1
    assert "Nothing was changed" in capsys.readouterr().err
    assert _rows(raw_db) == fresh


def test_patch_repairs_a_copy_in_either_state_with_the_standard_library_only(
    raw_db, lettered_db, fresh, data_dir, tmp_path, monkeypatch
):
    server_dir = tmp_path / "server"
    server_dir.mkdir()
    for db in (raw_db, lettered_db):
        shutil.copy(db, server_dir / db.name)
    patch = server_dir / "patch.gz"
    assert _run(monkeypatch, repair, raw_db, "--data-dir", data_dir, "--write-patch", patch) == 0
    with gzip.open(patch, "rt", encoding="utf-8") as handle:
        changes = json.load(handle)["update"]
    assert [change["strongs"] for change in changes] == [*WORD_ORDER_ROWS, "H6508"]

    script = shutil.copy(Path(repair.__file__), server_dir / "repair_bdb_word_order.py")
    for name in ("raw.db", "lettered.db", "raw.db"):  # the last run is a no-op
        result = subprocess.run(
            [sys.executable, "-I", "-S", script, name, "--apply-patch", "patch.gz"],
            capture_output=True, text=True, cwd=server_dir,
        )
        assert result.returncode == 0, result.stderr
        assert _rows(server_dir / name) == fresh


@pytest.mark.parametrize(
    "sql, message",
    [
        ("UPDATE lexicon SET word = 'edited' WHERE strongs = 'H4956'",
         "H4956: word is not a text this script knows"),
        ("UPDATE lexicon SET word = 'בֵּית אָ֫וֶן' WHERE strongs = 'H1007'",
         "H1007: word and full_definition are at different stages of repair"),
        ("DELETE FROM lexicon WHERE strongs = 'H6508'", "H6508: 0 Hebrew lexicon rows, expected 1"),
    ],
)
def test_an_unexpected_row_stops_the_whole_repair(
    sql, message, raw_db, data_dir, monkeypatch, capsys
):
    _execute(raw_db, sql)
    before = _rows(raw_db)
    assert _run(monkeypatch, repair, raw_db, "--data-dir", data_dir) == 1
    err = capsys.readouterr().err
    assert message in err and "Nothing was changed" in err
    assert _rows(raw_db) == before


def test_repair_refuses_a_source_without_the_listed_runs(raw_db, data_dir, monkeypatch):
    path = bdb_word_order.BDB_WORD_ORDER_PATH
    curated = json.loads(path.read_text(encoding="utf-8"))
    curated["runs"]["H0006"]["אָב אֵם"] = "אֵם אָב"
    path.write_text(json.dumps(curated, ensure_ascii=False), encoding="utf-8")
    before = _rows(raw_db)
    with pytest.raises(SystemExit, match="1 listed runs are not in"):
        _run(monkeypatch, repair, raw_db, "--data-dir", data_dir)
    assert _rows(raw_db) == before


def test_repair_refuses_another_scripts_patch(raw_db, data_dir, tmp_path, monkeypatch):
    patch = tmp_path / "letters.gz"
    copy = shutil.copy(raw_db, tmp_path / "copy.db")
    assert _run(monkeypatch, letters_repair, copy, "--data-dir", data_dir, "--write-patch", patch) == 0
    before = _rows(raw_db)
    with pytest.raises(SystemExit, match="Not a bdb_word_order patch"):
        _run(monkeypatch, repair, raw_db, "--apply-patch", patch)
    assert _rows(raw_db) == before


async def test_word_study_shows_the_restored_headword(raw_db, data_dir, monkeypatch):
    assert _run(monkeypatch, repair, raw_db, "--data-dir", data_dir) == 0
    database = StudyBibleDB(raw_db)
    await database.connect()
    monkeypatch.setattr(server, "db", database)
    try:
        study = (await server.handle_word_study({"strongs": "H1007"}))[0].text
        assert "בֵּית אָ֫וֶן" in study
        assert "אָ֫וֶן בֵּית" not in study
    finally:
        await database.close()
