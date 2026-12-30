"""`poisson-repairs report`: what it prints, its options and its refusals; and an empty branch
(C8.93, C8.99)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import repairs_hub as hubs
import repairs_report as r
import repairs_world as w


def call(repo: w.Repo, *, github: Any = None, inferred: bool = False, earlier: Any = None) -> Any:
    rp = r.rp()
    given = rp.gather(repo.root, repo=None, branch=None, github=github)
    return rp.report(given, inferred=inferred, earlier=earlier)


# --- C8.93 ----------------------------------------------------------------------------------------------


def test_c8_93_report_prints_the_plain_report_and_exits_0(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    done = r.cli("report", "--offline", cwd=repo.root)
    assert done.code == 0, done.err
    assert done.raw_err == b""
    assert done.out == r.rp().render(call(repo))
    found = r.blocks(done.out)
    assert list(found) == list(r.ALWAYS)
    assert found["Labeled repairs"] == [r.sentence(2), r.sentence(3)]
    first = "\n".join(found["Repairs report"])
    ids = repo.first_parent()
    assert "acme/shop" in first and ids[-1] in first and "2024-01-03T22:13:20Z" in first
    assert set(r.whole_numbers(first)) == {30, 6, 5}
    assert "Defect rate: " + r.rate_line(1, 5) in found["Reverts"]
    assert any(ids[4] in line and ids[3] in line and "1.0" in line for line in found["Reverts"])


def test_c8_93_report_json_prints_exactly_the_line_and_one_newline(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    done = r.cli("report", "--offline", "--json", cwd=repo.root)
    assert done.code == 0 and done.raw_err == b""
    made = call(repo)
    assert done.out == made.line + "\n"
    doc = r.json_line(done)
    ids = repo.first_parent()
    assert tuple(sorted(doc)) == r.RESULT_KEYS
    assert (doc["repo"], doc["branch"], doc["head"], doc["as_of"]) == ("acme/shop", "main", ids[-1], "2024-01-03T22:13:20Z")
    assert doc["github"] == "not_read" and doc["labeled"] is None
    assert doc["landings"] == {"all": 6, "matured": 5, "with_pr": None, "oldest": "2023-11-14T22:13:20Z"}
    assert doc["revert"]["rate"] == r.rate(1, 5)
    assert [(link["from"], link["to"], link["basis"], link["days"]) for link in doc["new_links"]] == [(ids[4], ids[3], "revert", 1.0)]
    assert done.raw_out.isascii()


def test_c8_93_with_github_read_the_labeled_numbers_are_there(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    with hubs.Hub() as hub:
        r.serve_street(hub, repo)
        env = {"GITHUB_API_URL": hub.url, "REPAIRS_TEST_TOKEN": "a-token"}
        done = r.cli("report", "--json", "--token-env", "REPAIRS_TEST_TOKEN", cwd=repo.root, env=env)
        plain = r.cli("report", "--token-env", "REPAIRS_TEST_TOKEN", cwd=repo.root, env=env)
        assert hub.requests[0].headers["authorization"] == "Bearer a-token"
        made = call(repo, github=w.access(hub.url, "a-token"))
    doc = r.json_line(done)
    assert done.out == made.line + "\n" and plain.out == r.rp().render(made)
    assert doc["github"] == "read" and doc["landings"] == {"all": 6, "matured": 5, "with_pr": 5, "oldest": "2023-11-14T22:13:20Z"}
    assert doc["labeled"]["rate"] == r.rate(1, 5)
    assert (doc["labeled"]["repairing"], doc["labeled"]["issue_repairs"], doc["labeled"]["near_misses"]) == (2, 1, 1)
    assert doc["labeled"]["unresolved"]["issue"] == 1 and doc["labeled"]["unresolved"]["other_repo"] == 1
    assert [(link["from"], link["to"], link["from_pr"], link["to_pr"], link["basis"]) for link in doc["new_links"]] == [
        (ids[2], ids[1], 2, 1, "labeled"), (ids[4], ids[3], 4, 3, "revert"),
    ]
    found = r.blocks(plain.out)
    assert "Defect rate: " + r.rate_line(1, 5) in found["Labeled repairs"]
    assert any(f"{ids[2]} (#2)" in line and f"{ids[1]} (#1)" in line for line in found["Labeled repairs"])
    assert any("another repo, #1" in line for line in found["Labeled repairs"])
    assert set(r.whole_numbers("\n".join(found["Repairs report"]))) == {30, 6, 5}


def test_c8_93_the_five_options_of_collect_mean_what_they_mean_there(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    repo.branch("release", repo.first_parent()[2])
    repo.checkout("main")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    here = r.json_line(r.cli("report", "--offline", "--json", cwd=repo.root))
    there = r.cli("report", "--offline", "--json", "--checkout", repo.root, cwd=elsewhere)
    assert there.out == json.dumps(here, sort_keys=True) + "\n"
    named = r.json_line(r.cli("report", "--offline", "--json", "--repo", "Other/Name", "--branch", "release", "--checkout", repo.root, cwd=elsewhere))
    assert (named["repo"], named["branch"], named["head"]) == ("Other/Name", "release", repo.first_parent()[2])
    assert named["landings"]["all"] == 3
    # Without --offline GitHub is read or the run is refused: nothing answers at the closed port.
    w.refused(r.cli("report", "--json", cwd=repo.root))
    w.refused(r.cli("report", cwd=repo.root))


@pytest.mark.parametrize("extra", [["--out", "landings.json"], ["--window-days", "45"], ["--min-lines", "2"], ["--as-of", "2024-01-01T00:00:00Z"], ["extra"]])
def test_c8_93_an_option_report_does_not_have_exits_2(tmp_path: Path, extra: list[str]) -> None:
    repo = r.street(tmp_path / "shop")
    before = w.snapshot(tmp_path)
    for more in ([], ["--json"]):
        assert r.cli("report", "--offline", *more, cwd=repo.root).code == 0, "the line without it runs"
        done = r.cli("report", "--offline", *more, *extra, cwd=repo.root)
        assert done.code == 2, (done.code, done.err)
        assert done.raw_out == b""
        assert "usage" in done.err.lower()
    assert w.snapshot(tmp_path) == before


def test_c8_93_inferred_turns_rule_three_on_for_this_run(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    off = r.json_line(r.cli("report", "--offline", "--json", cwd=repo.root))
    on = r.json_line(r.cli("report", "--offline", "--json", "--inferred", cwd=repo.root))
    assert off["inferred"] == {"on": False} and off["escapes"]["inferred"] is None
    assert on["inferred"]["on"] is True
    assert on["inferred"]["low"] == r.rate(1, 5) and on["inferred"]["high"] == r.rate(2, 5)
    assert [(link["from"], link["to"], link["basis"]) for link in on["new_links"]] == [(ids[2], ids[1], "inferred"), (ids[4], ids[3], "revert")]
    plain = r.cli("report", "--offline", "--inferred", cwd=repo.root)
    assert "Inferred from code alone" in r.blocks(plain.out)
    assert "Inferred from code alone" not in r.blocks(r.cli("report", "--offline", cwd=repo.root).out)


def test_c8_93_results_names_a_file_that_is_only_read(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop", files={".poisson/repairs.toml": r.PROCESS})
    results = tmp_path / "results.jsonl"
    with hubs.Hub() as hub:
        r.serve_street(hub, repo)
        env = {"GITHUB_API_URL": hub.url}
        none = r.json_line(r.cli("report", "--json", cwd=repo.root, env=env))
        results.write_bytes(b"")
        first = r.cli("report", "--json", "--results", results, cwd=repo.root, env=env)
        assert results.read_bytes() == b""
        results.write_bytes(first.raw_out)
        again = r.cli("report", "--json", "--results", results, cwd=repo.root, env=env)
        plain = r.cli("report", "--results", results, cwd=repo.root, env=env)
        made = call(repo, github=w.access(hub.url), earlier=first.raw_out)
    assert results.read_bytes() == first.raw_out
    assert (none["comparisons"][0]["first_seen"], none["comparisons"][0]["hindsight"]) == (None, None)
    doc = r.json_line(first)
    assert (doc["comparisons"][0]["first_seen"], doc["comparisons"][0]["hindsight"]) == (doc["as_of"], True)
    assert doc["comparisons"][0]["at"] == "2023-11-17T00:00:00Z"
    # A file that already holds this head's line gives that line again.
    assert again.out == first.out == made.line + "\n"
    assert r.sentence(10) in plain.out and r.sentence(9) not in plain.out


def bad_results(tmp_path: Path, kind: str) -> list[str]:
    path = tmp_path / "results.jsonl"
    good = {"schema": "poisson-repairs.result/1"}
    path.write_text({"corrupt": "QXSECRET not a result\n", "no newline": json.dumps(good), "newer": json.dumps({**good, "schema": "poisson-repairs.result/2"}) + "\n"}[kind], encoding="utf-8")
    return ["--results", str(path)]


REFUSALS = {
    "config": ({".poisson/repairs.toml": "[report]\nwindow_days = 0\n"}, None, None, "config"),
    "config, a change with no offset": ({".poisson/repairs.toml": '[[process_change]]\nname = "x"\nat = 2026-12-10T00:00:00\n'}, None, None, "config"),
    "confirmed": ({".poisson/repairs/confirmed.jsonl": '{"from": "QXSECRET"}\n'}, None, None, "confirmed"),
    "suggestions": (None, '{"from": "QXSECRET", "to": "x", "name": "y"}\n', None, "suggestions"),
    "results, corrupt": (None, None, "corrupt", "results"),
    "results, no final newline": (None, None, "no newline", "results"),
    "newer results": (None, None, "newer", "newer_results"),
}


@pytest.mark.parametrize("case", sorted(REFUSALS))
def test_c8_93_each_refusal_is_one_line_exit_1_and_nothing_written(tmp_path: Path, case: str) -> None:
    files, suggestions, results, reason = REFUSALS[case]
    repo = r.street(tmp_path / "shop", files=files)
    if suggestions is not None:
        repo.write(".poisson/repairs/suggestions.jsonl", suggestions)
    more = bad_results(tmp_path, results) if results else []
    before = w.snapshot(tmp_path)
    plain = r.cli("report", "--offline", *more, cwd=repo.root)
    sentence = w.refused(plain)
    assert "QXSECRET" not in plain.err
    assert w.snapshot(tmp_path) == before
    if reason != "suggestions":
        # The document is refused the same way; only the plain report reads the suggestions file.
        assert w.refused(r.cli("report", "--offline", "--json", *more, cwd=repo.root)) == sentence
        assert w.snapshot(tmp_path) == before
    rp = r.rp()
    with pytest.raises(rp.ReportError) as caught:
        given = rp.gather(repo.root, repo=None, branch=None, github=None)
        earlier = Path(more[1]).read_bytes() if more else None
        rp.report(given, inferred=False, earlier=earlier)
    assert caught.value.reason == reason
    assert str(caught.value) == sentence


def test_c8_93_the_refusals_have_sentences_of_their_own(tmp_path: Path) -> None:
    said = {}
    for case, (files, suggestions, results, _) in REFUSALS.items():
        repo = r.street(tmp_path / case.replace(" ", "-").replace(",", "") / "shop", files=files)
        if suggestions is not None:
            repo.write(".poisson/repairs/suggestions.jsonl", suggestions)
        more = bad_results(repo.root.parent, results) if results else []
        said[case] = w.refused(r.cli("report", "--offline", *more, cwd=repo.root))
    assert len({said["config"], said["confirmed"], said["suggestions"], said["results, corrupt"], said["newer results"]}) == 5


def test_c8_93_a_collect_refusal_is_reports_refusal_too(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    for args in (["--branch", "no-such-branch"], ["--repo", "not a slug"], ["--checkout", str(tmp_path / "missing")]):
        want = w.refused(w.command("collect", "--out", tmp_path / "out.json", "--offline", *args, cwd=repo.root), out=tmp_path / "out.json")
        assert w.refused(r.cli("report", "--offline", *args, cwd=repo.root)) == want
        assert w.refused(r.cli("report", "--offline", "--json", *args, cwd=repo.root)) == want


def test_c8_93_the_build_still_has_collect_and_the_version(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    out = tmp_path / "landings.json"
    assert w.command("collect", "--out", out, "--offline", cwd=repo.root).line()["landings"] == 6
    done = r.cli("--version", cwd=tmp_path)
    assert done.code == 0 and done.out.startswith("poisson-repairs ")
    assert r.cli(cwd=tmp_path).code == 2 and r.cli("no-such-command", cwd=tmp_path).code == 2


# --- C8.99 ----------------------------------------------------------------------------------------------


def empty(root: Path) -> w.Repo:
    return w.Repo(root)


@pytest.mark.parametrize("args", [["report"], ["report", "--json"], ["report", "--inferred"], ["candidates"]])
def test_c8_99_an_empty_branch_is_refused(tmp_path: Path, args: list[str]) -> None:
    repo = empty(tmp_path / "shop")
    results = tmp_path / "results.jsonl"
    results.write_bytes(b"")
    before = w.snapshot(tmp_path)
    sentence = w.refused(r.cli(*args, "--offline", cwd=repo.root))
    assert w.snapshot(tmp_path) == before
    if args[0] == "report":
        assert w.refused(r.cli(*args, "--offline", "--results", results, cwd=repo.root)) == sentence
    with hubs.Hub() as hub:
        assert w.refused(r.cli(*args, cwd=repo.root, env={"GITHUB_API_URL": hub.url})) == sentence
    assert w.snapshot(tmp_path) == before


def test_c8_99_the_reason_is_empty(tmp_path: Path) -> None:
    repo = empty(tmp_path / "shop")
    rp = r.rp()
    for use in (lambda given: rp.report(given, inferred=False, earlier=None), lambda given: rp.report(given, inferred=True, earlier=""), rp.candidates):
        with pytest.raises(rp.ReportError) as caught:
            use(rp.gather(repo.root, repo=None, branch=None, github=None))
        assert caught.value.reason == "empty"
    sentence = w.refused(r.cli("report", "--offline", cwd=repo.root))
    assert str(caught.value) == sentence
    assert sentence == w.refused(r.cli("candidates", "--offline", cwd=repo.root))


def test_c8_99_a_named_branch_with_no_commit_is_refused_too(tmp_path: Path) -> None:
    # The checkout's own branch has commits; the branch measured is the one checked out in an
    # orphan state, with none.
    repo = r.street(tmp_path / "shop")
    repo.git("checkout", "-q", "--orphan", "fresh")
    sentence = w.refused(r.cli("report", "--offline", "--json", cwd=repo.root))
    assert sentence == w.refused(r.cli("report", "--offline", cwd=empty(tmp_path / "other").root))
    assert r.json_line(r.cli("report", "--offline", "--json", "--branch", "main", cwd=repo.root))["landings"]["all"] == 6


def test_c8_99_collect_still_writes_an_empty_branchs_document(tmp_path: Path) -> None:
    # `collect` is as it was: an empty branch is a document with a null head there.
    repo = empty(tmp_path / "shop")
    out = tmp_path / "landings.json"
    assert w.command("collect", "--out", out, "--offline", cwd=repo.root).line()["head"] is None
