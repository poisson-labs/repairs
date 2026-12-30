"""Numbers and nulls on the page: each number in its form, each null in its one way and never as
a zero, and the sentences a comparison's word is never shown without (C8.130)."""

from __future__ import annotations

from typing import Any

import pytest

import repairs_dashboard as db

FIVE_OF_FORTY = "12.5% (5 of 40), 95% interval 5.5% to 26.1%"
NO_RATE = "no matured landing"


def test_c8_130_the_helper_s_rate_line_is_the_written_example() -> None:
    assert db.rate_line(db.rate(5, 40)) == FIVE_OF_FORTY  # type: ignore[arg-type]
    assert db.share(0.125) == "12.5%" and db.points(-0.05) == "-5.0 points" and db.p_value(0.03125) == "0.0312" and db.dollars(1234.5) == "$1,234.50"


def everywhere() -> dict[str, Any]:
    """A line whose every rate is 5 of 40."""
    five = db.rate(5, 40)
    made = db.rich(0)
    for name in db.FAMILIES:
        made[name]["rate"] = five
    made["inferred"] = db.inferred_on((5, 40), (5, 40))
    made["periods"][0]["rate"] = made["periods"][1]["rate"] = five
    made["by_class"] = {cls: {"labeled": five, "revert": five, "confirmed": five} for cls in db.CLASSES}
    made["by_node"] = {"cart": {"labeled": five, "revert": five, "confirmed": five}}
    return made


def test_c8_130_a_rate_of_5_of_40_is_written_the_same_way_wherever_it_is_written() -> None:
    model = db.by_model(rows=[db.row("build", db.OPUS, 5, 40)], comparisons=[])
    page = db.page([everywhere()], by_model=model)
    for name in db.FAMILIES:
        assert page.paragraphs(name)[0] == f"Defect rate: {FIVE_OF_FORTY}"
    assert page.paragraphs("inferred")[3:5] == [f"Low, reverts only: {FIVE_OF_FORTY}", f"High, reverts and inferred links, each change once: {FIVE_OF_FORTY}"]
    assert page.table("periods").column("Labeled rate") == [FIVE_OF_FORTY, FIVE_OF_FORTY]
    for section in ("by-class", "by-node"):
        for row in page.table(section).rows:
            assert row[1:] == [FIVE_OF_FORTY] * 3
    assert page.table("by-model").column("Rate") == [FIVE_OF_FORTY]
    row = page.table("lines").records()[0]
    assert [row["Labeled"], row["Reverts"], row["Confirmed"]] == [FIVE_OF_FORTY] * 3
    assert row["Inferred"] == "12.5% to 12.5%, interval 5.5% to 26.1%"


@pytest.mark.parametrize(
    "k, n, level, expected",
    (
        (0, 40, 0.95, "0.0% (0 of 40), 95% interval 0.0% to 8.8%"),
        (40, 40, 0.95, "100.0% (40 of 40), 95% interval 91.2% to 100.0%"),
        (1, 3, 0.95, "33.3% (1 of 3), 95% interval 6.1% to 79.2%"),
        (5, 40, 0.9, "12.5% (5 of 40), 90% interval 5.5% to 26.1%"),
        (5, 40, 0.995, "12.5% (5 of 40), 99.5% interval 5.5% to 26.1%"),
        (1234, 56789, 0.95, "2.2% (1234 of 56789), 95% interval 2.1% to 2.3%"),
    ),
)
def test_c8_130_a_rate_line_is_the_share_the_counts_the_level_and_the_bounds(k: int, n: int, level: float, expected: str) -> None:
    rate = db.rate(k, n, level=level)
    assert rate is not None and db.rate_line(rate) == expected
    made = db.line(0)
    made["revert"]["rate"] = rate
    page = db.page([made])
    assert page.paragraphs("revert")[0] == f"Defect rate: {expected}"
    assert page.table("lines").column("Reverts") == [expected]


def test_c8_130_a_rate_line_prints_the_numbers_the_line_holds_and_computes_none() -> None:
    # Bounds no formula gives for these counts: the page prints them, and the share as written, not k over n worked again.
    odd = {"k": 5, "n": 40, "share": 0.3333, "lo": 0.0123, "hi": 0.9876, "level": 0.8, "method": "wilson"}
    made = db.line(0)
    made["confirmed"]["rate"] = odd
    assert db.page([made]).paragraphs("confirmed")[0] == "Defect rate: 33.3% (5 of 40), 80% interval 1.2% to 98.8%"


