"""Counterweights: the other side of a contested reading, shown beside it.

The owner's rule (30 Nov 2026): wherever the study shows the non-penal reading of
atonement (Milgrom and Rillera's purgation reading of the Levitical cult, and the
synthesis notes built on it), a penal-substitution counterweight (Stott, Owen) is
shown right beside it. A reader is then never left with "Christ was not punished
for sin" as a settled conclusion. Where an entry says God forgives by his own
choice, the counterweight ties that forgiveness to the cross it looked forward to
(Rom 3:25-26; Heb 9:15).

The pairings live in ``counterweights.json``, shipped with the code. The ANE and
theology formatters attach them when they render an entry, so every caller of
get_ane_context and get_theology_context gets both sides in the same result, at
every detail level, without a database change. tests/test_counterweights.py
fails when an ANE entry citing Milgrom or Rillera is neither paired nor listed as
exempt with a reason, so new content cannot skip the rule.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

COUNTERWEIGHTS_PATH = Path(__file__).with_name("counterweights.json")

# Shown once, after the last counterweight in a result.
REPORT_BOTH = (
    "*Counterweights are attached by the study's editorial rule: report both "
    "readings, each attributed to its holders. Neither is the study's settled "
    "conclusion.*"
)


@lru_cache(maxsize=1)
def load() -> dict:
    """The pairings file: {"ane": {id: [...]}, "theology": {"author|title": [...]}, ...}."""
    return json.loads(COUNTERWEIGHTS_PATH.read_text(encoding="utf-8"))


def for_ane(entry_id: str | None) -> list[dict]:
    """The counterweights paired with an ANE entry, in display order."""
    if not entry_id:
        return []
    return load()["ane"].get(entry_id, [])


def theology_key(author: str | None, title: str | None) -> str:
    return f"{(author or '').strip().lower()}|{(title or '').strip()}"


def for_theology(author: str | None, title: str | None) -> list[dict]:
    """The counterweights paired with a theology entry (keyed by author and title)."""
    if not author or not title:
        return []
    return load()["theology"].get(theology_key(author, title), [])


def render(counterweights: list[dict]) -> list[str]:
    """Markdown lines for an entry's counterweights (empty when it has none)."""
    lines: list[str] = []
    for cw in counterweights:
        lines.append(
            f"> **Counterweight — {cw['reading']}.** {cw['note']} "
            f"*({cw['source']}. Full entry: `{cw['pull']}`.)*"
        )
        lines.append("")
    return lines
