"""The dashboard: one HTML page drawn from a results file, and from a by-model and a cost
document when they are given.

The page computes no interval and calls no statistics: every rate, bound and p-value on it is a
number a results line or a document already holds. It has no script and loads nothing, and the
same inputs give the same bytes. A page drawn from a by-model or a cost document holds model
data, says so in its first line and is never written inside a git checkout.

Importing this module loads no network module and not Poisson Prove, and nothing here runs a
program. `write` is the only function that opens a file.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import html
import json
import os
import re
import sys
from collections.abc import Callable, Iterable, Sequence
from typing import Any

from poisson_graph.defects import BASES, CLASSES, UNRESOLVED_REASONS

from poisson_repairs import _local
from poisson_repairs._saved import say_done
from poisson_repairs.report import WORDS
from poisson_repairs.report._render import (
    ANY_REPAIR,
    CURVE_DAYS,
    FIRST_RATE,
    HINDSIGHT,
    NEEDS_THE_LINE,
    NO_CURVE_INTERVAL,
    NO_DAY,
    NO_LABELED_NUMBER,
    NO_MATURED_SIDE,
    NO_PULL_REQUEST,
    NO_RATE,
    NO_RESULTS_FILE,
    NOT_CATCHABLE,
    NOT_COMPARED,
    NOT_INDEPENDENT,
    NOT_READ,
    RULE_LIMITS,
    TOO_YOUNG,
    any_repair_line,
    days_of,
    first_day,
    rate_line,
    share,
)

__all__ = [
    "DASHBOARD_REASONS",
    "PRIVATE_LINE",
    "DashboardError",
    "Results",
    "Written",
    "load_private",
    "load_results",
    "render",
    "write",
]

DASHBOARD_REASONS: tuple[str, ...] = (
    "missing",
    "unreadable",
    "results",
    "newer_results",
    "empty",
    "several",
    "series",
    "kind",
    "private",
    "newer_private",
    "mismatch",
    "checkout",
    "out",
)

#: The first text of a page that holds a by-model or a cost document.
PRIVATE_LINE = "Private: holds model data"

Document = dict[str, Any]

# --- the sentences of a refusal -------------------------------------------------------------------

_MISSING = "The file given to {option} was not found."
_UNREADABLE = "The file given to {option} could not be opened."
_BAD_LINE = "The results file cannot be read at line {n}."
_NO_NEWLINE = "The results file does not end in a newline, so its last line is not whole."
_NEWER_LINE = (
    "Line {n} of the results file was written by a newer poisson-repairs; upgrade to read it."
)
_EMPTY = "The results file has no line for this repo and branch."
_EMPTY_FILE = (
    "The results file is empty: fetch the results branch and write the file from it again."
)
_SEVERAL = (
    "The results file holds more than one repo or branch; pass --repo and --branch. "
    "It holds: {pairs}."
)
_SEVERAL_BRANCHES = "The results file holds more than one branch; pass --branch. It holds: {pairs}."
_SERIES = "--repo must be owner/name and --branch a branch name."
_KIND = {
    "--from": "The file given to --from is not a results file.",
    "--private": "The file given to --private is not a by-model document.",
    "--cost": "The file given to --cost is not a cost document.",
}
_PRIVATE = "The file given to {option} cannot be read."
_NEWER_PRIVATE = (
    "The file given to {option} was written by a newer poisson-repairs; upgrade to read it."
)
_MISMATCH = "The file given to {option} is for another repo or branch."
_CHECKOUT = (
    "A private dashboard is not written inside a git checkout; pass --out a path outside it."
)
_OUT = "The dashboard could not be written; the folder given to --out must exist and be writable."
_OUT_IS_INPUT = "--out names a file that is also an input."

_WROTE = "Wrote the dashboard from {lines}.\n"
_WROTE_PRIVATE = (
    "Wrote the private dashboard from {lines}. It holds model data: keep it out of any repo.\n"
)


def _results_lines(count: int) -> str:
    return "1 results line" if count == 1 else f"{count} results lines"


# --- the page's own sentences ---------------------------------------------------------------------

_COUNTED_APART = (
    "Labeled, revert, confirmed and inferred repairs are counted apart; no number on this page "
    "adds two of them. The first section counts a change once, whether a Repairs line, a revert "
    "or a confirmed pair shows its repair."
)
_EACH_POINT = (
    "Each point is one results line, counted as of its own head. A line for a head that a "
    "rewritten history dropped stays in the file and on the charts."
)
_WINDOW_CHANGED = "The window changed where marked; rates on either side are not comparable."
_LIST_PRICES = (
    "Under a subscription this is what the tokens would have cost at list prices, not what "
    "was paid."
)
_NOT_A_BOUND = (
    "The range runs from the low rate's interval to the high rate's. It is not a bound on the "
    "true rate: the same-lines rule misses repairs it cannot see."
)
_INFERENCE_OFF = "The latest results line was computed with inference off."
_OBSERVATIONAL = (
    "Observational. Sessions were not assigned to models at random, so a difference between "
    "models may come from the work each was given."
)
_TAKEN_FROM_A_LOG = (
    "Where no session record names the build session, the one session whose log links the pull "
    "request is taken as its author; a session that only looked at it would be counted the same "
    "way."
)

# --- what a document may hold ---------------------------------------------------------------------

_RESULT = "result"
_BY_MODEL = "by-model"
_COST = "cost"
#: The option each kind of private document is given to.
_OPTION = {_BY_MODEL: "--private", _COST: "--cost"}
_OURS = ("poisson-repairs.", "poisson-graph.")
_GRAPH = "poisson-graph."
#: A private document is read whole into memory, so it has a size it may not pass.
_PRIVATE_LIMIT = 16 * 1024 * 1024

#: The words of a pair of models. The fourth is not the report's: a results line says `no
#: significant change`, a by-model document `no significant difference`.
_MODEL_WORDS = ("lower", "higher", "too small to tell", "no significant difference")
_TASK_TYPES = ("spec", "tests", "build", "release", "fix", "review", "docs", "run", "unknown")
_UNATTRIBUTED = (
    "no_pull_request",
    "no_session",
    "several_build_of",
    "several_sessions",
    "no_model",
)
_FAMILIES = ("labeled", "revert", "confirmed")
_HEADINGS = {"labeled": "Labeled repairs", "revert": "Reverts", "confirmed": "Confirmed links"}
_COUNTS = ("landings", "matured", "repaired_in_window")
_SESSION_COUNTS = (
    "sessions",
    "by_cost_record",
    "by_price_table",
    "partly_priced",
    "unpriced",
    "also_elsewhere",
)
_NO_NODE = "(none)"
_BASELINE = "baseline"

#: The largest number read: the largest the machine holds, since the page divides what it reads.
_LARGEST = sys.float_info.max

_ID = re.compile(r"[0-9a-f]{40}")
_PART = r"[A-Za-z0-9_.-]+"
_SLUG = re.compile(rf"{_PART}/{_PART}")
_REPO_NAME = re.compile(_PART)
_MODEL = re.compile(r"[a-z0-9][a-z0-9._-]*")
_TIME = re.compile(
    r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]{1,6}))?Z"
)


class DashboardError(Exception):
    """A run the dashboard refused. `reason` is one of `DASHBOARD_REASONS`; the text is fixed and
    varies only by a line number or an option's name, and for `several` by the repo and branch
    names to choose from. It holds nothing else of a file's contents and no path."""

    def __init__(self, sentence: str, *, reason: str) -> None:
        if reason not in DASHBOARD_REASONS:
            raise ValueError("reason is not one of DASHBOARD_REASONS")
        super().__init__(sentence)
        self.reason = reason


@dataclasses.dataclass(frozen=True, kw_only=True)
class Results:
    """One series of a results file: the repo's slug as its last line writes it, the measured
    branch, and its lines, each the parsed JSON object, in file order."""

    repo: str
    branch: str
    lines: tuple[Document, ...]


@dataclasses.dataclass(frozen=True, kw_only=True)
class Written:
    """What `write` did: the count of the series' lines, and whether the page is private."""

    lines: int
    private: bool


class _Bad(Exception):
    """A value that is not in its form. It never leaves this module."""


# --- reading one JSON value -----------------------------------------------------------------------


