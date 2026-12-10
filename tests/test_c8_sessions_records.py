"""A record of a type `READ_KEYS` does not list adds one to `skipped_records` and nothing else,
and a line that is not a JSON object adds one to `bad_lines` (C8.66)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import repairs_local as lv


def base() -> list[dict[str, Any]]:
    return [
        lv.user(0), lv.assistant(10_000, mid="msg_1", usage=(1, 2, 3, 4), tools=1), lv.user(20_000, tool_result=True),
        lv.assistant(30_000, mid="msg_2", usage=(10, 20, 30, 40)), lv.pr_link("acme/shop", 4), lv.cost_state(0.5, {lv.OPUS: 22}),
    ]


def without(line: dict[str, Any], *keys: str) -> dict[str, Any]:
    return {key: value for key, value in line.items() if key not in keys}


def test_c8_66_every_type_passed_over_adds_one_to_skipped_records_and_nothing_else() -> None:
    plain = lv.summarize(base())
    assert plain["skipped_records"] == 0
    extra = lv.passed_over(15_000)
    made = base()
    made[2:2] = extra
    line = lv.summarize(made)
    assert line["skipped_records"] == len(extra) == 14
    assert without(line, "skipped_records") == without(plain, "skipped_records")


@pytest.mark.parametrize("kind", [
    "system", "attachment", "last-prompt", "ai-title", "file-history-snapshot", "file-history-delta", "queue-operation", "api-request",
    "api-request-blob", "mode", "session-owner", "tools-used", "atis-latch", "summary", "progress", "result", "assistant2", "Assistant",
    "USER", "pr_link", "cost_state", "",
])
def test_c8_66_a_record_of_any_other_type_can_add_no_token_cost_pull_request_or_time(kind: str) -> None:
    look_alike = {
        **lv.assistant(15_000, mid="msg_9", usage=(7000, 7000, 7000, 7000), tools=4, effort="max", uuid=lv.uid(9)),
        **lv.pr_link("other/repo", 99), **lv.cost_state(99.0, {lv.OPUS: 1}, unknown=True), "timestamp": lv.at(900_000), "type": kind,
    }
    plain = lv.summarize(base())
    for place in (0, 3, len(base())):
        made = base()
        made.insert(place, look_alike)
        line = lv.summarize(made)
        assert line["skipped_records"] == 1
        assert without(line, "skipped_records") == without(plain, "skipped_records"), place


def test_c8_66_an_api_request_blob_holding_a_message_with_usage_adds_no_token() -> None:
    message = lv.assistant(0, mid="msg_1", usage=(1, 2, 3, 4), tools=1)["message"]
    line = lv.summarize([
        lv.assistant(0, mid="msg_1", usage=(1, 2, 3, 4), tools=1),
        lv.other("api-request-blob", message=message, timestamp=lv.at(1_000)),
        lv.other("api-request-blob", message={**message, "id": "msg_other", "usage": {"input_tokens": 50, "output_tokens": 50}}),
    ])
    assert line["models"] == {lv.OPUS: lv.tokens(1, 1, 2, 3, 4)}
    assert line["tool_calls"] == 1 and line["skipped_records"] == 2


def test_c8_66_a_file_history_snapshot_with_a_time_between_two_turn_records_changes_no_gap() -> None:
    # 400 seconds from the tool's result to the reply: one long gap. A snapshot in the middle, were it read, would make two short ones.
    with_snapshot = lv.summarize([
        lv.user(0), lv.assistant(1_000, mid="msg_1", tools=1), lv.user(2_000, tool_result=True),
        lv.other("file-history-snapshot", timestamp=lv.at(202_000), snapshot={"timestamp": lv.at(202_000)}),
        lv.assistant(402_000, mid="msg_2"),
    ])
    assert with_snapshot["active_s"] == 2
    assert with_snapshot["other_gaps"] == {"count": 1, "total_s": 400}
    assert with_snapshot["waits"] == {"count": 0, "total_s": 0}
    assert (with_snapshot["first"], with_snapshot["last"]) == (lv.at(0), lv.at(402_000))


def test_c8_66_a_snapshot_before_the_first_or_after_the_last_turn_record_moves_neither() -> None:
    line = lv.summarize([
        lv.other("file-history-snapshot", timestamp=lv.at(-50_000)), lv.user(0), lv.assistant(1_000, mid="msg_1"),
        lv.other("system", timestamp=lv.at(90_000)),
    ])
    assert (line["first"], line["last"], line["active_s"]) == (lv.at(0), lv.at(1_000), 1)


def test_c8_66_a_cost_state_or_pr_link_look_alike_under_another_type_adds_nothing() -> None:
    line = lv.summarize([
        lv.user(0), lv.assistant(1_000, mid="msg_1", usage=(1, 2, 3, 4)), lv.pr_link("acme/shop", 4), lv.cost_state(0.5, {lv.OPUS: 2}),
        {**lv.cost_state(77.0, {lv.OPUS: 2}, unknown=True), "type": "cost-state-v2"},
        {**lv.cost_state(88.0, {}), "type": "system"},
        {**lv.pr_link("other/repo", 55), "type": "pr-link-preview"},
        {**lv.pr_link("other/repo", 56), "type": "attachment"},
    ])
    assert (line["cost_usd"], line["cost_covers"]) == (0.5, "all")
    assert line["pulls"] == [{"repo": "acme/shop", "number": 4}]
    assert line["skipped_records"] == 4


def test_c8_66_a_subagent_file_s_api_request_blob_adds_no_token_either() -> None:
    message = lv.assistant(0, model=lv.HAIKU, mid="msg_s", usage=(1, 2, 3, 4), tools=2)["message"]
    line = lv.summarize([lv.user(0)], subagents=[[lv.assistant(0, model=lv.HAIKU, mid="msg_s", usage=(1, 2, 3, 4)), lv.other("api-request-blob", message=message)]])
    assert line["subagent_models"] == {lv.HAIKU: lv.tokens(1, 1, 2, 3, 4)} and line["tool_calls"] == 0


# --- lines that are not a JSON object: the command counts them -----------------------------------------

BAD_LINES = [
    '{"type": "assistant", "message": {"model": "claude-opus-5-5", "usage": {"output_tokens": 9000',  # cut short
    "not json at all " + lv.MARKS["bad line"],
    '["type", "assistant"]',
    '"assistant"',
    "12",
    "null",
    "true",
    '{"type": "user"} trailing',
]


def test_c8_66_a_line_that_is_not_a_json_object_adds_one_to_bad_lines(tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    good = base()
    plain_out, out = tmp_path / "plain.jsonl", tmp_path / "sessions.jsonl"
    lv.write_log(logs, lv.sid(1), good)
    lv.done_ok(lv.run("sessions", "collect", "--from", logs, "--out", plain_out))
    (plain,) = lv.jsonl(plain_out)
    assert plain["bad_lines"] == 0 and plain["skipped_records"] == 0

    mixed: list[Any] = list(good)
    for place, bad in enumerate(BAD_LINES):
        mixed.insert(2 * place, bad)
    lv.write_log(logs, lv.sid(1), mixed)
    done = lv.clean(lv.done_ok(lv.run("sessions", "collect", "--from", logs, "--out", out)), out)
    (line,) = lv.jsonl(out)
    assert line["bad_lines"] == len(BAD_LINES) == 8
    assert line["skipped_records"] == 0
    assert without(line, "bad_lines") == without(plain, "bad_lines")
    assert lv.MARKS["bad line"] not in done.out + done.err


@pytest.mark.parametrize("bad", BAD_LINES)
def test_c8_66_each_kind_of_bad_line_is_one(tmp_path: Path, bad: str) -> None:
    logs = tmp_path / "logs"
    lv.write_log(logs, lv.sid(1), [lv.user(0), bad, lv.assistant(1_000, mid="msg_1", usage=(1, 2, 3, 4))])
    out = tmp_path / "sessions.jsonl"
    lv.clean(lv.done_ok(lv.run("sessions", "collect", "--from", logs, "--out", out)), out)
    (line,) = lv.jsonl(out)
    assert line["bad_lines"] == 1 and line["skipped_records"] == 0
    assert line["models"] == {lv.OPUS: lv.tokens(1, 1, 2, 3, 4)} and line["active_s"] == 1


def test_c8_66_summarize_itself_reports_no_bad_line() -> None:
    assert lv.summarize(base())["bad_lines"] == 0
