"""The word for two models follows the table of words, rows in order, on every generated pair:
`n` from 1 to 40 on each side, every `k`, one to three pairs in an output (C8.124)."""

from __future__ import annotations

import itertools
import math
import tempfile
from pathlib import Path
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

import repairs_local as lv
import repairs_report as r

A, B = "claude-aaa-1", "claude-bbb-1"
KINDS = ("build", "fix", "tests")

side = st.integers(min_value=1, max_value=40).flatmap(lambda n: st.tuples(st.integers(min_value=0, max_value=n), st.just(n)))
one_pair = st.tuples(side, side)


def worked(pairs: list[tuple[tuple[int, int], tuple[int, int]]]) -> list[dict[str, Any]]:
    """`smallest_difference`, whether each pair can catch a difference, and the word, worked out
    here from Prove's own numbers and the table, apart from the helper the other files use."""
    s = r.stats()
    q = s.DEFAULT_Q
    rows = []
    for (k_a, n_a), (k_b, n_b) in pairs:
        p_a, p_b = 1 - k_a / n_a, 1 - k_b / n_b
        fall_a = None if k_a == 0 else float(s.mde_two_proportion(p_a, n_a, n_b, alpha=q, power=s.POWER))
        fall_b = None if k_b == 0 else float(s.mde_two_proportion(p_b, n_b, n_a, alpha=q, power=s.POWER))
        kept = [fall for fall in (fall_a, fall_b) if fall is not None]
        assert all(math.isfinite(fall) for fall in kept)
        smallest = max(kept) if kept else None
        can_catch = smallest is not None and not smallest >= max(1.0 - p_a, 1.0 - p_b)
        rows.append({"p": float(s.fisher_test(k_a, n_a, k_b, n_b)[1]), "smallest": smallest, "can_catch": can_catch, "sign": k_b * n_a - k_a * n_b})
    for row, adjusted in zip(rows, s.holm(tuple(row["p"] for row in rows), q)):
        row["p_holm"] = float(adjusted)
        if row["p_holm"] < q and row["sign"] < 0:
            row["word"] = "lower"
        elif row["p_holm"] < q and row["sign"] > 0:
            row["word"] = "higher"
        elif not row["can_catch"]:
            row["word"] = "too small to tell"
        else:
            row["word"] = "no significant difference"
    return rows


def run_pairs(folder: Path, pairs: list[tuple[tuple[int, int], tuple[int, int]]]) -> list[dict[str, Any]]:
    """One output with these pairs, each in its own task type. Returns its comparisons, read
    with a parser that refuses NaN and an infinity."""
    groups = {KINDS[index]: {A: a, B: b} for index, (a, b) in enumerate(pairs)}
    got = lv.pairs_case(folder, groups).by_model()["comparisons"]
    assert [(item["kind"], item["a"], item["b"]) for item in got] == [(KINDS[index], A, B) for index in range(len(pairs))]
    return got


def check(folder: Path, pairs: list[tuple[tuple[int, int], tuple[int, int]]]) -> None:
    s = r.stats()
    q = s.DEFAULT_Q
    got, want = run_pairs(folder, pairs), worked(pairs)
    for item, row in zip(got, want):
        assert r.finite(item)
        assert item["p"] == row["p"] and item["p_holm"] == row["p_holm"]
        assert item["smallest_difference"] == row["smallest"]
        assert item["word"] == row["word"], (pairs, item, row)
        if item["p_holm"] < q:
            assert item["word"] in ("lower", "higher")
        if item["word"] == "no significant difference":
            assert item["smallest_difference"] is not None
        if item["smallest_difference"] is None:
            assert item["word"] != "no significant difference"
        assert item["word"] in lv.WORDS
    # The same rows with the two models' names swapped.
    swapped = [(b, a) for a, b in pairs]
    back, back_want = run_pairs(folder, swapped), worked(swapped)
    for item, other, row in zip(got, back, back_want):
        assert math.isclose(item["p"], other["p"], rel_tol=lv.SWAP_TOLERANCE, abs_tol=0.0)
        assert math.isclose(item["p_holm"], other["p_holm"], rel_tol=lv.SWAP_TOLERANCE, abs_tol=0.0)
        assert item["smallest_difference"] == other["smallest_difference"]
        assert other["word"] == row["word"]
        if (item["p_holm"] < q) == (other["p_holm"] < q):
            assert other["word"] == lv.TRADED.get(item["word"], item["word"]), (pairs, item, other)


