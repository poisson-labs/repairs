"""Time in a session: turn records in order of time then line, gaps against 300 seconds exactly,
waits on a person apart from every other long gap, whole-second totals (C8.67)."""

from __future__ import annotations

from typing import Any

import pytest

import repairs_local as lv

NONE = {"count": 0, "total_s": 0}


def times(line: dict[str, Any]) -> tuple[Any, ...]:
    return line["first"], line["last"], line["active_s"], line["waits"], line["other_gaps"]


def test_c8_67_first_and_last_are_the_earliest_and_latest_turn_records_in_utc_with_milliseconds() -> None:
    line = lv.summarize([lv.user(1_234), lv.assistant(61_007, mid="msg_1"), lv.user(125_999, tool_result=True)])
    assert (line["first"], line["last"]) == ("2026-03-01T10:00:01.234Z", "2026-03-01T10:02:05.999Z")
    assert line["active_s"] == 124


def test_c8_67_a_session_with_no_turn_record_has_null_times_and_zeros() -> None:
    for records in ([], [lv.pr_link("acme/shop", 1), lv.cost_state(1.0, {})], [lv.user(None), lv.assistant(None, mid="msg_1")]):
        assert times(lv.summarize(records)) == (None, None, 0, NONE, NONE)


def test_c8_67_one_turn_record_has_no_gap() -> None:
    assert times(lv.summarize([lv.user(5_000)])) == (lv.at(5_000), lv.at(5_000), 0, NONE, NONE)


def test_c8_67_a_record_with_no_readable_time_is_no_turn_record_and_its_tokens_still_count() -> None:
    line = lv.summarize([
        lv.user(0), lv.assistant(None, mid="msg_1", usage=(1, 2, 3, 4)), lv.assistant(10_000, mid="msg_2", usage=(1, 2, 3, 4)),
        {**lv.user(0), "timestamp": "yesterday"}, {**lv.assistant(0, mid="msg_3", usage=(1, 2, 3, 4)), "timestamp": 1_770_000_000},
        {**lv.user(0), "timestamp": None},
    ])
    assert times(line) == (lv.at(0), lv.at(10_000), 10, NONE, NONE)
    assert line["models"] == {lv.OPUS: lv.tokens(3, 3, 6, 9, 12)}


# --- order ---------------------------------------------------------------------------------------------


def test_c8_67_a_file_whose_records_step_back_gives_no_negative_gap() -> None:
    # In file order the gaps would be +100 s, -90 s, +200 s; in time order they are 10, 90 and 110.
    line = lv.summarize([lv.user(0), lv.assistant(100_000, mid="msg_1"), lv.user(10_000, tool_result=True), lv.assistant(210_000, mid="msg_2")])
    assert times(line) == (lv.at(0), lv.at(210_000), 210, NONE, NONE)


def test_c8_67_a_step_back_takes_no_time_off_active_s() -> None:
    forward = lv.summarize([lv.user(0), lv.assistant(50_000, mid="msg_1"), lv.assistant(60_000, mid="msg_2"), lv.assistant(250_000, mid="msg_3")])
    stepped = lv.summarize([lv.user(0), lv.assistant(60_000, mid="msg_2"), lv.assistant(50_000, mid="msg_1"), lv.assistant(250_000, mid="msg_3")])
    assert forward["active_s"] == stepped["active_s"] == 250
    assert times(forward) == times(stepped)


def test_c8_67_the_order_of_time_decides_which_record_ends_a_long_gap() -> None:
    # By time: person at 0, assistant at 1 s, then 400 s to a person record. In the file the person record comes second.
    line = lv.summarize([lv.user(0), lv.user(401_000), lv.assistant(1_000, mid="msg_1")])
    assert times(line) == (lv.at(0), lv.at(401_000), 1, {"count": 1, "total_s": 400}, NONE)
    # The other way: by time the long gap ends in the assistant record.
    line = lv.summarize([lv.user(0), lv.assistant(401_000, mid="msg_1"), lv.user(1_000)])
    assert times(line) == (lv.at(0), lv.at(401_000), 1, NONE, {"count": 1, "total_s": 400})


def test_c8_67_two_records_at_one_timestamp_are_taken_in_line_order() -> None:
    # After 400 s two records share one time. The one on the earlier line ends the long gap.
    person_first = lv.summarize([lv.assistant(0, mid="msg_1"), lv.user(400_000), lv.assistant(400_000, mid="msg_2")])
    assert times(person_first) == (lv.at(0), lv.at(400_000), 0, {"count": 1, "total_s": 400}, NONE)
    reply_first = lv.summarize([lv.assistant(0, mid="msg_1"), lv.assistant(400_000, mid="msg_2"), lv.user(400_000)])
    assert times(reply_first) == (lv.at(0), lv.at(400_000), 0, NONE, {"count": 1, "total_s": 400})


