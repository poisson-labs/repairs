"""A results file kept over an upgrade holds lines without the count, lines with it, or both in either
order. `append`, `report --results` and `dashboard` take every such file."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import repairs_action as a
import repairs_counted as counted
import repairs_dashboard as db
import repairs_local as lv
import repairs_report as r
hub = a.hub  # the stand-in GitHub, as a fixture

#: The branch at its last landing: one change repaired by a `Repairs` line and one taken back.
LAST = (
    "At least 2 of the 5 changes at least 30 days old needed a repair within 30 days. Each is counted once, whether a Repairs line, a revert or a confirmed "
    "pair shows it, and the count is only as complete as the team's records."
)
#: At an earlier landing nothing is old enough yet.
YOUNG = "No change is 30 days old yet, so there is no count."

#: Whether each line of the file, oldest first, was written with the count.
FILES = {"without it": (False,), "with it": (True,), "without it, then with it": (False, True), "with it, then without it": (True, False)}


def as_kept(line: dict[str, Any], *, new: bool) -> bytes:
    """A line's bytes as the version that wrote it left them."""
    if not new:
        line = counted.older(line)
        line["versions"] = {**line["versions"], "poisson-repairs": "0.1.2"}
    return json.dumps(line, sort_keys=True).encode("ascii") + b"\n"


@pytest.mark.parametrize("kinds", FILES.values(), ids=FILES)
def test_the_three_commands_take_the_file(tmp_path: Path, hub: Any, kinds: tuple[bool, ...]) -> None:
    repo, _ = a.world(tmp_path)
    a.serve(hub, repo.ids)
    file, out = tmp_path / "results.jsonl", tmp_path / "page.html"
    kept = b""
    for place, new in enumerate(kinds, start=2):
        a.stand_at(repo, place)
        kept += as_kept(a.report_json(repo, hub), new=new)
    file.write_bytes(kept)

    # The page of the file as it was kept: its last line's sentence, or that it has none.
    done = lv.run("dashboard", "--from", file, "--out", out, cwd=tmp_path)
    assert done.code == 0, done.err
    assert counted.shown(db.Page(out.read_text(encoding="ascii"))) == (YOUNG if kinds[-1] else counted.ABSENT)

    a.stand_at(repo, 5)
    report = r.cli("report", "--results", file, cwd=repo.root, env=a.env_for(hub))
    assert report.code == 0, report.err
    assert counted.said(report.out) == [LAST]
    line = a.report_json(repo, hub, "--results", file)
    assert line["any_repair"] == {"known": 2}

    said = a.appended(a.append(repo, hub, "--to", f"file:{file}"))
    assert counted.said(said) == [LAST]
    data = file.read_bytes()
    assert data.startswith(kept) and a.rows(data)[len(kinds):] == [line], "the lines before it are as they were"

    done = lv.run("dashboard", "--from", file, "--out", out, cwd=tmp_path)
    assert done.code == 0, done.err
    page = db.Page(out.read_text(encoding="ascii"))
    assert counted.shown(page) == LAST and page.fact("Results lines").startswith(f"{len(kinds) + 1}, ")


@pytest.mark.parametrize("kinds", FILES.values(), ids=FILES)
def test_the_calls_read_the_file_and_leave_its_lines_as_they_are(kinds: tuple[bool, ...]) -> None:
    state = counted.State(counted.READ, 2, 9, 30, "")
    lines = [counted.line(state, place) if new else counted.older(counted.line(state, place)) for place, new in enumerate(kinds)]
    assert list(db.load(lines).lines) == lines
    given = counted.branch(state)
    assert r.result(given, earlier=db.text(lines).decode("ascii"))["any_repair"] == {"known": 2}


def test_a_line_without_the_count_draws_every_other_section_as_a_line_with_it() -> None:
    made = db.rich(0)

    def rest(line: dict[str, Any]) -> str:
        before, _, after = db.html_of([line]).partition('<section id="any-repair">')
        return before + after.partition("</section>")[2]

    assert after_first(db.html_of([made])) and rest(made) == rest(counted.older(made))


def after_first(page: str) -> bool:
    return page.count('<section id="any-repair">') == 1
