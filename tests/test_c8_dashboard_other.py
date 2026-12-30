"""The family sections' unresolved lines, the escapes, the curve's table and the class table
(C8.144)."""

from __future__ import annotations

from typing import Any

import pytest

import repairs_dashboard as db

COUNTS = {"labeled": (3, 0, 1, 0, 0, 12, 4), "revert": (0, 0, 0, 0, 7, 0, 0), "confirmed": (0, 0, 0, 0, 0, 1, 0)}

#: What stands in the place of a table of seven zeros.
NONE = "Unresolved lines: 0"


def with_unresolved(made: dict[str, Any]) -> dict[str, Any]:
    for name, counts in COUNTS.items():
        made[name]["unresolved"] = dict(zip(db.UNRESOLVED, counts))
    return made


@pytest.mark.parametrize("name", db.FAMILIES)
def test_c8_144_each_family_s_unresolved_table_has_the_seven_reasons_in_order_zeros_included(name: str) -> None:
    page = db.page([db.rich(0), with_unresolved(db.rich(1))])
    table = page.table(name)
    assert len(page.tables(name)) == 1
    assert table.caption == "Unresolved lines by reason" and table.head == ["Reason", "Lines"]
    assert table.rows == [[reason, str(count)] for reason, count in zip(db.UNRESOLVED, COUNTS[name])]
    assert [reason for reason, _ in table.rows] == ["self", "issue", "not_merged", "not_on_branch", "later", "unknown", "other_repo"]
    for cells in table.cells:
        assert cells[0].tags() == ["code"] and cells[0].kids[0].text == cells[0].text, "each reason is written as the word in code"
        assert cells[1].tags() == []
    assert page.section(name).tags()[-1] == "table", "the table closes the section"


def test_c8_158_with_none_unresolved_the_latest_line_has_the_count_and_no_table_of_reasons() -> None:
    # An earlier line's reasons are not shown in the latest one's place.
    page = db.page([with_unresolved(db.rich(0)), db.rich(1)])
    for name in db.FAMILIES:
        section = page.section(name)
        assert page.tables(name) == [] and [one.text for one in section.all("p")].count(NONE) == 1
        # The count stands with the section's other counts, above its chart.
        before = section.tags()[:section.tags().index("svg")] if "svg" in section.tags() else section.tags()
        assert before == ["h2", "p", "p", "p", "p"] or before == ["h2", "p", "p", "p"]
        assert section.all("p")[len(before) - 2].text == NONE


def test_c8_158_one_unresolved_line_of_any_reason_brings_the_whole_table_back() -> None:
    for at, reason in enumerate(db.UNRESOLVED):
        made = db.rich(0)
        made["labeled"]["unresolved"] = {word: int(n == at) for n, word in enumerate(db.UNRESOLVED)}
        page = db.page([made])
        assert page.table("labeled").rows == [[word, str(int(word == reason))] for word in db.UNRESOLVED]
        assert NONE not in [one.text for one in page.section("labeled").all("p")]
        assert page.tables("revert") == [] and page.tables("confirmed") == []


def test_c8_144_escapes_list_every_release_in_the_line_s_order_zeros_included() -> None:
    made = db.rich(0)
    releases = {
        "labeled": [("v0.10.0", 2, 0), ("v0.2.0", 0, 0), ("v0.9.0", 1, 5)],
        "revert": [("v0.10.0", 0, 0), ("v0.2.0", 3, 1), ("v0.9.0", 0, 0)],
        "confirmed": [("v0.10.0", 0, 0), ("v0.2.0", 0, 0), ("v0.9.0", 0, 0)],
        "inferred": [("v0.10.0", 6, 7), ("v0.2.0", 8, 9), ("v0.9.0", 10, 11)],
    }
    links = {"labeled": 3, "revert": 4, "confirmed": 0, "inferred": 24}
    made["escapes"] = {name: db.escapes(links[name], releases[name]) for name in releases}
    section = db.page([db.rich(1), made]).section("escapes")
    assert section.tags() == ["h2", "h3", "p", "table", "h3", "p", "table", "h3", "p", "table", "h3", "p", "table"]
    assert [node.text for node in section.all("h3")] == ["Labeled", "Reverts", "Confirmed links", "Inferred"]
    assert [node.text for node in section.all("p")] == [f"Escapes: {links[name]}" for name in ("labeled", "revert", "confirmed", "inferred")]
    for table, name in zip([db.Table(node) for node in section.all("table")], ("labeled", "revert", "confirmed", "inferred")):
        assert table.head == ["Release", "Held a change repaired later", "Shipped a repair of a released change"]
        assert table.rows == [[tag, str(held), str(shipped)] for tag, held, shipped in releases[name]], name
    # (Text order would put v0.2.0 after v0.10.0 too; number order would put it first. The line's own order is neither sorted way.)
    assert [row[0] for row in db.Table(section.all("table")[0]).rows] == ["v0.10.0", "v0.2.0", "v0.9.0"]


def test_c8_144_with_no_release_each_family_says_no_release_tag_found() -> None:
    made = db.rich(0)
    made["escapes"] = {name: db.escapes(links) for name, links in (("labeled", 0), ("revert", 0), ("confirmed", 0), ("inferred", 0))}
    section = db.page([made]).section("escapes")
    assert section.tags() == ["h2", "h3", "p", "p", "h3", "p", "p", "h3", "p", "p", "h3", "p", "p"]
    assert [node.text for node in section.all("p")] == ["Escapes: 0", "No release tag found."] * 4
    assert section.all("table") == []


