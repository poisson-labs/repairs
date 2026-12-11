"""The two long tables: every results line, in chart order, and every link each line first
listed; nothing thinned past any count (C8.140)."""

from __future__ import annotations

from typing import Any

import repairs_dashboard as db

LINES_HEAD = ["As of", "Head", "Window", "Labeled", "Reverts", "Confirmed"]
LINKS_HEAD = ["Line as of", "Basis", "Repairing", "Repaired", "Class", "Days", "Escape"]


def details(page: db.Page, section: str) -> db.Node:
    node = page.section(section)
    assert node.tags() == ["h2", "details"], node.tags()
    found = node.one("details")
    assert found.attrs == [], "closed until opened"
    assert found.kids[0].tag == "summary"
    return found


def test_c8_140_every_results_line_has_one_row_per_line_each_cell_its_family_s_own() -> None:
    first = db.line(0, window_days=30)
    second = db.line(1, window_days=45)
    second["labeled"]["rate"] = db.rate(7, 50)
    second["revert"]["rate"] = None
    third = db.not_read(db.line(2))
    third["confirmed"]["rate"] = db.rate(0, 40)
    lines = [first, second, third]
    page = db.page(lines)
    found = details(page, "lines")
    assert found.tags() == ["summary", "table"]
    assert found.kids[0].text == "The numbers behind the charts: 3 results lines"
    table = page.table("lines")
    assert table.head == LINES_HEAD
    assert table.rows == [
        [first["as_of"], first["head"], "30 days", "12.5% (5 of 40), 95% interval 5.5% to 26.1%", db.rate_line(first["revert"]["rate"]), db.rate_line(first["confirmed"]["rate"])],
        [second["as_of"], second["head"], "45 days", db.rate_line(second["labeled"]["rate"]), "no matured landing", db.rate_line(second["confirmed"]["rate"])],
        [third["as_of"], third["head"], "30 days", "not read", db.rate_line(third["revert"]["rate"]), "0.0% (0 of 40), 95% interval 0.0% to 8.8%"],
    ]


def test_c8_140_the_rows_are_in_chart_order() -> None:
    whens = ["2026-12-05T00:00:00Z", "2026-12-01T00:00:00Z", "2026-12-03T00:00:00.500000Z", "2026-12-03T00:00:00Z", "2026-12-05T00:00:00.000000Z"]
    lines = [db.line(i, as_of=when) for i, when in enumerate(whens)]
    page = db.page(lines)
    assert page.table("lines").column("As of") == [whens[1], whens[3], whens[2], whens[0], whens[4]]
    assert page.table("lines").column("Head") == [lines[i]["head"] for i in (1, 3, 2, 0, 4)]
    assert details(page, "lines").kids[0].text == "The numbers behind the charts: 5 results lines"


def test_c8_140_the_summary_counts_the_series_lines_only() -> None:
    lines = [db.rich(0), db.rich(1, branch="other"), db.rich(2), db.rich(3, repo="other/thing")]
    page = db.page(lines, repo="acme/shop", branch="main")
    assert details(page, "lines").kids[0].text == "The numbers behind the charts: 2 results lines"
    assert len(page.table("lines").rows) == 2
    assert details(page, "links").kids[0].text == "Links, as each results line first listed them: 4"
    assert page.table("links").column("Line as of") == [lines[0]["as_of"]] * 2 + [lines[2]["as_of"]] * 2


