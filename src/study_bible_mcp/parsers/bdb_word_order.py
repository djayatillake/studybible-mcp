"""Put the Hebrew phrases of the BDB source back into reading order.

data/DictBDB.json holds each stretch of Hebrew in one <heb> tag, and has two
faults in most tags of more than one word:

- The words stand as they are printed from left to right, so a phrase reads
  backwards: BDB's "בֵּית אָ֫וֶן" is stored as "אָ֫וֶן בֵּית". Each word by itself is
  right. The mark of abbreviation (geresh, "ב׳") went to the front of its word,
  and the text before and after it was reversed separately.
- Maqqef is stored as a rafe on the letter after it, and the two words are run
  together: "בֶּןזֿוֺחֵת" for "בֶּן־זוֺחֵת".

restore_run() undoes both by rule. The rule was checked against TBESH for the
headwords and against the verses BDB cites for the phrases. Runs that it gets
wrong are listed with their right text in bdb_word_order.json ("runs"), and
runs that the evidence does not settle are listed there as "undecided": those
keep the source's word order. The keys are the source's text after the letter
corrections of bdb_corrections.json, so those have to be applied first.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

BDB_WORD_ORDER_PATH = Path(__file__).resolve().parent / "bdb_word_order.json"

GERESH = "\u05f3"
MAQQEF = "\u05be"
RAFE = "\u05bf"
_CLOSE = "\u05c5"  # the source's sign for a closing bracket in most places

_LETTER = "[\u05d0-\u05ea\ufb1d-\ufb4f]"
_POINTS = "[\u0591-\u05bd\u05bf-\u05c4\u05c7]"  # not maqqef, nor the bracket sign
_HEBREW = re.compile(_LETTER)
_CLUSTER = re.compile(f"{_LETTER}{_POINTS}*")
_STRETCH = re.compile(f"(?:{_LETTER}{_POINTS}*)+{GERESH}?")
_VOWEL = re.compile("[\u05b0-\u05bb\u05c7]|ו\u05bc")
_FULL_VOWEL = re.compile("[\u05b1-\u05bb\u05c7]")
# Sigla for the versions (LXX, Targum, ...), set as superscripts, and the Samaritan
_SIGLUM = re.compile("[ᵐᵑ⅏]")
_GLUED = re.compile(f"^([^{GERESH}]+){GERESH}([^{GERESH}]+)$")

_HEB_TAG = re.compile(r"(<heb>.*?<font class='c3'>)([^<]*)(</font>.*?</heb>)")

_FINALS = str.maketrans("ךםןףץ", "כמנפצ")
_FINAL_FORMS = frozenset("ךםןףץ")

# Short words that are written in full, and names that BDB always abbreviates
_WHOLE_WORDS = frozenset("בית בת עת את כל על אל עד לא כי מה מי זה הוא היא".split())
_SHORT_NAMES = "י|א|יש|ישר|יר|ירו|ירוש|ירושל|מצ|פל|יהו|חזק|לחזק"
_ABBREVIATED_NAME = re.compile(f"ו?[הבכלמ]?(?:{_SHORT_NAMES})|וגו?")

# In unpointed text rafe is a maqqef, except on these letters: BDB prints Sabean in
# Hebrew letters and marks its extra consonants (d, h, t ...) with a line above.
# There only a word that maqqef commonly follows shows that Hebrew is meant.
_SABEAN = frozenset("דזחטעצץת")
_PROCLITIC = re.compile(
    "[ובכלמשה]{0,2}(?:אל|את|אמ|אשר|בנ|בני|בת|גמ|כי|כל|לא|מה|מי|מנ|על|עד|עמ|פנ)"  # no final forms
)


def load_bdb_word_order(path: Path | None = None) -> dict:
    with open(path or BDB_WORD_ORDER_PATH, encoding="utf-8") as handle:
        return json.load(handle)


def _letters(text: str) -> str:
    """The consonants of a text, final forms as the ordinary ones."""
    text = unicodedata.normalize("NFKD", text)
    return re.sub("[^א-ת]", "", text).translate(_FINALS)


# Word order


def _abbreviation(word: str, initial: str) -> int:
    """How much a word looks like an abbreviation: 0 not at all, 2 surely.

    An abbreviated word stops at a consonant without a vowel that is not a final
    form; most stand for the headword and begin with its first letter.
    """
    pieces = _split_at_rafe(word.replace(GERESH, "").replace(",", ""))
    if not pieces:
        return 0
    text = unicodedata.normalize("NFKD", pieces[-1])
    letters = _letters(text)
    if letters in _WHOLE_WORDS or re.search("\u05b4\u05bc?י$", text) and letters.endswith("י"):
        return 0
    if _ABBREVIATED_NAME.fullmatch(letters):
        return 2
    last = [match for match in re.finditer("[א-ת]", text)][-1]
    if last[0] in _FINAL_FORMS or re.search("[\u05b1-\u05bb]", text[last.end():]):
        return 0
    if letters[-1] in "יו" and len(letters) > 2:
        return 0
    if letters[-1] == initial and len(letters) <= 4:
        return 2 if len(letters) <= 3 else 1
    return 1 if len(letters) <= 2 else 0


def _split_at_rafe(word: str) -> list[str]:
    """A stored word cut before each letter with rafe, leaving out pieces without letters."""
    pieces = [""]
    end = 0
    for match in _CLUSTER.finditer(word):
        gap, cluster = word[end:match.start()], match[0]
        end = match.end()
        if RAFE in cluster and _HEBREW.search(pieces[-1]):
            pieces[-1] += gap
            pieces.append(cluster.replace(RAFE, ""))
        else:
            pieces[-1] += gap + cluster
    pieces[-1] += word[end:]
    return [piece for piece in pieces if _HEBREW.search(piece)]


def _with_geresh(words: list[str], initial: str) -> list[str]:
    """Put a stretch's geresh on its abbreviated word: the last one, unless only
    another looks like an abbreviation."""
    places = [i for i, word in enumerate(words) if not _SIGLUM.search(word)] or [len(words) - 1]
    place = places[-1]
    if not _abbreviation(words[place], initial):
        others = [i for i in places if _abbreviation(words[i], initial)]
        if len(others) == 1:
            place = others[0]
    return [word + GERESH if i == place else word for i, word in enumerate(words)]


def _order_item(words: list[str], initial: str) -> list[str]:
    """One item of a list (a run without commas) in reading order."""
    ordered: list[str] = []
    stretch: list[str] = []
    rest = list(words)
    while rest:
        word = rest.pop(0)
        glued = _GLUED.match(word)
        if glued and _HEBREW.search(glued[1]) and _HEBREW.search(glued[2]):
            stretch.append(glued[2])
        elif word.startswith(GERESH) and len(word) > 1:
            glued = None
            word = word[1:]
            if (
                stretch
                and _abbreviation(word, initial)
                and (_SIGLUM.search(stretch[0]) or not _abbreviation(stretch[0], initial))
            ):
                return [*ordered, word + GERESH, *_order_item(rest, initial), *stretch[::-1]]
            stretch.append(word)
        else:
            stretch.append(word)
            continue
        while rest and _SIGLUM.search(rest[0]):
            stretch.append(rest.pop(0))
        ordered += _with_geresh(stretch[::-1], initial)
        if glued:
            ordered.append(glued[1])
        stretch = []
    return ordered + stretch[::-1]


def _order(words: list[str], initial: str) -> list[str]:
    """The words of a run in reading order; a comma marks the last word of an item."""
    if (
        len(words) > 1
        and words[-1] in ("(", ")")
        and not any(_CLOSE in word for word in words)
        and not any(word.startswith("(") and ")" not in word for word in words[:-1])
    ):
        return [*_order(words[:-1], initial), words[-1]]
    items: list[list[str]] = [[]]
    for word in words:
        if word.endswith(",") and len(word) > 1:
            items.append([word[:-1]])
        else:
            items[-1].append(word)
    last_has_comma = not items[0]
    items = [_order_item(item, initial) for item in items if item][::-1]
    for i, item in enumerate(items):
        if i < len(items) - 1 or last_has_comma:
            item[-1] += ","
    return [word for item in items for word in item]


# Maqqef


def _restore_stretch(match: re.Match) -> str:
    """The maqqefs of one unbroken stretch of letters.

    Rafe stays where it is a rafe: BDB prints it where a letter lacks an expected
    dagesh, after a one-letter prefix (הַמְֿבַשְּׁלִים), a qibbuts (חֻשִֿׁם) or a silent
    sheva (אַרְכָֿה), and in Sabean, where it tells two letters apart.
    """
    stretch = match[0]
    if RAFE not in stretch:
        return stretch
    abbreviated = stretch.endswith(GERESH)
    pointed = bool(_VOWEL.search(stretch))
    clusters = _CLUSTER.findall(stretch)
    out: list[str] = []
    start = 0  # where the current word begins
    for i, cluster in enumerate(clusters):
        plain = cluster.replace(RAFE, "")
        before = _letters("".join(clusters[start:i]))
        hebrew = pointed or cluster[0] not in _SABEAN
        if RAFE not in cluster:
            out.append(cluster)
        elif i == 0:
            out.append(MAQQEF + plain if hebrew and len(clusters) > 1 else cluster)
        elif i == len(clusters) - 1 and not abbreviated:
            hebrew = hebrew or _PROCLITIC.fullmatch(before + _letters(plain))
            out.append(plain + MAQQEF if hebrew else cluster)
        elif len(before) == 1 or _ends_open(clusters[i - 1]):
            out.append(cluster)
        elif hebrew or _PROCLITIC.fullmatch(before):
            out.append(MAQQEF + plain)
            start = i
        else:
            out.append(cluster)
    return "".join(out) + (GERESH if abbreviated else "")


def _ends_open(cluster: str) -> bool:
    """Whether a letter with these points cannot end a word: qibbuts, or silent sheva."""
    if "\u05bb" in cluster:
        return True
    return "\u05b0" in cluster and cluster[0] not in "ךת" and not _FULL_VOWEL.search(cluster)


def restore_maqqef(text: str, close_up: bool = True) -> str:
    """Turn each rafe that stands for a maqqef into one.

    A maqqef at the edge of a word belongs between that word and its neighbour,
    which close_up joins to it; that needs the words to be in reading order.
    """
    text = _STRETCH.sub(_restore_stretch, text)
    text = text.replace(f"({RAFE}", f"({MAQQEF}")
    if close_up:
        text = re.sub(f"(?<=[\u05d0-\u05ea\u0591-\u05c7{GERESH}]) {MAQQEF}(?={_LETTER})", MAQQEF, text)
        text = re.sub(f"{MAQQEF} (?=[(\\[]?{_LETTER})", MAQQEF, text)
    return text


# A run, and a whole entry


def headword_initial(html: str) -> str:
    """The first letter of the headword, which most abbreviations in the entry repeat."""
    first = _HEB_TAG.search(html)
    words = [word for word in first[2].split() if _HEBREW.search(word)] if first else []
    return _letters(words[-1])[:1] if words else ""


def restore_run(text: str, initial: str = "", keep_order: bool = False) -> str:
    """One stored run of Hebrew as BDB prints it, by rule."""
    if keep_order:
        return restore_maqqef(text, close_up=False)
    words = text.split()
    if len(words) > 1 or RAFE in text:
        text = " ".join(_order(words, initial))
    return restore_maqqef(text)


def stored_runs(html: str) -> list[str]:
    """The text of every tag of Hebrew, with single spaces."""
    return [" ".join(tag[2].split()) for tag in _HEB_TAG.finditer(html)]


def restore_word_order(html: str, strongs: str, word_order: dict) -> str:
    """An entry's HTML with every tag of Hebrew in reading order and with its maqqefs.

    word_order is the content of bdb_word_order.json. The letters must already be
    corrected (correct_bdb_hebrew), and the HTML must be the source's: restoring a
    text twice would reverse it again.
    """
    initial = headword_initial(html)
    runs = word_order["runs"].get(strongs, {})
    undecided = {item["stored"] for item in word_order["undecided"] if item["strongs"] == strongs}

    def restore(tag: re.Match) -> str:
        stored = " ".join(tag[2].split())
        text = runs.get(stored)
        if text is None:
            text = restore_run(stored, initial, keep_order=stored in undecided)
        if text == stored:
            return tag[0]
        before, after = (re.search(pattern, tag[2])[0] for pattern in (r"^\s*", r"\s*$"))
        return tag[1] + before + text + after + tag[3]

    return _HEB_TAG.sub(restore, html)
