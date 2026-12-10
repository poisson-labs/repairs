"""Running git, read only.

Every call goes through `Git.run`. It runs `git` from the path with no pager,
`GIT_OPTIONAL_LOCKS=0`, replace refs and grafts off, and the settings that would change what is
read held at git's defaults. It never runs a subcommand outside `READ_ONLY`. Once the repository
is found, git is pointed at its git folder with an empty working tree and no index of its own, so
nothing of the checkout's working tree or index is read and nothing there is written.

git's own standard error is never read: a failed call is one fixed sentence.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from collections.abc import Mapping
from types import TracebackType

from ._records import GIT_FAILED, GIT_MISSING, GIT_OLD, NOT_A_CHECKOUT, CollectError

READ_ONLY = frozenset(
    {
        "version",
        "rev-parse",
        "symbolic-ref",
        "config",
        "rev-list",
        "log",
        "diff-tree",
        "diff",
        "blame",
        "for-each-ref",
        "merge-base",
        "cat-file",
    }
)

#: The oldest git the collector reads with: the first with `--end-of-options`.
OLDEST = (2, 24)

#: The first git with `--attr-source`, so that `.gitattributes` is read from the commit itself.
ATTR_SOURCE = (2, 40)

#: Variables of the caller's environment that would point git at another repository, another
#: index or another object store, or add settings or programs to what it reads.
_DROPPED = frozenset(
    {
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_COMMON_DIR",
        "GIT_NAMESPACE",
        "GIT_PREFIX",
        "GIT_REPLACE_REF_BASE",
        "GIT_SHALLOW_FILE",
        "GIT_EXTERNAL_DIFF",
        "GIT_DIFF_OPTS",
        "GIT_ATTR_SOURCE",
        "GIT_CONFIG_PARAMETERS",
        "GIT_CONFIG_COUNT",
        "GIT_GLOB_PATHSPECS",
        "GIT_NOGLOB_PATHSPECS",
        "GIT_ICASE_PATHSPECS",
        "GIT_QUARANTINE_PATH",
        "GIT_TRACE",
        "GIT_TRACE2",
        "GIT_TRACE2_EVENT",
        "GIT_TRACE2_PERF",
    }
)

#: Set on every call: no lock files, no replace refs, no grafts, no pager, no prompt, no system
#: attributes file, and pathspecs read as literal paths.
_SET = {
    "GIT_OPTIONAL_LOCKS": "0",
    "GIT_NO_REPLACE_OBJECTS": "1",
    "GIT_GRAFT_FILE": os.devnull,
    "GIT_PAGER": "cat",
    "PAGER": "cat",
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_ATTR_NOSYSTEM": "1",
    "GIT_LITERAL_PATHSPECS": "1",
}

#: Settings held at git's defaults wherever the git in use reads them: the diff algorithm and its
#: indent heuristic (both change which old lines a change is said to touch, and so blame's line
#: counts), and no attributes file of the user's own.
_PINNED = (
    "-c",
    "diff.algorithm=myers",
    "-c",
    "diff.indentHeuristic=true",
    "-c",
    f"core.attributesFile={os.devnull}",
)

_VERSION = re.compile(rb"git version (\d+)\.(\d+)")

Arg = str | bytes


def _environment(base: Mapping[str, str]) -> dict[str, str]:
    env = {
        key: value
        for key, value in base.items()
        if key not in _DROPPED and not key.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))
    }
    env.update(_SET)
    return env


class Git:
    """git, run read only against one repository. Use it as a context manager: it holds an
    empty folder that stands in for the working tree, removed on exit.

    `allowed` is the set of subcommands this instance may run, `READ_ONLY` unless a caller that
    writes names more. With `probe` off, `git version` is not run and the floor is not checked:
    for a caller that runs only `rev-parse` and `symbolic-ref`."""

    def __init__(
        self,
        folder: str,
        *,
        environ: Mapping[str, str],
        allowed: frozenset[str] = READ_ONLY,
        probe: bool = True,
    ) -> None:
        program = shutil.which("git", path=environ.get("PATH", os.defpath))
        if program is None:
            raise CollectError(GIT_MISSING, reason="git")
        self._program = program
        self._env = _environment(environ)
        self._cwd = folder
        self._empty: str | None = None
        self._allowed = allowed
        self.version = self._version() if probe else OLDEST
        if self.version < OLDEST:
            raise CollectError(GIT_OLD, reason="git")

    # --- life ------------------------------------------------------------------------------------

    def __enter__(self) -> Git:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        if self._empty is not None:
            shutil.rmtree(self._empty, ignore_errors=True)
            self._empty = None

    def open(self) -> None:
        """Find the repository the folder is in and point every later call at its git folder,
        with an empty folder for a working tree and an index that does not exist."""
        code, out = self.run("rev-parse", "--absolute-git-dir", ok=None)
        found = out.rstrip(b"\n")
        if code != 0 or not found:
            raise CollectError(NOT_A_CHECKOUT, reason="not_a_checkout")
        self._empty = tempfile.mkdtemp(prefix="poisson-repairs-")
        self._env["GIT_DIR"] = os.fsdecode(found)
        self._env["GIT_WORK_TREE"] = self._empty
        self._env["GIT_INDEX_FILE"] = os.path.join(self._empty, "index")
        self._cwd = self._empty

    # --- running ---------------------------------------------------------------------------------

    def run(
        self,
        sub: str,
        *args: Arg,
        feed: bytes | None = None,
        ok: tuple[int, ...] | None = (0,),
        attr_source: str | None = None,
        settings: tuple[str, ...] = (),
        env: Mapping[str, str] | None = None,
    ) -> tuple[int, bytes]:
        """Run `git <sub> <args>` and return its exit code and standard output. Any exit code
        outside `ok` (None: any at all) refuses the run with reason `git`. `settings` are more
        `-c name=value` pairs, given before the subcommand; `env` sets variables for this one
        call."""
        # Imported here: on POSIX it loads `select` and `selectors`, which importing the
        # package must not.
        import subprocess

        if sub not in self._allowed:
            raise AssertionError("not a git subcommand this caller may run")
        head: list[Arg] = [self._program, "--no-pager", *_PINNED]
        for setting in settings:
            head += ["-c", setting]
        if attr_source is not None and self.version >= ATTR_SOURCE:
            head.append(f"--attr-source={attr_source}")
        try:
            done = subprocess.run(
                [*head, sub, *args],
                cwd=self._cwd,
                env=self._env if env is None else {**self._env, **env},
                input=feed if feed is not None else b"",
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        except (OSError, ValueError):
            raise CollectError(GIT_FAILED, reason="git") from None
        if ok is not None and done.returncode not in ok:
            raise CollectError(GIT_FAILED, reason="git")
        return done.returncode, done.stdout

    def _version(self) -> tuple[int, int]:
        _, out = self.run("version")
        found = _VERSION.search(out)
        if found is None:
            raise CollectError(GIT_FAILED, reason="git")
        return int(found.group(1)), int(found.group(2))
