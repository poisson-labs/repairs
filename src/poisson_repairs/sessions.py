"""`poisson-repairs sessions collect`: one line per Claude Code session, read from its logs.

A line holds what a session cost and when it ran: the tokens of each model, the times of its
first and last turn, how long it was active and how long it waited, its pull request links and
its cost record. It holds nothing a person or a model wrote.

The collector asks every log record for its `type`, and then only for the keys `READ_KEYS`
lists for that type, each by name. It never walks a record's keys and never reads a prompt, a
message, thinking text, a tool's input or result, a title, an attachment, a file snapshot, a
working folder, a git branch or an account id. A project folder's name is never written.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from typing import Any

from ._local import (
    MODEL_ID,
    SESSION_ID,
    SESSIONS_SCHEMA,
    SLUG,
    Refused,
    check_out,
    default_path,
    dumps,
    guarded,
    whole,
    write_whole,
)
from ._saved import say_done

#: The keys read of a log record, by its `type`. `a.b` is key `b` of the object at `a`, `[]` is
#: each item of a list and `*` is each key of an object. A record of any other type is counted
#: and nothing else of it is read.
READ_KEYS: dict[str, tuple[str, ...]] = {
    "*": ("type",),
    "user": ("timestamp", "uuid", "isMeta", "message.content[].type"),
    "assistant": (
        "timestamp",
        "uuid",
        "effort",
        "message.id",
        "message.model",
        "message.usage.input_tokens",
        "message.usage.output_tokens",
        "message.usage.cache_read_input_tokens",
        "message.usage.cache_creation_input_tokens",
        "message.content[].type",
    ),
    "pr-link": ("prRepository", "prNumber"),
    "cost-state": ("totalCostUSD", "hasUnknownModelCost", "modelUsage.*.outputTokens"),
}

DEFAULT_FROM = os.path.join("~", ".claude", "projects")
NO_FOLDER = "the logs folder given to --from was not found."

#: A gap of at most this long between two turn records is time the session was active.
ACTIVE_GAP_US = 300 * 1_000_000

#: The four token counts of a message: the key in the log, and the key in a line.
_COUNTS = (
    ("input_tokens", "input"),
    ("output_tokens", "output"),
    ("cache_read_input_tokens", "cache_read"),
    ("cache_creation_input_tokens", "cache_write"),
)
_TIME = re.compile(
    r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,9}))?(Z|[+-]\d{2}:\d{2})"
)
_EPOCH = dt.datetime(1970, 1, 1, tzinfo=dt.UTC)
_MICROSECOND = dt.timedelta(microseconds=1)

Models = dict[str, dict[str, int]]


def _instant(value: Any) -> int | None:
    """A log time as microseconds in UTC, or None when it is not one."""
    if not isinstance(value, str):
        return None
    found = _TIME.fullmatch(value)
    if found is None:
        return None
    year, month, day, hour, minute, second = (int(found.group(n)) for n in range(1, 7))
    fraction = int((found.group(7) or "0").ljust(6, "0")[:6])
    zone = found.group(8)
    offset = dt.timedelta(0)
    if zone != "Z":
        offset = dt.timedelta(hours=int(zone[1:3]), minutes=int(zone[4:6]))
        offset = -offset if zone[0] == "-" else offset
    try:
        when = dt.datetime(
            year, month, day, hour, minute, second, fraction, tzinfo=dt.timezone(offset)
        )
        return (when - _EPOCH) // _MICROSECOND
    except (ValueError, OverflowError):
        return None


def _stamp(instant: int) -> str:
    """`YYYY-MM-DDTHH:MM:SS.mmmZ`, in UTC."""
    when = _EPOCH + dt.timedelta(microseconds=instant)
    return when.strftime("%Y-%m-%dT%H:%M:%S") + f".{when.microsecond // 1000:03d}Z"


def _blocks(message: Any, kind: str) -> int:
    """How many content blocks of this message have the type `kind`. Of the content only one
    thing is asked besides each block's type: whether it is a list."""
    if not isinstance(message, Mapping):
        return 0
    content = message.get("content")
    if not isinstance(content, list):
        return 0
    return sum(1 for block in content if isinstance(block, Mapping) and block.get("type") == kind)


