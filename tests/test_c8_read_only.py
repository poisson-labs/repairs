"""The collector changes nothing in the repository and runs only read-only git (C8.30), and a
shallow clone is refused (C8.31)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

import repairs_world as w

#: Words that set, add or remove a value when given to `git config`.
CONFIG_WRITES = ("--add", "--unset", "--unset-all", "--replace-all", "--rename-section", "--remove-section", "-e", "--edit", "set", "unset")


@pytest.fixture()
def cloned(tmp_path: Path) -> dict[str, object]:
    """A checkout whose `origin` holds a commit and a tag the checkout lacks. One tracked file's
    modification time is put back to a fixed moment, so the index no longer matches the file:
    a git command that refreshes the index would rewrite it, every time and not only when the
    second happens to turn over."""
    origin = w.Repo(tmp_path / "origin", origin=None)
    origin.commit("Start the shop", {"src/app.py": w.lines("app", 6), "README.md": "The shop\n"})
    origin.commit("Change the app", {"src/app.py": w.lines("app", 4)})
    origin.tag("v0.1.0")
    w.Repo(tmp_path / "seed", origin=None)  # checks git before the clone below
    here = tmp_path / "checkout"
    w.subprocess.run(
        [w.GIT, "clone", "-q", "--no-hardlinks", str(origin.root), str(here)], check=True, capture_output=True, env=origin.env(),
    )
    origin.commit("A commit the checkout lacks", {"src/late.py": w.lines("late", 3)})
    origin.tag("v0.2.0")
    tracked = here / "src" / "app.py"
    os.utime(tracked, (w.T0, w.T0))
    (here / "untracked.txt").write_text("left alone\n", encoding="utf-8")
    return {"origin": origin, "here": here, "head": origin.head("v0.1.0"), "late": origin.head()}


def test_c8_30_the_repository_is_left_byte_for_byte_as_it_was(tmp_path: Path, cloned: dict) -> None:
    here = cloned["here"]
    out = tmp_path / "out" / "landings.json"
    out.parent.mkdir()
    before = w.snapshot(here)
    assert any(name.startswith(".git/") for name in before) and "src/app.py" in before
    done = w.command("collect", "--out", out, "--offline", "--repo", "acme/shop", cwd=here)
    assert done.line()["head"] == cloned["head"]
    after = w.snapshot(here)
    assert sorted(after) == sorted(before)
    assert after == before
    assert ".git/FETCH_HEAD" not in after


def test_c8_30_the_call_leaves_it_as_it_was_too(cloned: dict) -> None:
    here = cloned["here"]
    before = w.snapshot(here)
    got = w.collect(here, branch=None)
    assert got.document.head == cloned["head"]
    assert w.snapshot(here) == before


def test_c8_30_nothing_is_fetched_from_origin(tmp_path: Path, cloned: dict) -> None:
    document = w.collect(cloned["here"], branch=None).document
    assert cloned["late"] not in {landing.id for landing in document.landings}
    assert [release.tag for release in document.releases] == ["v0.1.0"]


def test_c8_30_every_git_subcommand_run_is_a_read_only_one(tmp_path: Path, cloned: dict) -> None:
    env, log = w.stand_in_git(tmp_path / "bin")
    out = tmp_path / "landings.json"
    done = w.command("collect", "--out", out, "--offline", "--repo", "acme/shop", cwd=cloned["here"], env=env)
    assert done.code == 0, done.err
    calls = w.git_calls(log)
    assert calls, "no git call went through the git that is first on the path"
    assert [call["sub"] for call in calls if call["sub"] not in w.READ_ONLY] == []
    for call in calls:
        if call["sub"] == "config":
            assert "--get" in call["rest"], call["argv"]
            assert [word for word in call["rest"] if word in CONFIG_WRITES] == [], call["argv"]
            assert len([word for word in call["rest"] if not word.startswith("-")]) == 1, call["argv"]
    ran = {call["sub"] for call in calls}
    assert {"rev-list", "log"} & ran, "the branch's history was read without rev-list or log"


def test_c8_30_git_is_run_without_optional_locks(tmp_path: Path, cloned: dict) -> None:
    env, log = w.stand_in_git(tmp_path / "bin")
    done = w.command("collect", "--out", tmp_path / "landings.json", "--offline", "--repo", "acme/shop", cwd=cloned["here"], env=env)
    assert done.code == 0, done.err
    calls = w.git_calls(log)
    assert calls
    assert [call["argv"] for call in calls if call["env"]["GIT_OPTIONAL_LOCKS"] != "0"] == []


def shallow_clone(tmp_path: Path) -> Path:
    origin = w.Repo(tmp_path / "origin", origin=None)
    for n in range(1, 4):
        origin.commit(f"Step {n}", {"src/app.py": w.lines("app", n + 2)})
    here = tmp_path / "shallow"
    w.subprocess.run(
        [w.GIT, "clone", "-q", "--depth", "1", origin.root.as_uri(), str(here)], check=True, capture_output=True, env=origin.env(),
    )
    assert w.subprocess.run([w.GIT, "rev-parse", "--is-shallow-repository"], cwd=here, capture_output=True, check=True).stdout.strip() == b"true"
    return here


def test_c8_31_a_shallow_clone_is_refused_by_the_command(tmp_path: Path) -> None:
    here = shallow_clone(tmp_path)
    folder = tmp_path / "out"
    folder.mkdir()
    out = folder / "landings.json"
    done = w.command("collect", "--out", out, "--offline", "--repo", "acme/shop", cwd=here)
    sentence = w.refused(done, out=out)
    assert "fetch-depth: 0" in sentence
    assert w.names(folder) == []


def test_c8_31_a_shallow_clone_is_refused_by_the_call(tmp_path: Path) -> None:
    here = shallow_clone(tmp_path)
    reason, sentence = w.reason_of(lambda: w.collect(here, branch=None))
    assert reason == "shallow"
    assert "fetch-depth: 0" in sentence


def test_c8_31_a_shallow_clone_is_refused_with_github_read_too(tmp_path: Path) -> None:
    import repairs_hub as hubs

    here = shallow_clone(tmp_path)
    out = tmp_path / "landings.json"
    with hubs.Hub() as hub:
        done = w.command("collect", "--out", out, "--repo", "acme/shop", cwd=here, env={"GITHUB_API_URL": hub.url})
    assert "fetch-depth: 0" in w.refused(done, out=out)
