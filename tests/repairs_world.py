"""Real git repositories for the collectors' tests, and the ways a test runs the collector.

A repository is built with the real git in a temporary folder. Every commit and tag is given
its time by the test (a counter that starts at `T0` and moves one hour per commit), and every
author and committer is fixed, so a repository built twice has the same ids and no test depends
on the second it runs in.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path
from typing import Any

GIT = shutil.which("git")

#: The time of the first commit of every test repository: 2023-11-14T22:13:20Z.
T0 = 1_700_000_000
HOUR = 3600
DAY = 86400

WHO = {
    "GIT_AUTHOR_NAME": "Test Author",
    "GIT_AUTHOR_EMAIL": "author@example.invalid",
    "GIT_COMMITTER_NAME": "Test Committer",
    "GIT_COMMITTER_EMAIL": "committer@example.invalid",
}

#: The modules that open a connection, or exist to: the list Graph's import test keeps.
NETWORK_MODULES = (
    "socket", "ssl", "select", "selectors", "socketserver", "asyncio",
    "http.client", "http.server", "urllib.request", "ftplib", "smtplib", "poplib", "imaplib",
    "nntplib", "telnetlib", "xmlrpc.client", "xmlrpc.server", "webbrowser",
    "requests", "urllib3", "httpx", "httpcore", "h11", "h2", "aiohttp", "websockets", "websocket",
    "grpc", "boto3", "botocore", "pycurl", "paramiko",
)

#: The same list for a whole run of the collector. Running git needs `subprocess`, and the
#: standard library's `subprocess` loads `select` and `selectors` on POSIX, so those two cannot
#: be absent once git has run. Neither opens a connection; a run is also held to using no socket.
NETWORK_MODULES_AFTER_GIT = tuple(name for name in NETWORK_MODULES if name not in ("select", "selectors"))

#: The git subcommands the collector may run, and no other.
READ_ONLY = (
    "version", "rev-parse", "symbolic-ref", "config", "rev-list", "log", "diff-tree", "diff", "blame",
    "for-each-ref", "merge-base", "cat-file",
)

#: The keys of the collect line, `poisson-repairs.collect/1`.
LINE_KEYS = (
    "branch", "github", "head", "landings", "near_misses", "releases", "repo", "schema", "skipped_files",
    "tags_skipped", "with_pr",
)


def pkg() -> Any:
    """`poisson_repairs.collect`, imported when a test asks for it."""
    import poisson_repairs.collect as collect

    return collect


def utc(seconds: int) -> dt.datetime:
    return dt.datetime.fromtimestamp(seconds, dt.timezone.utc)


def git_version() -> tuple[int, int]:
    assert GIT is not None, "git is not on the path"
    done = subprocess.run([GIT, "version"], capture_output=True, check=True)
    found = re.search(rb"(\d+)\.(\d+)", done.stdout)
    assert found is not None
    return int(found.group(1)), int(found.group(2))


def lines(word: str, count: int, *, start: int = 1) -> str:
    """`count` numbered lines of text, each different from every other."""
    return "".join(f"{word} {n}\n" for n in range(start, start + count))


class Repo:
    """One repository, built by the test with the real git."""

    def __init__(self, root: Path, *, branch: str = "main", origin: str | None = "https://github.com/acme/shop.git", fmt: str | None = None) -> None:
        assert GIT is not None, "git is not on the path"
        assert git_version() >= (2, 24), "these tests need git 2.24 or newer"
        self.root = root
        self.clock = T0 - HOUR
        root.mkdir(parents=True, exist_ok=True)
        self.git("init", "-q", *([f"--object-format={fmt}"] if fmt else []))
        self.git("symbolic-ref", "HEAD", f"refs/heads/{branch}")
        self.config("core.autocrlf", "false")
        self.config("commit.gpgsign", "false")
        self.config("tag.gpgsign", "false")
        self.config("gc.auto", "0")
        if origin is not None:
            self.config("remote.origin.url", origin)

    # --- running git ---------------------------------------------------------------------------

    def env(self, at: int | None = None, **more: str) -> dict[str, str]:
        when = self.clock if at is None else at
        stamp = f"{when} +0000"
        return {**os.environ, **WHO, "GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp, **more}

    def raw(self, *args: Any, at: int | None = None, feed: bytes | None = None, env: dict[str, str] | None = None, check: bool = True) -> subprocess.CompletedProcess[bytes]:
        done = subprocess.run(
            [GIT, *args], cwd=self.root, env=env or self.env(at), input=feed, capture_output=True, check=False,
            **({} if feed is not None else {"stdin": subprocess.DEVNULL}),
        )
        if check:
            assert done.returncode == 0, (args, done.stderr.decode("utf-8", "replace"))
        return done

    def git(self, *args: Any, at: int | None = None, feed: bytes | None = None, env: dict[str, str] | None = None) -> str:
        return self.raw(*args, at=at, feed=feed, env=env).stdout.decode("utf-8", "surrogateescape").strip()

    def config(self, key: str, value: str) -> None:
        self.git("config", key, value)

    # --- files and commits ---------------------------------------------------------------------

    def path(self, name: str | bytes) -> Path:
        return self.root / os.fsdecode(name)

    def write(self, name: str | bytes, data: str | bytes) -> Path:
        target = self.path(name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)
        return target

    def put(self, files: dict[Any, Any]) -> None:
        for name, data in files.items():
            if data is None:
                self.path(name).unlink()
            else:
                self.write(name, data)

    def move(self, old: str, new: str) -> None:
        """`git mv`, the file's bytes unchanged."""
        self.path(new).parent.mkdir(parents=True, exist_ok=True)
        self.git("mv", old, new)

    def plant(self, name: bytes, data: str | bytes, *, mode: str = "100644") -> None:
        """Stage a file by its path's bytes, with no file in the working tree: a path a file
        system may refuse (bytes that are not UTF-8, a newline) can still be committed. With
        mode 120000 the data is a link's target."""
        blob = self.git("hash-object", "-w", "--stdin", feed=data.encode("utf-8") if isinstance(data, str) else data)
        self.raw("update-index", "--add", "--cacheinfo", mode.encode("ascii") + b"," + blob.encode("ascii") + b"," + name)

    def tick(self, at: int | None = None) -> int:
        self.clock = self.clock + HOUR if at is None else at
        return self.clock

    def commit(self, subject: str | bytes, files: dict[Any, Any] | None = None, *, body: str | bytes | None = None, at: int | None = None, cleanup: str | None = None, env: dict[str, str] | None = None, staged: bool = False) -> str:
        """Write `files` (a None deletes one), stage everything and commit. Returns the id.
        With `staged`, commit what is staged already and leave the working tree out of it."""
        self.put(files or {})
        when = self.tick(at)
        message = subject.encode("utf-8") if isinstance(subject, str) else subject
        if body is not None:
            message += b"\n\n" + (body.encode("utf-8") if isinstance(body, str) else body)
        if not staged:
            self.git("add", "-A", "--", ".")
        self.raw(
            "commit", "-q", "--allow-empty", *([f"--cleanup={cleanup}"] if cleanup else []), "-F", "-",
            feed=message + (b"" if cleanup == "verbatim" else b"\n"), env={**self.env(when), **(env or {})},
        )
        return self.head()

    def head(self, rev: str = "HEAD") -> str:
        return self.git("rev-parse", "--verify", rev + "^{commit}")

    def time_of(self, rev: str) -> dt.datetime:
        return utc(int(self.git("log", "-1", "--format=%ct", rev)))

    def branch(self, name: str, at: str = "HEAD") -> None:
        self.git("checkout", "-q", "-b", name, at)

    def checkout(self, name: str) -> None:
        self.git("checkout", "-q", name)

    def merge(self, name: str, subject: str) -> str:
        """Merge `name` into the current branch with a merge commit."""
        when = self.tick()
        self.git("merge", "-q", "--no-ff", "-m", subject, name, at=when)
        return self.head()

    def squash(self, name: str, subject: str) -> str:
        """Bring `name` in as one squashed commit."""
        self.git("merge", "-q", "--squash", name)
        return self.commit(subject)

    def revert(self, rev: str, *more: str) -> str:
        """`git revert`, with git's own message."""
        when = self.tick()
        self.git("revert", "--no-edit", *more, rev, at=when)
        return self.head()

    def tag(self, name: str, rev: str = "HEAD", *, annotated_at: int | None = None) -> None:
        if annotated_at is None:
            self.git("tag", name, rev)
        else:
            self.git("tag", "-a", "-m", f"Release {name}", name, rev, at=annotated_at)

    def first_parent(self, branch: str = "main") -> list[str]:
        """The branch's first-parent entries, oldest first, as git gives them."""
        return self.git("rev-list", "--first-parent", "--reverse", branch).split()

    def brought(self, rev: str) -> list[str]:
        """The commits `rev` brought to its first parent's line, in git's own order."""
        parents = self.git("log", "-1", "--format=%P", rev).split()
        return self.git("rev-list", rev, *(["--not", parents[0]] if parents else [])).split()


