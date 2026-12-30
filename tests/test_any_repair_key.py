"""The results line's key for the count, `any_repair`: on every run, held by the schema file to its one
number, and held by the page to the counts that stand beside it in the line."""

from __future__ import annotations

import copy
from typing import Any

import pytest

import repairs_action as a
import repairs_counted as counted
import repairs_dashboard as db
import repairs_report as r
import test_c8_result_document as documents

KINDS = ("labeled", "revert", "confirmed")


# --- the line a run writes -----------------------------------------------------------------------------


@pytest.mark.parametrize("case", sorted(documents.RUNS))
def test_every_run_writes_it_offline_too(case: str) -> None:
    doc = r.document(documents.made(case))
    assert list(doc["any_repair"]) == ["known"] and type(doc["any_repair"]["known"]) is int
    each = [doc[name]["repaired_in_window"] if doc[name] is not None else 0 for name in KINDS]
    assert max(each) <= doc["any_repair"]["known"] <= min(sum(each), doc["landings"]["matured"])
    assert a.valid(doc) == []


@pytest.mark.parametrize("state", counted.STATES, ids=str)
def test_every_state_writes_a_number_and_never_a_null(state: counted.State) -> None:
    doc = r.result(counted.branch(state))
    assert doc["any_repair"] == {"known": state.known} and type(doc["any_repair"]["known"]) is int
    assert a.valid(doc) == []


# --- the schema file -----------------------------------------------------------------------------------


def test_the_schema_requires_the_key_and_its_one_number_and_allows_no_other() -> None:
    schema = a.schema()
    rule = schema["properties"]["any_repair"]
    while "$ref" in rule:
        rule = schema["$defs"][rule["$ref"].removeprefix("#/$defs/")]
    assert "any_repair" in schema["required"]
    assert rule["type"] == "object" and list(rule["properties"]) == ["known"] == rule["required"] and rule["additionalProperties"] is False


def test_the_schema_refuses_one_missing_one_more_and_one_of_another_kind() -> None:
    doc = r.result(r.mixed_case())
    assert a.valid(doc) == [] and a.valid({**doc, "any_repair": {"known": 0}}) == []
    assert a.valid(counted.older(doc)) != [], "a line without the key"
    for value in ({}, {"known": 13, "rate": None}, {"known": 13, "of": 25}, {"count": 13}, None, 13, "13", [], [13], True):
        assert a.valid({**doc, "any_repair": value}) != [], value
    for number in ("13", None, True, 13.5, -1, [13], {}):
        assert a.valid({**doc, "any_repair": {"known": number}}) != [], number


# --- what the page takes and refuses ------------------------------------------------------------------


def held(known: Any, each: tuple[int | None, int, int], matured: int, *, place: int = 0) -> dict[str, Any]:
    """A line with these counts of each kind, `None` for a labeled one that is withheld."""
    made = db.line(place, landings={"all": 120, "matured": matured, "with_pr": 90, "oldest": db.stamp(db.BASE)})
    for name, count in zip(KINDS, each):
        made[name]["repaired_in_window"] = count
    if each[0] is None:
        made["labeled"] = db.line(place)["labeled"]
        made = db.not_read(made)
    made["any_repair"] = {"known": known}
    return made


#: Each kind's count, the changes old enough, and the lowest and the highest number that agree with them.
BOUNDS = {
    "a Repairs line shows the most": ((5, 2, 1), 40, 5, 8),
    "a revert shows the most": ((2, 5, 1), 40, 5, 8),
    "a confirmed pair shows the most": ((1, 2, 5), 40, 5, 8),
    "fewer changes are old enough than the kinds add up to": ((5, 4, 3), 7, 5, 7),
    "one kind alone": ((0, 4, 0), 40, 4, 4),
    "none of any kind": ((0, 0, 0), 40, 0, 0),
    "nothing old enough": ((0, 0, 0), 0, 0, 0),
    "Repairs lines not read": ((None, 3, 2), 40, 3, 5),
    "Repairs lines not read, a confirmed pair shows the most": ((None, 1, 4), 40, 4, 5),
    "Repairs lines not read, few old enough": ((None, 3, 3), 4, 3, 4),
    "Repairs lines not read, none of any kind": ((None, 0, 0), 40, 0, 0),
}


@pytest.mark.parametrize("case", BOUNDS)
def test_the_page_takes_every_number_that_agrees_with_the_line_and_refuses_the_next_ones(case: str) -> None:
    each, matured, lowest, highest = BOUNDS[case]
    for known in range(lowest, highest + 1):
        assert db.page([held(known, each, matured)]).ids()[0] == counted.SECTION, known
    for known in (lowest - 1, highest + 1, highest + 100):
        db.refuses_line([held(known, each, matured)], 1)
        db.refuses_line([held(lowest, each, matured), held(known, each, matured, place=1)], 2)


@pytest.mark.parametrize("case", ["a Repairs line shows the most", "Repairs lines not read"])
def test_a_branch_whose_pull_requests_were_read_and_none_found_is_held_too(case: str) -> None:
    each, matured, lowest, highest = BOUNDS[case]
    if each[0] is not None:
        each, lowest, highest = (None, each[1], each[2]), 2, 3

    def none_found(known: int) -> dict[str, Any]:
        made = held(known, each, matured)
        made["github"], made["landings"]["with_pr"] = "read", 0
        return made

    for known in range(lowest, highest + 1):
        assert db.page([none_found(known)]).ids()[0] == counted.SECTION
    for known in (lowest - 1, highest + 1):
        db.refuses_line([none_found(known)], 1)


def test_a_line_of_another_branch_is_held_as_well() -> None:
    wrong = held(9, (5, 2, 1), 40)
    wrong["branch"] = "next"
    db.refuses_line([db.line(0), wrong], 2, repo="acme/shop", branch="main")


@pytest.mark.parametrize("value", [None, True, "1", 1.0, [1], {}, {"known": 1}], ids=repr)
def test_a_number_of_another_kind_refuses_the_line(value: Any) -> None:
    # 1 itself agrees with this line, so only the kind of value is wrong.
    assert db.page([held(1, (1, 1, 0), 40)]).ids()[0] == counted.SECTION
    db.refuses_line([held(value, (1, 1, 0), 40)], 1)


@pytest.mark.parametrize("value", [None, 1, "1", True, [], [1], {}, {"count": 1}], ids=repr)
def test_a_key_that_is_not_an_object_with_the_number_refuses_the_line(value: Any) -> None:
    made = held(1, (1, 1, 0), 40)
    made["any_repair"] = value
    db.refuses_line([db.line(0), made], 2)


def test_an_unknown_key_beside_the_number_is_passed_over() -> None:
    made = held(6, (5, 2, 1), 40)
    more = copy.deepcopy(made)
    more["any_repair"] |= {"rate": None, "since": "2026-01-01", "by_class": {"product": 2}}
    assert db.html_of([more]) == db.html_of([made])
