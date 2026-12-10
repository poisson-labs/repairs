"""Repairs' report: the settings a repository commits, the counts of Graph's engine, the
intervals and comparisons of Poisson Prove, the result document and the plain report.

Importing this package loads Graph's engine, not Poisson Prove and no network module. Prove is
imported when the first interval is computed.
"""

from __future__ import annotations

from ._candidates import candidates
from ._files import load_pairs, load_settings
from ._gather import confirm, gather
from ._records import (
    CANDIDATE_FORMAT,
    DEFAULT_MIN_LINES,
    DEFAULT_WINDOW_DAYS,
    REPORT_REASONS,
    RESULT_FORMAT,
    WORDS,
    Candidate,
    Inputs,
    ProcessChange,
    Report,
    ReportError,
    Settings,
)
from ._render import render
from ._report import report

__all__ = [
    "CANDIDATE_FORMAT",
    "DEFAULT_MIN_LINES",
    "DEFAULT_WINDOW_DAYS",
    "REPORT_REASONS",
    "RESULT_FORMAT",
    "WORDS",
    "Candidate",
    "Inputs",
    "ProcessChange",
    "Report",
    "ReportError",
    "Settings",
    "candidates",
    "confirm",
    "gather",
    "load_pairs",
    "load_settings",
    "render",
    "report",
]
