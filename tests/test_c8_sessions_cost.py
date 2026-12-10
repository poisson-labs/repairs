"""The cost record of a session: the last one's total, null unless it is a finite number of 0
or more, and whether it covers every token counted (C8.69). Also the line's `effort` and `pulls`."""

from __future__ import annotations

from typing import Any

import pytest

import repairs_local as lv


def body() -> list[dict[str, Any]]:
    return [lv.user(0), lv.assistant(1_000, mid="msg_1", usage=(10, 100, 0, 0)), lv.assistant(2_000, model=lv.SONNET, mid="msg_2", usage=(5, 50, 0, 0))]


FULL = {lv.OPUS: 105, lv.SONNET: 50}


def cost(*records: dict[str, Any], subagents: Any = ()) -> tuple[Any, Any]:
    line = lv.summarize([*body(), *records], subagents=subagents)
    return line["cost_usd"], line["cost_covers"]


def test_c8_69_cost_usd_is_the_cost_record_s_total() -> None:
    assert cost(lv.cost_state(3.75, FULL)) == (3.75, "all")
    assert cost(lv.cost_state(12, FULL)) == (12, "all")


def test_c8_69_a_total_of_zero_is_a_cost_and_not_null() -> None:
    usd, covers = cost(lv.cost_state(0, FULL))
    assert usd == 0 and usd is not None and type(usd) in (int, float) and covers == "all"
    assert cost(lv.cost_state(0.0, FULL)) == (0.0, "all")


def test_c8_69_with_no_cost_record_both_are_null() -> None:
    assert cost() == (None, None)


def test_c8_69_it_is_the_last_cost_record_s_total() -> None:
    assert cost(lv.cost_state(1.0, FULL), lv.cost_state(2.5, FULL), lv.cost_state(2.0, FULL)) == (2.0, "all")
    # The last in the file, wherever it sits among the other records.
    line = lv.summarize([lv.cost_state(9.0, FULL), *body(), lv.cost_state(4.0, FULL), lv.user(3_000)])
    assert (line["cost_usd"], line["cost_covers"]) == (4.0, "all")


def test_c8_69_the_last_record_decides_even_when_an_earlier_one_was_good() -> None:
    assert cost(lv.cost_state(1.0, FULL), lv.cost_state(None, FULL)) == (None, None)
    assert cost(lv.cost_state(1.0, FULL), lv.cost_state(float("nan"), FULL)) == (None, None)
    # And what covers is the last record's own.
    assert cost(lv.cost_state(1.0, FULL, unknown=True), lv.cost_state(2.0, FULL)) == (2.0, "all")
    assert cost(lv.cost_state(1.0, FULL), lv.cost_state(2.0, FULL, unknown=True)) == (2.0, "part")
    assert cost(lv.cost_state(1.0, {lv.OPUS: 1}), lv.cost_state(2.0, FULL)) == (2.0, "all")


@pytest.mark.parametrize("total", [True, False, -0.01, -5, float("nan"), float("inf"), float("-inf"), "3.75", None, [3.75], {"usd": 3.75}], ids=repr)
def test_c8_69_cost_usd_is_null_for_a_bool_a_negative_nan_an_infinity_or_anything_else_and_so_is_cost_covers(total: Any) -> None:
    assert cost(lv.cost_state(total, FULL)) == (None, None)
    assert cost(lv.cost_state(total, FULL, unknown=True)) == (None, None)


def test_c8_69_a_missing_total_is_null() -> None:
    record = lv.cost_state(1.0, FULL)
    del record["totalCostUSD"]
    assert cost(record) == (None, None)


# --- cost_covers, each case alone ------------------------------------------------------------------------


def test_c8_69_part_when_the_record_says_a_model_s_cost_is_unknown() -> None:
    assert cost(lv.cost_state(3.75, FULL, unknown=True)) == (3.75, "part")


def test_c8_69_part_when_a_counted_model_is_not_in_the_record() -> None:
    assert cost(lv.cost_state(3.75, {lv.OPUS: 105})) == (3.75, "part")
    assert cost(lv.cost_state(3.75, {lv.SONNET: 50})) == (3.75, "part")
    assert cost(lv.cost_state(3.75, {})) == (3.75, "part")
    assert cost(lv.cost_state(3.75, None)) == (3.75, "part")


def test_c8_69_part_when_a_model_s_counted_output_is_more_than_the_record_holds() -> None:
    assert cost(lv.cost_state(3.75, {lv.OPUS: 99, lv.SONNET: 50})) == (3.75, "part")
    assert cost(lv.cost_state(3.75, {lv.OPUS: 105, lv.SONNET: 49})) == (3.75, "part")


def test_c8_69_all_when_the_record_holds_as_many_output_tokens_or_more() -> None:
    assert cost(lv.cost_state(3.75, {lv.OPUS: 100, lv.SONNET: 50})) == (3.75, "all")  # exactly the counted ones
    assert cost(lv.cost_state(3.75, {lv.OPUS: 106, lv.SONNET: 53})) == (3.75, "all")
    # A model the record lists that the log never counted takes nothing away.
    assert cost(lv.cost_state(3.75, {**FULL, lv.HAIKU: 900})) == (3.75, "all")


