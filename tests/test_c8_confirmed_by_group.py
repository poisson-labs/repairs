"""The rate by class and by part of the system is given for confirmed links too, beside labeled
repairs and reverts: in the report, in the results line and on the page. A line with no such rate
says that it has none, and never a zero (C8.167)."""

from __future__ import annotations

from typing import Any

import pytest

import repairs_action as a
import repairs_dashboard as db
import repairs_report as r

NOT_THERE = "not in this line"


def old(made: dict[str, Any]) -> dict[str, Any]:
    """The line as it was written before it held the confirmed rate of a class or a part."""
    for group in (made["by_class"], made["by_node"] or {}):
        for pair in group.values():
            del pair["confirmed"]
    return made


def test_c8_167_the_line_holds_the_confirmed_rate_of_each_class_and_each_part() -> None:
    doc = r.result(r.mixed_case())
    # The one confirmed pair repaired landing 0: product, on the part `pricing`.
    assert {cls: rates["confirmed"]["k"] for cls, rates in doc["by_class"].items()} == {"product": 1, "tests_ci": 0, "docs": 0}
    assert {node: rates["confirmed"]["k"] for node, rates in doc["by_node"].items()} == {"agent": 0, "pricing": 1, "(none)": 0}
    assert doc["by_node"]["pricing"]["confirmed"] == r.rate(1, 9)
    assert a.valid(doc) == []


def test_c8_167_the_report_gives_it_after_the_reverts_of_each_group() -> None:
    given = r.mixed_case()
    doc, found = r.result(given), r.blocks(r.plain(given))
    for heading, key in (("By class", "by_class"), ("By part of the system", "by_node")):
        lines = found[heading]
        assert [line.partition(":")[0] for line in lines] == [f"{group}, {name}" for group in dict.fromkeys(line.partition(",")[0] for line in lines) for name in ("labeled", "reverts", "confirmed")]
        for group, rates in doc[key].items():
            assert f"{group}, confirmed: {r.rate_line(rates['confirmed']['k'], rates['confirmed']['n'])}" in lines
    young = r.blocks(r.plain(r.young_case()))["By class"]
    assert f"product, confirmed: {r.sentence(1)}" in young


def test_c8_167_the_page_gives_it_in_a_column_of_its_own() -> None:
    made = db.rich(0)
    page = db.page([made])
    for section, key, first in (("by-class", "by_class", "Class"), ("by-node", "by_node", "Part of the system")):
        table = page.table(section)
        assert table.head == [first, "Labeled", "Reverts", "Confirmed"]
        assert {row[first]: row["Confirmed"] for row in table.records()} == {name: db.rate_line(rates["confirmed"]) for name, rates in made[key].items()}
    # Read without GitHub, the confirmed rate is there and the labeled one is not.
    table = db.page([db.not_read(db.rich(0))]).table("by-class")
    assert set(table.column("Labeled")) == {"not read"} and "%" in table.column("Confirmed")[0]


def test_c8_167_a_line_without_it_says_so_in_each_cell_and_draws_no_zero() -> None:
    page = db.page([old(db.rich(0))])
    for section in ("by-class", "by-node"):
        table = page.table(section)
        assert table.column("Confirmed") == [NOT_THERE] * 3
        assert all("%" in cell for name in ("Labeled", "Reverts") for cell in table.column(name))
    # A rate of no matured landing is a different thing, and says so.
    made = db.rich(0)
    made["by_class"]["docs"]["confirmed"] = None
    assert db.page([made]).table("by-class").column("Confirmed")[2] == "no matured landing"


def test_c8_167_the_latest_line_decides_beside_lines_of_the_other_kind() -> None:
    assert NOT_THERE not in db.html_of([old(db.rich(0)), db.rich(1)])
    assert NOT_THERE in db.html_of([db.rich(0), old(db.rich(1))])


@pytest.mark.parametrize("path", ("by_class.product.confirmed", "by_node.cart.confirmed"))
@pytest.mark.parametrize("value", (0, 0.1, [], {}, "0.0%", {"k": 1, "n": 0, "share": 0.0, "lo": 0.0, "hi": 1.0, "level": 0.95, "method": "wilson"}))
def test_c8_167_a_rate_in_another_form_refuses_the_line(path: str, value: Any) -> None:
    db.refuses_line([db.rich(0), db.put(db.rich(1), path, value)], 2)