def test_c8_144_the_inferred_escapes_are_shown_only_when_the_latest_line_has_them() -> None:
    off = db.rich(1, inferred={"on": False})
    off["escapes"]["inferred"] = None
    section = db.page([db.rich(0), off]).section("escapes")
    assert [node.text for node in section.all("h3")] == ["Labeled", "Reverts", "Confirmed links"]
    assert len(section.all("table")) == 3
    section = db.page([off, db.rich(2)]).section("escapes")
    assert [node.text for node in section.all("h3")] == ["Labeled", "Reverts", "Confirmed links", "Inferred"]


def test_c8_144_escapes_not_read_say_so_under_the_labeled_heading() -> None:
    section = db.page([db.rich(0), db.not_read(db.rich(1))]).section("escapes")
    assert section.tags() == ["h2", "h3", "p", "h3", "p", "table", "h3", "p", "table", "h3", "p", "table"]
    assert section.all("p")[0].text == db.sentence(2)
    assert db.sentence(3) not in section.text


def curve_rows(days: int, window: int) -> list[list[str]]:
    shares = [round(0.003 * day, 4) for day in range(days + 1)]
    made = db.line(0, window_days=window, curve=db.curve(shares))
    page = db.page([db.line(1), made])
    table = page.table("curve")
    assert table.head == ["Day", "Share repaired"]
    for row in table.rows:
        assert row[1] == db.share(shares[int(row[0])])
    assert page.section("curve").all("p")[-1].text == db.sentence(8) == "No interval is given for this curve."
    assert page.section("curve").tags() == ["h2", "table", *(["svg"] if days >= 1 else []), "p"]
    return table.rows


@pytest.mark.parametrize(
    "days, window, expected",
    (
        (30, 30, ["7", "14", "30"]),
        (2, 30, ["2"]),
        (7, 7, ["7"]),
        (14, 14, ["7", "14"]),
        (13, 14, ["7"]),
        (6, 30, ["6"]),
        (7, 30, ["7"]),
        (20, 30, ["7", "14"]),
        (10, 10, ["7", "10"]),
        (45, 45, ["7", "14", "45"]),
        (5, 5, ["5"]),
        (3, 3, ["3"]),
        (29, 30, ["7", "14"]),
        (90, 10, ["7", "10", "14"]),
    ),
)
def test_c8_144_the_curve_table_is_at_the_distinct_days_of_7_14_and_the_window_that_the_curve_has(days: int, window: int, expected: list[str]) -> None:
    assert [row[0] for row in curve_rows(days, window)] == expected


def test_c8_144_the_curve_table_is_the_latest_line_s() -> None:
    page = db.page([db.line(0, curve=db.curve([0.9] * 31)), db.line(1)])
    assert page.table("curve").rows == [["7", "2.8%"], ["14", "5.6%"], ["30", "12.0%"]]


def test_c8_144_a_curve_not_read_is_one_sentence_and_nothing_else() -> None:
    section = db.page([db.rich(0), db.not_read(db.rich(1))]).section("curve")
    assert section.tags() == ["h2", "p"]
    assert section.one("p").text == db.sentence(2)


def test_c8_144_by_class_has_the_three_classes_in_order() -> None:
    made = db.rich(0)
    made["by_class"] = {"docs": {"labeled": None, "revert": db.rate(0, 9), "confirmed": db.rate(4, 9)}, "product": {"labeled": db.rate(5, 40), "revert": db.rate(2, 40), "confirmed": db.rate(3, 40)}, "tests_ci": {"labeled": db.rate(1, 7), "revert": None, "confirmed": None}}
    page = db.page([made])
    table = page.table("by-class")
    assert page.section("by-class").tags() == ["h2", "table"]
    assert table.head == ["Class", "Labeled", "Reverts", "Confirmed"]
    assert table.rows == [
        ["product", "12.5% (5 of 40), 95% interval 5.5% to 26.1%", db.rate_line(made["by_class"]["product"]["revert"]), db.rate_line(made["by_class"]["product"]["confirmed"])],
        ["tests_ci", db.rate_line(made["by_class"]["tests_ci"]["labeled"]), "no matured landing", "no matured landing"],
        ["docs", "no matured landing", db.rate_line(made["by_class"]["docs"]["revert"]), db.rate_line(made["by_class"]["docs"]["confirmed"])],
    ]


def test_c8_144_by_part_of_the_system_has_one_row_per_part_in_text_order_with_none_last() -> None:
    made = db.rich(0)
    parts = ("zeta", "(none)", "Beta", "alpha", "10-ten", "2-two", "(other)")
    made["by_node"] = {name: {"labeled": db.rate(1 + i, 20 + i), "revert": db.rate(i, 20 + i), "confirmed": db.rate(9 + i, 20 + i)} for i, name in enumerate(parts)}
    page = db.page([made])
    table = page.table("by-node")
    assert page.section("by-node").tags() == ["h2", "table"]
    assert table.head == ["Part of the system", "Labeled", "Reverts", "Confirmed"]
    order = sorted(name for name in parts if name != "(none)") + ["(none)"]
    assert order == ["(other)", "10-ten", "2-two", "Beta", "alpha", "zeta", "(none)"]
    assert table.rows == [[name, db.rate_line(made["by_node"][name]["labeled"]), db.rate_line(made["by_node"][name]["revert"]), db.rate_line(made["by_node"][name]["confirmed"])] for name in order]
