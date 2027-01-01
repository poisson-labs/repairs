"""Runs of `append --to file:` at the same time, and of `confirm`: no run's line is lost to another's.

Each run is a process of its own. Two are made to meet: the first stops just before it renames its
new file into place, and goes on once the second has either ended or come to where it waits for the
first. Many are then started together with no stop anywhere."""

from __future__ import annotations

import errno
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Iterable

import pytest

import repairs_action as a
import repairs_report as r
import repairs_world as w

hub = a.hub  # the stand-in GitHub, as a fixture

CONFIRMED = ".poisson/repairs/confirmed.jsonl"
RECORDED = "Recorded. It is counted once .poisson/repairs/confirmed.jsonl is committed on the measured branch.\n"

pytestmark = pytest.mark.skipif(os.name != "posix", reason="the lock is there on macOS and Linux")

#: What both runners begin with. `say` leaves an empty file for the test and the other runs to see.
HEAD = '''
import fcntl, os, sys, time
from pathlib import Path
name, folder = sys.argv[1], Path(sys.argv[2])
def say(word): (folder / (name + "." + word)).touch()
def wait(word):
    end = time.monotonic() + 120
    while not (folder / word).exists():
        if time.monotonic() > end: sys.exit("nobody said " + word)
        time.sleep(0.002)
'''

#: One command, whole. It says when it asks for a lock, and `first` stops before its rename.
MEETS = HEAD + '''
real_lock, real_rename = fcntl.flock, os.replace
def lock(handle, how):
    say("asks")
    real_lock(handle, how)
def rename(source, target, **more):
    say("renames")
    wait("go")
    real_rename(source, target, **more)
fcntl.flock = lock
if name == "first": os.replace = rename
from poisson_repairs.cli import main
sys.exit(main(sys.argv[3:]))
'''

#: Several commands, one after the other, from the moment every process has loaded the package.
MANY = HEAD + '''
import json
from poisson_repairs.cli import main
say("ready")
wait("go")
for one in json.loads(sys.argv[3]):
    if main(one) != 0: sys.exit("refused: " + " ".join(one))
'''


class Run:
    """A command started in a process of its own and not waited for."""

    def __init__(self, program: str, name: str, folder: Path, *args: Any, cwd: Path, env: dict[str, str]) -> None:
        self.name, self.folder = name, folder
        self.process = subprocess.Popen(
            [sys.executable, "-I", "-c", program, name, str(folder), *map(str, args)], cwd=cwd, env={**os.environ, **env},
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )

    def said(self, word: str) -> bool:
        return (self.folder / f"{self.name}.{word}").exists()

    def until(self, ready: Callable[[], bool]) -> None:
        end = time.monotonic() + 60
        while not ready():
            assert time.monotonic() < end, f"{self.name} is stuck"
            time.sleep(0.002)

    def done(self) -> w.Done:
        out, err = self.process.communicate(timeout=60)
        return w.Done(self.process.returncode, out, err)


def meet(folder: Path, first: list[Any], second: list[Any], *, cwd: Path, env: dict[str, str] | None = None) -> tuple[w.Done, w.Done, Path]:
    """Both commands, the second run while the first is about to rename its file."""
    folder.mkdir()
    one = Run(MEETS, "first", folder, *first, cwd=cwd, env=env or {})
    one.until(lambda: one.said("renames") or one.process.poll() is not None)
    assert one.said("renames"), one.done().err
    two = Run(MEETS, "second", folder, *second, cwd=cwd, env=env or {})
    two.until(lambda: two.said("asks") or two.process.poll() is not None)
    (folder / "go").touch()
    return one.done(), two.done(), folder


def together(folder: Path, jobs: Iterable[list[list[str]]], *, cwd: Path, env: dict[str, str] | None = None) -> None:
    """One process for each list of commands, all set off at one moment."""
    folder.mkdir()
    runs = [Run(MANY, f"run{n}", folder, json.dumps(one), cwd=cwd, env=env or {}) for n, one in enumerate(jobs)]
    for run in runs:
        run.until(lambda run=run: run.said("ready") or run.process.poll() is not None)
    (folder / "go").touch()
    for run in runs:
        done = run.done()
        assert (done.code, done.err) == (0, ""), done.err


def heads(data: bytes) -> list[tuple[str, str]]:
    return [(line["branch"], line["head"]) for line in a.rows(data)]


# --- append --to file: ------------------------------------------------------------------------------