# --- running the collector ----------------------------------------------------------------------


def collect(repo: Repo | Path | str, *, slug: str | None = "acme/shop", branch: str | None = "main", github: Any = None) -> Any:
    """The call, in this process."""
    root = repo.root if isinstance(repo, Repo) else repo
    return pkg().collect(root, repo=slug, branch=branch, github=github)


def access(url: str, token: str | None = None) -> Any:
    return pkg().GitHubAccess(api_url=url, token=token)


@dataclasses.dataclass(frozen=True)
class Done:
    code: int
    raw_out: bytes
    raw_err: bytes

    @property
    def out(self) -> str:
        return self.raw_out.decode("utf-8", "replace")

    @property
    def err(self) -> str:
        return self.raw_err.decode("utf-8", "replace")

    def line(self) -> dict[str, Any]:
        """The collect line, as an object."""
        assert self.code == 0, self.err
        assert self.out.endswith("\n") and self.out.count("\n") == 1, self.out
        got = json.loads(self.out)
        assert isinstance(got, dict)
        return got


def script() -> Path:
    """The installed `poisson-repairs` command."""
    import poisson_repairs  # noqa: F401  (the command exists once the package does)

    found = Path(sysconfig.get_path("scripts")) / "poisson-repairs"
    assert found.exists(), "the poisson-repairs command is not installed beside this interpreter"
    return found


