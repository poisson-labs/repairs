"""`gather` and `confirm`: the two functions of the report that run git or open a file."""

from __future__ import annotations

import json
import os
import stat
import tempfile
from collections.abc import Iterable

from poisson_repairs._saved import one_writer
from poisson_repairs.collect import Collected, CollectError, GitHubAccess, collect
from poisson_repairs.collect._git import Git
from poisson_repairs.collect._history import (
    batch_check,
    branch_from_head,
    cat_file,
    check_repository,
    read_commits,
    resolve_branch,
    title,
)
from poisson_repairs.collect._records import (
    BRANCH_NOT_NAME,
    NOT_A_CHECKOUT,
    is_id,
    is_name,
)

from ._files import PAIRS_MAX, load_pairs, load_settings
from ._records import (
    CONFIRMED_FILE,
    CONFIRMED_NOT_WRITTEN,
    CONFIRMED_TOO_LARGE,
    NO_WORKING_TREE,
    PAIR_EQUAL,
    PAIR_NOT_IDS,
    PAIR_NOT_LANDINGS,
    PAIR_ORDER,
    SETTINGS_FILE,
    SUGGESTIONS_FILE,
    Inputs,
    ReportError,
    keep_waiting,
    pairs_file,
    pairs_unreadable,
)


def gather(
    checkout: str | os.PathLike[str],
    *,
    repo: str | None,
    branch: str | None,
    github: GitHubAccess | None,
) -> Inputs:
    """Everything a report of one branch is computed from. Takes what `collect` takes and calls
    it; reads `.poisson/repairs.toml` and the confirmed pairs from the tree of the branch's head,
    so that one head gives one answer; and reads the suggested pairs, and how many confirmed pairs
    are not committed there yet, from the working tree. A refusal of `collect` passes through
    unchanged."""
    return read(checkout, repo=repo, branch=branch, github=github, suggestions=True)


def read(
    checkout: str | os.PathLike[str],
    *,
    repo: str | None,
    branch: str | None,
    github: GitHubAccess | None,
    suggestions: bool,
) -> Inputs:
    """`gather`, reading the working tree's two pairs files only when `suggestions` is set: they
    change nothing in the result document, so a run that prints only the document leaves the
    working tree unread."""
    collected: Collected = collect(checkout, repo=repo, branch=branch, github=github)
    folder = os.fspath(checkout)
    head = collected.document.head
    settings: bytes | None = None
    confirmed: bytes | None = None
    top: str | None = None
    try:
        with Git(folder, environ=os.environ) as git:
            if suggestions:
                top = _working_tree(git)
            if head is not None:
                git.open()
                (kind, settings_data), (other, confirmed_data) = cat_file(
                    git, [f"{head}:{path}".encode() for path in (SETTINGS_FILE, CONFIRMED_FILE)]
                )
                settings = settings_data if kind == "blob" else None
                confirmed = confirmed_data if other == "blob" else None
    except CollectError as error:
        raise _own(error) from None
    suggested = _file(top, SUGGESTIONS_FILE, kind="suggestions") if top is not None else None
    inputs = Inputs(
        collected=collected,
        settings=load_settings(settings),
        confirmed=load_pairs(confirmed, kind="confirmed"),
        suggestions=load_pairs(suggested, kind="suggestions"),
    )
    if top is not None:
        keep_waiting(inputs, _not_committed(top, inputs.confirmed))
    return inputs


def _not_committed(top: str, committed: tuple[tuple[str, str], ...]) -> int:
    """How many pairs the working tree's confirmed file holds that the measured head's does not.
    A file that cannot be read gives none: only what is committed is counted, so only a committed
    file is refused."""
    try:
        held = load_pairs(_file(top, CONFIRMED_FILE, kind="confirmed"), kind="confirmed")
    except ReportError:
        return 0
    return len(set(held) - set(committed))


def titles(checkout: str | os.PathLike[str], ids: Iterable[str]) -> dict[str, str]:
    """The title of each landing named, from its commit's own message as git holds it."""
    try:
        with Git(os.fspath(checkout), environ=os.environ) as git:
            git.open()
            commits = read_commits(git, ids)
    except CollectError as error:
        raise _own(error) from None
    return {ident: title(commit.message) for ident, commit in commits.items()}