def _once(pairs: list[tuple[str, Any]]) -> Document:
    made = dict(pairs)
    if len(made) != len(pairs):
        raise _Bad
    return made


def _no_constant(name: str) -> Any:
    raise _Bad


def _parse(text: str) -> Any:
    """One JSON value, or `_Bad`: no key twice in one object, and no NaN or infinity, which
    Python's reader would otherwise take."""
    try:
        return json.loads(text, object_pairs_hook=_once, parse_constant=_no_constant)
    except (ValueError, RecursionError):
        raise _Bad from None


def _kind_of(value: Any) -> tuple[str, str] | None:
    """What a parsed object says it is: `("result", digits)`, `("by-model", digits)` or
    `("cost", digits)` for one of this reader's three documents at some version, `("other", "")`
    for any other document of these tools, or None when it does not say."""
    if type(value) is not dict:
        return None
    schema = value.get("schema")
    if type(schema) is str:
        for kind in (_RESULT, _BY_MODEL, _COST):
            match = re.fullmatch(rf"poisson-repairs\.{re.escape(kind)}/([0-9]+)", schema)
            if match:
                return kind, match.group(1)
        return ("other", "") if schema.startswith(_OURS) else None
    if "schema" not in value:
        form = value.get("format")
        if type(form) is str and form.startswith(_GRAPH):
            return "other", ""
    return None


def _newer(digits: str) -> bool:
    return digits.lstrip("0") not in ("", "1")


# --- the forms of a value -------------------------------------------------------------------------


def _object(value: Any) -> Document:
    if type(value) is not dict:
        raise _Bad
    return value


def _items(value: Any) -> list[Any]:
    if type(value) is not list:
        raise _Bad
    return value


def _of(holder: Document, key: str) -> Any:
    if key not in holder:
        raise _Bad
    return holder[key]


def _whole(value: Any, *, least: int = 0, most: int | None = None) -> int:
    if type(value) is not int or not least <= value <= (_LARGEST if most is None else most):
        raise _Bad
    return value


def _number(value: Any, *, least: float | None = None, most: float | None = None) -> float:
    if type(value) not in (int, float) or not -_LARGEST <= value <= _LARGEST:
        raise _Bad
    if (least is not None and value < least) or (most is not None and value > most):
        raise _Bad
    return float(value)


def _unit(value: Any) -> float:
    """A share, a bound, a level or a p-value."""
    return _number(value, least=0, most=1)


def _flag(value: Any) -> bool:
    if type(value) is not bool:
        raise _Bad
    return value


def _one_of(value: Any, allowed: Sequence[str]) -> str:
    if type(value) is not str or value not in allowed:
        raise _Bad
    return value


def _match(value: Any, form: re.Pattern[str]) -> str:
    if type(value) is not str or not form.fullmatch(value):
        raise _Bad
    return value


def _name(value: Any) -> str:
    """A branch, a tag, a node id or a version: 1 to 255 printable characters, none a space."""
    if type(value) is not str or not 1 <= len(value) <= 255:
        raise _Bad
    if not value.isprintable() or " " in value:
        raise _Bad
    return value


def _label(value: Any) -> str:
    """A period's name: 1 to 80 printable characters, no space at either end."""
    if type(value) is not str or not 1 <= len(value) <= 80:
        raise _Bad
    if not value.isprintable() or value[0] == " " or value[-1] == " ":
        raise _Bad
    return value


def _instant(text: str) -> dt.datetime:
    """A written time as an instant. Text order is not time order: a fraction sorts before the
    `Z` of the same whole second."""
    match = _TIME.fullmatch(text)
    if not match:
        raise _Bad
    year, month, day, hour, minute, second = (int(part) for part in match.groups()[:6])
    # A fraction of one to six digits, read as that fraction of a second: `.5` is 500000.
    micro = int((match.group(7) or "").ljust(6, "0"))
    try:
        return dt.datetime(year, month, day, hour, minute, second, micro, tzinfo=dt.UTC)
    except ValueError:
        raise _Bad from None


def _time(value: Any) -> str:
    if type(value) is not str:
        raise _Bad
    _instant(value)
    return value


def _or_null(value: Any, form: Callable[[Any], Any]) -> None:
    if value is not None:
        form(value)


def _versions(value: Any) -> None:
    held = _object(value)
    for key in ("poisson-repairs", "poisson-graph", "poisson-prove"):
        _name(_of(held, key))


def _rate(value: Any) -> None:
    """A rate that is not null: it has a matured landing, and no more repaired than matured."""
    held = _object(value)
    n = _whole(_of(held, "n"), least=1)
    _whole(_of(held, "k"), most=n)
    for key in ("share", "lo", "hi", "level"):
        _unit(_of(held, key))
    _one_of(_of(held, "method"), ("wilson",))


def _interval(value: Any) -> None:
    held = _object(value)
    for key in ("lo", "hi", "level"):
        _unit(_of(held, key))


def _difference(value: Any) -> None:
    held = _object(value)
    _number(_of(held, "lo"), least=-1, most=1)
    _number(_of(held, "hi"), least=-1, most=1)
    _unit(_of(held, "level"))


# --- a results line -------------------------------------------------------------------------------


def _family(value: Any, *, labeled: bool) -> None:
    held = _object(value)
    for key in ("repairing", "repaired", "repaired_in_window"):
        _whole(_of(held, key))
    _or_null(_of(held, "rate"), _rate)
    unresolved = _object(_of(held, "unresolved"))
    if set(unresolved) != set(UNRESOLVED_REASONS):
        raise _Bad
    for count in unresolved.values():
        _whole(count)
    if labeled:
        _whole(_of(held, "issue_repairs"))
        near_misses = _whole(_of(held, "near_misses"))
        if "near_miss_pulls" in held:  # a line of 0.1.1 or earlier has none
            last = 0
            for number in _items(held["near_miss_pulls"]):
                last = _whole(number, least=last + 1)
            if len(held["near_miss_pulls"]) > near_misses:
                raise _Bad


def _escapes(value: Any) -> None:
    held = _object(value)
    _whole(_of(held, "links"))
    for release in _items(_of(held, "releases")):
        _name(_of(_object(release), "tag"))
        _whole(_of(release, "held"))
        _whole(_of(release, "shipped"))


def _pairs(value: Any, *, labeled_read: bool) -> None:
    """The labeled, the revert and the confirmed rate of one class or one part of the system."""
    held = _object(value)
    labeled = _of(held, "labeled")
    if labeled is not None and not labeled_read:
        raise _Bad
    _or_null(labeled, _rate)
    _or_null(_of(held, "revert"), _rate)
    if "confirmed" in held:  # a line of 0.1.1 or earlier has none
        _or_null(held["confirmed"], _rate)


def _link(value: Any) -> None:
    held = _object(value)
    _match(_of(held, "from"), _ID)
    _match(_of(held, "to"), _ID)
    for key in ("from_pr", "to_pr"):
        _or_null(_of(held, key), lambda number: _whole(number, least=1))
    _one_of(_of(held, "basis"), BASES)
    _one_of(_of(held, "class"), CLASSES)
    _number(_of(held, "days"), least=0)
    _or_null(_of(held, "escape"), _name)


def _comparison(value: Any) -> None:
    held = _object(value)
    _label(_of(held, "before"))
    _label(_of(held, "after"))
    _time(_of(held, "at"))
    _or_null(_of(held, "p"), _unit)
    _or_null(_of(held, "p_holm"), _unit)
    _or_null(_of(held, "difference"), _difference)
    _or_null(_of(held, "smallest_fall"), _number)
    _one_of(_of(held, "word"), WORDS)
    _or_null(_of(held, "first_seen"), _time)
    _or_null(_of(held, "hindsight"), _flag)


