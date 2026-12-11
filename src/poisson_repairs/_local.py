"""What the four local commands share: where an output may go, how it is written, how the
sessions file, the records file and the landings document are read, and what a refusal says.

Their outputs hold the model, token counts and session times of a person's own machine, so none
may be written inside a git checkout. Nothing here runs a program, and nothing here loads a
network module or Poisson Prove.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections.abc import Callable
from typing import Any

PROG = "poisson-repairs"

SESSIONS_SCHEMA = "poisson-repairs.sessions/1"
RECORDS_SCHEMA = "poisson-repairs.records/1"

#: A model id, as the logs and the session records write one.
MODEL_ID = re.compile(r"[a-z0-9][a-z0-9._-]*")
#: A session id: a UUID in lower case.
SESSION_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
#: One part of a repo's slug, in GitHub's characters.
NAME = r"[A-Za-z0-9_.-]+"
SLUG = re.compile(rf"{NAME}/{NAME}")

IN_CHECKOUT = (
    "the output path is inside a git checkout, and this file stays out of repositories; "
    "pass --out a path outside any checkout."
)
DEFAULT_IN_CHECKOUT = (
    "the default output path is inside a git checkout (the home folder is one), and this file "
    "stays out of repositories; pass --out a path outside it."
)
OUT_IS_FOLDER = "the output path is a folder; pass --out the path of a file."
NO_LANDINGS = "the landings document was not found; write one with `poisson-repairs collect`."
BAD_LANDINGS = "the landings document could not be read as poisson-graph.landings/1."
NO_SESSIONS = (
    "the sessions file was not found; write one with `poisson-repairs sessions collect`, or "
    "pass --sessions."
)
NO_RECORDS = (
    "the records file was not found; write one with `poisson-repairs records collect`, or "
    "pass --records."
)
BAD_SESSIONS = f"the sessions file holds a line that is not a {SESSIONS_SCHEMA} line."
BAD_RECORDS = f"the records file holds a line that is not a {RECORDS_SCHEMA} line."


class Refused(Exception):
    """A local command will not go on. Its text is one sentence, and names no path."""


def guarded(run: Callable[[], int]) -> int:
    """Run a command's body. A refusal is one line on standard error and exit code 1."""
    try:
        return run()
    except Refused as refusal:
        sys.stderr.write(f"{PROG}: {refusal}\n")
        sys.stderr.flush()
        return 1


def say(text: str) -> None:
    sys.stdout.write(text)
    sys.stdout.flush()


def default_path(name: str) -> str:
    """Where a collector writes, and the two reports read, when no path is given."""
    return os.path.join(os.path.expanduser("~"), ".poisson", "repairs", name)


# --- where an output may go -----------------------------------------------------------------------


def _is_repository(folder: str) -> bool:
    """Whether `folder` is the top of a checkout or a linked worktree (an entry named `.git`,
    a folder or a file), or a bare repository (`HEAD`, `objects` and `refs` together)."""
    if os.path.lexists(os.path.join(folder, ".git")):
        return True
    return all(os.path.lexists(os.path.join(folder, name)) for name in ("HEAD", "objects", "refs"))


def in_checkout(target: str) -> bool:
    """Whether the absolute path `target` is inside a git checkout. Nothing is created and no
    program is run.

    The nearest folder that exists (`target` itself when it is one) is resolved, so a symlink is
    followed. The answer is yes when that folder or any folder above it is a checkout, a linked
    worktree or a bare repository, or when any part of the resolved path is named `.git`."""
    folder, missing = target, []
    while not os.path.isdir(folder):
        above = os.path.dirname(folder)
        if above == folder:
            break
        missing.append(os.path.basename(folder))
        folder = above
    resolved = os.path.realpath(folder)
    parts = [part for part in resolved.replace("\\", "/").split("/") if part] + missing
    if any(part.casefold() == ".git" for part in parts):
        return True
    here = resolved
    while True:
        if _is_repository(here):
            return True
        above = os.path.dirname(here)
        if above == here:
            return False
        here = above


def check_out(path: str, *, default: bool = False) -> str:
    """The absolute path an output is written to, or `Refused` when it names a folder or is
    inside a git checkout (`in_checkout`). Nothing is created and no program is run."""
    target = os.path.abspath(path)
    if os.path.isdir(target):
        raise Refused(OUT_IS_FOLDER)
    if in_checkout(target):
        raise Refused(DEFAULT_IN_CHECKOUT if default else IN_CHECKOUT)
    return target


# --- writing --------------------------------------------------------------------------------------


def dumps(value: Any) -> str:
    """One JSON value as these commands write it: sorted keys, ASCII, and never a NaN or an
    infinity, which no rule here produces and no JSON reader accepts."""
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False)


def write_whole(target: str, data: bytes) -> None:
    """Write `data` to `target` whole: to a temporary file in the same folder, renamed over the
    target, so a failed run leaves the earlier file and no temporary one. Missing folders are
    made. The file is readable by its owner only."""
    folder = os.path.dirname(target)
    os.makedirs(folder, exist_ok=True)
    temporary = os.path.join(folder, f".{os.path.basename(target)}.{os.getpid()}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    handle = os.open(temporary, flags, 0o600)
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, target)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


# --- reading --------------------------------------------------------------------------------------


def _read(path: str, missing: str) -> bytes:
    try:
        with open(path, "rb") as file:
            return file.read()
    except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
        raise Refused(missing) from None


def read_lines(path: str, *, schema: str, missing: str, bad: str) -> list[dict[str, Any]]:
    """The lines of a sessions or records file: each one JSON object of `schema`. A line that
    is anything else refuses the run, and nothing of the line is shown."""
    rows: list[dict[str, Any]] = []
    for line in _read(path, missing).split(b"\n"):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except (ValueError, RecursionError):
            raise Refused(bad) from None
        if not isinstance(row, dict) or row.get("schema") != schema:
            raise Refused(bad)
        rows.append(row)
    return rows


def read_sessions(path: str) -> list[dict[str, Any]]:
    return read_lines(path, schema=SESSIONS_SCHEMA, missing=NO_SESSIONS, bad=BAD_SESSIONS)


def read_records(path: str) -> list[dict[str, Any]]:
    return read_lines(path, schema=RECORDS_SCHEMA, missing=NO_RECORDS, bad=BAD_RECORDS)


def read_landings(path: str) -> Any:
    """The landings document at `path`, read by Poisson Graph's own reader."""
    import poisson_graph
    from poisson_graph import defects

    data = _read(path, NO_LANDINGS)
    try:
        return defects.from_json(data.decode("ascii").rstrip("\n"))
    except (UnicodeDecodeError, defects.InvalidLanding, poisson_graph.NewerFormat):
        raise Refused(BAD_LANDINGS) from None


def repo_name(slug: str) -> str:
    """A repo's name without its owner: the owner may be a person's account."""
    return slug.rpartition("/")[2]


def whole(value: Any) -> int:
    """A count: `value` when it is a whole number of 0 or more, else 0. A bool, a fraction, a
    NaN, an infinity, a negative number and a text are all 0."""
    return value if type(value) is int and value >= 0 else 0
