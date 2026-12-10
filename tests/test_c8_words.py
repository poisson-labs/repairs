"""The word for a comparison follows the table, rows in order, on every pair of periods tried
(C8.39).

The expected word is worked out here from Prove's own numbers for the counts and the table:
no matured landing on a side; then `p_holm < DEFAULT_Q` with the sign of the change; then a fall
that cannot be caught; then no significant change.
"""

from __future__ import annotations

from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

import repairs_report as r

WORDS = ("too small to tell", "lower", "higher", "no significant change")


def held(counts: list[tuple[int, int]]) -> list[dict[str, Any]]:
    """Run the report; hold every comparison to the table. Returns the comparisons."""
    case = r.periods_case(counts)
    made = r.run(case)
    doc = r.document(made)
    want = r.expected_comparisons(counts)
    q = r.stats().DEFAULT_Q
    assert len(doc["comparisons"]) == len(counts) - 1
    for item, row, (_, n_a), (_, n_b) in zip(doc["comparisons"], want, counts, counts[1:]):
        assert item["word"] in WORDS
        assert item["word"] == row["word"], (counts, item, row)
        assert item["p_holm"] == row["p_holm"] and item["smallest_fall"] == row["smallest_fall"]
        if item["p_holm"] is not None and item["p_holm"] < q:
            assert item["word"] in ("lower", "higher")
        if n_a == 0 or n_b == 0:
            assert item["word"] == "too small to tell"
        if item["word"] == "no significant change":
            assert item["smallest_fall"] is not None
    assert r.finite(doc)
    return doc["comparisons"]


def test_c8_39_the_four_words_are_the_packages_own() -> None:
    assert r.rp().WORDS == WORDS


@pytest.mark.parametrize(("counts", "word"), [
    ([(1, 50), (45, 50)], "higher"),
    ([(0, 50), (20, 50)], "higher"),
    ([(45, 50), (1, 50)], "lower"),
    ([(10, 20), (2, 20)], "lower"),
    ([(20, 40), (2, 40)], "lower"),
    ([(0, 0), (5, 30)], "too small to tell"),
    ([(5, 30), (0, 0)], "too small to tell"),
    ([(0, 0), (0, 0)], "too small to tell"),
    ([(4, 40), (4, 40)], "too small to tell"),
    ([(0, 40), (0, 40)], "too small to tell"),
    ([(20, 60), (22, 60)], "no significant change"),
    ([(30, 60), (30, 60)], "no significant change"),
])
def test_c8_39_fixed_pairs(counts: list[tuple[int, int]], word: str) -> None:
    assert held(counts)[0]["word"] == word


def test_c8_39_a_result_that_holds_after_holm_is_never_too_small_to_tell() -> None:
    # One of 50 before: the limit says no fall could be caught, and the rise is still a rise.
    s = r.stats()
    p_a = 1 - 1 / 50
    limit = s.mde_two_proportion(p_a, 50, 50, alpha=s.DEFAULT_Q, power=s.POWER)
    assert limit >= 1.0 - p_a, "this is a case where the fall cannot be caught"
    item = held([(1, 50), (45, 50)])[0]
    assert item["p_holm"] < s.DEFAULT_Q and item["word"] == "higher"


def test_c8_39_holm_decides_not_the_single_p() -> None:
    # Two comparisons: the first has p below q on its own and above it once adjusted.
    s = r.stats()
    counts = [(10, 40), (2, 40), (10, 40)]
    p = (s.fisher_test(10, 40, 2, 40)[1], s.fisher_test(2, 40, 10, 40)[1])
    adjusted = s.holm(p, s.DEFAULT_Q)
    assert p[0] < s.DEFAULT_Q <= float(adjusted[0])
    got = held(counts)
    assert [item["word"] for item in got] == [row["word"] for row in r.expected_comparisons(counts)]
    assert got[0]["word"] not in ("lower", "higher")


SWEEP = [0, 1, 2, 3, 7, 20, 41, 60]


@pytest.mark.parametrize("n_a", SWEEP)
def test_c8_39_every_k_against_fixed_sizes(n_a: int) -> None:
    # Every k on the first side, against each size and three shares on the second: packed three
    # comparisons to a report (the middle one, between two second sides, is held too).
    for k_a in range(n_a + 1):
        for n_b in (0, 1, 13, 60):
            seconds = sorted({0, n_b // 2, n_b})
            for k_b in seconds:
                held([(k_a, n_a), (k_b, n_b)])
        held([(k_a, n_a), (n_a - k_a, n_a), (k_a, n_a), (0, n_a)])


@pytest.mark.parametrize("n_b", SWEEP)
def test_c8_39_every_k_on_the_second_side(n_b: int) -> None:
    for k_b in range(n_b + 1):
        for k_a, n_a in ((0, 30), (3, 30), (15, 30), (30, 30), (0, 0), (1, 2)):
            held([(k_a, n_a), (k_b, n_b)])


side = st.integers(min_value=0, max_value=60).flatmap(lambda n: st.tuples(st.integers(min_value=0, max_value=n), st.just(n)))


@settings(max_examples=250, deadline=None, derandomize=True, suppress_health_check=[HealthCheck.too_slow])
@given(st.lists(side, min_size=2, max_size=4))
def test_c8_39_generated_periods(counts: list[tuple[int, int]]) -> None:
    held(counts)


@settings(max_examples=60, deadline=None, derandomize=True, suppress_health_check=[HealthCheck.too_slow])
@given(st.lists(side, min_size=2, max_size=4))
def test_c8_39_the_printed_word_has_what_the_table_promises(counts: list[tuple[int, int]]) -> None:
    case = r.periods_case(counts)
    made = r.run(case)
    doc = r.document(made)
    text = r.rp().render(made)
    periods = r.block(text, "Periods")
    for item in doc["comparisons"]:
        assert item["word"] in periods
        if item["word"] == "no significant change":
            assert r.points(item["smallest_fall"]) + " points" in periods
        if item["word"] == "too small to tell":
            assert (r.sentence(6) if item["p"] is None else r.sentence(7)) in periods
    no_side = any(item["p"] is None for item in doc["comparisons"])
    no_catch = any(item["word"] == "too small to tell" and item["p"] is not None for item in doc["comparisons"])
    assert (r.sentence(6) in text) == no_side
    assert (r.sentence(7) in text) == no_catch


def test_c8_39_no_output_says_a_change_worked_or_failed() -> None:
    for counts in ([(20, 40), (2, 40)], [(1, 50), (45, 50)], [(20, 60), (22, 60)], [(4, 40), (4, 40)]):
        text = r.plain(r.periods_case(counts)).lower()
        for said in ("worked", "failed", "should be kept"):
            assert said not in text