def _check_line(line: Document) -> None:
    """Hold one `poisson-repairs.result/1` line to its keys, their forms and the checks across
    keys, or raise `_Bad`. A key the document does not list is passed over."""
    _match(_of(line, "repo"), _SLUG)
    _name(_of(line, "branch"))
    _match(_of(line, "head"), _ID)
    _time(_of(line, "as_of"))
    _whole(_of(line, "window_days"), least=1, most=3650)
    _whole(_of(line, "min_lines"), least=1, most=1_000_000)
    _versions(_of(line, "versions"))
    read = _one_of(_of(line, "github"), ("read", "not_read")) == "read"

    landings = _object(_of(line, "landings"))
    _whole(_of(landings, "all"), least=1)
    _whole(_of(landings, "matured"))
    _or_null(_of(landings, "with_pr"), _whole)
    if "oldest" in landings:  # a line of 0.1.1 or earlier has none
        _time(landings["oldest"])

    _or_null(_of(line, "labeled"), lambda found: _family(found, labeled=True))
    _family(_of(line, "revert"), labeled=False)
    _family(_of(line, "confirmed"), labeled=False)
    if "any_repair" in line:  # a line of 0.1.2 or earlier has none
        known = _whole(_of(_object(line["any_repair"]), "known"), most=landings["matured"])
        # Each change once: no fewer than the kind with the most, no more than all of them.
        kinds = [line[name]["repaired_in_window"] for name in _FAMILIES if line[name] is not None]
        if not max(kinds) <= known <= sum(kinds):
            raise _Bad

    escapes = _object(_of(line, "escapes"))
    _or_null(_of(escapes, "labeled"), _escapes)
    _escapes(_of(escapes, "revert"))
    _escapes(_of(escapes, "confirmed"))
    _or_null(_of(escapes, "inferred"), _escapes)

    inferred = _object(_of(line, "inferred"))
    if _flag(_of(inferred, "on")):
        low, high, interval = (_of(inferred, key) for key in ("low", "high", "interval"))
        if len({found is None for found in (low, high, interval)}) != 1:
            raise _Bad
        if low is not None:
            _rate(low)
            _rate(high)
            _interval(interval)
        if escapes["inferred"] is None:
            raise _Bad
    elif escapes["inferred"] is not None:
        raise _Bad

    curve = _of(line, "curve")
    if curve is not None:
        _one_of(_of(_object(curve), "family"), ("labeled",))
        days = _items(_of(curve, "days"))
        shares = _items(_of(curve, "repaired_share"))
        if not days or len(shares) != len(days):
            raise _Bad
        for place, day in enumerate(days):
            if type(day) is not int or day != place:
                raise _Bad
        for found in shares:
            _unit(found)

    periods = _of(line, "periods")
    comparisons = _of(line, "comparisons")
    if periods is not None:
        for period in _items(periods):
            _label(_of(_object(period), "name"))
            _or_null(_of(period, "from"), _time)
            _or_null(_of(period, "to"), _time)
            _or_null(_of(period, "rate"), _rate)
        if not periods or periods[0]["name"] != _BASELINE or periods[0]["from"] is not None:
            raise _Bad
    if comparisons is not None:
        for comparison in _items(comparisons):
            _comparison(comparison)
    if periods is not None and comparisons is not None and len(comparisons) != len(periods) - 1:
        raise _Bad

    by_class = _object(_of(line, "by_class"))
    if set(by_class) != set(CLASSES):
        raise _Bad
    by_node = _of(line, "by_node")
    if by_node is not None:
        if not _object(by_node):
            raise _Bad
        for node in by_node:
            _name(node)
    # Labeled values are given exactly when a pull request was read: GitHub read, and at least
    # one landing tied to a pull request. `with_pr` itself is given whenever GitHub was read.
    with_pr = landings["with_pr"]
    if (with_pr is not None) != read:
        raise _Bad
    given = read and with_pr > 0
    for group in (by_class, by_node or {}):
        for pair in group.values():
            _pairs(pair, labeled_read=given)

    for link in _items(_of(line, "new_links")):
        _link(link)

    labeled_values = (line["labeled"], escapes["labeled"], curve, periods, comparisons)
    if any((found is not None) != given for found in labeled_values):
        raise _Bad


# --- the two private documents --------------------------------------------------------------------


def _check_by_model(document: Document) -> None:
    _match(_of(document, "repo"), _REPO_NAME)
    _name(_of(document, "branch"))
    head, as_of = _of(document, "head"), _of(document, "as_of")
    _or_null(head, lambda found: _match(found, _ID))
    _or_null(as_of, _time)
    _whole(_of(document, "window_days"))
    _versions(_of(document, "versions"))

    rows = _items(_of(document, "rows"))
    for row in rows:
        _one_of(_of(_object(row), "kind"), _TASK_TYPES)
        _match(_of(row, "model"), _MODEL)
        for key in ("landings", "matured", "repaired_in_window", "by_record", "by_log"):
            _whole(_of(row, key))
        _or_null(_of(row, "rate"), _rate)

    unattributed = _object(_of(document, "unattributed"))
    counts = [_whole(_of(unattributed, key)) for key in _COUNTS]
    reasons = _object(_of(unattributed, "reasons"))
    for reason, count in reasons.items():
        _one_of(reason, _UNATTRIBUTED)
        _whole(count)

    for comparison in _items(_of(document, "comparisons")):
        _one_of(_of(_object(comparison), "kind"), _TASK_TYPES)
        _match(_of(comparison, "a"), _MODEL)
        _match(_of(comparison, "b"), _MODEL)
        _unit(_of(comparison, "p"))
        _unit(_of(comparison, "p_holm"))
        _difference(_of(comparison, "difference"))
        _or_null(_of(comparison, "smallest_difference"), _unit)
        _one_of(_of(comparison, "word"), _MODEL_WORDS)

    # A landings document with no landing has no head and no time, and nothing else has neither.
    nothing = not rows and not any(counts)
    if (head is None) != nothing or (as_of is None) != nothing:
        raise _Bad


def _check_cost(document: Document) -> None:
    _match(_of(document, "repo"), _REPO_NAME)
    _one_of(_of(document, "prices"), ("list",))
    for release in _items(_of(document, "releases")):
        _name(_of(_object(release), "tag"))
        usd = _of(release, "usd")
        _or_null(usd, lambda found: _number(found, least=0))
        _flag(_of(release, "at_least"))
        for key in _SESSION_COUNTS:
            _whole(_of(release, key))
        if (usd is None) != (release["sessions"] == 0):
            raise _Bad
    _whole(_of(document, "unreleased_landings"))


# --- the three calls that open nothing ------------------------------------------------------------


def _refuse(reason: str, sentence: str) -> DashboardError:
    return DashboardError(sentence, reason=reason)


def _series(repo: object, branch: object) -> None:
    """`--repo` and `--branch`, each in its form: neither, the branch alone, or both."""
    for value in (repo, branch):
        if value is not None and not isinstance(value, str):
            raise TypeError("repo and branch are each a str or None")
    if repo is None and branch is None:
        return
    try:
        if repo is not None:
            _match(repo, _SLUG)
        _name(branch)
    except _Bad:
        raise _refuse("series", _SERIES) from None


def _pair(line: Document) -> tuple[str, str]:
    """The series a line is of: its slug without case, and its branch."""
    return line["repo"].lower(), line["branch"]


def _decoded(line: bytes | str) -> str:
    if isinstance(line, str):
        return line
    try:
        return line.decode("utf-8")
    except UnicodeDecodeError:
        raise _Bad from None


def _read_line(line: bytes | str, number: int) -> Document:
    """One whole line of a results file, through its steps; the first that fails decides."""
    bad = _refuse("results", _BAD_LINE.format(n=number))
    try:
        value = _parse(_decoded(line))
    except _Bad:
        raise bad from None
    if type(value) is not dict:
        raise bad
    kind = _kind_of(value)
    if kind is not None and kind[0] != _RESULT:
        raise _refuse("kind", _KIND["--from"])
    if kind is not None and _newer(kind[1]):
        raise _refuse("newer_results", _NEWER_LINE.format(n=number))
    if value.get("schema") != "poisson-repairs.result/1":
        raise bad
    try:
        _check_line(value)
    except _Bad:
        raise bad from None
    return value


def _read_cut_line(line: bytes | str, number: int) -> DashboardError:
    """The refusal for a last line with no newline. It is not whole, so it is never read as a
    line; a document of another kind and a newer line are still told as what they are."""
    try:
        value = _parse(_decoded(line))
    except _Bad:
        value = None
    kind = _kind_of(value)
    if kind is not None and kind[0] != _RESULT:
        return _refuse("kind", _KIND["--from"])
    if kind is not None and _newer(kind[1]):
        return _refuse("newer_results", _NEWER_LINE.format(n=number))
    return _refuse("results", _NO_NEWLINE)


