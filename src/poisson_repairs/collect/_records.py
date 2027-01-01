"""The collector's records, its refusal and the fixed sentences a refusal says."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from poisson_graph.defects import Document

COLLECT_FORMAT = "poisson-repairs.collect/1"

COLLECT_REASONS: tuple[str, ...] = (
    "not_a_checkout",
    "git",
    "object_format",
    "shallow",
    "repo",
    "branch",
    "commit_times",
    "config",
    "api_url",
    "github_access",
    "github_rate_limit",
    "github_failed",
    "out",
)

_PART = r"[A-Za-z0-9._-]+"
_SLUG = re.compile(rf"{_PART}/{_PART}")
_ID = re.compile(r"[0-9a-f]{40}")
_NAME_MAX = 255


def is_slug(value: object) -> bool:
    """`owner/name`, each part one or more of GitHub's characters."""
    return isinstance(value, str) and _SLUG.fullmatch(value) is not None


def is_name(value: object) -> bool:
    """1 to 255 characters, each printable and none a space: a branch, a tag or a node id."""
    return (
        isinstance(value, str)
        and 1 <= len(value) <= _NAME_MAX
        and value.isprintable()
        and " " not in value
    )


def is_id(value: object) -> bool:
    """40 lower-case hex characters."""
    return isinstance(value, str) and _ID.fullmatch(value) is not None


def is_whole(value: object) -> bool:
    return type(value) is int and value >= 0


class CollectError(Exception):
    """A run the collector refused. `reason` is one of `COLLECT_REASONS`; the text is one fixed
    sentence that names no path, address, branch, tag, commit, person or token."""

    def __init__(self, sentence: str, *, reason: str) -> None:
        if reason not in COLLECT_REASONS:
            raise ValueError("reason is not one of COLLECT_REASONS")
        super().__init__(sentence)
        self.reason = reason


class NotShown(CollectError):
    """GitHub does not show the repository: the status it answered and whether a token was sent.
    Its text names `--offline`; a command that takes none words it again from the two."""

    def __init__(self, status: int, *, token: bool) -> None:
        super().__init__(github_access(status, token=token), reason="github_access")
        self.status = status
        self.token = token


@dataclass(frozen=True, kw_only=True)
class GitHubAccess:
    """Where GitHub's API is and the token to send it. The token is never shown."""

    api_url: str
    token: str | None = field(repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.api_url, str):
            raise TypeError("api_url is not a text")
        if self.token is not None and not isinstance(self.token, str):
            raise TypeError("token is not a text or None")


@dataclass(frozen=True, kw_only=True)
class Collected:
    """One run of the collector: the landings document, whether GitHub was read, the near
    misses of the pull requests the landings carry, and the release tags left out."""

    document: Document
    github: str
    near_misses: int
    tags_skipped: int

    def __post_init__(self) -> None:
        if not isinstance(self.document, Document):
            raise TypeError("document is not a poisson_graph.defects.Document")
        if self.github not in ("read", "not_read"):
            raise ValueError('github is not "read" or "not_read"')
        for name in ("near_misses", "tags_skipped"):
            if not is_whole(getattr(self, name)):
                raise ValueError(f"{name} is not a whole number")
        if self.github == "not_read" and self.near_misses != 0:
            raise ValueError("near_misses is not 0 when GitHub was not read")


def keep_near_miss_pulls(collected: Collected, numbers: Iterable[int]) -> None:
    """Keep the numbers of the pull requests that hold the near misses beside the record, for the
    plain report. They are no field of it: its fields, its text and what it is equal to stay."""
    object.__setattr__(collected, "_near_miss_pulls", tuple(sorted(set(numbers))))


def near_miss_pulls(collected: Collected) -> tuple[int, ...]:
    """The numbers the collector kept; none for a record built by hand."""
    found: tuple[int, ...] = getattr(collected, "_near_miss_pulls", ())
    return found


def keep_other_repos(collected: Collected, repo: str, named: Iterable[str]) -> None:
    """Keep beside the record that no part of the system map is in the repo measured: the name
    looked for and the names the map's parts have, for the plain report. They are no field of
    it."""
    object.__setattr__(collected, "_other_repos", (repo, tuple(sorted(set(named)))))