def confirm(
    checkout: str | os.PathLike[str],
    *,
    branch: str | None,
    repairing: str,
    repaired: str,
) -> bool:
    """Record that the landing `repairing` repaired the earlier landing `repaired`: one line
    appended to `.poisson/repairs/confirmed.jsonl` in the working tree, written whole. Returns
    whether a line was written; a pair already there is not written again. It reads the branch's
    first-parent line with git, reads nothing of GitHub and commits nothing: the pair is counted
    once the file is committed on the measured branch."""
    if not isinstance(checkout, (str, os.PathLike)):
        raise TypeError("checkout is not a text or a path")
    folder = os.fspath(checkout)
    if not isinstance(folder, str):
        raise TypeError("checkout is not a text path")
    if branch is not None and not isinstance(branch, str):
        raise TypeError("branch is not a text or None")
    if not isinstance(repairing, str) or not isinstance(repaired, str):
        raise TypeError("a landing is not given as a text")
    if branch is not None and not is_name(branch):
        raise CollectError(BRANCH_NOT_NAME, reason="branch")
    if not is_id(repairing) or not is_id(repaired):
        raise ReportError(PAIR_NOT_IDS, reason="pair")
    if repairing == repaired:
        raise ReportError(PAIR_EQUAL, reason="pair")
    if not os.path.isdir(folder):
        raise CollectError(NOT_A_CHECKOUT, reason="not_a_checkout")

    try:
        with Git(folder, environ=os.environ) as git:
            top = _working_tree(git)
            git.open()
            check_repository(git)
            name = branch if branch is not None else branch_from_head(git)
            tip = resolve_branch(git, name)
            place: dict[str, int] = {}
            # An id that names no commit of this repository is no landing: the branch's line
            # is read only for two commits.
            found = batch_check(git, [repairing.encode("ascii"), repaired.encode("ascii")])
            commits = all(one is not None and one[1] == "commit" for one in found)
            if tip is not None and commits:
                _, out = git.run("rev-list", "--first-parent", "--reverse", "--end-of-options", tip)
                place = {row.decode("ascii", "replace"): n for n, row in enumerate(out.split())}
    except CollectError as error:
        raise _own(error) from None
    if repairing not in place or repaired not in place:
        raise ReportError(PAIR_NOT_LANDINGS, reason="pair")
    if place[repaired] >= place[repairing]:
        raise ReportError(PAIR_ORDER, reason="pair")
    if top is None:
        raise ReportError(NO_WORKING_TREE, reason="git")

    held = _file(top, CONFIRMED_FILE, kind="confirmed")
    if (repairing, repaired) in load_pairs(held, kind="confirmed"):
        return False
    line = json.dumps({"from": repairing, "to": repaired}, ensure_ascii=True) + "\n"
    target = _path(top, CONFIRMED_FILE)
    folder = os.path.dirname(target)
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError:
        raise ReportError(CONFIRMED_NOT_WRITTEN, reason="confirmed") from None
    # No other run writes the file between this read and the rename, so the pair goes after
    # every pair another run recorded meanwhile.
    with one_writer(folder):
        held = _file(top, CONFIRMED_FILE, kind="confirmed")
        if (repairing, repaired) in load_pairs(held, kind="confirmed"):
            return False
        data = (held or b"") + line.encode("ascii")
        if len(data) > PAIRS_MAX:
            raise ReportError(CONFIRMED_TOO_LARGE, reason="confirmed")
        _write(target, data)
    return True


def _own(error: CollectError) -> Exception:
    """A git command this module ran itself that failed is the report's refusal; every other
    refusal is the collector's and stays as it is."""
    if error.reason == "git":
        return ReportError(str(error), reason="git")
    return error


def _working_tree(git: Git) -> str | None:
    """The top folder of the working tree the checkout folder is in, or None when the
    repository has none there. Asked before git is pointed away from the working tree."""
    code, out = git.run("rev-parse", "--show-toplevel", ok=None)
    found = out.rstrip(b"\n")
    if code != 0 or not found:
        return None
    return os.fsdecode(found)


def _path(top: str, name: str) -> str:
    return os.path.join(top, *name.split("/"))


def _file(top: str, name: str, *, kind: str) -> bytes | None:
    """The bytes of a pairs file of the working tree, or None when there is none. One over the
    size a pairs file may have is refused unread."""
    path = _path(top, name)
    try:
        found = os.stat(path)
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError:
        raise ReportError(pairs_unreadable(kind), reason=kind) from None
    if not stat.S_ISREG(found.st_mode):
        raise ReportError(pairs_unreadable(kind), reason=kind)
    if found.st_size > PAIRS_MAX:
        raise ReportError(pairs_file(kind), reason=kind)
    try:
        with open(path, "rb") as file:
            return file.read(PAIRS_MAX + 1)
    except OSError:
        raise ReportError(pairs_unreadable(kind), reason=kind) from None


def _write(target: str, data: bytes) -> None:
    """Write `data` to `target` whole: to a temporary file in the same folder, renamed over the
    target. A failure leaves the earlier file, or none, and no temporary file."""
    folder = os.path.dirname(target)
    try:
        handle, temporary = tempfile.mkstemp(prefix=".poisson-repairs-", suffix=".tmp", dir=folder)
    except OSError:
        raise ReportError(CONFIRMED_NOT_WRITTEN, reason="confirmed") from None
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
            raise ReportError(CONFIRMED_NOT_WRITTEN, reason="confirmed") from None
        raise
