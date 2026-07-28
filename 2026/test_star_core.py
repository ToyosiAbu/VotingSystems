import pytest

from star_core import (
    ElectionError,
    Entry,
    FormResponses,
    ScoreRow,
    load_ballots,
    load_roster,
    prepare_ballots,
    score_round,
    tasting_counts,
    unused_slots,
    validate_roster_against_form,
)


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