class _File:
    """What one log file adds: its messages by model, its tool calls and what was passed over.
    The session file adds its turns, effort, links and cost record as well."""

    def __init__(self, *, session_file: bool) -> None:
        self.session_file = session_file
        self.messages: dict[object, tuple[str, list[int]]] = {}
        self.tool_calls = 0
        self.skipped = 0
        self.turns: list[tuple[int, int, bool]] = []
        self.effort: set[str] = set()
        self.pulls: set[tuple[str, int]] = set()
        self.cost: tuple[Any, Any, Any] | None = None

    def read(self, records: Iterable[Mapping[str, Any]]) -> None:
        for line, record in enumerate(records):
            kind = record.get("type")
            if kind == "assistant":
                self._assistant(record, line)
            elif kind == "user":
                self._user(record, line)
            elif kind == "pr-link":
                self._link(record)
            elif kind == "cost-state":
                self._cost(record)
            else:
                self.skipped += 1

    def _assistant(self, record: Mapping[str, Any], line: int) -> None:
        message = record.get("message")
        if not isinstance(message, Mapping):
            self.skipped += 1
            return
        model = message.get("model")
        if not isinstance(model, str) or MODEL_ID.fullmatch(model) is None:
            self.skipped += 1
            return
        usage = message.get("usage")
        counts = [whole(usage.get(key)) if isinstance(usage, Mapping) else 0 for key, _ in _COUNTS]
        ident = message.get("id")
        # One message is written as several records, one per content block, each with the
        # message's id. A record with no id is a message of its own.
        key: object = (model, ident) if isinstance(ident, str) else len(self.messages)
        held = self.messages.get(key)
        if held is None:
            self.messages[key] = (model, counts)
        else:
            held[1][:] = [max(a, b) for a, b in zip(held[1], counts, strict=True)]
        self.tool_calls += _blocks(message, "tool_use")
        if self.session_file:
            effort = record.get("effort")
            if isinstance(effort, str):
                self.effort.add(effort)
            self._turn(record, line, person=False)

    def _user(self, record: Mapping[str, Any], line: int) -> None:
        if not self.session_file:
            return
        person = record.get("isMeta") is not True
        if person and _blocks(record.get("message"), "tool_result"):
            person = False
        self._turn(record, line, person=person)

    def _turn(self, record: Mapping[str, Any], line: int, *, person: bool) -> None:
        instant = _instant(record.get("timestamp"))
        if instant is not None:
            self.turns.append((instant, line, person))

    def _link(self, record: Mapping[str, Any]) -> None:
        if not self.session_file:
            return
        repo, number = record.get("prRepository"), record.get("prNumber")
        if isinstance(repo, str) and SLUG.fullmatch(repo) and type(number) is int and number > 0:
            self.pulls.add((repo, number))

    def _cost(self, record: Mapping[str, Any]) -> None:
        if self.session_file:
            self.cost = (
                record.get("totalCostUSD"),
                record.get("hasUnknownModelCost"),
                record.get("modelUsage"),
            )

    def models(self) -> Models:
        found: Models = {}
        for model, counts in self.messages.values():
            row = found.setdefault(model, {"messages": 0, **{name: 0 for _, name in _COUNTS}})
            row["messages"] += 1
            for (_, name), count in zip(_COUNTS, counts, strict=True):
                row[name] += count
        return found


def _added(*parts: Models) -> Models:
    total: Models = {}
    for part in parts:
        for model, row in part.items():
            held = total.setdefault(model, dict.fromkeys(row, 0))
            for name, count in row.items():
                held[name] += count
    return total


