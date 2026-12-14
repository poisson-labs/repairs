"""What the tests of the results file, `append`, `init` and the Action share.

A test of `append --to branch:` builds a bare repository as `origin` and a repository that
pushes to it, with the real git, and reads `origin` afterwards. GitHub is the stand-in of
`repairs_hub` on a loopback port. A stand-in `git`, first on the path, records every call, can
fail one, and can let another run in just before a push, which is how two runs are made to race.
Nothing here reaches GitHub or any other host.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable, Iterator

import pytest

import repairs_hub as hubs
import repairs_report as r
import repairs_world as w

#: The top of the repository these tests are in.
REPO_ROOT = Path(__file__).resolve().parent.parent

TARGET = "poisson-repairs"
FILE = "results.jsonl"
APPENDED = "Appended one line for this head."
ALREADY = "This head already has a line. Nothing was appended."

REASONS = ("to", "remote", "target", "not_read", "moved", "push", "out", "exists", "branch")
NAMES = (
    "APPEND_REASONS", "DEFAULT_TO", "WORKFLOW_PATH", "CONFIG_PATH", "ACTION_COMMIT", "AppendError", "Appended", "Inited",
    "append", "init", "workflow_text",
)
WORKFLOW_PATH = ".github/workflows/poisson-repairs.yml"
CONFIG_PATH = ".poisson/repairs.toml"

#: The identity of a commit on the results branch.
WHO = "poisson-repairs <poisson-repairs@noreply.invalid>"

#: The subcommands `append --to branch:` may run beside the read-only ones.
SIX = ("ls-remote", "fetch", "hash-object", "mktree", "commit-tree", "push")

#: The address `origin` has in a test repository; git is told to reach the bare repository in
#: its place, so the slug is read from it as from a real clone.
ADDRESS = "https://github.com/acme/shop.git"

HEX40 = re.compile(r"[0-9a-f]{40}")
TIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?Z")

TOKEN = "test-token-sentinel-action-value"


def act() -> Any:
    """`poisson_repairs.action`, imported when a test asks for it."""
    import poisson_repairs.action as action

    return action


# --- a history, and GitHub's side of it ---------------------------------------------------------------

TITLES = ("Start the shop", "Add the till", "Fix the till total", "Change the cart", 'Revert "Change the cart"', "Add the receipt")
BODIES = {2: "Repairs #1\n", 5: "Repairs #40\nRepairs alice/secret-archive#1\nrepairs #1\n"}

#: A process change two days and a little into the history: landings 0 to 2 are before it.
PROCESS = '[[process_change]]\nname = "review at merge"\nat = 2023-11-17T00:00:00Z\n'
PROCESS_AT = "2023-11-17T00:00:00Z"


def town(root: Path, *, files_at: dict[int, dict[str, Any]] | None = None, first: str = TITLES[0], address: str | None = ADDRESS) -> w.Repo:
    """Six landings on `main`, built with the real git; `repo.ids` lists them, oldest first.

    0. day 0: the shop starts;
    1. day 1: the till is added (pull request #1);
    2. day 2: three of the till's lines are rewritten (#2, whose body says `Repairs #1`);
    3. day 3: two of the first landing's cart lines are changed (#3);
    4. day 4: that change is reverted, with git's own line (#4);
    5. day 50: a receipt is added (#5). It is the only landing not yet 30 days old.

    `files_at` adds files to the landing of that number. `first` is the first commit's subject:
    another one gives the same history under other ids."""
    more = files_at or {}
    repo = w.Repo(root, origin=address)
    cart, till = w.lines("cart", 6), w.lines("till", 6)
    repo.commit(first, {
        "src/app.py": w.lines("app", 8), "src/cart.py": cart, "docs/guide.md": w.lines("guide", 4), "tests/test_app.py": w.lines("check", 3),
        **more.get(0, {}),
    }, at=w.T0)
    repo.commit(TITLES[1], {"src/till.py": till, **more.get(1, {})}, at=w.T0 + w.DAY)
    fixed = till.replace("till 2\n", "total 2\n").replace("till 3\n", "total 3\n").replace("till 4\n", "total 4\n")
    repo.commit(TITLES[2], {"src/till.py": fixed, **more.get(2, {})}, at=w.T0 + 2 * w.DAY)
    changed = repo.commit(TITLES[3], {"src/cart.py": cart.replace("cart 2\n", "basket 2\n").replace("cart 3\n", "basket 3\n"), **more.get(3, {})}, at=w.T0 + 3 * w.DAY)
    repo.commit(TITLES[4], {"src/cart.py": cart, **more.get(4, {})}, body=f"This reverts commit {changed}.", at=w.T0 + 4 * w.DAY)
    repo.commit(TITLES[5], {"src/receipt.py": w.lines("receipt", 3), **more.get(5, {})}, at=w.T0 + 50 * w.DAY)
    repo.ids = repo.first_parent()  # type: ignore[attr-defined]
    return repo


def serve(hub: Any, ids: list[str]) -> None:
    """GitHub's side of the town: pull request #n was merged as landing n. #2 repairs #1; #5
    names an issue and another repo and has one near miss."""
    hub.pulls = [hubs.pull(n, merged=ids[n], title=TITLES[n], body=BODIES.get(n, "")) for n in range(1, len(ids))]
    hub.issues = {40: hubs.issue(40)}


def stand_at(repo: w.Repo, place: int | str) -> str:
    """Move `main` and the working tree to a landing: its number, or a commit id."""
    target = repo.ids[place] if isinstance(place, int) else place  # type: ignore[attr-defined]
    repo.git("reset", "-q", "--hard", target)
    return target


@pytest.fixture
def hub() -> Iterator[Any]:
    """The stand-in for GitHub, for one test."""
    with hubs.Hub() as found:
        yield found


# --- origin -------------------------------------------------------------------------------------------


class Origin:
    """A bare repository, read with the real git after a run."""

    def __init__(self, root: Path) -> None:
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        self.git("init", "-q", "--bare")
        self.git("config", "gc.auto", "0")

    def raw(self, *args: str, feed: bytes | None = None, check: bool = True) -> subprocess.CompletedProcess[bytes]:
        stamp = f"{w.T0} +0000"
        env = {**os.environ, **w.WHO, "GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp}
        for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
            env.pop(name, None)
        done = subprocess.run(
            [w.GIT, *args], cwd=self.root, env=env, input=feed, capture_output=True, check=False,
            **({} if feed is not None else {"stdin": subprocess.DEVNULL}),
        )
        if check:
            assert done.returncode == 0, (args, done.stderr.decode("utf-8", "replace"))
        return done

    def git(self, *args: str, feed: bytes | None = None) -> str:
        return self.raw(*args, feed=feed).stdout.decode("utf-8", "surrogateescape").strip()

    def tip(self, name: str = TARGET) -> str | None:
        done = self.raw("rev-parse", "-q", "--verify", f"refs/heads/{name}^{{commit}}", check=False)
        return done.stdout.decode("ascii").strip() if done.returncode == 0 else None

    def refs(self) -> dict[str, str]:
        rows = self.git("for-each-ref", "--format=%(refname) %(objectname)").splitlines()
        return dict(row.split(" ") for row in rows)

    def tree(self, rev: str) -> list[tuple[str, str, str]]:
        """The entries of a commit's top tree: (mode, kind, name)."""
        rows = self.raw("ls-tree", rev).stdout.decode("utf-8", "surrogateescape").splitlines()
        return [(row.split(" ")[0], row.split(" ")[1], row.split("\t", 1)[1]) for row in rows]

    def file(self, name: str = TARGET) -> bytes | None:
        """The bytes of the results file on a branch, or None when the branch is not there."""
        tip = self.tip(name)
        if tip is None:
            return None
        return self.raw("cat-file", "blob", f"{tip}:{FILE}").stdout

    def commits(self, name: str = TARGET) -> list[str]:
        """The branch's commits, oldest first."""
        return self.git("rev-list", "--reverse", f"refs/heads/{name}").split()

    def parents(self, rev: str) -> list[str]:
        return self.git("log", "-1", "--format=%P", rev).split()

    def commit_text(self, rev: str) -> str:
        return self.raw("cat-file", "commit", rev).stdout.decode("utf-8", "surrogateescape")

    def put(self, files: dict[str, bytes], *, name: str = TARGET) -> str:
        """As another run would: a commit on the branch whose tree is exactly `files` (a name
        may have one folder), on top of the branch's tip when it has one."""
        top: list[str] = []
        folders: dict[str, list[str]] = {}
        for path, data in sorted(files.items()):
            blob = self.git("hash-object", "-w", "--stdin", feed=data)
            if "/" in path:
                folder, leaf = path.split("/")
                folders.setdefault(folder, []).append(f"100644 blob {blob}\t{leaf}\n")
            else:
                top.append(f"100644 blob {blob}\t{path}\n")
        for folder, rows in folders.items():
            tree = self.git("mktree", feed="".join(rows).encode())
            top.append(f"040000 tree {tree}\t{folder}\n")
        tree = self.git("mktree", feed="".join(sorted(top, key=lambda row: row.split("\t")[1])).encode())
        tip = self.tip(name)
        commit = self.git("commit-tree", tree, *(["-p", tip] if tip else []), "-m", "Another run")
        self.git("update-ref", f"refs/heads/{name}", commit)
        return commit

    def refuse_pushes(self) -> None:
        """A hook that refuses every push, as a branch rule does."""
        hook = self.root / "hooks" / "pre-receive"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\necho 'refused by the hook HOOKSENTINEL' >&2\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)


def join(repo: w.Repo, origin: Origin, *, address: str = ADDRESS) -> None:
    """Make `origin` the repository's remote, as a clone has it: `main` is pushed and tracked.
    The remote keeps its GitHub address; git is told to reach the bare repository for it."""
    repo.config("remote.origin.url", address)
    repo.config("remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")
    repo.config(f"url.{origin.root}.insteadOf", address)
    repo.git("push", "-q", "origin", "main")
    repo.git("fetch", "-q", "origin")
    repo.config("branch.main.remote", "origin")
    repo.config("branch.main.merge", "refs/heads/main")


def world(tmp_path: Path, *, files_at: dict[int, dict[str, Any]] | None = None, address: str = ADDRESS, name: str = "shop") -> tuple[w.Repo, Origin]:
    """The town, with a bare `origin` beside it."""
    repo = town(tmp_path / name, files_at=files_at, address=address)
    origin = Origin(tmp_path / f"{name}-origin.git")
    join(repo, origin, address=address)
    return repo, origin


# --- running ------------------------------------------------------------------------------------------


def env_for(hub: Any, **more: str) -> dict[str, str]:
    return {"GITHUB_API_URL": hub.url, "GITHUB_TOKEN": TOKEN, **more}


def append(repo: w.Repo | Path, hub: Any, *args: Any, env: dict[str, str] | None = None, cwd: Any = None) -> w.Done:
    """`poisson-repairs append <args>` in the repository, with GitHub at the stand-in."""
    root = repo.root if isinstance(repo, w.Repo) else repo
    return w.command("append", *args, cwd=cwd or root, env={**env_for(hub), **(env or {})})


def call(repo: w.Repo | Path, hub: Any, *, to: str, branch: str | None = None, slug: str | None = None, token: str | None = TOKEN) -> Any:
    """The call, in this process."""
    root = repo.root if isinstance(repo, w.Repo) else repo
    return act().append(root, repo=slug, branch=branch, github=w.access(hub.url, token), to=to)


def appended(done: w.Done) -> str:
    """A run that appended: exit 0, nothing on standard error, the report and then the one
    line. Returns the report."""
    assert done.code == 0, (done.code, done.err)
    assert done.raw_err == b""
    assert done.out.endswith("\n" + APPENDED + "\n"), done.out[-300:]
    return done.out[: -len(APPENDED) - 1]


def already(done: w.Done) -> None:
    assert done.code == 0, (done.code, done.err)
    assert done.raw_err == b""
    assert done.out == ALREADY + "\n"


def reason_of(run: Any) -> tuple[str, str]:
    """Run `run`, which must be refused: the reason and the sentence, whichever of the three
    refusals it is."""
    import poisson_repairs.collect as c

    try:
        run()
    except (act().AppendError, r.rp().ReportError, c.CollectError) as error:
        return error.reason, str(error)
    raise AssertionError("the call was not refused")


def rows(data: bytes | None) -> list[dict[str, Any]]:
    """The lines of a results file, each read strictly."""
    assert data is not None, "there is no results file"
    if data == b"":
        return []
    assert data.endswith(b"\n"), "the results file does not end in a newline"
    found = []
    for row in data[:-1].split(b"\n"):
        value = json.loads(row.decode("ascii"))
        assert isinstance(value, dict)
        found.append(value)
    return found


def raw_rows(data: bytes) -> list[bytes]:
    return data.split(b"\n")[:-1] if data else []


def links_of(line: dict[str, Any]) -> list[tuple[str, str, str]]:
    return [(link["from"], link["to"], link["basis"]) for link in line["new_links"]]


def report_json(repo: w.Repo, hub: Any, *more: Any) -> dict[str, Any]:
    """What `report --json` says at the repository's head, with GitHub read."""
    return r.json_line(w.command("report", "--json", *more, cwd=repo.root, env=env_for(hub)))


def made_line(repo: str = "acme/shop", branch: str = "main", *, head: str, as_of: str) -> bytes:
    """A line another head could have left: the keys an earlier line is read for, and nothing
    of the counts."""
    value = {"schema": "poisson-repairs.result/1", "repo": repo, "branch": branch, "head": head, "as_of": as_of, "new_links": [], "comparisons": []}
    return json.dumps(value, sort_keys=True).encode("ascii") + b"\n"


# --- what a run left in the repository ----------------------------------------------------------------


def local_state(repo: w.Repo, *, pushed: str | None = None) -> dict[str, Any]:
    """Everything of the repository that a run must leave alone: `HEAD`, the index file's
    bytes, what `git status` says, every local branch and remote-tracking ref, and every file of
    the working tree. Read without letting git refresh the index.

    `pushed` names a results branch a run pushed to `origin`. git's own push records what it
    pushed in that one remote-tracking ref, `refs/remotes/origin/<pushed>`, whenever the clone
    tracks origin's branches, so that ref is left out of a comparison across a push that
    succeeded. Every other ref is held."""
    quiet = repo.env(GIT_OPTIONAL_LOCKS="0")
    folder = Path(repo.git("rev-parse", "--absolute-git-dir"))
    index = folder / "index"
    tree = {name: value for name, value in w.snapshot(repo.root).items() if name != ".git" and not name.startswith(".git/")}
    refs = repo.raw("for-each-ref", "--format=%(refname) %(objectname)", "refs/heads", "refs/remotes", "refs/tags", env=quiet).stdout.decode("utf-8").splitlines()
    if pushed is not None:
        refs = [row for row in refs if row.split(" ")[0] != f"refs/remotes/origin/{pushed}"]
    return {
        "HEAD": (folder / "HEAD").read_bytes(),
        "branch": repo.raw("symbolic-ref", "-q", "HEAD", check=False, env=quiet).stdout,
        "index": index.read_bytes() if index.exists() else None,
        "status": repo.raw("status", "--porcelain=v1", "-uall", "-z", env=quiet).stdout,
        "refs": refs,
        "stash": repo.raw("rev-parse", "-q", "--verify", "refs/stash", check=False, env=quiet).stdout,
        "tree": tree,
    }


def holds(folder: Path, needle: bytes) -> list[str]:
    """The files under a folder whose bytes hold `needle`."""
    found = []
    for name, value in w.snapshot(folder).items():
        if value[0] == "file" and needle in value[2]:
            found.append(name)
    return found


# --- a stand-in git that can fail a call and let another run in ----------------------------------------

SHIM = '''#!{python}
import json, os, subprocess, sys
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
log = os.environ["REPAIRS_TEST_GIT_LOG"]
with open(log, encoding="utf-8") as held:
    nth = 1 + sum(1 for row in held if row.strip() and json.loads(row)["sub"] == sub)
with open(log, "a", encoding="utf-8") as held:
    held.write(json.dumps({{"argv": argv, "sub": sub, "rest": argv[i + 1:], "env": {{k: v for k, v in os.environ.items() if k.startswith("GIT_")}}}}) + "\\n")
plan = os.path.join(os.environ["REPAIRS_TEST_GIT_PLANS"], "%s-%d.json" % (sub, nth))
if sub is not None and os.path.exists(plan):
    with open(plan, encoding="utf-8") as held:
        step = json.load(held)
    if "run" in step:
        done = subprocess.run(step["run"], cwd=step["cwd"], env=step["env"], stdin=subprocess.DEVNULL, capture_output=True)
        with open(plan + ".done", "w", encoding="utf-8") as held:
            json.dump({{"code": done.returncode, "out": done.stdout.decode("utf-8", "replace"), "err": done.stderr.decode("utf-8", "replace")}}, held)
    if "fail" in step:
        sys.stdout.write(step["say"] + "\\n")
        sys.stdout.flush()
        sys.stderr.write("fatal: " + step["say"] + "\\n")
        sys.exit(step["fail"])
os.execv({real!r}, [{real!r}, *argv])
'''


class StandIn:
    """A `git` first on the path. It records every call and passes it on to the real git.
    Before the n-th call of a subcommand it can run another command to its end (`before`), and
    it can fail that call with words of the test's own on both outputs (`fail`)."""

    def __init__(self, folder: Path) -> None:
        assert w.GIT is not None
        folder.mkdir(parents=True, exist_ok=True)
        self.folder = folder
        self.plans = folder / "plans"
        self.plans.mkdir()
        shim = folder / "bin" / "git"
        shim.parent.mkdir()
        shim.write_text(SHIM.format(python=sys.executable, real=w.GIT), encoding="utf-8")
        shim.chmod(0o755)
        self.log = folder / "calls.jsonl"
        self.log.write_text("", encoding="utf-8")
        self.env = {
            "PATH": str(shim.parent) + os.pathsep + os.environ["PATH"], "REPAIRS_TEST_GIT_LOG": str(self.log),
            "REPAIRS_TEST_GIT_PLANS": str(self.plans),
        }

    def _plan(self, sub: str, nth: int) -> dict[str, Any]:
        path = self.plans / f"{sub}-{nth}.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def before(self, sub: str, nth: int, run: Iterable[Any], *, cwd: Path, env: dict[str, str] | None = None) -> None:
        """Before the n-th `git <sub>`, run this command to its end, with the real git and the
        test's own environment."""
        step = self._plan(sub, nth)
        step.update({"run": [os.fspath(a) if isinstance(a, os.PathLike) else a for a in run], "cwd": str(cwd), "env": {**os.environ, **(env or {})}})
        (self.plans / f"{sub}-{nth}.json").write_text(json.dumps(step), encoding="utf-8")

    def fail(self, sub: str, nth: int, say: str, *, code: int = 128) -> None:
        step = self._plan(sub, nth)
        step.update({"fail": code, "say": say})
        (self.plans / f"{sub}-{nth}.json").write_text(json.dumps(step), encoding="utf-8")

    def ran(self, sub: str, nth: int) -> dict[str, Any]:
        """What the command given to `before` did."""
        path = self.plans / f"{sub}-{nth}.json.done"
        assert path.exists(), f"the run never reached its {sub} number {nth}"
        return json.loads(path.read_text(encoding="utf-8"))

    def calls(self) -> list[dict[str, Any]]:
        return [json.loads(row) for row in self.log.read_text(encoding="utf-8").splitlines() if row]

    def subs(self) -> list[Any]:
        return [one["sub"] for one in self.calls()]

    def count(self, sub: str) -> int:
        return self.subs().count(sub)


def put_command(origin: Origin, data: bytes, holder: Path, *, name: str = TARGET) -> list[Any]:
    """A command that leaves `data` as the results file on origin's branch, as a commit on top
    of what is there: what another run's push does."""
    holder.write_bytes(data)
    return [sys.executable, str(Path(__file__).resolve()), "put", str(origin.root), name, str(holder)]


def append_command(*args: Any) -> list[Any]:
    """The installed command, for the stand-in git to start as another run."""
    return [str(w.script()), "append", *args]


# --- a small reader of the YAML a workflow file is written in ---------------------------------------------


class Plain(str):
    """A scalar written without quotes."""


class _Yaml:
    """Block mappings and sequences, plain and quoted scalars, one-line `[...]` and `{...}`,
    and `|` and `>` blocks. Anything else (an anchor, a tag, a scalar over several lines, a
    tab for indentation) is refused, so a file this cannot read fails its test."""

    KEY = re.compile(r"""(?:'((?:[^']|'')*)'|"((?:[^"\\]|\\.)*)"|([A-Za-z0-9_][^:#'"\[\]{}]*?))\s*:(?:\s+(.*)|)$""")

    def __init__(self, text: str) -> None:
        assert "\t" not in text, "the file holds a tab"
        self.rows = text.split("\n")
        self.i = 0

    def fail(self, why: str) -> Any:
        raise AssertionError(f"line {self.i + 1} of the YAML: {why}")

    def skip(self) -> bool:
        while self.i < len(self.rows):
            row = self.rows[self.i].strip()
            if row == "" or row.startswith("#") or (row == "---" and self.i == 0):
                self.i += 1
            else:
                return True
        return False

    @staticmethod
    def indent(row: str) -> int:
        return len(row) - len(row.lstrip(" "))

    @staticmethod
    def uncommented(text: str) -> str:
        cut = re.search(r"(^|\s)#", text)
        return (text[: cut.start()] if cut else text).strip()

    def read(self) -> Any:
        if not self.skip():
            return None
        value = self.node(self.indent(self.rows[self.i]))
        if self.skip():
            self.fail("more follows the document")
        return value

    def node(self, indent: int) -> Any:
        body = self.rows[self.i][indent:]
        if body == "-" or body.startswith("- "):
            return self.sequence(indent)
        return self.mapping(indent)

    def child(self, parent: int, *, same: bool) -> Any:
        """The value under a key or a dash that has nothing after it."""
        if not self.skip():
            return None
        row = self.rows[self.i]
        indent = self.indent(row)
        if indent > parent:
            return self.node(indent)
        if same and indent == parent and (row[indent:] == "-" or row[indent:].startswith("- ")):
            return self.sequence(indent)
        return None

    def sequence(self, indent: int) -> list[Any]:
        found: list[Any] = []
        while self.skip():
            row = self.rows[self.i]
            here = self.indent(row)
            body = row[here:]
            if here < indent or (here == indent and not (body == "-" or body.startswith("- "))):
                break
            if here != indent:
                self.fail("an item is indented differently from the one before it")
            rest = body[1:]
            content = rest.lstrip(" ")
            if self.uncommented(content) == "":
                self.i += 1
                found.append(self.child(indent, same=False))
            elif self.KEY.match(content) and content[0] not in "[{|>":
                inner = indent + 1 + len(rest) - len(content)
                self.rows[self.i] = " " * inner + content
                found.append(self.mapping(inner))
            else:
                self.i += 1
                found.append(self.scalar(content, indent))
        return found

    def mapping(self, indent: int) -> dict[str, Any]:
        found: dict[str, Any] = {}
        while self.skip():
            row = self.rows[self.i]
            here = self.indent(row)
            if here < indent:
                break
            if here != indent:
                self.fail("a key is indented differently from the one before it")
            matched = self.KEY.match(row[here:])
            if matched is None:
                self.fail("not a `key: value` line")
            single, double, plain, rest = matched.groups()
            key = single.replace("''", "'") if single is not None else double if double is not None else plain.strip()
            if key in found:
                self.fail(f"the key {key!r} is given twice")
            self.i += 1
            if rest is None or self.uncommented(rest) == "":
                found[key] = self.child(indent, same=True)
            else:
                found[key] = self.scalar(rest, indent)
        return found

    def scalar(self, text: str, parent: int) -> Any:
        text = text.strip()
        if text[0] in "|>":
            return self.block(self.uncommented(text), parent)
        if text[0] in "[{":
            value, rest = self.flow(text)
            if self.uncommented(rest) != "":
                self.fail("something follows a flow value")
            return value
        if text[0] in "'\"":
            value, rest = self.quoted(text)
            if self.uncommented(rest) != "":
                self.fail("something follows a quoted scalar")
            return value
        if text[0] in "&*!%@`":
            self.fail("an anchor, an alias, a tag or a reserved character")
        return Plain(self.uncommented(text))

    def quoted(self, text: str) -> tuple[str, str]:
        if text[0] == "'":
            matched = re.match(r"'((?:[^']|'')*)'", text)
            if matched is None:
                self.fail("a single-quoted scalar is not closed on its line")
            return matched.group(1).replace("''", "'"), text[matched.end():]
        matched = re.match(r'"((?:[^"\\]|\\.)*)"', text)
        if matched is None:
            self.fail("a double-quoted scalar is not closed on its line")
        escapes = {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "/": "/"}
        value = re.sub(r"\\(.)", lambda m: escapes[m.group(1)] if m.group(1) in escapes else self.fail("an escape this reader does not read"), matched.group(1))
        return value, text[matched.end():]

    def flow(self, text: str) -> tuple[Any, str]:
        opener = text[0]
        closer = "]" if opener == "[" else "}"
        items: list[Any] = []
        pairs: dict[str, Any] = {}
        rest = text[1:].lstrip()
        while True:
            if rest == "":
                self.fail("a flow value is not closed on its line")
            if rest[0] == closer:
                return (items if opener == "[" else pairs), rest[1:]
            key = None
            if opener == "{":
                matched = re.match(r"\s*([A-Za-z0-9_][A-Za-z0-9_.-]*)\s*:\s+", rest)
                if matched is None:
                    self.fail("a flow mapping this reader does not read")
                key, rest = matched.group(1), rest[matched.end():]
            if rest[0] in "'\"":
                value, rest = self.quoted(rest)
            elif rest[0] in "[{":
                value, rest = self.flow(rest)
            else:
                matched = re.match(r"[^,\[\]{}]+", rest)
                if matched is None:
                    self.fail("a flow value this reader does not read")
                value, rest = Plain(matched.group(0).strip()), rest[matched.end():]
            if key is None:
                items.append(value)
            else:
                pairs[key] = value
            rest = rest.lstrip()
            if rest.startswith(","):
                rest = rest[1:].lstrip()
            elif not rest.startswith(closer):
                self.fail("a flow value is not closed on its line")

    def block(self, header: str, parent: int) -> str:
        if header not in ("|", "|-", "|+", ">", ">-", ">+"):
            self.fail("a block scalar header this reader does not read")
        taken: list[str] = []
        indent: int | None = None
        while self.i < len(self.rows):
            row = self.rows[self.i]
            if row.strip() == "":
                taken.append("")
                self.i += 1
                continue
            here = self.indent(row)
            if here <= parent:
                break
            if indent is None:
                indent = here
            if here < indent:
                self.fail("a block scalar's line is indented less than its first")
            taken.append(row[indent:])
            self.i += 1
        while taken and taken[-1] == "":
            taken.pop()
        joined = "\n".join(taken) if header[0] == "|" else " ".join(taken)
        return joined if header.endswith("-") else joined + "\n"


def yaml(text: str) -> Any:
    return _Yaml(text).read()


def steps_of(value: Any) -> list[dict[str, Any]]:
    """Every step of a workflow (all its jobs) or of a composite action."""
    found: list[dict[str, Any]] = []
    if isinstance(value.get("jobs"), dict):
        for job in value["jobs"].values():
            found += job.get("steps") or []
    if isinstance(value.get("runs"), dict):
        found += value["runs"].get("steps") or []
    assert all(isinstance(step, dict) for step in found)
    return found


def uses_in(text: str) -> list[str]:
    """Every `uses:` of a file, read from its text, so that none is missed by the reader."""
    return [found.strip().strip("'\"") for found in re.findall(r"^\s*(?:-\s+)?uses\s*:\s*([^#\n]*)", text, flags=re.M)]


# --- the schema file, and a checker for it ----------------------------------------------------------------

SCHEMA_FILE = "schemas/result-1.schema.json"
KEYWORDS = (
    "$schema", "$id", "$defs", "$ref", "type", "properties", "required", "additionalProperties", "items", "enum", "const", "minimum",
    "maximum", "pattern",
)
TYPES = ("null", "boolean", "object", "array", "number", "integer", "string")


def schema() -> dict[str, Any]:
    """The schema file, found in the installed package."""
    from importlib import resources

    found = resources.files("poisson_repairs").joinpath(SCHEMA_FILE)
    assert found.is_file(), "the installed package has no schemas/result-1.schema.json"
    value = json.loads(found.read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def subschemas(value: Any, at: str = "#") -> list[tuple[str, dict[str, Any]]]:
    """Every schema inside a schema, with where it is."""
    assert isinstance(value, dict), f"{at} is not a schema object"
    found = [(at, value)]
    for name in ("$defs", "properties"):
        if name in value:
            assert isinstance(value[name], dict), f"{at}/{name} is not an object"
            for key, inner in value[name].items():
                found += subschemas(inner, f"{at}/{name}/{key}")
    for name in ("items", "additionalProperties"):
        if isinstance(value.get(name), dict):
            found += subschemas(value[name], f"{at}/{name}")
    return found


def _is(value: Any, name: str) -> bool:
    if name == "null":
        return value is None
    if name == "boolean":
        return isinstance(value, bool)
    if name == "object":
        return isinstance(value, dict)
    if name == "array":
        return isinstance(value, list)
    if name == "string":
        return isinstance(value, str)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return name == "number" or isinstance(value, int) or float(value).is_integer()


def problems(value: Any, rule: dict[str, Any], root: dict[str, Any], at: str = "$") -> list[str]:
    """Why `value` does not meet `rule`: the keywords of the closed list, checked with the
    standard library. An empty list means it does."""
    for key in rule:
        assert key in KEYWORDS, f"the schema uses {key!r}"
    if "$ref" in rule:
        target = rule["$ref"]
        assert isinstance(target, str) and target.startswith("#/$defs/") and target[len("#/$defs/"):] in root.get("$defs", {}), target
        found = problems(value, root["$defs"][target[len("#/$defs/"):]], root, at)
    else:
        found = []
    if "type" in rule:
        names = [rule["type"]] if isinstance(rule["type"], str) else rule["type"]
        assert all(name in TYPES for name in names)
        if not any(_is(value, name) for name in names):
            return found + [f"{at}: not {' or '.join(names)}"]
    if "const" in rule and not (type(value) is type(rule["const"]) and value == rule["const"]):
        found.append(f"{at}: not the one value allowed")
    if "enum" in rule and not any(type(value) is type(one) and value == one for one in rule["enum"]):
        found.append(f"{at}: not one of the values allowed")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in rule and value < rule["minimum"]:
            found.append(f"{at}: below the minimum")
        if "maximum" in rule and value > rule["maximum"]:
            found.append(f"{at}: above the maximum")
    if isinstance(value, str) and "pattern" in rule and re.search(rule["pattern"], value) is None:
        found.append(f"{at}: does not match the pattern")
    if isinstance(value, dict):
        known = rule.get("properties", {})
        for key in rule.get("required", []):
            if key not in value:
                found.append(f"{at}: no {key!r}")
        for key, inner in value.items():
            if key in known:
                found += problems(inner, known[key], root, f"{at}.{key}")
            elif rule.get("additionalProperties") is False:
                found.append(f"{at}: a key {key!r} the schema does not list")
            elif isinstance(rule.get("additionalProperties"), dict):
                found += problems(inner, rule["additionalProperties"], root, f"{at}.{key}")
    if isinstance(value, list) and isinstance(rule.get("items"), dict):
        for number, inner in enumerate(value):
            found += problems(inner, rule["items"], root, f"{at}[{number}]")
    return found


def valid(document: dict[str, Any]) -> list[str]:
    found = schema()
    return problems(document, found, found)


# --- the command the stand-in git runs as another run's push ------------------------------------------------

if __name__ == "__main__":
    if sys.argv[1] == "put":
        held = Origin.__new__(Origin)
        held.root = Path(sys.argv[2])
        held.put({FILE: Path(sys.argv[4]).read_bytes()}, name=sys.argv[3])
