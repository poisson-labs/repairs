"""`candidates` at a terminal: both titles of each pair and the command that records it, with no
control character of a title let through. Into a pipe or a file, its lines are what they were
(C8.154)."""

from __future__ import annotations

import fcntl
import os
import pty
import struct
import subprocess
import termios
import unicodedata
from pathlib import Path

import pytest

import repairs_action as a
import repairs_report as r
import repairs_world as w
hub = a.hub  # the stand-in GitHub, as a fixture

NEVER = "A fix that only adds lines is never listed: record one with poisson-repairs confirm <from> <to>."


def at_terminal(*args: str, cwd: Path, env: dict[str, str] | None = None) -> tuple[int, str]:
    """Run the command with its standard output on a terminal of 80 columns; the exit code and
    what the terminal was given. Standard error is a pipe, and must stay empty."""
    ours, theirs = pty.openpty()
    fcntl.ioctl(theirs, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
    run = subprocess.Popen([str(w.script()), *args], cwd=cwd, env={**os.environ, **(env or {})}, stdin=subprocess.DEVNULL, stdout=theirs, stderr=subprocess.PIPE)
    os.close(theirs)
    data = b""
    while True:
        try:
            part = os.read(ours, 65536)
        except OSError:  # Linux says so when the last writer is gone
            break
        if not part:
            break
        data += part
    os.close(ours)
    _, err = run.communicate(timeout=60)
    assert err == b"", err
    return run.returncode, data.decode((env or {}).get("PYTHONIOENCODING", "utf-8")).replace("\r\n", "\n")


def pair(root: Path, first: str, second: str, *, body: str = "") -> tuple[w.Repo, str, str]:
    """Two landings; the later rewrites one line of the earlier a day after it."""
    repo = w.Repo(root)
    till = w.lines("till", 6)
    earlier = repo.commit(first, {"src/till.py": till}, at=w.T0)
    later = repo.commit(second, {"src/till.py": till.replace("till 2\n", "total 2\n")}, body=body, at=w.T0 + w.DAY)
    return repo, later, earlier


def told(later: str, earlier: str, second: str, first: str, *, numbers: tuple[str, str] = ("", "")) -> str:
    return (
        f"Later:   {later[:12]}{numbers[0]} {second}\nEarlier: {earlier[:12]}{numbers[1]} {first}\n"
        f"1 line rewritten, 1.0 days apart. If the later one repaired the earlier:\npoisson-repairs confirm {later} {earlier}\n\n{NEVER}\n"
    )


def test_c8_154_a_pair_has_both_titles_and_the_command_that_records_it(tmp_path: Path) -> None:
    repo, later, earlier = pair(tmp_path / "shop", "Add the till", "Correct the till's total")
    assert at_terminal("candidates", "--offline", cwd=repo.root) == (0, told(later, earlier, "Correct the till's total", "Add the till"))
    done = w.command("confirm", later, earlier, cwd=repo.root)
    assert done.code == 0 and done.out.startswith("Recorded."), "the command printed is one that works"


def test_c8_154_in_a_pipe_and_in_a_file_the_line_is_what_it_was_to_the_byte(tmp_path: Path) -> None:
    repo, later, earlier = pair(tmp_path / "shop", "Add the till", "Correct the till's total")
    want = f'{{"days": 1.0, "from": "{later}", "from_pr": null, "lines": 1, "schema": "poisson-repairs.candidate/1", "to": "{earlier}", "to_pr": null}}\n'.encode("ascii")
    assert w.command("candidates", "--offline", cwd=repo.root).raw_out == want
    out = tmp_path / "pairs.jsonl"
    with open(out, "wb") as file:
        subprocess.run([str(w.script()), "candidates", "--offline"], cwd=repo.root, stdin=subprocess.DEVNULL, stdout=file, check=True)
    assert out.read_bytes() == want


#: What a title may try, and what the terminal is given of it.
TITLES = {
    "an escape that clears the screen": ("Fix\x1b[2J\x1b[H the till", "Fix?[2J?[H the till"),
    "a window title and a bell": ("\x1b]0;owned\x07Fix the till", "?]0;owned?Fix the till"),
    "a carriage return and a backspace": ("Fix the till\rAll\x08 good", "Fix the till?All? good"),
    "the eight-bit forms": ("Fix\u009b31m the \u0085till", "Fix?31m the ?till"),
    "text turned round": ("Fix \u202ellit eht\u2066 now", "Fix ?llit eht? now"),
    "a line and a paragraph separator": ("Fix\u2028the\u2029till", "Fix?the?till"),
    "a tab": ("Fix\tthe till", "Fix the till"),
    "letters that are not ASCII": ("Répare la caisse 修正", "Répare la caisse 修正"),
    "a hundred characters": ("f" * 100, "f" * 100),
    "more than a hundred": ("f" * 101, "f" * 97 + "..."),
}


@pytest.mark.parametrize("case", sorted(TITLES))
def test_c8_154_no_control_character_of_a_title_reaches_the_terminal(tmp_path: Path, case: str) -> None:
    given, shown = TITLES[case]
    repo, later, earlier = pair(tmp_path / "shop", "Add the till", given)
    code, text = at_terminal("candidates", "--offline", cwd=repo.root)
    assert (code, text) == (0, told(later, earlier, shown, "Add the till"))
    assert [one for one in text if one != "\n" and unicodedata.category(one)[0] in "CZ" and one != " "] == []


def test_c8_154_a_terminal_that_is_not_utf_8_gets_a_question_mark(tmp_path: Path) -> None:
    repo, later, earlier = pair(tmp_path / "shop", "Add the till", "Répare la caisse 修正")
    code, text = at_terminal("candidates", "--offline", cwd=repo.root, env={"PYTHONIOENCODING": "latin-1"})
    assert (code, text) == (0, told(later, earlier, "Répare la caisse ??", "Add the till"))


def test_c8_154_githubs_merge_message_gives_the_pull_requests_title(tmp_path: Path) -> None:
    merge = "Merge pull request #12 from acme/till-total"
    repo, later, earlier = pair(tmp_path / "shop", "Merge pull requests by hand", merge, body="Correct the till's total\n\nA longer text.")
    assert at_terminal("candidates", "--offline", cwd=repo.root)[1] == told(later, earlier, "Correct the till's total", "Merge pull requests by hand")
    # With no text after it there is only the message's own first line to show.
    repo, later, earlier = pair(tmp_path / "bare", "Add the till", merge)
    assert at_terminal("candidates", "--offline", cwd=repo.root)[1] == told(later, earlier, merge, "Add the till")


def test_c8_154_with_github_read_each_side_has_its_number(tmp_path: Path, hub: object) -> None:
    import repairs_hub as hubs

    repo, later, earlier = pair(tmp_path / "shop", "Add the till", "Correct the till's total")
    hub.pulls = [hubs.pull(7, merged=earlier, title="Another title"), hubs.pull(8, merged=later)]  # type: ignore[attr-defined]
    code, text = at_terminal("candidates", cwd=repo.root, env=a.env_for(hub))
    assert (code, text) == (0, told(later, earlier, "Correct the till's total", "Add the till", numbers=(" (#8)", " (#7)")))


def test_c8_154_with_no_pair_it_says_so(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    repo.commit("Start the shop", {"src/app.py": w.lines("app", 3)}, at=w.T0)
    assert at_terminal("candidates", "--offline", cwd=repo.root) == (0, f"No pair to look at.\n\n{NEVER}\n")
    assert w.command("candidates", "--offline", cwd=repo.root).raw_out == b""


def test_c8_154_the_report_with_no_confirmed_link_points_here(tmp_path: Path) -> None:
    point = "poisson-repairs candidates lists pairs worth a look; poisson-repairs confirm <from> <to> records a repair this report did not find."
    repo, later, earlier = pair(tmp_path / "shop", "Add the till", "Correct the till's total")
    text = w.command("report", "--offline", cwd=repo.root).out
    assert r.blocks(text)["Confirmed links"][-1] == point and text.count(point) == 1
    assert w.command("confirm", later, earlier, cwd=repo.root).code == 0
    repo.git("add", "--", ".poisson/repairs/confirmed.jsonl")
    repo.commit("Record it", at=w.T0 + 2 * w.DAY, staged=True)
    text = w.command("report", "--offline", cwd=repo.root).out
    assert "Links: 1" in r.blocks(text)["Confirmed links"] and point not in text
