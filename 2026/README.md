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
