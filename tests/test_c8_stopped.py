"""A run stopped while it writes leaves the folder as it found it: no temporary file, the earlier file
whole, and, for `init`, neither of its files and no folder it made. Ctrl-C still exits 130."""

from __future__ import annotations

import os
import signal
from pathlib import Path
from typing import Any, Callable

import pytest

import repairs_action as a
import repairs_report as r
import repairs_world as w
from test_c8_two_writers import HEAD, Run

hub = a.hub  # the stand-in GitHub, as a fixture

CONFIRMED = ".poisson/repairs/confirmed.jsonl"

#: One command, whole, which stops for the test just before its rename number `name`.
STOPS = HEAD + '''
import signal
signal.signal(signal.SIGINT, signal.default_int_handler)  # ignored, when the tests run in the background
real, left = os.replace, [int(name)]
def rename(source, target, **more):
    left[0] -= 1
    if left[0] == 0:
        say("there")
        wait("never")
    real(source, target, **more)
os.replace = rename
from poisson_repairs.cli import main
sys.exit(main(sys.argv[3:]))
'''


class Job:
    """One of the four commands, as a line and as a call, and the folder it writes to."""

    def __init__(self, folder: Path, line: list[Any], call: Callable[[], Any], renames: tuple[int, ...] = (1,)) -> None:
        self.folder, self.line, self.call, self.renames = folder, line, call, renames

    def state(self) -> dict[str, Any]:
        return {name: value[2:] if value[0] == "file" else value[0] for name, value in w.snapshot(self.folder).items() if not name.startswith(".git/") and name != ".git"}


def job(name: str, tmp_path: Path, hub: Any, *, there: bool) -> Job:
    """The command in a repository; `there` says whether the file it writes is there already."""
    repo = a.town(tmp_path / "shop")
    a.serve(hub, repo.ids)  # type: ignore[attr-defined]
    ids, out = repo.ids, tmp_path / "out"  # type: ignore[attr-defined]
    out.mkdir()
    if name == "append":
        file = out / "results.jsonl"
        if there:
            file.write_bytes(a.made_line(head="ab" * 20, as_of="2023-11-15T00:00:00Z"))
        return Job(out, ["append", "--to", f"file:{file}"], lambda: a.call(repo, hub, to=f"file:{file}"))
    if name == "confirm":
        if there:
            repo.write(CONFIRMED, f'{{"from": "{ids[3]}", "to": "{ids[0]}"}}\n')
        else:
            (repo.root / ".poisson" / "repairs").mkdir(parents=True)
        return Job(repo.root, ["confirm", ids[2], ids[1]], lambda: r.rp().confirm(repo.root, branch=None, repairing=ids[2], repaired=ids[1]))
    if name == "collect":
        from poisson_repairs.collect import _command

        file = out / "landings.json"
        if there:
            file.write_bytes(b"{}\n")
        return Job(out, ["collect", "--offline", "--out", file], lambda: _command.write(str(file), b"{}\n"))
    if there:
        (repo.root / ".github").mkdir()
    return Job(repo.root, ["init", "--branch", "main"], lambda: a.act().init(repo.root, branch="main"), (1, 2))


CASES = [(name, there, nth) for name in ("append", "confirm", "collect", "init") for there in (False, True) for nth in ((1, 2) if name == "init" else (1,))]


@pytest.mark.parametrize(("name", "there", "nth"), CASES)
def test_ctrl_c_before_a_rename_leaves_everything_as_it_was(tmp_path: Path, hub: Any, name: str, there: bool, nth: int) -> None:
    one = job(name, tmp_path, hub, there=there)
    before, words = one.state(), tmp_path / "words"
    words.mkdir()
    cwd = tmp_path / "shop"
    run = Run(STOPS, str(nth), words, *one.line, cwd=cwd, env=a.env_for(hub))
    run.until(lambda: run.said("there") or run.process.poll() is not None)
    assert one.state() != before, "its temporary file is there"
    run.process.send_signal(signal.SIGINT)
    done = run.done()
    assert (done.code, done.raw_out, done.err) == (130, b"", "poisson-repairs: interrupted.\n")
    assert one.state() == before


STOPPERS = [KeyboardInterrupt, MemoryError, SystemExit]


@pytest.mark.parametrize("at", ["fsync", "chmod", "replace", "after the rename"])
@pytest.mark.parametrize("error", STOPPERS)
@pytest.mark.parametrize(("name", "nth"), [("append", 1), ("confirm", 1), ("collect", 1), ("init", 1), ("init", 2)])
def test_any_stop_at_any_step_of_a_write_is_cleaned_up(tmp_path: Path, hub: Any, monkeypatch: pytest.MonkeyPatch, name: str, nth: int, error: type[BaseException], at: str) -> None:
    one = job(name, tmp_path, hub, there=True)
    before, left = one.state(), [nth]
    step = "replace" if at == "after the rename" else at
    real = getattr(os, step)

    def stops(*args: Any, **more: Any) -> Any:
        left[0] -= 1
        if left[0] == 0:
            if at == "after the rename":
                real(*args, **more)
            raise error
        return real(*args, **more)

    monkeypatch.setattr(os, step, stops)
    with pytest.raises(error):
        one.call()
    monkeypatch.undo()
    if at == "after the rename" and name != "init":
        # The new file is in place whole, and nothing else is there.
        assert one.state().keys() == before.keys()
    else:
        assert one.state() == before


@pytest.mark.parametrize("folder", [".github", ".github/workflows", ".poisson"])
def test_a_folder_made_just_as_the_run_was_stopped_goes_too(tmp_path: Path, hub: Any, monkeypatch: pytest.MonkeyPatch, folder: str) -> None:
    one = job("init", tmp_path, hub, there=False)
    before, real = one.state(), os.mkdir

    def mkdir(path: Any, *args: Any, **more: Any) -> None:
        real(path, *args, **more)
        if str(path).endswith("/shop/" + folder):
            raise KeyboardInterrupt

    monkeypatch.setattr(os, "mkdir", mkdir)
    with pytest.raises(KeyboardInterrupt):
        one.call()
    monkeypatch.undo()
    assert one.state() == before


def test_a_folder_another_program_made_first_stays(tmp_path: Path, hub: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """It was not there when `init` looked, and there when `init` went to make it."""
    one = job("init", tmp_path, hub, there=False)
    real = os.mkdir

    def mkdir(path: Any, *args: Any, **more: Any) -> None:
        if str(path).endswith("/.poisson"):
            real(path, *args, **more)
        real(path, *args, **more)

    monkeypatch.setattr(os, "mkdir", mkdir)
    with pytest.raises(a.act().AppendError) as caught:
        one.call()
    monkeypatch.undo()
    assert caught.value.reason == "out" and one.folder.joinpath(".poisson").is_dir() and not one.folder.joinpath(".github").exists()
