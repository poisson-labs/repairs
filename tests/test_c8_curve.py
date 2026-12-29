"""The share repaired by each day is Prove's Kaplan-Meier curve on the labeled tally, over the
days a landing has lived (C8.97)."""

from __future__ import annotations

import math
from typing import Any

import pytest

import repairs_report as r


def curve_of(given: Any) -> tuple[dict[str, Any], Any]:
    doc = r.result(given)
    _, overall, _ = r.engine(given, inferred=False)
    tally = overall[("labeled", "all")]
    curve = doc["curve"]
    assert tuple(sorted(curve)) == ("days", "family", "repaired_share")
    assert curve["family"] == "labeled"
    last = min(given.settings.window_days, math.floor(max(tally.days)))
    assert curve["days"] == list(range(last + 1))
    assert all(type(day) is int for day in curve["days"])
    km = r.stats().kaplan_meier(tally.days, tally.observed)
    assert curve["repaired_share"] == [1 - km.at(day) for day in curve["days"]]
    shares = curve["repaired_share"]
    assert all(0 <= x <= 1 for x in shares)
    assert all(a <= b for a, b in zip(shares, shares[1:])), "the share never falls"
    return curve, tally


def test_c8_97_ages_five_twelve_and_a_half_and_forty_five() -> None:
    # Landings aged 45.0, 12.5 and 5.0 days; the middle one repaired at its age.
    end = r.BASE + 100 * r.DAY
    built = [
        r.landing(0, end - 45 * r.DAY, pr=1),
        r.landing(1, end - r.DAY * 12.5, pr=2),
        r.landing(2, end - 5 * r.DAY, pr=3),
    ]
    # The repair of the middle landing is the newest landing; with it the branch has four
    # landings, and the newest has lived 0 days.
    built.append(r.landing(3, end, pr=4, repairs=[2]))
    given = r.inputs(built)
    curve, tally = curve_of(given)
    assert tally.days == (45.0, 12.5, 5.0, 0.0) and tally.observed == (False, True, False, False)
    assert curve["days"] == list(range(31))
    assert curve["repaired_share"][12] == 0.0 and curve["repaired_share"][13] > 0.0
    assert curve["repaired_share"][30] == curve["repaired_share"][13]


def test_c8_97_the_curve_stops_where_the_longest_followed_landing_stops() -> None:
    built = [r.landing(n, r.BASE + n * r.HOUR, pr=n + 1) for n in range(3)]
    built.append(r.landing(3, r.BASE + 2 * r.DAY + 2 * r.HOUR, pr=4))
    curve, tally = curve_of(r.inputs(built))
    assert max(tally.days) == pytest.approx(2 + 2 / 24)
    assert curve["days"] == [0, 1, 2]
    assert curve["repaired_share"] == [0.0, 0.0, 0.0]


def test_c8_97_every_landing_two_days_old() -> None:
    # Every landing but the head is exactly two days old; the head is the run's `as_of`.
    built = [r.landing(n, r.BASE, pr=n + 1) for n in range(4)]
    built.append(r.landing(4, r.BASE + 2 * r.DAY, pr=5))
    curve, _ = curve_of(r.inputs(built))
    assert curve["days"] == [0, 1, 2]


def test_c8_97_one_landing_has_a_curve_of_day_zero() -> None:
    curve, _ = curve_of(r.inputs([r.landing(0, r.BASE, pr=1)]))
    assert curve == {"family": "labeled", "days": [0], "repaired_share": [0.0]}


@pytest.mark.parametrize("window", [5, 30, 45, 90])
def test_c8_97_the_curve_never_runs_past_the_window(window: int) -> None:
    built = [r.landing(n, r.BASE + n * r.DAY, pr=n + 1) for n in range(8)]
    built.append(r.landing(8, r.BASE + 9 * r.DAY, pr=9, repairs=[2, 4, 8]))
    built.append(r.landing(9, r.BASE + 70 * r.DAY, pr=10, repairs=[9]))
    curve, tally = curve_of(r.inputs(built, window=window))
    assert curve["days"] == list(range(min(window, 70) + 1))
    assert curve["repaired_share"][-1] > 0


def test_c8_97_with_no_landing_repaired_every_share_is_zero() -> None:
    built = [r.landing(n, r.BASE + n * r.DAY, pr=n + 1) for n in range(50)]
    curve, _ = curve_of(r.inputs(built))
    assert curve["days"] == list(range(31))
    assert curve["repaired_share"] == [0.0] * 31
    assert all(type(x) is float for x in curve["repaired_share"])


def test_c8_97_the_curve_is_the_labeled_familys_alone() -> None:
    # Reverts and confirmed pairs repair landings here; no labeled repair does.
    built = [r.landing(n, r.BASE + n * r.HOUR, pr=n + 1) for n in range(4)]
    built.append(r.landing(4, r.BASE + r.DAY, pr=5, reverts=[0, 1]))
    built.append(r.landing(5, r.BASE + 40 * r.DAY, pr=6))
    given = r.inputs(built, confirmed=[(4, 2)])
    curve, _ = curve_of(given)
    assert set(curve["repaired_share"]) == {0.0}


