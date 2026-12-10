"""Which files the session collector opens, what a subagent file adds, copied history, the main
model, and the same bytes whatever order a folder lists its entries in (C8.68)."""

from __future__ import annotations

import glob
import os
from pathlib import Path
from typing import Any, Iterator

import pytest

import repairs_local as lv

BIG = (9000, 9000, 9000, 9000)


def collect(tmp_path: Path, logs: Path, name: str = "sessions.jsonl") -> list[dict[str, Any]]:
    out = tmp_path / name
    lv.clean(lv.done_ok(lv.run("sessions", "collect", "--from", logs, "--out", out)), out)
    rows = lv.jsonl(out)
    assert all(tuple(sorted(row)) == lv.SESSION_KEYS and row["schema"] == lv.SESSIONS_SCHEMA for row in rows)
    return rows


def simple(n: int, *, model: str = lv.OPUS) -> list[dict[str, Any]]:
    return [lv.user(n * 1_000_000, uuid=lv.uid(10 * n)), lv.assistant(n * 1_000_000 + 1_000, model=model, mid=f"msg_{n}", usage=(n, n, n, n), uuid=lv.uid(10 * n + 1))]


# --- which files ------------------------------------------------------------------------------------------


def test_c8_68_one_line_per_session_file_sorted_by_session(tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    lv.write_log(logs, lv.sid(30), simple(1), project="-b-project")
    lv.write_log(logs, lv.sid(10), simple(2), project="-b-project")
    lv.write_log(logs, lv.sid(20), simple(3), project="-a-project")
    rows = collect(tmp_path, logs)
    assert [row["session"] for row in rows] == [lv.sid(10), lv.sid(20), lv.sid(30)]
    assert [row["models"][lv.OPUS]["output"] for row in rows] == [2, 3, 1]


def test_c8_68_only_the_session_files_and_their_subagent_files_are_opened(tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    project = logs / "-made-project"
    session, orphan = lv.sid(1), lv.sid(2)
    lv.write_log(logs, session, simple(1), subagents={"agent-a1": [lv.assistant(0, model=lv.HAIKU, mid="msg_s", usage=(1, 2, 3, 4))]})
    stray = lv.log_text([lv.assistant(0, mid="msg_stray", usage=BIG, tools=5), lv.pr_link("stray/repo", 1)])
    not_opened = [
        logs / f"{lv.sid(3)}.jsonl",  # a session-shaped file directly under --from, in no project folder
        project / "notes.jsonl",  # not a session id
        project / f"{lv.sid(0xABCDEF).upper()}.jsonl",  # a UUID, but not in lower case
        project / f"{lv.sid(5)[:-1]}.jsonl",  # one character short
        project / f"{lv.sid(6)}.jsonl.bak",
        project / f"{lv.sid(7)}.json",
        project / f"{session}.meta.json",
        project / session / "subagents" / "agent-a1.meta.json",
        project / session / "subagents" / "deeper" / "agent-b.jsonl",  # a deeper .jsonl
        project / session / "tool-results" / "toolu_1.jsonl",
        project / session / "agent-c.jsonl",  # beside `subagents`, not in it
        project / "archive" / f"{lv.sid(8)}.jsonl",  # a session-shaped file one folder too deep
        project / orphan / "subagents" / "agent-d.jsonl",  # a subagent file with no session file beside its folder
    ]
    for path in not_opened:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(stray)
    out = tmp_path / "sessions.jsonl"
    with lv.opened() as seen:
        lv.clean(lv.done_ok(lv.run("sessions", "collect", "--from", logs, "--out", out)), out)
    under = sorted({os.path.relpath(os.path.realpath(path), os.path.realpath(logs)) for path in seen if os.path.realpath(path).startswith(os.path.realpath(logs) + os.sep) and os.path.isfile(path)})
    assert under == sorted([f"-made-project/{session}.jsonl", f"-made-project/{session}/subagents/agent-a1.jsonl"])
    (row,) = lv.jsonl(out)
    assert row["session"] == session and row["subagents"] == 1
    assert row["models"] == {lv.OPUS: lv.tokens(1, 1, 1, 1, 1), lv.HAIKU: lv.tokens(1, 1, 2, 3, 4)}
    assert row["pulls"] == [] and row["tool_calls"] == 0


def test_c8_68_a_subagent_file_may_have_any_name(tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    sub = lambda n: [lv.assistant(0, model=lv.HAIKU, mid=f"msg_s{n}", usage=(1, 1, 1, 1), tools=1)]  # noqa: E731
    lv.write_log(logs, lv.sid(1), simple(1), subagents={"agent-a1": sub(1), "x": sub(2), lv.sid(9): sub(3), "UPPER case name": sub(4)})
    (row,) = collect(tmp_path, logs)
    assert row["subagents"] == 4 and row["subagent_models"] == {lv.HAIKU: lv.tokens(4, 4, 4, 4, 4)} and row["tool_calls"] == 4


# --- subagent files ----------------------------------------------------------------------------------------


def test_c8_68_a_subagent_file_s_tokens_are_in_models_and_subagent_models_once_and_it_has_no_line(tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    main = [lv.user(0), lv.assistant(1_000, mid="msg_1", usage=(10, 20, 30, 40), tools=1)]
    one = [lv.user(0), lv.assistant(1_000, model=lv.HAIKU, mid="msg_s", usage=(1, 2, 3, 4), tools=2), lv.assistant(2_000, model=lv.HAIKU, mid="msg_s", usage=(1, 6, 3, 4))]
    two = [lv.assistant(1_000, mid="msg_t", usage=(100, 200, 300, 400), tools=1)]
    lv.write_log(logs, lv.sid(1), main, subagents={"agent-a": one, "agent-b": two})
    (row,) = collect(tmp_path, logs)
    assert row["subagents"] == 2
    assert row["subagent_models"] == {lv.HAIKU: lv.tokens(1, 1, 6, 3, 4), lv.OPUS: lv.tokens(1, 100, 200, 300, 400)}
    assert row["models"] == {lv.HAIKU: lv.tokens(1, 1, 6, 3, 4), lv.OPUS: lv.tokens(2, 110, 220, 330, 440)}
    assert row["tool_calls"] == 4
    assert row["main_model"] == lv.OPUS


def test_c8_68_with_no_subagent_file_the_part_is_empty(tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    lv.write_log(logs, lv.sid(1), simple(1))
    (row,) = collect(tmp_path, logs)
    assert row["subagent_models"] == {} and row["subagents"] == 0


def test_c8_68_main_model_is_read_from_the_session_file_alone(tmp_path: Path) -> None:
    # The subagents wrote far more than the session file's own model.
    line = lv.summarize(
        [lv.assistant(0, mid="msg_1", usage=(1, 5, 0, 0))],
        subagents=[[lv.assistant(0, model=lv.HAIKU, mid="msg_s", usage=(1, 5000, 0, 0))]],
    )
    assert line["main_model"] == lv.OPUS
    only_subs = lv.summarize([lv.user(0)], subagents=[[lv.assistant(0, model=lv.HAIKU, mid="msg_s", usage=(1, 5000, 0, 0))]])
    assert only_subs["main_model"] is None and only_subs["models"] == {lv.HAIKU: lv.tokens(1, 1, 5000, 0, 0)}


# --- the main model ------------------------------------------------------------------------------------------


def test_c8_68_main_model_is_the_one_with_the_most_output() -> None:
    line = lv.summarize([
        lv.assistant(0, model=lv.SONNET, mid="a", usage=(900, 10, 900, 900)), lv.assistant(1_000, model=lv.SONNET, mid="b", usage=(900, 10, 900, 900)),
        lv.assistant(2_000, model=lv.OPUS, mid="c", usage=(1, 21, 0, 0)),
    ])
    assert line["main_model"] == lv.OPUS


def test_c8_68_main_model_breaks_a_tie_by_messages() -> None:
    line = lv.summarize([
        lv.assistant(0, model="a-model", mid="a", usage=(0, 30, 0, 0)),
        lv.assistant(1_000, model="z-model", mid="b", usage=(0, 10, 0, 0)), lv.assistant(2_000, model="z-model", mid="c", usage=(0, 20, 0, 0)),
    ])
    assert line["models"]["a-model"]["output"] == line["models"]["z-model"]["output"] == 30
    assert line["main_model"] == "z-model"


def test_c8_68_main_model_then_takes_the_first_in_text_order() -> None:
    for order in (("m-model", "b-model", "z-model"), ("z-model", "m-model", "b-model")):
        line = lv.summarize([lv.assistant(n * 1_000, model=model, mid=f"msg_{n}", usage=(n, 30, 0, 0)) for n, model in enumerate(order)])
        assert line["main_model"] == "b-model"
    # Text order, as code points: a digit sorts before a letter, a capital cannot occur.
    line = lv.summarize([lv.assistant(0, model="a-10", mid="a", usage=(0, 5, 0, 0)), lv.assistant(1_000, model="a-9", mid="b", usage=(0, 5, 0, 0))])
    assert line["main_model"] == "a-10"


def test_c8_68_main_model_is_null_with_no_counted_message() -> None:
    assert lv.summarize([])["main_model"] is None
    assert lv.summarize([lv.user(0), lv.assistant(1_000, model="Not A Model", mid="a")])["main_model"] is None
    zero = lv.summarize([lv.assistant(0, mid="a", usage=(0, 0, 0, 0))])
    assert zero["main_model"] == lv.OPUS, "a counted message with no output is still a counted message"


# --- copied history --------------------------------------------------------------------------------------------


def test_c8_68_a_record_an_earlier_session_file_holds_is_counted_in_the_earlier_session_only(tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    # The earlier session has the later id, so the order is the times', not the ids'.
    earlier, later = lv.sid(900), lv.sid(100)
    first = [
        lv.user(0, uuid=lv.uid(1)), lv.assistant(1_000, mid="msg_1", usage=(10, 20, 30, 40), tools=1, uuid=lv.uid(2)),
        lv.user(2_000, tool_result=True, uuid=lv.uid(3)), lv.assistant(3_000, mid="msg_2", usage=(1, 2, 3, 4), uuid=lv.uid(4)),
    ]
    resumed = [
        *first[1:],  # copied from the older file: three records
        lv.user(5_000_000, uuid=lv.uid(5)), lv.assistant(5_001_000, model=lv.SONNET, mid="msg_3", usage=(100, 200, 300, 400), tools=2, uuid=lv.uid(6)),
    ]
    lv.write_log(logs, earlier, first)
    lv.write_log(logs, later, resumed, project="-another-project")
    rows = {row["session"]: row for row in collect(tmp_path, logs)}
    assert rows[earlier]["models"] == {lv.OPUS: lv.tokens(2, 11, 22, 33, 44)}
    assert (rows[earlier]["first"], rows[earlier]["last"], rows[earlier]["tool_calls"], rows[earlier]["skipped_records"]) == (lv.at(0), lv.at(3_000), 1, 0)
    assert rows[later]["models"] == {lv.SONNET: lv.tokens(1, 100, 200, 300, 400)}
    assert rows[later]["skipped_records"] == 3
    assert (rows[later]["first"], rows[later]["last"], rows[later]["active_s"]) == (lv.at(5_000_000), lv.at(5_001_000), 1)
    assert rows[later]["tool_calls"] == 2 and rows[later]["main_model"] == lv.SONNET
    assert rows[later]["waits"] == {"count": 0, "total_s": 0} and rows[later]["other_gaps"] == {"count": 0, "total_s": 0}


def test_c8_68_two_files_that_start_at_one_time_are_ordered_by_session_id(tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    shared = [lv.user(0, uuid=lv.uid(1)), lv.assistant(1_000, mid="msg_1", usage=(10, 20, 30, 40), uuid=lv.uid(2))]
    lv.write_log(logs, lv.sid(200), [*shared, lv.assistant(2_000, mid="msg_2", usage=(1, 1, 1, 1), uuid=lv.uid(3))])
    lv.write_log(logs, lv.sid(100), [*shared, lv.assistant(9_000, model=lv.SONNET, mid="msg_3", usage=(2, 2, 2, 2), uuid=lv.uid(4))])
    rows = {row["session"]: row for row in collect(tmp_path, logs)}
    assert rows[lv.sid(100)]["models"] == {lv.OPUS: lv.tokens(1, 10, 20, 30, 40), lv.SONNET: lv.tokens(1, 2, 2, 2, 2)}
    assert rows[lv.sid(100)]["skipped_records"] == 0
    assert rows[lv.sid(200)]["models"] == {lv.OPUS: lv.tokens(1, 1, 1, 1, 1)}
    assert rows[lv.sid(200)]["skipped_records"] == 2


def test_c8_68_a_record_is_counted_in_one_session_over_a_chain_of_three(tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    a = [lv.user(0, uuid=lv.uid(1)), lv.assistant(1_000, mid="m1", usage=(1, 1, 1, 1), uuid=lv.uid(2))]
    b = [*a, lv.user(100_000, uuid=lv.uid(3)), lv.assistant(101_000, mid="m2", usage=(1, 1, 1, 1), uuid=lv.uid(4))]
    c = [*b, lv.user(200_000, uuid=lv.uid(5)), lv.assistant(201_000, mid="m3", usage=(1, 1, 1, 1), uuid=lv.uid(6))]
    lv.write_log(logs, lv.sid(1), a, project="-p1")
    lv.write_log(logs, lv.sid(2), b, project="-p2")
    lv.write_log(logs, lv.sid(3), c, project="-p3")
    rows = collect(tmp_path, logs)
    assert [row["models"][lv.OPUS]["messages"] for row in rows] == [1, 1, 1]
    assert [row["skipped_records"] for row in rows] == [0, 2, 4]
    assert sum(row["models"][lv.OPUS]["output"] for row in rows) == 3


def test_c8_68_records_with_no_uuid_are_never_taken_as_copies(tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    lv.write_log(logs, lv.sid(1), [lv.user(0), lv.assistant(1_000, mid="msg_1", usage=(1, 1, 1, 1))])
    lv.write_log(logs, lv.sid(2), [lv.user(50_000), lv.assistant(51_000, mid="msg_1", usage=(1, 1, 1, 1))])
    rows = collect(tmp_path, logs)
    assert [row["models"] for row in rows] == [{lv.OPUS: lv.tokens(1, 1, 1, 1, 1)}] * 2
    assert [row["skipped_records"] for row in rows] == [0, 0]


# --- the same bytes whatever order the folder lists its entries in ---------------------------------------


def many(logs: Path, order: list[int]) -> None:
    shared = [lv.user(0, uuid=lv.uid(1)), lv.assistant(1_000, mid="msg_1", usage=(10, 20, 30, 40), uuid=lv.uid(2))]
    for n in order:
        project = f"-project-{n % 3}"
        records = [*(shared if n in (2, 7) else []), *simple(n, model=(lv.OPUS, lv.SONNET, lv.HAIKU)[n % 3]), lv.pr_link("acme/shop", n)]
        subs = {f"agent-{k}": [lv.assistant(k, model=lv.HAIKU, mid=f"sub_{n}_{k}", usage=(k, k, k, k))] for k in range(1, 1 + n % 4)}
        lv.write_log(logs, lv.sid(n), records, project=project, subagents=subs)


class Reversed:
    """`os.scandir`'s answer, last entry first."""

    def __init__(self, real: Any) -> None:
        with real as entries:
            self.entries = list(entries)[::-1]

    def __iter__(self) -> Iterator[Any]:
        return iter(self.entries)

    def __next__(self) -> Any:
        if not self.entries:
            raise StopIteration
        return self.entries.pop(0)

    def __enter__(self) -> Any:
        return self

    def __exit__(self, *args: Any) -> None:
        return None

    def close(self) -> None:
        return None


def backwards(patch: pytest.MonkeyPatch) -> None:
    """Make every listing of a folder come back in the reverse of the order it has.

    Python 3.13's `glob` keeps `os.scandir` on a class of its own, bound when the module is
    imported, and `Path.glob` and `Path.rglob` list a folder through that copy: it is turned too."""
    listdir, scandir = os.listdir, os.scandir
    turned = lambda *args, **more: Reversed(scandir(*args, **more))  # noqa: E731
    patch.setattr(os, "listdir", lambda *args, **more: listdir(*args, **more)[::-1])
    patch.setattr(os, "scandir", turned)
    for held in vars(glob).values():
        kept = vars(held).get("scandir") if isinstance(held, type) else None
        if isinstance(kept, staticmethod) and kept.__func__ is scandir:
            patch.setattr(held, "scandir", staticmethod(turned))


def test_c8_68_the_reversal_reaches_every_way_of_listing_a_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("a", "b", "c", "d", "e"):
        (tmp_path / f"{name}.jsonl").write_text("")
    ways = {
        "listdir": lambda: os.listdir(tmp_path), "scandir": lambda: [entry.name for entry in os.scandir(tmp_path)],
        "walk": lambda: next(os.walk(tmp_path))[2], "iterdir": lambda: [path.name for path in tmp_path.iterdir()],
        "glob": lambda: [path.name for path in tmp_path.glob("*.jsonl")], "rglob": lambda: [path.name for path in tmp_path.rglob("*.jsonl")],
        "glob.glob": lambda: [os.path.basename(path) for path in glob.glob(str(tmp_path / "*.jsonl"))],
    }
    plain = {name: way() for name, way in ways.items()}
    with monkeypatch.context() as patch:
        backwards(patch)
        turned = {name: way() for name, way in ways.items()}
    for name in ways:
        assert sorted(plain[name]) == sorted(turned[name]) == ["a.jsonl", "b.jsonl", "c.jsonl", "d.jsonl", "e.jsonl"]
        assert turned[name] == plain[name][::-1], name


def test_c8_68_the_file_is_the_same_bytes_whatever_order_the_folder_lists_its_entries_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    one, two = tmp_path / "one", tmp_path / "two"
    many(one, [1, 2, 3, 4, 5, 6, 7, 8, 9])
    many(two, [9, 4, 7, 1, 8, 3, 6, 2, 5])  # made in another order
    outs = [tmp_path / f"out-{n}.jsonl" for n in range(3)]
    lv.done_ok(lv.run("sessions", "collect", "--from", one, "--out", outs[0]))
    lv.done_ok(lv.run("sessions", "collect", "--from", two, "--out", outs[1]))
    with monkeypatch.context() as patch:
        backwards(patch)
        lv.done_ok(lv.run("sessions", "collect", "--from", one, "--out", outs[2]))
    assert outs[0].read_bytes() == outs[1].read_bytes() == outs[2].read_bytes()
    rows = lv.jsonl(outs[0])
    assert [row["session"] for row in rows] == [lv.sid(n) for n in range(1, 10)]
    # The copied records went to the session whose id comes first, both ways.
    assert (rows[1]["skipped_records"], rows[6]["skipped_records"]) == (0, 2)
    assert [row["subagents"] for row in rows] == [n % 4 for n in range(1, 10)]


def test_c8_68_running_twice_gives_the_same_bytes(tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    many(logs, [3, 1, 2])
    out = tmp_path / "sessions.jsonl"
    lv.done_ok(lv.run("sessions", "collect", "--from", logs, "--out", out))
    first = out.read_bytes()
    lv.done_ok(lv.run("sessions", "collect", "--from", logs, "--out", out))
    assert out.read_bytes() == first and first.count(b"\n") == 3