def other_repos(collected: Collected) -> tuple[str, tuple[str, ...]] | None:
    """The name looked for and the names there are, or None when a part is in the repo measured,
    when the map has no part, and for a record built by hand."""
    found: tuple[str, tuple[str, ...]] | None = getattr(collected, "_other_repos", None)
    return found


def keep_setup_not_loaded(collected: Collected) -> None:
    """Keep beside the record that the head has a `poisson.toml` which does not load, for the plain
    report. It is no field of it, and nothing of the file is kept."""
    object.__setattr__(collected, "_setup_not_loaded", True)


def setup_not_loaded(collected: Collected) -> bool:
    """Whether the head's `poisson.toml` does not load: False when there is none, when it loads, and
    for a record built by hand."""
    found: bool = getattr(collected, "_setup_not_loaded", False)
    return found


# --- the sentences ------------------------------------------------------------------------------
#
# Each is fixed text. The only parts that vary are a three-digit HTTP status and counts, and
# whether a token was given.

NOT_A_CHECKOUT = "the checkout folder does not exist or is not inside a git repository."
GIT_MISSING = "git was not found on the path; git 2.24 or newer is needed."
GIT_OLD = "the git on the path is older than 2.24; git 2.24 or newer is needed."
GIT_FAILED = "a git command failed while reading the repository."
OBJECT_FORMAT = (
    "the repository's object ids are not 40 hex characters (SHA-1); this version reads "
    "SHA-1 repositories only."
)
SHALLOW = (
    "the checkout is a shallow clone, whose partial history gives wrong rewrites; fetch the "
    "whole history (with actions/checkout, set fetch-depth: 0)."
)
REPO_NOT_SLUG = "the repo is not owner/name."
REPO_NO_ORIGIN = (
    "the repo could not be taken from the origin remote's address; pass --repo owner/name."
)
BRANCH_NOT_NAME = "the branch is not a branch name."
BRANCH_DETACHED = "the checkout is on no branch (a detached head); pass --branch with its name."
BRANCH_NOT_FOUND = "the branch was found neither as a local branch nor under origin."
COMMIT_TIMES = (
    "a landing on the branch is dated more than one day before an earlier landing, or its "
    "time cannot be read, so the branch cannot be measured."
)
CONFIG = (
    "the settings file .poisson/repairs.toml at the head is not one this version reads: it "
    "must be UTF-8 TOML; [paths] takes ignore, tests_ci and docs, each a list of patterns; "
    "[releases] takes tag, a regular expression."
)
CONFIG_TABLES = (
    "the settings file .poisson/repairs.toml at the head holds a key or a table at its top "
    "level that no command reads; its tables are [paths], [releases], [report] and "
    "[[process_change]]."
)
API_URL = (
    "the GitHub API address (GITHUB_API_URL) must be https://, or http:// to 127.0.0.1, ::1 or "
    "localhost, with no user, password, query or fragment."
)
OUT = "the file given to --out could not be written."


def github_access(status: int, *, token: bool, offline: bool = True) -> str:
    """`offline` is whether the command takes `--offline`; `append` does not."""
    whom, way = (
        ("to this token", "pass a token that can read it")
        if token
        else (
            "without a token",
            "set GITHUB_TOKEN, or the variable --token-env names, to a token that can read it",
        )
    )
    if not offline:
        rest = (
            ". append writes no line without GitHub; report --offline reads the branch without it."
        )
    else:
        rest = ", or --offline." if token else ", or pass --offline."
    return (
        f"GitHub answered {status}: it does not show this repository {whom}. The repository may "
        f"be private or its name wrong; {way}{rest}"
    )


def github_rate_limit(status: int, *, token: bool) -> str:
    whose = "for this token" if token else "without a token"
    return (
        f"GitHub answered {status}: its rate limit {whose} is reached; run again later, or with "
        "a token."
    )


def github_status(status: int) -> str:
    return f"GitHub answered {status} to a request; nothing was kept from the read."


GITHUB_NO_ANSWER = (
    "a request to GitHub got no answer (the connection failed, closed or took over 30 "
    "seconds); nothing was kept from the read."
)
GITHUB_TOO_LARGE = "an answer from GitHub was over 64 MiB; nothing was kept from the read."
GITHUB_SHAPE = (
    "an answer from GitHub was not JSON of the expected shape; nothing was kept from the read."
)
