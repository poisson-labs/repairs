"""`append` measures the branch and the repository it found when it started, whatever is checked out
or set meanwhile: its line, and the look for a line already there, are about one branch."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import repairs_action as a
import repairs_world as w

hub = a.hub  # the stand-in GitHub, as a fixture


def after_the_start(tmp_path: Path, hub: Any, repo: w.Repo, to: str) -> tuple[str, int]:
    """The first git command an `append` runs once it has found its branch and its head: a run of
    its own, on a file it alone writes, tells which that is."""
    stand = a.StandIn(tmp_path / "look")
    a.appended(a.append(repo, hub, "--to", f"file:{tmp_path / 'look.jsonl'}" if to == "file" else "branch:look", env=stand.env))
    subs = stand.subs()
    place = subs.index("symbolic-ref") + 2  # the branch's name, then its tip
    assert subs[place - 1] == "rev-parse"
    return subs[place], subs[: place + 1].count(subs[place])


@pytest.mark.parametrize("to", ["file", "branch"])
def test_another_branch_checked_out_meanwhile_changes_nothing(tmp_path: Path, hub: Any, to: str) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    repo.git("branch", "release", repo.ids[4])
    want = a.report_json(repo, hub, "--results", "/dev/null")
    file = tmp_path / "results.jsonl"
    target = f"file:{file}" if to == "file" else f"branch:{a.TARGET}"
    sub, nth = after_the_start(tmp_path, hub, repo, to)
    stand = a.StandIn(tmp_path / "stand")
    stand.before(sub, nth, [w.GIT, "checkout", "-q", "release"], cwd=repo.root)
    a.appended(a.append(repo, hub, "--to", target, env=stand.env))
    assert stand.ran(sub, nth)["code"] == 0 and repo.git("symbolic-ref", "--short", "HEAD") == "release"
    line, = a.rows(file.read_bytes() if to == "file" else origin.file())
    assert (line["branch"], line["head"]) == ("main", repo.ids[5])
    assert line == want
    # The head has its line: a second run finds it.
    a.already(a.append(repo, hub, "--to", target, "--branch", "main"))


def test_an_origin_set_to_another_repository_meanwhile_changes_nothing(tmp_path: Path, hub: Any) -> None:
    repo, _ = a.world(tmp_path)
    a.serve(hub, repo.ids)
    file = tmp_path / "results.jsonl"
    sub, nth = after_the_start(tmp_path, hub, repo, "file")
    stand = a.StandIn(tmp_path / "stand")
    stand.before(sub, nth, [w.GIT, "config", "remote.origin.url", "https://github.com/acme/other.git"], cwd=repo.root)
    a.appended(a.append(repo, hub, "--to", f"file:{file}", env=stand.env))
    assert stand.ran(sub, nth)["code"] == 0 and repo.git("config", "remote.origin.url").endswith("/other.git")
    line, = a.rows(file.read_bytes())
    assert (line["repo"], line["head"]) == ("acme/shop", repo.ids[5])
