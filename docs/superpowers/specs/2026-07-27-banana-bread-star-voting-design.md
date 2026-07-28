# Banana Bread Off — STAR Voting Redesign

**Date:** 2026-07-27
**Status:** Approved design, ready for implementation planning

## Goal

Host the 2026 Banana Bread Off with a voting system that survives roster changes
during the party — late arrivals, dropouts, bakers bringing a second loaf —
without corrupting a single score, and without the host editing the Google Form
once guests start voting.

## Background: what broke in 2025

The 2025 system encoded competitor identity in the Google Form's *question text*
(`"Alex's Chocolate Chip Banana Bread (Classic)"`) and recovered that identity by
regex-ing the exported column headers. When a competitor arrived late and the form
was edited mid-party, the response sheet's columns shifted meaning. Responses
submitted before and after the edit no longer aligned.

Recovering the results required hand-written patches in
`parse_banana_bread_csv`:

- Swapping Alex's and Olivia's scores for rows 0–5
- Folding row 8's score into row 4
- Six fallback regex patterns to survive a smart quote (`'` vs `'`)
- Unicode normalization for contestant names
- Manual merging of duplicate submissions

Every one of those is a symptom of a single root cause: **the ballot's structure
changed when the roster changed.**

A second, quieter defect: the scoring round ranked by `sum` while treating
unscored entries as absent rather than zero, so an entry that appeared late and
landed on fewer ballots was structurally disadvantaged in a way the method does
not intend.

## Non-goals

- Making late entries competitive. This is deliberate — see "Timing" below.
- Multiple award categories. 2025 ran a STAR election per `RaceCategory` plus an
  overall; 2026 has exactly one winner.
- Any deviation from canonical STAR. Where the 2025 code invented rules, we
  delete them.
- A web app, live results, or any hosted service.

---

## Voting rules

The method is STAR (Score Then Automatic Runoff) exactly as published by
starvoting.org and the Equal Vote Coalition. No variants.

### Scale

Scores are **0–5**, matching official STAR. A blank is a **zero**.

2025 used 1–7. On that scale a blank-as-zero is *harsher* than the worst score a
guest can actually express, which is incoherent. On 0–5, blank equals the lowest
expressible score.

### Counting

1. **Scoring round.** Sum each entry's scores across all ballots. The two highest
   totals are the finalists.
2. **Automatic runoff.** Each ballot goes to whichever finalist it scored higher.
   Equal scores on both finalists count as *no preference* and are excluded from
   the runoff totals. The finalist with more votes wins.

Scores are **summed, never averaged**. Averaging is a different method and would
mean the system is no longer STAR.

### Tie-breaking (Equal Vote Coalition rules)

1. **Scoring-round tie** — resolved in favor of the entry preferred by more voters
   in a head-to-head comparison.
2. **Runoff tie** — resolved in favor of the entry with the higher total score.
3. **Anything still tied is a true tie**, resolved by drawing lots.

The 2025 implementation used a middle step, "count of maximum scores"
(`break_tie_by_max_scores`), that does not appear in the official rules. It is
removed.

A true tie **returns a `TrueTie` value; the code never calls `random.choice`.**
The host draws lots physically. This keeps the result auditable and makes a
better party moment than a computer deciding silently.

`TrueTie` must say what the host is actually drawing for. `slots` are the
contested entries, `places` is how many positions the draw fills, and
`qualified` names any entry that already won its place outright and is not in
the draw. All three are needed because a scoring-round tie can be asymmetric:
with three entries tied on total score, head-to-head can award one finalist
place cleanly and still leave the second contested. Reporting only the
contested pair would silently drop the entry that earned its place, and would
be indistinguishable from a draw for two places among three entries.

Ties are materially likely at this scale — roughly 15 ballots, 6–8 entries, a
0–5 scale — so this path must be correct and tested, not incidental.

### Timing and the late-arrival penalty

Voting is open the whole party. Guests vote whenever they like. Blanks are zeros.
**Voting is never reopened and the roster is never rolled back.**

