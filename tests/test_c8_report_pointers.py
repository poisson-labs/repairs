"""What the plain report says a person can do next: which pull request holds a near miss and what
to type (C8.155); and, while no landing has matured, the day the first rate can come (C8.157)."""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any

import repairs_action as a
import repairs_report as r
import repairs_world as w
hub = a.hub  # the stand-in GitHub, as a fixture

WRITE = "A near miss is not counted. In the pull request's description, write the line as \"Repairs #N\", with a capital R and nothing else on it."


def bodies(hub: Any, texts: dict[int, str]) -> None:
    """The town's pull requests, each with this body or none."""
    for pull in hub.pulls:
        pull["body"] = texts.get(pull["number"], "")


def after(lines: list[str], start: str) -> list[str]:
    """The line that starts so, and the one after it."""
    places = [n for n, line in enumerate(lines) if line.startswith(start)]
    assert len(places) == 1, lines
    return lines[places[0]:places[0] + 2]


# --- a near miss ----------------------------------------------------------------------------------------


def test_c8_155_the_report_names_the_pull_requests_and_what_to_type(tmp_path: Path, hub: Any) -> None:
    repo = a.town(tmp_path / "shop")
    a.serve(hub, repo.ids)
    bodies(hub, {4: "Repairs: #1\nrepairs #1\n", 2: "Repairs #1\n", 1: "repairs #9\n"})
    found = r.blocks(r.cli("report", cwd=repo.root, env=a.env_for(hub)).out)
    # Three lines in two pull requests: each is named once, lowest first.
    assert after(found["Labeled repairs"], "Near misses") == ["Near misses: 3 (#1, #4)", WRITE]
    assert all("ear miss" not in line for heading, lines in found.items() if heading != "Labeled repairs" for line in lines)


def test_c8_155_what_it_says_to_type_is_counted_once_it_is_typed(tmp_path: Path, hub: Any) -> None:
    repo = a.town(tmp_path / "shop")
    a.serve(hub, repo.ids)
    bodies(hub, {2: "repairs #1\n"})
    before = r.blocks(r.cli("report", cwd=repo.root, env=a.env_for(hub)).out)["Labeled repairs"]
    assert "Links: 0" in before and "Near misses: 1 (#2)" in before
    bodies(hub, {2: WRITE.split('"')[1].replace("#N", "#1") + "\n"})
    then = r.blocks(r.cli("report", cwd=repo.root, env=a.env_for(hub)).out)["Labeled repairs"]
    assert "Links: 1" in then and "Near misses: 0" in then and WRITE not in then


def test_c8_155_append_prints_it_too_and_no_document_changes(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    assert "Near misses: 1 (#5)\n" + WRITE + "\n" in a.appended(a.append(repo, hub))
    line = r.json_line(r.cli("report", "--json", cwd=repo.root, env=a.env_for(hub)))
    assert set(line["labeled"]) == {"issue_repairs", "near_misses", "near_miss_pulls", "rate", "repaired", "repaired_in_window", "repairing", "unresolved"}
    assert line["labeled"]["near_misses"] == 1 and "Repairs #N" not in str(line)


def test_c8_155_a_record_built_by_hand_has_a_count_and_no_numbers() -> None:
    given = r.mixed_case()
    lines = r.blocks(r.plain(given))["Labeled repairs"]
    assert after(lines, "Near misses") == [f"Near misses: {r.MIXED['near_misses']}", WRITE]


def test_c8_155_the_record_is_what_it_was(tmp_path: Path, hub: Any) -> None:
    repo = a.town(tmp_path / "shop")
    a.serve(hub, repo.ids)
    got = w.collect(repo, github=w.access(hub.url, a.TOKEN))
    plain = type(got)(document=got.document, github=got.github, near_misses=got.near_misses, tags_skipped=got.tags_skipped)
    assert got == plain and repr(got) == repr(plain) and hash(got) == hash(plain)
    assert dataclasses.asdict(got).keys() == {"document", "github", "near_misses", "tags_skipped"}


# --- the day the first rate can come ------------------------------------------------------------


def first_rate(day: str, window: int = 30) -> str:
    return f"First rate: {day} at the earliest, with a change merged once the oldest is {window} days old."


def test_c8_157_with_no_matured_landing_the_first_block_says_the_day() -> None:
    for window, day in ((30, "2024-03-31"), (45, "2024-04-15"), (4, "2024-03-05")):
        for given in (r.young_case(window=window), r.offline(r.young_case(window=window))):
            lines = r.blocks(r.plain(given))["Repairs report"]
            assert after(lines, "Matured landings: 0")[1] == first_rate(day, window), (window, lines)


def test_c8_157_the_day_is_true_to_the_second() -> None:
    # The oldest landing is at noon: with one a second short of 30 days later there is no rate
    # and the line stands; with one 30 days later to the second there is a rate and no line.
    oldest = r.BASE + 12 * r.HOUR
    second = r.HOUR / 3600
    for late, there in ((30 * r.DAY - second, True), (30 * r.DAY, False)):
        given = r.inputs([r.landing(0, oldest, pr=1), r.landing(1, oldest + late, pr=2)])
        text = r.plain(given)
        assert (first_rate("2024-03-31") in text) is there
        assert (r.result(given)["labeled"]["rate"] is None) is there


def test_c8_157_the_oldest_landing_is_the_earliest_not_the_first_on_the_branch() -> None:
    # An hour before 1 March 2024 is 29 February; thirty days after that is 30 March.
    given = r.inputs([r.landing(0, r.BASE + 6 * r.HOUR, pr=1), r.landing(1, r.BASE - r.HOUR, pr=2), r.landing(2, r.BASE + r.DAY, pr=3)])
    assert first_rate("2024-03-30") in r.plain(given)


def test_c8_157_it_is_in_no_report_with_a_rate_and_in_no_document() -> None:
    assert "First rate" not in r.plain(r.mixed_case())
    assert "irst rate" not in str(r.result(r.young_case())) and "first" not in " ".join(r.result(r.young_case()))


def test_c8_157_a_day_past_the_last_year_there_is_is_left_out() -> None:
    import datetime as dt

    given = r.inputs([r.landing(0, dt.datetime(9999, 12, 20, tzinfo=dt.timezone.utc), pr=1)])
    assert "First rate" not in r.plain(given)
