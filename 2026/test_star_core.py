import pytest
from hypothesis import given
from hypothesis import strategies as st

from star_core import (
    ElectionError,
    ElectionResult,
    Entry,
    Finalists,
    FormResponses,
    HeadToHead,
    RunoffResult,
    ScoreRow,
    TrueTie,
    head_to_head,
    load_ballots,
    load_roster,
    prepare_ballots,
    run_election,
    runoff,
    score_round,
    select_finalists,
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


def test_load_ballots_finds_bread_columns_and_omits_blanks(tmp_path):
    path = write(
        tmp_path / "responses.csv",
        "Timestamp,Banana Bread 1,Banana Bread 2,Banana Bread 3\n"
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
        "Timestamp,Banana Bread 1,Banana Bread 2\n"
        "2026-08-01 19:05:00,0,\n",
    )

    responses = load_ballots(path)

    assert responses.ballots == ({1: 0},)


def test_load_ballots_ignores_non_bread_columns(tmp_path):
    path = write(
        tmp_path / "responses.csv",
        "Timestamp,Banana Bread 1,Any comments?\n"
        "2026-08-01 19:05:00,4,lovely\n",
    )

    responses = load_ballots(path)

    assert responses.slots == (1,)
    assert responses.ballots == ({1: 4},)


def test_load_ballots_keeps_an_all_blank_row_as_a_ballot(tmp_path):
    path = write(
        tmp_path / "responses.csv",
        "Timestamp,Banana Bread 1,Banana Bread 2\n2026-08-01 19:05:00,,\n",
    )

    assert load_ballots(path).ballots == ({},)


def test_load_ballots_rejects_score_above_max(tmp_path):
    path = write(
        tmp_path / "responses.csv",
        "Timestamp,Banana Bread 1\n2026-08-01 19:05:00,7\n",
    )

    with pytest.raises(ElectionError, match="row 2.*Banana Bread 1.*outside 0-5"):
        load_ballots(path)


def test_load_ballots_rejects_non_numeric_score(tmp_path):
    path = write(
        tmp_path / "responses.csv",
        "Timestamp,Banana Bread 1\n2026-08-01 19:05:00,delicious\n",
    )

    with pytest.raises(ElectionError, match="not a whole number"):
        load_ballots(path)


def test_load_ballots_rejects_export_with_no_bread_columns(tmp_path):
    path = write(tmp_path / "responses.csv", "Timestamp,Name\n2026-08-01,Ana\n")

    with pytest.raises(ElectionError, match="no 'Banana Bread N' columns"):
        load_ballots(path)


def test_load_roster_tolerates_a_utf8_bom(tmp_path):
    """A roster saved from Excel or Numbers carries a BOM. Without utf-8-sig
    the first header reads '﻿slot' and the loader claims the slot column
    is missing while it is plainly there."""
    path = write(
        tmp_path / "roster.csv",
        "﻿slot,baker,bread_name\n1,Olivia,Nutella Swirl\n",
    )

    assert load_roster(path) == [
        Entry(slot=1, baker="Olivia", bread_name="Nutella Swirl")
    ]


def test_load_ballots_tolerates_a_utf8_bom(tmp_path):
    path = write(
        tmp_path / "responses.csv",
        "﻿Banana Bread 1,Banana Bread 2\n5,3\n",
    )

    responses = load_ballots(path)

    assert responses.slots == (1, 2)
    assert responses.ballots == ({1: 5, 2: 3},)


def test_load_ballots_rejects_two_columns_for_the_same_slot(tmp_path):
    """'Banana Bread 3' and 'Banana Bread 03' both mean slot 3. Silently
    keeping one would discard a real score, which is the failure mode this
    rewrite exists to eliminate."""
    path = write(
        tmp_path / "responses.csv",
        "Timestamp,Banana Bread 3,Banana Bread 03\n2026-08-01 19:05:00,5,1\n",
    )

    with pytest.raises(ElectionError, match="same slot 3"):
        load_ballots(path)


def test_load_ballots_rejects_two_identically_named_columns(tmp_path):
    """Two form questions titled exactly the same both mean slot 3.

    csv.DictReader collapses identical header keys when building each row, so
    without an explicit check against the raw header list one of the scores
    disappears silently — the same class of silent misattribution this parser
    exists to prevent.
    """
    path = write(
        tmp_path / "responses.csv",
        "Timestamp,Banana Bread 3,Banana Bread 3\n2026-08-01 19:05:00,5,1\n",
    )

    with pytest.raises(ElectionError, match="same slot 3"):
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


def test_head_to_head_counts_preferences_and_no_preference():
    ballots = [
        {1: 5, 2: 3},   # prefers 1
        {1: 2, 2: 4},   # prefers 2
        {1: 4, 2: 4},   # no preference
        {1: 0, 2: 0},   # no preference: disliked both equally
    ]

    assert head_to_head(ballots, 1, 2) == HeadToHead(
        prefers_a=1, prefers_b=1, no_preference=2
    )


def test_select_finalists_takes_the_two_highest_totals():
    ballots = [{1: 5, 2: 3, 3: 1}]
    scores = score_round(ballots, ROSTER_THREE)

    assert select_finalists(ballots, scores) == Finalists(slot_a=1, slot_b=2)


def test_two_entries_tied_for_first_are_simply_the_finalists():
    """No tie-break needed: both advance anyway."""
    ballots = [{1: 5, 2: 5, 3: 1}]
    scores = score_round(ballots, ROSTER_THREE)

    assert select_finalists(ballots, scores) == Finalists(slot_a=1, slot_b=2)


def test_tie_for_second_is_broken_by_head_to_head_preference():
    """Slots 2 and 3 both total 5. Two ballots of three prefer slot 3
    head-to-head, so slot 3 takes the second finalist place."""
    ballots = [
        {1: 5, 2: 5, 3: 2},
        {1: 5, 2: 0, 3: 2},
        {1: 5, 2: 0, 3: 1},
    ]
    scores = score_round(ballots, ROSTER_THREE)
    assert scores[1].total_score == scores[2].total_score == 5
    assert head_to_head(ballots, 3, 2).prefers_a == 2

    assert select_finalists(ballots, scores) == Finalists(slot_a=1, slot_b=3)


def test_three_way_tie_for_first_is_broken_by_head_to_head_wins():
    """All three total 12. Slots 1 and 2 each win one head-to-head matchup and
    slot 3 wins none, so 1 and 2 advance."""
    ballots = [
        {1: 5, 2: 4, 3: 3},
        {1: 5, 2: 4, 3: 3},
        {1: 2, 2: 4, 3: 3},
        {1: 0, 2: 0, 3: 3},
    ]
    scores = score_round(ballots, ROSTER_THREE)
    assert {row.total_score for row in scores} == {12}

    assert select_finalists(ballots, scores) == Finalists(slot_a=1, slot_b=2)


def test_three_way_tie_no_ballot_can_separate_is_a_true_tie():
    """All three total 12 and every head-to-head matchup is 1-1, so the
    ballots cannot produce a cut. The host draws lots."""
    ballots = [
        {1: 5, 2: 4, 3: 3},
        {1: 3, 2: 4, 3: 5},
        {1: 4, 2: 4, 3: 4},
    ]
    scores = score_round(ballots, ROSTER_THREE)
    assert {row.total_score for row in scores} == {12}

    assert select_finalists(ballots, scores) == TrueTie(
        stage="scoring", slots=(1, 2, 3), places=2, qualified=()
    )


def test_unbreakable_scoring_tie_returns_true_tie_and_never_picks_randomly():
    """Slots 2 and 3 tie for second on 6 points each, and every ballot scores
    them identically, so head-to-head cannot separate them either."""
    ballots = [{1: 5, 2: 3, 3: 3}, {1: 5, 2: 3, 3: 3}]
    scores = score_round(ballots, ROSTER_THREE)

    result = select_finalists(ballots, scores)

    assert result == TrueTie(
        stage="scoring", slots=(2, 3), places=1, qualified=(1,)
    )


def test_asymmetric_scoring_tie_names_the_entry_that_already_qualified():
    """Three entries tie for first on 13 points. Head-to-head gives slot 3 its
    finalist place outright, but slots 2 and 4 cannot be separated for the
    remaining place. The host must be told that slot 3 is already in and that
    the draw fills exactly one place — otherwise slot 3 vanishes from a result
    it earned."""
    roster = [
        Entry(slot=1, baker="Olivia", bread_name="Nutella Swirl"),
        Entry(slot=2, baker="Sai", bread_name="Espresso Walnut"),
        Entry(slot=3, baker="Alex", bread_name="Chocolate Chip"),
        Entry(slot=4, baker="Priya", bread_name="Brown Butter"),
    ]
    ballots = [
        {1: 5, 2: 4, 3: 4, 4: 4},
        {1: 0, 2: 3, 3: 5, 4: 0},
        {1: 3, 2: 1, 3: 4, 4: 4},
        {1: 4, 2: 5, 3: 0, 4: 5},
    ]
    scores = score_round(ballots, roster)
    assert [row.total_score for row in scores] == [13, 13, 13, 12]

    assert select_finalists(ballots, scores) == TrueTie(
        stage="scoring", slots=(2, 4), places=1, qualified=(3,)
    )


def test_runoff_gives_each_ballot_one_vote_to_its_preferred_finalist():
    """Ballots scoring both finalists equally are 'no preference' and are
    excluded from the vote totals."""
    ballots = [
        {1: 5, 2: 4, 3: 0},
        {1: 4, 2: 5, 3: 0},
        {1: 5, 2: 1, 3: 0},
        {1: 3, 2: 3, 3: 0},
    ]
    scores = score_round(ballots, ROSTER_THREE)

    result = runoff(ballots, scores, 1, 2)

    assert result == RunoffResult(
        winner_slot=1,
        finalist_a=1,
        finalist_b=2,
        votes_a=2,
        votes_b=1,
        no_preference=1,
        decided_by="runoff",
    )


def test_runoff_winner_can_be_the_lower_scoring_finalist():
    """The whole point of the automatic runoff, and the reason we cannot just
    rank by total: slot 2 leads the scoring round 21-14, but more ballots
    prefer slot 1, so slot 1 wins."""
    ballots = [
        {1: 5, 2: 4, 3: 0},
        {1: 5, 2: 4, 3: 0},
        {1: 0, 2: 5, 3: 0},
        {1: 0, 2: 5, 3: 0},
        {1: 4, 2: 3, 3: 0},
    ]
    scores = score_round(ballots, ROSTER_THREE)
    assert (scores[0].slot, scores[0].total_score) == (2, 21)
    assert (scores[1].slot, scores[1].total_score) == (1, 14)

    result = runoff(ballots, scores, 2, 1)

    assert result.winner_slot == 1
    assert (result.votes_a, result.votes_b) == (2, 3)
    assert result.decided_by == "runoff"


def test_runoff_tie_is_broken_by_higher_total_score():
    ballots = [{1: 5, 2: 0, 3: 0}, {1: 0, 2: 4, 3: 0}]
    scores = score_round(ballots, ROSTER_THREE)

    result = runoff(ballots, scores, 1, 2)

    assert result.votes_a == result.votes_b == 1
    assert result.winner_slot == 1
    assert result.decided_by == "runoff_tie_higher_score"


def test_unbreakable_runoff_tie_returns_true_tie():
    ballots = [{1: 5, 2: 0, 3: 0}, {1: 0, 2: 5, 3: 0}]
    scores = score_round(ballots, ROSTER_THREE)

    assert runoff(ballots, scores, 1, 2) == TrueTie(stage="runoff", slots=(1, 2))


def test_run_election_reveals_the_winning_entry_with_names():
    responses = FormResponses(
        slots=(1, 2, 3, 4),
        ballots=({1: 5, 2: 1, 3: 0}, {1: 5, 2: 2, 3: 1}, {1: 4, 2: 0, 3: 0}),
    )

    result = run_election(responses, ROSTER_THREE)

    assert isinstance(result, ElectionResult)
    assert result.winner == ROSTER_THREE[0]
    assert result.winner.label == "Nutella Swirl (Olivia)"
    assert result.unused_slots == [4]
    assert result.n_ballots == 3


def test_run_election_lets_one_baker_enter_two_loaves_independently():
    """Alex's two loaves compete separately and are never combined."""
    roster = [
        Entry(slot=1, baker="Olivia", bread_name="Nutella Swirl"),
        Entry(slot=2, baker="Alex", bread_name="Chocolate Chip"),
        Entry(slot=3, baker="Alex", bread_name="Espresso Walnut"),
    ]
    responses = FormResponses(
        slots=(1, 2, 3),
        ballots=({1: 3, 2: 2, 3: 5}, {1: 3, 2: 2, 3: 5}),
    )

    result = run_election(responses, roster)

    assert result.winner.bread_name == "Espresso Walnut"
    # Combining Alex's loaves would give 14 and wrongly beat Olivia's 6.
    totals = {row.slot: row.total_score for row in result.scores}
    assert totals == {1: 6, 2: 4, 3: 10}


def test_run_election_propagates_a_true_tie():
    responses = FormResponses(slots=(1, 2), ballots=({1: 5, 2: 5},))
    roster = ROSTER_THREE[:2]

    assert run_election(responses, roster) == TrueTie(stage="runoff", slots=(1, 2))


@given(
    st.lists(
        st.lists(st.integers(min_value=0, max_value=5), min_size=3, max_size=3),
        min_size=1,
        max_size=12,
    )
)
def test_winner_is_always_a_competing_entry(rows):
    responses = FormResponses(
        slots=(1, 2, 3),
        ballots=tuple({1: r[0], 2: r[1], 3: r[2]} for r in rows),
    )

    result = run_election(responses, ROSTER_THREE)

    if isinstance(result, ElectionResult):
        assert result.winner in ROSTER_THREE


@given(
    st.lists(
        st.lists(st.integers(min_value=0, max_value=5), min_size=3, max_size=3),
        min_size=1,
        max_size=12,
    )
)
def test_runoff_winner_is_always_one_of_the_two_finalists(rows):
    responses = FormResponses(
        slots=(1, 2, 3),
        ballots=tuple({1: r[0], 2: r[1], 3: r[2]} for r in rows),
    )

    result = run_election(responses, ROSTER_THREE)

    if isinstance(result, ElectionResult):
        assert result.winner.slot in (
            result.finalists.slot_a,
            result.finalists.slot_b,
        )


def test_run_election_propagates_a_scoring_stage_true_tie_intact():
    """A scoring-round tie must reach the host with its detail unchanged.

    Slots 2 and 3 tie for second on 6 points and no ballot separates them, so
    slot 1 is through and the draw fills one place. `run_election` must hand
    that back untouched rather than swallowing it or attempting a runoff — the
    places/qualified fields are what tell the host what they are drawing for.
    """
    responses = FormResponses(
        slots=(1, 2, 3),
        ballots=({1: 5, 2: 3, 3: 3}, {1: 5, 2: 3, 3: 3}),
    )

    assert run_election(responses, ROSTER_THREE) == TrueTie(
        stage="scoring", slots=(2, 3), places=1, qualified=(1,)
    )


@given(
    st.lists(
        st.lists(st.integers(min_value=0, max_value=5), min_size=3, max_size=3),
        min_size=1,
        max_size=12,
    )
)
def test_every_ballot_lands_in_exactly_one_runoff_bucket(rows):
    """Conservation law: each ballot either prefers one finalist or neither.

    Ballots scoring both finalists equally are 'no preference' and are excluded
    from the vote totals — but they must still be counted, not dropped. The
    three buckets must therefore account for every ballot cast.
    """
    responses = FormResponses(
        slots=(1, 2, 3),
        ballots=tuple({1: r[0], 2: r[1], 3: r[2]} for r in rows),
    )

    result = run_election(responses, ROSTER_THREE)

    if isinstance(result, ElectionResult):
        runoff_result = result.runoff
        assert (
            runoff_result.votes_a
            + runoff_result.votes_b
            + runoff_result.no_preference
            == result.n_ballots
        )
