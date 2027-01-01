"""The report's constants, records and refusal, and the fixed sentences a refusal says."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from poisson_graph.defects import Linked

from poisson_repairs.collect import Collected
from poisson_repairs.collect._records import is_id

RESULT_FORMAT = "poisson-repairs.result/1"
CANDIDATE_FORMAT = "poisson-repairs.candidate/1"

REPORT_REASONS: tuple[str, ...] = (
    "empty",
    "config",
    "confirmed",
    "suggestions",
    "results",
    "newer_results",
    "pair",
    "git",
)

#: The word for a comparison of two periods.
TOO_SMALL = "too small to tell"
LOWER = "lower"
HIGHER = "higher"
NO_CHANGE = "no significant change"
WORDS: tuple[str, ...] = (TOO_SMALL, LOWER, HIGHER, NO_CHANGE)

DEFAULT_WINDOW_DAYS = 30
DEFAULT_MIN_LINES = 1

#: The period before the first declared process change.
BASELINE = "baseline"

SETTINGS_FILE = ".poisson/repairs.toml"
CONFIRMED_FILE = ".poisson/repairs/confirmed.jsonl"
SUGGESTIONS_FILE = ".poisson/repairs/suggestions.jsonl"

#: The two kinds of pairs file, which are also the reasons each is refused with.
PAIR_KINDS = ("confirmed", "suggestions")


class ReportError(Exception):
    """A run the report refused. `reason` is one of `REPORT_REASONS`; the text is one fixed
    sentence that varies only by a line number, and holds nothing of what a file held."""

    def __init__(self, sentence: str, *, reason: str) -> None:
        if reason not in REPORT_REASONS:
            raise ValueError("reason is not one of REPORT_REASONS")
        super().__init__(sentence)
        self.reason = reason


def _whole(value: object, name: str) -> None:
    if type(value) is not int:
        raise TypeError(f"{name} is not a whole number")
    if value < 1:
        raise ValueError(f"{name} is below one")


def _pairs(value: object, name: str) -> None:
    if not isinstance(value, tuple):
        raise TypeError(f"{name} is not a tuple of pairs")
    for pair in value:
        if not isinstance(pair, tuple) or len(pair) != 2:
            raise TypeError(f"{name} holds something that is not a pair")
        if not is_id(pair[0]) or not is_id(pair[1]):
            raise ValueError(f"{name} holds a pair that is not two ids")


@dataclass(frozen=True, kw_only=True)
class ProcessChange:
    """A declared change to how the repository is worked on: its name, and when it took effect."""

    name: str
    at: dt.datetime

    def __post_init__(self) -> None:
        if not isinstance(self.name, str):
            raise TypeError("name is not a text")
        if not isinstance(self.at, dt.datetime):
            raise TypeError("at is not a datetime")
        if self.at.utcoffset() is None:
            raise ValueError("at has no time zone")


@dataclass(frozen=True, kw_only=True)
class Settings:
    """What `.poisson/repairs.toml` sets for the report: the window in days, the fewest rewritten
    lines the same-lines rule and `candidates` take, and the declared process changes in file
    order."""

    window_days: int
    min_lines: int
    process_changes: tuple[ProcessChange, ...]

    def __post_init__(self) -> None:
        _whole(self.window_days, "window_days")
        _whole(self.min_lines, "min_lines")
        if not isinstance(self.process_changes, tuple):
            raise TypeError("process_changes is not a tuple")
        for change in self.process_changes:
            if not isinstance(change, ProcessChange):
                raise TypeError("process_changes holds something that is not a ProcessChange")


@dataclass(frozen=True, kw_only=True)
class Inputs:
    """Everything a report is computed from: what the collector read, the settings and the
    confirmed pairs committed at the head, and the suggested pairs of the working tree. Pairs are
    (repairing id, repaired id)."""

    collected: Collected
    settings: Settings
    confirmed: tuple[tuple[str, str], ...]
    suggestions: tuple[tuple[str, str], ...]

    def __post_init__(self) -> None:
        if not isinstance(self.collected, Collected):
            raise TypeError("collected is not a Collected")
        if not isinstance(self.settings, Settings):
            raise TypeError("settings is not a Settings")
        _pairs(self.confirmed, "confirmed")
        _pairs(self.suggestions, "suggestions")


def keep_waiting(inputs: Inputs, count: int) -> None:
    """Keep the count of confirmed pairs the working tree holds and the measured head does not
    beside the record, for the plain report. It is no field of it: its fields, its text and what
    it is equal to stay."""
    object.__setattr__(inputs, "_waiting", count)


def waiting(inputs: Inputs) -> int:
    """The count that was kept; 0 for a record built by hand."""
    found: int = getattr(inputs, "_waiting", 0)
    return found


@dataclass(frozen=True, kw_only=True)
class Report:
    """One report: its inputs, the engine's links, the suggested pairs that are not confirmed,
    and the result document as one line of text without its newline."""

    inputs: Inputs
    linked: Linked
    suggested: tuple[tuple[str, str], ...]
    line: str

    def __post_init__(self) -> None:
        if not isinstance(self.inputs, Inputs):
            raise TypeError("inputs is not an Inputs")
        if not isinstance(self.linked, Linked):
            raise TypeError("linked is not a poisson_graph.defects.Linked")
        _pairs(self.suggested, "suggested")
        if not isinstance(self.line, str):
            raise TypeError("line is not a text")


@dataclass(frozen=True, kw_only=True)
class Candidate:
    """A pair worth a look: a landing with no repair link that rewrote lines of an earlier one.
    `days` is the time between the two and `lines` the product and test lines rewritten."""

    repairing: str
    repairing_pr: int | None
    repaired: str
    repaired_pr: int | None
    days: float
    lines: int


def time_text(moment: dt.datetime) -> str:
    """A time as the landings document writes one: UTC, with `Z`."""
    return moment.astimezone(dt.UTC).replace(tzinfo=None).isoformat() + "Z"


# --- the sentences ------------------------------------------------------------------------------
#
# Each is fixed text. The only part that varies is the number of a file's first bad line.

EMPTY = "the branch has no commit yet, so there is nothing to measure."
CONFIG = (
    "the settings file .poisson/repairs.toml at the head is not one this version reads: it must "
    "be UTF-8 TOML; [report] takes window_days and min_lines, each a whole number within its "
    "range; each [[process_change]] takes a name that no other change has and an at, a "
    "date-time with an offset that is later than the one before it."
)
GIT_FAILED = "a git command failed while reading the repository."
NO_WORKING_TREE = "the repository has no working tree to write the confirmed pair into."

_FILES = {
    "confirmed": "the confirmed pairs file (.poisson/repairs/confirmed.jsonl)",
    "suggestions": "the suggested pairs file (.poisson/repairs/suggestions.jsonl)",
}
_FORM = 'each line must be {"from": <id>, "to": <id>}, two full commit ids and nothing else'


def pairs_line(kind: str, number: int) -> str:
    return f"line {number} of {_FILES[kind]} is not a pair: {_FORM}."


def pairs_file(kind: str) -> str:
    return (
        f"{_FILES[kind]} is not one this version reads: it must be UTF-8 text of at most one "
        "mebibyte that is empty or ends in a newline."
    )


def pairs_unreadable(kind: str) -> str:
    return f"{_FILES[kind]} could not be read."


CONFIRMED_NOT_WRITTEN = (
    "the confirmed pairs file (.poisson/repairs/confirmed.jsonl) could not be written."
)
CONFIRMED_TOO_LARGE = (
    "the pair was not recorded: with it the confirmed pairs file "
    "(.poisson/repairs/confirmed.jsonl) would be larger than one mebibyte, the most this version "
    "reads."
)

RESULTS_UNREADABLE = "the results file could not be read."
RESULTS_FILE = (
    "the results file is not one this version reads: it must be UTF-8 text that is empty or "
    "ends in a newline."
)
NEWER_RESULTS = (
    "the results file holds a line written by a newer version of poisson-repairs; install "
    "that version to read it."
)


def results_line(number: int) -> str:
    return f"line {number} of the results file is not a result line this version reads."


PAIR_NOT_IDS = "each of the two landings must be given as a full commit id."
PAIR_EQUAL = "the two landings are the same one; a landing does not repair itself."
PAIR_NOT_LANDINGS = (
    "one of the two commits is not a landing of the measured branch (an entry on its "
    "first-parent line)."
)
PAIR_ORDER = (
    "the second landing is not earlier on the branch than the first; give the repairing "
    "landing first and the repaired landing second."
)
