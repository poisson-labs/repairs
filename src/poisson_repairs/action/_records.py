"""The constants, records and refusal of `append` and `init`, and the fixed sentences a refusal
says."""

from __future__ import annotations

import re
from dataclasses import dataclass

APPEND_REASONS: tuple[str, ...] = (
    "to",
    "remote",
    "target",
    "not_read",
    "moved",
    "push",
    "out",
    "exists",
    "branch",
)

#: Where a line goes when no `--to` is given: a branch of `origin` that holds the one file.
DEFAULT_TO = "branch:poisson-repairs"

#: The two files `init` writes, from the top of the working tree.
WORKFLOW_PATH = ".github/workflows/poisson-repairs.yml"
CONFIG_PATH = ".poisson/repairs.toml"

#: The one file a results branch holds.
RESULTS_FILE = "results.jsonl"

#: Who a commit on a results branch is by: nobody.
WHO_NAME = "poisson-repairs"
WHO_EMAIL = "poisson-repairs@noreply.invalid"

#: The six subcommands `append --to branch:` runs beside the read-only ones.
WRITES = frozenset({"ls-remote", "fetch", "hash-object", "mktree", "commit-tree", "push"})

#: A branch name `init` writes into the workflow, and the characters a results branch may use.
_NAME = re.compile(r"[A-Za-z0-9._/-]{1,200}")
_TARGET_START = re.compile(r"[A-Za-z0-9]")


def is_branch_name(value: object) -> bool:
    """1 to 200 characters of ASCII letters, digits, `.`, `_`, `-` and `/`: a name that can be
    written into the workflow in single quotes with no escaping."""
    return isinstance(value, str) and _NAME.fullmatch(value) is not None


def is_target_name(value: object) -> bool:
    """A results branch: a branch name that starts with a letter or a digit, with no `..` and
    no `//`, and that does not end in `/`, `.` or `.lock`."""
    return (
        is_branch_name(value)
        and isinstance(value, str)
        and _TARGET_START.match(value) is not None
        and ".." not in value
        and "//" not in value
        and not value.endswith(("/", ".", ".lock"))
    )


class AppendError(Exception):
    """A run `append` or `init` refused. `reason` is one of `APPEND_REASONS`; the text is one
    fixed sentence that names no path, address, branch, tag, commit or credential."""

    def __init__(self, sentence: str, *, reason: str) -> None:
        if reason not in APPEND_REASONS:
            raise ValueError("reason is not one of APPEND_REASONS")
        super().__init__(sentence)
        self.reason = reason


@dataclass(frozen=True, kw_only=True)
class Appended:
    """What `append` did: the head's id, whether a line was written, and that head's line as it
    is in the file, without its newline."""

    head: str
    written: bool
    line: str


@dataclass(frozen=True, kw_only=True)
class Inited:
    """What `init` wrote: the workflow, the settings template, each true when written now."""

    workflow_written: bool
    config_written: bool


# --- the sentences ------------------------------------------------------------------------------
#
# Each is fixed text and holds no slash but those of the two files `init` writes and, in the last
# line `init` prints, of the two files a person writes beside the checkout.

TO = (
    "the target is not one append writes to: give branch:<name>, a name of up to 200 letters, "
    "digits, dots, underscores, hyphens and slashes that starts with a letter or a digit and is "
    "not the measured branch, or file:<path>."
)
NO_REMOTE = "the repository has no origin remote, which a results branch is kept on."
REMOTE_UNREAD = "the results branch could not be read from the origin remote."
TARGET = (
    "the results branch on origin holds something other than the one file results.jsonl; "
    "append writes only to a branch that holds that file and nothing else."
)
NOT_READ = (
    "a results line is written only with GitHub read, so that it holds the labeled numbers; "
    "use report --offline to read a branch without GitHub."
)
MOVED = (
    "the results branch on origin moved again while this line was being written; nothing was "
    "appended. Run append again."
)
PUSH = (
    "origin refused the push of the results branch (a branch rule, a missing write permission "
    "or the network); nothing was appended."
)
OUT_FOLDER = "the folder of the results file does not exist; nothing was written."
OUT_WRITE = "the results file could not be written; it was left as it was."
EXISTS = (
    "a different file is already at .github/workflows/poisson-repairs.yml; nothing was written. "
    "Move it aside to write the workflow."
)
BRANCH_RULE = (
    "the branch is not one init writes into the workflow: its name must be 1 to 200 letters, "
    "digits, dots, underscores, hyphens or slashes."
)
BRANCH_IS_RESULTS = (
    "the branch to measure is the branch the results are kept on, which append never measures; "
    "nothing was written. Pass --branch the branch whose changes are measured."
)
BRANCH_BESIDE_RESULTS = (
    "git cannot keep the results branch beside a branch whose name starts with the results "
    "branch's name and a slash; nothing was written. Pass --branch another branch."
)
BRANCH_DETACHED = "the checkout is on no branch (a detached head); pass --branch with its name."
INIT_NO_TREE = (
    "the checkout folder is not inside a git repository with a working tree; nothing was written."
)
INIT_OUT = (
    "the workflow or the settings template could not be written into the working tree; nothing "
    "was written."
)

#: What `append` prints.
APPENDED = "Appended one line for this head."
ALREADY = "This head already has a line. Nothing was appended."

#: What `init` prints: one line per file, then how to see the numbers.
WORKFLOW_WRITTEN = (
    "Wrote .github/workflows/poisson-repairs.yml: commit it on the measured branch to append a "
    "line on every push."
)
WORKFLOW_LEFT = (
    "Left .github/workflows/poisson-repairs.yml as it was: it already holds this workflow."
)
CONFIG_WRITTEN = (
    "Wrote .poisson/repairs.toml: every line is a comment, so the defaults hold until one is set."
)
CONFIG_LEFT = "Left .poisson/repairs.toml as it was."
SEE_THE_NUMBERS = (
    "To see the numbers after the first run: git fetch origin poisson-repairs && git show "
    "FETCH_HEAD:results.jsonl > ../results.jsonl && poisson-repairs dashboard --from "
    "../results.jsonl --out ../repairs.html --branch {branch}"
)
