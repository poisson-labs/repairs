"""How many of the changes old enough to count needed a repair within the window, by a Repairs
line, a revert or a confirmed pair: each change once, the window's last day inside it, and no pair
guessed from code."""

from __future__ import annotations

import dataclasses
import datetime as dt
import random
from typing import Any, Iterable, Sequence

import pytest
from poisson_graph import defects as d

import repairs_counted as counted
import repairs_report as r

KINDS = ("labeled", "revert", "confirmed")
SECOND = dt.timedelta(seconds=1)


def known(given: Any, *, inferred: bool = False) -> int:
    value = r.result(given, inferred=inferred)["any_repair"]["known"]
    assert type(value) is int
    return value


def apart(given: Any) -> tuple[int | None, ...]:
    """Each kind's own count of changes repaired within the window; None where it is withheld."""
    doc = r.result(given)
    return tuple(None if doc[name] is None else doc[name]["repaired_in_window"] for name in KINDS)


def days(*at: float, links: Iterable[tuple[int, int, str]] = (), end: float | None = 90, **more: Any) -> Any:
    """Landings at these days, and one more at day `end`. Each link is (repairing, repaired, kind)."""
    times = [*at, *([] if end is None else [end])]
    named: dict[str, dict[int, list[int]]] = {"labeled": {}, "revert": {}}
    confirmed = []
    for repairing, repaired, kind in links:
        if kind == "confirmed":
            confirmed.append((repairing, repaired))
        else:
            named[kind].setdefault(repairing, []).append(repaired)
    built = [
        r.landing(n, r.BASE + time * r.DAY, pr=n + 1, repairs=[t + 1 for t in named["labeled"].get(n, [])], reverts=named["revert"].get(n, []))
        for n, time in enumerate(times)
    ]
    return r.inputs(built, confirmed=confirmed, **more)


# --- each change once ----------------------------------------------------------------------------------


@pytest.mark.parametrize("kinds", [("labeled", "confirmed"), ("revert", "confirmed"), ("labeled", "revert"), KINDS], ids=" and ".join)
def test_one_pair_shown_by_several_kinds_of_evidence_is_one_change(kinds: tuple[str, ...]) -> None:
    given = days(0, 1, links=[(1, 0, kind) for kind in kinds])
    assert apart(given) == tuple(int(kind in kinds) for kind in KINDS)
    assert known(given) == 1


def test_a_change_reverted_by_one_landing_and_confirmed_against_another_is_one_change() -> None:
    given = days(0, 1, 2, links=[(1, 0, "revert"), (2, 0, "confirmed")])
    assert apart(given) == (0, 1, 1) and known(given) == 1


def test_a_change_repaired_twice_by_one_kind_is_one_change_and_a_repair_of_two_is_two() -> None:
    assert known(days(0, 1, 2, links=[(1, 0, "labeled"), (2, 0, "labeled")])) == 1
    assert known(days(0, 1, 2, links=[(2, 0, "labeled"), (2, 1, "labeled")])) == 2


def test_changes_each_shown_by_another_kind_are_all_counted() -> None:
    # Three kinds, one change each: the largest of the three counts is 1.
    given = days(0, 1, 2, 3, links=[(3, 0, "labeled"), (3, 1, "revert"), (3, 2, "confirmed")])
    assert apart(given) == (1, 1, 1) and known(given) == 3


def test_some_changes_shown_twice_and_some_once_are_neither_the_sum_nor_the_largest() -> None:
    # Changes 0 and 1 on two kinds, 2 and 3 on one each.
    given = days(0, 1, 2, 3, 4, links=[(4, 0, "labeled"), (4, 0, "revert"), (4, 1, "revert"), (4, 1, "confirmed"), (4, 2, "labeled"), (4, 3, "confirmed")])
    assert apart(given) == (2, 2, 2) and known(given) == 4
    # The mixed branch: ten by a Repairs line, one of them confirmed too, and three reverts.
    assert apart(r.mixed_case()) == (10, 3, 1) and known(r.mixed_case()) == 13


def test_a_revert_that_is_itself_reverted_counts_both() -> None:
    given = days(0, 1, 2, links=[(1, 0, "revert"), (2, 1, "revert")])
    assert apart(given) == (0, 2, 0) and known(given) == 2


# --- the window's end ----------------------------------------------------------------------------------


