"""A results line holds the numbers of the pull requests its near misses are in, and the page
writes them beside the count as the report does (C8.163)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import repairs_action as a
import repairs_dashboard as db
import repairs_report as r
hub = a.hub  # the stand-in GitHub, as a fixture


def with_pulls(count: int, pulls: Any) -> dict[str, Any]:
    made = db.line(0)
    made["labeled"] |= {"near_misses": count, "near_miss_pulls": pulls}
    return made


def near(page: db.Page) -> list[str]:
    return [text for text in page.paragraphs("labeled") if text.startswith("Near misses")]


def test_c8_163_the_line_and_the_page_name_each_pull_request_once_lowest_first(tmp_path: Path, hub: Any) -> None:
    repo = a.town(tmp_path / "shop")
    a.serve(hub, repo.ids)
    texts = {4: "Repairs: #1\nrepairs #1\n", 2: "Repairs #1\n", 1: "repairs #9\n"}
    for pull in hub.pulls:
        pull["body"] = texts.get(pull["number"], "")
    line = a.report_json(repo, hub)
    # Three lines in two pull requests.
    assert (line["labeled"]["near_misses"], line["labeled"]["near_miss_pulls"]) == (3, [1, 4])
    assert a.valid(line) == []
    assert near(db.page([line])) == ["Near misses: 3 (#1, #4)"]
    assert "Near misses: 3 (#1, #4)" in r.blocks(r.cli("report", cwd=repo.root, env=a.env_for(hub)).out)["Labeled repairs"]


def test_c8_163_append_keeps_them_in_the_results_file(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    a.appended(a.append(repo, hub))
    (line,) = a.rows(origin.file())
    assert line["labeled"]["near_misses"] == 1 and line["labeled"]["near_miss_pulls"] == [5]
    assert near(db.page(origin.file())) == ["Near misses: 1 (#5)"]


def test_c8_163_with_none_the_list_is_empty_and_the_page_gives_the_count_alone() -> None:
    doc = r.result(r.young_case())
    assert doc["labeled"]["near_misses"] == 0 and doc["labeled"]["near_miss_pulls"] == []
    assert near(db.page([with_pulls(0, [])])) == ["Near misses: 0"]
    # A record built by hand has a count and no numbers.
    assert r.result(r.mixed_case())["labeled"]["near_miss_pulls"] == []
    assert near(db.page([with_pulls(21, [])])) == ["Near misses: 21"]


def test_c8_163_a_line_without_the_numbers_reads_and_gives_the_count_alone() -> None:
    made = db.drop(with_pulls(2, [3, 7]), "labeled.near_miss_pulls")
    assert near(db.page([made])) == ["Near misses: 2"]
    assert near(db.page([made, with_pulls(2, [3, 7])])) == ["Near misses: 2 (#3, #7)"]


@pytest.mark.parametrize("pulls", (None, 3, "3", {}, [0], [-3], ["3"], [3.0], [True], [None], [7, 3], [3, 3], [3, 7, 9]))
def test_c8_163_a_list_in_another_form_refuses_the_line(pulls: Any) -> None:
    # The last holds more pull requests than there are near misses.
    db.refuses_line([db.line(0), with_pulls(2, pulls)], 2)


def test_c8_163_a_labeled_block_that_is_withheld_holds_none() -> None:
    assert r.result(r.offline(r.mixed_case()))["labeled"] is None
    for name in ("revert", "confirmed"):
        assert "near_miss_pulls" not in r.result(r.mixed_case())[name]
