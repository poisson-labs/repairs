"""Size: a long generated series stays one page under 8 MiB with every line and every link on
it, and no generated series loses a line, a point or a link (C8.141)."""

from __future__ import annotations

from typing import Any

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

import repairs_dashboard as db

COUNT = 5000


def generated(count: int) -> list[dict[str, Any]]:
    """`count` lines an hour apart, each with three periods, every tenth with two new links, rates that move."""
    first, second = db.stamp(db.BASE - 20 * db.DAY), db.stamp(db.BASE - 10 * db.DAY)
    lines = []
    for place in range(count):
        periods = [
            db.period("baseline", None, first, 3 + place % 5, 40 + place % 7),
            db.period("review at merge", first, second, 2 + place % 3, 30 + place % 11),
            db.period("pair on fixes", second, None, 1 + place % 2, 20 + place % 13),
        ]
        comparisons = [db.comparison("baseline", "review at merge", first), db.comparison("review at merge", "pair on fixes", second, hindsight=True)]
        made = db.rich(
            place, as_of=db.stamp(db.BASE + place * db.HOUR), periods=periods, comparisons=comparisons,
            new_links=[db.link(100000 + place, place, from_pr=place + 1, to_pr=place + 2), db.link(200000 + place, place, basis="revert")] if place % 10 == 0 else [],
        )
        made["landings"] = {"all": 4000 + place, "matured": 3000 + place, "with_pr": 3500 + place}
        made["labeled"]["rate"] = db.rate(300 + place % 97, 3000 + place)
        made["revert"]["rate"] = db.rate(100 + place % 89, 3000 + place)
        made["confirmed"]["rate"] = db.rate(50 + place % 83, 3000 + place)
        made["inferred"] = db.inferred_on((100 + place % 89, 3000 + place), (400 + place % 101, 3000 + place))
        lines.append(made)
    return lines


def test_c8_141_a_series_of_5000_lines_is_one_page_under_8_mib_with_every_line_and_link() -> None:
    lines = generated(COUNT)
    assert all(len(made["periods"]) == 3 for made in lines) and sum(len(made["new_links"]) for made in lines) == 1000
    data = db.text(lines)
    results = db.load(data)
    assert len(results.lines) == COUNT
    raw = db.dash().render(results, by_model=None, cost=None)
    assert len(raw.encode("ascii")) < 8 * db.MIB, len(raw)
    page = db.Page(raw)
    assert page.fact("Results lines") == f"{COUNT}, as of {lines[0]['as_of']} to {lines[-1]['as_of']}"
    table = page.table("lines")
    assert len(table.rows) == COUNT
    assert table.column("Head") == [made["head"] for made in lines]
    assert page.section("lines").one("summary").text == f"The numbers behind the charts: {COUNT} results lines"
    links = page.table("links")
    assert len(links.rows) == 1000
    assert links.column("Repairing") == [found for place in range(0, COUNT, 10) for found in (f"{db.ident(100000 + place)} (#{place + 1})", db.ident(200000 + place))]
    assert page.section("links").one("summary").text == "Links, as each results line first listed them: 1000"
    xs = [db.fx(x) for x in db.xs(lines)]
    for name in db.FAMILIES:
        svg = page.chart(name)
        expected = db.family_chart(lines, name)
        rate = db.path(svg, "rate")
        assert rate.count("M") + rate.count("L") == COUNT, name
        assert rate == expected["rate"], name
        assert rate.split(" ")[1::3] == xs, name
        assert db.path(svg, "interval").count("V") == COUNT and db.path(svg, "dot").count("h 0") == COUNT, name
    inferred = page.chart("inferred")
    for cls in ("rate low", "rate high"):
        found = db.path(inferred, cls)
        assert found.count("M") + found.count("L") == COUNT and found == db.inferred_chart(lines)[cls], cls
    assert db.path(inferred, "dot").count("h 0") == 2 * COUNT
    assert len(page.charts()) == 5


