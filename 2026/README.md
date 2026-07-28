# The Banana Bread Off

This repository is the second iteration of using the STAR voting (Score Then Automatic Runoff) to host a baking competition,
following the rules published by starvoting.org and the Equal Vote Coalition.

## The one rule that matters

**Never edit the Google Form once guests start voting.** Avoid my mistake from last
year and just have the form be finished before the competition. I listed 12 entries,
`Banana Bread 1` … `Banana Bread 12`, leaving room for people inspired to bring a bread later.


## How to Use

**After.** After collecting votes in something that would create a CSV (e.g Google Forms), open
`BananaBreadOff2026.ipynb` in Colab, edit the `ROSTER` cell to reflect your bakers,
upload responses.csv, and you should get your final results.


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

The per-entry count shown next to each score is **ratings**, not tastings:
because the form asks guests to enter 0 for a bread they didn't try, a 0 and a
blank cannot be told apart, so the number says how many people answered that
question.

## Development

From the repo root:

```bash
pip install -r 2026/requirements-dev.txt
pytest 2026/test_star_core.py -v
```

