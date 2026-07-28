# Banana Bread Off 2026 — STAR Voting Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a STAR voting system for the 2026 Banana Bread Off where competitor identity lives in a host-edited roster file, completely separate from the Google Form's frozen slot-numbered structure, so a roster change during the party can never misattribute a score.

**Architecture:** A stdlib-only `star_core.py` holds the election rules as pure functions over plain dicts. A `roster.csv` maps slot numbers to bakers and is the only thing that changes during the party. A thin Colab notebook loads both files, calls one function, and draws charts with real names joined at display time. Voting is blind (numbers); the reveal is named.

**Tech Stack:** Python 3.11+, stdlib only for `star_core.py` (`csv`, `re`, `dataclasses`). `pytest` + `hypothesis` for tests. `pandas` + `matplotlib` in the notebook for charts only.

**Design spec:** `docs/superpowers/specs/2026-07-27-banana-bread-star-voting-design.md`

## Global Constraints

- The method is **canonical STAR** as published by starvoting.org and the Equal Vote Coalition. No variants, no invented steps.
- Scores are **summed, never averaged**.
- Score scale is **0–5**. A **blank is a zero**, not an abstention.
- Tie-break chain is exactly: scoring-round tie → head-to-head preference; runoff tie → higher total score; anything still tied → `TrueTie`.
- **The code never calls `random.choice`** to resolve a tie. A true tie is returned to the host, who draws lots.
- `star_core.py` imports **stdlib only**. No pandas, no numpy.
- Bad input **raises `ElectionError`**. Never silently coerce, correct, or infer.
- A ballot's identity is its **response row index**. There is no deduplication.
- Form slot columns are matched by exactly one pattern: `^Entry (\d+)$`.
- All election functions are **pure**: no printing, no plotting, no file I/O outside the two `load_*` functions.

---

## File Structure

**All new work lives in a new `2026/` directory. Nothing from 2025 is moved, renamed, or edited.** `MultiCategorySTARVotingSystem.ipynb` stays exactly where it is at the repo root.

| File | Responsibility |
|---|---|
| `2026/star_core.py` | Election rules and data loading. Pure functions, stdlib only. |
| `2026/test_star_core.py` | pytest suite including the 2025 regression test. |
| `2026/roster.csv` | Host-edited slot → baker mapping. The only file that changes during the party. |
| `2026/BananaBreadOff2026.ipynb` | Colab notebook: load, run, chart, reveal. Presentation only. |
| `2026/requirements-dev.txt` | pytest + hypothesis. |
| `2026/README.md` | Party-night runbook. |
| `README.md` | Repo root: two added lines indexing 2025 and 2026. |
| `MultiCategorySTARVotingSystem.ipynb` | **2025. Untouched.** |

`star_core.py` is one file rather than a package because the whole election is ~250 lines and every function operates on the same two data shapes. Splitting it would separate things that change together.

`2026/` contains no `__init__.py`, so pytest's default import mode puts that directory on `sys.path` and `from star_core import ...` resolves when tests are run from the repo root.

---

## Task 1: Project scaffolding and roster loading

**Files:**
- Create: `2026/star_core.py`
- Create: `2026/test_star_core.py`
- Create: `2026/roster.csv`
- Create: `2026/requirements-dev.txt`

Create the directory first: `mkdir -p 2026`. Do not add an `__init__.py`.

**Interfaces:**
- Consumes: nothing (first task)
- Produces: `ElectionError(Exception)`, `Entry(slot: int, baker: str, bread_name: str)` with a `.label` property returning `"{bread_name} ({baker})"`, and `load_roster(path) -> list[Entry]`. Also the module constants `MIN_SCORE = 0`, `MAX_SCORE = 5`, `ENTRY_COLUMN = re.compile(r"^Entry (\d+)$")`.

- [ ] **Step 1: Create the dev dependency file**

Write `2026/requirements-dev.txt`:

```
pytest>=8.0
hypothesis>=6.100
```

Install with `pip install -r 2026/requirements-dev.txt`.

- [ ] **Step 2: Write the failing tests**

Write `2026/test_star_core.py`:

```python
import pytest

from star_core import ElectionError, Entry, load_roster


def write(path, text):
    """Write CSV text to path and return the path."""
    path.write_text(text, encoding="utf-8")
    return path


def test_load_roster_reads_slot_baker_and_bread_name(tmp_path):
    path = write(
        tmp_path / "roster.csv",
        "slot,baker,bread_name\n"
        "1,Olivia,Nutella Swirl\n"
        "3,Alex,Chocolate Chip\n",
    )

    assert load_roster(path) == [
        Entry(slot=1, baker="Olivia", bread_name="Nutella Swirl"),
        Entry(slot=3, baker="Alex", bread_name="Chocolate Chip"),
    ]


def test_entry_label_reveals_bread_and_baker():
    entry = Entry(slot=1, baker="Olivia", bread_name="Nutella Swirl")

    assert entry.label == "Nutella Swirl (Olivia)"


def test_load_roster_rejects_duplicate_slots(tmp_path):
    path = write(
        tmp_path / "roster.csv",
        "slot,baker,bread_name\n"
        "2,Sai,Espresso Walnut\n"
        "2,Alex,Chocolate Chip\n",
    )

    with pytest.raises(ElectionError, match="duplicate slot 2"):
        load_roster(path)


def test_load_roster_rejects_non_numeric_slot(tmp_path):
    path = write(
        tmp_path / "roster.csv",
        "slot,baker,bread_name\n"
        "one,Sai,Espresso Walnut\n",
    )

    with pytest.raises(ElectionError, match="not a number"):
        load_roster(path)


def test_load_roster_rejects_missing_column(tmp_path):
    path = write(tmp_path / "roster.csv", "slot,baker\n1,Olivia\n")

    with pytest.raises(ElectionError, match="bread_name"):
        load_roster(path)
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `pytest 2026/test_star_core.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'star_core'`

- [ ] **Step 4: Write the implementation**

Write `2026/star_core.py`:

```python
"""STAR voting for the Banana Bread Off.

Implements Score Then Automatic Runoff exactly as published by starvoting.org
and the Equal Vote Coalition: scores are summed (never averaged), the two
highest totals are the finalists, and each ballot's full vote goes to whichever
finalist it scored higher.

A blank is a zero, not an abstention. Competitor identity lives in roster.csv
and never appears in the form, so a roster change cannot move a form column.

Standard library only, so the rules can be tested without pandas or a notebook.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass

MIN_SCORE = 0
MAX_SCORE = 5

#: The only pattern used to find slot columns in the form export. Baker names
#: never appear in a column header, which is what made the 2025 parser fragile.
ENTRY_COLUMN = re.compile(r"^Entry (\d+)$")


class ElectionError(Exception):
    """Input data that cannot be trusted. Never silently corrected."""


@dataclass(frozen=True)
class Entry:
    """One loaf. A baker with two loaves has two independent entries."""

    slot: int
    baker: str
    bread_name: str

    @property
    def label(self) -> str:
        return f"{self.bread_name} ({self.baker})"


def load_roster(path) -> list[Entry]:
    """Read roster.csv. Slots listed here compete; everything else is unused."""
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        missing = {"slot", "baker", "bread_name"} - set(reader.fieldnames or [])
        if missing:
            raise ElectionError(
                f"roster is missing column(s): {', '.join(sorted(missing))}"
            )

        entries: list[Entry] = []
        seen: set[int] = set()
        for line_no, row in enumerate(reader, start=2):
            raw_slot = (row["slot"] or "").strip()
            try:
                slot = int(raw_slot)
            except ValueError:
                raise ElectionError(
                    f"roster line {line_no}: slot {raw_slot!r} is not a number"
                ) from None
            if slot in seen:
                raise ElectionError(f"roster line {line_no}: duplicate slot {slot}")
            seen.add(slot)
            entries.append(
                Entry(
                    slot=slot,
                    baker=(row["baker"] or "").strip(),
                    bread_name=(row["bread_name"] or "").strip(),
                )
            )
    return entries
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `pytest 2026/test_star_core.py -v`
Expected: 5 passed

- [ ] **Step 6: Create the starter roster**

Write `2026/roster.csv`. These are placeholder rows the host replaces on the night:

```csv
slot,baker,bread_name
1,Example Baker,Example Loaf
2,Another Baker,Another Loaf
```

- [ ] **Step 7: Commit**

```bash
git add 2026/star_core.py 2026/test_star_core.py 2026/roster.csv 2026/requirements-dev.txt
git commit -m "feat: roster loading with fail-loud validation"
```

---

## Task 2: Form response parsing

**Files:**
- Modify: `2026/star_core.py` (append `FormResponses`, `load_ballots`)
- Modify: `2026/test_star_core.py` (append tests)

**Interfaces:**
- Consumes: `ElectionError`, `ENTRY_COLUMN`, `MIN_SCORE`, `MAX_SCORE` from Task 1.
- Produces: `Ballot = dict[int, int]` (slot → score, blanks omitted at this stage), `FormResponses(slots: tuple[int, ...], ballots: tuple[Ballot, ...])`, and `load_ballots(path) -> FormResponses`.

**Why this matters:** this single regex replaces the six fallback patterns, the unicode normalization, and the smart-quote handling in the 2025 `parse_banana_bread_csv`. All of that existed only because baker names were embedded in column headers.

- [ ] **Step 1: Write the failing tests**

Append to `test_star_core.py`:

```python
from star_core import FormResponses, load_ballots


def test_load_ballots_finds_entry_columns_and_omits_blanks(tmp_path):
    path = write(
        tmp_path / "responses.csv",
        "Timestamp,Entry 1,Entry 2,Entry 3\n"
        "2026-08-01 19:05:00,5,,3\n"
        "2026-08-01 20:11:00,2,4,1\n",
    )

    responses = load_ballots(path)

    assert responses.slots == (1, 2, 3)
    assert responses.ballots == ({1: 5, 3: 3}, {1: 2, 2: 4, 3: 1})


def test_load_ballots_keeps_an_explicit_zero_distinct_from_a_blank(tmp_path):
    """A guest who tastes a loaf and scores it 0 is not the same as a blank
    here. Both become 0 for the election, but only the explicit 0 counts as a
    tasting for reporting."""
    path = write(
        tmp_path / "responses.csv",
        "Timestamp,Entry 1,Entry 2\n"
        "2026-08-01 19:05:00,0,\n",
    )

    responses = load_ballots(path)

    assert responses.ballots == ({1: 0},)


def test_load_ballots_ignores_non_entry_columns(tmp_path):
    path = write(
        tmp_path / "responses.csv",
        "Timestamp,Entry 1,Any comments?\n"
        "2026-08-01 19:05:00,4,lovely\n",
    )

    responses = load_ballots(path)

    assert responses.slots == (1,)
    assert responses.ballots == ({1: 4},)


def test_load_ballots_keeps_an_all_blank_row_as_a_ballot(tmp_path):
    path = write(
        tmp_path / "responses.csv",
        "Timestamp,Entry 1,Entry 2\n2026-08-01 19:05:00,,\n",
    )

    assert load_ballots(path).ballots == ({},)


def test_load_ballots_rejects_score_above_max(tmp_path):
    path = write(
        tmp_path / "responses.csv",
        "Timestamp,Entry 1\n2026-08-01 19:05:00,7\n",
    )

    with pytest.raises(ElectionError, match="row 2.*Entry 1.*outside 0-5"):
        load_ballots(path)


def test_load_ballots_rejects_non_numeric_score(tmp_path):
    path = write(
        tmp_path / "responses.csv",
        "Timestamp,Entry 1\n2026-08-01 19:05:00,delicious\n",
    )

    with pytest.raises(ElectionError, match="not a whole number"):
        load_ballots(path)


def test_load_ballots_rejects_export_with_no_entry_columns(tmp_path):
    path = write(tmp_path / "responses.csv", "Timestamp,Name\n2026-08-01,Ana\n")

    with pytest.raises(ElectionError, match="no 'Entry N' columns"):
        load_ballots(path)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest 2026/test_star_core.py -v`
Expected: FAIL with `ImportError: cannot import name 'FormResponses' from 'star_core'`

- [ ] **Step 3: Write the implementation**

Append to `star_core.py`, after `Entry`:

```python
#: One ballot: slot number to score. Before zero-filling, only scored slots
#: are present; after prepare_ballots, every competing slot is present.
Ballot = dict[int, int]


@dataclass(frozen=True)
class FormResponses:
    """The form export. `slots` is every 'Entry N' column that exists on the
    form, whether or not a bread was ever assigned to it."""

    slots: tuple[int, ...]
    ballots: tuple[Ballot, ...]
```

And append this function at the end of the module:

```python
def load_ballots(path) -> FormResponses:
    """Read the Google Form responses export.

    Blank cells are omitted rather than zero-filled, so tasting counts can be
    derived later. The election itself treats them as zeros.
    """
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        columns: dict[str, int] = {}
        for name in reader.fieldnames or []:
            match = ENTRY_COLUMN.match(name.strip())
            if match:
                columns[name] = int(match.group(1))
        if not columns:
            raise ElectionError(
                "no 'Entry N' columns found in the responses export"
            )

        ballots: list[Ballot] = []
        for row_no, row in enumerate(reader, start=2):
            ballot: Ballot = {}
            for name, slot in columns.items():
                raw = (row.get(name) or "").strip()
                if not raw:
                    continue
                try:
                    score = int(raw)
                except ValueError:
                    raise ElectionError(
                        f"row {row_no}, {name!r}: "
                        f"score {raw!r} is not a whole number"
                    ) from None
                if not MIN_SCORE <= score <= MAX_SCORE:
                    raise ElectionError(
                        f"row {row_no}, {name!r}: score {score} is outside "
                        f"{MIN_SCORE}-{MAX_SCORE}"
                    )
                ballot[slot] = score
            ballots.append(ballot)

    return FormResponses(
        slots=tuple(sorted(columns.values())), ballots=tuple(ballots)
    )
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest 2026/test_star_core.py -v`
Expected: 12 passed

- [ ] **Step 5: Commit**

```bash
git add 2026/star_core.py 2026/test_star_core.py
git commit -m "feat: parse form responses by slot number, not baker name"
```

---

## Task 3: Roster join, zero-filling, and the 2025 regression test

**Files:**
- Modify: `2026/star_core.py`
- Modify: `2026/test_star_core.py`

**Interfaces:**
- Consumes: `Entry`, `FormResponses`, `Ballot`, `ElectionError`.
- Produces: `validate_roster_against_form(responses, entries) -> None`, `prepare_ballots(responses, entries) -> list[Ballot]`, `unused_slots(responses, entries) -> list[int]`, `tasting_counts(responses, entries) -> dict[int, int]`.

**This task contains the regression test for last year's bug.** Everything else in the plan is ordinary; this is the part that has to be right.

- [ ] **Step 1: Write the failing tests**

Append to `test_star_core.py`:

```python
from star_core import (
    prepare_ballots,
    tasting_counts,
    unused_slots,
    validate_roster_against_form,
)

ROSTER_THREE = [
    Entry(slot=1, baker="Olivia", bread_name="Nutella Swirl"),
    Entry(slot=2, baker="Sai", bread_name="Espresso Walnut"),
    Entry(slot=3, baker="Alex", bread_name="Chocolate Chip"),
]


def test_prepare_ballots_fills_blanks_with_zero():
    responses = FormResponses(slots=(1, 2, 3), ballots=({1: 5, 3: 2},))

    assert prepare_ballots(responses, ROSTER_THREE) == [{1: 5, 2: 0, 3: 2}]


def test_prepare_ballots_drops_slots_with_no_roster_entry():
    """Slots 4-12 exist on the form all night. Nobody baked for them."""
    responses = FormResponses(slots=(1, 2, 3, 4), ballots=({1: 5, 4: 3},))

    assert prepare_ballots(responses, ROSTER_THREE) == [{1: 5, 2: 0, 3: 0}]


def test_unused_slots_reports_form_slots_nobody_baked_for():
    responses = FormResponses(slots=(1, 2, 3, 4, 5), ballots=())

    assert unused_slots(responses, ROSTER_THREE) == [4, 5]


def test_late_entry_scores_are_never_misattributed():
    """2025 regression.

    Alex arrived late and took slot 3 — a card in the middle of the table, not
    the last one. Early ballots therefore have a GAP at slot 3 while still
    carrying a score for slot 4. In 2025 the form was edited at this moment,
    columns shifted, and two bakers' scores had to be swapped by hand for rows
    0-5.

    The gap is what gives this test its teeth: a positional join that zipped
    slot numbers against ballot values in order would slide slot 4's score onto
    slot 3 and leave slot 4 empty. Every score must stay on the slot it was cast
    against, and slot 3 must read zero on the early ballots.
    """
    roster = [
        Entry(slot=1, baker="Olivia", bread_name="Nutella Swirl"),
        Entry(slot=2, baker="Sai", bread_name="Espresso Walnut"),
        Entry(slot=3, baker="Alex", bread_name="Chocolate Chip"),
        Entry(slot=4, baker="Priya", bread_name="Brown Butter"),
    ]
    responses = FormResponses(
        slots=(1, 2, 3, 4),
        ballots=(
            {1: 5, 2: 1, 4: 3},          # 19:05, before Alex arrived
            {1: 4, 2: 2, 4: 2},          # 19:40, before Alex arrived
            {1: 3, 2: 3, 3: 5, 4: 1},    # 20:50, after Alex arrived
        ),
    )

    prepared = prepare_ballots(responses, roster)

    assert prepared == [
        {1: 5, 2: 1, 3: 0, 4: 3},
        {1: 4, 2: 2, 3: 0, 4: 2},
        {1: 3, 2: 3, 3: 5, 4: 1},
    ]


def test_tasting_counts_ignore_blanks_but_count_explicit_zeros():
    responses = FormResponses(
        slots=(1, 2, 3),
        ballots=({1: 5, 2: 0}, {1: 4}, {}),
    )

    assert tasting_counts(responses, ROSTER_THREE) == {1: 2, 2: 1, 3: 0}


def test_validate_rejects_roster_slot_the_form_has_no_column_for():
    responses = FormResponses(slots=(1, 2), ballots=())

    with pytest.raises(ElectionError, match=r"under-provisioned"):
        validate_roster_against_form(responses, ROSTER_THREE)


def test_validate_rejects_fewer_than_two_entries():
    responses = FormResponses(slots=(1, 2, 3), ballots=())

    with pytest.raises(ElectionError, match="at least 2"):
        validate_roster_against_form(responses, ROSTER_THREE[:1])
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest 2026/test_star_core.py -v`
Expected: FAIL with `ImportError: cannot import name 'prepare_ballots' from 'star_core'`

- [ ] **Step 3: Write the implementation**

Append to `star_core.py`:

```python
def validate_roster_against_form(
    responses: FormResponses, entries: list[Entry]
) -> None:
    """Refuse to run on data that cannot be trusted."""
    if len(entries) < 2:
        raise ElectionError(
            f"need at least 2 competing entries, roster has {len(entries)}"
        )
    missing = sorted(e.slot for e in entries if e.slot not in responses.slots)
    if missing:
        raise ElectionError(
            f"roster lists slot(s) {missing} but the form has no matching "
            "'Entry N' column — the form was under-provisioned"
        )


def prepare_ballots(
    responses: FormResponses, entries: list[Entry]
) -> list[Ballot]:
    """Zero-fill blanks and drop slots nobody baked for.

    A blank is a zero: canonical STAR treats an unscored candidate as a last
    choice, not an abstention.
    """
    slots = [entry.slot for entry in entries]
    return [
        {slot: ballot.get(slot, 0) for slot in slots}
        for ballot in responses.ballots
    ]


def unused_slots(responses: FormResponses, entries: list[Entry]) -> list[int]:
    """Form slots with no roster entry. Reported, never scored."""
    return sorted(set(responses.slots) - {entry.slot for entry in entries})


def tasting_counts(
    responses: FormResponses, entries: list[Entry]
) -> dict[int, int]:
    """How many guests actually scored each entry.

    Read from the raw responses, because after zero-filling a blank and a
    genuine 0 are indistinguishable. Reporting only — never affects ranking.
    """
    return {
        entry.slot: sum(
            1 for ballot in responses.ballots if entry.slot in ballot
        )
        for entry in entries
    }
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest 2026/test_star_core.py -v`
Expected: 19 passed

- [ ] **Step 5: Commit**

```bash
git add 2026/star_core.py 2026/test_star_core.py
git commit -m "feat: roster join with 2025 late-arrival regression test"
```

---

## Task 4: Scoring round

**Files:**
- Modify: `2026/star_core.py`
- Modify: `2026/test_star_core.py`

**Interfaces:**
- Consumes: `Entry`, `Ballot`.
- Produces: `ScoreRow(slot: int, total_score: int)` and `score_round(ballots, entries) -> list[ScoreRow]`, sorted by total score descending, then slot ascending for deterministic ordering.

- [ ] **Step 1: Write the failing tests**

Append to `test_star_core.py`:

```python
from star_core import ScoreRow, score_round


def test_score_round_sums_and_never_averages():
    """Canonical STAR adds up the stars.

    Slots 1 and 3 both average 5.0 across the ballots that scored them, so
    averaging would tie them. Summing ranks slot 1 first, which is the method
    as specified.
    """
    ballots = [
        {1: 5, 2: 3, 3: 0},
        {1: 5, 2: 3, 3: 0},
        {1: 0, 2: 3, 3: 5},
    ]

    assert score_round(ballots, ROSTER_THREE) == [
        ScoreRow(slot=1, total_score=10),
        ScoreRow(slot=2, total_score=9),
        ScoreRow(slot=3, total_score=5),
    ]


def test_score_round_orders_by_total_descending():
    ballots = [{1: 1, 2: 5, 3: 3}]

    assert [row.slot for row in score_round(ballots, ROSTER_THREE)] == [2, 3, 1]


def test_score_round_breaks_equal_totals_by_slot_for_determinism():
    ballots = [{1: 4, 2: 4, 3: 4}]

    assert [row.slot for row in score_round(ballots, ROSTER_THREE)] == [1, 2, 3]


def test_score_round_counts_a_zero_filled_blank_against_the_entry():
    """The blank-is-zero tradeoff: a loaf tasted by one guest who loved it
    loses to a loaf tasted by three who merely liked it."""
    ballots = [{1: 5, 2: 3, 3: 0}, {1: 0, 2: 3, 3: 0}, {1: 0, 2: 3, 3: 0}]

    scores = {row.slot: row.total_score for row in score_round(ballots, ROSTER_THREE)}

    assert scores[1] == 5
    assert scores[2] == 9
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest 2026/test_star_core.py -v`
Expected: FAIL with `ImportError: cannot import name 'ScoreRow' from 'star_core'`

- [ ] **Step 3: Write the implementation**

Append to `star_core.py`:

```python
@dataclass(frozen=True)
class ScoreRow:
    """One entry's scoring-round total."""

    slot: int
    total_score: int


