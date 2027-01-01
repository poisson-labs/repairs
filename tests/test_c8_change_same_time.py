"""A process change of an earlier results line is the same change when its name is the same and its
time is the same instant, however the line writes that time."""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

import pytest

import repairs_report as r

NAME = "review at merge"


def branch(count: int, at: dt.datetime) -> Any:
    return r.inputs([r.landing(n, r.BASE + n * r.DAY, pr=n + 1) for n in range(count)], changes=[r.change(NAME, at)])


def earlier(at: dt.datetime, text: str) -> str:
    """A line of four days in, with the change's time written as `text`."""
    line = json.loads(r.run(branch(4, at), earlier="").line)
    line["comparisons"][0]["at"] = text
    return json.dumps(line, sort_keys=True) + "\n"


def seen(at: dt.datetime, text: str) -> tuple[str, bool]:
    item, = json.loads(r.run(branch(13, at), earlier=earlier(at, text)).line)["comparisons"]
    return item["first_seen"], item["hindsight"]


FIRST, NOW = r.stamp(r.BASE + 3 * r.DAY), r.stamp(r.BASE + 12 * r.DAY)
WHOLE = (r.BASE + 10 * r.DAY).replace(microsecond=0)


def spelled(at: dt.datetime, fraction: str) -> str:
    return at.strftime("%Y-%m-%dT%H:%M:%S") + fraction + "Z"


@pytest.mark.parametrize("fraction", ["", ".0", ".000", ".000000"])
def test_a_whole_second_is_the_same_time_with_and_without_a_fraction(fraction: str) -> None:
    assert seen(WHOLE, spelled(WHOLE, fraction)) == (FIRST, False)


@pytest.mark.parametrize("fraction", [".5", ".50", ".500", ".500000"])
def test_half_a_second_is_the_same_time_in_every_spelling(fraction: str) -> None:
    half = WHOLE.replace(microsecond=500_000)
    assert seen(half, spelled(half, fraction)) == (FIRST, False)


@pytest.mark.parametrize("fraction", ["", ".05", ".050000", ".000005", ".51"])
def test_another_fraction_is_another_time(fraction: str) -> None:
    half = WHOLE.replace(microsecond=500_000)
    assert seen(half, spelled(half, fraction)) == (NOW, True), "the change was first seen in this run"