def test_c8_130_the_repair_share_is_the_family_s_repairing_landings_over_all_landings() -> None:
    made = db.line(0, landings={"all": 800, "matured": 40, "with_pr": 90})
    made["labeled"] |= {"repairing": 100, "issue_repairs": 37, "near_misses": 23}
    made["revert"]["repairing"] = 1
    made["confirmed"]["repairing"] = 0
    page = db.page([made])
    assert page.paragraphs("labeled")[1:3] == ["Repair share: 12.5% (100 of 800), 37 of them naming an issue", "Near misses: 23"]
    assert page.paragraphs("revert")[1] == "Repair share: 0.1% (1 of 800)"
    assert page.paragraphs("confirmed")[1] == "Repair share: 0.0% (0 of 800)"
    for name in ("revert", "confirmed"):
        assert "Near misses" not in page.section(name).text and "naming an issue" not in page.section(name).text


# --- periods and comparisons ------------------------------------------------------------------------------------------------

T1, T2, T3, T4 = (db.stamp(db.BASE - days * db.DAY) for days in (40, 30, 20, 10))
NAMES = ("baseline", "review at merge", "pair on fixes", "freeze fridays", "two approvals")


def periods_line(comparisons: list[dict[str, Any]], *, window: int = 30) -> dict[str, Any]:
    count = len(comparisons) + 1
    bounds = [None, T1, T2, T3, T4][:count] + [None]
    periods = [db.period(NAMES[i], bounds[i], bounds[i + 1], 3 + i, 20 + i) for i in range(count)]
    return db.rich(0, window_days=window, periods=periods, comparisons=comparisons)


def test_c8_130_a_p_value_a_difference_a_smallest_fall_and_a_time_are_in_their_forms() -> None:
    made = periods_line([
        db.comparison("baseline", NAMES[1], T1, word="lower", p=0.03125, p_holm=0.0625, lo=-0.25, hi=-0.0123, smallest_fall=0.0751, hindsight=False, first_seen="2026-09-01T00:00:00.250000Z"),
        db.comparison(NAMES[1], NAMES[2], T2, word="higher", p=0.00001, p_holm=1.0, lo=0.04, hi=1, smallest_fall=0.5, hindsight=False, first_seen=T1),
        db.comparison(NAMES[2], NAMES[3], T3, word="no significant change", p=0.5, p_holm=1, lo=-0.04, hi=0.04, smallest_fall=0.105, hindsight=False, first_seen=T2),
    ])
    page = db.page([made])
    assert page.section("periods").tags() == ["h2", "table", "table"]
    periods, comparisons = page.tables("periods")
    assert periods.head == ["Period", "From", "To", "Labeled rate"]
    assert periods.rows == [
        ["baseline", "start of the branch", T1, db.rate_line(db.rate(3, 20))],  # type: ignore[arg-type]
        [NAMES[1], T1, T2, db.rate_line(db.rate(4, 21))],  # type: ignore[arg-type]
        [NAMES[2], T2, T3, db.rate_line(db.rate(5, 22))],  # type: ignore[arg-type]
        [NAMES[3], T3, "open", db.rate_line(db.rate(6, 23))],  # type: ignore[arg-type]
    ]
    assert comparisons.head == ["Before", "After", "Took effect", "Word", "p", "p after Holm", "Difference, after minus before", "Smallest fall it could catch", "First declared", "Notes"]
    assert comparisons.rows == [
        ["baseline", NAMES[1], T1, "lower", "0.0312", "0.0625", "-25.0 to -1.2 points, 95% interval", "7.5 points", "2026-09-01T00:00:00.250000Z", ""],
        [NAMES[1], NAMES[2], T2, "higher", "1e-05", "1", "4.0 to 100.0 points, 95% interval", "50.0 points", T1, ""],
        [NAMES[2], NAMES[3], T3, "no significant change", "0.5", "1", "-4.0 to 4.0 points, 95% interval", "10.5 points", T2, ""],
    ]


