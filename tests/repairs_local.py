"""Made logs, made session records and made landings for the local view's tests, and the ways a
test runs its four commands.

Everything read here is written by the test in its own temporary folder, in the shapes the
commands are documented to read. No real log and no real session record is opened, copied or
sampled. Every made log record carries a marker in each value the collector must not read, so a
test that only counts tokens also shows that nothing private came out.

Nothing here computes an interval, a p-value or a limit: each expected number of a comparison is
Prove's own answer for the counts.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import functools
import importlib
import io
import json
import os
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Iterable, Iterator, Sequence

import pytest
from poisson_graph import defects as d

import repairs_report as r
import repairs_world as w

# --- what the commands are documented to read and write -------------------------------------------

#: The keys the session collector may read, by record type.
READ_KEYS = {
    "*": ("type",),
    "user": ("timestamp", "uuid", "isMeta", "message.content[].type"),
    "assistant": (
        "timestamp", "uuid", "effort", "message.id", "message.model",
        "message.usage.input_tokens", "message.usage.output_tokens",
        "message.usage.cache_read_input_tokens",
        "message.usage.cache_creation_input_tokens",
        "message.content[].type",
    ),
    "pr-link": ("prRepository", "prNumber"),
    "cost-state": ("totalCostUSD", "hasUnknownModelCost", "modelUsage.*.outputTokens"),
}

SESSIONS_SCHEMA = "poisson-repairs.sessions/1"
RECORDS_SCHEMA = "poisson-repairs.records/1"
BY_MODEL_SCHEMA = "poisson-repairs.by-model/1"
COST_SCHEMA = "poisson-repairs.cost/1"

SESSION_KEYS = (
    "active_s", "bad_lines", "cost_covers", "cost_usd", "effort", "first", "last", "main_model", "models", "other_gaps",
    "pulls", "schema", "session", "skipped_records", "subagent_models", "subagents", "tool_calls", "waits",
)
MODEL_KEYS = ("cache_read", "cache_write", "input", "messages", "output")

#: The fields the records reader reads, and no other.
RECORD_FIELDS = (
    "session", "kind", "repo", "model", "effort", "claude_session", "started", "ended", "wait_minutes", "pr", "repairs",
    "build_of", "merged", "caught", "release", "prompt", "spec",
)
RECORD_KEYS = tuple(sorted((*RECORD_FIELDS, "schema", "unreadable")))
KINDS = ("spec", "tests", "build", "release", "fix", "review", "docs", "run")

BY_MODEL_KEYS = ("as_of", "branch", "comparisons", "head", "repo", "rows", "schema", "unattributed", "versions", "window_days")
ROW_KEYS = ("by_log", "by_record", "kind", "landings", "matured", "model", "rate", "repaired_in_window")
UNATTRIBUTED_KEYS = ("landings", "matured", "reasons", "repaired_in_window")
PAIR_KEYS = ("a", "b", "difference", "kind", "p", "p_holm", "smallest_difference", "word")
REASONS = ("no_pull_request", "no_session", "several_build_of", "several_sessions", "no_model")
WORDS = ("lower", "higher", "too small to tell", "no significant difference")

COST_KEYS = ("prices", "releases", "repo", "schema", "unreleased_landings")
RELEASE_KEYS = ("also_elsewhere", "at_least", "by_cost_record", "by_price_table", "partly_priced", "sessions", "tag", "unpriced", "usd")

FIRST = "Observational. Sessions were not assigned to models at random, so a difference between models may come from the work each was given."
SECOND = (
    "Where no session record names the build session, the one session whose log links the pull request is taken as its "
    "author; a session that only looked at it would be counted the same way."
)
NO_MATURED = "no matured landing"

#: Swapping two models' names trades these two words and leaves the others.
TRADED = {"lower": "higher", "higher": "lower"}

#: How far apart Prove's `fisher_test` may put `p` for the same two rows of counts taken in
#: the two orders, as a share of `p`. Measured on every pair up to 40 a side: at most 8.5e-16.
SWAP_TOLERANCE = 1e-12

OPUS = "claude-opus-5-5"
SONNET = "claude-sonnet-5-5"
HAIKU = "claude-haiku-5-5"

#: One marker per private thing a made log or record holds. None may reach any output.
MARKS = {
    "message text": "QXMESSAGETEXT",
    "thinking text": "QXTHINKINGTEXT",
    "tool input": "QXTOOLINPUT",
    "tool result": "QXTOOLRESULT",
    "attachment": "QXATTACHMENT",
    "last prompt": "QXLASTPROMPT",
    "title": "QXAITITLE",
    "file snapshot": "QXFILESNAPSHOT",
    "working folder": "QXWORKINGFOLDER",
    "git branch": "QXGITBRANCH",
    "account id": "QXACCOUNTID",
    "pull request address": "QXPULLADDRESS",
    "queued message": "QXQUEUEDMESSAGE",
    "person's words": "QXPERSONSWORDS",
    "project folder": "QXPROJECTFOLDER",
    "bad line": "QXBADLINE",
    "session folder": "QXSESSIONFOLDER",
    "account": "QXACCOUNT",
    "branch": "QXBRANCH",
    "prompt path": "QXPROMPTPATH",
    "front matter value": "QXFRONTVALUE",
    "owner": "qxowner",
}


def marked(*blobs: bytes | str) -> list[str]:
    """The names of the markers found in any of `blobs`, without regard to case."""
    found = []
    for blob in blobs:
        text = (blob.decode("utf-8", "replace") if isinstance(blob, bytes) else blob).lower()
        found += [name for name, mark in MARKS.items() if mark.lower() in text]
    return sorted(set(found))


def clean(done: w.Done, *files: Path, where: str = "") -> w.Done:
    """No marker in what a run printed or in the files it wrote."""
    assert marked(done.raw_out, done.raw_err) == [], (where, "printed")
    for path in files:
        if path.exists():
            assert marked(path.read_bytes()) == [], (where, path.name)
    assert b"Traceback" not in done.raw_err, where
    return done


# --- ids and times --------------------------------------------------------------------------------


def sid(n: int) -> str:
    """A session id: a UUID in lower case, different for every `n`."""
    return f"{n:08x}-0000-4000-8000-{n:012x}"


def uid(n: int) -> str:
    """A record's `uuid`, different for every `n` and from every session id."""
    return f"{n:08x}-1111-4000-9000-{n:012x}"


