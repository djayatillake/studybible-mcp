# Study Bible MCP - Release Notes

---

## Downloading the database no longer breaks live repairs

`/download/study_bible.db` opened and closed the server's own database file for
each request. On Linux and macOS that drops every SQLite lock the server holds on
it, so the next outside process to use the database deleted the `-wal` and `-shm`
files the server was still using. After a repair patch on 26 December 2026, some
lookups failed with "database disk image is malformed" until a restart. The file
itself was never damaged.

- The server now opens the file for downloads once and never closes it
  (`database_download.py`). It needs no extra disk space.
- The link, the licence notice and resuming a broken-off download work as before.
  A request for several ranges at once now gets the whole file.
- Still true: a download leaves out changes that are only in the `-wal` file.
- The deploy guide said a patch needs no restart. It now says when one is needed.

---

## BDB's text: misread letters, geresh and HTML codes

Three more faults of the BDB source file are put right on import, after the two
below (`parsers/bdb_tidy.py`).

- **Letters.** The source confuses letters that look alike: he and het, dalet and
  resh, bet and kaf, gimel and nun, zayin and vav, samekh and final mem, and het
  for final kaf with sheva. H0235 quoted Ezra 5:8 as אֲוַלְנָא for אֲזַלְנָא. Words were
  found by changing one or two letters to get a word of a verse the entry
  cites, and each was read in its context. 1,135 words in 789 entries are
  corrected (1,161 places, one of them in a headword, H7356 רַ֫חַם), and 297 that
  only look misread are listed as kept, such as Kethiv readings, variant
  spellings and emendations. Both lists are in `parsers/bdb_misreadings.json`.
- **Geresh.** 5,200 abbreviations that stand alone had the mark in front: ׳א is now
  א׳. The 58 runs that still have one in front are phrases or double
  abbreviations; 47 of them are on the undecided list of the word order.
- **HTML codes.** Definitions held about 112,000 codes, nearly all `&#x200E;` after
  a Hebrew word, which is dropped; `&amp;`, `&#8212;` and the like are decoded. The
  tools already did this when showing an entry, so what readers see does not
  change. One code is broken in the source and stays (H6767 `&m;d`).

Not covered: misread words that no cited verse has in a similar form, which
includes many dictionary forms and cognates; and vowel points, which stay as the
source has them even where one has slipped to the next letter.

`scripts/repair_bdb_tidy.py` updates an existing database's 8,055 rows from the
source file or from a patch applied with the standard library. It accepts a
database before or after either of the two repairs below and makes their changes
too where they are missing, so it is the only one an old database needs. It
refuses, changing nothing, if a row holds anything else; the two earlier scripts
refuse a database after it. The code and the database can be deployed in either
order. Restart the server after patching a live database.

---

## BDB's Hebrew: word order and maqqef restored

`word_study` headed H1007 (Beth-aven) as אָ֫וֶן בֵּית for בֵּית אָ֫וֶן, and H1132 as
בֶּןזֿוֺחֵת for בֶּן־זוֺחֵת. Both faults are in the BDB source file, not added by the
import: it stores the words of a phrase as they are printed from left to right,
and maqqef as a rafe on the next letter with the two words run together.

- Not every run is simply reversed. Lists keep their commas, sigla of the
  versions keep their place, an abbreviation mark (ב׳) splits a run into
  stretches that were reversed separately, and so does a line break after a
  maqqef. The import undoes this by rule, and by a list of exceptions.
- Of the 33,332 runs with a space or a rafe, 32,062 follow the rule, 1,162 were
  set one by one, and 108 (104 distinct) are undecided and keep the source's
  order. Where BDB cites a verse with exactly a run's words side by side, 23,044
  of 23,304 now have the verse's order; the other 260 were read and left, mostly as
  BDB's own phrasing. About 1,600 runs rest on the rule alone, unchecked by a verse.
- 442 of the 487 headwords with a space or a maqqef agree with TBESH, up from
  16. The others differ in spelling, or give a second form.
- 278 rafes that are not maqqefs stay: on letters without the dagesh or mappiq
  one would expect (H1997 הֲמוֺנָהֿ), and in Sabean words. No letter or vowel point
  changes.
- Exceptions and undecided runs are curated in `parsers/bdb_word_order.json`.

`word_study` also finds these entries by their Hebrew now: בֵּית אָוֶן gave H0205
(אָוֶן), and gives H1007.

`scripts/repair_bdb_word_order.py` updates an existing database's 5,494 rows
(482 headwords, 5,494 definitions) from the source file or from a patch applied
with the standard library. It accepts a database with or without the letter
corrections below and makes those too where they are missing (5,703 rows in
all). It refuses, changing nothing, if a row holds anything else. Run
`repair_bdb_hebrew.py` before it or not at all: afterwards that script refuses.

---

## BDB's Hebrew: pe with dagesh restored

`word_study` headed H6440 (face) as מָּנֶה for פָּנֶה, H6508 as מַּרְדֵּס for פַּרְדֵּס and
H8312 as שַׂרְעַמִּים for שַׂרְעַפִּים, and the Hebrew quoted inside BDB's definitions had
the same fault. The import was faithful: the BDB source file itself has
pe+dagesh as mem+dagesh throughout, and no pe+dagesh anywhere.

- Genuine mem+dagesh is common, so the letters were not swapped wholesale. Each
  word was decided on its own evidence: the verse BDB cites beside it, the other
  verses of its entry, the words tagged with the same Strong's number, TBESH's
  lemma, and otherwise its context. Of the 6,781 letters, 4,083 are pe, 2,675
  stay mem, and 23 are another letter (ס, ק, ט, שׁ, כ, ב) or a stray mark.
- 20 headwords had another letter misread as well or instead (H0324's yod as
  resh, H7304 רָוַח as רָרַח). Each was checked against TBESH and the entry's own
  text. BDB's vowels are left as the source has them, and so, in this change,
  are word order and maqqef.
- The corrections are curated in `parsers/bdb_corrections.json` (3,718 words in
  1,526 entries), and the import applies them. Three words are listed there as
  undecided and left alone: H0665 `׳מּ`, H5481 `סִימְלאסמּוֺן` and H7518 `סִמְּךָ`.

`scripts/repair_bdb_hebrew.py` updates an existing database's 1,526 rows (450
headwords, 1,526 definitions) from the source file or from a patch applied with
the standard library; it refuses, changing nothing, if a row holds anything but
the source's text or the corrected text. The code and the database can be
deployed in either order.

