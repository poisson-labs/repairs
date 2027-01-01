"""Which lines of a results file a page is for: its one series, or the one named, the slug
compared without case and the branch exactly; no other series reaches the page (C8.128)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import repairs_dashboard as db

#: One marker per text another series holds. None may reach a page of the series asked for.
MARKS = {"branch": "QXOTHERBRANCH", "tag": "QXOTHERTAG", "node": "QXOTHERNODE", "change": "QXOTHERCHANGE", "version": "9.9.9.dev77", "head": "f" * 40}


def other(place: int, *, repo: str = "other/thing", branch: str = "main") -> dict[str, Any]:
    """A line of another series, every text of it marked and every count its own."""
    made = db.rich(place, repo=repo, branch=branch, head=MARKS["head"], window_days=77, landings={"all": 61001, "matured": 61003, "with_pr": 61007})
    for name in ("labeled", "revert", "confirmed", "inferred"):
        for item in made["escapes"][name]["releases"]:
            item["tag"] = MARKS["tag"]
    made["new_links"][0]["escape"] = MARKS["tag"]
    made["by_node"] = {MARKS["node"]: made["by_node"]["cart"]}
    made["periods"][1]["name"] = made["comparisons"][0]["after"] = MARKS["change"]
    made["versions"]["poisson-prove"] = MARKS["version"]
    made["labeled"]["repairing"] = 61009
    return made


def unmarked(page: db.Page) -> None:
    for name, mark in MARKS.items():
        assert mark not in page.raw, name
    for count in ("61001", "61003", "61007", "61009", "77 days"):
        assert count not in page.raw, count


def test_c8_128_a_file_of_one_series_needs_no_option(tmp_path: Path) -> None:
    lines = [db.rich(0), db.rich(1), db.rich(2)]
    got = db.load(lines)
    assert (got.repo, got.branch, len(got.lines)) == ("acme/shop", "main", 3)
    made = db.Files(tmp_path, lines)
    assert made.write().lines == 3
    assert made.page().fact("Results lines").startswith("3, ")


@pytest.mark.parametrize(
    "others, sentence",
    (
        ([other(1)], db.SEVERAL),
        ([other(1, repo="acme/shop", branch=MARKS["branch"])], db.BRANCHES),
        ([other(1, repo="acme/shop", branch="Main")], db.BRANCHES),
        ([other(1, repo="acme/store")], db.SEVERAL),
        ([other(1, repo="acme2/shop")], db.SEVERAL),
        ([other(1), other(3, repo="acme/shop", branch=MARKS["branch"])], db.SEVERAL),
    ),
    ids=("two repos", "two branches of one repo", "two branches that differ in case", "two names under one owner", "two owners of one name", "three series"),
)
def test_c8_128_a_file_of_more_than_one_series_is_refused_without_the_two_options(tmp_path: Path, others: list[dict[str, Any]], sentence: str) -> None:
    lines = [db.rich(0), *others, db.rich(2)]
    pairs = ", ".join(sorted({f"{made['repo']} {made['branch']}" for made in lines}))
    several = sentence.format(pairs=pairs)
    assert db.refusal(lambda: db.load(lines)) == ("several", several)
    assert db.refusal(lambda: db.load(list(reversed(lines)))) == ("several", several)
    made = db.Files(tmp_path, lines)
    assert db.refusal(made.write) == ("several", several)
    assert not made.out.exists()


@pytest.mark.parametrize("second", ("another repo", "another branch"))
def test_c8_128_with_the_two_options_the_page_is_of_that_series_alone(tmp_path: Path, second: str) -> None:
    more = {"repo": "other/thing"} if second == "another repo" else {"repo": "acme/shop", "branch": MARKS["branch"]}
    mine = [db.rich(0), db.rich(2), db.rich(5)]
    lines = [other(1, **more), mine[0], mine[1], other(3, **more), other(4, **more), mine[2], other(6, **more)]
    got = db.load(lines, repo="acme/shop", branch="main")
    assert list(got.lines) == mine and (got.repo, got.branch) == ("acme/shop", "main")
    made = db.Files(tmp_path, lines)
    assert made.write(repo="acme/shop", branch="main").lines == 3
    page = made.page()
    assert page.raw == db.html_of(mine), "the page is the one the series' lines alone give"
    unmarked(page)
    assert page.fact("Results lines") == f"3, as of {mine[0]['as_of']} to {mine[2]['as_of']}"
    assert len(page.table("lines").rows) == 3
    assert len(page.table("links").rows) == 6
    for name in db.FAMILIES:
        assert db.path(page.chart(name), "dot").count("M") == 3
    # The other series, asked for, is a page of its own lines.
    theirs = db.page(lines, repo=more["repo"], branch=more.get("branch", "main"))
    assert len(theirs.table("lines").rows) == 4 and theirs.fact("Head") == MARKS["head"]


def test_c8_128_a_line_of_another_series_last_in_the_file_is_not_the_latest_line() -> None:
    lines = [db.rich(0), db.rich(1), other(2)]
    page = db.page(lines, repo="acme/shop", branch="main")
    assert page.fact("Head") == db.ident(1) and page.fact("Window") == "30 days"
    unmarked(page)


@pytest.mark.parametrize("asked", ("acme/shop", "ACME/SHOP", "Acme/shop", "acme/Shop"))
def test_c8_128_the_slug_is_matched_without_case(asked: str) -> None:
    lines = [db.line(0, repo="Acme/Shop"), other(1), db.line(2, repo="acme/shop"), db.line(3, repo="ACME/shop")]
    got = db.load(lines, repo=asked, branch="main")
    assert len(got.lines) == 3 and got.repo == "ACME/shop"
    # Two spellings of one slug are one series: no option is needed for them.
    assert len(db.load([lines[0], lines[2], lines[3]]).lines) == 3


def test_c8_128_the_branch_is_matched_exactly() -> None:
    lines = [db.line(0), db.line(1, branch="Main")]
    assert len(db.load(lines, repo="acme/shop", branch="main").lines) == 1
    assert len(db.load(lines, repo="acme/shop", branch="Main").lines) == 1
    assert db.refusal(lambda: db.load(lines, repo="acme/shop", branch="MAIN")) == ("empty", db.EMPTY)


@pytest.mark.parametrize("repo, branch", (("acme/store", "main"), ("acme/shop", "release"), ("other/thing", "main"), ("acme/sho", "main"), ("acme/shop", "mai")))
def test_c8_128_a_series_with_no_line_is_empty(tmp_path: Path, repo: str, branch: str) -> None:
    lines = [db.line(0), db.line(1)]
    assert db.refusal(lambda: db.load(lines, repo=repo, branch=branch)) == ("empty", db.EMPTY)
    made = db.Files(tmp_path, lines)
    assert db.refusal(lambda: made.write(repo=repo, branch=branch)) == ("empty", db.EMPTY)
    assert not made.out.exists() and db.temporary(made.out.parent) == []


@pytest.mark.parametrize("repo", ("shop", "acme/", "/shop", "acme/shop/x", "acme shop", "acme/sh op", "", "acme/shöp", "https://github.com/acme/shop", "acme/shop\n"))
def test_c8_128_a_repo_that_is_not_a_slug_is_refused(tmp_path: Path, repo: str) -> None:
    assert db.refusal(lambda: db.load([db.line(0)], repo=repo, branch="main")) == ("series", db.SERIES)
    made = db.Files(tmp_path)
    assert db.refusal(lambda: made.write(repo=repo, branch="main")) == ("series", db.SERIES)
    assert not made.out.exists()


@pytest.mark.parametrize("branch", ("", "two words", " main", "main\n", "ma\tin", "x" * 256, "main "))
def test_c8_128_a_branch_that_is_not_a_name_is_refused(tmp_path: Path, branch: str) -> None:
    assert db.refusal(lambda: db.load([db.line(0)], repo="acme/shop", branch=branch)) == ("series", db.SERIES)
    made = db.Files(tmp_path)
    assert db.refusal(lambda: made.write(repo="acme/shop", branch=branch)) == ("series", db.SERIES)
    assert not made.out.exists()


def test_c8_128_the_two_options_are_judged_before_the_results_file_is_opened(tmp_path: Path) -> None:
    made = db.Files(tmp_path)
    made.source.unlink()
    assert db.refusal(lambda: made.write(repo="shop", branch="main")) == ("series", db.SERIES)
    assert db.refusal(lambda: made.write(repo="acme/shop", branch=None)) == ("series", db.SERIES)
    assert db.refusal(lambda: made.write(repo="acme/shop", branch="main")) == ("missing", db.MISSING.format(option="--from"))


def test_c8_128_a_bad_line_of_another_series_still_refuses_the_file() -> None:
    lines = [db.line(0), db.changed(other(1), window_days=0), db.line(2)]
    db.refuses_line(lines, 2, repo="acme/shop", branch="main")
    newer = [db.line(0), db.changed(other(1), schema="poisson-repairs.result/2")]
    assert db.refusal(lambda: db.load(newer, repo="acme/shop", branch="main")) == ("newer_results", db.NEWER_LINE.format(n=2))