#: The first instant of every made log: 2026-03-01T10:00:00.000Z.
LOG_BASE = dt.datetime(2026, 3, 1, 10, tzinfo=dt.timezone.utc)


def at(ms: int) -> str:
    """The log time `ms` milliseconds after `LOG_BASE`, as the logs write one."""
    when = LOG_BASE + dt.timedelta(milliseconds=ms)
    return when.strftime("%Y-%m-%dT%H:%M:%S") + f".{when.microsecond // 1000:03d}Z"


# --- made log records -----------------------------------------------------------------------------


def assistant(
    ms: int | None, *, model: Any = OPUS, mid: Any = None, usage: Any = (10, 20, 30, 40), tools: int = 0, effort: Any = "high",
    uuid: str | None = None, **more: Any,
) -> dict[str, Any]:
    """One `assistant` record, as Claude Code writes one per content block. `usage` is
    (input, output, cache read, cache write), or a mapping written as given."""
    content: list[dict[str, Any]] = [
        {"type": "thinking", "thinking": MARKS["thinking text"], "signature": MARKS["thinking text"]},
        {"type": "text", "text": MARKS["message text"]},
    ]
    content += [{"type": "tool_use", "id": f"toolu_{n}", "name": "Bash", "input": {"command": MARKS["tool input"]}} for n in range(tools)]
    if not isinstance(usage, Mapping) and usage is not None:
        usage = {
            "input_tokens": usage[0], "output_tokens": usage[1], "cache_read_input_tokens": usage[2],
            "cache_creation_input_tokens": usage[3], "service_tier": MARKS["account id"],
        }
    message: dict[str, Any] = {"role": "assistant", "type": "message", "content": content, "stop_reason": MARKS["message text"]}
    if model is not None:
        message["model"] = model
    if mid is not None:
        message["id"] = mid
    if usage is not None:
        message["usage"] = usage
    record: dict[str, Any] = {
        "type": "assistant", "message": message, "cwd": "/Users/" + MARKS["working folder"], "gitBranch": MARKS["git branch"],
        "sessionId": MARKS["account id"], "requestId": MARKS["account id"], "version": "9.9.9", "userType": MARKS["account id"],
        "slug": MARKS["title"], "isSidechain": False,
    }
    if ms is not None:
        record["timestamp"] = at(ms)
    if effort is not None:
        record["effort"] = effort
    if uuid is not None:
        record["uuid"] = uuid
        record["parentUuid"] = MARKS["account id"]
    record.update(more)
    return record


def user(ms: int | None, *, tool_result: bool = False, meta: Any = None, blocks: bool = False, uuid: str | None = None, **more: Any) -> dict[str, Any]:
    """One `user` record. By default its content is a string, the person's own words. With
    `tool_result` it is a tool's result; with `blocks` the person's words are in a list."""
    content: Any = MARKS["person's words"]
    if tool_result:
        content = [{"type": "tool_result", "tool_use_id": "toolu_0", "content": MARKS["tool result"]}]
    elif blocks:
        content = [{"type": "text", "text": MARKS["person's words"]}, {"type": "image", "source": {"data": MARKS["attachment"]}}]
    record: dict[str, Any] = {
        "type": "user", "message": {"role": "user", "content": content}, "cwd": "/Users/" + MARKS["working folder"],
        "gitBranch": MARKS["git branch"], "toolUseResult": {"stdout": MARKS["tool result"]}, "sessionId": MARKS["account id"],
    }
    if ms is not None:
        record["timestamp"] = at(ms)
    if meta is not None:
        record["isMeta"] = meta
    if uuid is not None:
        record["uuid"] = uuid
    record.update(more)
    return record


def pr_link(repo: Any, number: Any, **more: Any) -> dict[str, Any]:
    return {"type": "pr-link", "prRepository": repo, "prNumber": number, "prUrl": "https://github.example/" + MARKS["pull request address"],
            "timestamp": at(0), **more}


def cost_state(total: Any, usage: Mapping[str, Any] | None = None, *, unknown: Any = False, **more: Any) -> dict[str, Any]:
    """One `cost-state` record. `usage` maps a model id to its output tokens."""
    record: dict[str, Any] = {"type": "cost-state", "totalCostUSD": total, "hasUnknownModelCost": unknown, "accountUuid": MARKS["account id"]}
    if usage is not None:
        record["modelUsage"] = {model: {"outputTokens": out, "inputTokens": 987654321, "costUSD": 4321.5} for model, out in usage.items()}
    record.update(more)
    return record