# --- 300 seconds ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("gap, active", [(299_999, True), (300_000, True), (300_001, False), (300_999, False), (301_000, False)])
def test_c8_67_a_gap_of_300_000_seconds_is_active_and_one_of_300_001_is_not(gap: int, active: bool) -> None:
    line = lv.summarize([lv.user(0), lv.user(gap)])
    if active:
        assert times(line)[2:] == (gap // 1000, NONE, NONE)
    else:
        assert times(line)[2:] == (0, {"count": 1, "total_s": gap // 1000}, NONE)
    reply = lv.summarize([lv.user(0), lv.assistant(gap, mid="msg_1")])
    if active:
        assert times(reply)[2:] == (gap // 1000, NONE, NONE)
    else:
        assert times(reply)[2:] == (0, NONE, {"count": 1, "total_s": gap // 1000})


# --- what a long gap ends in ----------------------------------------------------------------------------


def test_c8_67_a_long_gap_ending_in_a_person_record_is_a_wait() -> None:
    for person in (lv.user(1_000_000), lv.user(1_000_000, blocks=True), lv.user(1_000_000, meta=False)):
        line = lv.summarize([lv.assistant(0, mid="msg_1"), person])
        assert times(line)[2:] == (0, {"count": 1, "total_s": 1000}, NONE)


@pytest.mark.parametrize("ending", [
    lv.user(1_000_000, tool_result=True),
    lv.user(1_000_000, meta=True),
    lv.user(1_000_000, meta=True, tool_result=True),
    lv.assistant(1_000_000, mid="msg_2"),
    {**lv.user(1_000_000), "message": {"role": "user", "content": [{"type": "text", "text": "x"}, {"type": "tool_result", "content": "y"}]}},
], ids=["tool result", "isMeta", "isMeta tool result", "assistant", "a tool result among other blocks"])
def test_c8_67_a_long_gap_ending_in_a_tool_result_an_ismeta_record_or_an_assistant_record_is_another_gap(ending: dict[str, Any]) -> None:
    line = lv.summarize([lv.user(0), ending])
    assert times(line)[2:] == (0, NONE, {"count": 1, "total_s": 1000})


def test_c8_67_a_short_gap_is_active_whatever_it_ends_in() -> None:
    line = lv.summarize([lv.user(0), lv.assistant(100_000, mid="msg_1"), lv.user(200_000, tool_result=True), lv.user(300_000, meta=True), lv.user(400_000)])
    assert times(line)[2:] == (400, NONE, NONE)


def test_c8_67_waits_and_other_gaps_are_counted_apart() -> None:
    line = lv.summarize([
        lv.user(0), lv.assistant(4_000, mid="msg_1", tools=1), lv.user(1_004_000, tool_result=True),  # a long tool run: 1000 s
        lv.assistant(1_010_000, mid="msg_2"), lv.user(1_710_000),  # waiting on a person: 700 s
        lv.assistant(2_711_000, mid="msg_3"),  # a model's reply: 1001 s
        lv.user(2_712_000), lv.user(3_212_500, blocks=True),  # waiting on a person: 500.5 s
    ])
    assert line["active_s"] == 4 + 6 + 1
    assert line["waits"] == {"count": 2, "total_s": 1200}
    assert line["other_gaps"] == {"count": 2, "total_s": 2001}
    assert tuple(sorted(line["waits"])) == ("count", "total_s") == tuple(sorted(line["other_gaps"]))


# --- whole seconds ----------------------------------------------------------------------------------------


def test_c8_67_each_total_is_summed_exactly_and_then_cut_to_whole_seconds() -> None:
    # Two gaps of 0.9 s: 1.8 s in all, cut to 1. Cut first they would give 0; rounded, 2.
    line = lv.summarize([lv.user(0), lv.assistant(900, mid="msg_1"), lv.assistant(1_800, mid="msg_2")])
    assert line["active_s"] == 1 and type(line["active_s"]) is int
    # Two waits of 300.6 s: 601.2 s, cut to 601. Cut first they would give 600.
    waits = lv.summarize([lv.user(0), lv.user(300_600), lv.user(601_200)])
    assert waits["waits"] == {"count": 2, "total_s": 601}
    # Three other gaps of 300.4 s: 901.2 s, cut to 901. Rounded each, 900.
    others = lv.summarize([lv.user(0), lv.assistant(300_400, mid="a"), lv.assistant(600_800, mid="b"), lv.assistant(901_200, mid="c")])
    assert others["other_gaps"] == {"count": 3, "total_s": 901}
    for total in (waits["waits"]["total_s"], others["other_gaps"]["total_s"], others["other_gaps"]["count"]):
        assert type(total) is int


def test_c8_67_just_under_a_second_is_zero_seconds() -> None:
    line = lv.summarize([lv.user(0), lv.assistant(999, mid="msg_1")])
    assert line["active_s"] == 0 and (line["first"], line["last"]) == (lv.at(0), lv.at(999))


# --- subagent files -----------------------------------------------------------------------------------------


def test_c8_67_subagent_files_add_nothing_to_any_time() -> None:
    main = [lv.user(10_000), lv.assistant(20_000, mid="msg_1"), lv.user(500_000)]
    sub = [
        lv.user(0), lv.assistant(15_000, model=lv.HAIKU, mid="msg_s", effort="max"), lv.user(900_000), lv.assistant(2_000_000, model=lv.HAIKU, mid="msg_t"),
        lv.pr_link("other/repo", 8), lv.cost_state(9.0, {lv.HAIKU: 40}),
    ]
    alone = lv.summarize(main)
    line = lv.summarize(main, subagents=[sub, sub])
    assert times(line) == times(alone) == (lv.at(10_000), lv.at(500_000), 10, {"count": 1, "total_s": 480}, NONE)
    assert line["effort"] == alone["effort"] == ["high"]
    assert line["pulls"] == [] and (line["cost_usd"], line["cost_covers"]) == (None, None)
    assert line["subagents"] == 2