def test_c8_130_a_null_period_rate_and_the_other_nulls_of_a_comparison() -> None:
    made = periods_line([db.comparison("baseline", NAMES[1], T1, word="too small to tell", p=None, p_holm=None, lo=None, smallest_fall=None, hindsight=None)])
    made["periods"][1]["rate"] = None
    periods, comparisons = db.page([made]).tables("periods")
    assert periods.rows[1] == [NAMES[1], T1, "open", NO_RATE]
    row = comparisons.records()[0]
    assert (row["p"], row["p after Holm"], row["Difference, after minus before"], row["Smallest fall it could catch"], row["First declared"]) == ("not given",) * 5
    assert row["Word"] == "too small to tell"


@pytest.mark.parametrize("window", (30, 45))
def test_c8_130_too_small_to_tell_is_never_shown_without_its_reason(window: int) -> None:
    s6, s7, s9, s10 = (db.sentence(n, window) for n in (6, 7, 9, 10))
    made = periods_line(
        [
            db.comparison("baseline", NAMES[1], T1, word="too small to tell", p=None, p_holm=None, lo=None, smallest_fall=None, hindsight=False),
            db.comparison(NAMES[1], NAMES[2], T2, word="too small to tell", p=0.4, p_holm=0.8, smallest_fall=None, hindsight=False),
            db.comparison(NAMES[2], NAMES[3], T3, word="too small to tell", p=0.4, p_holm=0.8, smallest_fall=0.9, hindsight=True),
            db.comparison(NAMES[3], NAMES[4], T4, word="too small to tell", p=None, p_holm=None, lo=None, smallest_fall=None, hindsight=None),
        ],
        window=window,
    )
    notes = db.page([made]).table("periods", 1).column("Notes")
    assert notes == [s6, s7, f"{s7} {s10}", f"{s6} {s9}"]
    assert s6 == f"Too small to tell: one of the two periods has no change {window} days old yet."
    assert s7 == "Too small to tell: with these counts even a fall to zero would not have been caught."


def test_c8_130_the_hindsight_sentences_appear_exactly_where_they_apply() -> None:
    s9, s10 = db.sentence(9), db.sentence(10)
    made = periods_line([
        db.comparison("baseline", NAMES[1], T1, word="lower", hindsight=None),
        db.comparison(NAMES[1], NAMES[2], T2, word="higher", hindsight=True),
        db.comparison(NAMES[2], NAMES[3], T3, word="no significant change", hindsight=False),
        db.comparison(NAMES[3], NAMES[4], T4, word="no significant change", hindsight=True),
    ])
    page = db.page([made])
    table = page.table("periods", 1)
    assert table.column("Notes") == [s9, s10, "", s10]
    assert table.column("First declared")[0] == "not given"
    for cells in table.cells:
        assert cells[-1].kids == [], "a Notes cell is text with no markup inside"
    assert '<td></td>' in page.raw
    assert page.raw.count(s10) == 2 and page.raw.count(s9) == 1
    assert db.sentence(6) not in page.raw and db.sentence(7) not in page.raw


def test_c8_130_no_significant_change_always_has_a_number_in_its_smallest_fall_cell() -> None:
    made = periods_line([
        db.comparison("baseline", NAMES[1], T1, word="no significant change", smallest_fall=0.0751),
        db.comparison(NAMES[1], NAMES[2], T2, word="no significant change", smallest_fall=1),
    ])
    rows = db.page([made]).table("periods", 1).records()
    assert [(row["Word"], row["Smallest fall it could catch"], row["Notes"]) for row in rows] == [("no significant change", "7.5 points", ""), ("no significant change", "100.0 points", "")]


@pytest.mark.parametrize("word", db.RESULT_WORDS)
def test_c8_130_a_word_is_written_as_the_line_holds_it_and_never_worked_out_again(word: str) -> None:
    # Numbers that would give another word, were the word worked out from them.
    made = periods_line([db.comparison("baseline", NAMES[1], T1, word=word, p=0.0001, p_holm=0.0001, lo=-0.5, hi=-0.4, smallest_fall=0.01)])
    assert db.page([made]).table("periods", 1).column("Word") == [word]


