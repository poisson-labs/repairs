"""The session collector reads only the keys of `READ_KEYS`: `summarize` completes on records
that raise at any other key, and a marker in every other value of a made log reaches no output
(C8.52)."""

from __future__ import annotations

import copy
import inspect
import json
from pathlib import Path
from typing import Any

import pytest

import repairs_local as lv


def whole_log() -> list[dict[str, Any]]:
    """A session with every kind of record: a person's words as a string and as blocks, a tool's
    result, a message over three records, a link, a cost record and every type passed over."""
    return [
        lv.user(0, uuid=lv.uid(1)),
        lv.assistant(2_000, mid="msg_1", usage=(5, 0, 0, 0), uuid=lv.uid(2)),
        lv.assistant(3_000, mid="msg_1", usage=(5, 40, 7, 9), tools=1, uuid=lv.uid(3)),
        lv.assistant(4_000, mid="msg_1", usage=(5, 120, 7, 9), tools=2, uuid=lv.uid(4)),
        lv.user(5_000, tool_result=True, uuid=lv.uid(5)),
        *lv.passed_over(6_000),
        lv.user(400_000, blocks=True, uuid=lv.uid(6)),
        lv.user(401_000, meta=True, uuid=lv.uid(7)),
        lv.assistant(402_000, model=lv.SONNET, mid="msg_2", usage=(1, 2, 3, 4), effort="low", uuid=lv.uid(8)),
        lv.pr_link("acme/shop", 12),
        lv.cost_state(1.25, {lv.OPUS: 130, lv.SONNET: 2, lv.HAIKU: 50}),
    ]


def sub_log() -> list[dict[str, Any]]:
    return [lv.user(1_000), lv.assistant(2_000, model=lv.HAIKU, mid="msg_s", usage=(3, 30, 0, 0), tools=1), *lv.passed_over(3_000)]


# --- the mapping and the call -----------------------------------------------------------------------


def test_c8_52_read_keys_is_the_mapping_stated() -> None:
    held = lv.sessions_module().READ_KEYS
    assert {key: tuple(paths) for key, paths in held.items()} == lv.READ_KEYS
    assert all(isinstance(path, str) for paths in held.values() for path in paths)


def test_c8_52_summarize_takes_the_session_and_the_subagents_by_name() -> None:
    signature = inspect.signature(lv.sessions_module().summarize)
    kinds = {name: parameter.kind for name, parameter in signature.parameters.items()}
    assert list(kinds) == ["records", "session", "subagents"]
    assert kinds["session"] is inspect.Parameter.KEYWORD_ONLY and kinds["subagents"] is inspect.Parameter.KEYWORD_ONLY


# --- the guard itself ---------------------------------------------------------------------------------


def test_c8_52_the_guard_hands_over_what_read_keys_names() -> None:
    record = lv.guard(lv.assistant(2_000, mid="msg_1", usage=(5, 6, 7, 8), tools=1, uuid=lv.uid(2)))
    assert record["type"] == "assistant" and record["timestamp"] == lv.at(2_000) and record["uuid"] == lv.uid(2)
    assert record["message"]["id"] == "msg_1" and record["message"]["model"] == lv.OPUS
    assert record["message"]["usage"]["cache_creation_input_tokens"] == 8
    content = record["message"]["content"]
    assert isinstance(content, list)
    assert [block["type"] for block in content] == ["thinking", "text", "tool_use"]
    # A key READ_KEYS names that this record does not hold is simply absent.
    assert lv.guard(lv.user(0)).get("isMeta", "absent") == "absent" and record.get("effort") == "high"
    with pytest.raises(KeyError):
        lv.guard(lv.user(0))["isMeta"]
    cost = lv.guard(lv.cost_state(2.5, {lv.OPUS: 9}))
    assert cost["totalCostUSD"] == 2.5 and cost["hasUnknownModelCost"] is False
    assert list(cost["modelUsage"]) == [lv.OPUS] and lv.OPUS in cost["modelUsage"] and len(cost["modelUsage"]) == 1
    assert cost["modelUsage"][lv.OPUS]["outputTokens"] == 9
    link = lv.guard(lv.pr_link("acme/shop", 3))
    assert (link["prRepository"], link["prNumber"]) == ("acme/shop", 3)