def _times(turns: list[tuple[int, int, bool]]) -> dict[str, Any]:
    """`first`, `last`, the active time and the two kinds of long gap, from the turn records
    in order of (time, line): the file's own order steps back in places."""
    ordered = sorted(turns)
    active = 0
    waits, others = [0, 0], [0, 0]
    for (before, _, _), (after, _, person) in zip(ordered, ordered[1:], strict=False):
        gap = after - before
        if gap <= ACTIVE_GAP_US:
            active += gap
        else:
            long = waits if person else others
            long[0] += 1
            long[1] += gap
    return {
        "first": _stamp(ordered[0][0]) if ordered else None,
        "last": _stamp(ordered[-1][0]) if ordered else None,
        "active_s": active // 1_000_000,
        "waits": {"count": waits[0], "total_s": waits[1] // 1_000_000},
        "other_gaps": {"count": others[0], "total_s": others[1] // 1_000_000},
    }


def _cost(cost: tuple[Any, Any, Any] | None, models: Models) -> tuple[Any, str | None]:
    """`cost_usd` and `cost_covers` of the last cost record."""
    if cost is None:
        return None, None
    total, unknown, usage = cost
    if type(total) not in (int, float) or not 0 <= total < float("inf"):
        return None, None
    covers = unknown is not True
    for model, row in models.items():
        held = usage.get(model) if isinstance(usage, Mapping) else None
        if not isinstance(held, Mapping) or row["output"] > whole(held.get("outputTokens")):
            covers = False
    return total, "all" if covers else "part"


def summarize(
    records: Iterable[Mapping[str, Any]],
    *,
    session: str,
    subagents: Sequence[Iterable[Mapping[str, Any]]],
) -> dict[str, Any]:
    """The line of one session: `records` are the parsed records of its session file, in file
    order, and `subagents` holds the same for each of its subagent files.

    Only the keys of `READ_KEYS` are asked of a record, each by name. `bad_lines` is 0 here:
    a line that is not a JSON object never becomes a record, so the command counts those. So
    does it leave out the records an earlier session file already held."""
    main = _File(session_file=True)
    main.read(records)
    below = [_File(session_file=False) for _ in subagents]
    for part, rows in zip(below, subagents, strict=True):
        part.read(rows)

    own = main.models()
    under = _added(*(part.models() for part in below))
    models = _added(own, under)
    ranked = sorted(own, key=lambda model: (-own[model]["output"], -own[model]["messages"], model))
    cost_usd, cost_covers = _cost(main.cost, models)
    return {
        "schema": SESSIONS_SCHEMA,
        "session": session,
        **_times(main.turns),
        "models": models,
        "subagent_models": under,
        "main_model": ranked[0] if ranked else None,
        "effort": sorted(main.effort),
        "tool_calls": main.tool_calls + sum(part.tool_calls for part in below),
        "subagents": len(below),
        "cost_usd": cost_usd,
        "cost_covers": cost_covers,
        "pulls": [
            {"repo": repo, "number": number}
            for repo, number in sorted(
                main.pulls, key=lambda pull: (pull[0].lower(), pull[1], pull[0])
            )
        ],
        "skipped_records": main.skipped + sum(part.skipped for part in below),
        "bad_lines": 0,
    }


# --- the command ----------------------------------------------------------------------------------


class _Counts:
    def __init__(self) -> None:
        self.bad_lines = 0
        self.copied = 0


def _objects(path: str, counts: _Counts | None) -> Iterator[dict[str, Any]]:
    """The records of one log file. A line that is not one JSON object is counted, never shown."""
    with open(path, "rb") as file:
        for line in file:
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except (ValueError, RecursionError):
                record = None
            if isinstance(record, dict):
                yield record
            elif counts is not None:
                counts.bad_lines += 1


def _is_turn(record: Mapping[str, Any]) -> bool:
    return record.get("type") in ("user", "assistant")


def _start(path: str) -> int | None:
    """The earliest time among a session file's `user` and `assistant` records."""
    times = (
        _instant(record.get("timestamp")) for record in _objects(path, None) if _is_turn(record)
    )
    return min((time for time in times if time is not None), default=None)


def _fresh(
    path: str, counts: _Counts, earlier: set[str], own: set[str]
) -> Iterator[dict[str, Any]]:
    """A session file's records without those an earlier session file already held: a session
    resumed or forked into a new file carries copies of the older one's records."""
    for record in _objects(path, counts):
        if _is_turn(record):
            ident = record.get("uuid")
            if isinstance(ident, str):
                if ident in earlier:
                    counts.copied += 1
                    continue
                own.add(ident)
        yield record


def _names(folder: str, *, folders: bool) -> list[str]:
    """The names of the folders, or of the files, directly in `folder`, in text order."""
    try:
        with os.scandir(folder) as entries:
            return sorted(
                entry.name for entry in entries if (entry.is_dir() if folders else entry.is_file())
            )
    except (FileNotFoundError, NotADirectoryError):
        return []


def _session_files(source: str) -> list[tuple[str, str, list[str]]]:
    """Every session file under `source`, as (session id, its path, its subagent files' paths).
    A session file is `<project folder>/<session id>.jsonl`; a subagent file is
    `<project folder>/<session id>/subagents/<any name>.jsonl`. No other file is opened."""
    found = []
    for project in _names(source, folders=True):
        home = os.path.join(source, project)
        for name in _names(home, folders=False):
            session = name[: -len(".jsonl")]
            if not name.endswith(".jsonl") or SESSION_ID.fullmatch(session) is None:
                continue
            below = os.path.join(home, session, "subagents")
            subagents = [
                os.path.join(below, one)
                for one in _names(below, folders=False)
                if one.endswith(".jsonl")
            ]
            found.append((session, os.path.join(home, name), subagents))
    return found


def collect(source: str) -> list[dict[str, Any]]:
    """The lines of every session under the logs folder `source`, sorted by session."""
    files = _session_files(source)
    starts = [_start(path) for _, path, _ in files]
    order = sorted(
        range(len(files)),
        key=lambda n: (starts[n] is None, starts[n] or 0, files[n][0], n),
    )
    lines: list[tuple[str, int, dict[str, Any]]] = []
    earlier: set[str] = set()
    for place in order:
        session, path, subagents = files[place]
        counts = _Counts()
        own: set[str] = set()
        line = summarize(
            _fresh(path, counts, earlier, own),
            session=session,
            subagents=[_objects(one, counts) for one in subagents],
        )
        earlier |= own
        line["skipped_records"] += counts.copied
        line["bad_lines"] = counts.bad_lines
        lines.append((session, place, line))
    return [line for _, _, line in sorted(lines, key=lambda held: held[:2])]


def run(*, source: str | None, out: str | None) -> int:
    """The command. Returns the exit code: 0 done, 1 refused."""
    return guarded(lambda: _run(source, out))


def _run(source: str | None, out: str | None) -> int:
    target = check_out(
        out if out is not None else default_path("sessions.jsonl"), default=out is None
    )
    folder = source if source is not None else os.path.expanduser(DEFAULT_FROM)
    if not os.path.isdir(folder):
        raise Refused(NO_FOLDER)
    lines = collect(folder)
    write_whole(target, "".join(dumps(line) + "\n" for line in lines).encode("ascii"))
    skipped = sum(line["skipped_records"] for line in lines)
    bad = sum(line["bad_lines"] for line in lines)
    say_done(
        f"{len(lines)} session{'' if len(lines) == 1 else 's'} written; "
        f"{skipped} record{'' if skipped == 1 else 's'} passed over, "
        f"{bad} line{'' if bad == 1 else 's'} that could not be read.\n"
    )
    return 0
