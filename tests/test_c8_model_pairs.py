"""Two models compared: every number is Prove's own on the two rows' counts, in the stated
order, with one Holm correction over every pair (C8.71); and a pair at its edges (C8.123)."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import pytest

import repairs_local as lv
import repairs_report as r

A, B, C = "claude-aaa-1", "claude-bbb-1", "claude-ccc-1"


def pair(tmp_path: Path, a: tuple[int, int], b: tuple[int, int], kind: str = "build") -> dict[str, Any]:
    """The one comparison of a branch whose two models have these counts, `a` first in text order."""
    (item,) = lv.check_pairs(tmp_path, {kind: {A: a, B: b}})
    assert (item["a"], item["b"]) == (A, B)
    return item


def both_ways(tmp_path: Path, x: tuple[int, int], y: tuple[int, int]) -> tuple[dict[str, Any], dict[str, Any]]:
    """The same two rows of counts with the models' names swapped."""
    one, other = pair(tmp_path, x, y), pair(tmp_path, y, x)
    # Each way round `p` is Prove's own on the counts in that order (held by `pair`). Prove's two
    # answers can differ in the last digits, so the two are held equal to within rounding.
    assert math.isclose(one["p"], other["p"], rel_tol=lv.SWAP_TOLERANCE, abs_tol=0.0)
    assert math.isclose(one["p_holm"], other["p_holm"], rel_tol=lv.SWAP_TOLERANCE, abs_tol=0.0)
    assert one["smallest_difference"] == other["smallest_difference"]
    return one, other


# --- C8.71: which pairs, in which order --------------------------------------------------------------------------


def test_c8_71_every_pair_within_a_task_type_and_none_across(tmp_path: Path) -> None:
    groups = {
        "tests": {C: (2, 12), A: (5, 14), B: (1, 16)}, "build": {B: (3, 20), C: (9, 20), A: (5, 20), "claude-ddd-1": (0, 11)},
        "fix": {A: (2, 9)}, "docs": {C: (1, 8), B: (4, 9)},
    }
    got = lv.check_pairs(tmp_path, groups)
    assert len(got) == 6 + 3 + 0 + 1
    assert [(item["kind"], item["a"], item["b"]) for item in got] == [
        ("build", A, B), ("build", A, C), ("build", A, "claude-ddd-1"), ("build", B, C), ("build", B, "claude-ddd-1"), ("build", C, "claude-ddd-1"),
        ("docs", B, C), ("tests", A, B), ("tests", A, C), ("tests", B, C),
    ]
    assert all(item["a"] < item["b"] for item in got), "a is the model first in text order"


def test_c8_71_comparisons_are_sorted_whatever_order_the_landings_came_in(tmp_path: Path) -> None:
    # The branch's first landings belong to the last task type and the last model.
    made = lv.Case(tmp_path)
    groups: dict[str, dict[str, tuple[int, int]]] = {"tests": {C: (2, 12), A: (5, 14), B: (1, 16)}, "build": {C: (9, 20), B: (3, 20), A: (5, 20)}}
    for kind in ("tests", "build"):
        for model in (C, B, A):
            made.group(kind, model, *groups[kind][model])
    got = made.by_model()["comparisons"]
    assert [(item["kind"], item["a"], item["b"]) for item in got] == [
        ("build", A, B), ("build", A, C), ("build", B, C), ("tests", A, B), ("tests", A, C), ("tests", B, C),
    ]
    assert got == lv.expected_pairs(groups)


def test_c8_71_text_order_decides_which_model_is_a(tmp_path: Path) -> None:
    groups = {"build": {"claude-opus-5-5": (2, 20), "claude-opus-5-10": (8, 20), "claude-haiku-5-5": (1, 20)}}
    got = lv.check_pairs(tmp_path, groups)
    assert [(item["a"], item["b"]) for item in got] == [
        ("claude-haiku-5-5", "claude-opus-5-10"), ("claude-haiku-5-5", "claude-opus-5-5"), ("claude-opus-5-10", "claude-opus-5-5"),
    ]


# --- C8.71: each number --------------------------------------------------------------------------------------------


def test_c8_71_p_is_the_second_item_of_fisher_test(tmp_path: Path) -> None:
    item = pair(tmp_path, (3, 40), (10, 40))
    s = r.stats()
    odds, p = s.fisher_test(3, 40, 10, 40)
    assert item["p"] == p and item["p"] != odds
    assert item["p_holm"] == float(s.holm((p,), s.DEFAULT_Q)[0]) == p, "one pair: Holm leaves its p as it is"