def other(kind: str, **fields: Any) -> dict[str, Any]:
    return {"type": kind, **fields}


#: One record of every type the collector passes over, each holding what would count if it were read.
def passed_over(ms: int = 0) -> list[dict[str, Any]]:
    copy = assistant(ms, mid="msg_copy", usage=(7000, 7000, 7000, 7000), tools=3)["message"]
    return [
        other("system", timestamp=at(ms), content=MARKS["message text"], subtype="info"),
        other("attachment", timestamp=at(ms), attachment={"name": MARKS["attachment"], "content": MARKS["attachment"]}),
        other("last-prompt", lastPrompt=MARKS["last prompt"]),
        other("ai-title", aiTitle=MARKS["title"]),
        other("file-history-snapshot", timestamp=at(ms), snapshot={"trackedFileBackups": {MARKS["file snapshot"]: MARKS["file snapshot"]}}),
        other("file-history-delta", timestamp=at(ms), delta=MARKS["file snapshot"]),
        other("queue-operation", timestamp=at(ms), operation="enqueue", content=MARKS["queued message"]),
        other("api-request", timestamp=at(ms), message=copy, uuid=uid(900)),
        other("api-request-blob", timestamp=at(ms), message=copy, usage=copy["usage"]),
        other("mode", mode=MARKS["title"]),
        other("session-owner", owner=MARKS["account id"]),
        other("tools-used", tools=[MARKS["tool input"]]),
        other("atis-latch", value=MARKS["account id"]),
        other("a-type-a-later-version-adds", timestamp=at(ms), message=copy, totalCostUSD=99.0, prRepository="acme/shop", prNumber=77),
    ]


def log_text(records: Iterable[Any]) -> bytes:
    """A log file: one JSON object per line. A `str` or `bytes` item is written as it is, for a
    line that is not an object."""
    out = b""
    for record in records:
        if isinstance(record, bytes):
            out += record + b"\n"
        elif isinstance(record, str):
            out += record.encode("utf-8") + b"\n"
        else:
            out += json.dumps(record).encode("utf-8") + b"\n"
    return out


def write_log(folder: Path, session: str, records: Iterable[Any], *, project: str = "-made-project", subagents: Mapping[str, Iterable[Any]] | None = None) -> Path:
    """Write one session file under `folder`, and its subagent files."""
    home = folder / project
    home.mkdir(parents=True, exist_ok=True)
    target = home / f"{session}.jsonl"
    target.write_bytes(log_text(records))
    for name, rows in (subagents or {}).items():
        below = home / session / "subagents"
        below.mkdir(parents=True, exist_ok=True)
        (below / f"{name}.jsonl").write_bytes(log_text(rows))
    return target


# --- the guard ------------------------------------------------------------------------------------


class GuardError(AssertionError):
    """The collector asked for something outside READ_KEYS."""


class Unusable:
    """A text value outside READ_KEYS. Any use but an `isinstance` test raises."""

    __slots__ = ()

    def _refuse(self, *args: Any, **more: Any) -> Any:
        raise GuardError("a text value outside READ_KEYS was used")

    __str__ = __repr__ = __bytes__ = __format__ = __len__ = __iter__ = __bool__ = __hash__ = _refuse  # type: ignore[assignment]
    __eq__ = __ne__ = __lt__ = __le__ = __gt__ = __ge__ = _refuse  # type: ignore[assignment]
    __getitem__ = __contains__ = __add__ = __radd__ = __mod__ = __mul__ = __int__ = __float__ = __index__ = _refuse
    __getattr__ = __copy__ = __deepcopy__ = __reduce_ex__ = _refuse  # type: ignore[assignment]


def _tokens(path: str) -> tuple[str, ...]:
    return tuple(part for part in re.split(r"\.|(\[\])", path) if part)


class Guard(Mapping):  # type: ignore[type-arg]
    """One log record, or an object inside one, that answers only for the keys READ_KEYS lists
    at the place it stands, and raises when its keys are walked, counted or tested. Under
    `modelUsage` the keys are model ids, so there they may be walked."""

    __slots__ = ("__held", "__paths", "__where", "__free")

    def __init__(self, held: Mapping[str, Any], paths: Sequence[tuple[str, ...]], where: str) -> None:
        self.__held = held
        self.__paths = tuple(paths)
        self.__where = where
        self.__free = bool(paths) and all(path and path[0] == "*" for path in paths)

    def __getitem__(self, key: Any) -> Any:
        onward = [path[1:] for path in self.__paths if path and path[0] in (key, "*") and path[0] != "[]"]
        if not isinstance(key, str) or not onward:
            raise GuardError(f"asked for {self.__where}.{key}, which READ_KEYS does not list")
        if key not in self.__held:
            raise KeyError(key)
        return _wrap(self.__held[key], onward, f"{self.__where}.{key}")

    def get(self, key: Any, default: Any = None) -> Any:
        try:
            return self[key]
        except KeyError:
            return default

    def __walk(self, how: str) -> None:
        if not self.__free:
            raise GuardError(f"the keys of {self.__where} were {how}")

    def __iter__(self) -> Iterator[Any]:
        self.__walk("walked")
        return iter(self.__held)

    def __len__(self) -> int:
        self.__walk("counted")
        return len(self.__held)

    def __contains__(self, key: Any) -> bool:
        self.__walk("tested")
        return key in self.__held

    def __eq__(self, other: Any) -> bool:
        raise GuardError(f"{self.__where} was compared")

    __hash__ = None  # type: ignore[assignment]

    def __copy__(self) -> Any:
        raise GuardError(f"{self.__where} was copied")

    def __deepcopy__(self, memo: Any) -> Any:
        raise GuardError(f"{self.__where} was copied")

    def __reduce_ex__(self, protocol: Any) -> Any:
        raise GuardError(f"{self.__where} was copied")

    def __repr__(self) -> str:
        return f"<guarded {self.__where}>"


