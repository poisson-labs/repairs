"""What the plain report says a person can do next: which pull request holds a near miss and what
to type (C8.155)."""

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
    assert set(line["labeled"]) == {"issue_repairs", "near_misses", "rate", "repaired", "repaired_in_window", "repairing", "unresolved"}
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
