"""`init` refuses a branch whose name starts with the results branch's and a slash: git keeps no two
such branches in one repository, so the Action could never push its results."""

from __future__ import annotations

from pathlib import Path

import pytest

import repairs_action as a
import repairs_world as w

BESIDE = (
    "git cannot keep the results branch beside a branch whose name starts with the results branch's name and a slash; nothing was written. "
    "Pass --branch another branch."
)


def shop(root: Path) -> w.Repo:
    repo = w.Repo(root)
    repo.commit("Start the shop", {"src/app.py": "x = 1\n"}, at=w.T0)
    return repo


@pytest.mark.parametrize("name", ["poisson-repairs/trunk", "poisson-repairs/a/b"])
@pytest.mark.parametrize("how", ["given", "checked out"])
def test_such_a_branch_is_refused_and_nothing_is_written(tmp_path: Path, name: str, how: str) -> None:
    repo = shop(tmp_path / "shop")
    if how == "checked out":
        repo.git("checkout", "-q", "-b", name)
    before = w.snapshot(repo.root)
    args = ["--branch", name] if how == "given" else []
    assert w.refused(w.command("init", *args, cwd=repo.root)) == BESIDE
    with pytest.raises(a.act().AppendError) as caught:
        a.act().init(repo.root, branch=name if how == "given" else None)
    assert (caught.value.reason, str(caught.value)) == ("branch", BESIDE)
    assert w.snapshot(repo.root) == before


def test_git_itself_keeps_no_two_such_branches(tmp_path: Path) -> None:
    repo = shop(tmp_path / "shop")
    repo.git("branch", "poisson-repairs/trunk")
    assert repo.raw("branch", "poisson-repairs", check=False).returncode != 0


@pytest.mark.parametrize("name", ["poisson-repairs-2", "team/poisson-repairs", "team/poisson-repairs/trunk", "poisson-repairsx/trunk"])
def test_a_name_git_keeps_beside_it_is_taken(tmp_path: Path, name: str) -> None:
    repo = shop(tmp_path / "shop")
    repo.git("branch", name)
    repo.git("branch", "poisson-repairs")
    assert a.act().init(repo.root, branch=name).workflow_written
    assert f"'{name}'" in repo.path(a.WORKFLOW_PATH).read_text(encoding="ascii")
