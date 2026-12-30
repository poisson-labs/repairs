"""A results line holds the time of the oldest landing, and while none has matured the page says
from it the day the first rate can come. A line that has no such time draws the page it always
drew (C8.162)."""

from __future__ import annotations

import re
from typing import Any

import pytest

import repairs_action as a
import repairs_dashboard as db
import repairs_report as r


def told(day: str, window: int = 30) -> str:
    return f"First rate: {day} at the earliest, with a change merged once the oldest is {window} days old."


def young(place: int = 0, *, oldest: Any = "2026-10-20T08:00:00Z", window: int = 30) -> dict[str, Any]:
    """A line on which no landing has matured: every rate null."""
    made = db.line(place, window_days=window, landings={"all": 4, "matured": 0, "with_pr": 3, "oldest": oldest})
    made["any_repair"] = {"known": 0}
    for name in db.FAMILIES:
        made[name]["rate"], made[name]["repaired_in_window"] = None, 0
    for pair in made["by_class"].values():
        pair.update(dict.fromkeys(pair))
    made["periods"][0]["rate"] = None
    return made


# --- the line ------------------------------------------------------------------------------------------


def test_c8_162_the_line_holds_the_time_of_the_oldest_landing() -> None:
    assert r.result(r.young_case())["landings"]["oldest"] == "2024-03-01T00:00:00Z"
    assert r.result(r.mixed_case())["landings"]["oldest"] == "2024-03-01T00:00:00Z"
    # It is there whatever was read, and is the earliest time, not the first landing's on the branch.
    assert r.result(r.offline(r.young_case()))["landings"]["oldest"] == "2024-03-01T00:00:00Z"
    built = [r.landing(0, r.BASE + 6 * r.HOUR, pr=1), r.landing(1, r.BASE - r.HOUR, pr=2), r.landing(2, r.BASE + r.DAY, pr=3)]
    doc = r.result(r.inputs(built))
    assert doc["landings"]["oldest"] == "2024-02-29T23:00:00Z" and doc["as_of"] == "2024-03-02T00:00:00Z"
    assert a.valid(doc) == []


# --- the page ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("window, day", ((30, "2024-03-31"), (45, "2024-04-15"), (4, "2024-03-05")))
def test_c8_162_the_page_of_a_young_branch_says_the_day_the_report_says(window: int, day: str) -> None:
    for given in (r.young_case(window=window), r.offline(r.young_case(window=window))):
        made = r.run(given)
        assert told(day, window) in r.rp().render(made)
        page = db.page(made.line + "\n")
        assert page.raw.count("First rate") == 1 and told(day, window) in page.seen()


def test_c8_162_it_stands_once_under_the_table_of_facts() -> None:
    page = db.page([young()])
    assert page.header.tags() == ["h1", "table", "p"]
    assert page.header.kids[2].text == told("2026-11-19") and page.header.kids[2].attrs == []
    assert page.raw.count("First rate") == 1
    private = db.page([young()], by_model=db.by_model())
    assert private.header.tags() == ["p", "h1", "table", "p"]


def test_c8_162_the_day_is_the_utc_day_the_oldest_landing_is_as_old_as_the_window() -> None:
    for oldest, day in (
        ("2026-10-20T00:00:00Z", "2026-11-19"), ("2026-10-20T23:59:59Z", "2026-11-19"), ("2026-10-20T23:59:59.999999Z", "2026-11-19"),
        ("2026-10-21T00:00:00Z", "2026-11-20"), ("2026-12-15T12:00:00Z", "2027-01-14"),
    ):
        assert told(day) in db.html_of([young(oldest=oldest)]), oldest


def test_c8_162_a_page_with_a_matured_landing_does_not_say_it() -> None:
    assert "First rate" not in db.html_of([db.rich(0)]) and "First rate" not in db.html_of([db.line(0)])
    # The latest line decides, whatever the earlier ones were.
    assert "First rate" not in db.html_of([young(0), db.line(1)])
    assert told("2026-11-19") in db.html_of([db.line(0), young(1)])


def test_c8_162_a_line_with_no_such_time_gives_the_page_without_the_sentence_and_no_other_change() -> None:
    held = young()
    old = db.drop(young(), "landings.oldest")
    page, before = db.html_of([held]), db.html_of([old])
    assert "First rate" not in before
    assert page.replace(f"<p>{told('2026-11-19')}</p>\n", "") == before
    # Beside lines that hold it, too.
    assert db.html_of([old, held]).replace(f"<p>{told('2026-11-19')}</p>\n", "") == db.html_of([db.drop(young(0), "landings.oldest"), old])


def test_c8_162_a_day_past_the_last_year_there_is_is_left_out() -> None:
    page = db.page([young(oldest="9999-12-20T00:00:00Z")])
    assert "First rate" not in page.raw and page.header.tags() == ["h1", "table"]


@pytest.mark.parametrize("value", (None, "", "2026-10-20", "2026-10-20T08:00:00", "2026-10-20T08:00:00+00:00", "2026-10-20T08:00:00.1234567Z", "2026-02-30T08:00:00Z", 5, True, []))
def test_c8_162_a_time_in_another_form_refuses_the_line(value: Any) -> None:
    db.refuses_line([db.line(0), db.put(db.line(1), "landings.oldest", value)], 2)


def test_c8_162_the_page_says_the_day_as_the_report_words_it() -> None:
    # One sentence in two places: the report's own, day for day.
    made = r.run(r.young_case())
    first = [line for line in r.blocks(r.rp().render(made))["Repairs report"] if line.startswith("First rate")]
    assert re.findall(r"<p>(First rate[^<]*)</p>", db.html_of(made.line + "\n")) == first and len(first) == 1