# --- a rate that is null -----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("window", (30, 45, 7))
def test_c8_130_a_null_rate_is_the_sentence_with_the_line_s_own_window_and_never_a_zero(window: int) -> None:
    made = db.rich(1, window_days=window)
    for name in db.FAMILIES:
        made[name]["rate"] = None
    made["inferred"] = db.inferred_on(None)
    made["by_class"] = {cls: {"labeled": None, "revert": None, "confirmed": None} for cls in db.CLASSES}
    made["by_node"] = {"cart": {"labeled": None, "revert": None, "confirmed": None}}
    made["periods"][0]["rate"] = made["periods"][1]["rate"] = None
    made["curve"] = db.curve([0.0])
    made["landings"]["matured"] = 0
    made["any_repair"] = {"known": 0}
    for name in db.FAMILIES:
        made[name]["repaired_in_window"] = 0
    earlier = db.rich(0, window_days=99)
    for name in db.FAMILIES:
        earlier[name]["rate"] = None
    earlier["inferred"] = db.inferred_on(None)
    s1 = f"No change is {window} days old yet, so there is no rate."
    assert s1 == db.sentence(1, window)
    page = db.page([earlier, made], by_model=db.by_model(rows=[db.row("build", db.OPUS, 0, 0)], comparisons=[]))
    for name in db.FAMILIES:
        assert page.paragraphs(name)[0] == f"Defect rate: {s1}"
        assert page.charts(name) == []
    assert page.paragraphs("inferred")[3:] == [s1]
    assert page.table("periods").column("Labeled rate") == [NO_RATE, NO_RATE]
    for section in ("by-class", "by-node"):
        for row in page.table(section).rows:
            assert row[1:] == [NO_RATE] * 3
    assert page.table("by-model").column("Rate") == [NO_RATE]
    for row in page.table("lines").records():
        assert [row["Labeled"], row["Reverts"], row["Confirmed"], row["Inferred"]] == [NO_RATE] * 4
    assert "0.0%" not in "".join(page.paragraphs(name)[0] for name in db.FAMILIES)
    assert "0.0% (0 of 0)" not in page.raw and "(0 of 0)" not in page.raw
    assert "99 days old" not in page.raw
    # The repair share is still written: it is over all landings.
    assert page.paragraphs("revert")[1] == "Repair share: 3.3% (4 of 120)"


def test_c8_130_a_rate_of_none_of_forty_is_a_rate_not_a_null() -> None:
    made = db.line(0)
    made["revert"]["rate"] = db.rate(0, 40)
    page = db.page([made])
    assert page.paragraphs("revert")[0] == "Defect rate: 0.0% (0 of 40), 95% interval 0.0% to 8.8%"
    assert len(page.charts("revert")) == 1


# --- GitHub not read ----------------------------------------------------------------------------------------------------------


def test_c8_130_a_latest_line_that_did_not_read_github_says_so_in_each_place() -> None:
    s2, s3 = db.sentence(2), db.sentence(3)
    lines = [db.not_read(db.rich(0)), db.not_read(db.rich(1))]
    page = db.page(lines)
    assert page.section("labeled").tags() == ["h2", "p", "p"]
    assert page.paragraphs("labeled") == [s2, s3]
    assert page.section("curve").tags() == ["h2", "p"] and page.paragraphs("curve") == [s2]
    escapes = page.section("escapes")
    assert escapes.tags()[:4] == ["h2", "h3", "p", "h3"] and escapes.all("p")[0].text == s2
    assert not page.has("periods")
    assert page.fact("Tied to a pull request") == "not read"
    for section in ("by-class", "by-node"):
        table = page.table(section)
        assert table.column("Labeled") == ["not read"] * len(table.rows)
        assert all(cell not in ("not read", NO_RATE) for cell in table.column("Reverts"))
    assert page.table("lines").column("Labeled") == ["not read", "not read"]
    assert page.raw.count(s3) == 1 and page.raw.count(s2) == 3
    assert page.paragraphs("revert")[0].startswith("Defect rate: 5.0% (2 of 40)")
    assert "Near misses" not in page.raw and "naming an issue" not in page.raw


def test_c8_130_section_1_keeps_its_chart_when_an_earlier_line_has_a_labeled_rate() -> None:
    lines = [db.rich(0), db.rich(1), db.not_read(db.rich(2))]
    page = db.page(lines)
    assert page.section("labeled").tags() == ["h2", "p", "p", "svg"]
    assert page.paragraphs("labeled") == [db.sentence(2), db.sentence(3)]
    chart = db.family_chart(lines, "labeled")
    assert db.path(page.chart("labeled"), "rate") == chart["rate"] == "M 60.0 155.0 L 380.0 155.0"
    assert page.table("lines").column("Labeled") == [db.rate_line(lines[0]["labeled"]["rate"])] * 2 + ["not read"]
    # An earlier line that did not read GitHub changes nothing of the latest line's sections.
    page = db.page([db.not_read(db.rich(0)), db.rich(1)])
    assert page.paragraphs("labeled")[0].startswith("Defect rate: 12.5%") and db.sentence(2) not in page.raw
    assert page.table("lines").column("Labeled") == ["not read", db.rate_line(lines[1]["labeled"]["rate"])]