def _wrap(value: Any, paths: Sequence[tuple[str, ...]], where: str) -> Any:
    if any(len(path) == 0 for path in paths):
        return value  # a value READ_KEYS names: handed over as it is
    if isinstance(value, str):
        return Unusable()
    if isinstance(value, Mapping):
        return Guard(value, paths, where)
    if isinstance(value, list):
        inner = [path[1:] for path in paths if path[0] == "[]"]
        if not inner:
            return [Unusable() if isinstance(item, str) else item if not isinstance(item, (Mapping, list)) else Guard({}, (), where) for item in value]
        return [_wrap(item, inner, f"{where}[]") if isinstance(item, (str, Mapping, list)) else item for item in value]
    return value


def guard(record: Mapping[str, Any]) -> Guard:
    kind = record.get("type")
    paths = [_tokens(path) for path in READ_KEYS["*"]]
    if isinstance(kind, str) and kind != "*":
        paths += [_tokens(path) for path in READ_KEYS.get(kind, ())]
    return Guard(record, paths, str(kind))


def guarded(records: Iterable[Mapping[str, Any]]) -> list[Guard]:
    return [guard(record) for record in records]


def sessions_module() -> Any:
    import poisson_repairs.sessions as sessions

    return sessions


def summarize(records: Iterable[Mapping[str, Any]], *, session: str | None = None, subagents: Sequence[Iterable[Mapping[str, Any]]] = (), plain: bool = False) -> dict[str, Any]:
    """`summarize` on made records, handed over through the guard unless `plain`."""
    records, subagents = list(records), [list(one) for one in subagents]
    if not plain:
        records, subagents = guarded(records), [guarded(one) for one in subagents]
    line = sessions_module().summarize(records, session=session or sid(1), subagents=subagents)
    assert isinstance(line, dict)
    return line


def tokens(messages: int, input_: int, output: int, cache_read: int, cache_write: int) -> dict[str, int]:
    return {"messages": messages, "input": input_, "output": output, "cache_read": cache_read, "cache_write": cache_write}


# --- running the commands -------------------------------------------------------------------------


@functools.cache
def _target() -> Any:
    module, name = w.entry_point()
    target = importlib.import_module(module)
    for part in name.split("."):
        target = getattr(target, part)
    return target


def run(*args: Any, cwd: Path | str | None = None, env: Mapping[str, str] | None = None) -> w.Done:
    """Run the command in this process, through the function the installed command calls."""
    target = _target()
    out, err = io.BytesIO(), io.BytesIO()
    text_out = io.TextIOWrapper(out, encoding="utf-8", write_through=True)
    text_err = io.TextIOWrapper(err, encoding="utf-8", write_through=True)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sys, "argv", ["poisson-repairs", *(os.fspath(a) if isinstance(a, os.PathLike) else str(a) for a in args)])
        patch.setattr(sys, "stdout", text_out)
        patch.setattr(sys, "stderr", text_err)
        for name, value in (env or {}).items():
            patch.setenv(name, value)
        if cwd is not None:
            patch.chdir(cwd)
        try:
            code = target()
        except SystemExit as stop:
            code = stop.code
        text_out.flush()
        text_err.flush()
    return w.Done(0 if code is None else code, out.getvalue(), err.getvalue())


def cli(*args: Any, cwd: Path | str, env: Mapping[str, str] | None = None) -> w.Done:
    """Run the installed command, as a user's shell would."""
    return w.command(*args, cwd=cwd, env=dict(env or {}))


def names_of(folder: Path) -> list[str]:
    return w.names(folder)


def done_ok(done: w.Done) -> w.Done:
    assert done.code == 0, (done.code, done.err)
    assert done.raw_err == b"", done.err
    return done


def refused(done: w.Done) -> str:
    """A refusal: one sentence on standard error, nothing on standard output, exit code 1."""
    return w.refused(done)


def forget_local_modules() -> None:
    """Drop the local view's modules from this process, so the next run imports them again and
    binds whatever a test has patched in Prove or in Graph's engine."""
    for name in list(sys.modules):
        if name.startswith("poisson_repairs.") and name.split(".")[1] not in ("cli", "collect", "report", "action"):
            del sys.modules[name]


# --- reading what they wrote ----------------------------------------------------------------------


def _no_constant(name: str) -> Any:
    raise AssertionError(f"the file holds {name}, which no JSON reader accepts")


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    keys = [key for key, _ in pairs]
    assert len(set(keys)) == len(keys), ("a key is written twice", keys)
    return dict(pairs)


