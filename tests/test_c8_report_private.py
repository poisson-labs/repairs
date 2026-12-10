"""Nothing private is in what `report`, `candidates` and `confirm` print, on a run that succeeds
and on each refusal (C8.103).

The repository and GitHub's answers are the ones the collectors' own privacy test builds: a
marker in every name, address, message, line of code, path, side branch and field of a pull
request that the collector must not keep.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import repairs_hub as hubs
import repairs_report as r
import repairs_world as w
import test_c8_private as private

SECRET = "QXSECRETLINE"
MARKS = private.MARKS


def clean(done: w.Done, *, where: str) -> w.Done:
    private.clean(done.raw_out, done.raw_err, where=where)
    for blob in (done.out, done.err):
        assert SECRET.lower() not in blob.lower(), where
    return done


def marked(tmp_path: Path, *, files: dict[str, Any] | None = None) -> w.Repo:
    """The collectors' marked repository, with a landing fifty days on so the rest have matured,
    and `files` committed in it."""

    def more(repo: w.Repo) -> None:
        path = f"src/{MARKS['file path']}/app.py"
        repo.commit(f"Later {MARKS['commit subject']}", {path: w.lines("app", 4) + MARKS["added line"] + "\n", **(files or {})},
                    body=MARKS["commit body"], env=private.WHO, at=w.T0 + 50 * w.DAY)

    return private.build(tmp_path, extra=more)


def run(tmp_path: Path, repo: w.Repo, *args: Any, env: dict[str, str] | None = None) -> w.Done:
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    return clean(r.cli(*args, "--checkout", repo.root, cwd=work, env=env), where=" ".join(str(a) for a in args[:2]))


def test_c8_103_runs_that_succeed_offline_say_nothing_private(tmp_path: Path) -> None:
    repo = marked(tmp_path)
    ids = repo.first_parent()
    repo.write(".poisson/repairs/suggestions.jsonl", json.dumps({"from": ids[2], "to": ids[0]}) + "\n")
    plain = run(tmp_path, repo, "report", "--offline", "--inferred")
    assert plain.code == 0 and "Suggested, not counted" in r.blocks(plain.out)
    doc = run(tmp_path, repo, "report", "--offline", "--json", "--inferred")
    assert r.json_line(doc)["landings"]["all"] == 4
    listed = run(tmp_path, repo, "candidates", "--offline")
    assert listed.code == 0 and listed.out != ""
    done = run(tmp_path, repo, "confirm", ids[2], ids[0])
    assert done.code == 0 and done.out.startswith("Recorded.")
    again = run(tmp_path, repo, "confirm", ids[2], ids[0])
    assert again.out == "Already recorded.\n"
    for name in w.names(repo.root / ".poisson"):
        if (repo.root / ".poisson" / name).is_file():
            private.clean((repo.root / ".poisson" / name).read_bytes(), where=name)


def test_c8_103_runs_that_succeed_with_github_read_say_nothing_private(tmp_path: Path) -> None:
    repo = marked(tmp_path)
    with hubs.Hub() as hub:
        private.serve(hub, repo)
        env = {"GITHUB_API_URL": hub.url, "REPAIRS_TEST_TOKEN": MARKS["token"]}
        plain = run(tmp_path, repo, "report", "--token-env", "REPAIRS_TEST_TOKEN", "--inferred", env=env)
        doc = run(tmp_path, repo, "report", "--token-env", "REPAIRS_TEST_TOKEN", "--json", env=env)
        listed = run(tmp_path, repo, "candidates", "--token-env", "REPAIRS_TEST_TOKEN", env=env)
        assert hub.requests[0].headers["authorization"] == "Bearer " + MARKS["token"]
    assert plain.code == 0 and listed.code == 0
    got = r.json_line(doc)
    assert got["github"] == "read" and got["landings"]["with_pr"] == 2 and got["labeled"]["near_misses"] == 1
    assert [link["basis"] for link in got["new_links"]] == ["labeled"]
    # What the report may hold is there: the slug, the measured branch, ids, pull request numbers.
    assert "acme/shop" in plain.out and "main" in plain.out and "(#2)" in plain.out


def test_c8_103_another_repos_name_is_printed_nowhere(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    with hubs.Hub() as hub:
        r.serve_street(hub, repo)
        env = {"GITHUB_API_URL": hub.url}
        collected = w.collect(repo, github=w.access(hub.url))
        plain = r.cli("report", "--inferred", cwd=repo.root, env=env)
        doc = r.cli("report", "--json", "--inferred", cwd=repo.root, env=env)
        listed = r.cli("candidates", cwd=repo.root, env=env)
    # The collector kept the other repo's name, as the landings document must.
    assert [(ref.repo, ref.number) for ref in collected.document.landings[5].repairs] == [(None, 40), ("alice/secret-archive", 1)]
    labeled = r.blocks(plain.out)["Labeled repairs"]
    rows = [line for line in labeled if "another repo, #1" in line]
    assert len(rows) == 1 and ids[5] in rows[0]
    assert r.json_line(doc)["labeled"]["unresolved"]["other_repo"] == 1
    for done in (plain, doc, listed):
        assert done.code == 0
        for blob in (done.out.lower(), done.err.lower()):
            assert "alice" not in blob and "secret-archive" not in blob and "secret" not in blob


BAD = {
    "a bad line of the confirmed file": {".poisson/repairs/confirmed.jsonl": f'{{"from": "{SECRET}", "to": "{SECRET}"}}\n'},
    "a line of the confirmed file that is not json": {".poisson/repairs/confirmed.jsonl": f"{'a' * 40} {SECRET}\n"},
    "a bad value of the settings": {".poisson/repairs.toml": f'[report]\nwindow_days = "{SECRET}"\n'},
    "a bad name in the settings": {".poisson/repairs.toml": f'[[process_change]]\nname = " {SECRET}"\nat = 2026-12-10T00:00:00Z\n'},
    "a key the settings do not have": {".poisson/repairs.toml": f'[report]\n{SECRET} = 1\n'},
}


@pytest.mark.parametrize("case", sorted(BAD))
def test_c8_103_a_committed_file_that_is_refused_is_not_quoted(tmp_path: Path, case: str) -> None:
    repo = marked(tmp_path, files=BAD[case])
    for args in (["report", "--offline"], ["report", "--offline", "--json"], ["candidates", "--offline"]):
        done = run(tmp_path, repo, *args)
        sentence = w.refused(done)
        assert len(r.whole_numbers(sentence)) <= 1, "a line number at most"
        if "confirmed" in case:
            assert r.whole_numbers(sentence) in ([], [1])


def test_c8_103_a_bad_line_of_the_confirmed_file_in_the_working_tree_is_not_quoted_by_confirm(tmp_path: Path) -> None:
    repo = marked(tmp_path)
    ids = repo.first_parent()
    good = json.dumps({"from": ids[1], "to": ids[0]}) + "\n"
    repo.write(".poisson/repairs/confirmed.jsonl", good + good + f'{{"from": "{SECRET}"}}\n')
    done = run(tmp_path, repo, "confirm", ids[2], ids[0])
    sentence = w.refused(done)
    assert r.whole_numbers(sentence) == [3], "the number of the first bad line"


def test_c8_103_a_bad_line_of_the_suggestions_file_is_not_quoted(tmp_path: Path) -> None:
    repo = marked(tmp_path)
    ids = repo.first_parent()
    good = json.dumps({"from": ids[1], "to": ids[0]}) + "\n"
    repo.write(".poisson/repairs/suggestions.jsonl", good + f'{{"from": "{ids[2]}", "to": "{ids[0]}", "name": "{SECRET}"}}\n')
    done = run(tmp_path, repo, "report", "--offline")
    sentence = w.refused(done)
    assert r.whole_numbers(sentence) == [2]


@pytest.mark.parametrize("text", [
    f"{SECRET}\n",
    f'{{"schema": "poisson-repairs.result/1", "repo": "{SECRET}"}}\n',
    f'{{"schema": "poisson-repairs.result/2", "repo": "{SECRET}", "note": "{SECRET}"}}\n',
    f'{{"schema": "poisson-repairs.result/1", "note": "{SECRET}"}}',
])
def test_c8_103_a_bad_line_of_the_results_file_is_not_quoted(tmp_path: Path, text: str) -> None:
    repo = marked(tmp_path)
    folder = tmp_path / MARKS["out folder"]
    folder.mkdir()
    results = folder / "results.jsonl"
    results.write_text(text, encoding="utf-8")
    for more in ([], ["--json"]):
        done = run(tmp_path, repo, "report", "--offline", "--results", results, *more)
        sentence = w.refused(done)
        assert len(r.whole_numbers(sentence)) <= 1
    assert results.read_text(encoding="utf-8") == text


def test_c8_103_each_other_refusal_says_nothing_private(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = marked(tmp_path)
    ids = repo.first_parent()
    side = repo.git("rev-parse", MARKS["side branch"])
    # A branch that is not there, a repo that is no slug, an address that is none, a pair that is none.
    for args in (
        ["report", "--offline", "--branch", MARKS["asked branch"]],
        ["report", "--offline", "--json", "--repo", MARKS["address"]],
        ["candidates", "--offline", "--branch", MARKS["asked branch"]],
        ["confirm", ids[0], ids[2]],
        ["confirm", ids[2], side],
        ["confirm", ids[2], MARKS["asked branch"]],
        ["confirm", ids[2], ids[0], "--branch", MARKS["asked branch"]],
    ):
        w.refused(run(tmp_path, repo, *args))
    # GitHub cannot be read: the token and the address are in no message.
    env = {"GITHUB_API_URL": f"https://{MARKS['address']}.invalid:1", "REPAIRS_TEST_TOKEN": MARKS["token"]}
    for args in (["report"], ["report", "--json"], ["candidates"]):
        w.refused(run(tmp_path, repo, *args, "--token-env", "REPAIRS_TEST_TOKEN", env=env))
    # A folder that is no repository.
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    bare = tmp_path / MARKS["checkout folder"] / "bare"
    bare.mkdir()
    for args in (["report", "--offline"], ["candidates", "--offline"], ["confirm", ids[2], ids[0]]):
        done = clean(r.cli(*args, "--checkout", bare, cwd=tmp_path, env={"GIT_CEILING_DIRECTORIES": str(tmp_path)}), where="no repository")
        w.refused(done)


def test_c8_103_a_git_command_that_fails_says_one_fixed_sentence(tmp_path: Path) -> None:
    repo = marked(tmp_path)
    ids = repo.first_parent()
    env, _ = w.stand_in_git(tmp_path / "bin")
    for sub in ("cat-file", "rev-list", "rev-parse"):
        failing = {**env, "REPAIRS_TEST_GIT_FAIL": sub, "REPAIRS_TEST_GIT_SAY": MARKS["git error"]}
        for args in (["report", "--offline"], ["report", "--offline", "--json"], ["candidates", "--offline"], ["confirm", ids[2], ids[0]]):
            done = run(tmp_path, repo, *args, env=failing)
            assert done.code == 1 and done.raw_out == b"", (sub, args)
            assert done.err.startswith("poisson-repairs: ") and done.err.count("\n") == 1
    assert not repo.path(".poisson").exists()


def test_c8_103_the_call_says_nothing_private_either(tmp_path: Path) -> None:
    repo = marked(tmp_path, files={".poisson/repairs/confirmed.jsonl": f'{{"from": "{SECRET}"}}\n'})
    rp = r.rp()
    with pytest.raises(rp.ReportError) as caught:
        rp.gather(repo.root, repo=None, branch=None, github=None)
    assert caught.value.reason == "confirmed"
    said = w.said(caught.value)
    private.clean(said, where="exception text")
    assert SECRET not in said