@pytest.mark.parametrize("ask", [
    lambda r: r["cwd"], lambda r: r["gitBranch"], lambda r: r.get("sessionId"), lambda r: r["message"]["role"],
    lambda r: r["message"]["stop_reason"], lambda r: r["message"]["content"][1]["text"], lambda r: r["message"]["content"][0].get("thinking"),
    lambda r: r["message"]["content"][2]["input"], lambda r: r["message"]["content"][2]["name"], lambda r: r["message"]["usage"]["service_tier"],
    lambda r: r["isMeta"], lambda r: r["no_such_key"], lambda r: r.get("no_such_key"),
    lambda r: "timestamp" in r, lambda r: list(r), lambda r: len(r), lambda r: r.keys() and list(r.keys()), lambda r: list(r.items()),
    lambda r: list(r.values()), lambda r: bool(r), lambda r: dict(r), lambda r: "id" in r["message"], lambda r: list(r["message"]["usage"]),
    lambda r: len(r["message"]["content"][0]), lambda r: r == {}, lambda r: copy.copy(r), lambda r: copy.deepcopy(r),
    lambda r: sorted(r["message"]),
])
def test_c8_52_the_guard_raises_at_any_other_key_and_when_keys_are_walked_counted_or_tested(ask: Any) -> None:
    record = lv.guard(lv.assistant(2_000, mid="msg_1", tools=1, uuid=lv.uid(2)))
    with pytest.raises(lv.GuardError):
        ask(record)


@pytest.mark.parametrize("made, ask", [
    (lv.pr_link("acme/shop", 3), lambda r: r["prUrl"]),
    (lv.pr_link("acme/shop", 3), lambda r: r["timestamp"]),
    (lv.cost_state(1.0, {lv.OPUS: 1}), lambda r: r["modelUsage"][lv.OPUS]["inputTokens"]),
    (lv.cost_state(1.0, {lv.OPUS: 1}), lambda r: r["modelUsage"][lv.OPUS]["costUSD"]),
    (lv.cost_state(1.0, {lv.OPUS: 1}), lambda r: list(r["modelUsage"][lv.OPUS])),
    (lv.cost_state(1.0, {lv.OPUS: 1}), lambda r: r["accountUuid"]),
    (lv.user(0), lambda r: r["toolUseResult"]),
    (lv.user(0), lambda r: r["effort"]),
    (lv.user(0, tool_result=True), lambda r: r["message"]["content"][0]["content"]),
    (lv.other("api-request-blob", message={"id": "m"}, timestamp=lv.at(0)), lambda r: r["message"]),
    (lv.other("api-request-blob", message={"id": "m"}, timestamp=lv.at(0)), lambda r: r["timestamp"]),
    (lv.other("file-history-snapshot", snapshot={}), lambda r: r.get("snapshot")),
    (lv.other("ai-title", aiTitle="t"), lambda r: r["aiTitle"]),
])
def test_c8_52_the_guard_follows_the_record_s_own_type(made: dict[str, Any], ask: Any) -> None:
    with pytest.raises(lv.GuardError):
        ask(lv.guard(made))


def test_c8_52_the_guard_hands_back_text_outside_read_keys_unusable() -> None:
    words = lv.guard(lv.user(0))["message"]["content"]
    assert not isinstance(words, (str, list))  # the one question that may be asked of it
    for use in (
        lambda: str(words), lambda: repr(words), lambda: len(words), lambda: list(words), lambda: bool(words), lambda: words == "x",
        lambda: words[0], lambda: "x" in words, lambda: words + "x", lambda: f"{words}", lambda: hash(words), lambda: words.lower(),
        lambda: words < "x", lambda: f"{words}", lambda: copy.copy(words),
    ):
        with pytest.raises(lv.GuardError):
            use()
    # Text where an object is expected is unusable too.
    odd = lv.guard({"type": "assistant", "message": lv.MARKS["message text"]})["message"]
    assert not isinstance(odd, str)
    with pytest.raises(lv.GuardError):
        str(odd)


# --- summarize, through the guard -----------------------------------------------------------------------