A loaf that arrives late is therefore scored zero by everyone who already voted,
and in practice cannot win. **This is intended.** It is a deadline announced in
advance, and it creates the incentive for bakers to arrive on time. The host
announces the rule when the party starts.

To be explicit about what this redesign does and does not fix: it does not make
late entries competitive. It ensures a roster change can never *misattribute* a
score. A late loaf loses honestly, on real zeros — not because a column moved
underneath the parser.

### Entries, bakers, and awards

- **One loaf is one entry.** A baker bringing two loaves gets two independent
  entries competing separately.
- Scores are **never combined across a baker's entries**, with or without
  weighting. Summing rewards baking twice rather than baking well, and it breaks
  the runoff: there is no coherent way to ask a voter whether they preferred
  "Alex-combined" over another entry when they scored Alex's two loaves
  differently. Combining discards the R in STAR.
- There is **one award**: the winning bread. The baker who made it gets the glory.

### Voter identity

There is none, by design. **`BallotID` is the response row index.** One submission
is one complete ballot is one voter, so the row already provides the grouping the
runoff needs.

**Accepted consequence:** without identity there is no deduplication. A guest who
submits twice counts as two voters. This is an accepted risk for a party among
friends. Mitigation is reporting, not enforcement: the script prints the ballot
count and submission timestamps so the host can spot anything odd. The host may
optionally enable Forms' "Limit to 1 response" (which stays anonymous) at the
cost of guests never being able to update a ballot.

---

## Architecture

Identity and ballot structure are stored in **two separate places that never
touch**. This separation is the entire fix.

```
Google Form  ──►  responses.csv  ──┐
 (slot numbers only,               ├──►  star_core  ──►  ElectionResult
  frozen before the party)         │
roster.csv  ─────────────────────  ┘
 (host-owned, edited freely)
```

The form owns **only slot numbers**. Its structure is frozen before the first
guest arrives and is never edited again. All identity — who baked what — lives in
`roster.csv`, which the host edits freely at any time. Because a roster change
cannot move a form column, the 2025 class of bug is unreachable.

### Files

```
VotingSystems/
  star_core.py            # election rules: pure functions, no I/O, no plotting
  test_star_core.py       # pytest
  roster.csv              # host-edited during the party
  BananaBreadOff2026.ipynb  # Colab: load, run, chart, reveal
  docs/superpowers/specs/ # this document
```

The 2025 notebook is retained in git history and archived, not deleted.

### `roster.csv`

```csv
slot,baker,bread_name
1,Olivia,Nutella Swirl
2,Sai,Espresso Walnut
3,Alex,Chocolate Chip
```

- A slot listed here **competes**. A slot on the form with no roster row is an
  **unused slot** — dropped from the election and reported.
- **Dropouts need no mechanism.** STAR's scoring round is independent per
  candidate: removing an entry cannot change any other entry's total, and the
  runoff only ever involves the top two. So a withdrawal is just a roster edit —
  leave the baker off and they are excluded, leave them on and they compete with
  the scores they earned. Both are safe. No status flag, no special code path.

### Google Form

Configured once, before the party, then frozen:

- One question per slot, titled exactly `Entry 1` … `Entry 12`.
- Linear scale, **0 to 5**. Questions are **not required** — a guest who did not
  taste an entry leaves it blank.
- Email collection **off**. "Limit to 1 response" **off** by default.
- Header copy: *"Only score the numbered cards actually on the table. Blank = 0
  points."* Stated once, factually. There is no obligation to taste or score
  every loaf.

**N = 12 slots**, against 7 expected competitors. Over-provisioning is cheap —
unused slots are dropped by the roster join — while under-provisioning is
expensive, because it forces the one action this design forbids: editing the form
mid-party.

Guests will see slots for breads that do not exist. This is harmless to the data.
Spare questions may be titled with an `N/A` hint, and unused questions can be
deleted from the form **after voting closes and responses are exported** — never
during the party.

