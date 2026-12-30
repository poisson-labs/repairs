"""The page's first section says how many changes needed a repair, for the latest results line and no
other: one paragraph, the report's own sentence to the letter in every state a line can be in."""

from __future__ import annotations

import re
from typing import Any

import pytest

import repairs_counted as counted
import repairs_dashboard as db
import repairs_report as r

STATES = counted.STATES


def other(state: counted.State) -> counted.State:
    """Another state in every way a page could mix up: what was read, the count, the changes old
    enough and the window."""
    source = counted.OFFLINE if state.source == counted.READ else counted.READ
    return counted.State(source, 5, 77, 60, "")


def alone(state: counted.State) -> list[dict[str, Any]]:
    return [counted.line(state, 1)]


def after_another(state: counted.State) -> list[dict[str, Any]]:
    return [counted.line(other(state), 0), counted.line(state, 1)]


def after_one_of_a_later_time(state: counted.State) -> list[dict[str, Any]]:
    # The latest line is the file's last, whatever the times: a rewritten history appends an earlier one.
    return [counted.line(other(state), 9), counted.line(state, 1)]


def after_one_without_the_count(state: counted.State) -> list[dict[str, Any]]:
    return [counted.older(counted.line(other(state), 0)), counted.line(state, 1)]


def before_one_of_another_branch(state: counted.State) -> list[dict[str, Any]]:
    return [counted.line(state, 1), counted.line(other(state), 2, branch="next")]


SERIES = (alone, after_another, after_one_of_a_later_time, after_one_without_the_count, before_one_of_another_branch)


@pytest.mark.parametrize("series", SERIES, ids=lambda one: one.__name__.replace("_", " "))
@pytest.mark.parametrize("state", STATES, ids=str)
def test_the_section_is_the_sentence_of_the_latest_lines_state_to_the_letter(state: counted.State, series: Any) -> None:
    page = db.page(series(state), branch="main")
    assert counted.shown(page) == state.text
    assert page.seen().count(state.text) == 1 and "At least 0" not in page.seen()


@pytest.mark.parametrize("state", STATES, ids=str)
def test_the_page_of_a_run_says_what_its_report_says(state: counted.State) -> None:
    made = r.run(counted.branch(state))
    page = db.page(made.line + "\n")
    assert counted.shown(page) == state.text
    assert counted.said(r.rp().render(made)) == [state.text]


def test_two_lines_with_two_numbers_give_the_last_ones_in_either_order() -> None:
    two, three = counted.State(counted.READ, 2, 90, 30, ""), counted.State(counted.READ, 3, 230, 45, "")
    first, last = counted.line(two, 0), counted.line(three, 1)
    assert counted.shown(db.page([first, last])).startswith("At least 3 of the 230 changes at least 45 days old needed a repair within 45 days.")
    assert counted.shown(db.page([last, first])).startswith("At least 2 of the 90 changes at least 30 days old needed a repair within 30 days.")


def test_it_is_the_first_section_on_every_page() -> None:
    pages = [db.page([db.line(0)]), db.page([db.rich(0), db.rich(1)]), db.page([db.not_read(db.rich(0))]), db.page([db.rich(0)], by_model=db.by_model(), cost=db.cost())]
    for page in pages:
        assert page.sections()[:2] == [(counted.SECTION, "Changes that needed a repair"), ("labeled", "Labeled repairs")]
        assert page.ids().count(counted.SECTION) == 1
        assert re.search(r'</header>\s*<main>\s*<section id="any-repair">', page.raw)


# --- a latest line that does not hold the count --------------------------------------------------------


@pytest.mark.parametrize("state", STATES, ids=str)
def test_a_latest_line_without_the_count_says_so_and_nothing_else(state: counted.State) -> None:
    old = counted.older(counted.line(state, 1))
    for lines in ([old], [counted.line(state, 0), old], [counted.line(other(state), 0), old], [counted.line(other(state), 9), old]):
        page = db.page(lines)
        assert counted.shown(page) == "This number is not in the latest results line: an earlier poisson-repairs wrote it."
        assert page.ids()[0] == counted.SECTION


def test_a_line_that_holds_it_after_one_that_does_not_gives_its_own_number() -> None:
    state = counted.State(counted.READ, 3, 230, 30, "")
    page = db.page([counted.older(counted.line(state, 0)), counted.line(state, 1)])
    assert counted.shown(page).startswith("At least 3 of the 230 changes") and counted.ABSENT not in page.seen()