def test_c8_52_summarize_completes_on_guarded_records() -> None:
    line = lv.summarize(whole_log(), session=lv.sid(7), subagents=[sub_log()])
    assert tuple(sorted(line)) == lv.SESSION_KEYS
    assert line["schema"] == lv.SESSIONS_SCHEMA and line["session"] == lv.sid(7)
    assert line["models"] == {lv.OPUS: lv.tokens(1, 5, 120, 7, 9), lv.SONNET: lv.tokens(1, 1, 2, 3, 4), lv.HAIKU: lv.tokens(1, 3, 30, 0, 0)}
    assert line["subagent_models"] == {lv.HAIKU: lv.tokens(1, 3, 30, 0, 0)}
    assert line["main_model"] == lv.OPUS
    assert line["tool_calls"] == 4 and line["subagents"] == 1
    assert (line["first"], line["last"]) == (lv.at(0), lv.at(402_000))
    assert line["active_s"] == 7 and line["waits"] == {"count": 1, "total_s": 395} and line["other_gaps"] == {"count": 0, "total_s": 0}
    assert line["effort"] == ["high", "low"]
    assert line["pulls"] == [{"repo": "acme/shop", "number": 12}]
    assert (line["cost_usd"], line["cost_covers"]) == (1.25, "all")
    assert lv.marked(json.dumps(line)) == []


def test_c8_52_the_guard_changes_nothing_of_the_answer() -> None:
    guarded = lv.summarize(whole_log(), session=lv.sid(7), subagents=[sub_log()])
    plain = lv.summarize(whole_log(), session=lv.sid(7), subagents=[sub_log()], plain=True)
    assert guarded == plain


def test_c8_52_summarize_takes_any_iterable_of_records() -> None:
    made = lv.guarded(whole_log())
    line = lv.sessions_module().summarize(iter(made), session=lv.sid(7), subagents=(iter(lv.guarded(sub_log())),))
    assert line == lv.summarize(whole_log(), session=lv.sid(7), subagents=[sub_log()])


@pytest.mark.parametrize("record", [
    {"type": "assistant", "message": lv.MARKS["message text"], "timestamp": lv.at(0)},
    {"type": "assistant", "timestamp": lv.at(0)},
    {"type": "assistant", "message": {"model": lv.OPUS, "id": "m", "usage": lv.MARKS["message text"], "content": lv.MARKS["message text"]}},
    {"type": "assistant", "message": {"model": lv.OPUS, "id": "m", "content": [lv.MARKS["message text"], 5, None, {"type": "tool_use"}]}},
    {"type": "user", "message": lv.MARKS["person's words"], "timestamp": lv.at(0)},
    {"type": "user", "timestamp": lv.at(0)},
    {"type": "user", "message": {"content": [lv.MARKS["person's words"], {"text": "no type"}]}, "timestamp": lv.at(0)},
    {"type": "cost-state", "totalCostUSD": 1.0, "modelUsage": lv.MARKS["account id"]},
    {"type": "cost-state"},
    {"type": "pr-link"},
    {"type": lv.MARKS["title"]},
], ids=lambda record: None)
def test_c8_52_summarize_completes_on_records_of_odd_shapes(record: dict[str, Any]) -> None:
    line = lv.summarize([lv.user(0), record, lv.assistant(1_000, mid="msg_1")])
    assert tuple(sorted(line)) == lv.SESSION_KEYS
    assert lv.marked(json.dumps(line)) == []
    assert line == lv.summarize([lv.user(0), record, lv.assistant(1_000, mid="msg_1")], plain=True)


# --- the command, on a made log -----------------------------------------------------------------------


def test_c8_52_no_output_of_the_command_holds_a_value_no_read_keys_path_reaches(tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    lv.write_log(logs, lv.sid(7), whole_log(), subagents={"agent-a1": sub_log()})
    for name in ("message text", "thinking text", "tool input", "tool result", "attachment", "last prompt", "title", "file snapshot",
                 "working folder", "git branch", "account id", "pull request address", "queued message", "person's words"):
        assert lv.MARKS[name].encode() in (logs / "-made-project" / f"{lv.sid(7)}.jsonl").read_bytes(), name
    out = tmp_path / "sessions.jsonl"
    done = lv.clean(lv.done_ok(lv.run("sessions", "collect", "--from", logs, "--out", out)), out)
    assert done.out != ""
    (line,) = lv.jsonl(out)
    assert tuple(sorted(line)) == lv.SESSION_KEYS
    want = lv.summarize(whole_log(), session=lv.sid(7), subagents=[sub_log()])
    assert {key: line[key] for key in line if key not in ("skipped_records", "bad_lines")} == {key: want[key] for key in want if key not in ("skipped_records", "bad_lines")}
    assert line["bad_lines"] == 0