def score_round(ballots: list[Ballot], entries: list[Entry]) -> list[ScoreRow]:
    """Add up the scores for each entry, highest first.

    Summed, never averaged: averaging would be a different voting method.
    Ties are ordered by slot so the output is deterministic; genuine ties are
    resolved by select_finalists, not here.
    """
    rows = [
        ScoreRow(
            slot=entry.slot,
            total_score=sum(ballot[entry.slot] for ballot in ballots),
        )
        for entry in entries
    ]
    return sorted(rows, key=lambda row: (-row.total_score, row.slot))
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest 2026/test_star_core.py -v`
Expected: 23 passed

- [ ] **Step 5: Commit**

```bash
git add 2026/star_core.py 2026/test_star_core.py
git commit -m "feat: scoring round sums scores, highest first"
```

---

## Task 5: Head-to-head comparison and finalist selection

**Files:**
- Modify: `2026/star_core.py`
- Modify: `2026/test_star_core.py`

**Interfaces:**
- Consumes: `Ballot`, `ScoreRow`.
- Produces: `HeadToHead(prefers_a: int, prefers_b: int, no_preference: int)`, `Finalists(slot_a: int, slot_b: int)`, `TrueTie(stage: str, slots: tuple[int, ...])`, `head_to_head(ballots, slot_a, slot_b) -> HeadToHead`, `select_finalists(ballots, scores) -> Finalists | TrueTie`.

`TrueTie.stage` is `"scoring"` here and `"runoff"` in Task 6.

- [ ] **Step 1: Write the failing tests**

Append to `test_star_core.py`:

```python
from star_core import Finalists, HeadToHead, TrueTie, head_to_head, select_finalists


