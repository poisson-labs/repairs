"""With a window of one day every whole number of days is written with its noun, `1 day`, in the report,
on the page and in `by-model`'s table. With any other window it is `days`, whatever digit the number
ends in, and a time with a decimal keeps `days` (C8.105, C8.138).

Each sentence is typed out as a person reads it; none is put together from a number and a word."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

import repairs_dashboard as db
import repairs_local as lv
import repairs_report as r
import repairs_world as w
from test_c8_candidates_terminal import at_terminal, pair
from test_c8_first_rate_page import young

NO_RATE = "No change is 1 day old yet, so there is no rate."
NO_SIDE = "Too small to tell: one of the two periods has no change 1 day old yet."
TOO_YOUNG = "A change younger than 1 day is not in any rate."
FIRST_RATE = "First rate: 2024-03-02 at the earliest, with a change merged once the oldest is 1 day old."

#: `1 days`, and a longer number or a word with the noun of one. `1.0 days` and `21 days` are neither.
ONE_DAYS = re.compile(r"(?<![\d.])1 days")
MANY_DAY = re.compile(r"(?<![\d.])(?!1 day)\d+ day\b(?!s)")


def told(text: str) -> str:
    """The text, held to the two rules."""
    assert ONE_DAYS.findall(text) == [] and MANY_DAY.findall(text) == []
    return text


def grown(window: int) -> Any:
    """Four changes, the first two old enough to count, the second declared a new period's first. The
    third repairs the first a whole day after it."""
    built = [r.landing(0, r.BASE, pr=1), r.landing(1, r.BASE + r.HOUR, pr=2), r.landing(2, r.BASE + r.DAY, pr=3, repairs=[1], rewrites=[(0, "product", 4)]),
             r.landing(3, r.BASE + window * r.DAY + 2 * r.HOUR, pr=4)]
    return r.inputs(built, window=window, changes=[r.change("pairing", r.BASE + 20 * r.HOUR)])


def test_c8_105_a_window_of_one_day_in_the_report() -> None:
    text = told(r.plain(grown(1)))
    first = r.blocks(text)["Repairs report"]
    assert "Window: 1 day" in first
    assert NO_SIDE in r.blocks(text)["Periods"] and f"pairing, from 2024-03-01T20:00:00Z: {NO_RATE}" in r.blocks(text)["Periods"]
    assert f"docs, reverts: {NO_RATE}" in r.blocks(text)["By class"]
    assert TOO_YOUNG in r.blocks(text)["Limits"]
    # The time between two changes has a decimal and keeps its noun.
    assert "after 1.0 days" in text


def test_c8_105_a_young_branch_in_the_report() -> None:
    text = told(r.plain(r.inputs([r.landing(0, r.BASE, pr=1), r.landing(1, r.BASE + r.HOUR, pr=2)], window=1)))
    assert FIRST_RATE in r.blocks(text)["Repairs report"]
    assert r.blocks(text)["Labeled repairs"][0] == r.blocks(text)["Reverts"][0] == NO_RATE


def test_c8_100_a_pair_a_day_apart_keeps_its_decimal(tmp_path: Path) -> None:
    repo, _, _ = pair(tmp_path / "shop", "Add the till", "Count the till twice")
    repo.commit("Count each day alone", {".poisson/repairs.toml": "[report]\nwindow_days = 1\n"}, at=w.T0 + 2 * w.DAY)
    code, text = at_terminal("candidates", "--offline", "--repo", "acme/shop", cwd=repo.root)
    assert code == 0 and "1 line rewritten, 1.0 days apart." in text


@pytest.mark.parametrize("window", (1, 2, 7, 11, 21, 30, 31, 101))
def test_c8_105_every_window_in_the_report_and_on_its_page(window: int) -> None:
    noun = "1 day" if window == 1 else f"{window} days"
    for given in (grown(window), r.offline(grown(window)), r.inputs([r.landing(0, r.BASE, pr=1)], window=window)):
        made = r.run(given)
        text = told(r.rp().render(made))
        assert f"\nWindow: {noun}\n" in text and f"A change younger than {noun} is not in any rate." in text
        page = db.page(made.line + "\n")
        told(page.seen())
        assert page.fact("Window") == noun and f"Changes at least {noun} old" in dict(page.facts())
        assert page.table("lines").column("Window") == [noun]
        assert f"A change younger than {noun} is not in any rate." in page.seen()


def test_c8_138_a_window_of_one_day_on_the_page() -> None:
    page = db.page(r.run(grown(1)).line + "\n")
    told(page.seen())
    assert dict(page.facts())["Window"] == "1 day" and dict(page.facts())["Changes at least 1 day old"] == "2"
    assert NO_SIDE in page.seen() and TOO_YOUNG in page.seen()
    page = db.page([young(window=1)])
    assert NO_RATE in page.seen()
    assert "First rate: 2026-10-21 at the earliest, with a change merged once the oldest is 1 day old." in page.seen()
    told(page.seen())


def test_c8_138_the_chart_marks_a_change_to_one_day_and_from_it() -> None:
    page = db.page([db.line(0), db.line(1, window_days=1), db.line(2, window_days=11), db.line(3, window_days=21)])
    flags = [node.text for node in page.chart("labeled").all("text", "window")]
    assert flags == ["window 1 day", "window 11 days", "window 21 days"]
    assert page.table("lines").column("Window") == ["30 days", "1 day", "11 days", "21 days"]


@pytest.mark.parametrize("window, noun", ((1, "1 day"), (11, "11 days"), (21, "21 days")))
def test_c8_138_both_lines_over_the_rates_by_model(window: int, noun: str) -> None:
    page = db.page([db.line(0)], by_model=db.by_model(window_days=window))
    assert page.paragraphs("by-model")[1] == f"Computed for shop, main, head {db.ident(0)}, as of 2026-11-01T12:00:00Z, window {noun}."
    page = db.page([db.line(0)], by_model=db.empty_by_model(window_days=window))
    assert page.paragraphs("by-model")[1] == f"Computed for shop, main, with no landing, window {noun}."


@pytest.mark.parametrize("window, noun", ((1, "1 day"), (11, "11 days"), (21, "21 days"), (30, "30 days")))
def test_c8_57_the_window_in_by_models_table(tmp_path: Path, window: int, noun: str) -> None:
    made = lv.Case(tmp_path, window=window)
    made.group("build", lv.OPUS, 2, 8, late=3, young=2)
    text = told(made.table())
    assert f"shop: defect rate by task type and model, labeled repairs within {noun}\n" in text
    (line,) = [line for line in text.splitlines() if line.startswith("unattributed")]
    assert re.search(rf"\d repaired within {noun}( \(|$)", line)