---

## ANE entries mapped to the chapters each book cites

`get_ane_context(reference=...)` ranks entries by the chapters they are
mapped to. Twenty-one entries listed several books with one chapter range,
and the import copied that range to every book: the temple-as-cosmos entry,
written for Exodus 25-40, was also mapped to 1 Kings 25-40 (a chapter past
the book's end), Ezekiel 25-40 and Revelation 25-40. It came up for Revelation
25 and not for Revelation 21, which it cites. Likewise Genesis 20 drew the
Sabbath and sacrifice-as-feeding entries, and Jude drew nothing for the
Watchers.

- Each book of those entries now has its own ranges, taken from the entry's
  key references, with the original range kept for the book it was written
  for (Leviticus 1-27, 2 Kings 1-25 and Deuteronomy 1-34 in the three
  ambiguous cases). The temple entry now comes up for 1 Kings 6, Ezekiel 40
  and Revelation 21; Isaiah 44 draws the idol-manufacture entry, Exodus 20
  the divine-rest entry, and Jude 6 the Watchers entry.
- Nahum was coded `Nah` in one entry, so Nahum queries never matched it; it is
  now `Nam`, the code references parse to.
- The import refuses an entry that gives one chapter range for several books.
- 2 Chronicles stays listed in the high-places entry without a chapter, so it
  surfaces for 2 Chronicles only once the entry cites a 2 Chronicles verse.

`scripts/repair_ane_book_mappings.py` swaps an existing database's
`ane_book_mappings` rows (478) for the corrected ones (492), from the data
files or from a patch applied with the standard library; it refuses, changing
nothing, unless the table holds the old import's rows or the corrected ones.
The code and the database can be deployed in either order.

---

## ACAI annotations moved to the entities they describe

`lookup_name` showed some ACAI annotations on the wrong person or place. The
annotations are ACAI's own; the build now attaches them correctly, from
curated corrections in `graph_curated.json` ("acai"), each recording the value
it replaces and why, so the build stops if ACAI changes them.

- **Ramah.** ACAI's Ramahs of Benjamin, Asher and Naphtali carried each
  other's labels and descriptions: Benjamin's Ramah (Judges 4:5, Jeremiah
  31:15, Matthew 2:18) was "a town in the territory of Simeon". Each now has
  the label and description ACAI gives that town elsewhere.
- **Also known as.** The patriarch Judah is no longer "also known as" David,
  nor Jehoiakim as Zedekiah: both came from English renderings (ESV 2 Chr
  25:28 "city of David", Jer 27:1 "Zedekiah") that TIPNR lists under them.
- **Roles.** The priest John of Acts 4:6 and Peter's father John are no longer
  "Disciple", and Aiah no longer has his daughter Rizpah's roles
  ("Concubine").

`scripts/repair_acai_corrections.py` updates those fields of an existing
database (12 fields in 9 rows), from the sources or from a patch applied with
the standard library; it refuses, changing nothing, unless each row holds the
source value or the corrected one. The code and the database can be deployed
in either order.

---

## Torah Weave 1.1

`get_torah_weave` now reads version 1.1 of Moshe Kline's dataset, pinned by
SHA-256; the import fails on any other file. Version 1.0's cell maps skipped
verses in fourteen units, so 325 verses (Genesis 44:1-17, Leviticus 19:11-19,
Numbers 1:20-47 and 2:1-34 among them) were in a unit but in no cell, and had
no partners. Version 1.1 fills the maps of twelve units (68 cells added, one
removed, ten redrawn) and corrects five units' verse ranges. Every Torah verse
now has a cell except Deuteronomy 5:30-33 (unit 76) and Exodus 20:23-26, which
no unit includes. Kline still numbers verses like the Hebrew Bible; the tool
still takes and shows English numbers.

`scripts/repair_torah_weave.py` swaps an existing database's Torah Weave rows
(86 units, 952 cells) for the 1.1 rows (86 units, 1,019 cells), from the
shipped file or from a patch applied with the standard library. It refuses,
changing nothing, unless the tables hold exactly the 1.0 rows or already the
1.1 rows. The schema is unchanged, so the code and the database can be
deployed in either order.

---

## Editorial corrections to curated content

The owner's editorial review of the curated data. Wording is attributed and
calibrated; arguments stay with their authors.

- **HLT hidden.** `get_textual_variant` no longer prints the Heiser Literal
  Translation's renderings and rationales (the owner's own unpublished
  translation). The rows stay in `textual_translation_decisions`.
- **Consensus claims attributed.** "Universally recognized" and similar
  summaries at Genesis 6:2, 18:1, 48:16, Joshua 5:13, Job 38:7, Psalms 29:1,
  82:1 and 82:6, Daniel 4:17 and 7:13, and Zechariah 3:1–2 now say who holds a
  reading and name the alternative (e.g. Calvin, Keil and Delitzsch); motive
  claims ("theological anxiety") are gone. The cherem, Genesis 1:26 and
  Genesis 6 entries attribute Heiser's readings; Job 19:25–27 gives the
  bodily-resurrection reading beside vindication in this life.
- **Atonement corpus.** Non-penal conclusions rated "Demonstrable" now use the
  method_002 tiers: the ANE and Levitical data stay well-grounded, the
  conclusions drawn from them "require connecting texts", with the texts
  defenders of penal substitution cite. method_007 says the dating of penal
  substitution is debated and points to the Owen and Stott entries.
- **Non-canonical sources labelled.** 1 Enoch, Jubilees, the Book of Giants,
  Sirach, the Apocalypse of Abraham and 2 Baruch are labelled where curated
  text uses them as evidence; 1 Enoch left the Genesis 6:2 and 6:4 witness
  lists for a labelled interpretive note. Eleven new typed links pair 1 Enoch
  1:5, 10:15 and 12:2 with Gen 6:1–4 and Jude 6 (1:5 also with 2 Pet 2:4), and
  69:29 and 71:13 with Dan 7:13–14 (69:29 also with Matt 19:28 and 25:31).
- **Nachash.** The theme gives the luminous-being reading as Heiser's and
  carries method_002's caveat that the "shining one" etymology is speculative.
- **Genesis 6:2.** A new `LXX_manuscript_variant` case (minor_textual: the
  Hebrew and the critical Greek agree; the variant is confined to some Greek
  manuscripts) records οἱ ἄγγελοι τοῦ θεοῦ in some LXX manuscripts, including
  Codex Alexandrinus, against Rahlfs's οἱ υἱοὶ τοῦ θεοῦ, and
  cites Philo (Gig. 6; Deus 1) and Josephus (Ant. 1.73) as non-canonical
  evidence of interpretation, not witnesses.
