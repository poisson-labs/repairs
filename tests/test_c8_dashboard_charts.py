"""The charts over time: one per family with a rate, points in time order at their x and y to the
written digit, a break at a null rate, the scale's top, and the period and window marks
(C8.139)."""

from __future__ import annotations

import os
import time
from typing import Any

import pytest

import repairs_dashboard as db


def at(place: int, when: str, **more: Any) -> dict[str, Any]:
    return db.line(place, as_of=when, **more)


def with_rates(made: dict[str, Any], labeled: tuple[int, int] | None, revert: tuple[int, int] | None = (2, 40), confirmed: tuple[int, int] | None = (1, 40)) -> dict[str, Any]:
    for name, counts in (("labeled", labeled), ("revert", revert), ("confirmed", confirmed)):
        made[name]["rate"] = None if counts is None else db.rate(*counts)
    return made


def check_family(page: db.Page, lines: list[dict[str, Any]], name: str) -> db.Node:
    """The family's chart is what the rule gives for these lines."""
    svg = page.chart(name)
    db.check_svg(svg, name)
    expected = db.family_chart(lines, name)
    assert db.paths(svg) == [("interval", expected["interval"]), ("rate", expected["rate"]), ("dot", expected["dot"])], name
    assert svg.kids[0].text == db.chart_title(name, lines)
    assert sorted(db.labels(svg, "axis")) == db.time_axis(lines, expected["top"])
    return svg


def test_c8_139_each_family_with_a_rate_on_some_line_has_one_chart_and_one_with_none_has_no_chart() -> None:
    lines = [with_rates(db.line(0), (5, 40), None, (1, 40)), with_rates(db.line(1), None, None, (2, 40)), with_rates(db.line(2), None, None, None)]
    page = db.page(lines)
    assert [len(page.charts(name)) for name in db.FAMILIES] == [1, 0, 1]
    assert page.section("revert").all("svg") == [] and "revert-chart" not in page.raw
    for name in ("labeled", "confirmed"):
        svg = check_family(page, lines, name)
        assert svg.get("role") == "img" and svg.get("aria-labelledby") == f"{name}-chart"
    assert page.chart("labeled").kids[0].text == "Labeled repairs, each results line from 2026-11-01 to 2026-11-03, UTC"
    assert page.chart("confirmed").kids[0].text == "Confirmed links, each results line from 2026-11-01 to 2026-11-03, UTC"
    # The section's place for the chart: after its paragraphs, the last of them the count of no unresolved line.
    assert page.section("labeled").tags() == ["h2", "p", "p", "p", "p", "svg"]
    assert page.section("revert").tags() == ["h2", "p", "p", "p"]


def test_c8_139_the_coordinates_are_the_rule_s_to_the_written_digit() -> None:
    lines = [with_rates(db.line(0), (5, 40)), with_rates(db.line(1), (5, 40)), with_rates(db.line(2), (5, 40))]
    svg = db.page(lines).chart("labeled")
    rate = db.rate(5, 40)
    assert rate is not None and (rate["share"], round(rate["lo"], 4), round(rate["hi"], 4)) == (0.125, 0.0546, 0.2611)
    # top is 0.5: the upper bound is over 0.25. y = 200 - 180 * v / 0.5.
    assert db.paths(svg) == [
        ("interval", "M 60.0 180.3 V 106.0 M 380.0 180.3 V 106.0 M 700.0 180.3 V 106.0"),
        ("rate", "M 60.0 155.0 L 380.0 155.0 L 700.0 155.0"),
        ("dot", "M 60.0 155.0 h 0 M 380.0 155.0 h 0 M 700.0 155.0 h 0"),
    ]
    assert sorted(db.labels(svg, "axis")) == sorted(["2026-11-01", "2026-11-03", "as_of, UTC", "0.0%", "25.0%", "50.0%"])


def test_c8_139_x_is_the_line_s_share_of_the_time_from_the_earliest_to_the_latest() -> None:
    whens = ["2026-12-01T00:00:00Z", "2026-12-01T06:00:00Z", "2026-12-02T12:00:00Z", "2026-12-08T00:00:00Z", "2026-12-11T00:00:00Z"]
    lines = [at(i, when) for i, when in enumerate(whens)]
    page = db.page(lines)
    assert [db.fx(x) for x in db.xs(lines)] == ["60.0", "76.0", "156.0", "508.0", "700.0"]
    for name in db.FAMILIES:
        check_family(page, lines, name)
    assert db.path(page.chart("labeled"), "rate").split(" ")[1::3] == ["60.0", "76.0", "156.0", "508.0", "700.0"]