@pytest.mark.parametrize("window", [30, 7, 1])
@pytest.mark.parametrize("kind", KINDS)
def test_the_last_day_of_the_window_is_inside_it_and_a_second_more_is_not(kind: str, window: int) -> None:
    second = 1 / 86400
    assert known(days(0, window, links=[(1, 0, kind)], window=window)) == 1
    assert known(days(0, window - second, links=[(1, 0, kind)], window=window)) == 1
    assert known(days(0, window + second, links=[(1, 0, kind)], window=window)) == 0


@pytest.mark.parametrize("late", KINDS)
@pytest.mark.parametrize("early", KINDS)
def test_a_change_repaired_inside_the_window_and_again_after_it_counts(early: str, late: str) -> None:
    assert known(days(0, 10, 40, links=[(1, 0, early), (2, 0, late)])) == 1


@pytest.mark.parametrize("second", KINDS)
@pytest.mark.parametrize("first", KINDS)
def test_a_change_repaired_only_after_the_window_does_not_count(first: str, second: str) -> None:
    given = days(0, 40, 45, links=[(1, 0, first), (2, 0, second)])
    assert known(given) == 0
    # The report does list those repairs: they are late, not unseen.
    assert len(r.result(given)["new_links"]) == 2


@pytest.mark.parametrize("window", [30, 7, 1])
@pytest.mark.parametrize("kind", KINDS)
def test_a_change_counts_from_the_very_second_it_is_as_old_as_the_window(kind: str, window: int) -> None:
    def at(age: dt.timedelta) -> tuple[int, int]:
        end = age / r.DAY
        built = days(0, 0.5, links=[(1, 0, kind)], end=end, window=window)
        doc = r.result(built)
        return doc["landings"]["matured"], doc["any_repair"]["known"]

    assert at(window * r.DAY - SECOND) == (0, 0), "a second short of the window is too young"
    assert at(window * r.DAY) == (1, 1)


def test_a_young_change_that_was_repaired_waits_until_it_is_old_enough() -> None:
    # Change 0 is old and sound; change 1 is young and was taken back the next day.
    given = days(0, 50, 51, links=[(2, 1, "revert")], end=60)
    doc = r.result(given)
    assert (doc["landings"]["matured"], doc["revert"]["repaired"], doc["any_repair"]) == (1, 1, {"known": 0})


# --- what stays out ------------------------------------------------------------------------------------


def test_a_repair_guessed_from_code_does_not_count_with_the_guess_on_or_off() -> None:
    built = [
        r.landing(0, r.BASE, pr=1), r.landing(1, r.BASE + r.DAY, pr=2, fix=True, rewrites=[(0, "product", 3)]),
        r.landing(2, r.BASE + 2 * r.DAY, pr=3), r.landing(3, r.BASE + 3 * r.DAY, pr=4, reverts=[2]), r.landing(4, r.BASE + 60 * r.DAY, pr=5),
    ]
    given = r.inputs(built)
    doc = r.result(given, inferred=True)
    assert doc["inferred"]["high"]["k"] == 2 and doc["revert"]["repaired_in_window"] == 1, "the guess found the repair of change 0"
    assert doc["any_repair"] == {"known": 1} == r.result(given, inferred=False)["any_repair"]
    for one in (r.mixed_case(), r.offline(r.mixed_case())):
        assert known(one, inferred=True) == known(one, inferred=False)


def test_a_repairs_line_does_not_count_when_no_repairs_line_was_read() -> None:
    # The same landings, Repairs lines and all, as a run that did not read GitHub holds them.
    links = [(1, 0, "labeled"), (3, 2, "revert"), (5, 4, "confirmed")]
    assert apart(days(0, 1, 2, 3, 4, 5, links=links)) == (1, 1, 1) and known(days(0, 1, 2, 3, 4, 5, links=links)) == 3
    unread = days(0, 1, 2, 3, 4, 5, links=links, github="not_read")
    assert apart(unread) == (None, 1, 1) and known(unread) == 2
    assert known(r.offline(days(0, 1, 2, 3, 4, 5, links=links))) == 2


def test_a_repairs_line_that_names_an_issue_or_another_repo_charges_no_change() -> None:
    built = [r.landing(n, r.BASE + n * r.DAY, pr=n + 1, repairs=[900 + n, ("acme/other", 1)]) for n in range(5)]
    built.append(r.landing(5, r.BASE + 60 * r.DAY, pr=6))
    given = r.inputs(built, known=[(900 + n, "issue") for n in range(5)])
    doc = r.result(given)
    assert doc["labeled"]["issue_repairs"] == 5 and doc["landings"]["matured"] == 5
    assert doc["any_repair"] == {"known": 0}


# --- against the engine, and against the rule in plain words ---------------------------------------------