def strict(text: str | bytes) -> Any:
    """Parse JSON with a reader that refuses `NaN`, an infinity and a key written twice."""
    return json.loads(text, parse_constant=_no_constant, object_pairs_hook=_pairs)


def jsonl(path: Path) -> list[dict[str, Any]]:
    """The lines of a sessions or records file, each one object, read strictly."""
    data = path.read_bytes()
    if data == b"":
        return []
    assert data.endswith(b"\n"), "the file does not end with a newline"
    rows = [strict(line) for line in data.split(b"\n")[:-1]]
    assert all(isinstance(row, dict) for row in rows)
    return rows


def sorted_keys(text: str | bytes) -> bool:
    """Whether every object in this JSON text has its keys written in sorted order."""
    fine = True

    def check(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        nonlocal fine
        keys = [key for key, _ in pairs]
        fine = fine and keys == sorted(keys)
        return dict(pairs)

    json.loads(text, object_pairs_hook=check)
    return fine


def document(path: Path) -> dict[str, Any]:
    """A by-model or cost document as written: one JSON object, keys sorted, no NaN."""
    data = path.read_bytes()
    got = strict(data)
    assert isinstance(got, dict)
    assert sorted_keys(data), "the document's keys are not sorted"
    return got


# --- which files a run opened -----------------------------------------------------------------------

_WATCHERS: list[list[str]] = []


def _audit(event: str, args: tuple[Any, ...]) -> None:
    if _WATCHERS and event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
        name = os.path.abspath(os.fsdecode(args[0]))
        for seen in _WATCHERS:
            seen.append(name)


sys.addaudithook(_audit)


@contextlib.contextmanager
def opened() -> Iterator[list[str]]:
    """Every path this process opens while the block runs, however it is opened."""
    seen: list[str] = []
    _WATCHERS.append(seen)
    try:
        yield seen
    finally:
        _WATCHERS.remove(seen)


#: For a fresh interpreter: fail the run when it opens a file named `sessions.jsonl` or `records.jsonl`.
NO_LOCAL_FILES = '''
def _no_local_files(event, args):
    if event == "open" and args and isinstance(args[0], (str, bytes)):
        name = args[0] if isinstance(args[0], str) else args[0].decode("utf-8", "replace")
        if name.endswith(("sessions.jsonl", "records.jsonl")):
            raise RuntimeError("a file that must not be read was opened")
sys.addaudithook(_no_local_files)
'''

#: For a fresh interpreter: fail the run when it starts another program.
NO_PROGRAMS = '''
def _no_programs(event, args):
    if event in ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork"):
        raise RuntimeError("a program was started")
sys.addaudithook(_no_programs)
'''


# --- made session records (the files the records reader reads) -------------------------------------


def front(fields: Mapping[str, Any] | Sequence[tuple[str, Any]], *, body: str = "The notes of the session.\n") -> str:
    """A session record: front matter, then a body."""
    pairs = fields.items() if isinstance(fields, Mapping) else fields
    return "---\n" + "".join(f"{key}: {value}\n" if value != "" else f"{key}:\n" for key, value in pairs) + "---\n\n" + body


def write_record(folder: Path, name: str, fields: Mapping[str, Any] | Sequence[tuple[str, Any]] | None = None, *, text: str | None = None) -> Path:
    target = folder / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text if text is not None else front(fields or {}), encoding="utf-8")
    return target


def read_one(tmp_path: Path, fields: Mapping[str, Any] | Sequence[tuple[str, Any]]) -> dict[str, Any]:
    """Run the records reader on one made record and return its line."""
    folder = tmp_path / f"records-{len(list(tmp_path.iterdir()))}"
    write_record(folder, "one.md", fields)
    out = folder.parent / (folder.name + ".jsonl")
    clean(done_ok(run("records", "collect", "--from", folder, "--out", out)), out)
    rows = jsonl(out)
    assert len(rows) == 1
    assert tuple(sorted(rows[0])) == RECORD_KEYS
    assert rows[0]["schema"] == RECORDS_SCHEMA
    return rows[0]


# --- lines of the sessions file and the records file, written by hand for the join -----------------


def ref(repo: str, number: int) -> dict[str, Any]:
    return {"repo": repo, "number": number}


def session_line(session: str, *, models: Mapping[str, Any] | None = None, pulls: Iterable[Mapping[str, Any]] = (), **more: Any) -> dict[str, Any]:
    """One line of the sessions file. `models` maps a model id to its row, or to an
    (input, output, cache read, cache write) tuple of one message."""
    rows = {model: row if isinstance(row, Mapping) else tokens(1, *row) for model, row in (models or {}).items()}
    main = sorted(rows, key=lambda model: (-rows[model]["output"], -rows[model]["messages"], model))[0] if rows else None
    line: dict[str, Any] = {
        "schema": SESSIONS_SCHEMA, "session": session, "first": at(0), "last": at(60_000), "active_s": 60,
        "waits": {"count": 0, "total_s": 0}, "other_gaps": {"count": 0, "total_s": 0}, "models": rows, "subagent_models": {},
        "main_model": main, "effort": ["high"], "tool_calls": 0, "subagents": 0, "cost_usd": None, "cost_covers": None,
        "pulls": [dict(pull) for pull in pulls], "skipped_records": 0, "bad_lines": 0,
    }
    assert set(more) <= set(line), more
    line.update(more)
    return line


