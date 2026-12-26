"""Last corrections to BDB's text: misread letters, the place of geresh, HTML codes.

These come after the word order is restored (bdb_word_order.py), and each works on
the text as that step leaves it:

- Letters the source confuses with a lookalike (he and het, dalet and resh, bet and kaf,
  gimel and nun, zayin and vav, samekh and final mem, het and final kaf with sheva):
  'אֲוַלְנָא' for 'אֲזַלְנָא'. They are listed word by word in bdb_misreadings.json.
- Geresh, the mark of an abbreviation, which the source puts in front of a word that
  stands alone: '׳א' for 'א׳'. bdb_word_order.py has already moved it in phrases.
- HTML codes left in the text: '&amp;' for '&'. The code for a left-to-right mark after
  each Hebrew word is dropped, as clean_lexicon_text in tools.py drops the mark itself.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

from .bdb_word_order import _HEB_TAG, GERESH

BDB_MISREADINGS_PATH = Path(__file__).with_name("bdb_misreadings.json")

# A word, as bdb_misreadings.json keys them: letters, points and marks. Maqqef, geresh,
# colon and the bracket-like U+05C5 stand between words.
_WORD = re.compile("[\u0591-\u05bd\u05bf\u05c1\u05c2\u05c4\u05c7\u05af\u05d0-\u05ea\ufb1d-\ufb4e]+")
# An abbreviation alone in its tag, with any brackets or punctuation around it
_LEADING_GERESH = re.compile(f"^([^{GERESH}\\w\\s]*){GERESH}({_WORD.pattern})([^{GERESH}\\w\\s]*)$")
_DIRECTION_MARKS = re.compile("[\u200e\u200f\u202a-\u202e]")


def load_bdb_misreadings(path: Path | None = None) -> dict:
    with open(path or BDB_MISREADINGS_PATH, encoding="utf-8") as handle:
        return json.load(handle)


def bdb_words(text: str) -> list[str]:
    """The Hebrew words of a run, as bdb_misreadings.json keys them."""
    return _WORD.findall(text)


def move_geresh(run: str) -> str:
    """Put the geresh of an abbreviation that stands alone after it: '(׳א)' to '(א׳)'."""
    text = run.strip()
    moved = _LEADING_GERESH.sub(rf"\1\2{GERESH}\3", text)
    return run if moved == text else run.replace(text, moved)


def tidy_bdb_hebrew(def_html: str, words: dict[str, str]) -> str:
    """An entry's HTML with its listed words corrected and its geresh in place.

    The Hebrew must already be in reading order (restore_word_order).
    """

    def tidy(tag: re.Match) -> str:
        run = _WORD.sub(lambda word: words.get(word[0], word[0]), tag[2])
        return tag[1] + move_geresh(run) + tag[3]

    return _HEB_TAG.sub(tidy, def_html)


def decode_html_codes(text: str) -> str:
    """Text with HTML codes decoded, some of them written twice over, and no direction marks."""
    for _ in range(2):
        text = html.unescape(text)
    return _DIRECTION_MARKS.sub("", text)