### The blank-is-zero tradeoff

A blank is a zero, not an abstention. This is canonical STAR and is deliberate,
but it has a predictable consequence at this scale worth stating plainly: a loaf
tasted by 5 guests who all score it 5 earns 25 points, while a loaf tasted by 12
guests averaging 3 earns 36. **Being widely tasted beats being excellent.**

STAR assumes every voter can evaluate every candidate, which holds in a public
election and does not hold at a tasting party. The host accepts this: it is the
same property that produces the timeliness incentive above.

The mitigation, if ever wanted, is hosting rather than code — serve a tasting
flight with a small piece of every loaf on each guest's plate, and ballots
complete themselves without any rule change.

### Parsing

Slot columns are matched by one strict pattern:

```python
ENTRY_COLUMN = re.compile(r"^Entry (\d+)$")
```

This replaces the six fallback regexes, the unicode normalization, and the
smart-quote handling in `parse_banana_bread_csv` — all of which existed only
because baker names were embedded in column headers. **No name ever appears in a
column again.**

Pipeline: read wide CSV → melt to long `[ballot_id, slot, score]` → blanks become
`0` → join `roster.csv` → drop unrostered slots.

`ballot_id` is the row index. The `Timestamp` column is retained for reporting
only and never affects the result.

### `star_core.py` interface

Pure functions over plain data. No printing, no plotting, no file I/O in the
election path.

**`star_core.py` depends on the standard library only.** A ballot is a `dict`
mapping slot to score, which is the shape the runoff actually needs — it compares
two entries *within a single ballot*. At roughly 15 ballots by 12 slots the whole
dataset is ~180 cells, so pandas buys nothing in the election path and costs a
dependency the tests would have to install. Pandas and matplotlib are used in the
notebook for charting only.

```python
Ballot = dict[int, int]                           # slot -> score

Entry(slot: int, baker: str, bread_name: str)
FormResponses(slots: tuple[int, ...], ballots: tuple[Ballot, ...])
ScoreRow(slot: int, total_score: int)
HeadToHead(prefers_a: int, prefers_b: int, no_preference: int)
Finalists(slot_a: int, slot_b: int)
TrueTie(stage, slots, places=1, qualified=())      # stage: "scoring" | "runoff"
RunoffResult(winner_slot, finalist_a, finalist_b,
             votes_a, votes_b, no_preference, decided_by)
ElectionResult(scores, finalists, runoff, winner, unused_slots, n_ballots)
ElectionError(Exception)                          # never auto-corrected

load_roster(path)                        -> list[Entry]
load_ballots(path)                       -> FormResponses
prepare_ballots(responses, entries)      -> list[Ballot]   # blanks -> 0
score_round(ballots, entries)            -> list[ScoreRow]  # sorted desc
head_to_head(ballots, slot_a, slot_b)    -> HeadToHead
select_finalists(ballots, scores)        -> Finalists | TrueTie
runoff(ballots, scores, slot_a, slot_b)  -> RunoffResult | TrueTie
run_election(responses, roster)          -> ElectionResult | TrueTie

tasting_counts(responses, entries)       -> dict[int, int]  # reporting only
```

**Tasting counts are derived from the raw responses, not from the election
data.** Once blanks become zeros, a ballot can no longer distinguish "never
tasted this loaf" from "tasted it and genuinely scored it 0" — the two are
identical to the method by design. `tasting_counts` therefore reads
`FormResponses` before zero-filling. It is reporting only and never influences
ranking; it exists so the host can see how many guests actually tried each loaf.

### Validation: fail loudly

The 2025 parser silently patched bad data, which is how a misattribution survived
to the results. This one refuses to run.

| Condition | Behavior |
|---|---|
| Score outside 0–5 | **Error**, naming the offending row and column |
| Duplicate `slot` in roster | **Error** |
| Roster slot with no matching form column | **Error** — form under-provisioned |
| Form column with no roster row | Dropped, reported as an unused slot |
| Fewer than 2 competing entries | **Error** |
| Non-numeric score value | **Error**, naming the row |

