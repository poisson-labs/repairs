"""The files a repository keeps for the report: the `[report]` and `[[process_change]]` tables
of `.poisson/repairs.toml`, and the two files of pairs."""

from __future__ import annotations

import datetime as dt
import json
import tomllib
from typing import Any

from poisson_repairs.collect._records import is_id

from ._records import (
    BASELINE,
    CONFIG,
    DEFAULT_MIN_LINES,
    DEFAULT_WINDOW_DAYS,
    PAIR_KINDS,
    ProcessChange,
    ReportError,
    Settings,
    pairs_file,
    pairs_line,
)

WINDOW_MAX = 3650
MIN_LINES_MAX = 1_000_000
NAME_MAX = 80
CHANGES_MAX = 50

#: The largest pairs file read: one mebibyte.
PAIRS_MAX = 1024 * 1024

_REPORT_KEYS = {"window_days": WINDOW_MAX, "min_lines": MIN_LINES_MAX}
_CHANGE_KEYS = ("name", "at")


def _config() -> ReportError:
    return ReportError(CONFIG, reason="config")


def load_settings(text: str | bytes | None) -> Settings:
    """The `Settings` a settings file's text or bytes gives; None, for no file, gives the
    defaults. Only `[report]` and `[[process_change]]` are read; every other table is left to
    the module that owns it."""
    if text is None:
        return Settings(
            window_days=DEFAULT_WINDOW_DAYS, min_lines=DEFAULT_MIN_LINES, process_changes=()
        )
    if isinstance(text, bytes):
        try:
            text = text.decode("utf-8")
        except UnicodeDecodeError:
            raise _config() from None
    if not isinstance(text, str):
        raise TypeError("text is not a text, bytes or None")
    try:
        data: dict[str, Any] = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, ValueError, RecursionError):
        raise _config() from None

    chosen = {"window_days": DEFAULT_WINDOW_DAYS, "min_lines": DEFAULT_MIN_LINES}
    if "report" in data:
        table = data["report"]
        if not isinstance(table, dict):
            raise _config()
        for key, value in table.items():
            if key not in _REPORT_KEYS:
                raise _config()
            if type(value) is not int or not 1 <= value <= _REPORT_KEYS[key]:
                raise _config()
            chosen[key] = value

    changes: list[ProcessChange] = []
    if "process_change" in data:
        tables = data["process_change"]
        if not isinstance(tables, list) or len(tables) > CHANGES_MAX:
            raise _config()
        names: set[str] = set()
        for table in tables:
            if not isinstance(table, dict) or sorted(table) != sorted(_CHANGE_KEYS):
                raise _config()
            name, at = table["name"], _utc(table["at"])
            if not _is_change_name(name) or name in names:
                raise _config()
            if changes and at <= changes[-1].at:
                raise _config()
            names.add(name)
            changes.append(ProcessChange(name=name, at=at))
    return Settings(
        window_days=chosen["window_days"],
        min_lines=chosen["min_lines"],
        process_changes=tuple(changes),
    )


def _is_change_name(name: object) -> bool:
    """1 to 80 printable characters with no space at either end, and not the baseline's name."""
    return (
        isinstance(name, str)
        and 1 <= len(name) <= NAME_MAX
        and name.isprintable()
        and name == name.strip()
        and name != BASELINE
    )


def _utc(value: object) -> dt.datetime:
    """A TOML date-time with an offset, in UTC. A date-time without one, a date, a time and
    anything else are refused."""
    if type(value) is not dt.datetime or value.utcoffset() is None:
        raise _config()
    try:
        return value.astimezone(dt.UTC)
    except (OverflowError, ValueError):
        raise _config() from None


def load_pairs(text: str | bytes | None, *, kind: str) -> tuple[tuple[str, str], ...]:
    """The (repairing id, repaired id) pairs of a pairs file's text or bytes, each once, in file
    order; None, for no file, gives none. `kind` is `"confirmed"` or `"suggestions"`: which file
    it is, and the reason a file that breaks the form is refused with."""
    if not isinstance(kind, str):
        raise TypeError("kind is not a text")
    if kind not in PAIR_KINDS:
        raise ValueError('kind is not "confirmed" or "suggestions"')
    if text is None:
        return ()
    if isinstance(text, str):
        try:
            data = text.encode("utf-8")
        except UnicodeEncodeError:
            raise ReportError(pairs_file(kind), reason=kind) from None
    elif isinstance(text, bytes):
        data = text
    else:
        raise TypeError("text is not a text, bytes or None")
    if len(data) > PAIRS_MAX:
        raise ReportError(pairs_file(kind), reason=kind)
    try:
        whole = data.decode("utf-8")
    except UnicodeDecodeError:
        raise ReportError(pairs_file(kind), reason=kind) from None
    if whole == "":
        return ()
    if not whole.endswith("\n"):
        raise ReportError(pairs_file(kind), reason=kind)

    pairs: dict[tuple[str, str], None] = {}
    for number, row in enumerate(whole[:-1].split("\n"), start=1):
        pair = _pair(row)
        if pair is None:
            raise ReportError(pairs_line(kind, number), reason=kind)
        pairs[pair] = None
    return tuple(pairs)


def once(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """A JSON object as a dict, for `json.loads`. One that gives a key twice is no value: which
    of the two counts would depend on the reader."""
    made = dict(pairs)
    if len(made) != len(pairs):
        raise ValueError("a key is given twice")
    return made


def _pair(row: str) -> tuple[str, str] | None:
    try:
        value = json.loads(row, object_pairs_hook=once)
    except (ValueError, RecursionError):
        return None
    if not isinstance(value, dict) or sorted(value) != ["from", "to"]:
        return None
    repairing, repaired = value["from"], value["to"]
    if not is_id(repairing) or not is_id(repaired):
        return None
    return repairing, repaired