def record_line(**fields: Any) -> dict[str, Any]:
    """One line of the records file: every field null unless given."""
    line: dict[str, Any] = {"schema": RECORDS_SCHEMA, **{name: None for name in RECORD_FIELDS}, "unreadable": []}
    assert set(fields) <= set(line), fields
    line.update(fields)
    line["unreadable"] = sorted(name for name in RECORD_FIELDS if line[name] == "unreadable" and name not in ("session", "prompt", "spec")) if "unreadable" not in fields else fields["unreadable"]
    return line


def write_lines(path: Path, lines: Iterable[Mapping[str, Any]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(line, sort_keys=True) + "\n" for line in lines), encoding="utf-8")
    return path


# --- a made branch, its sessions and its records ---------------------------------------------------

BASE = r.BASE
DAY = r.DAY
HOUR = r.HOUR


class Case:
    """A landings document, a sessions file and a records file, written by hand.

    `land` adds one landing where the test says. `group` adds a task type and model with exact
    counts: `n` landings old enough to count, `k` of them repaired within the window, and more as
    asked. Landings are written in this order, so that a repair always follows what it repairs
    and no time steps back by more than an hour: the landings added one by one; every group's old
    landings (all at `BASE`); the repairs (an hour on); the repairs that come after the window;
    the young landings; and one last landing that only sets `as_of`.
    """

    def __init__(self, tmp_path: Path, *, repo: str = "acme/shop", branch: str = "main", window: int = 30) -> None:
        self.folder = tmp_path / f"case-{len(list(tmp_path.iterdir()))}"
        self.folder.mkdir()
        self.repo, self.branch, self.window = repo, branch, window
        self.plain: list[dict[str, Any]] = []
        self.old: list[dict[str, Any]] = []
        self.fixes: list[dict[str, Any]] = []
        self.late: list[dict[str, Any]] = []
        self.young: list[dict[str, Any]] = []
        self.closing = False
        self.known: dict[int, str] = {}
        self.tags: list[tuple[str, int, dt.timedelta]] = []
        self.sessions: list[dict[str, Any]] = []
        self.records: list[dict[str, Any]] = []
        self.next_pr = 1
        self.next_session = 1
        #: What the test says each attributed landing's group is, by pull request number.
        self.groups: dict[int, str] = {}
        self.rows: dict[tuple[str, str], dict[str, int]] = {}

    # --- landings ---

    def pull(self) -> int:
        self.next_pr += 1
        return self.next_pr - 1

    def land(self, when: dt.datetime = BASE, *, pr: int | None | bool = True, repairs: Iterable[Any] = (), reverts: Iterable[int] = ()) -> dict[str, Any]:
        """One landing, after those already added this way. Returns it; its `pr` is set."""
        one = {"at": when, "pr": self.pull() if pr is True else (None if pr is False else pr), "repairs": list(repairs), "reverts": list(reverts)}
        self.plain.append(one)
        return one

    def tag(self, name: str, place: int, *, after: dt.timedelta = dt.timedelta(0)) -> None:
        """A release tag on the landing at `place` among those added by `land`."""
        self.tags.append((name, place, after))

    def group(self, kind: str, model: str, k: int, n: int, *, young: int = 0, young_repaired: int = 0, late: int = 0, how: str = "record") -> list[int]:
        """`n` landings old enough to count, `k` repaired within the window, `late` more of them
        repaired only after it, and `young` landings too young to count, `young_repaired` of
        those repaired. With `how="record"` one session record names them all in `build_of`;
        with `how="log"` one log links them all and no record does, so the task type is
        `unknown`."""
        assert 0 <= k <= n and k + late <= n and young_repaired <= young
        self.closing = True
        old = [{"at": BASE, "pr": self.pull(), "repairs": [], "reverts": []} for _ in range(n)]
        new = [{"at": BASE + (self.window + 6) * DAY, "pr": self.pull(), "repairs": [], "reverts": []} for _ in range(young)]
        self.old += old
        self.young += new
        if k:
            self.fixes.append({"at": BASE + HOUR, "pr": self.pull(), "repairs": [one["pr"] for one in old[:k]], "reverts": []})
        if late:
            self.late.append({"at": BASE + (self.window + 5) * DAY, "pr": self.pull(), "repairs": [one["pr"] for one in old[k:k + late]], "reverts": []})
        if young_repaired:
            self.young.append({"at": BASE + (self.window + 6) * DAY + HOUR, "pr": self.pull(), "repairs": [one["pr"] for one in new[:young_repaired]], "reverts": []})
        prs = [one["pr"] for one in old + new]
        if how == "record":
            self.record(kind=kind, model=model, build_of=[ref(self.repo, number) for number in prs])
            name = f"{kind}/{model}"
        else:
            assert how == "log" and kind == "unknown"
            self.log(models={model: (1, 5, 0, 0)}, pulls=[ref(self.repo, number) for number in prs])
            name = f"unknown/{model}"
        for number in prs:
            self.groups[number] = name
        row = self.rows.setdefault((name.split("/", 1)[0], model), {"landings": 0, "matured": 0, "repaired_in_window": 0, "by_record": 0, "by_log": 0})
        row["landings"] += n + young
        row["matured"] += n
        row["repaired_in_window"] += k
        row["by_record" if how == "record" else "by_log"] += n + young
        return prs

    # --- sessions and records ---

    def log(self, session: str | None = None, **fields: Any) -> dict[str, Any]:
        if session is None:
            session = sid(1000 + self.next_session)
            self.next_session += 1
        line = session_line(session, **fields)
        self.sessions.append(line)
        return line

    def record(self, **fields: Any) -> dict[str, Any]:
        line = record_line(**fields)
        self.records.append(line)
        return line

    # --- the files ---

    def specs(self) -> list[dict[str, Any]]:
        specs = self.plain + self.old + self.fixes + self.late + self.young
        if self.closing:
            specs = specs + [{"at": BASE + (self.window + 7) * DAY, "pr": None, "repairs": [], "reverts": []}]
        return specs

    def built(self) -> Any:
        """The landings document, as an object of Graph's."""
        specs = self.specs()
        landings = [
            r.landing(number, one["at"], pr=one["pr"], repairs=one["repairs"], reverts=one["reverts"]) for number, one in enumerate(specs)
        ]
        releases = tuple(d.Release(tag=name, at=landings[place].at + after, landing=landings[place].id) for name, place, after in self.tags)
        return d.Document(
            repo=self.repo, branch=self.branch, head=landings[-1].id if landings else None, known=tuple(sorted(self.known.items())),
            skipped_files=0, releases=releases, landings=tuple(landings),
        )

    def write(self) -> tuple[Path, Path, Path]:
        landings = self.folder / "landings.json"
        landings.write_text(d.to_json(self.built()), encoding="ascii")
        return landings, write_lines(self.folder / "sessions.jsonl", self.sessions), write_lines(self.folder / "records.jsonl", self.records)

    def args(self) -> list[Any]:
        landings, sessions, records = self.write()
        return ["--landings", landings, "--sessions", sessions, "--records", records]

    # --- the two commands ---

    def by_model(self, *more: Any) -> dict[str, Any]:
        """Run `by-model --out` and return the document it wrote."""
        out = self.folder / f"by-model-{len(list(self.folder.iterdir()))}.json"
        window = [] if self.window == 30 else ["--window-days", self.window]
        done = clean(done_ok(run("by-model", *self.args(), *window, "--out", out, *more)), out, where="by-model --out")
        assert done.raw_out == b"", "with --out nothing is printed"
        got = document(out)
        assert tuple(sorted(got)) == BY_MODEL_KEYS
        return got

    def table(self, *more: Any) -> str:
        window = [] if self.window == 30 else ["--window-days", self.window]
        return clean(done_ok(run("by-model", *self.args(), *window, *more)), where="by-model").out

    def cost(self, *more: Any, cwd: Path | None = None) -> dict[str, Any]:
        """Run `cost --out` and return the document it wrote."""
        out = self.folder / f"cost-{len(list(self.folder.iterdir()))}.json"
        done = clean(done_ok(run("cost", *self.args(), "--out", out, *more, cwd=cwd or self.folder)), out, where="cost --out")
        assert done.raw_out == b"", "with --out nothing is printed"
        got = document(out)
        assert tuple(sorted(got)) == COST_KEYS
        return got

    def cost_lines(self, *more: Any, cwd: Path | None = None) -> str:
        return clean(done_ok(run("cost", *self.args(), *more, cwd=cwd or self.folder)), where="cost").out

    # --- what the engine says of the same landings ---

    def engine(self, by: Mapping[str, tuple[str, ...]] | None = None) -> dict[str, Any]:
        """The `labeled` tallies of Graph's engine for these landings, by group, with the
        grouping the test states (by default the one `group` recorded)."""
        doc = self.built()
        if by is None:
            by = {one.id: (self.groups[one.pr],) for one in doc.landings if one.pr in self.groups}
        linked = d.link(doc.landings, known=dict(doc.known), confirmed=(), inferred=False, window_days=self.window, min_lines=1)
        as_of = max(one.at for one in doc.landings)
        got = d.tally(doc.landings, linked=linked, as_of=as_of, window_days=self.window, by=by)
        return {one.group: one for one in got if one.family == "labeled"}