@pytest.fixture
def shop(tmp_path: Path, hub: Any) -> w.Repo:
    """The town, with a second branch that ends one landing earlier."""
    repo = a.town(tmp_path / "shop")
    repo.git("branch", "release", repo.ids[4])  # type: ignore[attr-defined]
    a.serve(hub, repo.ids)  # type: ignore[attr-defined]
    return repo


def test_two_appends_that_meet_leave_both_lines(tmp_path: Path, hub: Any, shop: w.Repo) -> None:
    turns, met = tmp_path / "turns.jsonl", tmp_path / "met" / "results.jsonl"
    met.parent.mkdir()
    for branch in ("main", "release"):
        a.appended(a.append(shop, hub, "--to", f"file:{turns}", "--branch", branch))
    first, second, _ = meet(
        tmp_path / "words", ["append", "--to", f"file:{met}", "--branch", "main"], ["append", "--to", f"file:{met}", "--branch", "release"],
        cwd=shop.root, env=a.env_for(hub),
    )
    a.appended(first), a.appended(second)
    assert met.read_bytes() == turns.read_bytes(), "as if one had run after the other"
    assert w.names(met.parent) == ["results.jsonl"], "no lock file and no temporary file"


def test_the_second_line_is_computed_against_the_first(tmp_path: Path, hub: Any) -> None:
    """Two heads of one branch: the links the first run's line lists are not new in the second's."""
    repo = a.town(tmp_path / "shop")
    a.serve(hub, repo.ids)  # type: ignore[attr-defined]
    later = tmp_path / "later"
    subprocess.run([str(w.GIT), "clone", "-q", str(repo.root), str(later)], check=True, capture_output=True)
    a.stand_at(repo, 4)
    file = tmp_path / "results.jsonl"
    words = tmp_path / "words"
    words.mkdir()
    one = Run(MEETS, "first", words, "append", "--to", f"file:{file}", "--branch", "main", cwd=repo.root, env=a.env_for(hub))
    one.until(lambda: one.said("renames") or one.process.poll() is not None)
    two = Run(MEETS, "second", words, "append", "--to", f"file:{file}", "--branch", "main", "--repo", "acme/shop", cwd=later, env=a.env_for(hub))
    two.until(lambda: two.said("asks") or two.process.poll() is not None)
    (words / "go").touch()
    a.appended(one.done()), a.appended(two.done())
    earlier, line = a.rows(file.read_bytes())
    assert earlier["new_links"], "the earlier head has links of its own"
    assert not set(a.links_of(line)) & set(a.links_of(earlier))


def test_a_head_that_got_its_line_meanwhile_gets_no_second(tmp_path: Path, hub: Any, shop: w.Repo) -> None:
    file = tmp_path / "results.jsonl"
    command = ["append", "--to", f"file:{file}"]
    first, second, _ = meet(tmp_path / "words", command, command, cwd=shop.root, env=a.env_for(hub))
    a.appended(first), a.already(second)
    assert len(a.rows(file.read_bytes())) == 1


def test_github_is_read_before_the_run_waits(tmp_path: Path, hub: Any, shop: w.Repo) -> None:
    """A run that reads GitHub for a minute holds nobody up: when the second comes to where it
    waits, it has asked all it asks."""
    asked: list[int] = []
    folder, file = tmp_path / "words", tmp_path / "results.jsonl"
    folder.mkdir()
    one = Run(MEETS, "first", folder, "append", "--to", f"file:{file}", cwd=shop.root, env=a.env_for(hub))
    one.until(lambda: one.said("renames") or one.process.poll() is not None)
    asked.append(len(hub.targets()))
    two = Run(MEETS, "second", folder, "append", "--to", f"file:{file}", "--branch", "release", cwd=shop.root, env=a.env_for(hub))
    two.until(lambda: two.said("asks") or two.process.poll() is not None)
    asked.append(len(hub.targets()))
    (folder / "go").touch()
    a.appended(one.done()), a.appended(two.done())
    assert two.said("asks"), "the second run waited for the first"
    assert 0 < asked[0] < asked[1] == len(hub.targets())


def test_many_appends_at_once_leave_every_line(tmp_path: Path, hub: Any, shop: w.Repo) -> None:
    branches = [f"line-{n}" for n in range(12)]
    for n, name in enumerate(branches):
        shop.git("branch", name, shop.ids[n % 6])  # type: ignore[attr-defined]
    file = tmp_path / "out" / "results.jsonl"
    file.parent.mkdir()
    jobs = [["append", "--to", f"file:{file}", "--branch", name] for name in branches]
    together(tmp_path / "words", [jobs[n::4] for n in range(4)], cwd=shop.root, env=a.env_for(hub))
    assert sorted(heads(file.read_bytes())) == sorted((name, shop.ids[n % 6]) for n, name in enumerate(branches))  # type: ignore[attr-defined]
    assert w.names(file.parent) == ["results.jsonl"]


