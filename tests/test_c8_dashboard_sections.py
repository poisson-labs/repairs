"""The page's sections: their order, ids and headings, and each one that is shown only in its
case (C8.129)."""

from __future__ import annotations

from typing import Any

import pytest

import repairs_dashboard as db

OFF = {"inferred": {"on": False}, "escapes": {**db.rich(0)["escapes"], "inferred": None}}


def plain(place: int = 0) -> dict[str, Any]:
    """A line with none of the things a section waits for."""
    return db.line(place)


def expected(*, inferred: bool = False, periods: bool = False, by_node: bool = False, by_model: bool = False, cost: bool = False) -> list[tuple[str, str]]:
    shown = {"inferred": inferred, "periods": periods, "by-node": by_node, "by-model": by_model, "cost": cost}
    return [(name, heading) for name, heading in db.SECTIONS if shown.get(name, True)]


def test_c8_129_the_sections_table_is_the_fourteen_in_order() -> None:
    assert [name for name, _ in db.SECTIONS] == ["any-repair", "labeled", "revert", "confirmed", "inferred", "escapes", "curve", "periods", "by-class", "by-node", "by-model", "cost", "lines", "links", "limits"]


def test_c8_129_a_page_with_everything_has_the_fourteen_sections_in_order() -> None:
    page = db.page([db.rich(0), db.rich(1)], by_model=db.by_model(), cost=db.cost())
    assert page.sections() == list(db.SECTIONS)
    for node in page.main.kids:
        assert node.attrs == [("id", node.get("id"))], "a section carries its id and nothing else"
        assert node.kids[0].attrs == [] and node.kids[0].tag == "h2"
        assert len(node.all("h2")) == 1
    ids = [node.get("id") for node in page.nodes if node.get("id") is not None]
    assert len(ids) == len(set(ids)), "no id is written twice"


def test_c8_129_a_page_with_nothing_more_has_the_nine_that_are_always_there() -> None:
    page = db.page([plain(0), plain(1)])
    assert page.sections() == expected()
    assert tuple(page.ids()) == db.ALWAYS


@pytest.mark.parametrize(
    "lines, shown",
    (
        ([db.rich(0), db.rich(1)], True),
        ([db.rich(0, **OFF), db.rich(1, **OFF), db.rich(2)], True),
        ([db.rich(0), db.rich(1, **OFF), db.rich(2, **OFF)], True),
        ([db.rich(0, **OFF), db.rich(1), db.rich(2, **OFF)], True),
        ([db.rich(0, inferred=db.inferred_on(None)), db.rich(1, **OFF)], True),
        ([db.rich(0, **OFF), db.rich(1, **OFF)], False),
        ([db.rich(0, **OFF)], False),
        ([plain(0)], False),
    ),
    ids=("every line on", "the latest on", "the earliest on, the latest off", "a middle line on", "an earlier line on with no matured landing", "every line off", "one line, off", "one plain line"),
)
def test_c8_129_inferred_is_shown_when_any_line_of_the_series_has_inference_on(lines: list[dict[str, Any]], shown: bool) -> None:
    page = db.page(lines)
    assert page.has("inferred") is shown
    rich = lines[-1]["by_node"] is not None
    assert page.sections() == expected(inferred=shown, periods=rich, by_node=rich)


def test_c8_129_a_line_of_another_series_with_inference_on_does_not_show_the_section() -> None:
    lines = [db.rich(0, **OFF), db.rich(1, repo="other/thing"), db.rich(2, **OFF)]
    assert not db.page(lines, repo="acme/shop", branch="main").has("inferred")
    assert db.page(lines, repo="other/thing", branch="main").has("inferred")


def one_period(made: dict[str, Any]) -> dict[str, Any]:
    return db.changed(made, periods=[db.period("baseline", None, None, 5, 40)], comparisons=[])


@pytest.mark.parametrize(
    "lines, shown",
    (
        ([one_period(db.rich(0)), db.rich(1)], True),
        ([db.rich(0), one_period(db.rich(1))], False),
        ([db.rich(0), db.not_read(db.rich(1))], False),
        ([db.not_read(db.rich(0)), db.rich(1)], True),
        ([one_period(db.rich(0))], False),
    ),
    ids=("the latest declares a change", "only an earlier line declares one", "the latest did not read GitHub", "only an earlier line did not read GitHub", "no change declared"),
)
def test_c8_129_periods_is_shown_when_the_latest_line_declares_a_change(lines: list[dict[str, Any]], shown: bool) -> None:
    page = db.page(lines)
    assert page.has("periods") is shown
    assert page.sections() == expected(inferred=True, periods=shown, by_node=True)


@pytest.mark.parametrize(
    "lines, shown",
    (
        ([db.rich(0, by_node=None), db.rich(1)], True),
        ([db.rich(0), db.rich(1, by_node=None)], False),
        ([db.rich(0), db.not_read(db.rich(1))], True),
        ([db.rich(0), db.not_read(db.rich(1, by_node=None))], False),
    ),
    ids=("the latest has nodes", "only an earlier line has nodes", "the latest did not read GitHub and has nodes", "the latest did not read GitHub and has none"),
)
def test_c8_129_by_node_is_shown_when_the_latest_line_has_nodes(lines: list[dict[str, Any]], shown: bool) -> None:
    page = db.page(lines)
    assert page.has("by-node") is shown


@pytest.mark.parametrize("by_model", (False, True))
@pytest.mark.parametrize("cost", (False, True))
def test_c8_129_the_two_private_sections_are_shown_with_their_documents(by_model: bool, cost: bool) -> None:
    page = db.page([plain(0)], by_model=db.by_model() if by_model else None, cost=db.cost() if cost else None)
    assert page.sections() == expected(by_model=by_model, cost=cost)
    # The latest line's values do not decide them: an empty by-model document still has its section.
    if by_model:
        assert db.page([plain(0)], by_model=db.empty_by_model()).has("by-model")
    if cost:
        assert db.page([plain(0)], cost=db.cost(releases=[])).has("cost")


@pytest.mark.parametrize("window", (30, 45, 7, 365))
@pytest.mark.parametrize("case", ("plain", "rich", "not read", "private"))
def test_c8_129_limits_holds_its_five_sentences_in_order_on_every_page(window: int, case: str) -> None:
    lines = {
        "plain": [db.line(0, window_days=99), db.line(1, window_days=window)],
        "rich": [db.rich(0, window_days=99), db.rich(1, window_days=window)],
        "not read": [db.rich(0, window_days=99), db.not_read(db.rich(1, window_days=window))],
        "private": [db.line(0, window_days=window)],
    }[case]
    page = db.page(lines, **({"by_model": db.by_model(), "cost": db.cost()} if case == "private" else {}))
    section = page.section("limits")
    assert section.tags() == ["h2", "ul"]
    items = section.one("ul").kids
    assert [item.tag for item in items] == ["li"] * 5
    assert [item.text for item in items] == [db.sentence(11), db.sentence(12, window), db.sentence(13), db.D[1], db.D[2]]
    assert items[1].text == f"A change younger than {window} days is not in any rate."
    assert page.ids()[-1] == "limits"


def test_c8_129_the_dashboard_s_own_sentences_are_as_written() -> None:
    assert db.D[1] == "Labeled, revert, confirmed and inferred repairs are counted apart; no number on this page adds two of them. The first section counts a change once, whether a Repairs line, a revert or a confirmed pair shows its repair."
    assert db.D[2].startswith("Each point is one results line, counted as of its own head.")
    assert db.sentence(11).startswith("Changes are not independent trials")
    assert db.sentence(13) == "A labeled rate depends on people writing the Repairs line."
