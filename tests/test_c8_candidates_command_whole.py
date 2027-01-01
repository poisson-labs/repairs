"""The `confirm` command `candidates` prints at a terminal is run as it stands, from where it was
printed: it names the branch and the checkout `candidates` was given, quoted for a shell."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

import repairs_world as w
from test_c8_candidates_terminal import at_terminal, pair, told

CONFIRMED = ".poisson/repairs/confirmed.jsonl"


def printed(text: str) -> str:
    command, = [line for line in text.splitlines() if line.startswith("poisson-repairs confirm ")]
    return command


def paste(command: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run the line in a shell, as a person who copied it does."""
    env = {**os.environ, "PATH": f"{w.script().parent}{os.pathsep}{os.environ['PATH']}"}
    return subprocess.run(["/bin/sh", "-c", command], cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)


def recorded(repo: w.Repo) -> list[dict[str, str]]:
    path = repo.path(CONFIRMED)
    return [json.loads(row) for row in path.read_text(encoding="ascii").splitlines()] if path.exists() else []


def elsewhere(repo: w.Repo, branch: str) -> None:
    """Leave `branch` with the pair, and check out a branch that holds the first landing alone."""
    first = repo.first_parent()[0]
    repo.git("branch", "--", branch, "HEAD")
    repo.git("checkout", "-q", "-B", "other", first)


#: Each branch is a name git takes, and the words a shell needs for it.
BRANCHES = {"release-2": "release-2", "team/pay$HOME": "'team/pay$HOME'", "it's": "'it'\"'\"'s'", "a;b": "'a;b'", "a`id`&b": "'a`id`&b'", "caf\u00e9": "'caf\u00e9'"}


@pytest.mark.parametrize("branch", BRANCHES)
def test_the_command_names_the_branch_given_and_records_the_pair(tmp_path: Path, branch: str) -> None:
    repo, later, earlier = pair(tmp_path / "shop", "Add the till", "Correct the till's total")
    elsewhere(repo, branch)
    code, text = at_terminal("candidates", "--offline", "--branch", branch, cwd=repo.root)
    command = printed(text)
    assert (code, command) == (0, f"poisson-repairs confirm {later} {earlier} --branch {BRANCHES[branch]}")
    assert text == told(later, earlier, "Correct the till's total", "Add the till").replace(f"{later} {earlier}\n", f"{later} {earlier} --branch {BRANCHES[branch]}\n")
    done = paste(command, repo.root)
    assert (done.returncode, done.stderr) == (0, "") and done.stdout.startswith("Recorded.")
    assert recorded(repo) == [{"from": later, "to": earlier}]


#: Folder names, and how the option ends the command when it is given as `../<name>`.
FOLDERS = {"shop": "../shop", "the shop": "'../the shop'", "a$b's": "'../a$b'\"'\"'s'", "-shop": "../-shop"}


@pytest.mark.parametrize("name", FOLDERS)
def test_the_command_names_the_checkout_given_as_it_was_given(tmp_path: Path, name: str) -> None:
    repo, later, earlier = pair(tmp_path / name, "Add the till", "Correct the till's total")
    outside = tmp_path / "outside"
    outside.mkdir()
    command = printed(at_terminal("candidates", "--offline", "--checkout", f"../{name}", cwd=outside)[1])
    assert command == f"poisson-repairs confirm {later} {earlier} --checkout {FOLDERS[name]}"
    done = paste(command, outside)
    assert (done.returncode, done.stderr) == (0, "") and recorded(repo) == [{"from": later, "to": earlier}]


def test_with_both_given_the_branch_comes_first(tmp_path: Path) -> None:
    repo, later, earlier = pair(tmp_path / "shop", "Add the till", "Correct the till's total")
    elsewhere(repo, "release-2")
    command = printed(at_terminal("candidates", "--checkout", str(repo.root), "--offline", "--branch", "release-2", cwd=tmp_path)[1])
    assert command.endswith(f"{earlier} --branch release-2 --checkout {repo.root}")
    assert paste(command, tmp_path).returncode == 0 and recorded(repo) == [{"from": later, "to": earlier}]


def test_a_folder_whose_name_starts_with_a_dash_is_still_an_option_s_value(tmp_path: Path) -> None:
    repo, later, earlier = pair(tmp_path / "-shop", "Add the till", "Correct the till's total")
    command = printed(at_terminal("candidates", "--offline", "--checkout=-shop", cwd=tmp_path)[1])
    assert command.endswith(f"{earlier} --checkout=-shop")
    assert paste(command, tmp_path).returncode == 0 and recorded(repo) == [{"from": later, "to": earlier}]


def test_the_current_folder_given_by_name_is_printed_too(tmp_path: Path) -> None:
    repo, later, earlier = pair(tmp_path / "shop", "Add the till", "Correct the till's total")
    assert printed(at_terminal("candidates", "--offline", "--checkout", ".", cwd=repo.root)[1]).endswith(f"{earlier} --checkout .")


def test_the_other_options_are_not_printed_and_no_pair_prints_no_command(tmp_path: Path) -> None:
    repo, later, earlier = pair(tmp_path / "shop", "Add the till", "Correct the till's total")
    text = at_terminal("candidates", "--offline", "--repo", "acme/shop", "--token-env", "OTHER", cwd=repo.root)[1]
    assert text == told(later, earlier, "Correct the till's total", "Add the till")
    elsewhere(repo, "release-2")
    assert at_terminal("candidates", "--offline", "--branch", "other", cwd=repo.root)[1].startswith("No pair to look at.\n")


def test_into_a_pipe_the_lines_are_the_same_with_and_without_them(tmp_path: Path) -> None:
    repo, _, _ = pair(tmp_path / "shop", "Add the till", "Correct the till's total")
    plain = w.command("candidates", "--offline", cwd=repo.root)
    given = w.command("candidates", "--offline", "--branch", "main", "--checkout", repo.root, cwd=tmp_path)
    assert plain.code == given.code == 0 and plain.raw_out == given.raw_out != b""
