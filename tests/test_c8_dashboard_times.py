"""The times the dashboard reads, and the bounds the result schema states: a time has no
fraction of a second or one of 1 to 6 digits, as the schema and the report's own reader allow;
the schema holds the window, the fewest lines and the count of landings to the ranges the
dashboard holds a line to."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

import repairs_action as a
import repairs_dashboard as db
import repairs_report as r

FRACTIONS = {
    "1": 100000, "12": 120000, "123": 123000, "1234": 123400, "12345": 123450, "123456": 123456, "000001": 1, "5": 500000, "0": 0,
}


@pytest.mark.parametrize("digits", sorted(FRACTIONS))
def test_a_time_with_one_to_six_fractional_digits_is_read_as_that_fraction_of_a_second(digits: str) -> None:
    at = f"2026-12-10T08:09:10.{digits}Z"
    made = db.line(0, as_of=at)
    assert a.valid(made) == [], "the schema takes the time"
    assert list(db.load([made]).lines) == [made]
    assert db.dash()._instant(at) == dt.datetime(2026, 12, 10, 8, 9, 10, FRACTIONS[digits], tzinfo=dt.timezone.utc)
    assert db.page([made]).fact("As of") == at


def test_lines_are_ordered_by_the_instant_whatever_the_number_of_digits() -> None:
    times = ["2026-12-10T08:09:10Z", "2026-12-10T08:09:10.05Z", "2026-12-10T08:09:10.1Z", "2026-12-10T08:09:10.123456Z", "2026-12-10T08:09:10.5Z"]
    lines = [db.line(place, as_of=at) for place, at in enumerate(times)]
    page = db.page(list(reversed(lines)))
    # The latest line is the last in the file; the span of the lines is by instant, not by text.
    assert page.fact("As of") == times[0]
    assert page.fact("Results lines") == f"5, as of {times[0]} to {times[-1]}"


@pytest.mark.parametrize("at", ["2026-12-10T08:09:10.Z", "2026-12-10T08:09:10.1234567Z", "2026-12-10T08:09:10,5Z", "2026-12-10T08:09:10.5", "2026-12-10T08:09:10.5+00:00"])
def test_a_time_outside_the_form_is_refused_by_the_dashboard_and_by_the_schema(at: str) -> None:
    made = db.line(0, as_of=at)
    assert a.valid(made) != []
    assert db.refusal(lambda: db.load([made]))[0] == "results"


def test_a_comparisons_time_may_carry_a_fraction_too() -> None:
    made = db.rich(0)
    made["comparisons"][0]["at"] = made["periods"][1]["from"] = made["periods"][0]["to"] = "2026-12-01T00:00:00.25Z"
    assert a.valid(made) == [] and list(db.load([made]).lines) == [made]
    assert r.rp().report(_inputs(), inferred=False, earlier=db.dumps(made) + "\n") is not None


def _inputs() -> Any:
    return r.young_case()


BOUNDS = [
    ("window_days", 0, False), ("window_days", 1, True), ("window_days", 3650, True), ("window_days", 3651, False),
    ("min_lines", 0, False), ("min_lines", 1, True), ("min_lines", 1_000_000, True), ("min_lines", 1_000_001, False),
    ("landings.all", 0, False), ("landings.all", 1, True),
]


@pytest.mark.parametrize("path, value, taken", BOUNDS, ids=[f"{path} {value}" for path, value, _ in BOUNDS])
def test_the_schema_and_the_dashboard_hold_the_same_bounds(path: str, value: int, taken: bool) -> None:
    made = db.put(db.line(0), path, value)
    if path == "landings.all":
        made = db.put(made, "landings.matured", 0)
        made["any_repair"]["known"] = 0
        for name in db.FAMILIES:
            made[name]["repaired_in_window"] = 0
    assert (a.valid(made) == []) is taken
    if taken:
        assert list(db.load([made]).lines) == [made]
    else:
        assert db.refusal(lambda: db.load([made]))[0] == "results"


INFERRED_SHAPES = {
    "on with no rate": {"on": True},
    "off with a null low": {"on": False, "low": None},
}


@pytest.mark.parametrize("name", sorted(INFERRED_SHAPES))
def test_the_schema_lists_inferreds_keys_and_the_dashboard_holds_the_two_shapes(name: str) -> None:
    # The schema's keywords cannot say "these three keys come together"; the reader of a line does.
    made = db.put(db.put(db.line(0), "inferred", INFERRED_SHAPES[name]), "escapes.inferred", db.escapes() if INFERRED_SHAPES[name]["on"] else None)
    assert a.valid(made) == []
    if INFERRED_SHAPES[name]["on"]:
        assert db.refusal(lambda: db.load([made]))[0] == "results"
    assert a.valid(db.put(db.line(0), "inferred", {"on": False, "more": 1})) != []