@dataclasses.dataclass(frozen=True)
class History:
    """A made-up branch: each landing's time, and who names whom on which kind of evidence."""

    at: tuple[dt.datetime, ...]
    pulls: tuple[int | None, ...]
    labeled: frozenset[tuple[int, int]]
    revert: frozenset[tuple[int, int]]
    confirmed: frozenset[tuple[int, int]]
    window: int
    read: bool

    def inputs(self) -> Any:
        built = [
            r.landing(n, at, pr=self.pulls[n], repairs=[t + 1 for f, t in sorted(self.labeled) if f == n], reverts=[t for f, t in sorted(self.revert) if f == n])
            for n, at in enumerate(self.at)
        ]
        return r.inputs(built, window=self.window, confirmed=sorted(self.confirmed), github="read" if self.read else "not_read")

    def by_plain_rules(self) -> int:
        """The changes at least a window old that a later landing repaired at most a window after
        them, looked for one by one."""
        end, window = max(self.at), self.window * r.DAY
        named = set(self.revert | self.confirmed)
        if self.read and any(pull is not None for pull in self.pulls):
            named |= {(f, t) for f, t in self.labeled if self.pulls[t] is not None}
        found = 0
        for n, at in enumerate(self.at):
            if end - at < window:
                continue
            found += any(t == n and self.at[f] - at <= window for f, t in named)
        return found


def histories(count: int, seed: int) -> Sequence[History]:
    rng = random.Random(seed)
    made = []
    for _ in range(count):
        size, window = rng.randint(1, 25), rng.choice((1, 7, 30))
        steps = [rng.choice((0, 0.25, 1, 2, window / 2, window, window + 1)) for _ in range(size)]
        # Now and then a landing's clock is a few hours behind the one before it.
        at = [r.BASE + sum(steps[: n + 1]) * r.DAY - (rng.random() < 0.1) * 3 * r.HOUR for n in range(size)]
        none = rng.random() < 0.1
        pulls = tuple(None if none or rng.random() < 0.1 else n + 1 for n in range(size))

        def pairs(share: float, size: int = size) -> frozenset[tuple[int, int]]:
            return frozenset((f, t) for f in range(size) for t in range(f) if rng.random() < share)

        made.append(History(at=tuple(at), pulls=pulls, labeled=pairs(0.06), revert=pairs(0.04), confirmed=pairs(0.03), window=window, read=rng.random() < 0.75))
    return made


def test_on_generated_histories_it_is_the_engines_count_and_the_count_by_plain_rules() -> None:
    several = late = young = unread = 0
    for history in histories(300, 20261230):
        given = history.inputs()
        made = r.run(given)
        doc = r.document(made)
        got = doc["any_repair"]["known"]
        # The engine's own count, with every link of a person's record given to it as one basis.
        given_kinds = KINDS if doc["labeled"] is not None else KINDS[1:]
        links = tuple(dataclasses.replace(link, basis="revert") for link in made.linked.links if link.basis in given_kinds)
        landings = given.collected.document.landings
        as_one = d.tally(landings, linked=d.Linked(links=links, unresolved=()), as_of=max(history.at), window_days=history.window, by=None)
        engine = next(one for one in as_one if one.family == "revert")
        assert got == engine.repaired_in_window == history.by_plain_rules(), history

        each = [doc[name]["repaired_in_window"] if doc[name] is not None else 0 for name in KINDS]
        assert max(each) <= got <= min(sum(each), doc["landings"]["matured"]), history
        several += max(each) < got < sum(each)
        late += got < sum(1 for one in engine.observed if one)
        young += doc["landings"]["matured"] == 0
        unread += doc["labeled"] is None and got > 0
    # The histories hold what the count could get wrong.
    assert min(several, late, young, unread) > 15, (several, late, young, unread)


@pytest.mark.parametrize("state", counted.STATES, ids=str)
def test_the_branches_of_the_sentences_tests_hold_what_they_say(state: counted.State) -> None:
    doc = r.result(counted.branch(state))
    assert (doc["any_repair"]["known"], doc["landings"]["matured"], doc["window_days"]) == (state.known, state.matured, state.window)
    assert (doc["github"], doc["labeled"] is None) == ("not_read" if state.source == counted.OFFLINE else "read", state.source != counted.READ)
    each = [doc[name]["repaired_in_window"] for name in KINDS if doc[name] is not None]
    assert sum(each) > state.known or state.known == 0, "the sum of the kinds is another number"
    assert doc["landings"]["all"] != state.matured
    ever = {link["to"] for link in doc["new_links"]}
    assert len(ever) > state.known or state.known == state.matured != 0, "a repair came too late, or on a young change"