def test_c8_97_the_mixed_branch() -> None:
    curve, tally = curve_of(r.mixed_case())
    assert sum(tally.observed) == r.MIXED["labeled"]
    assert curve["days"] == list(range(31)) and curve["repaired_share"][0] == 0.0 and curve["repaired_share"][30] > 0.3


def printed(given: Any) -> list[str]:
    return r.blocks(r.plain(given))["Share repaired by day"]


def test_c8_97_the_report_prints_days_7_14_and_the_window_and_s8() -> None:
    given = r.mixed_case()
    doc = r.result(given)
    lines = printed(given)
    assert lines[-1] == r.sentence(8)
    shares = doc["curve"]["repaired_share"]
    rows = lines[:-1]
    assert len(rows) == 3
    for row, day in zip(rows, (7, 14, 30)):
        assert r.whole_numbers(row) == [day], row
        assert r.share(shares[day]) in row


def test_c8_97_a_window_of_ten_prints_days_7_and_10() -> None:
    built = [r.landing(n, r.BASE + n * r.HOUR, pr=n + 1) for n in range(4)]
    built.append(r.landing(4, r.BASE + r.DAY, pr=5, repairs=[1, 2]))
    built.append(r.landing(5, r.BASE + 40 * r.DAY, pr=6))
    given = r.inputs(built, window=10)
    shares = r.result(given)["curve"]["repaired_share"]
    assert len(shares) == 11
    rows = printed(given)[:-1]
    assert [r.whole_numbers(row) for row in rows] == [[7], [10]]
    assert r.share(shares[7]) in rows[0] and r.share(shares[10]) in rows[1]


def test_c8_97_a_window_of_seven_prints_day_7_once() -> None:
    built = [r.landing(n, r.BASE + n * r.HOUR, pr=n + 1) for n in range(4)]
    built.append(r.landing(4, r.BASE + 40 * r.DAY, pr=5))
    rows = printed(r.inputs(built, window=7))[:-1]
    assert [r.whole_numbers(row) for row in rows] == [[7]]


def test_c8_97_a_curve_of_ten_days_prints_day_7_alone() -> None:
    built = [r.landing(n, r.BASE + n * r.HOUR, pr=n + 1) for n in range(4)]
    built.append(r.landing(4, r.BASE + 10 * r.DAY + 12 * r.HOUR, pr=5))
    given = r.inputs(built)
    assert r.result(given)["curve"]["days"] == list(range(11))
    rows = printed(given)[:-1]
    assert [r.whole_numbers(row) for row in rows] == [[7]]


def test_c8_97_a_curve_shorter_than_a_week_prints_its_last_day_alone() -> None:
    built = [r.landing(n, r.BASE, pr=n + 1) for n in range(3)]
    built.append(r.landing(3, r.BASE + 2 * r.DAY, pr=4, repairs=[1]))
    given = r.inputs(built)
    shares = r.result(given)["curve"]["repaired_share"]
    lines = printed(given)
    assert lines[-1] == r.sentence(8)
    assert [r.whole_numbers(row) for row in lines[:-1]] == [[2]]
    assert r.share(shares[2]) in lines[0]


NO_DAY = "No change has gone a whole day without a repair yet, so there is no share."


def test_c8_153_until_a_landing_goes_a_day_without_a_repair_there_is_a_sentence_and_no_share() -> None:
    # A change repaired two hours after it: the report must not say 0.0% beside that repair. The
    # curve reaches day 1 once the repair itself, unrepaired, is a day old: at 26 hours.
    for age, there in ((23, True), (25, True), (26, False)):
        given = r.inputs([r.landing(0, r.BASE, pr=1), r.landing(1, r.BASE + 2 * r.HOUR, pr=2, repairs=[1]), r.landing(2, r.BASE + age * r.HOUR, pr=3)])
        curve = r.result(given)["curve"]
        assert curve["days"] == ([0] if there else [0, 1]) and curve["repaired_share"][0] == 0.0, "the document's curve is what it was"
        lines = printed(given)
        if there:
            assert lines == [NO_DAY]
        else:
            assert [r.whole_numbers(row) for row in lines[:-1]] == [[1]] and lines[-1] == r.sentence(8) and NO_DAY not in lines
            assert r.share(curve["repaired_share"][1]) in lines[0] and curve["repaired_share"][1] > 0


def test_c8_153_the_sentence_is_true_of_old_changes_each_repaired_within_hours() -> None:
    # The oldest change is four and a half days old, so nothing may say that none is a day old.
    given = r.inputs([r.landing(n, r.BASE + n * 12 * r.HOUR, pr=n + 1, repairs=[n] if n else []) for n in range(10)])
    assert r.result(given)["curve"]["days"] == [0]
    assert printed(given) == [NO_DAY] and "day old" not in NO_DAY


def test_c8_153_a_run_that_gives_no_labeled_number_says_only_that() -> None:
    given = r.offline(r.inputs([r.landing(0, r.BASE, pr=1)]))
    assert printed(given) == [r.sentence(2)]