def reasons(doc: Mapping[str, Any]) -> dict[str, int]:
    """The unattributed row's count per reason: a reason left out is 0, and no other key is there."""
    held = doc["unattributed"]["reasons"]
    assert set(held) <= set(REASONS), held
    assert all(type(count) is int and count >= 0 for count in held.values())
    return {reason: held.get(reason, 0) for reason in REASONS}


def row_of(doc: Mapping[str, Any], kind: str, model: str) -> dict[str, Any]:
    found = [row for row in doc["rows"] if (row["kind"], row["model"]) == (kind, model)]
    assert len(found) == 1, [(row["kind"], row["model"]) for row in doc["rows"]]
    assert tuple(sorted(found[0])) == ROW_KEYS
    return found[0]


def counts(row: Mapping[str, Any]) -> tuple[int, int, int]:
    return row["landings"], row["matured"], row["repaired_in_window"]


# --- what Prove says of a pair ----------------------------------------------------------------------


def expected_pairs(groups: Mapping[str, Mapping[str, tuple[int, int]]]) -> list[dict[str, Any]]:
    """Every comparison of two models for these (repaired within the window, matured) counts,
    by task type and model, worked out here from Prove's own functions and the table of words:
    the pairs and their order, `p`, `p_holm`, `difference`, `smallest_difference` and the word."""
    s = r.stats()
    q = s.DEFAULT_Q
    rows: list[dict[str, Any]] = []
    for kind in sorted(groups):
        able = sorted(model for model, (_, n) in groups[kind].items() if n > 0)
        for index, a in enumerate(able):
            for b in able[index + 1:]:
                (k_a, n_a), (k_b, n_b) = groups[kind][a], groups[kind][b]
                lo, hi = s.interval_rd(k_a, n_a, k_b, n_b, alpha=q)
                p_a, p_b = 1 - k_a / n_a, 1 - k_b / n_b
                falls = []
                if k_a > 0:
                    falls.append(float(s.mde_two_proportion(p_a, n_a, n_b, alpha=q, power=s.POWER)))
                if k_b > 0:
                    falls.append(float(s.mde_two_proportion(p_b, n_b, n_a, alpha=q, power=s.POWER)))
                smallest = None
                for fall in falls:
                    assert fall == fall, "Prove gave NaN for a side that has a repair"
                    smallest = fall if smallest is None or fall > smallest else smallest
                rows.append({
                    "kind": kind, "a": a, "b": b, "p": float(s.fisher_test(k_a, n_a, k_b, n_b)[1]),
                    "difference": {"lo": float(lo), "hi": float(hi), "level": 1 - q}, "smallest_difference": smallest,
                    "sign": k_b * n_a - k_a * n_b, "cannot": smallest is None or smallest >= max(1.0 - p_a, 1.0 - p_b),
                })
    if rows:
        for row, value in zip(rows, s.holm(tuple(row["p"] for row in rows), q)):
            row["p_holm"] = float(value)
    for row in rows:
        sign, cannot = row.pop("sign"), row.pop("cannot")
        if row["p_holm"] < q and sign < 0:
            row["word"] = "lower"
        elif row["p_holm"] < q and sign > 0:
            row["word"] = "higher"
        elif cannot:
            row["word"] = "too small to tell"
        else:
            row["word"] = "no significant difference"
    return rows


