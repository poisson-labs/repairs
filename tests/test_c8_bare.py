"""The command with no command given: everything `--help` prints, and a line to start with
(C8.156)."""

from __future__ import annotations

from pathlib import Path

import repairs_world as w

START = "Start inside a git checkout with: poisson-repairs report --offline"
COMMANDS = ("collect", "report", "candidates", "confirm", "append", "init", "sessions", "records", "by-model", "cost", "dashboard")


def test_c8_156_with_no_command_it_prints_the_help_on_standard_error_and_exits_2(tmp_path: Path) -> None:
    bare, asked = w.command(cwd=tmp_path), w.command("--help", cwd=tmp_path)
    assert (asked.code, asked.raw_err) == (0, b"")
    assert (bare.code, bare.raw_out) == (2, b"")
    assert bare.raw_err == asked.raw_out
    named = [line.split()[0] for line in bare.err.splitlines() if line.startswith("    ") and line.strip()]
    assert [name for name in named if name in COMMANDS] == list(COMMANDS)
    assert bare.err.endswith("\n" + START + "\n"), "the last line, nearest the prompt"
    assert w.names(tmp_path) == []


def test_c8_156_the_line_to_start_with_is_one_that_runs(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    repo.commit("Start the shop", {"src/app.py": w.lines("app", 3)}, at=w.T0)
    words = START.partition(": ")[2].split()
    assert words[0] == "poisson-repairs"
    done = w.command(*words[1:], cwd=repo.root)
    assert (done.code, done.raw_err) == (0, b"") and done.out.startswith("Repairs report\n")


def test_c8_156_a_wrong_command_line_still_prints_the_usage_alone(tmp_path: Path) -> None:
    done = w.command("frobnicate", cwd=tmp_path)
    assert done.code == 2 and START not in done.err and "write a branch's landings document" not in done.err
