"""`append`: one result line for the branch's head, added to a results file on a branch of
`origin` or on disk; never changing a line that is there.

A results branch is read from `origin` alone, with `git ls-remote` and `git fetch`, and written
with git's plumbing: `hash-object`, `mktree`, `commit-tree` and a `git push` that is never
forced. Nothing local moves: no local branch is made or read, the index and the working tree are
left alone, and the fetch writes no ref. What is left behind is objects in the object store and
`FETCH_HEAD`.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import tempfile
from dataclasses import dataclass

from poisson_repairs._saved import one_writer
from poisson_repairs.collect import CollectError, GitHubAccess
from poisson_repairs.collect._collect import api_url_is_valid
from poisson_repairs.collect._git import READ_ONLY, Git
from poisson_repairs.collect._history import (
    batch_check,
    branch_from_head,
    cat_file,
    check_repository,
    resolve_branch,
    slug_from_origin,
)
from poisson_repairs.collect._records import (
    API_URL,
    BRANCH_NOT_NAME,
    NOT_A_CHECKOUT,
    REPO_NOT_SLUG,
    NotShown,
    github_access,
    is_id,
    is_name,
    is_slug,
)
from poisson_repairs.report import Inputs, Report, ReportError, report
from poisson_repairs.report._gather import read
from poisson_repairs.report._records import EMPTY, RESULTS_UNREADABLE
from poisson_repairs.report._report import _earlier_lines

from ._records import (
    MOVED,
    NO_REMOTE,
    NOT_READ,
    OUT_FOLDER,
    OUT_WRITE,
    PUSH,
    REMOTE_UNREAD,
    RESULTS_FILE,
    TARGET,
    TO,
    WHO_EMAIL,
    WHO_NAME,
    WRITES,
    Appended,
    AppendError,
    is_target_name,
)

#: Settings given to the git commands that reach `origin`, so that the caller's own settings
#: cannot sign, prune, run maintenance or follow tags and submodules along the way.
_FETCH_SETTINGS = (
    "gc.auto=0",
    "maintenance.auto=false",
    "fetch.prune=false",
    "fetch.pruneTags=false",
    "fetch.recurseSubmodules=false",
    "fetch.writeCommitGraph=false",
)
_PUSH_SETTINGS = (
    "push.gpgSign=false",
    "push.followTags=false",
    "push.recurseSubmodules=no",
    "gc.auto=0",
    "maintenance.auto=false",
)

GIT_WRITE = "a git command failed while writing the results branch."

#: How many pushes a run makes at most: the first, and one after another run got there first.
_PUSHES = 2


@dataclass(frozen=True)
class _Target:
    """Where the line goes: a branch of `origin`, or a file on disk."""

    kind: str
    name: str


@dataclass(frozen=True)
class _Held:
    """A results file as it stands: its bytes (empty for none), and on a branch, the tip it was
    read from (None when the branch is not there)."""

    data: bytes
    tip: str | None


def parse_target(to: str) -> _Target:
    """`branch:<name>` or `file:<path>`, checked before git is run."""
    kind, colon, rest = to.partition(":")
    if colon != ":" or kind not in ("branch", "file") or rest == "":
        raise AppendError(TO, reason="to")
    if kind == "branch" and not is_target_name(rest):
        raise AppendError(TO, reason="to")
    if kind == "file" and "\x00" in rest:
        raise AppendError(TO, reason="to")
    return _Target(kind, rest)


def append(
    checkout: str | os.PathLike[str],
    *,
    repo: str | None,
    branch: str | None,
    github: GitHubAccess | None,
    to: str,
) -> Appended:
    """Add this head's result line to the results file `to` names (`branch:<name>` or
    `file:<path>`), unless the file already holds a line for this repo, branch and head.

    Takes what `collect` takes. The line is computed with GitHub read, inference off and the
    settings committed at the head; with `github` None it is refused (`not_read`). A refusal of
    `collect` or of the report passes through unchanged, but for the sentence of a
    repository GitHub does not show: `collect`'s names an option this takes none of."""
    return run(checkout, repo=repo, branch=branch, github=github, to=to)[0]


