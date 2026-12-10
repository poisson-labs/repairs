"""`poisson-repairs confirm`: one line written into the working tree, and nothing committed
(C8.101)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import repairs_hub as hubs
import repairs_report as r
import repairs_world as w

FILE = ".poisson/repairs/confirmed.jsonl"
RECORDED = "Recorded. It is counted once .poisson/repairs/confirmed.jsonl is committed on the measured branch.\n"
ALREADY = "Already recorded.\n"


def line(a: str, b: str) -> bytes:
    return b'{"from": "' + a.encode() + b'", "to": "' + b.encode() + b'"}\n'


def git_state(repo: w.Repo) -> dict[str, Any]:
    return {
        "head": repo.git("rev-parse", "HEAD"), "refs": repo.git("for-each-ref"), "symbolic": repo.git("symbolic-ref", "HEAD"),
        "index": repo.git("ls-files", "--stage"), "folder": w.snapshot(repo.root / ".git"),
    }


def reason_of(call: Any) -> tuple[str, str]:
    rp = r.rp()
    with pytest.raises(rp.ReportError) as caught:
        call()
    return caught.value.reason, str(caught.value)


def test_c8_101_confirm_writes_one_line_and_says_recorded(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    assert not repo.path(".poisson").exists()
    before = git_state(repo)
    done = r.cli("confirm", ids[2], ids[1], cwd=repo.root)
    assert (done.code, done.out, done.raw_err) == (0, RECORDED, b"")
    assert repo.path(FILE).read_bytes() == line(ids[2], ids[1])
    assert w.names(repo.root / ".poisson") == ["repairs", "repairs/confirmed.jsonl"], "no temporary file is left"
    assert git_state(repo) == before, "HEAD, the index and every ref are as they were"
    assert repo.git("status", "--porcelain") == "?? .poisson/"
    assert r.rp().load_pairs(repo.path(FILE).read_bytes(), kind="confirmed") == ((ids[2], ids[1]),)


def test_c8_101_run_again_it_says_already_recorded_and_the_file_is_unchanged(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    assert r.cli("confirm", ids[2], ids[1], cwd=repo.root).out == RECORDED
    kept = w.snapshot(repo.root)
    again = r.cli("confirm", ids[2], ids[1], cwd=repo.root)
    assert (again.code, again.out, again.raw_err) == (0, ALREADY, b"")
    assert w.snapshot(repo.root) == kept
    # Another pair is appended after the first.
    more = r.cli("confirm", ids[4], ids[0], cwd=repo.root)
    assert (more.code, more.out) == (0, RECORDED)
    assert repo.path(FILE).read_bytes() == line(ids[2], ids[1]) + line(ids[4], ids[0])
    assert r.cli("confirm", ids[2], ids[1], cwd=repo.root).out == ALREADY
    assert r.cli("confirm", ids[4], ids[0], cwd=repo.root).out == ALREADY
    assert w.names(repo.root / ".poisson") == ["repairs", "repairs/confirmed.jsonl"]


def test_c8_101_the_call_returns_whether_a_line_was_written(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    rp = r.rp()
    assert rp.confirm(repo.root, branch=None, repairing=ids[3], repaired=ids[0]) is True
    assert rp.confirm(repo.root, branch=None, repairing=ids[3], repaired=ids[0]) is False
    assert rp.confirm(str(repo.root), branch="main", repairing=ids[5], repaired=ids[4]) is True
    assert repo.path(FILE).read_bytes() == line(ids[3], ids[0]) + line(ids[5], ids[4])


def test_c8_101_the_folder_is_made_when_missing_and_used_when_there(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    repo.write(".poisson/repairs/suggestions.jsonl", "")
    assert r.cli("confirm", ids[2], ids[1], cwd=repo.root).code == 0
    assert w.names(repo.root / ".poisson") == ["repairs", "repairs/confirmed.jsonl", "repairs/suggestions.jsonl"]
    other = r.street(tmp_path / "other")
    other.write(".poisson/repairs.toml", "")
    assert r.cli("confirm", ids[2], ids[1], cwd=other.root).code == 0
    assert other.path(FILE).read_bytes() == line(ids[2], ids[1])
    # An empty file is the same as none.
    third = r.street(tmp_path / "third")
    third.write(FILE, "")
    assert r.cli("confirm", ids[2], ids[1], cwd=third.root).out == RECORDED
    assert third.path(FILE).read_bytes() == line(ids[2], ids[1])


def test_c8_101_the_file_is_the_working_trees_wherever_the_command_is_run(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    assert r.cli("confirm", ids[2], ids[1], cwd=repo.root / "src").out == RECORDED
    assert repo.path(FILE).read_bytes() == line(ids[2], ids[1])
    assert not (repo.root / "src" / ".poisson").exists()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    assert r.cli("confirm", ids[4], ids[3], "--checkout", repo.root, cwd=elsewhere).out == RECORDED
    assert repo.path(FILE).read_bytes() == line(ids[2], ids[1]) + line(ids[4], ids[3])
    assert w.names(elsewhere) == []


def refusals(repo: w.Repo, ids: list[str], stranger: str) -> dict[str, tuple[str, str]]:
    return {
        "a short id": (ids[2][:12], ids[1]),
        "a short id second": (ids[2], ids[1][:7]),
        "an id in capitals": (ids[2].upper(), ids[1]),
        "a branch name": ("main", ids[1]),
        "the same id twice": (ids[2], ids[2]),
        "no landing of the branch": (stranger, ids[1]),
        "no landing of the branch second": (ids[2], stranger),
        "the other way round": (ids[1], ids[2]),
    }


def with_side_branch(root: Path) -> tuple[w.Repo, list[str], str]:
    """The street, with a merged side branch: the commit the merge brought is on the branch's
    history and is no landing of it."""
    repo = r.street(root)
    repo.branch("side")
    brought = repo.commit("Side work", {"src/side.py": "side\n"}, at=w.T0 + 51 * w.DAY)
    repo.checkout("main")
    repo.tick(w.T0 + 52 * w.DAY - w.HOUR)
    repo.merge("side", "Merge the side work")
    return repo, repo.first_parent(), brought


@pytest.mark.parametrize("case", ["a short id", "a short id second", "an id in capitals", "a branch name", "the same id twice", "no landing of the branch", "no landing of the branch second", "the other way round"])
def test_c8_101_a_pair_that_is_not_one_is_refused_and_nothing_is_written(tmp_path: Path, case: str) -> None:
    repo, ids, brought = with_side_branch(tmp_path / "shop")
    a, b = refusals(repo, ids, brought)[case]
    before = w.snapshot(tmp_path)
    done = r.cli("confirm", a, b, cwd=repo.root)
    sentence = w.refused(done)
    assert w.snapshot(tmp_path) == before
    assert not repo.path(".poisson").exists()
    reason, said = reason_of(lambda: r.rp().confirm(repo.root, branch=None, repairing=a, repaired=b))
    assert reason == "pair" and said == sentence
    # No id is in the message, whole or cut short.
    for held in (ids[1], ids[2], brought):
        assert held[:7] not in done.err.lower()


def test_c8_101_an_id_that_is_on_no_branch_at_all_is_refused(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    before = w.snapshot(tmp_path)
    for a, b in (("f" * 40, ids[1]), (ids[2], "0" * 40)):
        w.refused(r.cli("confirm", a, b, cwd=repo.root))
    assert w.snapshot(tmp_path) == before


def test_c8_101_the_sentence_says_which_of_the_four(tmp_path: Path) -> None:
    repo, ids, brought = with_side_branch(tmp_path / "shop")
    cases = refusals(repo, ids, brought)
    said = {case: w.refused(r.cli("confirm", a, b, cwd=repo.root)) for case, (a, b) in cases.items()}
    assert said["a short id"] == said["a short id second"] == said["an id in capitals"] == said["a branch name"]
    assert said["no landing of the branch"] == said["no landing of the branch second"]
    four = {said["a short id"], said["the same id twice"], said["no landing of the branch"], said["the other way round"]}
    assert len(four) == 4
    # For the last it says the order is repairing first.
    assert "repairing" in said["the other way round"] and "first" in said["the other way round"]


def test_c8_101_earlier_means_branch_order_not_time(tmp_path: Path) -> None:
    # A landing whose clock is a day behind the one before it is still the later landing.
    repo = w.Repo(tmp_path / "shop")
    first = repo.commit("Start", {"a.py": "a\n"}, at=w.T0 + 2 * w.DAY)
    second = repo.commit("Next", {"a.py": "b\n"}, at=w.T0 + 2 * w.DAY - w.HOUR)
    assert r.cli("confirm", second, first, cwd=repo.root).out == RECORDED
    w.refused(r.cli("confirm", first, second, cwd=repo.root))
    assert repo.path(FILE).read_bytes() == line(second, first)


@pytest.mark.parametrize("held", [
    b"not a pair\n",
    b'{"from": "QXSECRET"}\n',
    b'{"from": "%s", "to": "%s", "name": "QXSECRET"}\n' % (b"a" * 40, b"b" * 40),
    b'{"from": "%s", "to": "%s"}' % (b"a" * 40, b"b" * 40),
    b"\xff\xfe\n",
])
def test_c8_101_a_file_that_breaks_the_form_is_refused_and_left_byte_for_byte(tmp_path: Path, held: bytes) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    repo.write(FILE, held)
    before = w.snapshot(tmp_path)
    done = r.cli("confirm", ids[2], ids[1], cwd=repo.root)
    sentence = w.refused(done)
    assert "QXSECRET" not in done.err
    assert w.snapshot(tmp_path) == before
    assert repo.path(FILE).read_bytes() == held
    reason, said = reason_of(lambda: r.rp().confirm(repo.root, branch=None, repairing=ids[2], repaired=ids[1]))
    assert reason == "confirmed" and said == sentence


def test_c8_101_it_reads_the_branch_named_and_nothing_of_github(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    repo.branch("release", ids[2])
    extra = repo.commit("Release work", {"src/release.py": "x\n"}, at=w.T0 + 60 * w.DAY)
    with hubs.Hub() as hub:
        env = {"GITHUB_API_URL": hub.url, "GITHUB_TOKEN": "a-token"}
        # On `release` the new commit is a landing; number 4 of `main` is not.
        assert r.cli("confirm", extra, ids[1], cwd=repo.root, env=env).out == RECORDED
        w.refused(r.cli("confirm", ids[4], ids[1], cwd=repo.root, env=env))
        assert r.cli("confirm", ids[4], ids[1], "--branch", "main", cwd=repo.root, env=env).out == RECORDED
        w.refused(r.cli("confirm", extra, ids[1], "--branch", "main", cwd=repo.root, env=env))
        assert hub.requests == []
    assert repo.path(FILE).read_bytes() == line(extra, ids[1]) + line(ids[4], ids[1])
    # No address that answers, no token: it still runs.
    assert r.cli("confirm", ids[2], ids[0], "--branch", "main", cwd=repo.root).out == RECORDED


@pytest.mark.parametrize("args", [[], ["{2}"], ["{2}", "{1}", "{0}"], ["{2}", "{1}", "--offline"], ["{2}", "{1}", "--repo", "acme/shop"], ["{2}", "{1}", "--json"]])
def test_c8_101_a_wrong_command_line_exits_2(tmp_path: Path, args: list[str]) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    given = [arg.format(*ids) for arg in args]
    done = r.cli("confirm", *given, cwd=repo.root)
    assert done.code == 2 and done.raw_out == b""
    assert not repo.path(".poisson").exists()
    assert r.cli("confirm", ids[2], ids[1], cwd=repo.root).code == 0, "the line with two ids and no more runs"


def test_c8_101_a_collect_refusal_is_confirms_too(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    bare = tmp_path / "not-a-repository"
    bare.mkdir()
    a, b = "a" * 40, "b" * 40
    w.refused(r.cli("confirm", a, b, cwd=bare, env={"GIT_CEILING_DIRECTORIES": str(tmp_path)}))
    assert w.names(bare) == []


def test_c8_101_the_written_line_is_the_one_report_reads_once_committed(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    assert r.cli("confirm", ids[3], ids[0], cwd=repo.root).code == 0
    repo.git("add", "--", FILE)
    repo.commit("Record it", staged=True, at=w.T0 + 51 * w.DAY)
    doc = r.json_line(r.cli("report", "--offline", "--json", cwd=repo.root))
    assert [(link["from"], link["to"], link["days"]) for link in doc["new_links"] if link["basis"] == "confirmed"] == [(ids[3], ids[0], 3.0)]
    assert json.loads(repo.path(FILE).read_text(encoding="ascii")) == {"from": ids[3], "to": ids[0]}