def command(*args: Any, cwd: Path | str, env: dict[str, str] | None = None) -> Done:
    """Run the installed command, as a user's shell would."""
    done = subprocess.run(
        [str(script()), *(os.fspath(a) if isinstance(a, os.PathLike) else a for a in args)], cwd=cwd,
        env={**os.environ, **(env or {})}, capture_output=True, stdin=subprocess.DEVNULL, timeout=600, check=False,
    )
    return Done(done.returncode, done.stdout, done.stderr)


def entry_point() -> tuple[str, str]:
    """The module and the function the installed command calls, read from the installed metadata."""
    import poisson_repairs  # noqa: F401
    from importlib.metadata import entry_points

    found = [e for e in entry_points(group="console_scripts") if e.name == "poisson-repairs"]
    assert len(found) == 1, "the package declares no poisson-repairs command"
    module, _, name = found[0].value.partition(":")
    return module.strip(), name.strip()


#: Runs the command inside one fresh interpreter, after `PREAMBLE` (given by the test), and
#: writes what happened to the file named first: the exit code and every module loaded.
RUNNER = '''
import json, sys
report, module, name, *argv = sys.argv[1:]
PREAMBLE
import importlib
before = set(sys.modules)
target = importlib.import_module(module)
for part in name.split("."):
    target = getattr(target, part)
sys.argv = ["poisson-repairs", *argv]
try:
    code = target()
except SystemExit as stop:
    code = stop.code
code = 0 if code is None else code
with open(report, "w", encoding="utf-8") as handle:
    json.dump({"code": code, "new": sorted(set(sys.modules) - before), "all": sorted(sys.modules)}, handle)
sys.stdout.flush()
sys.exit(code)
'''


def fresh_command(*args: Any, cwd: Path | str, report: Path, preamble: str = "", env: dict[str, str] | None = None) -> tuple[Done, dict[str, Any]]:
    """Run the command whole in a fresh interpreter started with `-I`."""
    module, name = entry_point()
    done = subprocess.run(
        [sys.executable, "-I", "-c", RUNNER.replace("PREAMBLE", preamble), str(report), module, name,
         *(os.fspath(a) if isinstance(a, os.PathLike) else a for a in args)],
        cwd=cwd, env={**os.environ, **(env or {})}, capture_output=True, stdin=subprocess.DEVNULL, timeout=600, check=False,
    )
    seen = json.loads(report.read_text(encoding="utf-8")) if report.exists() else {}
    return Done(done.returncode, done.stdout, done.stderr), seen


