"""A message is counted once by its id, with the largest of each token count; what is not a
model id is skipped; a count that is not a whole number is 0 (C8.53)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import repairs_local as lv


def test_c8_53_a_message_over_three_records_is_one_message_with_the_largest_of_each_count() -> None:
    line = lv.summarize([
        lv.assistant(0, mid="msg_1", usage=(0, 0, 9, 1)),
        lv.assistant(1_000, mid="msg_1", usage=(40, 40, 3, 5)),
        lv.assistant(2_000, mid="msg_1", usage=(120, 7, 2, 4)),
    ])
    assert line["models"] == {lv.OPUS: lv.tokens(1, 120, 40, 9, 5)}
    assert line["subagent_models"] == {} and line["main_model"] == lv.OPUS


def test_c8_53_zero_forty_and_one_hundred_and_twenty_give_one_hundred_and_twenty() -> None:
    for order in ((0, 40, 120), (120, 40, 0), (40, 120, 0)):
        line = lv.summarize([lv.assistant(n * 1_000, mid="msg_1", usage=(value, value, value, value)) for n, value in enumerate(order)])
        assert line["models"] == {lv.OPUS: lv.tokens(1, 120, 120, 120, 120)}, order


def test_c8_53_the_same_counts_on_every_record_are_counted_once() -> None:
    line = lv.summarize([lv.assistant(n * 1_000, mid="msg_1", usage=(11, 22, 33, 44)) for n in range(4)])
    assert line["models"] == {lv.OPUS: lv.tokens(1, 11, 22, 33, 44)}


def test_c8_53_each_record_s_tool_use_block_is_counted() -> None:
    line = lv.summarize([
        lv.assistant(0, mid="msg_1", tools=0),
        lv.assistant(1_000, mid="msg_1", tools=1),
        lv.assistant(2_000, mid="msg_1", tools=1),
        lv.assistant(3_000, mid="msg_1", tools=2),
        lv.assistant(4_000, mid="msg_2", tools=1),
    ])
    assert line["tool_calls"] == 5
    assert line["models"][lv.OPUS]["messages"] == 2


def test_c8_53_two_ids_are_two_messages_and_their_counts_are_added() -> None:
    line = lv.summarize([
        lv.assistant(0, mid="msg_1", usage=(1, 2, 3, 4)), lv.assistant(1_000, mid="msg_2", usage=(10, 20, 30, 40)),
        lv.assistant(2_000, mid="msg_1", usage=(1, 5, 3, 4)), lv.assistant(3_000, model=lv.SONNET, mid="msg_3", usage=(100, 200, 300, 400)),
    ])
    assert line["models"] == {lv.OPUS: lv.tokens(2, 11, 25, 33, 44), lv.SONNET: lv.tokens(1, 100, 200, 300, 400)}


def test_c8_53_a_record_with_no_message_id_is_a_message_of_its_own() -> None:
    line = lv.summarize([lv.assistant(n * 1_000, mid=None, usage=(1, 2, 3, 4), tools=1) for n in range(3)])
    assert line["models"] == {lv.OPUS: lv.tokens(3, 3, 6, 9, 12)}
    assert line["tool_calls"] == 3
    mixed = lv.summarize([
        lv.assistant(0, mid="msg_1", usage=(1, 2, 3, 4)), lv.assistant(1_000, mid=None, usage=(1, 2, 3, 4)),
        lv.assistant(2_000, mid="msg_1", usage=(1, 2, 3, 4)), lv.assistant(3_000, mid=None, usage=(1, 2, 3, 4)),
    ])
    assert mixed["models"] == {lv.OPUS: lv.tokens(3, 3, 6, 9, 12)}


@pytest.mark.parametrize("model", [None, "", "Opus", "Claude-Opus-5-5", "opus 5.5", "<synthetic>", "-opus", 5, True, ["claude-opus-5-5"], {"id": "claude-opus-5-5"}])
def test_c8_53_a_model_that_is_not_a_model_id_is_skipped_and_counted(model: Any) -> None:
    records = [
        lv.assistant(0, mid="msg_1", usage=(1, 2, 3, 4), tools=1),
        lv.assistant(1_000, model=model, mid="msg_2", usage=(500, 500, 500, 500), tools=2),
        lv.assistant(2_000, model=model, mid="msg_3", usage=(500, 500, 500, 500), tools=2),
    ]
    line = lv.summarize(records)
    assert line["models"] == {lv.OPUS: lv.tokens(1, 1, 2, 3, 4)}
    assert line["skipped_records"] == 2
    assert line["tool_calls"] == 1, "a tool call on a record that is not counted is not counted"
    assert line["main_model"] == lv.OPUS


def test_c8_53_an_assistant_record_with_no_message_is_skipped_and_counted() -> None:
    line = lv.summarize([{"type": "assistant", "timestamp": lv.at(0)}, lv.assistant(1_000, mid="msg_1", usage=(1, 2, 3, 4))])
    assert line["models"] == {lv.OPUS: lv.tokens(1, 1, 2, 3, 4)} and line["skipped_records"] == 1


@pytest.mark.parametrize("model", ["claude-opus-5-5", "o", "0", "gpt-5.2_mini", "a.b-c_d", "claude-fable-5-2"])
def test_c8_53_a_model_id_is_lower_case_letters_digits_dots_dashes_and_underscores(model: str) -> None:
    line = lv.summarize([lv.assistant(0, model=model, mid="msg_1", usage=(1, 2, 3, 4))])
    assert line["models"] == {model: lv.tokens(1, 1, 2, 3, 4)} and line["skipped_records"] == 0


NOT_COUNTS = [True, False, 2.5, float("nan"), float("inf"), float("-inf"), -3, "12", None, [12], {"n": 12}]


@pytest.mark.parametrize("value", NOT_COUNTS, ids=repr)
@pytest.mark.parametrize("place", range(4))
def test_c8_53_a_count_that_is_not_a_whole_number_of_zero_or_more_is_zero(value: Any, place: int) -> None:
    usage = [10, 20, 30, 40]
    usage[place] = value
    want = [10, 20, 30, 40]
    want[place] = 0
    line = lv.summarize([lv.assistant(0, mid="msg_1", usage=tuple(usage))])
    assert line["models"] == {lv.OPUS: lv.tokens(1, *want)}
    assert all(type(count) is int for count in line["models"][lv.OPUS].values())


@pytest.mark.parametrize("value", [True, 2.5, float("nan"), float("inf"), -3, "12"], ids=repr)
def test_c8_53_a_bad_count_on_one_record_does_not_hide_the_count_on_another(value: Any) -> None:
    line = lv.summarize([
        lv.assistant(0, mid="msg_1", usage=(value, 5, value, 5)), lv.assistant(1_000, mid="msg_1", usage=(8, value, 8, value)),
    ])
    assert line["models"] == {lv.OPUS: lv.tokens(1, 8, 5, 8, 5)}


def test_c8_53_a_missing_count_or_no_usage_at_all_is_zero() -> None:
    line = lv.summarize([
        lv.assistant(0, mid="msg_1", usage={"output_tokens": 9}),
        lv.assistant(1_000, mid="msg_2", usage=None),
        lv.assistant(2_000, mid="msg_3", usage={}),
    ])
    assert line["models"] == {lv.OPUS: lv.tokens(3, 0, 9, 0, 0)}


LINE = '{"type": "assistant", "timestamp": "%s", "message": {"id": "msg_%d", "model": "claude-opus-5-5", "usage": {"input_tokens": %s, "output_tokens": %s, "cache_read_input_tokens": %s, "cache_creation_input_tokens": %s}, "content": []}}'


def test_c8_53_nan_and_infinity_in_a_log_line_are_zero_and_no_line_of_the_file_holds_a_nan(tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    lv.write_log(logs, lv.sid(1), [
        LINE % (lv.at(0), 1, "NaN", "Infinity", "-Infinity", "4"),
        LINE % (lv.at(1_000), 2, "10", "20", "NaN", "NaN"),
        LINE % (lv.at(2_000), 3, "1e400", "2.5", "true", "-1"),
    ])
    out = tmp_path / "sessions.jsonl"
    lv.done_ok(lv.run("sessions", "collect", "--from", logs, "--out", out))
    data = out.read_bytes()
    assert b"NaN" not in data and b"Infinity" not in data
    (line,) = lv.jsonl(out)  # read with a parser that refuses NaN and an infinity
    assert line["models"] == {lv.OPUS: lv.tokens(3, 10, 20, 0, 4)}
    assert line["bad_lines"] == 0, "Python's json reads these lines; they are records"


def test_c8_53_subagent_files_count_messages_by_the_same_rules() -> None:
    sub = [
        lv.assistant(0, model=lv.HAIKU, mid="msg_s", usage=(0, 0, 0, 0)), lv.assistant(1_000, model=lv.HAIKU, mid="msg_s", usage=(4, 40, 0, float("nan")), tools=1),
        lv.assistant(2_000, model="Not A Model", mid="msg_t", usage=(900, 900, 900, 900), tools=5),
    ]
    line = lv.summarize([lv.assistant(0, mid="msg_1", usage=(1, 2, 3, 4))], subagents=[sub])
    assert line["subagent_models"] == {lv.HAIKU: lv.tokens(1, 4, 40, 0, 0)}
    assert line["models"] == {lv.OPUS: lv.tokens(1, 1, 2, 3, 4), lv.HAIKU: lv.tokens(1, 4, 40, 0, 0)}
    assert line["tool_calls"] == 1
