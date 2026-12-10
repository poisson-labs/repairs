"""A comparison's numbers are Prove's own on the two periods' counts, and its hard edges: a
period with no matured landing, no repair before, and a fall too small to catch (C8.37, C8.95,
C8.96)."""

from __future__ import annotations

import math
from typing import Any

import pytest

import repairs_report as r


def check(counts: list[tuple[int, int]], *, window: int = 30) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Run the report on periods with these counts and hold every comparison to Prove's
    numbers. Returns the document's comparisons and the expected rows."""
    doc = r.result(r.periods_case(counts, window=window))
    want = r.expected_comparisons(counts)
    got = doc["comparisons"]
    assert len(got) == len(counts) - 1
    names = r.period_names(len(counts))
    for index, (item, row) in enumerate(zip(got, want)):
        assert tuple(sorted(item)) == r.COMPARISON_KEYS
        assert (item["before"], item["after"]) == (names[index], names[index + 1])
        assert item["p"] == row["p"]
        assert item["p_holm"] == row["p_holm"]
        assert item["difference"] == row["difference"]
        assert item["smallest_fall"] == row["smallest_fall"]
        assert item["word"] == row["word"]
    assert [(p["rate"]["k"], p["rate"]["n"]) if p["rate"] else (0, 0) for p in doc["periods"]] == [(k, n) if n else (0, 0) for k, n in counts]
    return got, want


# --- C8.37 ----------------------------------------------------------------------------------------------


def test_c8_37_p_is_the_second_item_of_fisher_test() -> None:
    got, _ = check([(3, 40), (10, 40)])
    s = r.stats()
    odds, p = s.fisher_test(3, 40, 10, 40)
    assert got[0]["p"] == p
    assert got[0]["p"] != odds
    # One comparison: Holm leaves its p as it is.
    assert got[0]["p_holm"] == float(s.holm((p,), s.DEFAULT_Q)[0]) == p


def test_c8_37_the_smallest_fall_is_asked_of_the_share_not_repaired() -> None:
    # Three of 40 before: the share and its complement give different limits.
    got, _ = check([(3, 40), (10, 40)])
    s = r.stats()
    complement = s.mde_two_proportion(1 - 3 / 40, 40, 40, alpha=s.DEFAULT_Q, power=s.POWER)
    share = s.mde_two_proportion(3 / 40, 40, 40, alpha=s.DEFAULT_Q, power=s.POWER)
    assert complement != share
    assert got[0]["smallest_fall"] == complement


def test_c8_37_the_interval_is_on_after_minus_before_at_one_minus_q() -> None:
    # A fall: 10 of 20, then 2 of 20.
    got, _ = check([(10, 20), (2, 20)])
    s = r.stats()
    lo, hi = s.interval_rd(10, 20, 2, 20, alpha=s.DEFAULT_Q)
    assert got[0]["difference"] == {"lo": lo, "hi": hi, "level": 1 - s.DEFAULT_Q}
    assert got[0]["difference"]["hi"] < 0
    d = 2 / 20 - 10 / 20
    assert got[0]["difference"]["lo"] <= d <= got[0]["difference"]["hi"]
    swapped = s.interval_rd(2, 20, 10, 20, alpha=s.DEFAULT_Q)
    assert got[0]["difference"]["lo"] != swapped[0]


def test_c8_37_a_rise_has_an_interval_above_zero() -> None:
    got, _ = check([(1, 50), (45, 50)])
    assert got[0]["difference"]["lo"] > 0
    assert got[0]["difference"]["lo"] <= 45 / 50 - 1 / 50 <= got[0]["difference"]["hi"]


def test_c8_37_holm_is_over_every_comparisons_p_in_file_order() -> None:
    # Three periods, two comparisons with different p, both above 0 and the smaller below 0.5.
    counts = [(3, 40), (10, 40), (12, 40)]
    got, want = check(counts)
    s = r.stats()
    p = [s.fisher_test(3, 40, 10, 40)[1], s.fisher_test(10, 40, 12, 40)[1]]
    assert p[0] != p[1] and min(p) > 0 and min(p) < 0.5
    adjusted = [float(x) for x in s.holm(tuple(p), s.DEFAULT_Q)]
    assert [item["p"] for item in got] == p
    assert [item["p_holm"] for item in got] == adjusted
    assert got[0]["p_holm"] != got[0]["p"], "with two comparisons Holm moves the smaller p"


