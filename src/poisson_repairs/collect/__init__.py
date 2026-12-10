"""Repairs' collectors: one branch of a git checkout, and its pull requests on GitHub, read into
a landings document (`poisson-graph.landings/1`) that Graph's engine reads.

Importing this package loads Graph's engine and no network module; GitHub's reader is imported
only when GitHub is read.
"""

from __future__ import annotations

from ._collect import collect, to_line
from ._paths import DEFAULT_RULES, PathRules, load_rules, path_class
from ._records import COLLECT_FORMAT, COLLECT_REASONS, Collected, CollectError, GitHubAccess

__all__ = [
    "COLLECT_FORMAT",
    "COLLECT_REASONS",
    "DEFAULT_RULES",
    "CollectError",
    "Collected",
    "GitHubAccess",
    "PathRules",
    "collect",
    "load_rules",
    "path_class",
    "to_line",
]