def test_c8_71_the_difference_is_interval_rd_on_b_minus_a_at_one_minus_q(tmp_path: Path) -> None:
    item = pair(tmp_path, (10, 20), (2, 20))
    s = r.stats()
    lo, hi = s.interval_rd(10, 20, 2, 20, alpha=s.DEFAULT_Q)
    assert item["difference"] == {"lo": lo, "hi": hi, "level": 1 - s.DEFAULT_Q}
    assert item["difference"]["level"] == 1 - s.DEFAULT_Q
    swapped = s.interval_rd(2, 20, 10, 20, alpha=s.DEFAULT_Q)
    assert item["difference"]["lo"] != swapped[0]


def test_c8_71_a_pair_where_b_is_lower_has_both_bounds_below_zero(tmp_path: Path) -> None:
    item = pair(tmp_path, (10, 20), (2, 20))
    assert item["difference"]["lo"] < item["difference"]["hi"] < 0
    assert item["difference"]["lo"] <= 2 / 20 - 10 / 20 <= item["difference"]["hi"]
    assert item["word"] == "lower"
    other = pair(tmp_path, (2, 20), (10, 20))
    assert 0 < other["difference"]["lo"] < other["difference"]["hi"] and other["word"] == "higher"


def test_c8_71_the_smallest_difference_is_the_larger_of_the_two_sides_limits(tmp_path: Path) -> None:
    s = r.stats()
    for x, y in (((3, 40), (10, 25)), ((10, 25), (3, 40)), ((7, 31), (2, 9)), ((1, 40), (1, 5))):
        item = pair(tmp_path, x, y)
        fall_a = float(s.mde_two_proportion(1 - x[0] / x[1], x[1], y[1], alpha=s.DEFAULT_Q, power=s.POWER))
        fall_b = float(s.mde_two_proportion(1 - y[0] / y[1], y[1], x[1], alpha=s.DEFAULT_Q, power=s.POWER))
        assert fall_a != fall_b
        assert item["smallest_difference"] == max(fall_a, fall_b)


def test_c8_71_the_limit_is_asked_of_the_share_not_repaired(tmp_path: Path) -> None:
    item = pair(tmp_path, (3, 40), (3, 40))
    s = r.stats()
    complement = float(s.mde_two_proportion(1 - 3 / 40, 40, 40, alpha=s.DEFAULT_Q, power=s.POWER))
    share = float(s.mde_two_proportion(3 / 40, 40, 40, alpha=s.DEFAULT_Q, power=s.POWER))
    assert complement != share and item["smallest_difference"] == complement


def test_c8_71_holm_is_one_call_over_every_pair_of_every_task_type_in_the_document_s_order(tmp_path: Path) -> None:
    # Two task types with one pair each; the two p differ, both are above 0 and the smaller is below 0.5.
    groups = {"build": {A: (3, 40), B: (10, 40)}, "tests": {A: (10, 40), B: (12, 40)}}
    got = lv.check_pairs(tmp_path, groups)
    s = r.stats()
    p = [s.fisher_test(3, 40, 10, 40)[1], s.fisher_test(10, 40, 12, 40)[1]]
    assert p[0] != p[1] and 0 < min(p) < 0.5
    together = [float(x) for x in s.holm(tuple(p), s.DEFAULT_Q)]
    assert [item["p"] for item in got] == p
    assert [item["p_holm"] for item in got] == together
    assert got[0]["p_holm"] != got[0]["p"], "with two pairs Holm moves the smaller p"
    alone = [float(s.holm((x,), s.DEFAULT_Q)[0]) for x in p]
    assert [item["p_holm"] for item in got] != alone, "one call per task type would leave each p as it is"


def test_c8_71_holm_keeps_the_document_s_order_when_a_later_p_is_the_smaller(tmp_path: Path) -> None:
    groups = {"build": {A: (10, 40), B: (12, 40)}, "docs": {A: (12, 40), B: (1, 40)}, "tests": {A: (5, 30), B: (9, 30)}}
    got = lv.check_pairs(tmp_path, groups)
    s = r.stats()
    p = [item["p"] for item in got]
    assert p[1] < p[2] < p[0]
    assert [item["p_holm"] for item in got] == [float(x) for x in s.holm(tuple(p), s.DEFAULT_Q)]
    assert len({item["p_holm"] for item in got}) >= 2


