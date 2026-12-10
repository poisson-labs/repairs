"""`poisson-repairs candidates`: pairs worth a look, and nothing of what the code says (C8.100)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import repairs_hub as hubs
import repairs_report as r
import repairs_world as w

KEYS = ["days", "from", "from_pr", "lines", "schema", "to", "to_pr"]
MARK = "qxsentinel"


def rows(done: w.Done) -> list[dict[str, Any]]:
    assert done.code == 0, done.err
    assert done.raw_err == b""
    assert done.raw_out.isascii()
    assert done.out == "" or done.out.endswith("\n")
    found = []
    for line in done.out.splitlines():
        row = json.loads(line)
        assert list(row) == KEYS, "exactly the seven keys, sorted"
        assert row["schema"] == "poisson-repairs.candidate/1"
        assert type(row["lines"]) is int and type(row["days"]) is float
        found.append(row)
    return found


def workshop(root: Path, *, settings: str | None = None) -> tuple[w.Repo, list[str]]:
    """Landings that rewrite earlier ones, with a marker in every title, body, path and line of
    code. Days are counted from the first.

    0. day 0: the start: product, test and docs files;
    1. day 1: a till, and its test;
    2. day 2: rewrites three product lines and two test lines of 1, and one product line of 0;
    3. day 3: rewrites two docs lines of 0, and nothing else;
    4. day 4: reverts 2 (git's own line), so it is the repairing side of a revert link;
    5. day 45: rewrites two lines of 0, which is by then outside a window of 30 days;
    6. day 46: rewrites four lines of 5.
    """
    repo = w.Repo(root)
    say = lambda title: f"{title} {MARK}title"  # noqa: E731
    code = lambda word, count: "".join(f"{word} {n} {MARK}code\n" for n in range(1, count + 1))  # noqa: E731
    src, tests, docs = f"src/{MARK}path", f"tests/{MARK}path", f"docs/{MARK}path"
    start = {
        f"{src}/a.py": code("a", 8), f"{src}/old.py": code("old", 6), f"{tests}/test_a.py": code("check", 5), f"{docs}/guide.md": code("guide", 6),
        **({".poisson/repairs.toml": settings} if settings else {}),
    }
    body = f"{MARK}body"
    repo.commit(say("Start"), start, body=body, at=w.T0)
    till, check = code("till", 8), code("tillcheck", 4)
    repo.commit(say("Add the till"), {f"{src}/till.py": till, f"{tests}/test_till.py": check}, body=body, at=w.T0 + w.DAY)
    before = {f"{src}/till.py": till, f"{tests}/test_till.py": check, f"{src}/a.py": code("a", 8)}
    after = {
        f"{src}/till.py": till.replace("till 2 ", "sum 2 ").replace("till 3 ", "sum 3 ").replace("till 4 ", "sum 4 "),
        f"{tests}/test_till.py": check.replace("tillcheck 1 ", "sumcheck 1 ").replace("tillcheck 2 ", "sumcheck 2 "),
        f"{src}/a.py": code("a", 8).replace("a 5 ", "b 5 "),
    }
    tidy = repo.commit(say("Tidy the till"), after, body=body, at=w.T0 + 2 * w.DAY)
    guide = code("guide", 6).replace("guide 1 ", "manual 1 ").replace("guide 2 ", "manual 2 ")
    repo.commit(say("Reword the guide"), {f"{docs}/guide.md": guide}, body=body, at=w.T0 + 3 * w.DAY)
    repo.commit(say("Revert the tidying"), before, body=f"{body}\n\nThis reverts commit {tidy}.", at=w.T0 + 4 * w.DAY)
    old = code("old", 6).replace("old 1 ", "new 1 ").replace("old 2 ", "new 2 ")
    repo.commit(say("Renew the old part"), {f"{src}/old.py": old}, body=body, at=w.T0 + 45 * w.DAY)
    again = old.replace("new 1 ", "newer 1 ").replace("new 2 ", "newer 2 ").replace("old 3 ", "newer 3 ").replace("old 4 ", "newer 4 ")
    repo.commit(say("Renew it again"), {f"{src}/old.py": again}, body=body, at=w.T0 + 46 * w.DAY)
    return repo, repo.first_parent()


def test_c8_100_one_line_per_pair_with_exactly_the_seven_keys(tmp_path: Path) -> None:
    repo, ids = workshop(tmp_path / "shop")
    done = r.cli("candidates", "--offline", cwd=repo.root)
    found = rows(done)
    assert [(row["from"], row["to"], row["lines"], row["days"]) for row in found] == [
        # Number 2: one line of 0, and three product lines and two test lines of 1, summed.
        (ids[2], ids[0], 1, 2.0), (ids[2], ids[1], 5, 1.0),
        # Number 6: two lines of 5 and two that 0 wrote; 0 is 46 days back, outside the window.
        (ids[6], ids[5], 2, 1.0),
    ]
    assert all(row["from_pr"] is None and row["to_pr"] is None for row in found)


def test_c8_100_what_is_not_a_candidate(tmp_path: Path) -> None:
    repo, ids = workshop(tmp_path / "shop")
    found = rows(r.cli("candidates", "--offline", cwd=repo.root))
    sides = {row["from"] for row in found}
    assert ids[3] not in sides, "a rewrite of docs lines only"
    assert ids[4] not in sides, "the repairing side of a revert link"
    assert ids[5] not in sides, "a target outside the window"
    assert [row for row in found if row["from"] == ids[6] and row["to"] == ids[0]] == []
    assert all(row["days"] <= 30 for row in found)


def test_c8_100_a_sum_below_min_lines_is_left_out(tmp_path: Path) -> None:
    repo, ids = workshop(tmp_path / "shop", settings="[report]\nmin_lines = 2\n")
    found = rows(r.cli("candidates", "--offline", cwd=repo.root))
    assert [(row["from"], row["to"], row["lines"]) for row in found] == [(ids[2], ids[1], 5), (ids[6], ids[5], 2)]
    other, more = workshop(tmp_path / "other", settings="[report]\nmin_lines = 5\n")
    assert [(row["from"], row["to"], row["lines"]) for row in rows(r.cli("candidates", "--offline", cwd=other.root))] == [(more[2], more[1], 5)]
    last, _ = workshop(tmp_path / "last", settings="[report]\nmin_lines = 6\n")
    done = r.cli("candidates", "--offline", cwd=last.root)
    assert (done.code, done.raw_out, done.raw_err) == (0, b"", b""), "with none it prints nothing and exits 0"


def test_c8_100_the_window_is_the_settings_own(tmp_path: Path) -> None:
    repo, ids = workshop(tmp_path / "shop", settings="[report]\nwindow_days = 60\n")
    found = rows(r.cli("candidates", "--offline", cwd=repo.root))
    assert [(row["from"], row["to"], row["lines"], row["days"]) for row in found] == [
        (ids[2], ids[0], 1, 2.0), (ids[2], ids[1], 5, 1.0), (ids[5], ids[0], 2, 45.0), (ids[6], ids[0], 2, 46.0), (ids[6], ids[5], 2, 1.0),
    ]
    short, more = workshop(tmp_path / "short", settings="[report]\nwindow_days = 1\n")
    assert [(row["from"], row["to"]) for row in rows(r.cli("candidates", "--offline", cwd=short.root))] == [(more[2], more[1]), (more[6], more[5])]


def test_c8_100_the_output_holds_no_title_body_path_or_code(tmp_path: Path) -> None:
    repo, ids = workshop(tmp_path / "shop")
    with hubs.Hub() as hub:
        hub.pulls = [hubs.pull(n, merged=ids[n], title=f"Fix {MARK}title", body=f"{MARK}body\n") for n in range(1, 7)]
        read = r.cli("candidates", cwd=repo.root, env={"GITHUB_API_URL": hub.url})
    offline = r.cli("candidates", "--offline", cwd=repo.root)
    for done in (read, offline):
        assert len(rows(done)) == 3
        assert MARK not in done.out.lower() and MARK not in done.err.lower()
    assert [(row["from_pr"], row["to_pr"]) for row in rows(read)] == [(2, None), (2, 1), (6, 5)]


def test_c8_100_the_repairing_side_of_a_labeled_link_is_not_listed(tmp_path: Path) -> None:
    repo, ids = workshop(tmp_path / "shop")
    with hubs.Hub() as hub:
        hub.pulls = [hubs.pull(n, merged=ids[n], title="A change") for n in range(1, 7)]
        hub.pulls[5] = hubs.pull(6, merged=ids[6], title="A change", body="Repairs #5\n")
        found = rows(r.cli("candidates", cwd=repo.root, env={"GITHUB_API_URL": hub.url}))
        # An unresolved line does not stop a landing being listed: #2 names an issue.
        hub.pulls[1] = hubs.pull(2, merged=ids[2], title="A change", body="Repairs #40\n")
        hub.pulls[5] = hubs.pull(6, merged=ids[6], title="A change")
        hub.issues = {40: hubs.issue(40)}
        unresolved = rows(r.cli("candidates", cwd=repo.root, env={"GITHUB_API_URL": hub.url}))
    assert [(row["from"], row["to"]) for row in found] == [(ids[2], ids[0]), (ids[2], ids[1])]
    assert [(row["from"], row["to"]) for row in unresolved] == [(ids[2], ids[0]), (ids[2], ids[1]), (ids[6], ids[5])]


def test_c8_100_the_repairing_side_of_a_confirmed_link_is_not_listed_once_committed(tmp_path: Path) -> None:
    repo, ids = workshop(tmp_path / "shop")
    assert r.cli("confirm", ids[6], ids[5], cwd=repo.root).code == 0
    # In the working tree only: not yet counted, so still a candidate.
    assert [(row["from"], row["to"]) for row in rows(r.cli("candidates", "--offline", cwd=repo.root))][-1] == (ids[6], ids[5])
    repo.git("add", "--", ".poisson/repairs/confirmed.jsonl")
    repo.commit("Record it", staged=True, at=w.T0 + 47 * w.DAY)
    found = rows(r.cli("candidates", "--offline", cwd=repo.root))
    assert [(row["from"], row["to"]) for row in found] == [(ids[2], ids[0]), (ids[2], ids[1])]


def test_c8_100_inference_is_off_for_candidates(tmp_path: Path) -> None:
    # Number 2 of the street has a fix word and rewrites number 1: with inference on it would
    # be the repairing side of a link. `candidates` links with inference off, so it is listed.
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    found = rows(r.cli("candidates", "--offline", cwd=repo.root))
    assert [(row["from"], row["to"], row["lines"], row["days"]) for row in found] == [(ids[2], ids[1], 3, 1.0), (ids[3], ids[0], 2, 3.0)]


@pytest.mark.parametrize("extra", [["--out", "x.json"], ["--inferred"], ["--json"], ["--results", "r.jsonl"], ["--window-days", "9"], ["extra"]])
def test_c8_100_it_takes_the_five_options_of_collect_and_no_other(tmp_path: Path, extra: list[str]) -> None:
    repo = r.street(tmp_path / "shop")
    assert r.cli("candidates", "--offline", cwd=repo.root).code == 0, "the line without it runs"
    done = r.cli("candidates", "--offline", *extra, cwd=repo.root)
    assert done.code == 2 and done.raw_out == b""


def test_c8_100_the_five_options(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    here = r.cli("candidates", "--offline", cwd=repo.root)
    there = r.cli("candidates", "--offline", "--checkout", repo.root, "--repo", "other/name", "--branch", "main", cwd=elsewhere)
    assert there.out == here.out and len(rows(here)) == 2
    with hubs.Hub() as hub:
        r.serve_street(hub, repo)
        read = r.cli("candidates", "--token-env", "REPAIRS_TEST_TOKEN", cwd=repo.root, env={"GITHUB_API_URL": hub.url, "REPAIRS_TEST_TOKEN": "a-token"})
        assert hub.requests[0].headers["authorization"] == "Bearer a-token"
    # With GitHub read, #2 repairs #1 by its Repairs line: number 2 is no longer a candidate.
    assert [(row["from"], row["to"], row["from_pr"], row["to_pr"]) for row in rows(read)] == [(ids[3], ids[0], 3, None)]
    w.refused(r.cli("candidates", cwd=repo.root))


# --- the call ---------------------------------------------------------------------------------------------


def test_c8_100_the_call_returns_candidates_in_branch_order() -> None:
    rp = r.rp()
    built = [
        r.landing(0, r.BASE, pr=1),
        r.landing(1, r.BASE + r.DAY, pr=2),
        r.landing(2, r.BASE + 2 * r.DAY, rewrites=[(0, "product", 2), (0, "tests_ci", 1), (0, "docs", 50), (1, "tests_ci", 4)]),
        r.landing(3, r.BASE + 3 * r.DAY, pr=4, rewrites=[(1, "docs", 9)]),
        r.landing(4, r.BASE + 31 * r.DAY, pr=5, rewrites=[(0, "product", 7), (1, "product", 7), (2, "product", 1)]),
    ]
    got = rp.candidates(r.inputs(built))
    assert isinstance(got, tuple) and all(isinstance(one, rp.Candidate) for one in got)
    assert got == (
        rp.Candidate(repairing=r.ident(2), repairing_pr=None, repaired=r.ident(0), repaired_pr=1, days=2.0, lines=3),
        rp.Candidate(repairing=r.ident(2), repairing_pr=None, repaired=r.ident(1), repaired_pr=2, days=1.0, lines=4),
        # 30 days after number 1: within a window of 30. 31 days after number 0: outside it.
        rp.Candidate(repairing=r.ident(4), repairing_pr=5, repaired=r.ident(1), repaired_pr=2, days=30.0, lines=7),
        rp.Candidate(repairing=r.ident(4), repairing_pr=5, repaired=r.ident(2), repaired_pr=None, days=29.0, lines=1),
    )
    assert [(one.repaired, one.lines) for one in rp.candidates(r.inputs(built, min_lines=4))] == [(r.ident(1), 4), (r.ident(1), 7)]
    assert [(one.repaired, one.lines) for one in rp.candidates(r.inputs(built, min_lines=3))] == [(r.ident(0), 3), (r.ident(1), 4), (r.ident(1), 7)]
    assert len(rp.candidates(r.inputs(built, window=31))) == 5
    assert rp.candidates(r.inputs(built[:2])) == ()


def test_c8_100_the_call_leaves_out_the_repairing_side_of_every_kind_of_link() -> None:
    rp = r.rp()

    def branch(**third: Any) -> list[Any]:
        return [
            r.landing(0, r.BASE, pr=1),
            r.landing(1, r.BASE + r.DAY, pr=2),
            r.landing(2, r.BASE + 2 * r.DAY, pr=3, rewrites=[(0, "product", 3)], **third),
        ]

    assert len(rp.candidates(r.inputs(branch()))) == 1
    assert rp.candidates(r.inputs(branch(repairs=[2]))) == (), "a labeled link to another landing"
    assert rp.candidates(r.inputs(branch(reverts=[1]))) == (), "a revert link"
    assert rp.candidates(r.inputs(branch(), confirmed=[(2, 1)])) == (), "a confirmed link"
    # A fix word alone: inference is off here, so the landing has no link and is listed.
    assert len(rp.candidates(r.inputs(branch(fix=True)))) == 1
    # Lines that are not counted: an unresolved Repairs line, a pair that is only suggested.
    assert len(rp.candidates(r.inputs(branch(repairs=[77]), known=[(77, "issue")]))) == 1
    assert len(rp.candidates(r.inputs(branch(repairs=[("alice/secret-archive", 1)])))) == 1
    assert len(rp.candidates(r.inputs(branch(), suggestions=[(2, 1)]))) == 1
    # A landing that is only ever repaired is still listed for what it rewrote.
    late = branch() + [r.landing(3, r.BASE + 3 * r.DAY, pr=4, repairs=[3])]
    assert [(one.repairing, one.repaired) for one in rp.candidates(r.inputs(late))] == [(r.ident(2), r.ident(0))]