def pairs_case(tmp_path: Path, groups: Mapping[str, Mapping[str, tuple[int, int]]], *, window: int = 30) -> Case:
    """A branch on which each task type's models have exactly these counts."""
    case = Case(tmp_path, window=window)
    for kind in groups:
        for model, (k, n) in groups[kind].items():
            case.group(kind, model, k, n, young=1 if n == 0 else 0)
    return case


def check_pairs(tmp_path: Path, groups: Mapping[str, Mapping[str, tuple[int, int]]]) -> list[dict[str, Any]]:
    """Run `by-model` on these counts and hold every comparison to Prove's numbers and the
    table of words. Returns the document's comparisons."""
    doc = pairs_case(tmp_path, groups).by_model()
    want = expected_pairs(groups)
    got = doc["comparisons"]
    assert [(item["kind"], item["a"], item["b"]) for item in got] == [(row["kind"], row["a"], row["b"]) for row in want]
    for item, row in zip(got, want):
        assert tuple(sorted(item)) == PAIR_KEYS
        assert tuple(sorted(item["difference"])) == ("hi", "level", "lo")
        assert item == row, (item, row)
        assert type(item["p"]) is float and type(item["p_holm"]) is float
    return got


# --- one made world for all four commands ------------------------------------------------------------

COMMANDS = ("sessions collect", "records collect", "by-model", "cost")


class Inputs:
    """Made inputs for the four commands, in a folder that is in no checkout: a logs folder with
    one session, a records folder with one record, and a landings document they join."""

    def __init__(self, tmp_path: Path) -> None:
        self.root = tmp_path / "inputs"
        self.logs = self.root / "logs"
        self.notes = self.root / "notes"
        self.root.mkdir(parents=True)
        made = Case(self.root)
        number = made.land()["pr"]
        made.land(BASE + 40 * DAY, pr=False)
        made.tag("v0.1.0", 0)
        self.session = sid(1)
        made.record(kind="build", model=OPUS, build_of=[ref("shop", number)], claude_session=self.session)
        made.log(self.session, models={OPUS: (1, 2, 3, 4)}, pulls=[ref("acme/shop", number)], cost_usd=1.5, cost_covers="all")
        self.landings, self.sessions, self.records = made.write()
        write_log(self.logs, self.session, [user(0), assistant(1000, model=OPUS, usage=(5, 6, 7, 8)), pr_link("acme/shop", number)])
        write_record(self.notes, "one.md", {"kind": "build", "model": OPUS, "build_of": f"shop#{number}", "claude_session": self.session})

    def args(self, command: str) -> list[Any]:
        """The command's words and its inputs, with no `--out`."""
        files = ["--landings", self.landings, "--sessions", self.sessions, "--records", self.records]
        return {
            "sessions collect": ["sessions", "collect", "--from", self.logs],
            "records collect": ["records", "collect", "--from", self.notes],
            "by-model": ["by-model", *files],
            "cost": ["cost", *files],
        }[command]

    def run(self, command: str, out: Path | None, **more: Any) -> w.Done:
        return run(*self.args(command), *([] if out is None else ["--out", out]), cwd=more.pop("cwd", self.root), **more)


def tree(folder: Path) -> list[str]:
    """Every file and folder under `folder`, with each file's size: what a refusal must leave as it was."""
    found = []
    for path in sorted(folder.rglob("*")):
        found.append(f"{path.relative_to(folder)}{'/' if path.is_dir() and not path.is_symlink() else f' {path.lstat().st_size}'}")
    return found