def test_c8_71_the_calls_made_to_prove_are_the_ones_named(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    s = r.stats()
    seen: dict[str, list[Any]] = {"wilson": [], "fisher_test": [], "interval_rd": [], "mde_two_proportion": [], "holm": []}

    def watch(name: str) -> None:
        real = getattr(s, name)

        def watched(*args: Any, **more: Any) -> Any:
            seen[name].append((args, more))
            return real(*args, **more)

        monkeypatch.setattr(s, name, watched)

    for name in seen:
        watch(name)
    lv.forget_local_modules()
    try:
        made = lv.pairs_case(tmp_path, {"build": {A: (3, 40), B: (10, 25)}, "tests": {A: (0, 12), B: (4, 16)}})
        doc = made.by_model()
    finally:
        monkeypatch.undo()
        lv.forget_local_modules()
    q = s.DEFAULT_Q
    assert seen["fisher_test"] == [((3, 40, 10, 25), {}), ((0, 12, 4, 16), {})]
    assert seen["interval_rd"] == [((3, 40, 10, 25), {"alpha": q}), ((0, 12, 4, 16), {"alpha": q})]
    limits = [call for call in seen["mde_two_proportion"] if call[0][0] != 1.0]  # a side with no repair may be asked or not; it is never written
    assert sorted(limits, key=repr) == sorted([
        ((1 - 3 / 40, 40, 25), {"alpha": q, "power": s.POWER}), ((1 - 10 / 25, 25, 40), {"alpha": q, "power": s.POWER}),
        ((1 - 4 / 16, 16, 12), {"alpha": q, "power": s.POWER}),
    ], key=repr)
    assert len(seen["holm"]) == 1
    (given, *rest), more = seen["holm"][0]
    assert isinstance(given, tuple) and list(given) == [item["p"] for item in doc["comparisons"]]
    assert (rest == [q] and more == {}) or (rest == [] and list(more.values()) == [q])
    rows = [((row["repaired_in_window"], row["matured"]), {"level": s.WILSON_LEVEL}) for row in doc["rows"]]
    assert sorted(seen["wilson"], key=repr) == sorted(rows, key=repr)


# --- C8.71: the fixed cases ---------------------------------------------------------------------------------------------


def test_c8_71_four_of_twenty_against_one_of_twenty_is_too_small_to_tell_both_ways_round(tmp_path: Path) -> None:
    one, other = both_ways(tmp_path, (4, 20), (1, 20))
    assert one["word"] == other["word"] == "too small to tell"
    s = r.stats()
    limit = float(s.mde_two_proportion(1 - 4 / 20, 20, 20, alpha=s.DEFAULT_Q, power=s.POWER))
    assert one["smallest_difference"] == limit == 1.0 - (1 - 4 / 20)
    # The limit equals the higher rate only in floating point: compared with k / n the pair would look able to catch a difference.
    assert limit < 4 / 20
    assert one["p_holm"] >= s.DEFAULT_Q


def test_c8_71_none_of_ten_against_five_of_ten_alone_is_higher_one_way_and_lower_the_other(tmp_path: Path) -> None:
    one, other = both_ways(tmp_path, (0, 10), (5, 10))
    assert (one["word"], other["word"]) == ("higher", "lower")
    s = r.stats()
    assert one["p"] < s.DEFAULT_Q and round(one["p"], 3) == 0.033
    # Its limit is the higher rate: the limit would call it too small, and the word's rows put a significant difference first.
    assert one["smallest_difference"] == 0.5 == max(1.0 - (1 - 0 / 10), 1.0 - (1 - 5 / 10))
    assert one["difference"]["lo"] > 0 and other["difference"]["hi"] < 0


def test_c8_71_swapping_the_names_gives_prove_s_interval_on_the_swapped_counts(tmp_path: Path) -> None:
    one, other = both_ways(tmp_path, (3, 40), (10, 25))
    s = r.stats()
    assert (one["difference"]["lo"], one["difference"]["hi"]) == tuple(float(x) for x in s.interval_rd(3, 40, 10, 25, alpha=s.DEFAULT_Q))
    assert (other["difference"]["lo"], other["difference"]["hi"]) == tuple(float(x) for x in s.interval_rd(10, 25, 3, 40, alpha=s.DEFAULT_Q))


@pytest.mark.parametrize("x, y", [
    ((3, 40), (10, 40)), ((10, 20), (2, 20)), ((5, 40), (5, 40)), ((7, 31), (0, 17)), ((1, 1), (1, 1)), ((1, 2), (1, 60)), ((30, 60), (29, 60)),
    ((13, 27), (2, 55)), ((1, 40), (39, 40)), ((0, 1), (1, 1)), ((2, 3), (0, 40)), ((40, 40), (0, 40)),
])
def test_c8_71_fixed_counts_both_ways_round(tmp_path: Path, x: tuple[int, int], y: tuple[int, int]) -> None:
    one, other = both_ways(tmp_path, x, y)
    assert other["word"] == lv.TRADED.get(one["word"], one["word"])


@pytest.mark.parametrize("x, y", [((2, 2), (2, 14)), ((0, 2), (19, 23)), ((2, 2), (4, 23)), ((2, 4), (0, 12))])
def test_c8_71_where_prove_s_p_sits_on_the_limit_each_way_round_follows_its_own_number(tmp_path: Path, x: tuple[int, int], y: tuple[int, int]) -> None:
    # The four pairs up to 40 a side whose p is 0.05 one way round and one digit off it the other.
    s = r.stats()
    forward, back = float(s.fisher_test(*x, *y)[1]), float(s.fisher_test(*y, *x)[1])
    assert (forward < s.DEFAULT_Q) != (back < s.DEFAULT_Q) and math.isclose(forward, back, rel_tol=lv.SWAP_TOLERANCE)
    one, other = both_ways(tmp_path, x, y)
    assert (one["p"], other["p"]) == (forward, back)
    significant, not_significant = (one, other) if forward < s.DEFAULT_Q else (other, one)
    assert significant["word"] in ("lower", "higher")
    assert not_significant["word"] in ("too small to tell", "no significant difference")


# --- C8.123: a pair at its edges ------------------------------------------------------------------------------------------


def test_c8_123_one_side_with_no_repair_takes_the_other_side_s_limit(tmp_path: Path) -> None:
    one, other = both_ways(tmp_path, (0, 20), (4, 20))
    s = r.stats()
    limit = float(s.mde_two_proportion(1 - 4 / 20, 20, 20, alpha=s.DEFAULT_Q, power=s.POWER))
    assert one["smallest_difference"] == other["smallest_difference"] == limit
    assert one["word"] == other["word"] == "too small to tell"


def test_c8_123_no_repair_on_either_side_has_a_null_smallest_difference(tmp_path: Path) -> None:
    item = pair(tmp_path, (0, 20), (0, 20))
    assert item["smallest_difference"] is None and item["word"] == "too small to tell"
    assert item["p"] == 1.0 and item["p_holm"] == 1.0
    assert r.finite(item["difference"])


def test_c8_123_every_landing_repaired_on_both_sides_writes_a_number(tmp_path: Path) -> None:
    item = pair(tmp_path, (20, 20), (20, 20))
    assert type(item["smallest_difference"]) is float and 0 < item["smallest_difference"] <= 1
    assert item["word"] == "no significant difference"
    assert r.finite(item)


def test_c8_123_four_of_forty_against_four_of_forty_is_too_small_to_tell(tmp_path: Path) -> None:
    item = pair(tmp_path, (4, 40), (4, 40))
    assert item["word"] == "too small to tell"
    assert item["smallest_difference"] == 0.09999999999999998 < 4 / 40


def test_c8_123_no_significant_difference_never_has_a_null_smallest_difference(tmp_path: Path) -> None:
    groups = {"build": {A: (0, 20), B: (0, 20)}, "docs": {A: (20, 20), B: (20, 20)}, "fix": {A: (0, 20), B: (4, 20)}, "tests": {A: (30, 60), B: (29, 60)}}
    got = lv.check_pairs(tmp_path, groups)
    assert {item["word"] for item in got} == {"too small to tell", "no significant difference"}
    for item in got:
        if item["word"] == "no significant difference":
            assert item["smallest_difference"] is not None


def test_c8_123_the_document_parses_with_a_reader_that_refuses_nan_and_infinity(tmp_path: Path) -> None:
    groups = {"build": {A: (0, 20), B: (0, 20), C: (20, 20)}, "docs": {A: (20, 20), B: (20, 20)}, "fix": {A: (0, 20), B: (20, 20)}, "tests": {A: (0, 1), B: (1, 1)}}
    made = lv.pairs_case(tmp_path, groups)
    out = made.folder / "edges.json"
    lv.done_ok(lv.run("by-model", *made.args(), "--out", out))
    data = out.read_bytes()
    assert b"NaN" not in data and b"Infinity" not in data
    doc = lv.strict(data)
    assert doc["comparisons"] == lv.expected_pairs(groups)
    assert r.finite(doc)


# --- C8.123: no matured landing, with Prove made to fail as loudly as it can -------------------------------------------------


@pytest.fixture
def refusing(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Make Prove raise at `n == 0` wherever it could be reached, and `holm` raise when asked."""
    s = r.stats()
    seen: dict[str, list[Any]] = {"wilson": [], "fisher_test": [], "interval_rd": [], "mde_two_proportion": [], "holm": []}
    reals = {name: getattr(s, name) for name in seen}
    state = {"holm": True}

    def wilson(k: int, n: int, **more: Any) -> Any:
        seen["wilson"].append((k, n))
        if n == 0:
            raise RuntimeError("wilson was called with no matured landing")
        return reals["wilson"](k, n, **more)

    def two_sided(name: str) -> Any:
        def call(k_a: Any, n_a: int, k_b: Any, n_b: int, **more: Any) -> Any:
            seen[name].append((k_a, n_a, k_b, n_b))
            if n_a == 0 or n_b == 0:
                raise RuntimeError(f"{name} was called for a model with no matured landing")
            return reals[name](k_a, n_a, k_b, n_b, **more)

        return call

    def mde(p_a: float, n_a: int, n_b: int, **more: Any) -> Any:
        seen["mde_two_proportion"].append((p_a, n_a, n_b))
        if n_a == 0 or n_b == 0:
            raise RuntimeError("mde_two_proportion was called for a model with no matured landing")
        return reals["mde_two_proportion"](p_a, n_a, n_b, **more)

    def holm(p: Any, *rest: Any, **more: Any) -> Any:
        seen["holm"].append(tuple(p))
        if not state["holm"] or len(tuple(p)) == 0:
            raise RuntimeError("holm was called with nothing to adjust")
        return reals["holm"](p, *rest, **more)

    monkeypatch.setattr(s, "wilson", wilson)
    monkeypatch.setattr(s, "fisher_test", two_sided("fisher_test"))
    monkeypatch.setattr(s, "interval_rd", two_sided("interval_rd"))
    monkeypatch.setattr(s, "mde_two_proportion", mde)
    monkeypatch.setattr(s, "holm", holm)
    lv.forget_local_modules()
    yield seen, state
    monkeypatch.undo()
    lv.forget_local_modules()


def test_c8_123_the_patches_do_reach_the_run(tmp_path: Path, refusing: Any) -> None:
    seen, _ = refusing
    lv.pairs_case(tmp_path, {"build": {A: (3, 20), B: (9, 20)}}).by_model()
    assert seen["wilson"] and seen["fisher_test"] == [(3, 20, 9, 20)] and seen["interval_rd"] == [(3, 20, 9, 20)]
    assert len(seen["mde_two_proportion"]) == 2 and len(seen["holm"]) == 1


def test_c8_123_a_row_whose_landings_are_all_younger_than_the_window_has_a_null_rate_and_is_in_no_pair(tmp_path: Path, refusing: Any) -> None:
    seen, _ = refusing
    made = lv.Case(tmp_path)
    made.group("build", A, 3, 20)
    made.group("build", B, 0, 0, young=5, young_repaired=2)
    made.group("build", C, 9, 20)
    made.group("tests", A, 0, 0, young=3)
    made.group("tests", B, 2, 10)
    doc = made.by_model()  # the run ends
    young = lv.row_of(doc, "build", B)
    assert lv.counts(young) == (5, 0, 0) and young["rate"] is None
    assert lv.row_of(doc, "tests", A)["rate"] is None
    assert [(item["kind"], item["a"], item["b"]) for item in doc["comparisons"]] == [("build", A, C)]
    assert all(n > 0 for _, n in seen["wilson"])
    assert seen["fisher_test"] == [(3, 20, 9, 20)] == seen["interval_rd"]
    assert all(n_a > 0 and n_b > 0 for _, n_a, n_b in seen["mde_two_proportion"])
    assert doc["comparisons"] == lv.expected_pairs({"build": {A: (3, 20), C: (9, 20)}})
    text = made.table()
    assert text.count(lv.NO_MATURED) == 2


def test_c8_123_with_no_pair_holm_is_not_called_and_comparisons_is_empty(tmp_path: Path, refusing: Any) -> None:
    seen, state = refusing
    state["holm"] = False  # any call of holm raises
    for groups in ({"build": {A: (3, 20)}, "tests": {B: (9, 20)}}, {"build": {A: (3, 20), B: (0, 0)}}, {"build": {A: (0, 0), B: (0, 0)}}):
        made = lv.pairs_case(tmp_path, groups)
        doc = made.by_model()
        assert doc["comparisons"] == []
        made.table()
    assert seen["holm"] == [] and seen["fisher_test"] == [] and seen["interval_rd"] == [] and seen["mde_two_proportion"] == []


def test_c8_123_with_no_landing_at_all_prove_is_asked_nothing(tmp_path: Path, refusing: Any) -> None:
    seen, state = refusing
    state["holm"] = False
    doc = lv.Case(tmp_path).by_model()
    assert doc["rows"] == [] and doc["comparisons"] == []
    assert all(calls == [] for calls in seen.values())