def test_c8_139_one_line_is_at_x_380_with_one_date_on_the_axis() -> None:
    lines = [db.line(0)]
    page = db.page(lines)
    svg = check_family(page, lines, "labeled")
    assert db.path(svg, "rate") == "M 380.0 155.0" and db.path(svg, "dot") == "M 380.0 155.0 h 0" and db.path(svg, "interval") == "M 380.0 180.3 V 106.0"
    assert db.labels(svg, "axis").count("2026-11-01") == 1
    # Several lines of one instant are all at 380.
    same = [at(0, "2026-12-01T12:00:00Z"), at(1, "2026-12-01T12:00:00Z"), at(2, "2026-12-01T12:00:00.000000Z")]
    svg = check_family(db.page(same), same, "revert")
    assert db.path(svg, "rate").split(" ")[1::3] == ["380.0"] * 3 and db.labels(svg, "axis").count("2026-12-01") == 1


def test_c8_139_a_file_whose_second_line_is_earlier_is_drawn_left_to_right() -> None:
    lines = [with_rates(at(0, "2026-12-05T00:00:00Z"), (2, 40)), with_rates(at(1, "2026-12-01T00:00:00Z"), (8, 40)), with_rates(at(2, "2026-12-09T00:00:00Z"), (4, 40))]
    page = db.page(lines)
    svg = check_family(page, lines, "labeled")
    top = db.family_chart(lines, "labeled")["top"]
    ys = [db.fx(db.y_at(k / 40, top)) for k in (8, 2, 4)]
    assert db.path(svg, "rate") == f"M 60.0 {ys[0]} L 380.0 {ys[1]} L 700.0 {ys[2]}"
    assert svg.kids[0].text == "Labeled repairs, each results line from 2026-12-01 to 2026-12-09, UTC"
    assert page.table("lines").column("As of") == ["2026-12-01T00:00:00Z", "2026-12-05T00:00:00Z", "2026-12-09T00:00:00Z"]


@pytest.mark.parametrize("half_first", (True, False), ids=("the half second first in the file", "the whole second first in the file"))
def test_c8_139_a_line_half_a_second_later_is_drawn_to_the_right_whatever_the_file_order(half_first: bool) -> None:
    half = with_rates(at(0, "2026-12-01T12:00:00.500000Z"), (8, 40))
    whole = with_rates(at(1, "2026-12-01T12:00:00Z"), (2, 40))
    assert half["as_of"] < whole["as_of"], "as text, the later time sorts first"
    lines = [half, whole] if half_first else [whole, half]
    page = db.page(lines)
    svg = check_family(page, lines, "labeled")
    top = db.family_chart(lines, "labeled")["top"]
    assert db.path(svg, "rate") == f"M 60.0 {db.fx(db.y_at(2 / 40, top))} L 700.0 {db.fx(db.y_at(8 / 40, top))}"
    assert page.table("lines").column("As of") == [whole["as_of"], half["as_of"]]


def test_c8_139_lines_of_one_instant_are_drawn_in_file_order() -> None:
    lines = [with_rates(at(0, "2026-12-02T00:00:00Z"), (8, 40)), with_rates(at(1, "2026-12-01T00:00:00Z"), (1, 40)), with_rates(at(2, "2026-12-02T00:00:00.000000Z"), (2, 40))]
    page = db.page(lines)
    top = db.family_chart(lines, "labeled")["top"]
    assert db.path(page.chart("labeled"), "rate") == f"M 60.0 {db.fx(db.y_at(1 / 40, top))} L 700.0 {db.fx(db.y_at(8 / 40, top))} L 700.0 {db.fx(db.y_at(2 / 40, top))}"
    assert page.table("lines").column("Head") == [lines[1]["head"], lines[0]["head"], lines[2]["head"]]


def test_c8_139_a_null_rate_starts_a_new_m_and_has_no_interval_and_no_dot() -> None:
    lines = [with_rates(db.line(i), counts) for i, counts in enumerate(((5, 40), (6, 40), None, (7, 40), None, None, (8, 40)))]
    page = db.page(lines)
    svg = check_family(page, lines, "labeled")
    rate, interval, dot = db.path(svg, "rate"), db.path(svg, "interval"), db.path(svg, "dot")
    assert rate.split(" ")[0::3] == ["M", "L", "M", "M"]
    assert interval.count("M") == interval.count("V") == 4 and dot.count("M") == dot.count("h 0") == 4
    xs = [db.fx(x) for x in db.xs(lines)]
    with_rate = [xs[i] for i in (0, 1, 3, 6)]
    assert rate.split(" ")[1::3] == with_rate and interval.split(" ")[1::5] == with_rate and dot.split(" ")[1::5] == with_rate
    # The other families' charts keep every line: the line with no labeled rate still has its x there.
    assert db.path(page.chart("revert"), "rate").split(" ")[1::3] == xs
    # A null rate first, and a null rate last.
    edge = [with_rates(db.line(i), counts) for i, counts in enumerate((None, (5, 40), (6, 40), None))]
    svg = check_family(db.page(edge), edge, "labeled")
    assert db.path(svg, "rate").split(" ")[0::3] == ["M", "L"]