def test_head_to_head_counts_preferences_and_no_preference():
    ballots = [
        {1: 5, 2: 3},   # prefers 1
        {1: 2, 2: 4},   # prefers 2
        {1: 4, 2: 4},   # no preference
        {1: 0, 2: 0},   # no preference: disliked both equally
    ]

    assert head_to_head(ballots, 1, 2) == HeadToHead(
        prefers_a=1, prefers_b=1, no_preference=2
    )


def test_select_finalists_takes_the_two_highest_totals():
    ballots = [{1: 5, 2: 3, 3: 1}]
    scores = score_round(ballots, ROSTER_THREE)

    assert select_finalists(ballots, scores) == Finalists(slot_a=1, slot_b=2)


def test_two_entries_tied_for_first_are_simply_the_finalists():
    """No tie-break needed: both advance anyway."""
    ballots = [{1: 5, 2: 5, 3: 1}]
    scores = score_round(ballots, ROSTER_THREE)

    assert select_finalists(ballots, scores) == Finalists(slot_a=1, slot_b=2)


def test_tie_for_second_is_broken_by_head_to_head_preference():
    """Slots 2 and 3 both total 5. Two ballots of three prefer slot 3
    head-to-head, so slot 3 takes the second finalist place."""
    ballots = [
        {1: 5, 2: 5, 3: 2},
        {1: 5, 2: 0, 3: 2},
        {1: 5, 2: 0, 3: 1},
    ]
    scores = score_round(ballots, ROSTER_THREE)
    assert scores[1].total_score == scores[2].total_score == 5
    assert head_to_head(ballots, 3, 2).prefers_a == 2

    assert select_finalists(ballots, scores) == Finalists(slot_a=1, slot_b=3)


