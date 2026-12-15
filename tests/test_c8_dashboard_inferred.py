"""The inferred section: shown when some line has inference on, with its sentences, its low and
high rates, its range, its chart and its place in the escapes and in the table of lines
(C8.143)."""

from __future__ import annotations

from typing import Any

import repairs_dashboard as db

S4 = "Compared once with labeled repairs (Poisson Labs' own repos, 2026-12-11): it found 4 of 31."
S5 = "The same-lines rule cannot see a repair that only adds lines, a repair in a file its target did not touch, or a repair whose title has no fix word."
D5 = "The range runs from the low rate's interval to the high rate's. It is not a bound on the true rate: the same-lines rule misses repairs it cannot see."
D6 = "The latest results line was computed with inference off."


def on(place: int, low: tuple[int, int] | None = (3, 40), high: tuple[int, int] | None = (9, 40), **more: Any) -> dict[str, Any]:
    return db.rich(place, inferred=db.inferred_on(low, high), **more)


def off(place: int, **more: Any) -> dict[str, Any]:
    made = db.rich(place, inferred={"on": False}, **more)
    made["escapes"]["inferred"] = None
    return made


def test_c8_143_the_sentences_are_as_written() -> None:
    assert (db.sentence(4), db.sentence(5), db.D[5], db.D[6]) == (S4, S5, D5, D6)


def test_c8_143_with_every_line_off_there_is_no_section_no_chart_and_no_column() -> None:
    lines = [off(0), off(1), off(2)]
    assert all(made["inferred"] == {"on": False} for made in lines)
    page = db.page(lines)
    assert not page.has("inferred") and "inferred" not in page.ids()
    assert "inferred-chart" not in page.raw and len(page.charts()) == 4
    assert page.table("lines").head == ["As of", "Head", "Window", "Labeled", "Reverts", "Confirmed"]
    assert [node.text for node in page.section("escapes").all("h3")] == ["Labeled", "Reverts", "Confirmed links"]
    for text in (S4, S5, D5, D6, "Inferred"):
        assert text not in page.raw, text
    assert db.D[1] in page.raw, "the limits sentence still names the four families"


def test_c8_143_with_the_latest_line_on_and_matured_the_section_is_whole() -> None:
    lines = [on(0, (2, 40), (7, 40)), on(1, (3, 40), (9, 40))]
    page = db.page(lines)
    section = page.section("inferred")
    assert section.tags() == ["h2", "p", "p", "p", "p", "p", "p", "svg"]
    latest = lines[1]["inferred"]
    assert page.paragraphs("inferred") == [
        S4, S5, D5,
        "Low, reverts only: 7.5% (3 of 40), 95% interval 2.6% to 19.9%",
        "High, reverts and inferred links, each change once: 22.5% (9 of 40), 95% interval 12.3% to 37.5%",
        "Range: 2.6% to 37.5%",
    ]
    assert page.paragraphs("inferred")[5] == f"Range: {db.share(latest['interval']['lo'])} to {db.share(latest['interval']['hi'])}"
    svg = page.chart("inferred")
    db.check_svg(svg, "inferred")
    expected = db.inferred_chart(lines)
    assert db.paths(svg) == [("interval", expected["interval"]), ("rate low", expected["rate low"]), ("rate high", expected["rate high"]), ("dot", expected["dot"])]
    assert svg.kids[0].text == "Inferred from code alone, each results line from 2026-11-01 to 2026-11-02, UTC"
    assert sorted(db.labels(svg, "axis")) == db.time_axis(lines, expected["top"])
    # To the digit: top 0.5; the bar runs from the low rate's lower bound to the high rate's upper bound.
    assert db.path(svg, "interval") == "M 60.0 195.0 V 85.0 M 700.0 190.7 V 65.0"
    assert db.path(svg, "rate low") == "M 60.0 182.0 L 700.0 173.0" and db.path(svg, "rate high") == "M 60.0 137.0 L 700.0 119.0"
    assert db.path(svg, "dot") == "M 60.0 182.0 h 0 M 60.0 137.0 h 0 M 700.0 173.0 h 0 M 700.0 119.0 h 0"
    assert D6 not in page.raw
    escapes = page.section("escapes")
    assert [node.text for node in escapes.all("h3")][-1] == "Inferred" and len(escapes.all("table")) == 4
    assert db.Table(escapes.all("table")[-1]).rows == [["v0.1.0", "2", "1"], ["v0.2.0", "1", "1"]]
    assert escapes.all("p")[-1].text == "Escapes: 3"
    assert page.table("lines").head[-1] == "Inferred"
    assert page.table("lines").column("Inferred") == ["5.0% to 17.5%, interval 1.4% to 31.9%", "7.5% to 22.5%, interval 2.6% to 37.5%"]


def test_c8_143_the_range_is_the_line_s_interval_and_is_not_worked_out_again() -> None:
    made = on(0)
    made["inferred"]["interval"] |= {"lo": 0.0111, "hi": 0.4444}
    lines = [made]
    page = db.page(lines)
    assert page.paragraphs("inferred")[5] == "Range: 1.1% to 44.4%"
    assert page.table("lines").column("Inferred") == ["7.5% to 22.5%, interval 1.1% to 44.4%"]
    assert db.path(page.chart("inferred"), "interval") == f"M 380.0 {db.fx(db.y_at(0.0111, 0.5))} V {db.fx(db.y_at(0.4444, 0.5))}"