def test_a_killed_run_holds_nobody_up(tmp_path: Path, hub: Any, shop: w.Repo) -> None:
    folder, file = tmp_path / "words", tmp_path / "results.jsonl"
    folder.mkdir()
    one = Run(MEETS, "first", folder, "append", "--to", f"file:{file}", cwd=shop.root, env=a.env_for(hub))
    one.until(lambda: one.said("renames") or one.process.poll() is not None)
    one.process.send_signal(signal.SIGKILL)
    assert one.done().code == -signal.SIGKILL
    a.appended(Run(MEETS, "second", folder, "append", "--to", f"file:{file}", cwd=shop.root, env=a.env_for(hub)).done())
    assert heads(file.read_bytes()) == [("main", shop.ids[5])]  # type: ignore[attr-defined]


def test_a_results_branch_takes_no_lock(tmp_path: Path, hub: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    import fcntl

    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    asked: list[Any] = []
    monkeypatch.setattr(fcntl, "flock", lambda *args: asked.append(args))
    assert a.call(repo, hub, to=f"branch:{a.TARGET}").written and len(a.rows(origin.file())) == 1
    assert asked == []


# --- confirm ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("there", [False, True], ids=["no file yet", "a file with a pair"])
def test_two_confirms_that_meet_leave_both_pairs(tmp_path: Path, there: bool) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    turns = [(ids[5], ids[4])] if there else []
    for pair in turns:
        assert r.cli("confirm", *pair, cwd=repo.root).out == RECORDED
    first, second, _ = meet(tmp_path / "words", ["confirm", ids[2], ids[1]], ["confirm", ids[3], ids[0]], cwd=repo.root)
    assert [(one.code, one.out, one.err) for one in (first, second)] == [(0, RECORDED, "")] * 2
    assert pairs(repo) == [*turns, (ids[2], ids[1]), (ids[3], ids[0])]
    assert w.names(repo.root / ".poisson") == ["repairs", "repairs/confirmed.jsonl"], "no lock file and no temporary file"


def pairs(repo: w.Repo) -> list[tuple[str, str]]:
    return [(row["from"], row["to"]) for row in map(json.loads, repo.path(CONFIRMED).read_text(encoding="ascii").splitlines())]


def test_a_pair_recorded_meanwhile_is_not_recorded_again(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    command = ["confirm", ids[2], ids[1]]
    first, second, _ = meet(tmp_path / "words", command, command, cwd=repo.root)
    assert (first.code, first.out) == (0, RECORDED) and (second.code, second.out) == (0, "Already recorded.\n")
    assert pairs(repo) == [(ids[2], ids[1])]


def test_many_confirms_at_once_leave_every_pair(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    wanted = [(later, earlier) for n, later in enumerate(ids) for earlier in ids[:n]]
    jobs = [["confirm", *pair] for pair in wanted]
    together(tmp_path / "words", [jobs[n::4] for n in range(4)], cwd=repo.root)
    assert sorted(pairs(repo)) == sorted(wanted)
    assert w.names(repo.root / ".poisson") == ["repairs", "repairs/confirmed.jsonl"]


# --- where there is no such lock ----------------------------------------------------------------------


def no_module(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "fcntl", None)


def no_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    import fcntl

    def refuse(*_: Any) -> None:
        raise OSError(errno.ENOTSUP, "not supported")

    monkeypatch.setattr(fcntl, "flock", refuse)


@pytest.mark.parametrize("without", [no_module, no_lock])
def test_with_no_such_lock_both_write_as_they_did(tmp_path: Path, hub: Any, shop: w.Repo, monkeypatch: pytest.MonkeyPatch, without: Any) -> None:
    without(monkeypatch)
    file, ids = tmp_path / "results.jsonl", shop.ids  # type: ignore[attr-defined]
    assert a.call(shop, hub, to=f"file:{file}").written
    assert heads(file.read_bytes()) == [("main", ids[5])]
    assert r.rp().confirm(shop.root, branch=None, repairing=ids[2], repaired=ids[1]) is True
    assert pairs(shop) == [(ids[2], ids[1])]
