"""Repairs' results file and its Action: `append` adds one result line for a branch's head to a
results file, on a branch of `origin` or on disk, and `init` writes the workflow that runs the
Action on every push.

Importing this package loads the report, so Graph's engine, and not Poisson Prove and no network
module. Prove is imported when a line is computed.
"""

from __future__ import annotations

from ._append import append
from ._init import init
from ._records import (
    APPEND_REASONS,
    CONFIG_PATH,
    DEFAULT_TO,
    WORKFLOW_PATH,
    Appended,
    AppendError,
    Inited,
)
from ._templates import ACTION_COMMIT, workflow_text

__all__ = [
    "ACTION_COMMIT",
    "APPEND_REASONS",
    "CONFIG_PATH",
    "DEFAULT_TO",
    "WORKFLOW_PATH",
    "AppendError",
    "Appended",
    "Inited",
    "append",
    "init",
    "workflow_text",
]