def test_c8_140_links_has_every_new_link_of_every_line_in_file_order() -> None:
    first = db.line(0, as_of="2026-12-05T00:00:00Z", new_links=[db.link(11, 1, days=3), db.link(12, 2, basis="revert", cls="docs", days=0.5, escape="v0.2.0", from_pr=70, to_pr=None)])
    second = db.line(1, as_of="2026-12-01T00:00:00Z", new_links=[db.link(13, 3, basis="inferred", cls="tests_ci", days=12.25, from_pr=None, to_pr=31)])
    third = db.line(2, as_of="2026-12-09T00:00:00Z", new_links=[])
    fourth = db.line(3, as_of="2026-12-10T00:00:00Z", new_links=[db.link(14, 4, basis="confirmed", from_pr=5, to_pr=6), db.link(10, 9), db.link(15, 5)])
    page = db.page([first, second, third, fourth])
    found = details(page, "links")
    assert found.tags() == ["summary", "table"]
    assert found.kids[0].text == "Links, as each results line first listed them: 6"
    table = page.table("links")
    assert table.head == LINKS_HEAD
    assert table.rows == [
        # File order, though the second line is the earliest in time; each line's links in its own order.
        ["2026-12-05T00:00:00Z", "labeled", db.ident(11), db.ident(1), "product", "3.0", "no"],
        ["2026-12-05T00:00:00Z", "revert", f"{db.ident(12)} (#70)", db.ident(2), "docs", "0.5", "v0.2.0"],
        ["2026-12-01T00:00:00Z", "inferred", db.ident(13), f"{db.ident(3)} (#31)", "tests_ci", "12.2", "no"],
        ["2026-12-10T00:00:00Z", "confirmed", f"{db.ident(14)} (#5)", f"{db.ident(4)} (#6)", "product", "3.0", "no"],
        ["2026-12-10T00:00:00Z", "labeled", db.ident(10), db.ident(9), "product", "3.0", "no"],
        ["2026-12-10T00:00:00Z", "labeled", db.ident(15), db.ident(5), "product", "3.0", "no"],
    ]


def test_c8_140_a_link_listed_by_the_second_of_three_lines_is_there_once_under_that_line() -> None:
    link = db.link(77, 7, basis="revert", from_pr=41, to_pr=9)
    lines = [db.line(0, new_links=[]), db.line(1, new_links=[link]), db.line(2, new_links=[])]
    page = db.page(lines)
    table = page.table("links")
    assert table.rows == [[lines[1]["as_of"], "revert", f"{db.ident(77)} (#41)", f"{db.ident(7)} (#9)", "product", "3.0", "no"]]
    assert page.raw.count(db.ident(77)) == 1
    assert details(page, "links").kids[0].text == "Links, as each results line first listed them: 1"


def test_c8_140_with_no_link_the_section_says_so() -> None:
    page = db.page([db.line(0, new_links=[]), db.line(1, new_links=[])])
    section = page.section("links")
    assert section.all("table") == []
    assert [node.text for node in section.all("p")] == ["No link has been listed yet."]


def many(count: int) -> list[dict[str, Any]]:
    base = db.line(0)
    lines = []
    for place in range(count):
        made = dict(base)
        made["head"] = db.ident(place)
        made["as_of"] = db.stamp(db.BASE + place * db.HOUR)
        made["new_links"] = [db.link(100000 + place, place)] if place % 3 == 0 else []
        lines.append(made)
    return lines


def test_c8_140_a_series_of_1201_lines_gives_1201_rows_and_1201_points_in_each_family() -> None:
    lines = many(1201)
    page = db.page(lines)
    assert details(page, "lines").kids[0].text == "The numbers behind the charts: 1201 results lines"
    table = page.table("lines")
    assert len(table.rows) == 1201
    assert table.column("Head") == [made["head"] for made in lines]
    assert table.column("As of") == [made["as_of"] for made in lines]
    xs = [db.fx(x) for x in db.xs(lines)]
    for name in db.FAMILIES:
        svg = page.chart(name)
        rate = db.path(svg, "rate").split(" ")
        assert len(rate) == 3 * 1201 and rate[0::3] == ["M"] + ["L"] * 1200, name
        assert rate[1::3] == xs, name
        assert db.path(svg, "dot").count("h 0") == 1201 and db.path(svg, "interval").count("V") == 1201, name
    assert len(page.table("links").rows) == 401
    assert details(page, "links").kids[0].text == "Links, as each results line first listed them: 401"
    assert page.table("links").column("Repairing") == [db.ident(100000 + place) for place in range(0, 1201, 3)]
    assert page.fact("Results lines") == f"1201, as of {lines[0]['as_of']} to {lines[-1]['as_of']}"
