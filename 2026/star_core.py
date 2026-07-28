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