def load_results(text: str | bytes, *, repo: str | None, branch: str | None) -> Results:
    """Read the whole text of a results file and return one series of it: with `repo` and
    `branch` None, the file's one series; with `branch` alone, the one series of that branch;
    with both given, the lines of that slug (compared without case) and that branch.

    Every line is checked, whichever series it is for, and the first line that breaks a rule
    refuses the file with its number. A file that is one document of another kind, a line of a
    newer format, a file with no line of the series and a file with several series of what was
    asked for are each a `DashboardError`."""
    if not isinstance(text, (str, bytes)):
        raise TypeError("text is a str or bytes")
    _series(repo, branch)

    # The whole text as one document of another kind: a by-model or cost document, a landings
    # document, a lone line of another command. A results file of any length goes on.
    try:
        whole = _kind_of(_parse(_decoded(text)))
    except _Bad:
        whole = None
    if whole is not None and whole[0] != _RESULT:
        raise _refuse("kind", _KIND["--from"])

    # A line ends at a line feed and nowhere else.
    pieces: Sequence[bytes | str] = text.split("\n") if isinstance(text, str) else text.split(b"\n")
    lines = [_read_line(piece, place) for place, piece in enumerate(pieces[:-1], start=1)]
    if pieces[-1]:
        raise _read_cut_line(pieces[-1], len(pieces))

    if not lines:
        raise _refuse("empty", _EMPTY_FILE)
    series = [
        line
        for line in lines
        if (branch is None or line["branch"] == branch)
        and (repo is None or line["repo"].lower() == repo.lower())
    ]
    if not series:
        raise _refuse("empty", _EMPTY)
    if len({_pair(line) for line in series}) > 1:
        # Every pair the file holds, in text order, each slug as its latest line writes it.
        held = {_pair(line): f"{line['repo']} {line['branch']}" for line in lines}
        pairs = ", ".join(held[pair] for pair in sorted(held))
        # Where the whole file is of one repo, a branch alone names a series of it.
        one_repo = len({slug for slug, _ in held}) == 1
        sentence = _SEVERAL_BRANCHES if one_repo else _SEVERAL
        raise _refuse("several", sentence.format(pairs=pairs))
    return Results(repo=series[-1]["repo"], branch=series[-1]["branch"], lines=tuple(series))


def load_private(text: str | bytes, *, kind: str) -> Document:
    """Read the whole text of a by-model document (`kind="by-model"`) or a cost document
    (`kind="cost"`) and return it parsed."""
    if not isinstance(kind, str):
        raise TypeError("kind is a str")
    if kind not in _OPTION:
        raise ValueError('kind is "by-model" or "cost"')
    if not isinstance(text, (str, bytes)):
        raise TypeError("text is a str or bytes")
    option = _OPTION[kind]
    bad = _refuse("private", _PRIVATE.format(option=option))
    size = len(text) if isinstance(text, bytes) else len(text.encode("utf-8", "surrogatepass"))
    if size > _PRIVATE_LIMIT:
        raise bad
    try:
        value = _parse(_decoded(text))
    except _Bad:
        raise bad from None
    if type(value) is not dict:
        raise bad
    found = _kind_of(value)
    if found is not None and found[0] != kind:
        raise _refuse("kind", _KIND[option])
    if found is not None and _newer(found[1]):
        raise _refuse("newer_private", _NEWER_PRIVATE.format(option=option))
    if value.get("schema") != f"poisson-repairs.{kind}/1":
        raise bad
    try:
        (_check_by_model if kind == _BY_MODEL else _check_cost)(value)
    except _Bad:
        raise bad from None
    return value


def _same_series(results: Results, document: Document, kind: str) -> None:
    """A private document names its repo without the owner; a cost document holds no branch."""
    same = str(document.get("repo")).lower() == results.repo.rpartition("/")[2].lower()
    if kind == _BY_MODEL:
        same = same and document.get("branch") == results.branch
    if not same:
        raise _refuse("mismatch", _MISMATCH.format(option=_OPTION[kind]))


def render(results: Results, *, by_model: Document | None, cost: Document | None) -> str:
    """The page for one series, with the two private sections when their documents are given.

    It opens nothing and reads no clock, environment variable or locale: the same arguments give
    the same text. The lines are drawn as given and not checked again."""
    if not isinstance(results, Results):
        raise TypeError("results is a Results")
    for document in (by_model, cost):
        if document is not None and not isinstance(document, dict):
            raise TypeError("by_model and cost are each a parsed document or None")
    if not results.lines:
        raise _refuse("empty", _EMPTY)
    if by_model is not None:
        _same_series(results, by_model, _BY_MODEL)
    if cost is not None:
        _same_series(results, cost, _COST)
    return _Page(results, by_model, cost).text()


# --- the call that opens files --------------------------------------------------------------------


def _path(value: object, name: str, *, optional: bool = False) -> str | None:
    if value is None and optional:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, os.PathLike):
        found = os.fspath(value)
        if isinstance(found, str):
            return found
    raise TypeError(f"{name} is a path: a str or an os.PathLike")


def _same_file(one: str, other: str) -> bool:
    if os.path.realpath(one) == os.path.realpath(other):
        return True
    try:
        # A file system that folds case gives one file two spellings.
        return os.path.samefile(one, other)
    except (OSError, ValueError):
        return False


def _read(path: str, option: str, *, limit: int | None = None) -> bytes:
    try:
        with open(path, "rb") as file:
            return file.read() if limit is None else file.read(limit + 1)
    except (FileNotFoundError, NotADirectoryError):
        raise _refuse("missing", _MISSING.format(option=option)) from None
    except (OSError, ValueError):
        raise _refuse("unreadable", _UNREADABLE.format(option=option)) from None


def _write_whole(target: str, data: bytes, *, private: bool) -> None:
    """Write the page to a temporary file beside `target` and rename it over `target`, so a
    failed run leaves the earlier page, or none, and no temporary file. No folder is made. A
    private page is readable by its owner only."""
    failed = _refuse("out", _OUT)
    folder = os.path.dirname(target)
    temporary = os.path.join(folder, f".{os.path.basename(target)}.{os.getpid()}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    try:
        if os.path.isdir(target):
            raise IsADirectoryError
        handle = os.open(temporary, flags, 0o600 if private else 0o666)
    except (OSError, ValueError):
        raise failed from None
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, target)
    except BaseException as error:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        if isinstance(error, OSError):
            raise failed from None
        raise


def write(
    source: str | os.PathLike[str],
    *,
    out: str | os.PathLike[str],
    by_model: str | os.PathLike[str] | None,
    cost: str | os.PathLike[str] | None,
    repo: str | None,
    branch: str | None,
) -> Written:
    """Read the results file at `source`, and the by-model and cost documents when their paths
    are given, and write the page to `out`, whole.

    A page that holds either document is private: `out` is refused inside a git checkout before
    any file is opened. `out` is refused when it names one of the inputs. Every refusal is a
    `DashboardError` whose sentence names no path, and leaves no file and no new folder."""
    source_path = _path(source, "source")
    out_path = _path(out, "out")
    documents = (
        (_BY_MODEL, _path(by_model, "by_model", optional=True)),
        (_COST, _path(cost, "cost", optional=True)),
    )
    for value in (repo, branch):
        if value is not None and not isinstance(value, str):
            raise TypeError("repo and branch are each a str or None")
    assert source_path is not None and out_path is not None
    private = any(path is not None for _, path in documents)
    target = os.path.abspath(out_path)

    if private and _local.in_checkout(target):
        raise _refuse("checkout", _CHECKOUT)
    for given in (source_path, *(path for _, path in documents)):
        if given is not None and _same_file(given, target):
            raise _refuse("out", _OUT_IS_INPUT)
    _series(repo, branch)

    results = load_results(_read(source_path, "--from"), repo=repo, branch=branch)
    loaded: dict[str, Document | None] = {_BY_MODEL: None, _COST: None}
    for kind, path in documents:
        if path is not None:
            data = _read(path, _OPTION[kind], limit=_PRIVATE_LIMIT)
            loaded[kind] = load_private(data, kind=kind)
            _same_series(results, loaded[kind] or {}, kind)

    page = render(results, by_model=loaded[_BY_MODEL], cost=loaded[_COST])
    _write_whole(target, page.encode("ascii"), private=private)
    return Written(lines=len(results.lines), private=private)


