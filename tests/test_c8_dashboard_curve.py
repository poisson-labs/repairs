"""The curve's chart: a step line across then up, drawn to the digit, with its own axis and no
other mark; and one sentence in place of a curve of day 0 alone (C8.146)."""

from __future__ import annotations

from typing import Any

import pytest

import repairs_dashboard as db


def curve_chart(shares: list[float], **more: Any) -> db.Node:
    page = db.page([db.rich(0), db.rich(1, curve=db.curve(shares), **more)])
    return page.chart("curve")


def test_c8_146_the_step_line_is_drawn_to_the_digit() -> None:
    svg = curve_chart([0.0, 0.0, 0.1, 0.1, 0.2])
    db.check_svg(svg, "curve")
    assert db.paths(svg) == [("rate", "M 60.0 200.0 H 220.0 V 200.0 H 380.0 V 128.0 H 540.0 V 128.0 H 700.0 V 56.0")]
    assert svg.kids[0].text == "Share repaired by day, the latest line, by day"


def test_c8_146_the_chart_has_no_interval_no_dot_and_no_period_or_window_mark() -> None:
    # The lines span a declared change and a change of window, which every chart over time marks.
    at = db.stamp(db.BASE + db.DAY)
    periods = [db.period("baseline", None, at, 4, 25), db.period("review at merge", at, None, 1, 15)]
    lines = [db.rich(0), db.rich(1, window_days=45), db.rich(2, curve=db.curve([0.0, 0.0, 0.1, 0.1, 0.2]), periods=periods, comparisons=[db.comparison("baseline", "review at merge", at)])]
    page = db.page(lines)
    assert db.labels(page.chart("labeled"), "period") == ["review at merge"] and db.labels(page.chart("labeled"), "window") != []
    svg = page.chart("curve")
    assert [name for name, _ in db.paths(svg)] == ["rate"]
    assert svg.all("line") == []
    assert {node.get("class") for node in svg.all("text")} == {"axis"}
    section = page.section("curve")
    assert section.tags() == ["h2", "table", "svg", "p"] and section.all("p")[0].text == db.sentence(8)
    assert db.D[3] not in section.text


def test_c8_146_its_axis_names_the_first_and_last_day_the_caption_and_the_scale() -> None:
    svg = curve_chart([0.0, 0.0, 0.1, 0.1, 0.2])
    assert sorted(db.labels(svg, "axis")) == sorted(["day 0", "day 4", "days since merge", "0.0%", "12.5%", "25.0%"])
    svg = curve_chart([round(0.02 * day, 2) for day in range(31)])
    assert sorted(db.labels(svg, "axis")) == sorted(["day 0", "day 30", "days since merge", "0.0%", "50.0%", "100.0%"])


@pytest.mark.parametrize(
    "shares, top",
    (
        ([0.0, 0.25], 0.25),
        ([0.0, 0.0, 0.0], 0.25),
        ([0.0, 0.1, 0.26], 0.5),
        ([0.1, 0.3, 0.5], 0.5),
        ([0.0, 0.51], 1.0),
        ([0.2, 0.6, 1.0], 1.0),
        ([0.01 * day for day in range(21)], 0.25),
        ([0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.75], 1.0),
    ),
)
def test_c8_146_the_steps_follow_the_rule_for_any_curve(shares: list[float], top: float) -> None:
    svg = curve_chart(shares)
    last = len(shares) - 1
    parts = [f"M {db.fx(60.0)} {db.fx(db.y_at(shares[0], top))}"]
    for day in range(1, last + 1):
        parts.append(f"H {db.fx(60 + 640 * day / last)} V {db.fx(db.y_at(shares[day], top))}")
    expected = " ".join(parts)
    assert db.path(svg, "rate") == expected
    assert db.well_spaced(expected) and "," not in db.path(svg, "rate")
    assert expected.count("H") == expected.count("V") == last and expected.index("H") < expected.index("V"), "across, then up"
    assert sorted(db.labels(svg, "axis")) == sorted(["day 0", f"day {last}", "days since merge", *db.scale_labels(top)])


def test_c8_146_a_curve_of_day_0_alone_is_one_sentence_and_no_table_or_chart() -> None:
    # The share within zero days says nothing of a repair made that day, whatever it is.
    for share in (0.0, 0.125):
        page = db.page([db.rich(0), db.rich(1, curve=db.curve([share]))])
        section = page.section("curve")
        assert section.tags() == ["h2", "p"]
        assert section.one("p").text == db.NO_DAY
        assert page.charts("curve") == []
        # The earlier line's longer curve is not drawn in its place.
        assert "curve-chart" not in page.raw
    # With one whole day there is a row again.
    page = db.page([db.rich(0), db.rich(1, curve=db.curve([0.0, 0.125]))])
    assert page.table("curve").rows == [["1", "12.5%"]] and len(page.charts("curve")) == 1


def test_c8_146_the_curve_drawn_is_the_latest_line_s() -> None:
    lines = [db.rich(0, curve=db.curve([0.0, 0.9])), db.rich(1, curve=db.curve([0.0, 0.0, 0.1, 0.1, 0.2]))]
    assert db.path(db.page(lines).chart("curve"), "rate") == "M 60.0 200.0 H 220.0 V 200.0 H 380.0 V 128.0 H 540.0 V 128.0 H 700.0 V 56.0"
    assert db.path(db.page(list(reversed(lines))).chart("curve"), "rate") == "M 60.0 200.0 H 700.0 V 38.0"