@pytest.mark.parametrize(
    "rates, top",
    (
        ([(0.1, 0.05, 0.25)], 0.25),
        ([(0.0, 0.0, 0.0)], 0.25),
        ([(0.1, 0.05, 0.2), (0.25, 0.2, 0.25)], 0.25),
        ([(0.1, 0.05, 0.3)], 0.5),
        ([(0.3, 0.1, 0.4)], 0.5),
        ([(0.1, 0.05, 0.2), (0.2, 0.1, 0.5)], 0.5),
        ([(0.1, 0.05, 0.2), (0.3, 0.1, 0.6)], 1.0),
        ([(0.6, 0.55, 0.65)], 1.0),
        ([(0.1, 0.05, 0.2501)], 0.5),
        ([(0.1, 0.05, 0.5001)], 1.0),
        ([(1.0, 0.9, 1.0)], 1.0),
    ),
)
def test_c8_139_the_top_is_the_smallest_of_a_quarter_a_half_and_one_that_holds_every_value_drawn(rates: list[tuple[float, float, float]], top: float) -> None:
    lines = []
    for i, (share, lo, hi) in enumerate(rates):
        made = db.line(i)
        made["revert"]["rate"] = {"k": 5, "n": 40, "share": share, "lo": lo, "hi": hi, "level": 0.95, "method": "wilson"}
        # The other families hold high values: each chart's top is its own.
        made["labeled"]["rate"] = db.rate(39, 40)
        made["confirmed"]["rate"] = db.rate(0, 40)
        lines.append(made)
    page = db.page(lines)
    svg = check_family(page, lines, "revert")
    assert db.family_chart(lines, "revert")["top"] == top
    for label in db.scale_labels(top):
        assert label in db.labels(svg, "axis")
    assert [label for label in db.labels(svg, "axis") if label.endswith("%")].__len__() == 3
    first = rates[0]
    assert db.path(svg, "interval").split(" M ")[0] == f"M {db.fx(db.xs(lines)[0])} {db.fx(200 - 180 * first[1] / top)} V {db.fx(200 - 180 * first[2] / top)}"
    assert db.family_chart(lines, "labeled")["top"] == 1.0 and db.family_chart(lines, "confirmed")["top"] == 0.25
    check_family(page, lines, "labeled")
    check_family(page, lines, "confirmed")


def stamp(day: float) -> str:
    return db.stamp(db.BASE + day * db.DAY)


def periods_from(starts: list[tuple[str, str]]) -> dict[str, Any]:
    names = ["baseline", *(name for name, _ in starts)]
    bounds = [None, *(when for _, when in starts), None]
    return {
        "periods": [db.period(name, bounds[i], bounds[i + 1], 3, 20 + i) for i, name in enumerate(names)],
        "comparisons": [db.comparison(names[i], names[i + 1], bounds[i + 1]) for i in range(len(starts))],
    }


def test_c8_139_a_period_that_starts_within_the_lines_range_has_its_line_and_its_name_and_one_outside_has_neither() -> None:
    starts = [("before the first line", stamp(-5)), ("at the first line", stamp(0)), ("inside", stamp(2.5)), ("at the last line", stamp(4)), ("after the last line", stamp(4.001))]
    latest = db.rich(2, as_of=stamp(4), **periods_from(starts))
    earlier = db.rich(1, as_of=stamp(1), **periods_from([("an earlier line's own change", stamp(0.5))]))
    lines = [db.rich(0, as_of=stamp(0)), earlier, latest]
    page = db.page(lines)
    for name in ("labeled", "revert", "confirmed", "inferred"):
        svg = page.chart(name)
        assert db.labels(svg, "period") == ["at the first line", "inside", "at the last line"], name
        assert db.marks(svg, "period") == ["60.0", "460.0", "700.0"], name
        assert len(svg.all("line", "period")) == len(svg.all("text", "period")) == 3
    assert "an earlier line's own change" not in page.seen(), "the periods marked are the latest line's"
    assert db.labels(page.chart("curve"), "period") == []
    assert page.table("periods").column("Period") == ["baseline", *(name for name, _ in starts)]


def test_c8_139_with_one_line_a_period_is_marked_only_when_it_starts_at_that_instant() -> None:
    made = db.rich(0, as_of=stamp(0), **periods_from([("earlier", stamp(-1)), ("at the line", "2026-11-01T12:00:00.000000Z")]))
    svg = db.page([made]).chart("labeled")
    assert db.labels(svg, "period") == ["at the line"] and db.marks(svg, "period") == ["380.0"]


