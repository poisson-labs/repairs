"""Two measured branches in one results file: the command `init` prints draws the page of its
branch as printed, `--branch` alone is enough where one repo has that branch, and the refusal
names what the file holds (C8.164)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import repairs_action as a
import repairs_dashboard as db
import repairs_local as lv
import repairs_world as w
from test_c8_see_the_numbers import shell
hub = a.hub  # the stand-in GitHub, as a fixture


def told(*pairs: str) -> str:
    return db.SEVERAL.format(pairs=", ".join(pairs))


def branches(*pairs: str) -> str:
    """What a file of one repo says: the branch is the one option it takes."""
    return db.BRANCHES.format(pairs=", ".join(pairs))


@pytest.mark.parametrize("branch", ("main", "shop-till"))
def test_c8_164_the_last_line_of_init_draws_the_page_of_each_measured_branch(tmp_path: Path, hub: Any, branch: str) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    a.appended(a.append(repo, hub))
    repo.branch("shop-till")
    repo.commit("Count the till twice", {"src/till.py": w.lines("till", 9)}, at=w.T0 + 51 * w.DAY)
    repo.git("push", "-q", "origin", "shop-till")
    a.appended(a.append(repo, hub))
    assert [line["branch"] for line in a.rows(origin.file())] == ["main", "shop-till"]

    here = tmp_path / "clones" / "shop"
    here.parent.mkdir()
    repo.git("clone", "-q", "-b", branch, f"file://{origin.root}", str(here))
    last = w.command("init", cwd=here).out.splitlines()[-1]
    done = shell(last.partition(": ")[2], here)
    assert done.returncode == 0, done.stderr
    assert done.stdout == b"Wrote the dashboard from 1 results line.\n"
    assert db.Page((here.parent / "repairs.html").read_text(encoding="ascii")).title == f"Repairs dashboard, acme/shop, {branch}"


def test_c8_164_the_branch_alone_takes_the_lines_of_the_one_repo_that_has_it() -> None:
    lines = [db.rich(0, repo="Acme/Shop"), db.rich(1, branch="develop"), db.rich(2), db.rich(3, repo="acme/store", branch="trunk")]
    got = db.load(lines, branch="main")
    assert (got.repo, got.branch, list(got.lines)) == ("acme/shop", "main", [lines[0], lines[2]]), "two spellings of a slug are one repo"
    assert db.html_of(lines, branch="main") == db.html_of(lines, repo="acme/shop", branch="main")
    assert db.load(lines, branch="trunk").repo == "acme/store"
    assert len(db.load([db.rich(0)], branch="main").lines) == 1


def test_c8_164_a_branch_two_repos_have_is_refused_and_every_pair_is_named() -> None:
    lines = [db.rich(0, repo="other/thing"), db.rich(1), db.rich(2, branch="develop"), db.rich(3, repo="ACME/shop")]
    # Each slug as the latest line of its own series writes it.
    several = told("acme/shop develop", "ACME/shop main", "other/thing main")
    assert db.refusal(lambda: db.load(lines, branch="main")) == ("several", several)
    assert len(db.load(lines, branch="develop").lines) == 1
    assert len(db.load(lines, repo="acme/shop", branch="main").lines) == 2


def test_c8_164_the_refusal_names_each_pair_once_in_text_order() -> None:
    lines = [db.rich(n, branch=branch) for n, branch in enumerate(("trunk", "develop", "trunk", "main", "develop"))]
    assert db.refusal(lambda: db.load(lines)) == ("several", branches("acme/shop develop", "acme/shop main", "acme/shop trunk"))


def test_c8_164_a_file_of_one_repo_asks_for_the_branch_alone_and_the_branch_is_enough() -> None:
    lines = [db.rich(0), db.rich(1, branch="develop")]
    reason, sentence = db.refusal(lambda: db.load(lines))
    assert (reason, sentence) == ("several", "The results file holds more than one branch; pass --branch. It holds: acme/shop develop, acme/shop main.")
    assert "--repo" not in sentence
    for branch in ("develop", "main"):
        assert len(db.load(lines, branch=branch).lines) == 1


def test_c8_164_one_repo_spelled_in_two_cases_is_one_repo() -> None:
    lines = [db.rich(0, repo="Acme/Shop"), db.rich(1, repo="acme/shop", branch="develop"), db.rich(2, repo="ACME/shop", branch="develop")]
    for order in (lines, lines[:2]):
        assert db.refusal(lambda: db.load(order)) == ("several", branches(f"{order[-1]['repo']} develop", "Acme/Shop main"))


@pytest.mark.parametrize("repo, branch", (("acme/store", "main"), ("acme/store", "develop"), ("other/shop", "main"), ("other/shop", "develop")))
def test_c8_164_a_file_of_two_repos_asks_for_both_options(repo: str, branch: str) -> None:
    lines = [db.rich(0), db.rich(1, repo=repo, branch=branch)]
    assert db.refusal(lambda: db.load(lines)) == (
        "several",
        f"The results file holds more than one repo or branch; pass --repo and --branch. It holds: acme/shop main, {repo} {branch}.",
    )


def test_c8_164_a_second_repo_anywhere_in_the_file_asks_for_both_options() -> None:
    # Two branches of one repo, and one line of another: a branch alone may not be enough.
    lines = [db.rich(0), db.rich(1, branch="develop"), db.rich(2, repo="other/thing", branch="trunk")]
    assert db.refusal(lambda: db.load(lines)) == ("several", told("acme/shop develop", "acme/shop main", "other/thing trunk"))


@pytest.mark.parametrize("name", ("x\x1b[2Jy", "a\u202eb", "two\nlines", "\ud800"))
def test_c8_164_no_name_a_terminal_would_act_on_reaches_the_refusal(name: str) -> None:
    db.refuses_line([db.rich(0), db.rich(1, branch=name)], 2)


def test_c8_164_a_branch_no_line_has_and_a_word_that_is_no_branch_are_refused_as_before() -> None:
    lines = [db.rich(0), db.rich(1, branch="develop")]
    assert db.refusal(lambda: db.load(lines, branch="trunk")) == ("empty", db.EMPTY)
    assert db.refusal(lambda: db.load(lines, branch="Main")) == ("empty", db.EMPTY)
    for branch in ("", "two words", "main\n"):
        assert db.refusal(lambda: db.load(lines, branch=branch)) == ("series", db.SERIES)
    # A repo with no branch is still not a series.
    assert db.refusal(lambda: db.load(lines, repo="acme/shop")) == ("series", db.SERIES)


def test_c8_164_the_command_says_what_each_option_needs(tmp_path: Path) -> None:
    made = db.Files(tmp_path, [db.rich(0), db.rich(1, branch="develop")])
    done = lv.cli(*made.args(), "--repo", "acme/shop", cwd=made.root)
    assert done.code == 2 and "error: --repo is given only with --branch" in done.err
    done = lv.cli(*made.args(), cwd=made.root)
    assert (done.code, done.err) == (1, f"poisson-repairs: {branches('acme/shop develop', 'acme/shop main')}\n")
    done = lv.cli(*made.args(), "--branch", "develop", cwd=made.root)
    assert (done.code, done.out, done.raw_err) == (0, "Wrote the dashboard from 1 results line.\n", b"")
    assert made.page().fact("Branch") == "develop"
