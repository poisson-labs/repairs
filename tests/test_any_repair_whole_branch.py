"""The count is of the whole branch as it stands at its head: a repair that an earlier results line
already listed is still in it, and a pair that nobody confirmed, or that is not committed yet, is not."""

from __future__ import annotations

import pytest

import repairs_counted as counted
import repairs_report as r
from test_any_repair_count import KINDS, days, known

ONE_OF_THREE = (
    "At least 1 of the 3 changes at least 30 days old needed a repair within 30 days. Each is counted once, "
    "whether a Repairs line, a revert or a confirmed pair shows it, and the count is only as complete as the team's records."
)
NONE_OF_TWO = "No repair within 30 days is on record for the 2 changes at least 30 days old. That is only as complete as the team's records."


@pytest.mark.parametrize("kind", KINDS)
def test_a_repair_that_an_earlier_results_line_listed_still_counts(kind: str) -> None:
    links = [(1, 0, kind)]
    earlier = r.run(days(0, 1, links=links, end=50), earlier="").line + "\n"
    given = days(0, 1, 50, links=links)
    doc = r.result(given, earlier=earlier)
    assert doc["new_links"] == [], "the earlier line listed the repair"
    assert doc["landings"]["matured"] == 3 and doc["any_repair"] == {"known": 1}
    assert counted.said(r.plain(given, earlier=earlier)) == [ONE_OF_THREE]


def test_a_suggested_pair_that_nobody_confirmed_does_not_count() -> None:
    given = days(0, 1, suggestions=[(1, 0)])
    assert known(given) == 0
    text = r.plain(given)
    assert counted.said(text) == [NONE_OF_TWO]
    assert len(r.blocks(text)["Suggested, not counted"]) == 1, "the report does list the pair"
    # Beside a change that counts it adds nothing, and once it is confirmed it is one change.
    assert known(days(0, 1, 2, links=[(1, 0, "revert")], suggestions=[(2, 1), (2, 0)])) == 1
    assert known(days(0, 1, links=[(1, 0, "confirmed")], suggestions=[(1, 0)])) == 1


def test_a_confirmed_pair_that_is_not_committed_yet_does_not_count() -> None:
    from poisson_repairs.report._records import keep_waiting

    given = days(0, 1)
    keep_waiting(given, 1)
    text = r.plain(given)
    assert any(line.startswith("Waiting: 1 pair ") for line in r.blocks(text)["Confirmed links"])
    assert known(given) == 0 and counted.said(text) == [NONE_OF_TWO]