def run(
    *,
    source: str,
    out: str,
    private: str | None,
    cost: str | None,
    repo: str | None,
    branch: str | None,
) -> int:
    """The command: writes the page and prints one line that names no path. Returns the exit
    code: 0 done, 1 refused."""
    try:
        written = write(source, out=out, by_model=private, cost=cost, repo=repo, branch=branch)
    except DashboardError as refusal:
        sys.stderr.write(f"{_local.PROG}: {refusal}\n")
        sys.stderr.flush()
        return 1
    say_done(
        (_WROTE_PRIVATE if written.private else _WROTE).format(lines=_results_lines(written.lines))
    )
    return 0


# --- the page: text and numbers -------------------------------------------------------------------


def _esc(text: object) -> str:
    """Text for the page: escaped, and every character outside ASCII as a numeric reference."""
    escaped = html.escape(str(text), quote=True)
    if escaped.isascii():
        return escaped
    return "".join(ch if ch < "\x80" else f"&#x{ord(ch):x};" for ch in escaped)


def _points(x: float) -> str:
    return format(100 * float(x), ".1f") + " points"


def _p(p: float) -> str:
    return format(p, ".3g")


def _dollars(usd: float) -> str:
    return "$" + format(usd, ",.2f")


def _spread(difference: Document) -> str:
    """The interval on a difference of two rates."""
    return (
        f"{format(100 * difference['lo'], '.1f')} to {format(100 * difference['hi'], '.1f')} "
        f"points, {format(100 * difference['level'], 'g')}% interval"
    )


_NOT_GIVEN = "not given"
_NO_MATURED = "no matured landing"
_NOT_READ_CELL = "not read"
_NOT_IN_LINE = "not in this line"
_NO_RELEASE = "No release tag found."


def _given(value: Any, form: Callable[[Any], str]) -> str:
    return _NOT_GIVEN if value is None else form(value)


def _rate_cell(rate: Document | None) -> str:
    return _NO_MATURED if rate is None else rate_line(rate)


def _para(text: str) -> str:
    """A paragraph of the page's own text and numbers; text taken from an input is escaped by
    its caller."""
    return f"<p>{text}</p>"


