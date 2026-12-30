"""At a terminal the report gives the titles of the two changes of each repair, cleaned as
`candidates` cleans them. In a pipe or a file its lines are what they were, and no document and no
page holds a title (C8.166)."""

from __future__ import annotations

import subprocess
import unicodedata
from pathlib import Path
from typing import Any

import pytest

import repairs_action as a
import repairs_dashboard as db
import repairs_report as r
import repairs_world as w
import test_c8_candidates_terminal as terminal
from test_c8_candidates_terminal import TITLES
hub = a.hub  # the stand-in GitHub, as a fixture


def at_terminal(*args: str, cwd: Path, env: dict[str, str] | None = None) -> tuple[int, str]:
    """The run on a terminal. macOS's own terminal driver ends one line with two carriage returns
    when its buffer fills, a kilobyte in; that second one is taken out here."""
    code, text = terminal.at_terminal(*args, cwd=cwd, env=env)
    return code, text.replace("\r\n", "\n")


def titled(line: str, later: str, earlier: str) -> str:
    return f"{line}\n  Later:   {later}\n  Earlier: {earlier}\n"


def taken_back(root: Path, title: str) -> w.Repo:
    """A change with this title, taken back a day later with git's own line."""
    repo = w.Repo(root)
    till = w.lines("till", 6)
    repo.commit("Add the till", {"src/till.py": till}, at=w.T0)
    first = repo.commit(title, {"src/till.py": till.replace("till 2\n", "total 2\n")}, at=w.T0 + w.DAY)
    repo.commit("Take it back", {"src/till.py": till}, body=f"This reverts commit {first}.", at=w.T0 + 2 * w.DAY)
    return repo


def test_c8_166_each_repair_is_followed_by_both_titles_at_a_terminal_and_nothing_else_moves(tmp_path: Path, hub: Any) -> None:
    repo = a.town(tmp_path / "shop")
    a.serve(hub, repo.ids)
    ids, env = repo.ids, a.env_for(hub)  # type: ignore[attr-defined]
    assert w.command("confirm", ids[3], ids[1], cwd=repo.root).code == 0
    repo.git("add", "--", ".poisson/repairs/confirmed.jsonl")
    repo.commit("Record a repair", at=w.T0 + 51 * w.DAY, staged=True)
    piped = r.cli("report", cwd=repo.root, env=env).out
    want = piped
    for line, later, earlier in (
        (f"{ids[2]} (#2) repaired {ids[1]} (#1) after 1.0 days", "Fix the till total", "Add the till"),
        (f"{ids[4]} (#4) repaired {ids[3]} (#3) after 1.0 days", 'Revert "Change the cart"', "Change the cart"),
        (f"{ids[3]} (#3) repaired {ids[1]} (#1) after 2.0 days", "Change the cart", "Add the till"),
    ):
        assert want.count(line + "\n") == 1, line
        want = want.replace(line + "\n", titled(line, later, earlier))
    assert at_terminal("report", cwd=repo.root, env=env) == (0, want)


def test_c8_166_in_a_pipe_and_in_a_file_there_is_no_title(tmp_path: Path) -> None:
    repo = taken_back(tmp_path / "shop", "QXTITLE of the till")
    piped = w.command("report", "--offline", cwd=repo.root)
    assert " repaired " in piped.out and "QXTITLE" not in piped.out and "Later:" not in piped.out
    out = tmp_path / "report.txt"
    with open(out, "wb") as file:
        subprocess.run([str(w.script()), "report", "--offline"], cwd=repo.root, stdin=subprocess.DEVNULL, stdout=file, check=True)
    assert out.read_bytes() == piped.raw_out
    assert "QXTITLE of the till" in at_terminal("report", "--offline", cwd=repo.root)[1], "the control: it is there at a terminal"


def test_c8_166_no_document_no_results_line_and_no_page_holds_a_title(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    env = a.env_for(hub)
    code, text = at_terminal("report", "--json", cwd=repo.root, env=env)
    assert (code, text) == (0, r.cli("report", "--json", cwd=repo.root, env=env).out)
    code, text = at_terminal("append", cwd=repo.root, env=env)
    assert code == 0 and text.endswith(a.APPENDED + "\n")
    held = origin.file()
    assert held is not None
    page = db.html_of(held)
    for title in a.TITLES:
        assert title.encode() not in held and db.dash()._esc(title) not in page and title not in page, title


@pytest.mark.parametrize("case", sorted(TITLES))
def test_c8_166_no_control_character_of_a_title_reaches_the_terminal(tmp_path: Path, case: str) -> None:
    given, shown = TITLES[case]
    repo = taken_back(tmp_path / "shop", given)
    code, text = at_terminal("report", "--offline", cwd=repo.root)
    assert code == 0 and f"\n  Later:   Take it back\n  Earlier: {shown}\n" in text
    assert [one for one in text if one != "\n" and unicodedata.category(one)[0] in "CZ" and one != " "] == []


def test_c8_166_a_terminal_that_is_not_utf_8_gets_a_question_mark(tmp_path: Path) -> None:
    repo = taken_back(tmp_path / "shop", "Répare la caisse 修正")
    code, text = at_terminal("report", "--offline", cwd=repo.root, env={"PYTHONIOENCODING": "latin-1"})
    assert code == 0 and "\n  Earlier: Répare la caisse ??\n" in text


def test_c8_166_with_no_repair_a_terminal_gets_what_a_pipe_gets(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    repo.commit("Start the shop", {"src/app.py": w.lines("app", 3)}, at=w.T0)
    assert at_terminal("report", "--offline", cwd=repo.root) == (0, w.command("report", "--offline", cwd=repo.root).out)