def test_c8_37_holm_keeps_file_order_when_the_later_p_is_the_smaller() -> None:
    counts = [(10, 40), (12, 40), (1, 40)]
    got, _ = check(counts)
    s = r.stats()
    p = [s.fisher_test(10, 40, 12, 40)[1], s.fisher_test(12, 40, 1, 40)[1]]
    assert p[1] < p[0]
    assert [item["p_holm"] for item in got] == [float(x) for x in s.holm(tuple(p), s.DEFAULT_Q)]
    assert got[0]["p_holm"] != got[1]["p_holm"]


def test_c8_37_three_comparisons() -> None:
    got, _ = check([(3, 40), (10, 40), (12, 40), (2, 30)])
    assert len({item["p_holm"] for item in got}) >= 2


@pytest.mark.parametrize("counts", [
    [(3, 40), (10, 40)], [(10, 20), (2, 20)], [(5, 40), (5, 40)], [(20, 20), (20, 20)], [(7, 31), (0, 17)],
    [(1, 1), (1, 1)], [(1, 2), (1, 60)], [(30, 60), (29, 60)], [(13, 27), (2, 55), (41, 60)],
])
def test_c8_37_fixed_counts(counts: list[tuple[int, int]]) -> None:
    check(counts)


def test_c8_37_the_calls_made_to_prove_are_the_ones_named(monkeypatch: pytest.MonkeyPatch) -> None:
    s = r.stats()
    seen: dict[str, list[Any]] = {"fisher_test": [], "interval_rd": [], "mde_two_proportion": [], "holm": []}

    def watch(name: str) -> None:
        real = getattr(s, name)

        def watched(*args: Any, **more: Any) -> Any:
            seen[name].append((args, more))
            return real(*args, **more)

        monkeypatch.setattr(s, name, watched)

    for name in seen:
        watch(name)
    r.result(r.periods_case([(3, 40), (10, 40), (12, 40)]))
    assert seen["fisher_test"] == [((3, 40, 10, 40), {}), ((10, 40, 12, 40), {})]
    assert seen["interval_rd"] == [((3, 40, 10, 40), {"alpha": s.DEFAULT_Q}), ((10, 40, 12, 40), {"alpha": s.DEFAULT_Q})]
    assert seen["mde_two_proportion"] == [
        ((1 - 3 / 40, 40, 40), {"alpha": s.DEFAULT_Q, "power": s.POWER}), ((1 - 10 / 40, 40, 40), {"alpha": s.DEFAULT_Q, "power": s.POWER}),
    ]
    assert len(seen["holm"]) == 1
    (given, q), more = seen["holm"][0]
    assert more == {} and q == s.DEFAULT_Q
    assert isinstance(given, tuple) and list(given) == [s.fisher_test(3, 40, 10, 40)[1], s.fisher_test(10, 40, 12, 40)[1]]


# --- C8.95 ----------------------------------------------------------------------------------------------


def refusing(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[Any]]:
    """Make Prove fail as loudly as it can on a side with no landing, and record every call."""
    s = r.stats()
    seen: dict[str, list[Any]] = {"wilson": [], "fisher_test": [], "interval_rd": [], "mde_two_proportion": [], "holm": []}
    reals = {name: getattr(s, name) for name in seen}

    def wilson(k: int, n: int, **more: Any) -> Any:
        seen["wilson"].append((k, n))
        assert n > 0, "wilson was called with no landing"
        return reals["wilson"](k, n, **more)

    def two_sided(name: str) -> Any:
        def call(a: Any, n_a: int, b: Any, n_b: int, **more: Any) -> Any:
            seen[name].append((a, n_a, b, n_b))
            assert n_a > 0 and n_b > 0, f"{name} was called for a period with no matured landing"
            return reals[name](a, n_a, b, n_b, **more)

        return call

    def mde(p_a: float, n_a: int, n_b: int, **more: Any) -> Any:
        seen["mde_two_proportion"].append((p_a, n_a, n_b))
        assert n_a > 0 and n_b > 0, "mde_two_proportion was called for a period with no matured landing"
        return reals["mde_two_proportion"](p_a, n_a, n_b, **more)

    def holm(p: Any, *rest: Any, **more: Any) -> Any:
        seen["holm"].append(tuple(p))
        assert len(tuple(p)) > 0, "holm was called with nothing to adjust"
        return reals["holm"](p, *rest, **more)

    monkeypatch.setattr(s, "wilson", wilson)
    monkeypatch.setattr(s, "fisher_test", two_sided("fisher_test"))
    monkeypatch.setattr(s, "interval_rd", two_sided("interval_rd"))
    monkeypatch.setattr(s, "mde_two_proportion", mde)
    monkeypatch.setattr(s, "holm", holm)
    return seen


