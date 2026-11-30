"""Counterweights: the non-penal atonement reading is always shown with its answer.

Owner's rule (30 Nov 2026): wherever an ANE or theology entry gives Milgrom and
Rillera's purgation reading, or the synthesis notes built on it, a Stott or Owen
penal-substitution note is shown beside it. Where an entry says God forgives by
his own choice, the note ties that forgiveness to the cross.
"""

import json
import re
from pathlib import Path

import pytest

from study_bible_mcp import counterweights
from study_bible_mcp.tools import format_ane_context, format_theology_context

ROOT = Path(__file__).resolve().parent.parent
ANE_DIR = ROOT / "data" / "ane_context"
THEOLOGY_DIRS = [ROOT / "data" / name / "content" for name in ("stott", "owen", "synthesis")]
NON_PENAL_SCHOLARS = re.compile(r"Milgrom|Rillera")
# An entry saying God forgives by his own choice (Rule 2) must be answered from the cross.
FORGIVENESS_BY_CHOICE = re.compile(r"prerogative|by fiat|before any cross", re.I)
CROSS_TEXTS = re.compile(r"Rom(ans)? 3:25|Heb(rews)? 9:15")
SCRIPTURE_REF = re.compile(r"\b\d?\s?[A-Z][a-z]+\.? \d+:\d+")
MAX_NOTE_WORDS = 70


def _ane_entries() -> dict[str, dict]:
    entries = {}
    for path in sorted(ANE_DIR.glob("*.json")):
        for entry in json.loads(path.read_text(encoding="utf-8"))["entries"]:
            entries[entry["id"]] = entry
    return entries


def _theology_entries() -> dict[str, dict]:
    entries = {}
    for directory in THEOLOGY_DIRS:
        for path in sorted(directory.glob("*.json")):
            source = json.loads(path.read_text(encoding="utf-8"))
            for entry in source["entries"]:
                entries[counterweights.theology_key(source["author"], entry["title"])] = entry
    return entries


ANE = _ane_entries()
THEOLOGY = _theology_entries()
DATA = counterweights.load()
ALL_PAIRS = [(f"ane:{key}", cw) for key, cws in DATA["ane"].items() for cw in cws] + [
    (f"theology:{key}", cw) for key, cws in DATA["theology"].items() for cw in cws
]


def test_every_milgrom_or_rillera_entry_is_paired_or_exempt():
    cited = {key for key, entry in ANE.items() if NON_PENAL_SCHOLARS.search(json.dumps(entry))}
    unhandled = sorted(cited - set(DATA["ane"]) - set(DATA["exempt_ane"]))
    assert not unhandled, (
        f"{unhandled} cite Milgrom or Rillera: pair each with a penal-substitution "
        "counterweight in counterweights.json, or exempt it with a reason"
    )


def test_exemptions_give_reasons_and_do_not_overlap_pairings():
    assert not set(DATA["exempt_ane"]) & set(DATA["ane"])
    for key, reason in DATA["exempt_ane"].items():
        assert key in ANE, f"exempt entry {key} does not exist"
        assert len(reason.split()) >= 5, f"exemption for {key} needs a real reason"


def test_paired_entries_exist():
    assert set(DATA["ane"]) <= set(ANE)
    assert set(DATA["theology"]) <= set(THEOLOGY)
    assert all(DATA["ane"].values()) and all(DATA["theology"].values())


@pytest.mark.parametrize("where,cw", ALL_PAIRS, ids=[f"{w}#{i}" for i, (w, _) in enumerate(ALL_PAIRS)])
def test_counterweight_is_an_attributed_penal_substitution_note(where, cw):
    assert cw["reading"] == "penal substitution"
    assert cw["author"] in ("stott", "owen")
    key = counterweights.theology_key(cw["author"], cw["title"])
    assert key in THEOLOGY, f"{where}: no {cw['author']} entry titled {cw['title']!r}"
    assert cw["author"].capitalize() in cw["note"], f"{where}: note must name its author"
    assert SCRIPTURE_REF.search(cw["note"]), f"{where}: note must cite its texts"
    assert len(cw["note"].split()) <= MAX_NOTE_WORDS, f"{where}: note over {MAX_NOTE_WORDS} words"
    assert cw["pull"].startswith("get_theology_context(")


def test_forgiveness_by_choice_is_tied_to_the_cross():
    for key, entry in ANE.items():
        if key in DATA["ane"] and FORGIVENESS_BY_CHOICE.search(json.dumps(entry)):
            notes = " ".join(cw["note"] for cw in DATA["ane"][key])
            assert CROSS_TEXTS.search(notes), f"{key}: note must tie forgiveness to the cross"


def _ane_row(entry_id: str, match_type: str | None = "direct") -> dict:
    entry = ANE[entry_id]
    return {
        "id": entry_id,
        "dimension_label": "Religious Practices",
        "title": entry["title"],
        "summary": entry["summary"],
        "interpretive_significance": entry.get("interpretive_significance", ""),
        "key_references": json.dumps(entry.get("key_references", [])),
        "scholarly_sources": json.dumps(entry.get("scholarly_sources", [])),
        "match_type": match_type,
    }


@pytest.mark.parametrize("detail_level", ["brief", "standard", "full"])
@pytest.mark.parametrize("match_type", ["direct", "broad", None])
def test_ane_output_shows_the_counterweight_beside_the_entry(detail_level, match_type):
    entry_id = next(iter(DATA["ane"]))
    out = format_ane_context([_ane_row(entry_id, match_type)], detail_level=detail_level)
    note = DATA["ane"][entry_id][0]["note"]
    assert note in out
    # Beside the entry: before the separator that ends its dimension group.
    assert out.index(note) < out.index("\n---")
    assert out.count(counterweights.REPORT_BOTH) == 1


def test_unpaired_ane_entry_gets_no_counterweight():
    unpaired = next(key for key in ANE if key not in DATA["ane"])
    out = format_ane_context([_ane_row(unpaired)], detail_level="full")
    assert "Counterweight" not in out
    assert counterweights.REPORT_BOTH not in out


def test_theology_output_shows_the_counterweight_beside_the_entry():
    key = next(iter(DATA["theology"]))
    author, title = key.split("|", 1)
    entry = THEOLOGY[key]
    row = {
        "title": title,
        "source_author": author,
        "source_work": "Synthesis note",
        "content_summary": entry["content_summary"],
    }
    out = format_theology_context([row])
    note = DATA["theology"][key][0]["note"]
    assert note in out
    assert out.index(note) < out.index("\n---")
    assert out.count(counterweights.REPORT_BOTH) == 1
