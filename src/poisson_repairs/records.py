"""`poisson-repairs records collect`: one line per session record, read from its front matter.

A session record is a `.md` file that opens with front matter: the lines between a first line
`---` and the next line `---`. Each of the seventeen fields read has one of three results: its
value in the field's own form, null when it is absent or blank, or the text `unreadable` when
it is there and not in its form.

Nothing below the front matter is read, no file a `prompt` or `spec` value names is opened, and
the fields `account` and `branch`, which can name a person, are never read. The command prints
counts, never a value.
"""

from __future__ import annotations

import datetime as dt
import os
import re
from collections.abc import Iterator
from typing import Any

from ._local import (
    MODEL_ID,
    NAME,
    RECORDS_SCHEMA,
    SESSION_ID,
    Refused,
    check_out,
    default_path,
    dumps,
    guarded,
    write_whole,
)
from ._saved import say_done

#: The fields read, in the order a line's counts are printed. No other field is read.
FIELDS = (
    "session",
    "kind",
    "repo",
    "model",
    "effort",
    "claude_session",
    "started",
    "ended",
    "wait_minutes",
    "pr",
    "repairs",
    "build_of",
    "merged",
    "caught",
    "release",
    "prompt",
    "spec",
)
#: What a session was for. A rate by model is compared within one of these.
KINDS = ("spec", "tests", "build", "release", "fix", "review", "docs", "run")
UNREADABLE = "unreadable"
#: The user's own words: any text is in form, so none of these is ever unreadable.
_TEXTS = ("session", "prompt", "spec")

NO_FOLDER = "the records folder given to --from was not found."

_KEY = re.compile(r"[a-z_]+")
_REPO = re.compile(rf"{NAME}(?:/{NAME})?")
_EFFORT = re.compile(r"[a-z]+")
_SESSION = re.compile(rf"(?<![0-9A-Za-z-]){SESSION_ID.pattern}(?![0-9A-Za-z-])")
_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}")
_WHOLE = re.compile(r"[0-9]+")
_REF = re.compile(rf"(?:({NAME}(?:/{NAME})?))?#([1-9][0-9]*)")
_PULL = re.compile(rf"https://github\.com/({NAME}/{NAME})/pull/([1-9][0-9]*)")
_MERGED = re.compile(r"[0-9A-Fa-f]{7,40}")
_CAUGHT = re.compile(r"([0-9]+)(?:[\s(].*)?", re.DOTALL)
_RELEASE = re.compile(r"v?([0-9]+(?:\.[0-9]+)*[0-9A-Za-z.+-]*)")
_ABSOLUTE = re.compile(r"[/~]|[A-Za-z]:")


def front_matter(lines: Iterator[str]) -> dict[str, str] | None:
    """The fields of a record's front matter that are read, or None when the text does not
    open with one. Reading stops at the line that closes it.

    A line is `key: value`, with `key` of lower-case letters and underscores; the value is the
    rest, with surrounding whitespace and one pair of surrounding quotes removed. Any other
    line is ignored. The value of a field that is not read is never looked at."""
    if next(lines, "").rstrip("\r\n") != "---":
        return None
    found: dict[str, str] = {}
    for line in lines:
        line = line.rstrip("\r\n")
        if line == "---":
            return found
        colon = line.find(":")
        key = line[:colon] if colon > 0 else ""
        if key not in FIELDS or _KEY.fullmatch(key) is None:
            continue
        value = line[colon + 1 :].strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        found[key] = value
    return None  # never closed


def _refs(value: str, repo: Any) -> Any:
    """Pull request refs separated by commas: `#N`, `name#N`, `owner/name#N` or a pull
    request's GitHub address. `#N` takes the record's own repo, and needs one."""
    refs = []
    for part in value.split(","):
        part = part.strip()
        found = _REF.fullmatch(part) or _PULL.fullmatch(part)
        if found is None:
            return UNREADABLE
        named = found.group(1)
        if named is None:
            if repo is None or repo == UNREADABLE:
                return UNREADABLE
            named = repo
        refs.append({"repo": named, "number": int(found.group(2))})
    return refs