- **Factual corrections.** The Sethite reading is Christian (Julius
  Africanus, Augustine), the rabbinic one "sons of the great ones"/judges; at
  Ugarit El fathers the 70 with Athirat, and Elyon is not El's title there;
  Qumran has Aramaic fragments of 1 Enoch, not its full text; Deut 32:8's
  Qumran witness is 4QDeutj; elohim counts read "roughly 2,600 occurrences";
  Psalm 40:6 says Rahlfs prints ὠτία, the major codices σῶμα, and that
  Hebrews 10:5–7 is not verbatim; Deut 32:43 separates 4QDeutq's text from
  the LXX-only lines; the LXX Psalter is dated ~150 BCE throughout.
- **Targum Onkelos** keeps tier B as a stated exception to the c. AD 200
  limit: its tag gives its final form (c. 3rd–5th c. AD) and earlier
  tradition, and its caveat, the tier key and the docs say so.
- **Research sources.** `list_research_sources` with no filter starts with a
  mix (Tyndale Bulletin, STEP Bible, Sefaria, Bible Odyssey), and STEP's link
  opens the passage when the query is a Bible reference.

`scripts/repair_editorial_corrections.py` installs the corrected rows in an
existing database (20 textual-variant cases, 2 quotation hints, 36 theme,
content and ANE rows, 11 links), from the sources or from a patch applied with
the standard library; it refuses, changing nothing, unless every row holds the
previous sources' rows or the corrected ones. The database needs the
Greek-evidence fix (`repair_textual_variant_witnesses.py`) first. The code and
the database can be deployed in either order.

---

## Versification: English verse numbers everywhere

The tools take English (BSB) references, but several sources number verses
otherwise. `scripts/repair_versification.py` brings an existing database into
line (from the sources, or from a patch applied with the standard library):

- **Cross-references.** The CH set numbers the Old Testament like the Hebrew
  Bible, so Psalm 40:6 returned the links of English 40:5 and Joel 2:28 had
  none. 8,132 CH pairs are renumbered to English; 178 pairs naming a verse in
  neither numbering ('Psa.96.96') and 4 duplicates are dropped. TSK's
  Philippians 1:16 and 1:17 (KJV order) and 3 John 1:15 take their BSB
  numbers (30 rows), and its 45 self-links are dropped.
- **LXX comparison.** Greek Psalm superscriptions are paired with English
  verse 0, not verse 1 (67 rows). Where Brenton numbers verses differently
  from Rahlfs, his English is taken from the verse whose Greek matches, checked
  against the BSB: Sirach 1:1 had the English of the Prologue, the Letter of
  Jeremiah was a verse out, Proverbs 30-31 had none (733 rows, mostly
  Proverbs, Sirach, 1 Esdras, Letter of Jeremiah and Tobit).
