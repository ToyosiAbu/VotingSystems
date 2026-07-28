# The Banana Bread Off

STAR voting (Score Then Automatic Runoff) for a banana bread competition,
following the rules published by starvoting.org and the Equal Vote Coalition.

## The one rule that matters

**Never edit the Google Form once guests start voting.** The form owns slot
numbers only — its questions are titled `Banana Bread 1` … `Banana Bread 12`
and nothing else. Who baked what lives in the notebook's `ROSTER` cell, which
you edit freely all night. Because the two never touch, a roster change cannot
shift a form column and misattribute a score.

## Party-night runbook

**Before.** Freeze the form with twelve questions titled exactly
`Banana Bread 1` … `Banana Bread 12`, each a 0–5 linear scale, none required.
Print numbered tent cards. Announce the rules: score 0–5, use 0 for a bread you
didn't try, a blank counts as zero too, voting closes when the party does.

**During.** A loaf arrives → put a numbered card on it → add one line to the
`ROSTER` map in the notebook. Nothing else. A baker withdraws → delete their
line, or leave it and let the loaf compete. Both are safe. Slots with no roster
line are reported as unused and never scored.

**After.** Download the responses CSV from Google Forms → open
`BananaBreadOff2026.ipynb` in Colab → edit the `ROSTER` cell → upload
`responses.csv` → run all cells → charts and the name reveal.

### Getting the roster and the responses into Colab

The roster is **typed into the notebook**, not uploaded. Open the first code
cell and edit the map:

```python
ROSTER = {
    1: ("Olivia", "Nutella Swirl"),
    2: ("Sai", "Espresso Walnut"),
    3: ("Alex", "Chocolate Chip"),
}
```

The key is the number on the tent card; the value is `(baker, bread name)`.
There is no roster file to lose, so the roster can never fail to reach Colab.

Exactly one file gets uploaded — the Forms export:

1. In Colab, open the **file browser** in the left sidebar (the folder icon).
2. Click **Upload to session storage** and pick the Forms export, renamed to
   exactly `responses.csv`.
3. It lands in `/content/`, which is where the notebook looks **first**.
4. Run all cells.

The name must match exactly: `responses.csv`. Uploads are lost when the Colab
session ends, so re-upload if you reconnect. If the notebook reports it cannot
find the file, the upload did not land — re-upload and re-run that cell. An
export saved through Excel or Numbers is fine; the loader strips the BOM.

If the export has no `Banana Bread N` columns the loader refuses to run rather
than guess, which is what stops a mis-titled form from producing a plausible
but wrong winner.

Reading the roster from a CSV is still supported — `star_core.load_roster`
takes a file with `slot,baker,bread_name` columns — the notebook just doesn't
use it.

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

`star_core.py` is stdlib-only and holds every voting rule. The notebook is
presentation only.

Design: `../docs/superpowers/specs/2026-07-27-banana-bread-star-voting-design.md`