def probe(code: str) -> dict[str, Any]:
    """Run `code` in a fresh interpreter started with `-I`; it prints one JSON object."""
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120, check=False)
    assert done.returncode == 0, done.stderr
    got = json.loads(done.stdout)
    assert isinstance(got, dict)
    return got


# --- what a run left behind -----------------------------------------------------------------------


def snapshot(folder: Path) -> dict[str, Any]:
    """Every file and folder under `folder`: a file's bytes and mode, a link's target."""
    seen: dict[str, Any] = {}
    for here, folders, files in os.walk(folder):
        for name in folders + files:
            full = Path(here) / name
            key = os.fsencode(full.relative_to(folder)).decode("latin-1")
            if full.is_symlink():
                seen[key] = ("link", os.readlink(full))
            elif full.is_dir():
                seen[key] = ("folder",)
            else:
                seen[key] = ("file", full.stat().st_mode & 0o777, full.read_bytes())
    return seen


def names(folder: Path) -> list[str]:
    return sorted(snapshot(folder))


def refused(done: Done, *, out: Path | None = None) -> str:
    """A refusal by the command: one line on standard error, nothing on standard output, exit 1.
    Returns the sentence."""
    assert done.code == 1, (done.code, done.err)
    assert done.raw_out == b""
    assert done.err.startswith("poisson-repairs: "), done.err
    assert done.err.endswith("\n") and done.err.count("\n") == 1, done.err
    if out is not None:
        assert not out.exists()
    sentence = done.err[len("poisson-repairs: "):-1]
    assert sentence.strip() != ""
    return sentence


def reason_of(call: Any) -> tuple[str, str]:
    """Run `call`, which must be refused: the reason and the sentence of its `CollectError`."""
    c = pkg()
    try:
        call()
    except c.CollectError as error:
        assert error.reason in c.COLLECT_REASONS
        return error.reason, str(error)
    raise AssertionError("the call was not refused")


def said(error: BaseException | None) -> str:
    """Everything an exception says: its own text and that of every exception a traceback
    would show behind it."""
    told: list[str] = []
    seen: set[int] = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        told += [str(error), repr(error), *(repr(arg) for arg in error.args), repr(getattr(error, "__dict__", {}))]
        error = error.__cause__ or (None if error.__suppress_context__ else error.__context__)
    return "\n".join(told)


# --- a stand-in git ---------------------------------------------------------------------------------

SHIM = '''#!{python}
import json, os, sys
argv = sys.argv[1:]
VALUED = ("-c", "-C", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--super-prefix", "--config-env", "--attr-source", "--list-cmds")
sub, i = None, 0
while i < len(argv):
    word = argv[i]
    if word in VALUED:
        i += 2
    elif word.startswith("-"):
        i += 1
    else:
        sub = word
        break
kept = ("GIT_OPTIONAL_LOCKS", "GIT_NO_REPLACE_OBJECTS", "GIT_PAGER", "PAGER")
with open(os.environ["REPAIRS_TEST_GIT_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps({{"argv": argv, "sub": sub, "rest": argv[i + 1:], "env": {{k: os.environ.get(k) for k in kept}}}}) + "\\n")
if sub is not None and sub == os.environ.get("REPAIRS_TEST_GIT_FAIL"):
    sys.stderr.write("fatal: " + os.environ.get("REPAIRS_TEST_GIT_SAY", "it broke") + "\\n")
    sys.exit(128)
os.execv({real!r}, [{real!r}, *argv])
'''


def stand_in_git(folder: Path) -> tuple[dict[str, str], Path]:
    """A `git` to place first on the path. It records every call and passes it on to the real
    git; it fails the subcommand named by `REPAIRS_TEST_GIT_FAIL`, printing
    `REPAIRS_TEST_GIT_SAY` on standard error. Returns the environment to run under, and the log."""
    assert GIT is not None
    folder.mkdir(parents=True, exist_ok=True)
    shim = folder / "git"
    shim.write_text(SHIM.format(python=sys.executable, real=GIT), encoding="utf-8")
    shim.chmod(0o755)
    log = folder / "calls.jsonl"
    log.write_text("", encoding="utf-8")
    env = {"PATH": str(folder) + os.pathsep + os.environ["PATH"], "REPAIRS_TEST_GIT_LOG": str(log)}
    return env, log


def git_calls(log: Path) -> list[dict[str, Any]]:
    return [json.loads(row) for row in log.read_text(encoding="utf-8").splitlines() if row]
