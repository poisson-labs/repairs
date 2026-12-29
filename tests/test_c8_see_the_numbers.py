"""From the Action's first run to a page of it: the line `init` prints and the README's own lines,
run as printed in the clones people have; and what an empty results file is told (C8.152)."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest

import repairs_action as a
import repairs_dashboard as db
import repairs_world as w
hub = a.hub  # the stand-in GitHub, as a fixture

README = Path(__file__).resolve().parent.parent / "README.md"


def shell(line: str, cwd: Path) -> subprocess.CompletedProcess[bytes]:
    path = f"{w.script().parent}{os.pathsep}{os.environ['PATH']}"
    return subprocess.run(["sh", "-c", line], cwd=cwd, env={**os.environ, "PATH": path}, capture_output=True, stdin=subprocess.DEVNULL, check=False)


def from_init(tmp_path: Path) -> str:
    """The command in the last line `init` prints."""
    repo = a.town(tmp_path / "fresh")
    last = w.command("init", cwd=repo.root).out.splitlines()[-1]
    said, colon, line = last.partition(": ")
    assert (said, colon) == ("To see the numbers after the first run", ": ")
    return line


def from_readme(tmp_path: Path) -> str:
    """The README's lines that draw a page from the results branch, one after another."""
    text = README.read_text(encoding="utf-8")
    blocks = [block for block in re.findall(r"(?:^    .+\n)+", text, flags=re.M) if "FETCH_HEAD:results.jsonl" in block]
    assert len(blocks) == 1, blocks
    return "\n".join(line.strip() for line in blocks[0].splitlines())


@pytest.mark.parametrize("lines", [from_init, from_readme], ids=["init", "the README"])
@pytest.mark.parametrize("clone", [[], ["--single-branch", "--branch", "main"]], ids=["an ordinary clone", "a single branch"])
def test_c8_152_the_lines_draw_the_page_in_a_clone_older_than_the_first_run(tmp_path: Path, hub: Any, clone: list[str], lines: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    here = tmp_path / "clones" / "shop"
    here.parent.mkdir()
    repo.git("clone", "-q", *clone, f"file://{origin.root}", str(here))
    a.appended(a.append(repo, hub))

    done = shell(lines(tmp_path), here)
    assert done.returncode == 0, done.stderr
    assert done.stdout == b"Wrote the dashboard from 1 results lines.\n" or done.stdout == b"Wrote the dashboard from 1 results line.\n"
    assert (here.parent / "results.jsonl").read_bytes() == origin.file()
    assert (here.parent / "repairs.html").read_bytes().startswith(b"<!DOCTYPE html>")
    assert subprocess.run(["git", "status", "--porcelain"], cwd=here, capture_output=True, check=True).stdout == b"", "nothing is left in the clone"


def test_c8_152_an_empty_file_says_it_is_empty_and_a_file_without_the_series_says_that(tmp_path: Path) -> None:
    assert db.EMPTY_FILE != db.EMPTY
    empty = db.Files(tmp_path / "empty", b"")
    for more in ([], ["--repo", "acme/shop", "--branch", "main"]):
        assert w.refused(empty.run(*more), out=empty.out) == db.EMPTY_FILE
    other = db.Files(tmp_path / "other", [db.line(0)])
    assert w.refused(other.run("--repo", "acme/store", "--branch", "main"), out=other.out) == db.EMPTY