def test_c8_130_a_labeled_cell_with_github_read_and_no_matured_landing_is_not_not_read() -> None:
    made = db.rich(0)
    made["by_class"]["docs"]["labeled"] = None
    made["labeled"]["rate"] = None
    page = db.page([made])
    assert page.table("by-class").rows[2][1] == NO_RATE
    assert page.table("lines").column("Labeled") == [NO_RATE]
    assert "not read" not in page.raw


# --- links, days, dollars ---------------------------------------------------------------------------------------------------------


def test_c8_130_a_link_s_days_a_curve_s_day_and_a_dollar_figure_are_in_their_forms() -> None:
    made = db.rich(0, window_days=7, curve=db.curve([0.0] * 7 + [0.04]))
    made["new_links"] = [db.link(1, 2, days=7), db.link(3, 4, days=7.0), db.link(5, 6, days=0.04), db.link(7, 8, days=12.25), db.link(9, 10, days=0)]
    releases = [db.release("v1", 1234.5), db.release("v2", 1234567.891), db.release("v3", 0.004), db.release("v4", 12), db.release("v5", 0.005001), db.release("v6", 999.995)]
    page = db.page([made], cost=db.cost(releases=releases))
    assert page.table("links").column("Days") == ["7.0", "7.0", "0.0", "12.2", "0.0"]
    assert page.table("curve").rows == [["7", "4.0%"]]
    assert page.table("cost").column("Cost") == [
        "$1,234.50 at list prices", "$1,234,567.89 at list prices", "$0.00 at list prices", "$12.00 at list prices", "$0.01 at list prices", "$1,000.00 at list prices",
    ]
    assert page.fact("As of") == made["as_of"] and page.table("lines").column("As of") == [made["as_of"]]
    assert page.table("lines").column("Head") == [made["head"]]


def test_c8_130_rate_by_model_writes_each_word_as_the_document_holds_it_with_no_sentence_beside_it() -> None:
    pairs = [
        db.pair("build", db.HAIKU, db.OPUS, word="too small to tell", smallest=None),
        db.pair("build", db.HAIKU, db.SONNET, word="too small to tell", smallest=0.9, p=0.03125, p_holm=0.0625, lo=-0.25, hi=-0.0123),
        db.pair("build", db.OPUS, db.SONNET, word="no significant difference", smallest=0.0751),
        db.pair("fix", db.HAIKU, db.OPUS, word="lower", p=0.00001, p_holm=1),
        db.pair("fix", db.HAIKU, db.SONNET, word="higher", lo=0.04, hi=1),
    ]
    made = db.rich(0, comparisons=[db.comparison("baseline", "review at merge", db.CHANGED_AT, word="lower")])
    page = db.page([made], by_model=db.by_model(comparisons=pairs))
    table = page.table("by-model", 1)
    assert table.head == ["Task type", "Model a", "Model b", "Word", "p", "p after Holm", "Difference, b minus a", "Smallest difference it could catch"]
    assert table.rows == [
        ["build", db.HAIKU, db.OPUS, "too small to tell", "0.25", "0.5", "-12.5 to 6.2 points, 95% interval", "not given"],
        ["build", db.HAIKU, db.SONNET, "too small to tell", "0.0312", "0.0625", "-25.0 to -1.2 points, 95% interval", "90.0 points"],
        ["build", db.OPUS, db.SONNET, "no significant difference", "0.25", "0.5", "-12.5 to 6.2 points, 95% interval", "7.5 points"],
        ["fix", db.HAIKU, db.OPUS, "lower", "1e-05", "1", "-12.5 to 6.2 points, 95% interval", "7.5 points"],
        ["fix", db.HAIKU, db.SONNET, "higher", "0.25", "0.5", "4.0 to 100.0 points, 95% interval", "7.5 points"],
    ]
    for n in (6, 7):
        assert db.sentence(n) not in page.raw
    assert "Too small to tell" not in page.raw