def empty_side(item: dict[str, Any]) -> None:
    assert (item["p"], item["p_holm"], item["difference"], item["smallest_fall"]) == (None, None, None, None)
    assert item["word"] == "too small to tell"


def test_c8_95_a_change_declared_today_has_no_numbers(monkeypatch: pytest.MonkeyPatch) -> None:
    # Every landing after the change is younger than the window.
    seen = refusing(monkeypatch)
    given = r.periods_case([(4, 30), (0, 0)])
    made = r.run(given)
    doc = r.document(made)
    empty_side(doc["comparisons"][0])
    assert doc["periods"][0]["rate"] == r.rate(4, 30) and doc["periods"][1]["rate"] is None
    assert seen["holm"] == [] and seen["fisher_test"] == [] and seen["interval_rd"] == [] and seen["mde_two_proportion"] == []
    text = r.rp().render(made)
    assert r.sentence(6) in r.block(text, "Periods")
    assert r.sentence(7) not in text


def test_c8_95_a_change_dated_before_the_first_landing(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = refusing(monkeypatch)
    given = r.periods_case([(0, 0), (4, 30)])
    doc = r.result(given)
    empty_side(doc["comparisons"][0])
    assert doc["periods"][0]["rate"] is None and doc["periods"][1]["rate"] == r.rate(4, 30)
    assert doc["periods"][0]["from"] is None
    assert seen["holm"] == []
    assert r.sentence(6) in r.block(r.plain(given), "Periods")


def test_c8_95_a_change_dated_after_as_of(monkeypatch: pytest.MonkeyPatch) -> None:
    refusing(monkeypatch)
    built = [r.landing(n, r.BASE + n * r.HOUR, pr=n + 1) for n in range(6)]
    built.append(r.landing(6, r.BASE + r.DAY, pr=7, repairs=[1]))
    built.append(r.landing(7, r.BASE + 40 * r.DAY, pr=8))
    later = r.BASE + 400 * r.DAY
    given = r.inputs(built, changes=[r.change("next year", later)])
    doc = r.result(given)
    assert doc["as_of"] == r.stamp(r.BASE + 40 * r.DAY)
    assert [period["name"] for period in doc["periods"]] == ["baseline", "next year"]
    assert doc["periods"][0]["rate"] == r.rate(1, 7) and doc["periods"][1]["rate"] is None
    assert (doc["periods"][1]["from"], doc["periods"][1]["to"]) == (r.stamp(later), None)
    empty_side(doc["comparisons"][0])
    assert doc["comparisons"][0]["at"] == r.stamp(later)
    assert r.sentence(6) in r.block(r.plain(given), "Periods")


def test_c8_95_both_sides_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = refusing(monkeypatch)
    doc = r.result(r.young_case(changes=[r.change("review at merge", r.BASE + r.DAY)]))
    empty_side(doc["comparisons"][0])
    assert seen["wilson"] == [] and seen["holm"] == []


@pytest.mark.parametrize(("counts", "with_p"), [
    # The first change is dated before any matured landing: the other two comparisons are
    # adjusted together, and alone.
    ([(0, 0), (3, 40), (10, 40), (12, 40)], [1, 2]),
    # The last change was declared today.
    ([(3, 40), (10, 40), (12, 40), (0, 0)], [0, 1]),
    # A period in the middle with no matured landing leaves both comparisons beside it without
    # numbers, and the one left is adjusted alone.
    ([(3, 40), (0, 0), (10, 40), (12, 40)], [2]),
    ([(3, 40), (10, 40), (0, 0), (12, 40)], [0]),
    ([(0, 0), (10, 40), (0, 0), (12, 40)], []),
])
def test_c8_95_holm_is_over_the_comparisons_that_have_a_p_alone(monkeypatch: pytest.MonkeyPatch, counts: list[tuple[int, int]], with_p: list[int]) -> None:
    s = r.stats()
    p = tuple(float(s.fisher_test(*counts[index], *counts[index + 1])[1]) for index in with_p)
    adjusted = [float(x) for x in s.holm(p, s.DEFAULT_Q)] if p else []
    if len(p) == 2:
        with_a_third = [float(x) for x in s.holm((p[0], 1.0, p[1]), s.DEFAULT_Q)]
        assert [with_a_third[0], with_a_third[2]] != adjusted, "a p of 1.0 for the empty side would change the others"
    seen = refusing(monkeypatch)
    doc = r.result(r.periods_case(counts))
    assert len(doc["comparisons"]) == 3
    for index, item in enumerate(doc["comparisons"]):
        if index not in with_p:
            empty_side(item)
    assert [doc["comparisons"][index]["p"] for index in with_p] == list(p)
    assert [doc["comparisons"][index]["p_holm"] for index in with_p] == adjusted
    assert seen["holm"] == ([p] if p else [])
    assert [(period["rate"]["k"], period["rate"]["n"]) if period["rate"] else (0, 0) for period in doc["periods"]] == counts


# --- C8.96 ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("counts", "word"), [
    ([(0, 50), (20, 50)], "higher"),
    ([(0, 40), (0, 40)], "too small to tell"),
    ([(0, 40), (2, 40)], "too small to tell"),
    ([(0, 5), (1, 5)], "too small to tell"),
    ([(0, 1), (1, 1)], "too small to tell"),
])
def test_c8_96_with_no_repair_before_the_fall_is_null_and_never_no_significant_change(counts: list[tuple[int, int]], word: str) -> None:
    given = r.periods_case(counts)
    made = r.run(given)
    assert "NaN" not in made.line and "nan" not in made.line.lower().replace("unknown", "")
    doc = r.document(made)
    item = doc["comparisons"][0]
    assert item["smallest_fall"] is None
    assert item["p"] is not None and item["difference"] is not None
    assert item["word"] == word
    assert item["word"] != "no significant change"
    assert r.finite(doc)
    s = r.stats()
    assert math.isnan(s.mde_two_proportion(1.0, counts[0][1], counts[1][1], alpha=s.DEFAULT_Q, power=s.POWER))
    periods = r.block(r.rp().render(made), "Periods")
    assert (r.sentence(7) in periods) == (word == "too small to tell")
    assert "nan" not in periods.lower()


