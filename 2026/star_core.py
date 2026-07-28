"""STAR voting for the Banana Bread Off.

Implements Score Then Automatic Runoff exactly as published by starvoting.org
and the Equal Vote Coalition: scores are summed (never averaged), the two
highest totals are the finalists, and each ballot's full vote goes to whichever
finalist it scored higher.

A blank is a zero, not an abstention. Competitor identity lives in the roster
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
BREAD_COLUMN = re.compile(r"^Banana Bread (\d+)$")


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
    """The form export. `slots` is every 'Banana Bread N' column that exists on
    the form, whether or not a bread was ever assigned to it."""

    slots: tuple[int, ...]
    ballots: tuple[Ballot, ...]


def load_roster(path) -> list[Entry]:
    """Read roster.csv. Slots listed here compete; everything else is unused."""
    # utf-8-sig: a roster saved from Excel or Numbers carries a BOM, which would
    # otherwise make the first header read '﻿slot' and the column look missing.
    with open(path, newline="", encoding="utf-8-sig") as handle:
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
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)

        # Two header *positions* can claim one slot — either two distinct
        # spellings ('Banana Bread 3' and 'Banana Bread 03') or two
        # byte-identical headers ('Banana Bread 3' twice). The identical case
        # must be checked against reader.fieldnames (a list, so duplicates
        # survive) rather than a name-keyed dict: csv.DictReader collapses
        # identical header keys when building each row, so a dict built from
        # fieldnames would only ever see one 'Banana Bread 3' and silently
        # keep just its last score.
        # Either way a real score would be discarded, so this is a hard
        # error, raised before any data row is read, exactly like a
        # duplicate roster slot.
        first_header_for: dict[int, str] = {}
        for name in reader.fieldnames or []:
            match = BREAD_COLUMN.match(name.strip())
            if not match:
                continue
            slot = int(match.group(1))
            if slot in first_header_for:
                previous = first_header_for[slot]
                if previous == name:
                    raise ElectionError(
                        f"column {name!r} appears twice, both for the same "
                        f"slot {slot}"
                    )
                raise ElectionError(
                    f"columns {previous!r} and {name!r} both refer to the "
                    f"same slot {slot}"
                )
            first_header_for[slot] = name

        columns: dict[str, int] = {
            name: slot for slot, name in first_header_for.items()
        }
        if not columns:
            raise ElectionError(
                "no 'Banana Bread N' columns found in the responses export"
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
            "'Banana Bread N' column — the form was under-provisioned"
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
        return TrueTie(
            stage=chosen.stage,
            slots=chosen.slots,
            places=chosen.places,
            qualified=(scores[0].slot,) + chosen.qualified,
        )
    return Finalists(slot_a=scores[0].slot, slot_b=chosen[0])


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