def test_c8_143_on_with_no_matured_landing_on_any_line_is_one_sentence_and_no_number() -> None:
    lines = [on(0, None, window_days=30), on(1, None, window_days=45)]
    page = db.page(lines)
    section = page.section("inferred")
    assert section.tags() == ["h2", "p", "p", "p", "p"]
    s1 = "No change is 45 days old yet, so there is no rate."
    assert page.paragraphs("inferred") == [S4, S5, D5, s1]
    assert section.text.count(s1) == 1
    numbers = [char for text in (node.text for node in section.kids[1:]) for char in text.replace("45 days", "").replace(S4, "") if char.isdigit()]
    assert numbers == [], "the section holds no number but the window and the fixed sentence's own"
    assert page.charts("inferred") == [] and "inferred-chart" not in page.raw
    assert page.table("lines").column("Inferred") == ["no matured landing", "no matured landing"]
    assert "Low, reverts only" not in page.raw and "Range:" not in page.raw
    assert [node.text for node in page.section("escapes").all("h3")][-1] == "Inferred", "the escapes are still the line's"


def test_c8_143_the_latest_on_with_no_matured_landing_keeps_the_chart_of_the_earlier_lines() -> None:
    lines = [on(0), on(1), on(2, None)]
    page = db.page(lines)
    assert page.section("inferred").tags() == ["h2", "p", "p", "p", "p", "svg"]
    assert page.paragraphs("inferred") == [S4, S5, D5, db.sentence(1)]
    expected = db.inferred_chart(lines)
    svg = page.chart("inferred")
    assert db.path(svg, "rate low") == expected["rate low"] == "M 60.0 173.0 L 380.0 173.0"
    assert db.path(svg, "dot").count("h 0") == 4
    assert page.table("lines").column("Inferred")[2] == "no matured landing"


def test_c8_143_an_earlier_line_on_and_the_latest_off() -> None:
    lines = [on(0), on(1), off(2)]
    page = db.page(lines)
    section = page.section("inferred")
    assert section.tags() == ["h2", "p", "p", "p", "p", "svg"]
    assert page.paragraphs("inferred") == [S4, S5, D5, D6]
    assert "Low, reverts only" not in page.raw and "Range:" not in page.raw
    svg = page.chart("inferred")
    expected = db.inferred_chart(lines)
    assert db.paths(svg) == [("interval", expected["interval"]), ("rate low", expected["rate low"]), ("rate high", expected["rate high"]), ("dot", expected["dot"])]
    assert db.path(svg, "rate low") == "M 60.0 173.0 L 380.0 173.0", "the earlier lines, at the whole series' x"
    assert svg.kids[0].text == "Inferred from code alone, each results line from 2026-11-01 to 2026-11-03, UTC"
    escapes = page.section("escapes")
    assert [node.text for node in escapes.all("h3")] == ["Labeled", "Reverts", "Confirmed links"] and len(escapes.all("table")) == 3
    assert page.table("lines").column("Inferred") == ["7.5% to 22.5%, interval 2.6% to 37.5%"] * 2 + ["off"]


def test_c8_143_an_earlier_line_on_with_no_matured_landing_and_the_latest_off_has_no_chart() -> None:
    page = db.page([on(0, None), off(1)])
    assert page.section("inferred").tags() == ["h2", "p", "p", "p", "p"]
    assert page.paragraphs("inferred") == [S4, S5, D5, D6]
    assert page.table("lines").column("Inferred") == ["no matured landing", "off"]


def test_c8_143_on_off_on_keeps_the_series_x_and_breaks_both_rate_lines() -> None:
    lines = [on(0, (2, 40), (7, 40)), off(1), on(2, (3, 40), (9, 40))]
    page = db.page(lines)
    svg = page.chart("inferred")
    low, high = db.path(svg, "rate low"), db.path(svg, "rate high")
    assert low == "M 60.0 182.0 M 700.0 173.0" and high == "M 60.0 137.0 M 700.0 119.0"
    assert low.count("M") == high.count("M") == 2 and "L" not in low + high
    assert db.path(svg, "interval").count("M") == 2 and db.path(svg, "dot").count("h 0") == 4
    # The off line keeps its x in the family charts, and the inferred chart's axis is the whole series'.
    for name in db.FAMILIES:
        assert db.path(page.chart(name), "rate").split(" ")[1::3] == ["60.0", "380.0", "700.0"]
    assert sorted(db.labels(svg, "axis")) == db.time_axis(lines, 0.5)
    assert page.table("lines").column("Inferred")[1] == "off"


def test_c8_143_the_inferred_chart_s_x_is_the_whole_series_when_the_on_lines_are_in_the_middle() -> None:
    lines = [off(0), on(1), on(2, None), on(3), off(4)]
    page = db.page(lines)
    svg = page.chart("inferred")
    assert db.path(svg, "rate low") == "M 220.0 173.0 M 540.0 173.0" and db.path(svg, "rate high") == "M 220.0 119.0 M 540.0 119.0"
    assert db.path(svg, "interval") == "M 220.0 190.7 V 65.0 M 540.0 190.7 V 65.0"
    assert svg.kids[0].text == "Inferred from code alone, each results line from 2026-11-01 to 2026-11-05, UTC"
    assert page.table("lines").column("Inferred") == ["off", "7.5% to 22.5%, interval 2.6% to 37.5%", "no matured landing", "7.5% to 22.5%, interval 2.6% to 37.5%", "off"]
    assert D6 in page.paragraphs("inferred")


def test_c8_143_the_inferred_chart_marks_periods_and_windows_as_the_others_do() -> None:
    lines = [on(0), off(1, window_days=45), on(2, window_days=45)]
    page = db.page(lines)
    svg = page.chart("inferred")
    assert db.marks(svg, "window") == ["380.0"] and db.labels(svg, "window") == ["window 45 days"]
    section = page.section("inferred")
    assert section.kids[section.kids.index(svg) + 1].text == db.D[3]
