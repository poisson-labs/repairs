"""`init`: write the workflow and the settings template into the working tree, and commit
nothing. It reads nothing of GitHub and runs no git subcommand but `rev-parse` and
`symbolic-ref`."""

from __future__ import annotations

import contextlib
import os
import tempfile

from poisson_repairs.collect._git import Git
from poisson_repairs.collect._history import current_branch

from ._records import (
    BRANCH_BESIDE_RESULTS,
    BRANCH_DETACHED,
    BRANCH_IS_RESULTS,
    BRANCH_RULE,
    CONFIG_PATH,
    DEFAULT_TO,
    EXISTS,
    INIT_NO_TREE,
    INIT_OUT,
    WORKFLOW_PATH,
    AppendError,
    Inited,
    is_branch_name,
)
from ._templates import CONFIG_TEXT, workflow_text

#: The only subcommands `init` runs.
_ALLOWED = frozenset({"rev-parse", "symbolic-ref"})


def init(checkout: str | os.PathLike[str], *, branch: str | None) -> Inited:
    """Write `.github/workflows/poisson-repairs.yml` (`workflow_text` for the branch) and
    `.poisson/repairs.toml` (a template in which every line is a comment) at the top of the
    working tree `checkout` is in. `branch` is the branch to measure, or None for the one checked
    out. The branch the results are kept on is refused, and so is one whose name starts with that
    name and a slash (`branch`). A workflow already there with the same bytes is left; one with
    other bytes is refused (`exists`) and nothing is written. A settings file already there is
    never changed."""
    return write_both(checkout, branch=branch)[0]


def write_both(checkout: str | os.PathLike[str], *, branch: str | None) -> tuple[Inited, str]:
    """`init`, which also says which branch it wrote the workflow for."""
    if not isinstance(checkout, (str, os.PathLike)):
        raise TypeError("checkout is not a text or a path")
    folder = os.fspath(checkout)
    if not isinstance(folder, str):
        raise TypeError("checkout is not a text path")
    if branch is not None and not isinstance(branch, str):
        raise TypeError("branch is not a text or None")
    if branch is not None and not is_branch_name(branch):
        raise AppendError(BRANCH_RULE, reason="branch")
    if not os.path.isdir(folder):
        raise AppendError(INIT_NO_TREE, reason="out")

    with Git(folder, environ=os.environ, allowed=_ALLOWED, probe=False) as git:
        code, out = git.run("rev-parse", "--show-toplevel", ok=None)
        top = os.fsdecode(out.rstrip(b"\n"))
        if code != 0 or not top:
            raise AppendError(INIT_NO_TREE, reason="out")
        name = branch if branch is not None else current_branch(git)
    if name is None:
        raise AppendError(BRANCH_DETACHED, reason="branch")
    if not is_branch_name(name):
        raise AppendError(BRANCH_RULE, reason="branch")
    # The workflow appends to the default results branch, and `append` refuses a measured
    # branch that is its own target: such a workflow would fail on every push.
    results = DEFAULT_TO.removeprefix("branch:")
    if name == results:
        raise AppendError(BRANCH_IS_RESULTS, reason="branch")
    # Nor can git hold both branches: one name would be a file and a folder at once.
    if name.startswith(results + "/"):
        raise AppendError(BRANCH_BESIDE_RESULTS, reason="branch")

    text = workflow_text(name).encode("ascii")
    workflow = os.path.join(top, *WORKFLOW_PATH.split("/"))
    config = os.path.join(top, *CONFIG_PATH.split("/"))

    write_workflow = True
    if os.path.lexists(workflow):
        if not os.path.isfile(workflow) or os.path.islink(workflow):
            raise AppendError(EXISTS, reason="exists")
        try:
            with open(workflow, "rb") as file:
                held = file.read(len(text) + 1)
        except OSError:
            raise AppendError(INIT_OUT, reason="out") from None
        if held != text:
            raise AppendError(EXISTS, reason="exists")
        write_workflow = False
    write_config = not os.path.lexists(config)

    made: list[str] = []
    written: list[tuple[str, os.stat_result]] = []
    try:
        if write_workflow:
            _write_new(workflow, text, top=top, made=made, written=written)
        if write_config:
            _write_new(config, CONFIG_TEXT.encode("ascii"), top=top, made=made, written=written)
    except BaseException as error:
        _take_back(made, written)
        if isinstance(error, OSError):
            raise AppendError(INIT_OUT, reason="out") from None
        raise
    return Inited(workflow_written=write_workflow, config_written=write_config), name


def _take_back(made: list[str], written: list[tuple[str, os.stat_result]]) -> None:
    """Undo what a stopped run did, and nothing another program did meanwhile: a file goes while
    it is still the one this run wrote, and a folder this run made goes while it is empty."""
    for path, wrote in written:
        with contextlib.suppress(OSError):
            held = os.lstat(path)
            if os.path.samestat(held, wrote) and held.st_mtime_ns == wrote.st_mtime_ns:
                os.unlink(path)
    for folder in reversed(made):
        with contextlib.suppress(OSError):
            os.rmdir(folder)


def _write_new(
    path: str,
    data: bytes,
    *,
    top: str,
    made: list[str],
    written: list[tuple[str, os.stat_result]],
) -> None:
    """Write a file that is not there yet, whole, making its folders. Each folder made is noted in
    `made`, and the file in `written`, just before it is there, so that a run stopped at any
    moment knows of it."""
    folder = os.path.dirname(path)
    missing: list[str] = []
    walk = folder
    while not os.path.isdir(walk) and walk != top:
        missing.append(walk)
        walk = os.path.dirname(walk)
    for one in reversed(missing):
        made.append(one)
        try:
            os.mkdir(one)
        except OSError:
            made.pop()  # another program made it first
            raise
    handle, temporary = tempfile.mkstemp(prefix=".poisson-repairs-", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        mask = os.umask(0o022)
        os.umask(mask)
        os.chmod(temporary, 0o666 & ~mask)
        written.append((path, os.stat(temporary)))
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
