"""What `append` may write to and what it leaves alone: the branch names it takes, a branch
that holds other files, a results file it cannot read, the file target, and the repository's
own state (C8.110, C8.112, C8.113)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Iterator

import pytest

import repairs_action as a
import repairs_hub as hubs
import repairs_world as w
hub = a.hub  # the stand-in GitHub, as a fixture

OTHER = "c0ffee" + "0" * 34
GOOD = a.made_line(head=OTHER, as_of="2023-11-15T00:00:00Z")


@pytest.fixture(scope="module")
def shared(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[w.Repo, a.Origin, Any, Path]]:
    """One town for the refusals of this file: a run that is refused leaves it as it was, and
    each test checks that."""
    base = tmp_path_factory.mktemp("shared")
    with hubs.Hub() as found:
        repo, origin = a.world(base)
        a.serve(found, repo.ids)
        yield repo, origin, found, base


def busy(repo: w.Repo) -> None:
    """Give the repository state a run could disturb: an edit, a staged change, a new file, a
    side branch, a local branch named like the target and a stale remote-tracking ref of it."""
    repo.git("branch", "side-branch", repo.ids[1])
    repo.git("branch", a.TARGET, repo.ids[0])
    repo.git("update-ref", f"refs/remotes/origin/{a.TARGET}", repo.ids[2])
    repo.write("src/app.py", w.lines("edited", 5))
    repo.write("src/staged.py", w.lines("staged", 2))
    repo.git("add", "--", "src/staged.py")
    repo.write("notes/untracked.txt", "kept\n")


# --- C8.112: the name ----------------------------------------------------------------------------------

BAD_NAMES = (
    "main", "+main:main", "--force", "a..b", "x.lock", "has space", "a//b", "ends/", "ends.", ".starts", "/starts", "-starts", "_starts",
    "café", "x" * 201, "", "tilde~1", "colon:x", "caret^", "star*", "back\\slash", "quote'", "dollar$x", "new\nline", "at@{0}",
    "--force-with-lease", "+refs/heads/main",
)
BAD_TARGETS = ("poisson-repairs", "branch", "tag:v1", "elsewhere:results", "Branch:poisson-repairs", ":poisson-repairs")


@pytest.mark.parametrize("name", BAD_NAMES)
def test_c8_112_a_name_outside_the_rule_and_the_measured_branch_are_refused_before_any_git_command(shared: Any, tmp_path: Path, name: str) -> None:
    repo, origin, found, _ = shared
    before, refs, asked = a.local_state(repo), origin.refs(), len(found.requests)
    reason, sentence = a.reason_of(lambda: a.call(repo, found, to=f"branch:{name}", branch="main"))
    assert reason == "to"
    stand = a.StandIn(tmp_path / "stand-in")
    done = a.append(repo, found, "--branch", "main", f"--to=branch:{name}", env=stand.env)
    assert w.refused(done) == sentence
    assert stand.calls() == []
    assert len(found.requests) == asked
    assert a.local_state(repo) == before and origin.refs() == refs


@pytest.mark.parametrize("to", BAD_TARGETS)
def test_c8_112_a_target_that_is_neither_a_branch_nor_a_file_is_refused(shared: Any, tmp_path: Path, to: str) -> None:
    repo, origin, found, _ = shared
    before, refs = a.local_state(repo), origin.refs()
    reason, sentence = a.reason_of(lambda: a.call(repo, found, to=to, branch="main"))
    assert reason == "to"
    stand = a.StandIn(tmp_path / "stand-in")
    done = a.append(repo, found, "--branch", "main", f"--to={to}", env=stand.env)
    assert w.refused(done) == sentence
    assert stand.calls() == []
    assert a.local_state(repo) == before and origin.refs() == refs


def test_c8_112_the_measured_branch_is_refused_when_it_is_the_one_checked_out(shared: Any, tmp_path: Path) -> None:
    repo, origin, found, _ = shared
    before, refs = a.local_state(repo), origin.refs()
    assert a.reason_of(lambda: a.call(repo, found, to="branch:main"))[0] == "to"
    stand = a.StandIn(tmp_path / "stand-in")
    w.refused(a.append(repo, found, "--to", "branch:main", env=stand.env))
    assert [sub for sub in stand.subs() if sub in a.SIX] == []
    assert a.local_state(repo) == before and origin.refs() == refs


def test_c8_112_a_name_at_the_edge_of_the_rule_is_taken(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    name = "9." + "a_b-c/" * 33
    assert len(name) == 200
    name = name[:-1] + "z"
    a.appended(a.append(repo, hub, "--to", f"branch:{name}"))
    assert origin.tip(name) is not None and len(a.rows(origin.file(name))) == 1


# --- C8.112: what the branch holds ------------------------------------------------------------------------

HELD = {
    "another file beside it": {"results.jsonl": GOOD, "README.md": b"A branch someone keeps.\n"},
    "another file alone": {"notes.txt": b"notes\n"},
    "the file in a folder": {"data/results.jsonl": GOOD},
    "the file and a folder": {"results.jsonl": GOOD, "data/results.jsonl": GOOD},
    "a file of another name": {"results.json": GOOD},
}


@pytest.mark.parametrize("case", sorted(HELD))
def test_c8_112_a_branch_that_holds_anything_but_the_one_file_is_refused_and_left_as_it_was(shared: Any, tmp_path: Path, case: str) -> None:
    repo, origin, found, _ = shared
    name = "held-" + case.replace(" ", "-")
    origin.put(HELD[case], name=name)
    before, refs = a.local_state(repo), origin.refs()
    reason, sentence = a.reason_of(lambda: a.call(repo, found, to=f"branch:{name}"))
    assert reason == "target"
    stand = a.StandIn(tmp_path / "stand-in")
    done = a.append(repo, found, "--to", f"branch:{name}", env=stand.env)
    assert w.refused(done) == sentence
    assert stand.count("push") == 0
    assert a.local_state(repo) == before and origin.refs() == refs


def test_c8_112_the_file_as_a_link_is_refused(shared: Any) -> None:
    repo, origin, found, _ = shared
    blob = origin.git("hash-object", "-w", "--stdin", feed=b"elsewhere.jsonl")
    tree = origin.git("mktree", feed=f"120000 blob {blob}\tresults.jsonl\n".encode())
    origin.git("update-ref", "refs/heads/held-link", origin.git("commit-tree", tree, "-m", "A link"))
    refs = origin.refs()
    assert a.reason_of(lambda: a.call(repo, found, to="branch:held-link"))[0] == "target"
    assert origin.refs() == refs


def test_c8_112_a_code_branch_cannot_be_wiped(shared: Any) -> None:
    repo, origin, found, _ = shared
    origin.git("update-ref", "refs/heads/develop", repo.ids[3])
    refs = origin.refs()
    assert a.reason_of(lambda: a.call(repo, found, to="branch:develop"))[0] == "target"
    w.refused(a.append(repo, found, "--to", "branch:develop"))
    assert origin.refs() == refs and origin.tip("develop") == repo.ids[3]


def test_c8_112_a_repository_with_no_origin_is_refused(tmp_path: Path, hub: Any) -> None:
    repo = a.town(tmp_path / "alone", address=None)
    a.serve(hub, repo.ids)
    assert repo.raw("config", "--get", "remote.origin.url", check=False).returncode == 1
    before = a.local_state(repo)
    reason, sentence = a.reason_of(lambda: a.call(repo, hub, to="branch:poisson-repairs", slug="acme/shop"))
    assert reason == "remote"
    stand = a.StandIn(tmp_path / "stand-in")
    done = a.append(repo, hub, "--repo", "acme/shop", env=stand.env)
    assert w.refused(done) == sentence
    assert stand.count("push") == 0 and stand.count("commit-tree") == 0
    assert a.local_state(repo) == before


# --- C8.112: nothing local moves ---------------------------------------------------------------------------


def test_c8_112_after_a_successful_append_nothing_local_has_moved(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    a.stand_at(repo, 3)
    busy(repo)
    before = a.local_state(repo, pushed=a.TARGET)
    assert before["status"] != b""
    stand = a.StandIn(tmp_path / "stand-in")
    a.appended(a.append(repo, hub, env=stand.env))
    assert a.local_state(repo, pushed=a.TARGET) == before
    # A later append, on top of the branch as origin has it.
    a.stand_at(repo, 4)
    busy_again = a.local_state(repo, pushed=a.TARGET)
    a.appended(a.append(repo, hub, env=stand.env))
    assert a.local_state(repo, pushed=a.TARGET) == busy_again
    # The local branch of the target's name pointed elsewhere: it was neither read nor moved.
    assert repo.head(a.TARGET) == repo.ids[0]
    assert [line["head"] for line in a.rows(origin.file())] == [repo.ids[3], repo.ids[4]]
    commits = origin.commits()
    assert len(commits) == 2 and origin.parents(commits[0]) == []
    # The stand-in git recorded only the read-only subcommands and the six.
    subs = stand.subs()
    assert set(subs) <= set(w.READ_ONLY) | set(a.SIX), sorted(set(subs))
    assert all(name in subs for name in a.SIX)


def test_c8_112_the_branch_is_read_from_origin_and_a_local_branch_of_its_name_is_never_trusted(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    a.stand_at(repo, 2)
    a.appended(a.append(repo, hub))
    first = origin.tip()
    # A local branch and a remote-tracking ref of the name, both holding a results file of their own.
    tree = repo.git("mktree", feed=("100644 blob " + repo.git("hash-object", "-w", "--stdin", feed=GOOD) + "\tresults.jsonl\n").encode())
    stale = repo.git("commit-tree", tree, "-m", "A stale copy")
    repo.git("update-ref", f"refs/heads/{a.TARGET}", stale)
    repo.git("update-ref", f"refs/remotes/origin/{a.TARGET}", stale)
    a.stand_at(repo, 3)
    before = a.local_state(repo, pushed=a.TARGET)
    a.appended(a.append(repo, hub))
    assert a.local_state(repo, pushed=a.TARGET) == before
    assert repo.head(a.TARGET) == stale
    tip = origin.tip()
    assert tip is not None and origin.parents(tip) == [first]
    assert [line["head"] for line in a.rows(origin.file())] == [repo.ids[2], repo.ids[3]]


def test_c8_112_a_refusal_after_reading_origin_moves_nothing_local_the_tracking_ref_included(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    busy(repo)
    origin.put({"results.jsonl": GOOD})
    origin.refuse_pushes()
    before, refs = a.local_state(repo), origin.refs()
    stand = a.StandIn(tmp_path / "stand-in")
    w.refused(a.append(repo, hub, env=stand.env))
    assert stand.count("push") == 1
    assert a.local_state(repo) == before and origin.refs() == refs
    assert set(stand.subs()) <= set(w.READ_ONLY) | set(a.SIX)


# --- C8.110 ------------------------------------------------------------------------------------------------

NO_SCHEMA = json.dumps({key: value for key, value in json.loads(GOOD).items() if key != "schema"}, sort_keys=True).encode() + b"\n"
NEWER = json.dumps({**json.loads(GOOD), "schema": "poisson-repairs.result/2"}, sort_keys=True).encode() + b"\n"
UNREADABLE = {
    "a line that is not JSON": (GOOD + b"{not json\n", "results"),
    "a blank line in the middle": (GOOD + b"\n" + GOOD.replace(b"c0ffee", b"decade"), "results"),
    "a last line with no newline": (GOOD[:-1], "results"),
    "a line that is a JSON list": (GOOD + b"[]\n", "results"),
    "a line with no schema": (GOOD + NO_SCHEMA, "results"),
    "a line of schema 2": (GOOD + NEWER, "newer_results"),
    "a line of schema 2 alone": (NEWER, "newer_results"),
}


@pytest.mark.parametrize("case", sorted(UNREADABLE))
def test_c8_110_a_file_that_cannot_be_read_is_never_written_to(shared: Any, tmp_path: Path, case: str) -> None:
    repo, origin, found, _ = shared
    data, wanted = UNREADABLE[case]
    target = tmp_path / "kept" / "results.jsonl"
    target.parent.mkdir()
    target.write_bytes(data)
    before, refs = a.local_state(repo), origin.refs()
    reason, sentence = a.reason_of(lambda: a.call(repo, found, to=f"file:{target}"))
    assert reason == wanted
    assert w.refused(a.append(repo, found, "--to", f"file:{target}")) == sentence
    assert target.read_bytes() == data
    assert w.names(target.parent) == ["results.jsonl"]
    assert a.local_state(repo) == before and origin.refs() == refs


@pytest.mark.parametrize("case", sorted(UNREADABLE))
def test_c8_110_a_branch_whose_file_cannot_be_read_is_never_written_to(shared: Any, tmp_path: Path, case: str) -> None:
    repo, origin, found, _ = shared
    data, wanted = UNREADABLE[case]
    name = "unreadable-" + case.replace(" ", "-")
    origin.put({"results.jsonl": data}, name=name)
    before, refs = a.local_state(repo), origin.refs()
    reason, sentence = a.reason_of(lambda: a.call(repo, found, to=f"branch:{name}"))
    assert reason == wanted
    stand = a.StandIn(tmp_path / "stand-in")
    assert w.refused(a.append(repo, found, "--to", f"branch:{name}", env=stand.env)) == sentence
    assert stand.count("push") == 0
    assert origin.refs() == refs and origin.file(name) == data
    assert a.local_state(repo) == before


def test_c8_110_an_empty_file_is_appended_to(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    target = tmp_path / "results.jsonl"
    target.write_bytes(b"")
    a.appended(a.append(repo, hub, "--to", f"file:{target}"))
    assert [line["head"] for line in a.rows(target.read_bytes())] == [repo.ids[-1]]
    empty = origin.put({"results.jsonl": b""})
    a.appended(a.append(repo, hub))
    tip = origin.tip()
    assert tip is not None and origin.parents(tip) == [empty]
    assert origin.file() == target.read_bytes()


def test_c8_110_a_file_with_lines_that_can_be_read_is_appended_to(tmp_path: Path, hub: Any) -> None:
    # The control for the cases above: the same first line, whole, is no reason to refuse.
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    target = tmp_path / "results.jsonl"
    target.write_bytes(GOOD)
    a.appended(a.append(repo, hub, "--to", f"file:{target}"))
    data = target.read_bytes()
    assert data.startswith(GOOD) and [line["head"] for line in a.rows(data)] == [OTHER, repo.ids[-1]]


# --- C8.113 ------------------------------------------------------------------------------------------------


def test_c8_113_the_line_is_added_to_the_file_and_nothing_is_committed(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    a.stand_at(repo, 3)
    busy(repo)
    folder = tmp_path / "kept"
    folder.mkdir()
    target = folder / "results.jsonl"
    before, refs = a.local_state(repo), origin.refs()
    stand = a.StandIn(tmp_path / "stand-in")
    report = a.appended(a.append(repo, hub, "--to", f"file:{target}", env=stand.env))
    first = target.read_bytes()
    assert [line["head"] for line in a.rows(first)] == [repo.ids[3]]
    assert report == w.command("report", "--results", os.devnull, cwd=repo.root, env=a.env_for(hub)).out
    assert w.names(folder) == ["results.jsonl"]
    assert a.local_state(repo) == before and origin.refs() == refs
    # It runs none of the six.
    assert [sub for sub in stand.subs() if sub in a.SIX] == []
    assert set(stand.subs()) <= set(w.READ_ONLY)
    # Again at the same head: nothing is added.
    a.already(a.append(repo, hub, "--to", f"file:{target}", env=stand.env))
    assert target.read_bytes() == first
    # At the next head: one more line after the first, whose bytes are unchanged.
    a.stand_at(repo, 4)
    again = a.local_state(repo)
    a.appended(a.append(repo, hub, "--to", f"file:{target}", env=stand.env))
    data = target.read_bytes()
    assert data.startswith(first) and [line["head"] for line in a.rows(data)] == [repo.ids[3], repo.ids[4]]
    assert a.local_state(repo) == again and origin.refs() == refs
    assert [sub for sub in stand.subs() if sub in a.SIX] == []


def test_c8_113_the_file_may_be_inside_the_checkout_and_is_still_not_committed(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    before = a.local_state(repo)
    target = repo.root / "results.jsonl"
    a.appended(a.append(repo, hub, "--to", f"file:{target}"))
    after = a.local_state(repo)
    assert after["status"] == b"?? results.jsonl\x00"
    assert {key: value for key, value in after["tree"].items() if key != "results.jsonl"} == before["tree"]
    for key in ("HEAD", "branch", "index", "refs", "stash"):
        assert after[key] == before[key]


#: Every rename fails, as on a disk that refuses it.
NO_RENAME = '''
import os
def _refuse(*args, **more):
    raise OSError(28, "the rename was refused")
os.rename = _refuse
os.replace = _refuse
os.link = _refuse
'''


@pytest.mark.parametrize("held", [GOOD, None], ids=["a file is there", "no file is there"])
def test_c8_113_with_the_rename_made_to_fail_the_old_file_is_unchanged_and_no_temporary_file_is_left(tmp_path: Path, hub: Any, held: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    folder = tmp_path / "kept"
    folder.mkdir()
    target = folder / "results.jsonl"
    if held is not None:
        target.write_bytes(held)
    names = w.names(folder)
    done, _ = w.fresh_command("append", "--to", f"file:{target}", cwd=repo.root, report=tmp_path / "seen.json", preamble=NO_RENAME, env=a.env_for(hub))
    assert done.code == 1, (done.code, done.out, done.err)
    assert done.raw_out == b""
    assert done.err.startswith("poisson-repairs: ") and done.err.count("\n") == 1
    assert w.names(folder) == names
    assert (target.read_bytes() if target.exists() else None) == held
    # The control: with the rename left alone, the same run writes the line.
    a.appended(a.append(repo, hub, "--to", f"file:{target}"))
    assert target.read_bytes().startswith(held or b"") and len(a.rows(target.read_bytes())) == (2 if held else 1)


def test_c8_113_a_path_whose_folder_does_not_exist_is_refused(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    target = tmp_path / "no-such-folder" / "results.jsonl"
    before = a.local_state(repo)
    reason, sentence = a.reason_of(lambda: a.call(repo, hub, to=f"file:{target}"))
    assert reason == "out"
    assert w.refused(a.append(repo, hub, "--to", f"file:{target}")) == sentence
    assert not target.parent.exists()
    assert a.local_state(repo) == before