def test_three_way_tie_for_first_is_broken_by_head_to_head_wins():
    """All three total 12. Slots 1 and 2 each win one head-to-head matchup and
    slot 3 wins none, so 1 and 2 advance."""
    ballots = [
        {1: 5, 2: 4, 3: 3},
        {1: 5, 2: 4, 3: 3},
        {1: 2, 2: 4, 3: 3},
        {1: 0, 2: 0, 3: 3},
    ]
    scores = score_round(ballots, ROSTER_THREE)
    assert {row.total_score for row in scores} == {12}

    assert select_finalists(ballots, scores) == Finalists(slot_a=1, slot_b=2)


def test_three_way_tie_no_ballot_can_separate_is_a_true_tie():
    """All three total 12 and every head-to-head matchup is 1-1, so the
    ballots cannot produce a cut. The host draws lots."""
    ballots = [
        {1: 5, 2: 4, 3: 3},
        {1: 3, 2: 4, 3: 5},
        {1: 4, 2: 4, 3: 4},
    ]
    scores = score_round(ballots, ROSTER_THREE)
    assert {row.total_score for row in scores} == {12}

    assert select_finalists(ballots, scores) == TrueTie(
        stage="scoring", slots=(1, 2, 3), places=2, qualified=()
    )


def test_asymmetric_scoring_tie_names_the_entry_that_already_qualified():
    """Three entries tie for first on 13 points. Head-to-head gives slot 3 its
    finalist place outright, but slots 2 and 4 cannot be separated for the
    remaining place. The host must be told that slot 3 is already in and that
    the draw fills exactly one place — otherwise slot 3 vanishes from a result
    it earned."""
    roster = [
        Entry(slot=1, baker="Olivia", bread_name="Nutella Swirl"),
        Entry(slot=2, baker="Sai", bread_name="Espresso Walnut"),
        Entry(slot=3, baker="Alex", bread_name="Chocolate Chip"),
        Entry(slot=4, baker="Priya", bread_name="Brown Butter"),
    ]
    ballots = [
        {1: 5, 2: 4, 3: 4, 4: 4},
        {1: 0, 2: 3, 3: 5, 4: 0},
        {1: 3, 2: 1, 3: 4, 4: 4},
        {1: 4, 2: 5, 3: 0, 4: 5},
    ]
    scores = score_round(ballots, roster)
    assert [row.total_score for row in scores] == [13, 13, 13, 12]

    assert select_finalists(ballots, scores) == TrueTie(
        stage="scoring", slots=(2, 4), places=1, qualified=(3,)
    )


def test_unbreakable_scoring_tie_returns_true_tie_and_never_picks_randomly():
    """Slots 2 and 3 tie for second on 6 points each, and every ballot scores
    them identically, so head-to-head cannot separate them either."""
    ballots = [{1: 5, 2: 3, 3: 3}, {1: 5, 2: 3, 3: 3}]
    scores = score_round(ballots, ROSTER_THREE)

    result = select_finalists(ballots, scores)

    assert result == TrueTie(
        stage="scoring", slots=(2, 3), places=1, qualified=(1,)
    )
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest 2026/test_star_core.py -v`
Expected: FAIL with `ImportError: cannot import name 'Finalists' from 'star_core'`

- [ ] **Step 3: Write the implementation**

Append to `star_core.py`:

```python
@dataclass(frozen=True)
class HeadToHead:
    """How many ballots preferred each of two entries.

    Ballots scoring both the same are 'no preference' and are excluded from
    the runoff totals, per the official rules.
    """

    prefers_a: int
    prefers_b: int
    no_preference: int


@dataclass(frozen=True)
class Finalists:
    slot_a: int
    slot_b: int


@dataclass(frozen=True)
class TrueTie:
    """A tie the ballots cannot resolve. The host draws lots.

    Deliberately not resolved in code: an automatic random pick would be
    unauditable, and drawing lots is a better party moment.

    `slots` are the contested entries to draw between. `places` is how many
    positions the draw fills. `qualified` names entries that already secured a
    place outright and are NOT part of the draw — without it an asymmetric tie
    would silently lose the entry that won its place.
    """

    stage: str  # "scoring" or "runoff"
    slots: tuple[int, ...]
    places: int = 1
    qualified: tuple[int, ...] = ()


def head_to_head(ballots: list[Ballot], slot_a: int, slot_b: int) -> HeadToHead:
    """Compare two entries within each ballot."""
    prefers_a = prefers_b = no_preference = 0
    for ballot in ballots:
        score_a, score_b = ballot[slot_a], ballot[slot_b]
        if score_a > score_b:
            prefers_a += 1
        elif score_b > score_a:
            prefers_b += 1
        else:
            no_preference += 1
    return HeadToHead(prefers_a, prefers_b, no_preference)


def _beats(ballots: list[Ballot], slot_a: int, slot_b: int) -> bool:
    result = head_to_head(ballots, slot_a, slot_b)
    return result.prefers_a > result.prefers_b


def _break_scoring_tie(
    ballots: list[Ballot], slots: list[int], needed: int
) -> list[int] | TrueTie:
    """Pick `needed` entries from a tied group by head-to-head wins.

    Equal Vote Coalition rule: a scoring-round tie is broken in favour of the
    entry preferred by more voters head-to-head. If the cut still cannot be
    made cleanly, it is a true tie.
    """
    wins = {
        slot: sum(1 for other in slots if other != slot and _beats(ballots, slot, other))
        for slot in slots
    }
    ranked = sorted(slots, key=lambda slot: (-wins[slot], slot))

    if needed < len(ranked) and wins[ranked[needed - 1]] == wins[ranked[needed]]:
        cutoff = wins[ranked[needed - 1]]
        qualified = tuple(slot for slot in ranked if wins[slot] > cutoff)
        contested = tuple(sorted(slot for slot in ranked if wins[slot] == cutoff))
        return TrueTie(
            stage="scoring",
            slots=contested,
            places=needed - len(qualified),
            qualified=qualified,
        )
    return ranked[:needed]


