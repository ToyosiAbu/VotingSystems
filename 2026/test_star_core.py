import pytest

from star_core import ElectionError, Entry, FormResponses, load_ballots, load_roster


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