def test_c8_141_the_private_page_of_the_same_series_is_under_8_mib_too() -> None:
    lines = generated(COUNT)
    raw = db.html_of(lines, by_model=db.by_model(), cost=db.cost())
    assert len(raw.encode("ascii")) < 8 * db.MIB
    assert raw.count("<tr>") >= COUNT + 1000


def test_c8_141_the_page_grows_by_a_fixed_amount_per_line() -> None:
    sizes = {count: len(db.html_of(generated(count))) for count in (100, 200, 400)}
    first, second = sizes[200] - sizes[100], (sizes[400] - sizes[200]) / 2
    assert abs(first - second) <= 0.02 * first, sizes


@st.composite
def series(draw: st.DrawFn) -> list[dict[str, Any]]:
    count = draw(st.integers(min_value=1, max_value=40))
    lines = []
    for place in range(count):
        made = db.line(place, as_of=db.stamp(db.BASE + draw(st.integers(min_value=0, max_value=60 * 24)) * db.HOUR / 4))
        made["window_days"] = draw(st.sampled_from((30, 30, 30, 45)))
        for name in db.FAMILIES:
            n = draw(st.integers(min_value=0, max_value=60))
            made[name]["rate"] = db.rate(draw(st.integers(min_value=0, max_value=n)), n) if n else None
        kind = draw(st.sampled_from(("off", "on", "none")))
        if kind == "off":
            made["inferred"] = {"on": False}
            made["escapes"]["inferred"] = None
        else:
            n = draw(st.integers(min_value=1, max_value=60))
            low = draw(st.integers(min_value=0, max_value=n))
            made["inferred"] = db.inferred_on(None if kind == "none" else (low, n), None if kind == "none" else (draw(st.integers(min_value=low, max_value=n)), n))
            made["escapes"]["inferred"] = db.escapes(0)
        made["new_links"] = [db.link(1000 * place + i, i) for i in range(draw(st.integers(min_value=0, max_value=3)))]
        lines.append(made)
    return lines


@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
@given(lines=series())
def test_c8_141_no_generated_series_loses_a_line_a_point_or_a_link(lines: list[dict[str, Any]]) -> None:
    page = db.page(lines)
    count = len(lines)
    ordered = db.ordered(lines)
    table = page.table("lines")
    assert table.column("Head") == [made["head"] for made in ordered]
    assert table.column("As of") == [made["as_of"] for made in ordered]
    assert page.fact("Results lines").startswith(f"{count}, as of ")
    assert len(page.table("links").rows if page.section("links").all("table") else []) == sum(len(made["new_links"]) for made in lines)
    for name in db.FAMILIES:
        with_rate = [made for made in ordered if made[name]["rate"] is not None]
        if not with_rate:
            assert page.charts(name) == []
            continue
        svg = page.chart(name)
        expected = db.family_chart(lines, name)
        assert db.paths(svg) == [("interval", expected["interval"]), ("rate", expected["rate"]), ("dot", expected["dot"])]
        assert db.path(svg, "dot").count("h 0") == len(with_rate)
        windows = [made["window_days"] for made in ordered]
        assert len(svg.all("line", "window")) == sum(1 for a, b in zip(windows, windows[1:]) if a != b)
    on = [made for made in ordered if made["inferred"]["on"]]
    assert page.has("inferred") is bool(on)
    valued = [made for made in on if made["inferred"]["low"] is not None]
    assert len(page.charts("inferred") if on else []) == (1 if valued else 0)
    if valued:
        expected = db.inferred_chart(lines)
        assert db.paths(page.chart("inferred")) == [(cls, expected[cls]) for cls in ("interval", "rate low", "rate high", "dot")]
    if on:
        cells = table.column("Inferred")
        assert [cell == "off" for cell in cells] == [not made["inferred"]["on"] for made in ordered]
        assert [cell == "no matured landing" for cell in cells] == [made["inferred"]["on"] and made["inferred"]["low"] is None for made in ordered]