def select_finalists(
    ballots: list[Ballot], scores: list[ScoreRow]
) -> Finalists | TrueTie:
    """The two highest-scoring entries advance to the runoff."""
    top_total = scores[0].total_score
    tied_top = [row.slot for row in scores if row.total_score == top_total]

    if len(tied_top) == 2:
        return Finalists(slot_a=tied_top[0], slot_b=tied_top[1])

    if len(tied_top) > 2:
        chosen = _break_scoring_tie(ballots, tied_top, needed=2)
        if isinstance(chosen, TrueTie):
            return chosen
        return Finalists(slot_a=chosen[0], slot_b=chosen[1])

    rest = scores[1:]
    second_total = rest[0].total_score
    tied_second = [row.slot for row in rest if row.total_score == second_total]

    if len(tied_second) == 1:
        return Finalists(slot_a=scores[0].slot, slot_b=tied_second[0])

    chosen = _break_scoring_tie(ballots, tied_second, needed=1)
    if isinstance(chosen, TrueTie):
        # _break_scoring_tie never saw the outright first place, so add it.
        return TrueTie(
            stage=chosen.stage,
            slots=chosen.slots,
            places=chosen.places,
            qualified=(scores[0].slot,) + chosen.qualified,
        )
    return Finalists(slot_a=scores[0].slot, slot_b=chosen[0])
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest 2026/test_star_core.py -v`
Expected: 31 passed

- [ ] **Step 5: Commit**

```bash
git add 2026/star_core.py 2026/test_star_core.py
git commit -m "feat: finalist selection with Equal Vote Coalition tie-breaks"
```

---

## Task 6: Automatic runoff and full election

**Files:**
- Modify: `2026/star_core.py`
- Modify: `2026/test_star_core.py`

**Interfaces:**
- Consumes: everything from Tasks 1–5.
- Produces: `RunoffResult(winner_slot, finalist_a, finalist_b, votes_a, votes_b, no_preference, decided_by)`, `ElectionResult(scores, finalists, runoff, winner, unused_slots, n_ballots)`, `runoff(ballots, scores, slot_a, slot_b) -> RunoffResult | TrueTie`, `run_election(responses, roster) -> ElectionResult | TrueTie`.

`decided_by` is `"runoff"` or `"runoff_tie_higher_score"`. `ElectionResult.winner` is an `Entry`.

- [ ] **Step 1: Write the failing tests**

Append to `test_star_core.py`:

```python
from hypothesis import given
from hypothesis import strategies as st

from star_core import ElectionResult, RunoffResult, run_election, runoff


def test_runoff_gives_each_ballot_one_vote_to_its_preferred_finalist():
    """Ballots scoring both finalists equally are 'no preference' and are
    excluded from the vote totals."""
    ballots = [
        {1: 5, 2: 4, 3: 0},
        {1: 4, 2: 5, 3: 0},
        {1: 5, 2: 1, 3: 0},
        {1: 3, 2: 3, 3: 0},
    ]
    scores = score_round(ballots, ROSTER_THREE)

    result = runoff(ballots, scores, 1, 2)

    assert result == RunoffResult(
        winner_slot=1,
        finalist_a=1,
        finalist_b=2,
        votes_a=2,
        votes_b=1,
        no_preference=1,
        decided_by="runoff",
    )


def test_runoff_winner_can_be_the_lower_scoring_finalist():
    """The whole point of the automatic runoff, and the reason we cannot just
    rank by total: slot 2 leads the scoring round 21-14, but more ballots
    prefer slot 1, so slot 1 wins."""
    ballots = [
        {1: 5, 2: 4, 3: 0},
        {1: 5, 2: 4, 3: 0},
        {1: 0, 2: 5, 3: 0},
        {1: 0, 2: 5, 3: 0},
        {1: 4, 2: 3, 3: 0},
    ]
    scores = score_round(ballots, ROSTER_THREE)
    assert (scores[0].slot, scores[0].total_score) == (2, 21)
    assert (scores[1].slot, scores[1].total_score) == (1, 14)

    result = runoff(ballots, scores, 2, 1)

    assert result.winner_slot == 1
    assert (result.votes_a, result.votes_b) == (2, 3)
    assert result.decided_by == "runoff"


def test_runoff_tie_is_broken_by_higher_total_score():
    ballots = [{1: 5, 2: 0, 3: 0}, {1: 0, 2: 4, 3: 0}]
    scores = score_round(ballots, ROSTER_THREE)

    result = runoff(ballots, scores, 1, 2)

    assert result.votes_a == result.votes_b == 1
    assert result.winner_slot == 1
    assert result.decided_by == "runoff_tie_higher_score"


def test_unbreakable_runoff_tie_returns_true_tie():
    ballots = [{1: 5, 2: 0, 3: 0}, {1: 0, 2: 5, 3: 0}]
    scores = score_round(ballots, ROSTER_THREE)

    assert runoff(ballots, scores, 1, 2) == TrueTie(stage="runoff", slots=(1, 2))


def test_run_election_reveals_the_winning_entry_with_names():
    responses = FormResponses(
        slots=(1, 2, 3, 4),
        ballots=({1: 5, 2: 1, 3: 0}, {1: 5, 2: 2, 3: 1}, {1: 4, 2: 0, 3: 0}),
    )

    result = run_election(responses, ROSTER_THREE)

    assert isinstance(result, ElectionResult)
    assert result.winner == ROSTER_THREE[0]
    assert result.winner.label == "Nutella Swirl (Olivia)"
    assert result.unused_slots == [4]
    assert result.n_ballots == 3


def test_run_election_lets_one_baker_enter_two_loaves_independently():
    """Alex's two loaves compete separately and are never combined."""
    roster = [
        Entry(slot=1, baker="Olivia", bread_name="Nutella Swirl"),
        Entry(slot=2, baker="Alex", bread_name="Chocolate Chip"),
        Entry(slot=3, baker="Alex", bread_name="Espresso Walnut"),
    ]
    responses = FormResponses(
        slots=(1, 2, 3),
        ballots=({1: 3, 2: 2, 3: 5}, {1: 3, 2: 2, 3: 5}),
    )

    result = run_election(responses, roster)

    assert result.winner.bread_name == "Espresso Walnut"
    # Combining Alex's loaves would give 14 and wrongly beat Olivia's 6.
    totals = {row.slot: row.total_score for row in result.scores}
    assert totals == {1: 6, 2: 4, 3: 10}


