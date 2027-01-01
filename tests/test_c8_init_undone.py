"""An `init` that fails part way takes back the files it wrote itself and the folders it made, while
those are empty. Whatever another program put beside them, or in their place, stays."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable

import pytest

import repairs_action as a
import repairs_world as w

WORKFLOW, CONFIG = a.WORKFLOW_PATH, a.CONFIG_PATH
OTHER = ".github/workflows/other.yml"


def files(root: Path) -> dict[str, bytes]:
    """Every file of the working tree outside git's own folder."""
    return {name: (root / name).read_bytes() for name in w.names(root) if not name.startswith(".git/") and (root / name).is_file()}


def folders(root: Path) -> list[str]:
    return [name for name in w.names(root) if name in (".github", ".github/workflows", ".poisson")]


def failing(monkeypatch: pytest.MonkeyPatch, at: str, meanwhile: Callable[[], Any], error: BaseException) -> None:
    """Just before the rename that puts `at` in its place another program does `meanwhile`, and
    the rename stops with `error`."""
    real = os.replace

    def replace(source: Any, target: Any, **more: Any) -> None:
        if str(target).endswith(at):
            meanwhile()
            raise error
        real(source, target, **more)

    monkeypatch.setattr(os, "replace", replace)


def refused(repo: w.Repo) -> None:
    action = a.act()
    with pytest.raises(action.AppendError) as caught:
        action.init(repo.root, branch="main")
    assert caught.value.reason == "out"


def bare(root: Path) -> w.Repo:
    repo = w.Repo(root)
    repo.commit("Start the shop", {"src/app.py": "x = 1\n"}, at=w.T0)
    return repo


def test_a_file_another_program_put_beside_the_workflow_stays(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = bare(tmp_path / "shop")
    before = files(repo.root)
    failing(monkeypatch, "repairs.toml", lambda: repo.write(OTHER, "name: Tests\n"), OSError(28, "no space"))
    refused(repo)
    assert files(repo.root) == {**before, OTHER: b"name: Tests\n"}, "the workflow init wrote is gone, the other file is not"
    assert folders(repo.root) == [".github", ".github/workflows"], "the folder init made for the settings was empty"


@pytest.mark.parametrize("there", [".github/dependabot.yml", ".poisson/notes/plan.md"])
def test_a_file_in_any_folder_init_made_stays(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, there: str) -> None:
    repo = bare(tmp_path / "shop")
    before = files(repo.root)
    failing(monkeypatch, "repairs.toml", lambda: repo.write(there, "kept\n"), OSError(28, "no space"))
    refused(repo)
    assert files(repo.root) == {**before, there: b"kept\n"}


def test_with_nothing_else_there_every_file_and_folder_is_taken_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = bare(tmp_path / "shop")
    before = w.names(repo.root)
    failing(monkeypatch, "repairs.toml", lambda: None, OSError(28, "no space"))
    refused(repo)
    assert w.names(repo.root) == before
    # A folder that was there before the run is left, empty or not.
    (repo.root / ".github").mkdir()
    refused(repo)
    assert w.names(repo.root) == sorted([*before, ".github"])


REPLACED = {
    "written over": lambda path: path.write_bytes(b"name: Mine\n"),
    "put in its place": lambda path: (path.with_name("new").write_bytes(path.read_bytes()), path.with_name("new").rename(path)),
}


@pytest.mark.parametrize("how", REPLACED)
def test_a_workflow_another_program_wrote_since_stays(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, how: str) -> None:
    repo = bare(tmp_path / "shop")
    path = repo.root / WORKFLOW
    held: list[bytes] = []
    failing(monkeypatch, "repairs.toml", lambda: (REPLACED[how](path), held.append(path.read_bytes())), OSError(28, "no space"))
    refused(repo)
    assert path.read_bytes() == held[0], "it is no longer the file init wrote"
