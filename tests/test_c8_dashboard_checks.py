"""The checks across the keys of one results line, and the forms of the text a line holds: a
line that contradicts itself, or holds a character no page may write, is refused (C8.147)."""

from __future__ import annotations

import copy
from typing import Any, Callable

import pytest

import repairs_dashboard as db

NAME = "review at merge"


def renamed(made: dict[str, Any], name: str) -> dict[str, Any]:
    """The declared process change under another name, in its period and in its comparison."""
    return db.put(db.put(made, "periods.1.name", name), "comparisons.0.after", name)


def put_all(made: dict[str, Any], **paths: Any) -> dict[str, Any]:
    for path, value in paths.items():
        db.put(made, path.replace("__", "."), value)
    return made


def third_period(made: dict[str, Any], comparisons: Any) -> dict[str, Any]:
    made["periods"] = [db.period("baseline", None, db.CHANGED_AT, 4, 25), db.period(NAME, db.CHANGED_AT, None, 1, 15)]
    made["comparisons"] = comparisons
    return made


BROKEN: dict[str, Callable[[dict[str, Any]], Any]] = {
    # GitHub read, with a labeled value null
    "read with a null labeled": lambda made: db.put(made, "labeled", None),
    "read with a null curve": lambda made: db.put(made, "curve", None),
    "read with a null with_pr": lambda made: db.put(made, "landings.with_pr", None),
    "read with null labeled escapes": lambda made: db.put(made, "escapes.labeled", None),
    "read with null periods": lambda made: db.put(made, "periods", None),
    "read with null comparisons": lambda made: db.put(made, "comparisons", None),
    # GitHub not read, with a labeled value there
    "not read with a labeled family": lambda made: db.put(db.not_read(made), "labeled", db.family(5, 40, labeled=True)),
    "not read with a labeled rate in by_class": lambda made: db.put(db.not_read(made), "by_class.tests_ci.labeled", db.rate(3, 20)),
    "not read with a labeled rate in by_node": lambda made: db.put(db.not_read(made), "by_node.cart.labeled", db.rate(3, 20)),
    "not read with a curve": lambda made: db.put(db.not_read(made), "curve", db.curve([0.0, 0.1])),
    "not read with with_pr": lambda made: db.put(db.not_read(made), "landings.with_pr", 0),
    "not read with labeled escapes": lambda made: db.put(db.not_read(made), "escapes.labeled", db.escapes()),
    "not read with periods": lambda made: db.put(db.not_read(made), "periods", [db.period("baseline", None, None, 0, 0)]),
    "not read with comparisons": lambda made: db.put(db.not_read(made), "comparisons", []),
    # a rate
    "a rate with n of 0": lambda made: put_all(made, revert__rate__k=0, revert__rate__n=0, revert__rate__share=0.0),
    "a rate with k above n": lambda made: put_all(made, labeled__rate__k=41),
    "a rate with k above n in by_class": lambda made: put_all(made, by_class__docs__revert__k=39),
    "a rate with n of 0 in a period": lambda made: put_all(made, periods__1__rate__k=0, periods__1__rate__n=0),
    "an inferred rate with k above n": lambda made: put_all(made, inferred__high__k=41),
    # inferred
    "on with a null low and a high": lambda made: db.put(made, "inferred.low", None),
    "on with a low and a null high": lambda made: db.put(made, "inferred.high", None),
    "on with a null interval alone": lambda made: db.put(made, "inferred.interval", None),
    "on with null inferred escapes": lambda made: db.put(made, "escapes.inferred", None),
    "off with inferred escapes": lambda made: db.put(made, "inferred", {"on": False}),
    # the curve
    "a curve of no day": lambda made: db.put(made, "curve", {"family": "labeled", "days": [], "repaired_share": []}),
    "a curve that skips a day": lambda made: db.put(made, "curve", {"family": "labeled", "days": [0, 2], "repaired_share": [0.0, 0.1]}),
    "a curve that starts at day 1": lambda made: db.put(made, "curve", {"family": "labeled", "days": [1, 2], "repaired_share": [0.0, 0.1]}),
    "a curve out of order": lambda made: db.put(made, "curve", {"family": "labeled", "days": [0, 2, 1], "repaired_share": [0.0, 0.1, 0.1]}),
    "a curve with one share fewer than days": lambda made: db.put(made, "curve", {"family": "labeled", "days": [0, 1, 2], "repaired_share": [0.0, 0.1]}),
    "a curve with one share more than days": lambda made: db.put(made, "curve", {"family": "labeled", "days": [0, 1], "repaired_share": [0.0, 0.1, 0.1]}),
    # periods
    "no period": lambda made: put_all(made, periods=[], comparisons=[]),
    "a first period not named baseline": lambda made: put_all(made, periods__0__name="before", comparisons__0__before="before"),
    "a baseline that has a start": lambda made: put_all(made, periods__0__from="2026-01-01T00:00:00Z"),
    "two periods with null comparisons": lambda made: third_period(made, None),
    "two periods with no comparison": lambda made: third_period(made, []),
    "two periods with two comparisons": lambda made: third_period(made, [db.comparison("baseline", NAME, db.CHANGED_AT), db.comparison("baseline", NAME, db.CHANGED_AT)]),
    "one period with one comparison": lambda made: put_all(made, periods=[db.period("baseline", None, None, 5, 40)]),
    # the text of a process change's name
    "a name holding a carriage return": lambda made: renamed(made, "review\rat merge"),
    "a name holding a line feed": lambda made: renamed(made, "review\nat merge"),
    "a name holding a tab": lambda made: renamed(made, "review\tat merge"),
    "a name holding U+2028": lambda made: renamed(made, "review at merge"),
    "a name holding U+2029": lambda made: renamed(made, "review at merge"),
    "a name holding a NUL": lambda made: renamed(made, "review\x00at merge"),
    "a name holding U+0085": lambda made: renamed(made, "review\x85at merge"),
    "a name with a leading space": lambda made: renamed(made, " review at merge"),
    "a name with a trailing space": lambda made: renamed(made, "review at merge "),
    "a period's name holding a carriage return, its comparison's not": lambda made: db.put(made, "periods.1.name", "review\rat merge"),
    "a comparison's name holding a carriage return, its period's not": lambda made: db.put(made, "comparisons.0.after", "review\rat merge"),
    "a before holding a tab": lambda made: db.put(made, "comparisons.0.before", "base\tline"),
    # a branch, a tag, a version
    "a branch holding a space": lambda made: db.put(made, "branch", "ma in"),
    "a branch holding a carriage return": lambda made: db.put(made, "branch", "main\r"),
    "a branch holding a line feed": lambda made: db.put(made, "branch", "main\n"),
    "a tag holding a space": lambda made: db.put(made, "escapes.revert.releases.0.tag", "v0.1.0 beta"),
    "a tag holding a carriage return": lambda made: db.put(made, "escapes.labeled.releases.1.tag", "v0.2.0\r"),
    "a link's tag holding a space": lambda made: db.put(made, "new_links.0.escape", "v0.1.0 beta"),
    "a link's tag holding a carriage return": lambda made: db.put(made, "new_links.0.escape", "\rv0.1.0"),
    "a version holding a space": lambda made: db.put(made, "versions.poisson-graph", "0.2.0 (local)"),
    "a version holding a carriage return": lambda made: db.put(made, "versions.poisson-prove", "0.7.0\r"),
    "a version holding U+2028": lambda made: db.put(made, "versions.poisson-repairs", "0.1.0 "),
    "a part of the system named with a carriage return": lambda made: db.put(made, "by_node.cart\r", copy.deepcopy(made["by_node"]["cart"])),
    "a repo holding a carriage return": lambda made: db.put(made, "repo", "acme/shop\r"),
}