# --- the generated set ---------------------------------------------------------------------------------------------


@settings(max_examples=250, deadline=None, derandomize=True, suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture])
@given(st.lists(one_pair, min_size=1, max_size=3))
def test_c8_124_the_word_follows_the_table_on_generated_pairs(pairs: list[tuple[tuple[int, int], tuple[int, int]]]) -> None:
    with tempfile.TemporaryDirectory() as folder:
        check(Path(folder), pairs)


# --- the fixed corpus ----------------------------------------------------------------------------------------------

CORPUS: list[list[tuple[tuple[int, int], tuple[int, int]]]] = [
    [((0, 10), (5, 10))],  # significant, though its limit is the higher rate
    [((4, 20), (1, 20))],  # the limit equals the higher rate only in floating point
    [((0, 20), (4, 20))], [((0, 20), (0, 20))], [((20, 20), (20, 20))], [((4, 40), (4, 40))],
    [((1, 1), (1, 1))], [((0, 1), (1, 1))], [((0, 1), (0, 1))], [((1, 1), (0, 40))], [((40, 40), (0, 40))], [((0, 40), (0, 1))],
    [((39, 40), (40, 40))], [((20, 40), (21, 40))], [((1, 40), (2, 40))], [((3, 40), (10, 40))], [((10, 40), (3, 25))],
    [((2, 2), (2, 14))], [((2, 4), (0, 12))],  # p on the limit itself
    [((0, 10), (5, 10)), ((4, 20), (1, 20))],  # the same pair is no longer significant beside another
    [((0, 10), (5, 10)), ((0, 30), (20, 30))], [((3, 40), (10, 40)), ((10, 40), (12, 40))],
    [((0, 20), (0, 20)), ((20, 20), (20, 20)), ((0, 20), (4, 20))],
    [((0, 40), (40, 40)), ((40, 40), (0, 40)), ((20, 40), (20, 40))],
    [((1, 40), (39, 40)), ((0, 1), (1, 1)), ((7, 31), (2, 9))],
    [((5, 13), (5, 13)), ((6, 13), (5, 13)), ((5, 13), (6, 13))],
]


@pytest.mark.parametrize("pairs", CORPUS, ids=lambda pairs: " ".join(f"{a[0]}of{a[1]}v{b[0]}of{b[1]}" for a, b in pairs))
def test_c8_124_the_fixed_corpus(tmp_path: Path, pairs: list[tuple[tuple[int, int], tuple[int, int]]]) -> None:
    check(tmp_path, pairs)


def test_c8_124_the_corpus_holds_every_word_and_every_edge() -> None:
    words = {row["word"] for pairs in CORPUS for row in worked(pairs)}
    assert words == set(lv.WORDS)
    flat = [pair for pairs in CORPUS for pair in pairs]
    assert any(a[0] == 0 and b[0] == 0 for a, b in flat) and any(a[0] == a[1] and b[0] == b[1] for a, b in flat)
    assert any((a[0] == 0) != (b[0] == 0) for a, b in flat)
    assert {len(pairs) for pairs in CORPUS} == {1, 2, 3}
    # A pair that is significant and whose limit says it cannot catch a difference: the rows' order decides.
    row = worked([((0, 10), (5, 10))])[0]
    assert row["word"] == "higher" and not row["can_catch"]


@pytest.mark.parametrize("n", [1, 2, 3, 5, 8])
def test_c8_124_every_k_on_both_sides_for_small_n(tmp_path: Path, n: int) -> None:
    for k_a, k_b in itertools.product(range(n + 1), repeat=2):
        check(tmp_path, [((k_a, n), (k_b, n + 1))])
