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

**After.** Download the responses CSV from Google Forms → open
`BananaBreadOff2026.ipynb` in Colab → **upload both CSVs** → run all cells →
charts and the name reveal.

### Getting your files into Colab

The notebook clones this repo, so it starts out looking at the *placeholder*
`roster.csv` committed here (Example Baker / Example Loaf). You must upload your
own files or you will crown an example loaf.

1. In Colab, open the **file browser** in the left sidebar (the folder icon).
2. Click **Upload to session storage** and pick two files:
   - your real `roster.csv` (the one you edited all night)
   - the Forms export, renamed to exactly `responses.csv`
3. Both land in `/content/`, which is where the notebook looks **first** —
   uploads always win over anything in the repo.
4. Run all cells.

Names must match exactly: `roster.csv` and `responses.csv`. Uploads are lost
when the Colab session ends, so re-upload if you reconnect.

The notebook refuses to run on the placeholder roster and tells you to upload
the real one, so a wrong winner cannot be announced silently. If it reports it
cannot find a file, the upload did not land — re-upload and re-run that cell.
A roster saved from Excel or Numbers is fine; the loader strips the BOM.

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