def _table(head: Sequence[str], rows: Iterable[Sequence[str]], *, caption: str = "") -> str:
    """A table. Each cell is already markup: escaped text, or a word in `<code>`."""
    parts = ["<table>"]
    if caption:
        parts.append(f"<caption>{caption}</caption>")
    cells = "".join(f'<th scope="col">{name}</th>' for name in head)
    parts.append(f"<thead><tr>{cells}</tr></thead>")
    parts.append("<tbody>")
    parts.extend("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    parts.append("</tbody>")
    parts.append("</table>")
    return "\n".join(parts)


# --- the page: charts -----------------------------------------------------------------------------

_LEFT, _RIGHT, _UP, _DOWN = 60, 700, 20, 200
_SCALES = (0.25, 0.5, 1.0)


def _c(value: float) -> str:
    return format(value, ".1f")


def _top(values: Iterable[float]) -> float:
    """The smallest scale that holds every value drawn."""
    highest = max(values)
    return next((scale for scale in _SCALES if scale >= highest), _SCALES[-1])


def _y(value: float, top: float) -> float:
    return _DOWN - (_DOWN - _UP) * value / top


def _joined(points: Iterable[tuple[float, float] | None]) -> str:
    """A line through the points, broken at each None: a new `M` after a gap."""
    parts, gap = [], True
    for point in points:
        if point is None:
            gap = True
            continue
        parts.append(f"{'M' if gap else 'L'} {_c(point[0])} {_c(point[1])}")
        gap = False
    return " ".join(parts)


def _words(x: float, y: float, cls: str, text: str, anchor: str) -> str:
    return f'<text class="{cls}" x="{_c(x)}" y="{_c(y)}" text-anchor="{anchor}">{text}</text>'


def _upright(x: float, cls: str) -> str:
    return f'<line class="{cls}" x1="{_c(x)}" y1="{_c(_UP)}" x2="{_c(x)}" y2="{_c(_DOWN)}"></line>'


def _flag_text(x: float, row: int, cls: str, text: str) -> str:
    """The words beside an upright mark, on the side that has room. A change of window is named
    above the plot; a period inside it, in one of four rows so that neighbours stay apart."""
    y = _UP - 8 if cls == "window" else _UP + 12 + 12 * (row % 4)
    if x > (_LEFT + _RIGHT) / 2:
        return _words(x - 4, y, cls, text, "end")
    return _words(x + 4, y, cls, text, "start")


def _svg(section: str, title: str, inside: Iterable[str]) -> str:
    return "\n".join(
        [
            f'<svg class="chart" viewBox="0 0 720 240" width="720" height="240" role="img" '
            f'aria-labelledby="{section}-chart">',
            f'<title id="{section}-chart">{title}</title>',
            *inside,
            "</svg>",
        ]
    )


def _scale(top: float) -> list[str]:
    """The three levels of the y axis, each written as a share. The faint lines across the plot
    at those levels are the stylesheet's: they sit at fixed places whatever the scale."""
    return [
        _words(_LEFT - 8, _y(value, top) + 4, "axis", share(value), "end")
        for value in (0.0, top / 2, top)
    ]


def _path_of(cls: str, d: str) -> str:
    return f'<path class="{cls}" d="{d}"></path>'


# --- the page -------------------------------------------------------------------------------------


class _Page:
    """One page being written: the series in file order and in time order, and its latest line."""

    def __init__(self, results: Results, by_model: Document | None, cost: Document | None):
        self.results = results
        self.by_model = by_model
        self.cost = cost
        self.private = by_model is not None or cost is not None
        self.lines = results.lines
        self.latest = results.lines[-1]
        self.window = self.latest["window_days"]
        # Time order: `as_of` as an instant, then place in the file.
        timed = sorted(
            ((_instant(line["as_of"]), place) for place, line in enumerate(self.lines)),
        )
        self.times = [at for at, _ in timed]
        self.ordered = [self.lines[place] for _, place in timed]
        self.first, self.last = self.times[0], self.times[-1]
        self.xs = [self._x(at) for at in self.times]
        self.any_inferred = any(line["inferred"]["on"] for line in self.lines)

    # the frame

    def text(self) -> str:
        title = f"Repairs dashboard, {_esc(self.results.repo)}, {_esc(self.results.branch)}"
        if self.private:
            title = "Private: " + title
        parts = [
            "<!DOCTYPE html>",
            '<html lang="en">',
            "<head>",
            '<meta charset="utf-8">',
            '<meta http-equiv="Content-Security-Policy" '
            "content=\"default-src 'none'; style-src 'unsafe-inline'\">",
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            f"<title>{title}</title>",
            f"<style>{_STYLE}</style>",
            "</head>",
            "<body>",
            self._header(),
            "<main>",
            *self._sections(),
            "</main>",
            "</body>",
            "</html>",
        ]
        return "\n".join(parts) + "\n"

    def _header(self) -> str:
        latest, landings = self.latest, self.latest["landings"]
        versions = latest["versions"]
        with_pr = landings["with_pr"]
        earliest, newest = self.ordered[0]["as_of"], self.ordered[-1]["as_of"]
        facts = (
            ("Repo", _esc(self.results.repo)),
            ("Branch", _esc(self.results.branch)),
            ("Head", _esc(latest["head"])),
            ("As of", _esc(latest["as_of"])),
            ("Window", days_of(self.window)),
            ("Changes merged", str(landings["all"])),
            (f"Changes at least {days_of(self.window)} old", str(landings["matured"])),
            ("Tied to a pull request", _NOT_READ_CELL if with_pr is None else str(with_pr)),
            (
                "Results lines",
                f"{len(self.lines)}, as of {_esc(earliest)} to {_esc(newest)}",
            ),
            (
                "Computed with",
                f"poisson-repairs {_esc(versions['poisson-repairs'])}, "
                f"poisson-graph {_esc(versions['poisson-graph'])}, "
                f"poisson-prove {_esc(versions['poisson-prove'])}",
            ),
        )
        parts = ['<header id="top">']
        if self.private:
            parts.append(f'<p class="private">{PRIVATE_LINE}</p>')
        parts.append("<h1>Repairs dashboard</h1>")
        parts.append("<table>")
        parts.append("<tbody>")
        parts.extend(
            f'<tr><th scope="row">{name}</th><td>{value}</td></tr>' for name, value in facts
        )
        parts.append("</tbody>")
        parts.append("</table>")
        if landings["matured"] == 0 and "oldest" in landings:
            day = first_day(_instant(landings["oldest"]), self.window)
            if day is not None:
                parts.append(_para(FIRST_RATE.format(day=day, days=days_of(self.window))))
        parts.append("</header>")
        return "\n".join(parts)

    def _sections(self) -> list[str]:
        latest = self.latest
        made = [
            self._section("any-repair", ANY_REPAIR, [_para(any_repair_line(latest))]),
            *(self._section(name, _HEADINGS[name], self._family(name)) for name in _FAMILIES),
        ]
        if self.any_inferred:
            made.append(self._section("inferred", "Inferred from code alone", self._inferred()))
        made.append(self._section("escapes", "Escapes", self._escapes()))
        made.append(self._section("curve", "Share repaired by day", self._curve()))
        if latest["periods"] is not None and len(latest["periods"]) > 1:
            made.append(self._section("periods", "Periods", self._periods()))
        made.append(self._section("by-class", "By class", self._by_class()))
        if latest["by_node"] is not None:
            made.append(self._section("by-node", "By part of the system", self._by_node()))
        if self.by_model is not None:
            made.append(self._section("by-model", "Rate by model", self._by_model(self.by_model)))
        if self.cost is not None:
            made.append(self._section("cost", "Cost per shipped release", self._cost(self.cost)))
        made.append(self._section("lines", "Every results line", self._every_line()))
        made.append(self._section("links", "Links", self._links()))
        made.append(self._section("limits", "Limits", self._limits()))
        return made

    @staticmethod
    def _section(name: str, heading: str, parts: Iterable[str]) -> str:
        return "\n".join([f'<section id="{name}">', f"<h2>{heading}</h2>", *parts, "</section>"])

    # sections 1 to 3

    def _no_rate(self, window: int) -> str:
        return NO_RATE.format(days=days_of(window))

    def _withheld(self) -> str:
        """Why the latest line gives no labeled value: GitHub was not read, or it was and no
        landing is tied to a pull request."""
        return NOT_READ if self.latest["github"] != "read" else NO_PULL_REQUEST

    def _family(self, name: str) -> list[str]:
        latest = self.latest
        family = latest[name]
        chart = self._family_chart(name)
        if family is None:
            # No pull request was read: no labeled number, and never a zero in its place.
            return [_para(self._withheld()), _para(NO_LABELED_NUMBER), *chart]
        rate = family["rate"]
        told = rate_line(rate) if rate is not None else self._no_rate(self.window)
        everything = latest["landings"]["all"]
        repair_share = (
            f"Repair share: {share(family['repairing'] / everything)} "
            f"({family['repairing']} of {everything})"
        )
        if name == "labeled":
            repair_share += f", {family['issue_repairs']} of them naming an issue"
        parts = [_para(f"Defect rate: {told}"), _para(repair_share)]
        if name == "labeled":
            pulls = ", ".join(f"#{number}" for number in family.get("near_miss_pulls", ()))
            near = f"Near misses: {family['near_misses']}"
            parts.append(_para(f"{near} ({pulls})" if pulls else near))
        if not any(family["unresolved"].values()):
            return [*parts, _para("Unresolved lines: 0"), *chart]
        parts.extend(chart)
        parts.append(
            _table(
                ("Reason", "Lines"),
                (
                    (f"<code>{reason}</code>", str(family["unresolved"][reason]))
                    for reason in UNRESOLVED_REASONS
                ),
                caption="Unresolved lines by reason",
            )
        )
        return parts

    # the charts over time

    def _x(self, at: dt.datetime) -> float:
        if self.first == self.last:
            return (_LEFT + _RIGHT) / 2
        return _LEFT + (_RIGHT - _LEFT) * ((at - self.first) / (self.last - self.first))

    def _over_time(self, section: str, heading: str, top: float, paths: list[str]) -> list[str]:
        """A chart with one place per results line, and the sentence that goes with a change of
        window. Every such chart has the same x for the same line."""
        first, last = self.ordered[0]["as_of"][:10], self.ordered[-1]["as_of"][:10]
        inside = _scale(top)
        if self.first == self.last:
            inside.append(_words((_LEFT + _RIGHT) / 2, _DOWN + 18, "axis", _esc(first), "middle"))
        else:
            inside.append(_words(_LEFT, _DOWN + 18, "axis", _esc(first), "start"))
            inside.append(_words(_RIGHT, _DOWN + 18, "axis", _esc(last), "end"))
        inside.append(_words((_LEFT + _RIGHT) / 2, _DOWN + 34, "axis", "as_of, UTC", "middle"))

        # Each declared process change of the latest line that took effect within the lines' span.
        row = 0
        for period in (self.latest["periods"] or [])[1:]:
            if period["from"] is None:
                continue
            at = _instant(period["from"])
            if self.first <= at <= self.last:
                x = self._x(at)
                inside.append(_upright(x, "period"))
                inside.append(_flag_text(x, row, "period", _esc(period["name"])))
                row += 1

        # A change of window between two neighbouring lines, whatever their values.
        row = 0
        for place in range(1, len(self.ordered)):
            window = self.ordered[place]["window_days"]
            if window != self.ordered[place - 1]["window_days"]:
                x = self.xs[place]
                inside.append(_upright(x, "window"))
                inside.append(_flag_text(x, row, "window", f"window {days_of(window)}"))
                row += 1
        changed = row > 0

        inside.extend(paths)
        title = f"{heading}, each results line from {_esc(first)} to {_esc(last)}, UTC"
        made = [_svg(section, title, inside)]
        if changed:
            made.append(_para(_WINDOW_CHANGED))
        return made

    def _family_chart(self, name: str) -> list[str]:
        rates = [(line[name] or {}).get("rate") for line in self.ordered]
        drawn = [(x, rate) for x, rate in zip(self.xs, rates, strict=True) if rate is not None]
        if not drawn:
            return []
        top = _top(value for _, rate in drawn for value in (rate["share"], rate["lo"], rate["hi"]))
        paths = [
            _path_of(
                "interval",
                " ".join(
                    f"M {_c(x)} {_c(_y(rate['lo'], top))} V {_c(_y(rate['hi'], top))}"
                    for x, rate in drawn
                ),
            ),
            _path_of(
                "rate",
                _joined(
                    None if rate is None else (x, _y(rate["share"], top))
                    for x, rate in zip(self.xs, rates, strict=True)
                ),
            ),
            _path_of(
                "dot",
                " ".join(f"M {_c(x)} {_c(_y(rate['share'], top))} h 0" for x, rate in drawn),
            ),
        ]
        return self._over_time(name, _HEADINGS[name], top, paths)

    # section 4

    def _inferred(self) -> list[str]:
        inferred = self.latest["inferred"]
        parts = [_para(NOT_COMPARED), _para(RULE_LIMITS), _para(_NOT_A_BOUND)]
        if not inferred["on"]:
            parts.append(_para(_INFERENCE_OFF))
        elif inferred["low"] is None:
            parts.append(_para(self._no_rate(self.window)))
        else:
            interval = inferred["interval"]
            parts.append(_para(f"Low, reverts only: {rate_line(inferred['low'])}"))
            parts.append(
                _para(
                    "High, reverts and inferred links, each change once: "
                    f"{rate_line(inferred['high'])}"
                )
            )
            parts.append(_para(f"Range: {share(interval['lo'])} to {share(interval['hi'])}"))

        held = [
            found if found["on"] and found["low"] is not None else None
            for found in (line["inferred"] for line in self.ordered)
        ]
        drawn = [(x, found) for x, found in zip(self.xs, held, strict=True) if found is not None]
        if not drawn:
            return parts
        top = _top(
            value
            for _, found in drawn
            for value in (
                found["interval"]["lo"],
                found["interval"]["hi"],
                found["low"]["share"],
                found["high"]["share"],
            )
        )
        paths = [
            _path_of(
                "interval",
                " ".join(
                    f"M {_c(x)} {_c(_y(found['interval']['lo'], top))} "
                    f"V {_c(_y(found['interval']['hi'], top))}"
                    for x, found in drawn
                ),
            ),
            *(
                _path_of(
                    f"rate {side}",
                    _joined(
                        None if found is None else (x, _y(found[side]["share"], top))
                        for x, found in zip(self.xs, held, strict=True)
                    ),
                )
                for side in ("low", "high")
            ),
            _path_of(
                "dot",
                " ".join(
                    f"M {_c(x)} {_c(_y(found['low']['share'], top))} h 0 "
                    f"M {_c(x)} {_c(_y(found['high']['share'], top))} h 0"
                    for x, found in drawn
                ),
            ),
        ]
        return parts + self._over_time("inferred", "Inferred from code alone", top, paths)

    # section 5

    def _escapes(self) -> list[str]:
        escapes = self.latest["escapes"]
        parts: list[str] = []
        headings = (
            ("labeled", "Labeled"),
            ("revert", "Reverts"),
            ("confirmed", "Confirmed links"),
            ("inferred", "Inferred"),
        )
        for name, heading in headings:
            family = escapes[name]
            if family is None and name == "inferred":
                continue
            parts.append(f"<h3>{heading}</h3>")
            if family is None:
                parts.append(_para(self._withheld()))
                continue
            parts.append(_para(f"Escapes: {family['links']}"))
            if not family["releases"]:
                parts.append(_para(_NO_RELEASE))
                continue
            parts.append(
                _table(
                    (
                        "Release",
                        "Held a change repaired later",
                        "Shipped a repair of a released change",
                    ),
                    (
                        (_esc(release["tag"]), str(release["held"]), str(release["shipped"]))
                        for release in family["releases"]
                    ),
                )
            )
        return parts

    # section 6

    def _curve(self) -> list[str]:
        curve = self.latest["curve"]
        if curve is None:
            return [_para(self._withheld())]
        days, shares = curve["days"], curve["repaired_share"]
        last = days[-1]
        if last == 0:
            return [_para(NO_DAY)]
        shown = sorted({day for day in (*CURVE_DAYS, self.window) if day <= last}) or [last]
        parts = [
            _table(("Day", "Share repaired"), ((str(day), share(shares[day])) for day in shown))
        ]
        top = _top(shares)
        steps = [f"M {_c(_LEFT)} {_c(_y(shares[0], top))}"]
        for day in days[1:]:
            x = _LEFT + (_RIGHT - _LEFT) * day / last
            steps.append(f"H {_c(x)} V {_c(_y(shares[day], top))}")
        inside = [
            *_scale(top),
            _words(_LEFT, _DOWN + 18, "axis", "day 0", "start"),
            _words(_RIGHT, _DOWN + 18, "axis", f"day {last}", "end"),
            _words((_LEFT + _RIGHT) / 2, _DOWN + 34, "axis", "days since merge", "middle"),
            _path_of("rate", " ".join(steps)),
        ]
        parts.append(_svg("curve", "Share repaired by day, the latest line, by day", inside))
        parts.append(_para(NO_CURVE_INTERVAL))
        return parts

    # section 7

    def _periods(self) -> list[str]:
        latest = self.latest
        periods = _table(
            ("Period", "From", "To", "Labeled rate"),
            (
                (
                    _esc(period["name"]),
                    "start of the branch" if period["from"] is None else _esc(period["from"]),
                    "open" if period["to"] is None else _esc(period["to"]),
                    _rate_cell(period["rate"]),
                )
                for period in latest["periods"]
            ),
        )
        rows = []
        for found in latest["comparisons"]:
            notes = []
            if found["word"] == "too small to tell":
                # One of the two periods has no matured landing, or the fall cannot be caught.
                notes.append(
                    NO_MATURED_SIDE.format(days=days_of(self.window))
                    if found["p"] is None
                    else NOT_CATCHABLE
                )
            if found["hindsight"] is None:
                notes.append(NO_RESULTS_FILE)
            elif found["hindsight"] is True:
                notes.append(HINDSIGHT)
            rows.append(
                (
                    _esc(found["before"]),
                    _esc(found["after"]),
                    _esc(found["at"]),
                    _esc(found["word"]),
                    _given(found["p"], _p),
                    _given(found["p_holm"], _p),
                    _given(found["difference"], _spread),
                    _given(found["smallest_fall"], _points),
                    _given(found["first_seen"], _esc),
                    " ".join(notes),
                )
            )
        comparisons = _table(
            (
                "Before",
                "After",
                "Took effect",
                "Word",
                "p",
                "p after Holm",
                "Difference, after minus before",
                "Smallest fall it could catch",
                "First declared",
                "Notes",
            ),
            rows,
        )
        return [periods, comparisons]

    # sections 8 and 9

    def _by_group(self, heading: str, names: Iterable[str], group: Document) -> list[str]:
        """The labeled, the revert and the confirmed rate of each class or part, each in its own
        column."""
        read = self.latest["labeled"] is not None

        def labeled(rate: Document | None) -> str:
            return _rate_cell(rate) if read else _NOT_READ_CELL

        def confirmed(pair: Document) -> str:
            return _rate_cell(pair["confirmed"]) if "confirmed" in pair else _NOT_IN_LINE

        return [
            _table(
                (heading, "Labeled", "Reverts", "Confirmed"),
                (
                    (
                        _esc(name),
                        labeled(group[name]["labeled"]),
                        _rate_cell(group[name]["revert"]),
                        confirmed(group[name]),
                    )
                    for name in names
                ),
            )
        ]

    def _by_class(self) -> list[str]:
        return self._by_group("Class", CLASSES, self.latest["by_class"])

    def _by_node(self) -> list[str]:
        # Text order, the landings with no part last.
        group = self.latest["by_node"]
        names = sorted(name for name in group if name != _NO_NODE)
        if _NO_NODE in group:
            names.append(_NO_NODE)
        return self._by_group("Part of the system", names, group)

    # section 10

    def _by_model(self, document: Document) -> list[str]:
        rows = document["rows"]
        parts = [_para(_OBSERVATIONAL)]
        if any(row["by_log"] > 0 for row in rows):
            parts.append(_para(_TAKEN_FROM_A_LOG))
        repo, branch = _esc(document["repo"]), _esc(document["branch"])
        window = days_of(document["window_days"])
        if document["head"] is None and document["as_of"] is None:
            parts.append(_para(f"Computed for {repo}, {branch}, with no landing, window {window}."))
        else:
            parts.append(
                _para(
                    f"Computed for {repo}, {branch}, head {_esc(document['head'])}, as of "
                    f"{_esc(document['as_of'])}, window {window}."
                )
            )
        if rows:
            parts.append(
                _table(
                    (
                        "Task type",
                        "Model",
                        "Changes",
                        "Matured",
                        "Repaired within the window",
                        "Rate",
                        "Build session named by a record",
                        "Taken from a log alone",
                    ),
                    (
                        (
                            _esc(row["kind"]),
                            _esc(row["model"]),
                            str(row["landings"]),
                            str(row["matured"]),
                            str(row["repaired_in_window"]),
                            _rate_cell(row["rate"]),
                            str(row["by_record"]),
                            str(row["by_log"]),
                        )
                        for row in rows
                    ),
                )
            )
        else:
            parts.append(_para("No landing was attributed."))

        unattributed = document["unattributed"]
        parts.append(
            _para(
                f"Unattributed: {unattributed['landings']} changes, {unattributed['matured']} "
                f"matured, {unattributed['repaired_in_window']} repaired within the window."
            )
        )
        reasons = [
            (reason, unattributed["reasons"][reason])
            for reason in _UNATTRIBUTED
            if unattributed["reasons"].get(reason, 0) > 0
        ]
        if reasons:
            parts.append("<ul>")
            parts.extend(f"<li><code>{reason}</code>: {count}</li>" for reason, count in reasons)
            parts.append("</ul>")

        if document["comparisons"]:
            parts.append(
                _table(
                    (
                        "Task type",
                        "Model a",
                        "Model b",
                        "Word",
                        "p",
                        "p after Holm",
                        "Difference, b minus a",
                        "Smallest difference it could catch",
                    ),
                    (
                        (
                            _esc(found["kind"]),
                            _esc(found["a"]),
                            _esc(found["b"]),
                            _esc(found["word"]),
                            _given(found["p"], _p),
                            _given(found["p_holm"], _p),
                            _given(found["difference"], _spread),
                            _given(found["smallest_difference"], _points),
                        )
                        for found in document["comparisons"]
                    ),
                )
            )
        else:
            parts.append(_para("No two models of one task type both have a matured landing."))
        return parts

    # section 11

    @staticmethod
    def _cost_cell(release: Document) -> str:
        if release["sessions"] == 0 or release["usd"] is None:
            return "no session joined"
        if release["unpriced"] == release["sessions"]:
            # A sum of 0.0 over sessions with no price is no price, not a cost of nothing.
            return "no session priced"
        if release["at_least"]:
            return f"at least {_dollars(release['usd'])} at list prices"
        return f"{_dollars(release['usd'])} at list prices"

    def _cost(self, document: Document) -> list[str]:
        parts = []
        if document["releases"]:
            parts.append(
                _table(
                    (
                        "Release",
                        "Cost",
                        "Sessions",
                        "From a cost record",
                        "From the price table",
                        "Partly priced",
                        "Unpriced",
                        "Also had a change in another release",
                    ),
                    (
                        (
                            _esc(release["tag"]),
                            self._cost_cell(release),
                            *(str(release[key]) for key in _SESSION_COUNTS),
                        )
                        for release in document["releases"]
                    ),
                )
            )
        else:
            parts.append(_para(_NO_RELEASE))
        parts.append(
            _para(
                f"{document['unreleased_landings']} changes merged after the last release are in "
                "no release."
            )
        )
        parts.append(_para(_LIST_PRICES))
        return parts

    # sections 12 to 14

    def _every_line(self) -> list[str]:
        def family(line: Document, name: str) -> str:
            found = line[name]
            return _NOT_READ_CELL if found is None else _rate_cell(found["rate"])

        def inferred(line: Document) -> str:
            found = line["inferred"]
            if not found["on"]:
                return "off"
            if found["low"] is None:
                return _NO_MATURED
            interval = found["interval"]
            return (
                f"{share(found['low']['share'])} to {share(found['high']['share'])}, interval "
                f"{share(interval['lo'])} to {share(interval['hi'])}"
            )

        head = ["As of", "Head", "Window", "Labeled", "Reverts", "Confirmed"]
        if self.any_inferred:
            head.append("Inferred")
        rows = []
        for line in self.ordered:
            row = [
                _esc(line["as_of"]),
                _esc(line["head"]),
                days_of(line["window_days"]),
                *(family(line, name) for name in _FAMILIES),
            ]
            if self.any_inferred:
                row.append(inferred(line))
            rows.append(row)
        return [
            "<details>",
            f"<summary>The numbers behind the charts: {_results_lines(len(self.lines))}</summary>",
            _table(head, rows),
            "</details>",
        ]

    def _links(self) -> list[str]:
        def landing(ident: str, number: int | None) -> str:
            return _esc(ident) if number is None else f"{_esc(ident)} (#{number})"

        rows = [
            (
                _esc(line["as_of"]),
                _esc(link["basis"]),
                landing(link["from"], link["from_pr"]),
                landing(link["to"], link["to_pr"]),
                _esc(link["class"]),
                format(link["days"], ".1f"),
                "no" if link["escape"] is None else _esc(link["escape"]),
            )
            for line in self.lines
            for link in line["new_links"]
        ]
        if rows:
            body = _table(
                ("Line as of", "Basis", "Repairing", "Repaired", "Class", "Days", "Escape"), rows
            )
        else:
            body = _para("No link has been listed yet.")
        return [
            "<details>",
            f"<summary>Links, as each results line first listed them: {len(rows)}</summary>",
            body,
            "</details>",
        ]

    def _limits(self) -> list[str]:
        limits = (
            NOT_INDEPENDENT,
            TOO_YOUNG.format(days=days_of(self.window)),
            NEEDS_THE_LINE,
            _COUNTED_APART,
            _EACH_POINT,
        )
        return ["<ul>", *(f"<li>{_esc(limit)}</li>" for limit in limits), "</ul>"]


# --- the stylesheet -------------------------------------------------------------------------------
#
# Fixed text. It loads nothing and writes no word of its own: no address, no import, no font
# file, no generated text. No colour says a value is good or bad: a comparison's word has the
# same markup whatever it is.

_STYLE = """
:root {
  color-scheme: light dark;
  --paper: #ffffff;
  --ink: #1c1e21;
  --quiet: #5c636e;
  --rule: #d9dde3;
  --band: #f4f5f7;
  --series: #2f5fa8;
  --second: #8a5a00;
  --spread: #9aa3af;
}
@media (prefers-color-scheme: dark) {
  :root {
    --paper: #191919;
    --ink: #e6e8eb;
    --quiet: #a0a7b1;
    --rule: #33383f;
    --band: #1d2024;
    --series: #338ced;
    --second: #d28e05;
    --spread: #6b7380;
  }
}
body {
  margin: 0 auto;
  padding: 24px 20px 64px 20px;
  max-width: 960px;
  background: var(--paper);
  color: var(--ink);
  font: 15px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
}
h1 { font-size: 26px; line-height: 1.2; margin: 0 0 16px 0; }
h2 { font-size: 19px; line-height: 1.3; margin: 0 0 12px 0; }
h3 { font-size: 15px; margin: 20px 0 6px 0; }
p { margin: 0 0 10px 0; max-width: 72ch; }
ul { margin: 0 0 10px 0; padding: 0 0 0 20px; max-width: 72ch; }
li { margin: 0 0 6px 0; }
section {
  overflow-x: auto;
  margin: 40px 0 0 0;
  padding: 20px 0 0 0;
  border-width: 1px 0 0 0;
  border-style: solid;
  border-color: var(--rule);
}
section:not(:last-child) > :last-child { margin-bottom: 0; }
.private {
  margin: 0 0 16px 0;
  padding: 8px 12px;
  border: 1px solid var(--ink);
  background: var(--band);
  font-weight: 600;
  max-width: none;
}
table {
  border-collapse: collapse;
  margin: 0 0 14px 0;
  font-size: 14px;
  font-variant-numeric: tabular-nums;
}
caption { text-align: left; white-space: nowrap; color: var(--quiet); padding: 0 0 4px 0; }
th, td {
  text-align: left;
  vertical-align: baseline;
  padding: 4px 16px 4px 0;
  border-width: 0 0 1px 0;
  border-style: solid;
  border-color: var(--rule);
}
th { font-weight: 600; }
thead th { color: var(--quiet); font-weight: 500; }
code { font: 13px/1.4 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
details { overflow-x: auto; }
summary { cursor: pointer; margin: 0 0 10px 0; }
header td, #lines td, #links td { overflow-wrap: anywhere; }
.chart {
  display: block;
  max-width: 100%;
  height: auto;
  margin: 6px 0 14px 0;
  background-image:
    linear-gradient(var(--rule), var(--rule)),
    linear-gradient(var(--rule), var(--rule)),
    linear-gradient(var(--rule), var(--rule));
  background-repeat: no-repeat;
  background-size: 88.889% 1px;
  background-position: 75% 8.37%, 75% 46.03%, 75% 83.68%;
}
.chart text { font-size: 11px; fill: var(--quiet); }
.chart path, .chart line { fill: none; }
.chart .interval { stroke: var(--spread); stroke-width: 1.5; }
.chart .rate {
  stroke: var(--series);
  stroke-width: 2;
  stroke-linejoin: round;
  stroke-linecap: round;
}
.chart .rate.high { stroke: var(--second); stroke-dasharray: 7 4; }
.chart .dot { stroke: var(--ink); stroke-width: 6; stroke-linecap: round; }
.chart line.period { stroke: var(--quiet); stroke-width: 1; stroke-dasharray: 5 4; }
.chart line.window { stroke: var(--quiet); stroke-width: 1; stroke-dasharray: 1 3; }
.chart text.period, .chart text.window { fill: var(--ink); }
"""