def test_c8_139_the_baseline_and_a_latest_line_with_no_period_mark_nothing() -> None:
    page = db.page([db.line(0), db.line(1)])
    for name in db.FAMILIES:
        assert page.chart(name).all("line") == [] and db.labels(page.chart(name), "period") == []
    not_read = db.page([db.rich(0), db.not_read(db.rich(1))])
    assert not_read.chart("revert").all("line", "period") == []


def test_c8_139_two_lines_with_different_windows_give_the_marker_and_the_sentence() -> None:
    lines = [db.rich(0, window_days=30), db.rich(1, window_days=30), db.rich(2, window_days=45), db.rich(3, window_days=45), db.rich(4, window_days=14)]
    page = db.page(lines)
    xs = [db.fx(x) for x in db.xs(lines)]
    for name in ("labeled", "revert", "confirmed", "inferred"):
        svg = page.chart(name)
        assert db.marks(svg, "window") == [xs[2], xs[4]], name
        assert db.labels(svg, "window") == ["window 45 days", "window 14 days"], name
        section = page.section(name)
        after = section.kids[section.kids.index(svg) + 1]
        assert after.tag == "p" and after.text == db.D[3], name
        assert section.text.count(db.D[3]) == 1, "once, however many markers"
    assert page.raw.count(db.D[3]) == 4
    assert page.chart("curve").all("line") == []
    same = db.page([db.rich(0), db.rich(1), db.rich(2)])
    assert db.D[3] not in same.raw and all(same.chart(name).all("line", "window") == [] for name in db.FAMILIES)


def test_c8_139_a_line_of_null_rate_between_two_windows_does_not_hide_the_change() -> None:
    def made(place: int, window: int, labeled: tuple[int, int] | None) -> dict[str, Any]:
        return with_rates(db.line(place, window_days=window), labeled)

    # 30 with a rate, 45 with none, 45 with a rate: the change is at the line with no rate.
    lines = [made(0, 30, (5, 40)), made(1, 45, None), made(2, 45, (6, 40))]
    page = db.page(lines)
    svg = page.chart("labeled")
    assert db.marks(svg, "window") == ["380.0"] and db.labels(svg, "window") == ["window 45 days"]
    assert db.D[3] in page.section("labeled").text
    assert db.path(svg, "rate").split(" ")[0::3] == ["M", "M"]
    # 30 with a rate, 30 with none, 45 with a rate: the change is at the third.
    lines = [made(0, 30, (5, 40)), made(1, 30, None), made(2, 45, (6, 40))]
    svg = db.page(lines).chart("labeled")
    assert db.marks(svg, "window") == ["700.0"] and db.labels(svg, "window") == ["window 45 days"]
    # 30, then 45 with no rate, then 30 again: two changes, both marked.
    lines = [made(0, 30, (5, 40)), made(1, 45, None), made(2, 30, (6, 40))]
    page = db.page(lines)
    assert db.marks(page.chart("labeled"), "window") == ["380.0", "700.0"]
    assert db.labels(page.chart("labeled"), "window") == ["window 45 days", "window 30 days"]
    assert db.marks(page.chart("revert"), "window") == ["380.0", "700.0"]


def test_c8_139_the_window_marker_follows_time_order_not_file_order() -> None:
    lines = [db.line(0, as_of=stamp(2), window_days=45), db.line(1, as_of=stamp(0), window_days=30), db.line(2, as_of=stamp(4), window_days=45)]
    svg = db.page(lines).chart("labeled")
    assert db.marks(svg, "window") == ["380.0"] and db.labels(svg, "window") == ["window 45 days"]


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="needs time.tzset")
@pytest.mark.parametrize("zone", ("Pacific/Kiritimati", "Pacific/Pago_Pago", "UTC"))
def test_c8_139_a_line_late_in_the_utc_day_is_dated_by_utc_whatever_the_time_zone(zone: str, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [at(0, "2026-12-01T23:30:00Z"), at(1, "2026-12-04T00:30:00Z")]
    before = db.html_of(lines)
    monkeypatch.setenv("TZ", zone)
    time.tzset()
    try:
        if zone == "Pacific/Kiritimati":
            assert time.strftime("%Y-%m-%d", time.localtime(1796167800)) == "2026-12-02", "the zone took: local time there is a day ahead"
        got = db.html_of(lines)
    finally:
        monkeypatch.undo()
        time.tzset()
    assert os.environ.get("TZ") != zone or zone == "UTC"
    page = db.Page(got)
    for name in db.FAMILIES:
        svg = page.chart(name)
        dates = [label for label in db.labels(svg, "axis") if label.startswith("2026-")]
        assert sorted(dates) == ["2026-12-01", "2026-12-04"], (zone, name)
        assert svg.kids[0].text.endswith("each results line from 2026-12-01 to 2026-12-04, UTC")
    assert "2026-12-02" not in got and "2026-11-30" not in got and "2026-12-03" not in got
    assert got == before