@pytest.mark.parametrize("place", (1, 2, 3))
@pytest.mark.parametrize("case", sorted(BROKEN))
def test_c8_147_a_line_that_breaks_a_check_across_keys_or_a_form_of_text_is_refused_at_its_line(case: str, place: int) -> None:
    lines: list[Any] = [db.rich(0), db.rich(1), db.rich(2)]
    lines[place - 1] = BROKEN[case](db.rich(place - 1))
    data = db.text(lines)
    db.refuses_line(data, place)
    db.refuses_line(data, place, repo="acme/shop", branch="main")


@pytest.mark.parametrize("case", sorted(BROKEN))
def test_c8_147_the_same_line_in_another_series_is_refused_too(case: str) -> None:
    bad = BROKEN[case](db.rich(1))
    if not isinstance(bad.get("repo"), str) or bad["repo"] == "acme/shop":
        bad["repo"] = "other/thing"
    data = db.text([db.rich(0), bad, db.rich(2)])
    db.refuses_line(data, 2, repo="acme/shop", branch="main")


def test_c8_147_the_broken_lines_differ_from_a_whole_one_only_as_named() -> None:
    # The control: the line each case starts from reads, so each refusal above is for the one thing the case breaks.
    lines = [db.rich(0), db.rich(1), db.rich(2), db.not_read(db.rich(3))]
    assert list(db.load(lines).lines) == lines