def test_c8_96_four_of_forty_twice_is_too_small_to_tell() -> None:
    s = r.stats()
    p_a = 1 - 4 / 40
    limit = s.mde_two_proportion(p_a, 40, 40, alpha=s.DEFAULT_Q, power=s.POWER)
    # Prove returns the largest possible rise, exactly, and that is below 4 / 40 as a float.
    assert limit == 1.0 - p_a
    assert limit < 4 / 40
    given = r.periods_case([(4, 40), (4, 40)])
    item = r.result(given)["comparisons"][0]
    assert item["smallest_fall"] == limit
    assert item["word"] == "too small to tell"
    assert r.sentence(7) in r.block(r.plain(given), "Periods")


@pytest.mark.parametrize("counts", [[(3, 30), (3, 30)], [(1, 10), (1, 10)], [(7, 35), (7, 35)], [(2, 20), (3, 20)], [(6, 60), (5, 60)]])
def test_c8_96_the_limit_is_tested_against_one_minus_the_share_passed_in(counts: list[tuple[int, int]]) -> None:
    (k_a, n_a), (_, n_b) = counts
    s = r.stats()
    p_a = 1 - k_a / n_a
    limit = s.mde_two_proportion(p_a, n_a, n_b, alpha=s.DEFAULT_Q, power=s.POWER)
    item = r.result(r.periods_case(counts))["comparisons"][0]
    want = r.expected_comparisons(counts)[0]["word"]
    assert item["word"] == want
    if limit >= 1.0 - p_a and item["p_holm"] >= s.DEFAULT_Q:
        assert item["word"] == "too small to tell"


@pytest.mark.parametrize("counts", [[(40, 40), (38, 40)], [(20, 20), (20, 20)], [(5, 5), (0, 60)], [(60, 60), (30, 60)]])
def test_c8_96_with_every_landing_repaired_before_a_number_is_written(counts: list[tuple[int, int]]) -> None:
    (k_a, n_a), (_, n_b) = counts
    s = r.stats()
    limit = s.mde_two_proportion(0.0, n_a, n_b, alpha=s.DEFAULT_Q, power=s.POWER)
    assert 0 < limit <= 1
    doc = r.result(r.periods_case(counts))
    item = doc["comparisons"][0]
    assert item["smallest_fall"] == limit
    assert item["word"] == r.expected_comparisons(counts)[0]["word"]
    assert r.finite(doc)
