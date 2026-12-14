"""The two lists the old-git CI job reads.

tests/old_git_files.txt names the test files that start the real git program; the job passes them
to pytest with `$(cat …)`, so the file holds paths only. tests/old_git_skips.txt names the tests
allowed to skip on an old git: one line per git and test, the git's version, a space, and the
pytest id. CI checks what each list says against a run; these tests hold only their form, and
that the gits named are the ones the job builds.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FILES = ROOT / "tests" / "old_git_files.txt"
SKIPS = ROOT / "tests" / "old_git_skips.txt"
WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"


def lines_of(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    assert "\r" not in text, f"{path.name} has a carriage return"
    assert text == "" or text.endswith("\n"), f"{path.name} does not end with a newline"
    return text.splitlines()


def built_gits() -> list[str]:
    """The versions in the old-git job's matrix: each is followed by its tarball's SHA-256."""
    text = WORKFLOW.read_text(encoding="utf-8")
    return re.findall(r'^ +- version: "(\d+\.\d+\.\d+)"\n +sha256: [0-9a-f]{64}$', text, flags=re.M)


@pytest.mark.parametrize("path", [FILES, SKIPS], ids=lambda p: p.name)
def test_a_list_is_sorted_with_no_comment_blank_line_or_duplicate(path: Path) -> None:
    lines = lines_of(path)
    assert lines == sorted(lines), f"{path.name} is not sorted"
    assert len(set(lines)) == len(lines), f"{path.name} names a line twice"
    for line in lines:
        assert line.strip(), f"{path.name} has a blank line"
        assert line == line.strip(), f"{path.name}: {line!r} has spaces around it"
        assert not line.startswith("#"), f"{path.name}: {line!r} is a comment"


def test_the_file_list_names_existing_test_files_by_their_path_from_the_root() -> None:
    lines = lines_of(FILES)
    assert lines, "old_git_files.txt names no file"
    for line in lines:
        assert " " not in line and "::" not in line, f"{line!r} is not a bare path"
        path = Path(line)
        assert not path.is_absolute() and ".." not in path.parts, f"{line!r} is not a path from the root"
        assert path.parts[0] == "tests" and path.name.startswith("test_") and path.suffix == ".py", f"{line!r} is not a test file"
        assert (ROOT / path).is_file(), f"{line!r} does not exist"


def test_the_job_builds_the_oldest_git_and_one_on_each_side_of_the_attr_source_switch() -> None:
    from poisson_repairs.collect import _git

    gits = built_gits()
    assert len(gits) == len(set(gits)) >= 2, f"the old-git job builds {gits}"
    pairs = [tuple(int(part) for part in version.split(".")[:2]) for version in gits]
    assert min(pairs) == _git.OLDEST, f"the oldest git built is {min(pairs)}, and the collector reads with {_git.OLDEST}"
    assert all(pair < _git.ATTR_SOURCE for pair in pairs), f"{gits}: a git with --attr-source is not an old git"
    before = (_git.ATTR_SOURCE[0], _git.ATTR_SOURCE[1] - 1)
    assert before in pairs, f"no git {before[0]}.{before[1]} is built, the last before --attr-source"


def test_the_skip_list_names_a_built_git_and_a_test_in_a_file_the_job_runs() -> None:
    files = set(lines_of(FILES))
    gits = built_gits()
    for line in lines_of(SKIPS):
        version, space, test = line.partition(" ")
        assert space and version in gits, f"{line!r} does not start with a git the job builds: {gits}"
        file, sep, name = test.partition("::")
        assert sep and name, f"{line!r} names no pytest id"
        assert file in files, f"{line!r} is in no file of old_git_files.txt, so it can never run in the job"