SOUND: dict[str, Callable[[dict[str, Any]], Any]] = {
    "not read, every labeled value null": db.not_read,
    "not read, with no node": lambda made: db.not_read(db.put(made, "by_node", None)),
    "inference on with no matured landing": lambda made: put_all(made, inferred=db.inferred_on(None)),
    "inference off": lambda made: put_all(made, inferred={"on": False}, escapes__inferred=None),
    "a curve of one day": lambda made: db.put(made, "curve", db.curve([0.0])),
    "a curve of two days": lambda made: db.put(made, "curve", db.curve([0.0, 0.5])),
    "one period and no comparison": lambda made: put_all(made, periods=[db.period("baseline", None, None, 5, 40)], comparisons=[]),
    "every rate null": lambda made: put_all(
        made, labeled__rate=None, revert__rate=None, confirmed__rate=None, inferred=db.inferred_on(None), periods__0__rate=None, periods__1__rate=None,
        by_class={cls: {"labeled": None, "revert": None} for cls in db.CLASSES}, by_node={"cart": {"labeled": None, "revert": None}},
        comparisons__0__p=None, comparisons__0__p_holm=None, comparisons__0__difference=None, comparisons__0__smallest_fall=None, comparisons__0__word="too small to tell",
    ),
    "a rate of none of n": lambda made: put_all(made, revert__rate=db.rate(0, 40)),
    "a rate of all of n": lambda made: put_all(made, revert__rate=db.rate(40, 40)),
    "a name of one printable letter outside ascii": lambda made: renamed(made, "é"),
    "a name with spaces inside": lambda made: renamed(made, "review  at  merge"),
    "no release": lambda made: put_all(made, escapes={name: db.escapes() for name in ("labeled", "revert", "confirmed", "inferred")}),
    "no link": lambda made: db.put(made, "new_links", []),
}


@pytest.mark.parametrize("case", sorted(SOUND))
def test_c8_147_every_line_that_is_read_is_drawn_without_an_exception(case: str) -> None:
    made = SOUND[case](db.rich(1))
    for lines in ([made], [db.rich(0), made], [made, db.rich(2)], [db.line(0), made, db.line(2)], [made, SOUND[case](db.rich(2))]):
        assert list(db.load(lines).lines) == lines
        got = db.page(lines)
        assert got.has("labeled") and got.has("limits")
        assert "\r" not in got.raw


def test_c8_147_a_line_that_did_not_read_github_reads_with_every_labeled_value_null() -> None:
    made = db.not_read(db.rich(0))
    assert made["github"] == "not_read"
    assert [made[key] for key in ("labeled", "curve", "periods", "comparisons")] == [None] * 4
    assert made["landings"]["with_pr"] is None and made["escapes"]["labeled"] is None
    assert all(pair["labeled"] is None for group in (made["by_class"], made["by_node"]) for pair in group.values())
    assert list(db.load([made]).lines) == [made]
    assert db.page([made]).fact("Tied to a pull request") == "not read"