@pytest.mark.parametrize("unknown", [False, None])
def test_c8_69_a_record_that_does_not_say_a_cost_is_unknown_covers(unknown: Any) -> None:
    assert cost(lv.cost_state(3.75, FULL, unknown=unknown)) == (3.75, "all")
    record = lv.cost_state(3.75, FULL)
    del record["hasUnknownModelCost"]
    assert cost(record) == (3.75, "all")


def test_c8_69_the_subagents_tokens_are_among_those_the_record_must_cover() -> None:
    sub = [lv.assistant(0, model=lv.HAIKU, mid="msg_s", usage=(1, 30, 0, 0))]
    assert cost(lv.cost_state(3.75, FULL), subagents=[sub]) == (3.75, "part")  # the subagent's model is missing
    assert cost(lv.cost_state(3.75, {**FULL, lv.HAIKU: 29}), subagents=[sub]) == (3.75, "part")
    assert cost(lv.cost_state(3.75, {**FULL, lv.HAIKU: 31}), subagents=[sub]) == (3.75, "all")
    more_opus = [lv.assistant(0, mid="msg_s", usage=(1, 30, 0, 0))]
    assert cost(lv.cost_state(3.75, FULL), subagents=[more_opus]) == (3.75, "part")  # 130 counted, 105 held
    assert cost(lv.cost_state(3.75, {lv.OPUS: 130, lv.SONNET: 50}), subagents=[more_opus]) == (3.75, "all")


def test_c8_69_a_subagent_file_s_cost_record_is_not_the_session_s() -> None:
    sub = [lv.assistant(0, model=lv.HAIKU, mid="msg_s", usage=(1, 30, 0, 0)), lv.cost_state(50.0, {lv.HAIKU: 30})]
    assert cost(subagents=[sub]) == (None, None)
    assert cost(lv.cost_state(3.75, {**FULL, lv.HAIKU: 30}), subagents=[sub]) == (3.75, "all")


def test_c8_69_a_session_with_no_counted_message_and_a_cost_record_is_covered() -> None:
    line = lv.summarize([lv.user(0), lv.cost_state(0.25, {})])
    assert (line["cost_usd"], line["cost_covers"], line["models"], line["main_model"]) == (0.25, "all", {}, None)


# --- effort and pulls ----------------------------------------------------------------------------------------


def test_the_distinct_effort_strings_of_the_session_file_sorted() -> None:
    line = lv.summarize([
        lv.assistant(0, mid="a", effort="medium"), lv.assistant(1_000, mid="b", effort="high"), lv.assistant(2_000, mid="c", effort="medium"),
        lv.assistant(3_000, mid="d", effort=None), lv.assistant(4_000, mid="e", effort=3), lv.assistant(5_000, mid="f", effort="xhigh"),
    ], subagents=[[lv.assistant(0, mid="s", effort="max")]])
    assert line["effort"] == ["high", "medium", "xhigh"]
    assert lv.summarize([lv.user(0)])["effort"] == []


def test_pulls_hold_each_pair_once_sorted_by_repo_without_case_then_number() -> None:
    line = lv.summarize([
        lv.pr_link("acme/shop", 12), lv.pr_link("Zeta/tool", 3), lv.pr_link("acme/shop", 2), lv.pr_link("acme/shop", 12),
        lv.pr_link("beta/kit", 40), *[lv.pr_link("acme/shop", 2) for _ in range(37)], lv.pr_link("Zeta/tool", 1),
    ])
    assert line["pulls"] == [
        {"repo": "acme/shop", "number": 2}, {"repo": "acme/shop", "number": 12}, {"repo": "beta/kit", "number": 40},
        {"repo": "Zeta/tool", "number": 1}, {"repo": "Zeta/tool", "number": 3},
    ]


@pytest.mark.parametrize("repo, number", [
    ("shop", 5), ("acme/shop/extra", 5), ("acme shop/x", 5), ("https://github.com/acme/shop", 5), ("", 5), (None, 5), (5, 5), ("acme/", 5),
    ("/shop", 5), ("acme/shop", 0), ("acme/shop", -4), ("acme/shop", "5"), ("acme/shop", 2.5), ("acme/shop", None), ("acme/shop", True),
], ids=repr)
def test_a_link_whose_repo_is_not_a_slug_or_whose_number_is_not_a_positive_whole_number_is_skipped(repo: Any, number: Any) -> None:
    line = lv.summarize([lv.pr_link("acme/shop", 9), lv.pr_link(repo, number)])
    assert line["pulls"] == [{"repo": "acme/shop", "number": 9}]


def test_a_slug_may_hold_githubs_characters() -> None:
    line = lv.summarize([lv.pr_link("Poisson-Labs_1/re.pairs-2", 7)])
    assert line["pulls"] == [{"repo": "Poisson-Labs_1/re.pairs-2", "number": 7}]