No silent coercion, no automatic correction, no inferred intent.

### Notebook

The notebook holds presentation only, and stays thin:

1. `!git clone` the repo so `star_core` is importable in Colab, then import it.
2. Load `responses.csv` (uploaded) and `roster.csv`.
3. Call `run_election`.
4. Print the result and draw charts: scoring-round bar chart, runoff breakdown,
   and podium — all **with real baker and bread names joined from the roster**.

Voting is blind (guests see numbers); the reveal is named. The roster join
happens here, at display time, never in the voting path.

---

## Testing

`pytest`, fast, no network, no Colab dependency.

**Regression test — the 2025 scenario.** A synthetic fixture reproducing the
exact structural failure: entries 1–5 scored by early ballots, entry 6 added to
the roster later and scored only by later ballots. Asserts every score lands on
the slot it was cast against. The misattribution that required the Alex/Olivia
swap now fails a test instead of a party.

The real 2025 CSV is **not available** — it is not in the repo and lived only in
the Colab session. The fixture is synthetic, which is preferable regardless:
deterministic, no real names, and it isolates the failure precisely. If the host
recovers the original CSV, a second test can be added against it.

**Other required tests:**

- Blanks are zeros: an unscored entry contributes 0 and still participates
  correctly in the runoff.
- Scoring round sums (never averages), and the two highest totals advance.
- Runoff: equal scores on both finalists count as no preference and are excluded.
- Scoring-round tie resolved by head-to-head.
- Runoff tie resolved by higher total score.
- True tie returns `TrueTie` and never picks randomly.
- Unused slots are dropped and reported.
- Each validation error above fires on its trigger condition.
- A baker with two entries: both compete independently, scores never combined.

**Property tests (Hypothesis):**

- The winner is always one of the competing entries.
- The runoff winner is always one of the two finalists.

---

## Party-night runbook

**Before:** freeze the form with slots 1–12. Print numbered tent cards. Announce
the rules — blank means zero, voting closes when the party does, late loaves are
scored by whoever is left.

**During:** a loaf arrives → put a numbered card on it → add one line to
`roster.csv`. Nothing else. The form is never touched.

**After:** download the responses CSV → run the notebook → charts and the name
reveal.

---

## Decision log

| Decision | Choice | Rationale |
|---|---|---|
| Entry identity on ballot | Numbered slots, names revealed after | Form structure stays frozen; blind tasting removes bias |
| Method | Canonical STAR, sum then automatic runoff | Matches the published spec exactly |
| Scale | 0–5, blank = 0 | Official STAR; makes blank-as-zero coherent |
| Averaging | Rejected | Not STAR; changes the method |
| Awards | One winner, the top bread | Simplicity over 2025's multi-category races |
| Two loaves per baker | Two independent entries | Combining rewards quantity and breaks the runoff |
| Ballot depth | One 0–5 score per entry | ~8 questions, under a minute |
| Submission | One ballot per guest | Identity captured once; no fragmentation |
| Timing | Vote anytime, no reopening | Deadline incentive, announced in advance |
| Voter ID | Response row index | Anonymous, zero friction, no typos |
| Deduplication | None | Accepted risk; reported, not enforced |
| Form edits | Never during the party | The 2025 root cause |
| Slots provisioned | 12, for 7 expected competitors | Over-provisioning is cheap, under-provisioning forces a form edit |
| Dropouts | No mechanism; roster edit only | STAR handles removal natively — per-candidate totals are independent |
| Blank-is-zero tradeoff | Accepted | Widely-tasted beats excellent; inherent to canonical STAR at a tasting party |
| Tie-break chain | EVC rules only | Removes 2025's invented max-score step |
| True ties | Return `TrueTie`, host draws lots | Auditable; better party moment |
| Code shape | Core module + tests + thin notebook | Election rules testable in isolation |
| 2025 fixture | Synthetic | Original CSV unavailable |