def test_run_election_propagates_a_true_tie():
    responses = FormResponses(slots=(1, 2), ballots=({1: 5, 2: 5},))
    roster = ROSTER_THREE[:2]

    assert run_election(responses, roster) == TrueTie(stage="runoff", slots=(1, 2))


@given(
    st.lists(
        st.lists(st.integers(min_value=0, max_value=5), min_size=3, max_size=3),
        min_size=1,
        max_size=12,
    )
)
def test_winner_is_always_a_competing_entry(rows):
    responses = FormResponses(
        slots=(1, 2, 3),
        ballots=tuple({1: r[0], 2: r[1], 3: r[2]} for r in rows),
    )

    result = run_election(responses, ROSTER_THREE)

    if isinstance(result, ElectionResult):
        assert result.winner in ROSTER_THREE


@given(
    st.lists(
        st.lists(st.integers(min_value=0, max_value=5), min_size=3, max_size=3),
        min_size=1,
        max_size=12,
    )
)
def test_runoff_winner_is_always_one_of_the_two_finalists(rows):
    responses = FormResponses(
        slots=(1, 2, 3),
        ballots=tuple({1: r[0], 2: r[1], 3: r[2]} for r in rows),
    )

    result = run_election(responses, ROSTER_THREE)

    if isinstance(result, ElectionResult):
        assert result.winner.slot in (
            result.finalists.slot_a,
            result.finalists.slot_b,
        )
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest 2026/test_star_core.py -v`
Expected: FAIL with `ImportError: cannot import name 'RunoffResult' from 'star_core'`

- [ ] **Step 3: Write the implementation**

Append to `star_core.py`:

```python
@dataclass(frozen=True)
class RunoffResult:
    """The automatic runoff between the two finalists."""

    winner_slot: int
    finalist_a: int
    finalist_b: int
    votes_a: int
    votes_b: int
    no_preference: int
    decided_by: str  # "runoff" or "runoff_tie_higher_score"


@dataclass(frozen=True)
class ElectionResult:
    scores: list[ScoreRow]
    finalists: Finalists
    runoff: RunoffResult
    winner: Entry
    unused_slots: list[int]
    n_ballots: int


def runoff(
    ballots: list[Ballot], scores: list[ScoreRow], slot_a: int, slot_b: int
) -> RunoffResult | TrueTie:
    """Each ballot's full vote goes to the finalist it scored higher.

    A runoff tie is broken by the higher scoring-round total, per the Equal
    Vote Coalition rules.
    """
    preference = head_to_head(ballots, slot_a, slot_b)
    totals = {row.slot: row.total_score for row in scores}

    if preference.prefers_a != preference.prefers_b:
        winner = slot_a if preference.prefers_a > preference.prefers_b else slot_b
        decided_by = "runoff"
    elif totals[slot_a] != totals[slot_b]:
        winner = slot_a if totals[slot_a] > totals[slot_b] else slot_b
        decided_by = "runoff_tie_higher_score"
    else:
        return TrueTie(stage="runoff", slots=(slot_a, slot_b))

    return RunoffResult(
        winner_slot=winner,
        finalist_a=slot_a,
        finalist_b=slot_b,
        votes_a=preference.prefers_a,
        votes_b=preference.prefers_b,
        no_preference=preference.no_preference,
        decided_by=decided_by,
    )


def run_election(
    responses: FormResponses, roster: list[Entry]
) -> ElectionResult | TrueTie:
    """Run the whole election: validate, score, pick finalists, run the runoff."""
    validate_roster_against_form(responses, roster)
    ballots = prepare_ballots(responses, roster)
    scores = score_round(ballots, roster)

    finalists = select_finalists(ballots, scores)
    if isinstance(finalists, TrueTie):
        return finalists

    outcome = runoff(ballots, scores, finalists.slot_a, finalists.slot_b)
    if isinstance(outcome, TrueTie):
        return outcome

    winner = next(e for e in roster if e.slot == outcome.winner_slot)
    return ElectionResult(
        scores=scores,
        finalists=finalists,
        runoff=outcome,
        winner=winner,
        unused_slots=unused_slots(responses, roster),
        n_ballots=len(ballots),
    )
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest 2026/test_star_core.py -v`
Expected: 42 passed

- [ ] **Step 5: Commit**

```bash
git add 2026/star_core.py 2026/test_star_core.py
git commit -m "feat: automatic runoff and complete election"
```

---

## Task 7: Notebook and runbook

**Files:**
- Create: `2026/BananaBreadOff2026.ipynb`
- Create: `2026/README.md`
- Modify: `README.md` (repo root — add two index lines only)

**Interfaces:**
- Consumes: `load_roster`, `load_ballots`, `run_election`, `tasting_counts`, `ElectionResult`, `TrueTie` from `star_core`.
- Produces: nothing consumed by other tasks. This is the presentation layer.

**Do not move, rename, or edit `MultiCategorySTARVotingSystem.ipynb`.** The 2025 notebook stays at the repo root exactly as it is.

- [ ] **Step 1: Create the notebook**

Create `2026/BananaBreadOff2026.ipynb` with these cells. Keep it thin — all rules live in `star_core.py`.

Cell 1 (markdown):

```markdown
# 🍌 The Banana Bread Off 2026

STAR voting: score every loaf 0–5, the two highest totals go to an automatic
runoff, and each ballot's full vote goes to whichever finalist it scored higher.

Voting is blind — guests score numbered cards. Names are revealed here.
```

Cell 2 (code) — Colab setup:

```python
# In Colab, clone the repo so star_core is importable.
import os

if not os.path.exists("star_core.py"):
    !git clone --quiet https://github.com/ToyosiAbu/VotingSystems.git
    %cd VotingSystems/2026

import star_core
```

Cell 3 (code) — load:

```python
from star_core import ElectionResult, TrueTie, load_ballots, load_roster, tasting_counts

RESPONSES_CSV = "responses.csv"  # upload the Google Form export
ROSTER_CSV = "roster.csv"

roster = load_roster(ROSTER_CSV)
responses = load_ballots(RESPONSES_CSV)

print(f"{len(responses.ballots)} ballots, {len(roster)} competing entries")
print(f"Form slots: {responses.slots}")
```

Cell 4 (code) — run and reveal:

```python
from star_core import run_election

result = run_election(responses, roster)

if isinstance(result, TrueTie):
    print(f"🎲 TRUE TIE in the {result.stage} round between slots {result.slots}.")
    print("The ballots cannot separate them. Draw lots.")