def run(
    checkout: str | os.PathLike[str],
    *,
    repo: str | None,
    branch: str | None,
    github: GitHubAccess | None,
    to: str,
) -> tuple[Appended, Report | None]:
    """`append`, also returning the report the written line came from (None when nothing was
    written), so the command can print it."""
    if not isinstance(checkout, (str, os.PathLike)):
        raise TypeError("checkout is not a text or a path")
    folder = os.fspath(checkout)
    if not isinstance(folder, str):
        raise TypeError("checkout is not a text path")
    if repo is not None and not isinstance(repo, str):
        raise TypeError("repo is not a text or None")
    if branch is not None and not isinstance(branch, str):
        raise TypeError("branch is not a text or None")
    if github is not None and not isinstance(github, GitHubAccess):
        raise TypeError("github is not a GitHubAccess or None")
    if not isinstance(to, str):
        raise TypeError("to is not a text")

    target = parse_target(to)
    if target.kind == "branch" and branch is not None and branch == target.name:
        raise AppendError(TO, reason="to")
    if repo is not None and not is_slug(repo):
        raise CollectError(REPO_NOT_SLUG, reason="repo")
    if branch is not None and not is_name(branch):
        raise CollectError(BRANCH_NOT_NAME, reason="branch")
    if github is None:
        raise AppendError(NOT_READ, reason="not_read")
    if not api_url_is_valid(github.api_url):
        raise CollectError(API_URL, reason="api_url")
    if not os.path.isdir(folder):
        raise CollectError(NOT_A_CHECKOUT, reason="not_a_checkout")

    allowed = READ_ONLY | WRITES if target.kind == "branch" else READ_ONLY
    with Git(folder, environ=os.environ, allowed=allowed) as git:
        git.open()
        check_repository(git)
        if target.kind == "branch":
            code, _ = git.run("config", "--get", "remote.origin.url", ok=(0, 1))
            if code != 0:
                raise AppendError(NO_REMOTE, reason="remote")
        slug = repo if repo is not None else slug_from_origin(git)
        name = branch if branch is not None else branch_from_head(git)
        if target.kind == "branch" and name == target.name:
            raise AppendError(TO, reason="to")
        head = resolve_branch(git, name)
        if head is None:
            raise ReportError(EMPTY, reason="empty")
        return _Run(git, folder, target, slug=slug, name=name, head=head).go(github)


class _Run:
    """One run of `append` against one target."""

    def __init__(
        self, git: Git, folder: str, target: _Target, *, slug: str, name: str, head: str
    ) -> None:
        self.git = git
        self.folder = folder
        self.target = target
        self.slug = slug
        self.name = name
        self.head = head

    def go(self, github: GitHubAccess) -> tuple[Appended, Report | None]:
        held = self.read()
        found = self.line_for(held.data, self.head)
        if found is not None:
            return Appended(head=self.head, written=False, line=found), None

        # The repo and the branch are the ones found above, whatever is checked out by now.
        # GitHub is read once; a retry computes the line again against the file as it then is.
        try:
            inputs = read(
                self.folder, repo=self.slug, branch=self.name, github=github, suggestions=False
            )
        except NotShown as error:
            sentence = github_access(error.status, token=error.token, offline=False)
            raise CollectError(sentence, reason=error.reason) from None
        head = inputs.collected.document.head
        if head is None:
            raise ReportError(EMPTY, reason="empty")
        if self.target.kind == "file":
            return self.write_file(inputs, head)
        for attempt in range(1, _PUSHES + 1):
            found = self.line_for(held.data, head)
            if found is not None:
                return Appended(head=head, written=False, line=found), None
            made = report(inputs, inferred=False, earlier=held.data)
            data = held.data + made.line.encode("ascii") + b"\n"
            commit = self.commit(data, parent=held.tip, line=made.line, head=head)
            if self.push(commit):
                return Appended(head=head, written=True, line=made.line), made
            if attempt == _PUSHES:
                raise AppendError(MOVED, reason="moved")
            now = self.remote_tip()
            if now == held.tip:
                raise AppendError(PUSH, reason="push")
            held = self.read()
        raise AssertionError("unreachable")  # pragma: no cover

    def write_file(self, inputs: Inputs, head: str) -> tuple[Appended, Report | None]:
        """Add the line to a file on disk. No other run writes the file between the read here and
        the rename, so the line goes after every line another run added while GitHub was read."""
        with one_writer(os.path.dirname(os.path.abspath(self.target.name))):
            held = self.read()
            found = self.line_for(held.data, head)
            if found is not None:
                return Appended(head=head, written=False, line=found), None
            made = report(inputs, inferred=False, earlier=held.data)
            _write(self.target.name, held.data + made.line.encode("ascii") + b"\n")
            return Appended(head=head, written=True, line=made.line), made

    # --- reading the file ------------------------------------------------------------------------

    def read(self) -> _Held:
        """The results file as it stands, checked as a file of earlier lines is: a file that
        cannot be read is refused and left exactly as it was."""
        if self.target.kind == "file":
            held = _Held(_read_file(self.target.name), None)
        else:
            held = self.read_branch()
        _earlier_lines(held.data, repo=self.slug, branch=self.name, head=self.head)
        return held

    def line_for(self, data: bytes, head: str) -> str | None:
        """The line already there for this repo, branch and head, as it is in the file."""
        for row in data.split(b"\n")[:-1]:
            value = json.loads(row)
            if (
                value["repo"].lower() == self.slug.lower()
                and value["branch"] == self.name
                and value["head"] == head
            ):
                return row.decode("utf-8")
        return None

    def remote_tip(self) -> str | None:
        """The tip of the results branch on `origin`, or None when it is not there."""
        ref = f"refs/heads/{self.target.name}"
        code, out = self.git.run("ls-remote", "origin", ref, ok=None)
        if code != 0:
            raise AppendError(REMOTE_UNREAD, reason="remote")
        for row in out.split(b"\n"):
            commit, tab, named = row.partition(b"\t")
            if tab and named.decode("utf-8", "replace") == ref:
                tip = commit.decode("ascii", "replace")
                if not is_id(tip):
                    raise AppendError(REMOTE_UNREAD, reason="remote")
                return tip
        return None

    def read_branch(self) -> _Held:
        tip = self.remote_tip()
        if tip is None:
            return _Held(b"", None)
        # `--refmap=` with no value: the fetch updates no remote-tracking ref, only FETCH_HEAD.
        code, _ = self.git.run(
            "fetch",
            "--quiet",
            "--no-tags",
            "--no-recurse-submodules",
            "--refmap=",
            "origin",
            f"refs/heads/{self.target.name}",
            ok=None,
            settings=_FETCH_SETTINGS,
        )
        if code != 0:
            raise AppendError(REMOTE_UNREAD, reason="remote")
        found = batch_check(self.git, [tip.encode("ascii")])
        if found[0] is None or found[0][1] != "commit":
            raise AppendError(REMOTE_UNREAD, reason="remote")
        ((kind, tree),) = cat_file(self.git, [f"{tip}^{{tree}}".encode("ascii")])
        if kind != "tree" or not _only_the_file(tree):
            raise AppendError(TARGET, reason="target")
        ((kind, data),) = cat_file(self.git, [f"{tip}:{RESULTS_FILE}".encode("ascii")])
        if kind != "blob":
            raise AppendError(TARGET, reason="target")
        return _Held(data, tip)

    # --- writing the branch ----------------------------------------------------------------------

    def commit(self, data: bytes, *, parent: str | None, line: str, head: str) -> str:
        """A commit whose tree is the one file, on top of `parent`, by nobody, dated as the
        line's `as_of`. Signed by nothing, whatever the caller's settings say."""
        _, out = self.git.run("hash-object", "-w", "--stdin", "--no-filters", feed=data)
        blob = out.strip().decode("ascii", "replace")
        _, out = self.git.run("mktree", feed=f"100644 blob {blob}\t{RESULTS_FILE}\n".encode())
        tree = out.strip().decode("ascii", "replace")
        stamp = f"{_seconds(json.loads(line)['as_of'])} +0000"
        who = {
            "GIT_AUTHOR_NAME": WHO_NAME,
            "GIT_AUTHOR_EMAIL": WHO_EMAIL,
            "GIT_AUTHOR_DATE": stamp,
            "GIT_COMMITTER_NAME": WHO_NAME,
            "GIT_COMMITTER_EMAIL": WHO_EMAIL,
            "GIT_COMMITTER_DATE": stamp,
        }
        parents = ["-p", parent] if parent is not None else []
        _, out = self.git.run(
            "commit-tree",
            "--no-gpg-sign",
            *parents,
            "-m",
            f"poisson-repairs: results for {head}",
            tree,
            env=who,
        )
        commit = out.strip().decode("ascii", "replace")
        if not is_id(commit):
            raise ReportError(GIT_WRITE, reason="git")
        return commit

    def push(self, commit: str) -> bool:
        """Push the commit to the results branch, never forced. git's own words are not read."""
        code, _ = self.git.run(
            "push",
            "--quiet",
            "--no-verify",
            "origin",
            f"{commit}:refs/heads/{self.target.name}",
            ok=None,
            settings=_PUSH_SETTINGS,
        )
        return code == 0


