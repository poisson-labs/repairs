"""`init` refuses the results branch as the branch to measure: `append` never measures the
branch it writes to, so the workflow would fail on every push."""

from __future__ import annotations

from pathlib import Path

import pytest

import repairs_action as a
import repairs_world as w

WORKFLOW, CONFIG = a.WORKFLOW_PATH, a.CONFIG_PATH


def test_the_results_branch_given_as_the_branch_to_measure_is_refused_and_nothing_is_written(tmp_path: Path) -> None:
    repo = a.town(tmp_path / "shop")
    before = a.local_state(repo)
    done = w.command("init", "--branch", "poisson-repairs", cwd=repo.root)
    sentence = w.refused(done)
    assert "poisson-repairs" not in sentence and "/" not in sentence
    assert a.local_state(repo) == before
    assert not (repo.root / WORKFLOW).exists() and not (repo.root / CONFIG).exists()
    action = a.act()
    with pytest.raises(action.AppendError) as caught:
        action.init(repo.root, branch="poisson-repairs")
    assert caught.value.reason == "branch" and str(caught.value) == sentence


def test_checked_out_on_the_results_branch_with_no_branch_given_it_is_refused_too(tmp_path: Path) -> None:
    repo = a.town(tmp_path / "shop")
    repo.branch("poisson-repairs")
    done = w.command("init", cwd=repo.root)
    assert w.refused(done) == w.refused(w.command("init", "--branch", "poisson-repairs", cwd=repo.root))
    assert not (repo.root / WORKFLOW).exists() and not (repo.root / CONFIG).exists()
    # Any other branch is written as before, from the same checkout.
    assert w.command("init", "--branch", "main", cwd=repo.root).code == 0
    assert (repo.root / WORKFLOW).read_text(encoding="utf-8") == a.act().workflow_text(branch="main")


def test_a_name_that_only_holds_the_results_branchs_name_is_taken(tmp_path: Path) -> None:
    repo = a.town(tmp_path / "shop")
    for name in ("poisson-repairs-2", "team/poisson-repairs", "Poisson-Repairs"):
        assert a.act().init(repo.root, branch=name).workflow_written is True
        (repo.root / WORKFLOW).unlink()
