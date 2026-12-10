"""The command line holds the four local commands beside the ones it had, each with the
options stated, and run as a user's shell would."""

from __future__ import annotations

from pathlib import Path

import pytest

import repairs_local as lv

EARLIER = ("collect", "report", "candidates", "confirm", "append", "init")
OPTIONS = {
    "sessions collect": ("--from", "--out"),
    "records collect": ("--from", "--out"),
    "by-model": ("--landings", "--sessions", "--records", "--window-days", "--out"),
    "cost": ("--landings", "--sessions", "--records", "--config", "--out"),
}


@pytest.mark.parametrize("command", lv.COMMANDS)
def test_c8_54_each_local_command_has_its_help_and_its_options(tmp_path: Path, command: str) -> None:
    done = lv.cli(*command.split(), "--help", cwd=tmp_path)
    assert done.code == 0 and done.raw_err == b""
    for option in OPTIONS[command]:
        assert option in done.out, option


@pytest.mark.parametrize("command", EARLIER)
def test_c8_54_the_earlier_commands_are_still_there(tmp_path: Path, command: str) -> None:
    done = lv.cli(command, "--help", cwd=tmp_path)
    assert done.code == 0 and done.raw_err == b"" and done.out.strip()


def test_c8_54_the_command_line_lists_the_local_commands(tmp_path: Path) -> None:
    done = lv.cli("--help", cwd=tmp_path)
    assert done.code == 0
    for word in ("sessions", "records", "by-model", "cost", *EARLIER):
        assert word in done.out, word


def test_c8_75_the_installed_command_runs_the_four_end_to_end(tmp_path: Path) -> None:
    made = lv.Inputs(tmp_path)
    home = tmp_path / "home"
    home.mkdir()
    env = {"HOME": str(home), "USERPROFILE": str(home)}
    # The two collectors write to their default paths; the two reports read them from there.
    for command in ("sessions collect", "records collect"):
        done = lv.cli(*(str(arg) for arg in made.args(command)), cwd=made.root, env=env)
        assert done.code == 0 and done.raw_err == b"", done.err
    assert [row["session"] for row in lv.jsonl(home / ".poisson" / "repairs" / "sessions.jsonl")] == [made.session]
    assert [row["claude_session"] for row in lv.jsonl(home / ".poisson" / "repairs" / "records.jsonl")] == [made.session]
    table = lv.cli("by-model", "--landings", str(made.landings), cwd=made.root, env=env)
    assert table.code == 0 and table.out.startswith(lv.FIRST) and lv.OPUS in table.out
    out = tmp_path / "by-model.json"
    done = lv.cli("by-model", "--landings", str(made.landings), "--window-days", "7", "--out", str(out), cwd=made.root, env=env)
    assert done.code == 0 and done.raw_out == b""
    doc = lv.document(out)
    assert doc["window_days"] == 7 and lv.counts(lv.row_of(doc, "build", lv.OPUS)) == (1, 1, 0)
    assert lv.row_of(doc, "build", lv.OPUS)["by_record"] == 1
    lines = lv.cli("cost", "--landings", str(made.landings), cwd=made.root, env=env)
    assert lines.code == 0 and "v0.1.0" in lines.out and "no session joined" not in lines.out


@pytest.mark.parametrize("words", [("records", "collect"), ("by-model",), ("cost",)])
def test_c8_75_a_command_without_what_it_must_be_given_writes_nothing(tmp_path: Path, words: tuple[str, ...]) -> None:
    home = tmp_path / "home"
    home.mkdir()
    done = lv.cli(*words, cwd=tmp_path, env={"HOME": str(home), "USERPROFILE": str(home)})
    assert done.code != 0 and done.raw_out == b"" and b"Traceback" not in done.raw_err
    assert list(home.iterdir()) == []