def _only_the_file(tree: bytes) -> bool:
    """A tree object of exactly one entry: a regular file named `results.jsonl`."""
    space = tree.find(b" ")
    nul = tree.find(b"\x00", space + 1)
    if space < 0 or nul < 0 or len(tree) != nul + 1 + 20:
        return False
    mode, name = tree[:space], tree[space + 1 : nul]
    return mode in (b"100644", b"100755") and name == RESULTS_FILE.encode()


def _seconds(stamp: str) -> int:
    """A time as the document writes it, `...Z`, as whole seconds since the epoch."""
    moment = dt.datetime.fromisoformat(stamp[:-1]).replace(tzinfo=dt.UTC)
    return int(moment.timestamp())


# --- the file target ----------------------------------------------------------------------------


def _read_file(path: str) -> bytes:
    """The bytes of the results file, or empty when there is none. Its folder must exist."""
    target = os.path.abspath(path)
    if not os.path.isdir(os.path.dirname(target)):
        raise AppendError(OUT_FOLDER, reason="out")
    try:
        with open(target, "rb") as file:
            return file.read()
    except FileNotFoundError:
        return b""
    except OSError:
        raise ReportError(RESULTS_UNREADABLE, reason="results") from None


def _write(path: str, data: bytes) -> None:
    """Write `data` to `path` whole: to a temporary file in the same folder, renamed over the
    target. A failure leaves the earlier file, or none, and no temporary file."""
    target = os.path.abspath(path)
    folder = os.path.dirname(target)
    try:
        handle, temporary = tempfile.mkstemp(prefix=".poisson-repairs-", suffix=".tmp", dir=folder)
    except OSError:
        raise AppendError(OUT_WRITE, reason="out") from None
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        mask = os.umask(0o022)
        os.umask(mask)
        os.chmod(temporary, 0o666 & ~mask)
        os.replace(temporary, target)
    except BaseException as error:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        if isinstance(error, OSError):
            raise AppendError(OUT_WRITE, reason="out") from None
        raise