def _path(value: str) -> str | None:
    """A prompt or a spec: an absolute path is cut to its last part, so no folder of the
    user's machine is kept."""
    if value == "none":
        return None
    if _ABSOLUTE.match(value) is None:
        return value
    return re.split(r"[/\\]", value.rstrip("/\\"))[-1] or None


def _time(value: str) -> str:
    if _TIME.fullmatch(value) is None:
        return UNREADABLE
    try:
        dt.datetime.strptime(value, "%Y-%m-%d %H:%M")
    except ValueError:
        return UNREADABLE
    return value


def _field(name: str, value: str, repo: Any) -> Any:
    """The result of one field that is there and not blank."""
    if name == "session":
        return value
    if name in ("prompt", "spec"):
        return _path(value)
    if name == "kind":
        return value if value in KINDS else UNREADABLE
    if name == "repo":
        if value in ("vault only", "none"):
            return None
        return value if _REPO.fullmatch(value) else UNREADABLE
    if name == "model":
        return value if MODEL_ID.fullmatch(value) else UNREADABLE
    if name == "effort":
        return value if _EFFORT.fullmatch(value) else UNREADABLE
    if name == "claude_session":
        found = set(_SESSION.findall(value))
        return found.pop() if len(found) == 1 else UNREADABLE
    if name in ("started", "ended"):
        return _time(value)
    if name == "wait_minutes":
        return int(value) if _WHOLE.fullmatch(value) else UNREADABLE
    if name in ("pr", "repairs"):
        return [] if value == "none" else _refs(value, repo)
    if name == "build_of":
        return _refs(value, repo)
    if name == "merged":
        return value.lower() if _MERGED.fullmatch(value) else UNREADABLE
    if name == "caught":
        found_number = _CAUGHT.fullmatch(value)
        return int(found_number.group(1)) if found_number else UNREADABLE
    found_version = _RELEASE.fullmatch(value)  # release
    return found_version.group(1) if found_version else UNREADABLE


def read_record(fields: dict[str, str]) -> dict[str, Any]:
    """The line of one record, from the fields of its front matter."""
    line: dict[str, Any] = {"schema": RECORDS_SCHEMA}
    repo = _field("repo", fields["repo"], None) if fields.get("repo") else None
    for name in FIELDS:
        value = fields.get(name, "")
        line[name] = _field(name, value, repo) if value else None
    line["unreadable"] = sorted(
        name for name in FIELDS if name not in _TEXTS and line[name] == UNREADABLE
    )
    return line


def _record_files(source: str) -> list[tuple[str, str]]:
    """Every `.md` file in `source` and its subfolders, as (its path from `source` with `/`
    between the parts, its path), in the text order of the first."""
    found = []
    for folder, _, names in os.walk(source):
        for name in names:
            if name.endswith(".md"):
                path = os.path.join(folder, name)
                found.append((os.path.relpath(path, source).replace(os.sep, "/"), path))
    return sorted(found)


def collect(source: str) -> tuple[list[dict[str, Any]], int]:
    """The lines of every session record under `source`, and how many `.md` files had no
    front matter and were passed over."""
    lines, passed_over = [], 0
    for _, path in _record_files(source):
        with open(path, encoding="utf-8-sig", errors="replace", newline="\n") as file:
            fields = front_matter(iter(file))
        if fields is None:
            passed_over += 1
        else:
            lines.append(read_record(fields))
    return lines, passed_over


def run(*, source: str, out: str | None) -> int:
    """The command. Returns the exit code: 0 done, 1 refused."""
    return guarded(lambda: _run(source, out))


def _run(source: str, out: str | None) -> int:
    target = check_out(
        out if out is not None else default_path("records.jsonl"), default=out is None
    )
    if not os.path.isdir(source):
        raise Refused(NO_FOLDER)
    lines, passed_over = collect(source)
    write_whole(target, "".join(dumps(line) + "\n" for line in lines).encode("ascii"))
    text = (
        f"{len(lines)} record{'' if len(lines) == 1 else 's'} written; "
        f"{passed_over} file{'' if passed_over == 1 else 's'} with no front matter passed over.\n"
    )
    counts = {name: sum(1 for line in lines if name in line["unreadable"]) for name in FIELDS}
    for name, count in counts.items():
        if count:
            text += f"{name}: unreadable in {count}\n"
    say_done(text)
    return 0