- **NT verses.** The verses table numbers the NT like the Greek edition;
  each row now resolves by its BSB verse, so 2 Corinthians 13:14 is found,
  13:13 shows its BSB text, and labels lead with the English reference
  ('2Co.13.14 (Greek 2Co.13.13)'). A verse stored as several rows (Psalm
  51:0's two Hebrew superscription verses, 3 John 1:14 with Greek 1:15) is
  shown once.
- **Torah Weave.** Kline's data uses Hebrew verse numbers; lookups and the
  ranges shown are English (Leviticus 6:1-7:38 is English 6:8-7:38). A verse
  in a unit but in no cell returns the unit, and a chapter lists its units.

`people_in_passage` now reads every verse of a range ('Gen 22:1-3', 'Psalm
23-24').

---

## BSB text: pinned to the publisher's file

The verse tools' BSB text now comes from the publisher's `bsb.txt`, pinned by
SHA-256. The deployed table had been built from an older, messier copy, so
`scripts/repair_bsb_verses.py` updates it in place (537 verses changed, 116 rows
added):

- 524 verses lose stray spaces around closing quotes, brackets and dashes.
- 5 Song of Songs verses lose speaker headings ("The Bride", "The Friends")
  that had leaked into the text.
- 8 verses take the current edition's wording or punctuation: Exodus 26:37,
  Numbers 25:8 ("the tent"), Mark 12:29, Luke 5:24, John 6:42, Acts 22:2
  ("quiet"), 2 Timothy 1:15 and Jude 11.
- The 116 Psalm headings, which the file prints at the start of verse 1, become
  verse 0 rows: a Psalm's superscription shows its BSB heading instead of a
  STEPBible gloss, and verse 1 is the verse alone.

---

## Textual variants: Greek evidence at four divine-council verses

Reported in #4. The interpretation notes at these verses listed Greek
witnesses as agreeing with the MT where the Rahlfs text does not. Each verse
now has a manuscript-variant case for the Greek, ahead of its unchanged notes:

- **Job 38:7** (`LXX_divergence`, minor_textual): the LXX has πάντες ἄγγελοί μου ("all my
  angels") for "all the sons of God", and "when the stars were made" for "when
  the morning stars sang together".
- **Daniel 4:17** (`LXX_OG_omission`, major_textual): the Old Greek has no equivalent for the
  decree-of-the-watchers clause; Theodotion keeps it (ιρ). The watchers
  terminology is Theodotion's, not the Old Greek's, which has ἄγγελος at 4:13
  and 4:23.
- **Daniel 7:13** (`LXX_OG_divergence`, major_NT_quotation): the Old Greek
  has ἐπί ("upon") the clouds, Theodotion μετά ("with"), as the MT. Mark 14:62
  and Revelation 1:7 have μετά; Matthew 24:30 and 26:64 have ἐπί. The summary
  also records the Old Greek's ὡς παλαιὸς ἡμερῶν παρῆν ("present as the
  Ancient of Days") where the MT and Theodotion have him come to the Ancient
  of Days, and that its significance is debated.
- **Psalm 29:1** (`LXX_doublet`, minor_textual): the LXX has both υἱοὶ θεοῦ and υἱοὺς κριῶν.

The new cases date the LXX and Old Greek witnesses ~150 BCE. The diverging
Greek witnesses left the notes, and where a verse has both kinds of case the
notes follow the variant and point to it instead of repeating the MT text.
`lookup_verse` cues such a verse once, as a variant.

Four NT quotation hints link Mark 14:62 and Revelation 1:7
(`agrees_with_mt_and_theodotion`) and Matthew 26:64 and 24:30
(`follows_old_greek`) to the Daniel 7:13 case, so `get_textual_variant` on
those verses returns it. The `lookup_verse` cue now honours a hint's
`follows_lxx`: a quotation that agrees with the MT is labelled "NT↔OT
quotation", not an LXX form.
`scripts/repair_textual_variant_witnesses.py` corrects an existing database in
place, from the records or from a patch applied with the standard library.

---

## Ancient sources: Second Temple witnesses, labelled at the point of use

- **Kept corpora.** The ancient sources are texts written by about AD 200 that
  witness the Second Temple world: Josephus, Targum Onkelos, Qumran (CD, 1QS,
  1QSa, 1QpHab), Philo, 1 Enoch, 4 Ezra and the Mishnah. Sources later than
  c. AD 200 (Targum Pseudo-Jonathan and Etheridge's English, the Tosefta, the
  Babylonian Talmud, Leviticus Rabbah) were removed: they are too far from the
  NT to witness its world without an earlier source.
- **Tags.** Every result prints one italic line under its heading: canon
  status, kind, date, tier and edition, e.g. `*Not Scripture · Jewish
  pseudepigraphon (Parables, c. 50 BC–AD 117, debated) · tier A/B · Charles
  1912*`. Tier A: written before or alongside the NT; tier B: after it, to
  c. AD 200. CD's tag names the Genizah copy and its date.
- **Caveats.** Each corpus has a 1–3 sentence caveat, printed once per
  response with the tiers present (e.g. Philo's Logos is not the incarnate
  Son; for the Mishnah, the NT's judgment governs).
- **⚠ notes.** `corpora/editorial_notes.json` holds 46 verse-level notes
  (emendation, interpolation, reconstruction, contrast, polemic, caution, gap),
  printed beside the passage as `⚠ <note> (Contrast: Mark 14:62)`; the import
  fails if a note does not resolve.
- **Typed links.** Biblical links are `Aligned`, `Echo`, `Shared tradition`,
  `Contrast` or `Translation of`. 1 Enoch is paired with Gen 6:1–4, Jude 6 and
  14–15, 2 Pet 2:4 and 1 Pet 3:19–20; the notes file adds 29 links.
- **Compact output.** Lookups return 4 passages by default (at most 10),
  excerpts capped at 1,500 English and 600 original characters, within a
  12,000-character budget; a Qumran line citation shows that line ±2. Sources
  and caveats print once; both tool descriptions are short and static.
- **Onkelos.** Onkelos's own renderings in the Metsudah English print `⟨…⟩`;
  plain `[ ]` are Metsudah's. Passages and links use English verse numbers,
  with the Hebrew number where it differs: `Targum Onkelos Exodus 8:5 (MT 8:1)`.
- **Qumran.** 1QpHab now comes from ETCBC like the other scrolls; `[ ]`
  reconstruction is never matched by search; link anchors must survive
  outside the brackets; vacats no longer join the text around them.
- **Philo, 4 Ezra, Mishnah.** Greek-only Philo sections say "Yonge has no
  English for this section"; `Leg. 31` is rejected instead of read as book 31.
  A 4 Ezra citation outside 3–14 or in 7:36–105 explains what is missing, and
  the Latin source is credited by URL. The Mishnah caveat warns that Kulp's
  Bible references sometimes use Hebrew numbering or contain errors.
- **Download notice.** `/download/study_bible.db` sends an
  `X-Data-License-Notice` header, and the root endpoint states it: the
  database includes CC BY-NC (ETCBC Qumran, Metsudah) and CC BY-SA (Perseus
  Josephus, First1KGreek Philo, Latin Wikisource) material.
- Run `python scripts/upgrade_database.py` to re-import the corpora; it now
  fails, rather than exiting 0, when a registered corpus's files are missing.

---

## Rabbinic ancient source

- Added the `rabbinic` corpus: the Mishnah (63 tractates, one passage per
  mishnah), Vilna 1913 Hebrew (public domain) with Kulp's *Mishnah Yomit*
  English (CC BY). Every passage carries its versions' licences.
- Sefaria files are pinned to a commit of Sefaria-Export-Archive and verified
  by Git blob hash. Versions without an open licence are rejected.
- Citations: `Mishnah Shekalim 1:1`, `m. Shek. 1:1`, `Shekalim 1:1`.
- Citation names ignore apostrophes (`Ta'anit 2:1` = `Taanit 2:1`,
  `Me'ilah`), and the `lookup_ancient_source` description summarises a
  collection of more than four works by count, grammar, and example instead of
  listing each one.
- Two curated biblical links: Mishnah Shekalim 1:1 and 1:3 (Matthew
  17:24–27).

---

## Philo ancient source

- Added the `philo` corpus: all 31 Greek treatises of Philo of Alexandria
  (Cohn–Wendland) paired with C. D. Yonge's English, from First1KGreek pinned
  to commit `03776b3` (CC BY-SA 4.0). Each of the 7,901 passages is one
  Cohn–Wendland section with the English section of the same number; the 58
  sections of *Spec.* 1–2 that Yonge lacks are Greek only.
- Cited by SBL short title, Latin title, or English title: `Opif. 26`,
  `Philo, Legat. 299`, `Leg. 1.31`, `Somn. 1.3`, `Mos. 1.65`, `Spec. 4.100`.
- 25 curated links to the biblical verses the treatises quote and expound.
- Greek search uses Greek script (`λόγος` or `λογος`); a transliteration such as
  `logos` does not match.
- Adds about 34 MB to the database.

## Pseudepigrapha ancient source

- Added the `pseudepigrapha` corpus with two non-canonical works, labelled as
  attributed to Enoch and Ezra: 1 Enoch in R. H. Charles's English (public
  domain, English Wikisource revisions pinned per chapter), one passage per
  Charles verse including his sub-verses (1,072 passages); and 4 Ezra in the
  KJV (public domain) with the Clementine Latin (Latin Wikisource, CC BY-SA
  4.0), one passage per verse or per span where the two divide verses
  differently (607 passages).
- `4 Ezra`, `2 Esdras`, and `4 Esdras` citations resolve to the same passages:
  4 Ezra 3–14 is 2 Esdras 3–14 with the same chapter numbers. KJV 7:36–70 is
  cited as 4 Ezra 7:106–140 (the "missing fragment" 7:36–105 is absent from
  both texts). 2 Esdras 1–2 and 15–16 are not included.
- No Ge'ez text: none is available with a licence that can be stated per
  passage at verse level.
- 22 curated links, including the Animal Apocalypse (1 Enoch 89) with the
  biblical narrative and the eagle vision (4 Ezra 11–12) with Daniel 7.
- Adds about 2 MB to the database.

---

## Qumran ancient source

- Added the `qumran` corpus: 44 Hebrew manuscript columns, one passage per
  column with numbered lines, cited `column:line` (`CD 6:11`, `CD VI 11`,
  `1QS 3:13`, `1QSa 2:11`, `1QpHab 7:4`). The Damascus Document (Genizah MS A
  columns 1–16, MS B columns 19–20, shown as `CD-A`/`CD-B`), the Community
  Rule, the Rule of the Congregation and Pesher Habakkuk come from the
  ETCBC/dss transcription of Abegg, Bowley and Cook (release 2.0.1, CC BY-NC
  4.0).
- Every passage is original-only: no English translation is included.
  Charles's 1913 English of the Damascus Document survives only as OCR that
  cannot be aligned reliably with CD lines, so it is not used.
- Added 32 curated links from Pesher Habakkuk to the Habakkuk 1–2 verses its
  lemmas quote, each verified on import against the quoted line, so
  `search_ancient_sources(query="צדיק", biblical_reference="Habakkuk 2:4", corpus="qumran")`
  finds 1QpHab column 7. Search Qumran texts in Hebrew: they have no English,
  and work titles are not searched.
- Transcription brackets, vacats, and uncertain letters are kept in the text;
  Abegg's morpheme breaks are removed so suffixed words are searchable whole.
  Search reads through the circlets and correction signs inside a word and
  indexes the corrected, surviving reading: `[ ]` reconstruction, erased and
  editor-removed letters (`{{ }}`, `{ }`) and `vacat` are left out of the
  search index.

---

## Targum ancient source

- Added the `targum` corpus: Targum Onkelos on all five books of the Torah,
  5,846 Aramaic verse passages (Torat Emet text via Sefaria) pinned to
  `Sefaria/Sefaria-Export-Archive` commit `3f1013631fde` and verified by Git
  blob hash and declared licence. Cite them as `Onkelos Genesis 1:1`, `Targum
  Onkelos Gen 1:1` or `Tg. Onq. Deut 32:8`.
- English: the Metsudah Chumash (2009, CC BY-NC 4.0), an English of the
  Hebrew Torah, not a direct translation of the Aramaic; Onkelos's own
  renderings are marked `⟨…⟩`, with the licence line `Aramaic text: Public
  domain; English translation: CC BY-NC 4.0`. Cited by English verse number,
  with the Hebrew number where it differs.
- Each verse has one "Translation of" biblical link, so
  `search_ancient_sources(query=..., corpus="targum", biblical_reference="Deuteronomy 32:8")`
  finds Onkelos on that verse.
- Citation names treat hyphens and dashes between name tokens like spaces;
  locator ranges are unchanged.

---

## Ancient-source corpus framework and citation lookup

- Added `lookup_ancient_source(citation, corpus, include_original)`, which
  reads a passage by citation: `Antiquities 18.116`, `Ant. 18.116-119`,
  `A.J. 15.320` (inside `Antiquities 15.317–322`), `Josephus, War 6.316`, or
  `Life 1`. Ranges return every overlapping passage in order (at most 10, with
  a note when more exist). Unknown works, ambiguous works, unreadable locators,
  out-of-range locators (with the imported range and nearest passages), and
  missing or outdated corpora each get a specific message.
- Ancient sources are now a registry of corpora (`study_bible_mcp.corpora`),
  each one module declaring its works and citation aliases, locator grammar,
  pinned download, parser, curated biblical links, and period tags. Josephus
  is ported with identical passages, Greek, search index, and links.
- Added a locator grammar library: `section`, `book.section`,
  `chapter:verse`, and `column:line` (with Roman column numerals).
- `search_ancient_sources` accepts any registered corpus or `all`; its
  description and corpus and period lists come from the registry, and every
  result names its corpus.
- `ancient_source_passages` gains `sort_start`/`sort_end` locator keys,
  `original_language`, `original_license`, `translation_license`, and
  `collection`; the combined `license` stays. `create_schema` adds the columns
  to existing databases; run `python scripts/upgrade_database.py` to re-import
  with sort keys.
- Search folds Hebrew and Aramaic vowel points and cantillation like Greek
  accents. A pointed Hebrew query is no longer split into fragments at each
  vowel point.
- Search reads through editorial signs inside a word: restorations,
  corrections, supralinear insertions, alternative readings, line-break bars,
  and invisible format characters are deleted rather than splitting the word,
  so `אלמנות` finds `אלמנ֯[ו]ת`. A corpus can declare text the search index
  drops (`search_index_removals`, e.g. scribal erasures). The displayed text is
  unchanged.
- Hebrew and Aramaic words are also indexed without one or two leading prefix
  letters (ו ב ה ל מ כ ש), so `הון המקדש` finds `ובהון המקדש`. A root letter
  that looks like a prefix widens matches too (`קדש` finds `מקדש`). Result
  excerpts are centred on such matches the same way, including in pointed
  text. Re-run `python scripts/upgrade_database.py` to rebuild the index.
- Corpus imports validate every passage and link before writing, replace one
  corpus inside a savepoint, and merge the FTS index afterwards, so repeated
  upgrades no longer grow it (about 5 MB per Josephus re-import before).
- `download_ancient_sources.py`, `build_database.py`, `upgrade_database.py`,
  and `smoke_server.py` iterate over the registry: every corpus is downloaded
  and checksum-verified, every downloaded corpus is imported (a present but
  incomplete one fails), and the smoke run searches and looks up each
  imported corpus. `source_manifest.json` now records each corpus's
  repository, commit, license, and files under its key.

---

## Verse ranges and chapters in lookup_verse

- `lookup_verse` now returns every verse of a range (`Luke 19:1-3`, en dash
  accepted), a cross-chapter range (`Luke 19:45-20:2`), or whole chapters
  (`Luke 19`, `Psalm 23-24`); previously a range returned only its first verse
  and a chapter returned "Verse not found".
- Verses are matched on English book/chapter/verse numbering instead of
  reference strings, so split English(Hebrew) references such as
  `Psa.40.6(40.7)` resolve directly, and an English verse stored as two source
  rows (e.g. `1 Chronicles 12:4`) returns both.
- Passages are capped at 50 verses with a note naming the continuation
  reference; reversed ranges, unknown books, and missing chapters or verses get
  a message stating what exists.
- Cross-reference, Torah Weave, and LXX-quotation notes appear once per
  passage and point at a verse inside it. Single-verse output is otherwise
  unchanged.
- Single-chapter books (Obadiah, Philemon, 2 John, 3 John, Jude) can be cited
  by verse alone (`Jude 3`, `Philemon 6`, `3 John 4`) in every tool's
  reference argument; previously `Jude 3` was read as chapter 3.
- Psalm superscriptions are headed `Psa.82 superscription (Hebrew Psa.82.1)`
  instead of the raw `Psa.82.0(82.1)`.

---

## Research Sources Catalogue & Link Checker

### New Tool

**`list_research_sources`** lists 37 freely accessible research
repositories that an agent can consult before a general web search,
which mostly surfaces blogs and advocacy sites. The catalogue covers
primary-text libraries, open-access journals, Dead Sea Scrolls and
Septuagint resources, patristic and Reformation texts, and Heiser's own
sites. Each entry records its coverage, perspective and access or
licence terms, and the date it was last verified. The tool filters by
`topic` (loosely, against coverage tags and names) and by
`perspective`. With `query`, it adds a URL-encoded search link for
every source that supports one. The output states that these are
places to look, not endorsements.

`get_theology_context` and `get_study_notes` now point to the new tool
for perspectives, journals and primary texts that they do not cover.

### Link Checker

`scripts/check_links.py` checks, over the network, every catalogue URL,
every search template filled with a sample query, and (when the database
is present) every distinct `theology_content.url`. It falls back from `HEAD` to
`GET`, reports broken links (status 400 or above, or a network error)
with their origin, and exits non-zero when any link is broken. A
timed-out link is retried once with a 60-second limit and reported as
`TIMEOUT` if it persists. Hosts known to be slow but working
(`drmsh.com`, 31-57 s) get a 180-second retry, and a persistent timeout
there is reported as `SLOW`, a warning that does not fail the run. Sites
that block automated clients carry an explicit `link_check: "skip"`
with a reason.

---

## Textual evidence and interpretation separation

- Replaced the mixed textual-variant record with independent tables and output
  sections for manuscript readings and witnesses, critical judgments,
  theological interpretations, named-author claims, and translation decisions.
- Classified every witness with an explicit evidence type. Manuscripts attach
  to the reading they support. NT quotations are reported as citation
  evidence, scrolls that attest a text form only elsewhere in the book as
  indirect evidence, and corpora with no copy of the verse in a case-level
  "Not preserved in" note. At Jeremiah 33:14 the Masoretic Text now supports
  the MT long reading instead of the LXX omission. Unknown support labels
  abort the import, and the raw label is preserved on every witness.
- Limited "Critical judgments" to conclusions with a source citation. Uncited
  dataset summaries are shown separately as an unsourced dataset summary that
  has not been verified against published text-critical scholarship.
- Kept NT quotation alignment separate from both textual evidence and the HLT's
  translation decisions.
- Kept the legacy `MT_preserved` and `translation_choice` records (18 verses,
  e.g. Psalm 82:6, Genesis 6:2, Daniel 7:13) as interpretive cases. The MT and
  the versions agree at these verses, so they are shown under "Translation and
  interpretation notes" with the MT as the only reading, never as variants.
  Their HLT readings and rationales become translation decisions, Heiser's
  analysis an author claim, and the record's prose attributed interpretation.
- Omitted output sections with nothing catalogued instead of printing
  "No ... catalogued" placeholders.
- Added a one-time migration that preserves every legacy record, witness, and
  NT quotation link while removing the obsolete mixed tables.
- Exported the six variant cases that existed only in the database (Jeremiah
  33:14, Psalm 40:6, Psalm 8:2, Isaiah 61:1, Isaiah 40:5, Amos 9:12) to
  `data/heiser/variants/lxx_cases.json`, and the 18 NT quotation hints to
  `data/heiser/lxx_quote_hints.json`, so a fresh build reproduces them. Added
  the Deuteronomy 32:43 rationale's Hebrews 1:6 sentence to the bundled JSON,
  so re-importing it no longer reverts the database text.
- Made each variant record's replacement atomic: records are validated before
  any row is deleted and written inside a savepoint. A malformed record keeps
  its previously imported rows and fails the import with an error instead of
  being skipped silently.
- `get_textual_variant` now distinguishes a legacy or missing schema (run
  `python scripts/upgrade_database.py`), a reference that is not a single
  verse, and a verse with no catalogued case. `lookup_verse` now mentions
  catalogued variant cases and, separately, translation and interpretation
  notes.
- Added `scripts/upgrade_database.py`, a repeatable in-place upgrade. It
  downloads the pinned sources, migrates, imports MT/LXX, Josephus, and the
  bundled variants, and checks integrity and foreign keys on a temporary copy
  before atomically replacing the database.
- `scripts/smoke_server.py` now decides skips from table row counts and fails
  tools that return empty or no-match results when their data is present.
- The Fly runbook and `scripts/upload-db.sh` now upload next to the live
  database, verify size and SHA-256, and `mv` the file into place. They also
  check free space with `df` and never delete the live database first.

---

## Josephus primary-source search

- Added `search_ancient_sources` with full-text, corpus, biblical-reference,
  editorial-period, and result-limit controls.
- Added 2,304 Whiston sections across all four surviving Josephus works, each
  paired with every Niese Greek section it spans and referenced as a Niese span
  plus Whiston's numbering (`Antiquities 18.116–119 (Whiston 18.5.2)`).
- Added Porter-stemmed English search, accent-insensitive Greek search, and an
  explicitly labelled any-term fallback when no passage contains every word.
- Added 33 curated narrative-overlap biblical links, each verified against the
  passage text and resolved by section containment; `biblical_reference`
  accepts chapters, verses, and verse ranges.
- Added checksum verification at a pinned Perseus commit, a build check for all
  eight TEI files, and preserved edition, translation, license, and source URL
  on each passage.
- Kept editor notes and Whiston's chapter headings out of primary-source text,
  and labelled period tags, headings, and biblical links as editorial metadata.
- Empty results distinguish a missing corpus, an unsupported reference, a
  reference without curated links, and no matching passage.

---

## Brenton's English checked against Brenton's own Greek

- Brenton's English translates his own 1844 Greek edition (chiefly Codex
  Vaticanus), not the Rahlfs text shown beside it. Every LXX row with his
  English now carries a standing note saying so, and that his English sometimes
  departs even from his own Greek.
- Added Brenton's public-domain Greek text (eBible `grcbrent`, stored in
  `data/lxx/brenton-greek`), pinned by the SHA-256 of each extracted USFM book
  like the English.
- Each verse with Brenton's English is compared with his Greek for the same
  verse after spelling noise is levelled (accents, case, punctuation, elision,
  movable nu, itacism, doubled consonants, nasal assimilation, crasis,
  Hellenistic spellings, word division, name spellings, one-letter keying
  errors) and verse-division differences are absorbed. Rows whose word
  sequences still differ get a warning, a summary (word order, substitutions,
  additions, omissions), and Brenton's Greek labelled as the text his English
  translates: Deuteronomy 32:43 reports "word order differs (υἱοὶ ἄγγελοι)" and
  Psalm 40:6 "Brenton's Greek reads σῶμα for ὠτία". Psalm 82:6 agrees and shows
  only the note.
- For eleven Apocrypha books (1 Esdras, 1–2 Maccabees, Baruch, Bel, Judith,
  Letter of Jeremiah, Sirach, Susanna, Tobit, Wisdom) and Daniel 3:24–90,
  Brenton's edition prints the KJV (Authorized Version) Apocrypha, lightly
  adapted, rather than his own translation; the KJV was translated from other
  Greek texts (Sirach 17:17 adds "in the division of the nations of the whole
  earth"). Those rows label the English "KJV Apocrypha", with one closing note,
  and are not compared with Brenton's Greek, which is not what they translate.
- Rows outside the Protestant canon (Septuagint-only books, the Greek additions
  to Esther, Daniel 3:24–90, Psalm 151, Odes 7–8, 12 and 14) are marked
  "(Apocrypha)", with one closing line that they are not in the Protestant
  canon (cf. Westminster Confession 1.3).
- 8,914 of the 23,684 rows with Brenton's own English (38%) are flagged; the
  4,630 KJV Apocrypha rows are not compared. Brenton's Greek and the summary
  are stored only on flagged rows, which adds about 5 MB to the database.
  Existing comparison tables gain the new columns on re-import.

---

## Provenance-aware Septuagint comparison

- Added `compare_biblical_versions` with MT/LXX selection and independent
  original-text and morphology controls. References can be single verses,
  ranges within or across chapters (`Psalm 81:6-82:1`), or whole chapters
  (`Psalm 82`); `numbering="lxx"` reads them in Greek edition numbering.
- Added all 59 books of the pinned Rahlfs morphology corpus plus the
  public-domain Brenton translation, attached only to the recension Brenton
  translated (Theodotion Daniel/Susanna/Bel, Vaticanus B Joshua/Judges).
- MT rows are built at query time from the existing TAHOT verses (English
  canonical numbering, Hebrew numbering as the edition reference) instead of
  being copied, so the comparison adds about 35 MB to the database rather than
  about 200 MB.
- Every returned row carries version, edition, language, canonical reference,
  edition reference, text, English, license, and source URL; MT English is
  labelled as STEPBible word glosses, not a translation.
- Added explicit MT/LXX verse mapping, including Hebrew/Greek Psalm numbering,
  rather than calculating offsets. LXX-only verses have no canonical position
  and are never shown as the counterpart of a different MT verse.
- Added per-book SHA-256 verification of the Brenton USFM, Git-blob
  verification of the LXX sources, and a build-time check that fails on
  partial downloads.
- Distinct messages for New Testament references, unparseable references, no
  matching verses, and a missing comparison table.

---

## Theology Source Links

- **Owen entries link to his text.** All 45 Owen entries now carry a
  Source URL to the free public-domain text: the CCEL chapter or part
  each entry draws on, or (for the Exposition of Hebrews, which CCEL
  lacks) the Monergism PDF of the volume covering that chapter.
- **Burnett** entries link to his own free serialisation of the
  argument on drmsh.com; the JSPL article itself is not openly hosted.
- **Heiser**: fixed two dead Naked Bible transcript links (episodes 94
  and 334), pointed the Jude entries at the episode 434 transcript
  instead of the podcast home page, and linked the nachash entry to the
  episode 143 transcript.
- Bradley, Stott, and Lennox stay unlinked: no free copy is hosted by
  the author or publisher.
- **Entry-level `url`** in content JSON overrides the file-level one.
- **Re-runnable importers.** Re-importing into an existing DB refreshes
  `url` on existing rows (matched on source_work, chapter_or_episode,
  title) without duplicating rows or changing their content, and no
  longer duplicates theme links on every run. The importers take an
  optional DB path; `ingest_burnett_gage.py --theology-only` reloads
  only the Burnett entries. See README → Theological Scholarship for
  the upgrade commands.
- Content JSON `source_key`/`type` now carry the descriptive labels
  that `relabel_theology_sources.py` applied, so fresh builds and
  relabelled DBs agree.

---

## Deterministic theology-context ordering

- `get_theology_context` by reference now lists primary entries before
  secondary/supporting ones. `relevance` is text, so the previous
  `ORDER BY relevance DESC` put `supporting` ahead of `primary` (e.g.
  "Deuteronomy 32:17 — Demons are Elohim" first for Psalm 82:6).
- Ties are broken by verse and entry id, and theme lists are sorted, so the
  hosted server and local databases return the same order.
- Chapter-level fallbacks report each entry's best-ranked matching verse.

---

## Full Scholarly Lexicons & BibleAquifer Integration

### New Data Sources

- **Full LSJ Greek Lexicon** (TFLSJ) — Replaces the brief TBESG
  lexicon with the complete Liddell-Scott-Jones scholarly definitions
  (10,846 entries). Greek word studies now show both a brief gloss
  and the full LSJ entry.
- **Full BDB Hebrew Lexicon** — Replaces the brief TBESH lexicon
  with the complete unabridged Brown-Driver-Briggs (8,090 entries).
  Hebrew word studies now show the full BDB scholarly definition.
- **Aquifer Open Study Notes** — Verse-level scholarly commentary for
  all 66 books.
- **Tyndale Bible Dictionary** — 500+ topical articles covering
  people, places, theology, history, and archaeology.
- **UW Translation Notes** — Translator-focused commentary with
  linguistic insights (49+ books).
- **SIL Translator Notes** — Additional translation and cultural
  context.
- **FIA Key Terms** — 200+ carefully defined theological/biblical
  terms with translation guidance.
- **ACAI Entity Annotations** — 3,175 rich entity records (people,
  places, groups, key terms) with variant names, roles, family
  relationships, speech attributions, and verse reference counts.

### New Tools

**`get_study_notes`** — Get combined scholarly commentary from
Aquifer Open Study Notes, UW, and SIL sources for any verse or chapter. Supports
both verse-specific and chapter-level queries.

**`get_bible_dictionary`** — Look up topics in the Tyndale Bible
Dictionary. Searches by title (exact then LIKE) across 500+
articles.

**`get_key_terms`** — Look up theological terms in the FIA Key
Terms database. 200+ terms with definitions, biblical usage, and
translation guidance.

### Enhancements

- **`word_study`** now shows separate "Brief Definition" and "Full
  LSJ Definition" (Greek) or "Full BDB Definition" (Hebrew)
  sections. Full definitions are truncated at 3,000 characters with
  a note that the full entry is available.
- **`lookup_name`** now enriched with ACAI data when available:
  variant names (e.g. Abraham/Abram), roles, verse reference count,
  and attributed speech count.
- Database grew from 323MB to 355MB with 102,673 Aquifer content
  entries and 3,175 ACAI entity records added.

### Testing

- Added 71 pytest tool selection tests (`tests/test_tool_selection.py`)
  verifying the agent picks the correct tool for natural language
  queries without explicit tool names. Uses a keyword-based scorer
  with bigrams and IDF normalisation to simulate LLM tool selection.

### Documentation

- Updated architecture diagram (ARCHITECTURE.md) with all 17 tools
  including the new Commentary path, light blue colour category, and
  three new typical tool chains.
- Rewrote README with all data sources, all 17 tool descriptions,
  current database stats, and updated project structure.

### Technical Details

- New `aquifer_content` table with indexes on resource type,
  reference, book, and title
- New `acai_entities` table with indexes on entity type and name
- Generic Aquifer JSON parser handles all five resource types with
  a single `parse_aquifer_content_file()` function
- ACAI parser handles per-entity JSON files across four type
  directories (people, places, groups, keyterms)
- TFLSJ parser converts HTML definitions to markdown (bold, italic,
  line breaks) via `clean_lsj_definition()`
- BDB parser extracts headword, transliteration, and gloss from
  HTML definition headers via `_extract_bdb_headword()`
- Download script gains `--aquifer` flag for BibleAquifer and ACAI
  resources; uses GitHub API for ACAI directory listing

---

## Semantic Vector Search

### What's New

**`find_similar_passages`** - A new tool that discovers thematic
connections across the Bible using vector embeddings. Unlike
cross-references or shared vocabulary, this finds passages with
similar *meaning* even when different words are used.

### How It Works

Every verse and passage in the Bible has been pre-embedded using
OpenAI embeddings (1,536 dimensions). Given a verse reference,
the tool searches across **31,280 verse embeddings** and
**5,190 passage embeddings** using cosine similarity via
sqlite-vec, returning the most semantically similar passages
ranked by score.

### Example Discoveries

- Daniel 7:13-14 (Son of Man vision) finds Revelation 1:7,
  14:14 (similar imagery)
- Exodus 12:1-13 (Passover) finds John 1:29, 1 Corinthians 5:7
  (Lamb imagery)
- Isaiah 53:4-6 (Suffering Servant) finds 1 Peter 2:24-25
  (echoes of Isaiah)
- Proverbs wisdom themes find James practical wisdom

### Hermeneutical Safeguards

The tool description includes built-in guardrails instructing
the agent to verify genre compatibility, historical context,
and literary context before presenting a similar passage as
theologically relevant. It distinguishes between direct
quotation, deliberate allusion, shared tradition, and
coincidental similarity.

### Technical Details

- Uses sqlite-vec virtual tables for efficient vector search
- Pre-computed OpenAI embeddings (1,536 dimensions)
- 31,280 verse-level + 5,190 passage-level embeddings
- Cosine distance search with similarity scoring (0-1)

---

## Graph-Based Biblical Knowledge

### What's New

Six new tools powered by the Theographic Bible Metadata, adding
relationship-aware queries across **3,069 biblical people**,
**1,274 places**, **450 events**, and **53,120 verse-entity
mentions**.

### New Tools

**`explore_genealogy`** - Trace family trees through biblical
history. Ask for ancestors, descendants, or both, with
configurable generation depth. Returns formatted family trees
with Mermaid diagrams.

**`people_in_passage`** - Find every person, place, and event
mentioned in a chapter or verse. Turns any passage reference
into a cast of characters with their relationships.

**`explore_person_events`** - Get a chronological timeline of a
biblical figure's life events with locations. Includes a Mermaid
timeline diagram.

**`explore_place`** - Explore what happened at a biblical
location across all of Scripture - events, people born or who
died there, with geographic coordinates. Includes a Mermaid
network diagram.

**`find_connection`** - Find the shortest relationship path
between any two biblical people through family edges (parent,
child, sibling, partner). Shows the chain from Abraham to David
in ~14 steps, or Ruth to Jesus through Boaz's lineage. Includes
a Mermaid flowchart.

**`graph_enriched_search`** - Combines verse lookup with graph
context. Given a verse reference, returns the text alongside all
mentioned entities and their family relationships - the most
comprehensive single-query tool for deep verse study.

### Visual Output

All graph tools include **Mermaid diagrams** that render in
Claude Desktop and other markdown-capable clients:

- Genealogy flowcharts with styled focal person, ancestors,
  descendants, and spouses
- Connection path flowcharts showing relationship chains
- Timeline diagrams for person event histories
- Place network graphs linking locations to events and people

### Bug Fixes

- **Lexicon data corrected**: The TBESG/TBESH parser was reading
  the wrong columns, resulting in Greek/Hebrew words appearing
  where definitions should be and vice versa. All 20,192 lexicon
  entries now have correct words, transliterations, and
  definitions.
- **Strong's number lookup fixed**: Queries like `G26` now
  correctly match the zero-padded database format `G0026`.
  Affects `word_study`, `search_by_strongs`, and
  `search_lexicon`.

### Technical Details

- Graph traversal uses **SQLite recursive CTEs** for
  ancestor/descendant queries and **Python-side BFS** for
  shortest-path finding
- No external dependencies added - everything runs on the
  existing SQLite database (+5MB for graph data)
- All queries return in under 500ms, including 40-generation
  genealogy traversals
- Deployed to Fly.io `iad` region with auto-stop/start
