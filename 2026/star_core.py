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


#: One ballot: slot number to score. Before zero-filling, only scored slots
#: are present; after prepare_ballots, every competing slot is present.
Ballot = dict[int, int]


@dataclass(frozen=True)
class FormResponses:
    """The form export. `slots` is every 'Entry N' column that exists on the
    form, whether or not a bread was ever assigned to it."""

    slots: tuple[int, ...]
    ballots: tuple[Ballot, ...]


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