else:
    by_slot = {entry.slot: entry for entry in roster}
    tastings = tasting_counts(responses, roster)

    print("SCORING ROUND")
    for row in result.scores:
        entry = by_slot[row.slot]
        print(
            f"  {row.total_score:3d} pts  {entry.label}"
            f"  ({tastings[row.slot]} tastings)"
        )

    ro = result.runoff
    print(f"\nRUNOFF: {by_slot[ro.finalist_a].label} "
          f"vs {by_slot[ro.finalist_b].label}")
    print(f"  {ro.votes_a} – {ro.votes_b} "
          f"({ro.no_preference} no preference, via {ro.decided_by})")

    print(f"\n🏆 WINNER: {result.winner.label}")
    if result.unused_slots:
        print(f"\nUnused slots (nobody baked): {result.unused_slots}")
```

Cell 5 (code) — charts:

```python
import matplotlib.pyplot as plt

if isinstance(result, ElectionResult):
    by_slot = {entry.slot: entry for entry in roster}
    labels = [by_slot[row.slot].label for row in result.scores]
    totals = [row.total_score for row in result.scores]
    colors = [
        "#FFD700" if row.slot == result.winner.slot else "#8FB8DE"
        for row in result.scores
    ]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6))

    ax1.barh(labels[::-1], totals[::-1], color=colors[::-1])
    ax1.set_xlabel("Total score")
    ax1.set_title("Scoring round")

    ro = result.runoff
    ax2.bar(
        [by_slot[ro.finalist_a].label, by_slot[ro.finalist_b].label],
        [ro.votes_a, ro.votes_b],
        color=["#FFD700", "#C0C0C0"],
    )
    ax2.set_ylabel("Votes")
    ax2.set_title(f"Automatic runoff ({ro.no_preference} no preference)")

    plt.tight_layout()
    plt.show()
```

- [ ] **Step 2: Verify the notebook runs end to end**

Create a throwaway `2026/responses.csv` matching the starter `2026/roster.csv`, then run all cells:

```bash
printf 'Timestamp,Entry 1,Entry 2,Entry 3\n2026-08-01 19:05:00,5,3,\n2026-08-01 20:11:00,4,2,\n' > 2026/responses.csv
```

Expected: the scoring round shows slot 1 on 9 points and slot 2 on 5, the runoff goes 2–0 to slot 1, `Example Baker` wins, slot 3 is reported unused, and two charts draw without error. Delete `2026/responses.csv` afterwards — it must not be committed.

- [ ] **Step 3: Write the 2026 runbook**

Create `2026/README.md`:

```markdown
# The Banana Bread Off

STAR voting (Score Then Automatic Runoff) for a banana bread competition,
following the rules published by starvoting.org and the Equal Vote Coalition.

## The one rule that matters

**Never edit the Google Form once guests start voting.** The form owns slot
numbers only. Who baked what lives in `roster.csv`, which you edit freely all
night. Because the two never touch, a roster change cannot shift a form column
and misattribute a score.

## Party-night runbook

**Before.** Freeze the form with slots `Entry 1` … `Entry 12`, each a 0–5
linear scale, none required. Print numbered tent cards. Announce the rules:
score 0–5, blank counts as zero, voting closes when the party does.

**During.** A loaf arrives → put a numbered card on it → add one line to
`roster.csv`. Nothing else. A baker withdraws → remove their line, or leave it
and let the loaf compete. Both are safe.

**After.** Download the responses CSV → run `BananaBreadOff2026.ipynb` → charts
and the name reveal.

## How the count works

1. **Scoring round.** Sum each entry's scores. The two highest advance.
2. **Automatic runoff.** Each ballot's full vote goes to whichever finalist it
   scored higher. Equal scores count as no preference.

Ties: the scoring round is broken by head-to-head preference, the runoff by the
higher total score. Anything still tied is a true tie and the host draws lots —
the code will not pick for you.

Scores are summed, never averaged. A blank is a zero, not an abstention: a
widely-tasted loaf beats a rarely-tasted better one. That is canonical STAR and
it is intended.

## Development

From the repo root:

```bash
pip install -r 2026/requirements-dev.txt
pytest 2026/test_star_core.py -v
```

`star_core.py` is stdlib-only and holds every voting rule. The notebook is
presentation only.

Design: `../docs/superpowers/specs/2026-07-27-banana-bread-star-voting-design.md`
```

- [ ] **Step 4: Add two index lines to the root README**

Append to the existing `README.md` at the repo root. Do not remove or reword the
two lines already there:

```markdown

## Projects

- [2026 Banana Bread Off](2026/) — STAR voting, roster decoupled from the ballot
- [2025 Multi-Category STAR](MultiCategorySTARVotingSystem.ipynb) — first version
```

- [ ] **Step 5: Confirm 2025 is untouched**

```bash
git status --short MultiCategorySTARVotingSystem.ipynb
```

Expected: no output. If the 2025 notebook appears as modified, deleted, or
renamed, revert it before committing.

- [ ] **Step 6: Run the full suite one last time**

Run: `pytest 2026/test_star_core.py -v`
Expected: 42 passed

- [ ] **Step 7: Commit**

```bash
git add 2026/BananaBreadOff2026.ipynb 2026/README.md README.md
git commit -m "feat: 2026 notebook and party-night runbook"
```

---

## Self-Review Notes

**Spec coverage.** Every spec section maps to a task: scale and counting → Task 4 and 6; tie-breaking → Tasks 5 and 6; roster/form separation → Tasks 1–3; parsing regex → Task 2; validation table → Tasks 1–3; blank-is-zero → Task 3; dropouts (no mechanism) → covered by `unused_slots` and roster editing, no code path, as specified; testing section → distributed across all tasks; runbook → Task 7.

**Fixture arithmetic is verified.** Every score total, head-to-head split, and tie-break outcome asserted in this plan was computed and checked before writing, not reasoned about in prose. Two fixtures were wrong in the first draft and were replaced: a runoff test whose preference split was actually 1–1 (so it would have resolved by total score, not by preference), and a tie-for-second test whose two entries were in fact head-to-head unbreakable. If a test fails during implementation, suspect the implementation first — but re-check the arithmetic before changing an expectation.

**Test count checkpoints.** 5 → 12 → 19 → 23 → 31 → 42. If a task's count does not match, a test was dropped or duplicated.

**Not covered, by design.** Deduplication of repeat submissions (accepted risk, spec §Voter identity), making late entries competitive (explicit non-goal), and any multi-category award (removed from 2025).
