"""Between `confirm` and the commit, the plain report says how many pairs of the working tree are
not counted yet, and that one counts once it is committed (C8.165)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import repairs_action as a
import repairs_report as r
import repairs_world as w
hub = a.hub  # the stand-in GitHub, as a fixture

CONFIRMED = ".poisson/repairs/confirmed.jsonl"
ONE = f"Waiting: 1 pair in {CONFIRMED} is not committed on the measured branch yet. A pair counts once it is."
TWO = f"Waiting: 2 pairs in {CONFIRMED} are not committed on the measured branch yet. A pair counts once it is."


def confirm(repo: w.Repo, later: int, earlier: int) -> None:
    done = w.command("confirm", repo.ids[later], repo.ids[earlier], cwd=repo.root)  # type: ignore[attr-defined]
    assert done.code == 0, done.err


def report(repo: w.Repo, *args: Any) -> str:
    done = r.cli("report", "--offline", *args, cwd=repo.root)
    assert done.code == 0 and done.raw_err == b"", done.err
    return done.out


def test_c8_165_a_confirmed_pair_waits_until_it_is_committed_and_then_counts(tmp_path: Path) -> None:
    repo = a.town(tmp_path / "shop")
    before = report(repo)
    assert "Waiting" not in before
    confirm(repo, 3, 1)
    lines = r.blocks(report(repo))["Confirmed links"]
    place = lines.index("Unresolved lines: 0")
    assert lines[place - 1:place + 2] == ["Links: 0", "Unresolved lines: 0", ONE]
    # One line more, and not a number moved.
    assert report(repo).replace(ONE + "\n", "") == before
    confirm(repo, 5, 3)
    assert TWO in r.blocks(report(repo))["Confirmed links"] and ONE not in report(repo)

    repo.git("add", "--", CONFIRMED)
    assert TWO in report(repo), "staged is not committed"
    repo.commit("Record two repairs", at=w.T0 + 51 * w.DAY, staged=True)
    after = report(repo)
    assert "Waiting" not in after and "Links: 2" in r.blocks(after)["Confirmed links"]


def test_c8_165_only_the_pairs_the_measured_head_lacks_wait(tmp_path: Path) -> None:
    repo = a.town(tmp_path / "shop")
    confirm(repo, 3, 1)
    repo.git("add", "--", CONFIRMED)
    repo.commit("Record a repair", at=w.T0 + 51 * w.DAY, staged=True)
    confirm(repo, 5, 3)
    lines = r.blocks(report(repo))["Confirmed links"]
    assert "Links: 1" in lines and ONE in lines
    # Taken back out of the working tree, a counted pair does not wait.
    repo.write(CONFIRMED, "")
    assert "Waiting" not in report(repo)


def test_c8_165_a_pair_committed_on_another_branch_waits_for_the_measured_one(tmp_path: Path) -> None:
    repo = a.town(tmp_path / "shop")
    repo.branch("side")
    confirm(repo, 3, 1)
    repo.git("add", "--", CONFIRMED)
    repo.commit("Record a repair", at=w.T0 + 51 * w.DAY, staged=True)
    assert "Waiting" not in report(repo)
    assert ONE in r.blocks(report(repo, "--branch", "main"))["Confirmed links"]


def test_c8_165_no_document_and_no_append_reads_that_file_of_the_working_tree(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    env = a.env_for(hub)
    before = r.cli("report", "--json", cwd=repo.root, env=env).raw_out
    confirm(repo, 3, 1)
    assert r.cli("report", "--json", cwd=repo.root, env=env).raw_out == before
    assert ONE in r.cli("report", cwd=repo.root, env=env).out
    assert "Waiting" not in a.appended(a.append(repo, hub))
    assert origin.file() == before
    assert "waiting" not in before.decode("ascii").lower()


def test_c8_165_a_file_with_a_bad_line_adds_no_line_and_refuses_nothing(tmp_path: Path) -> None:
    repo = a.town(tmp_path / "shop")
    before = report(repo)
    good = json.dumps({"from": repo.ids[3], "to": repo.ids[1]}) + "\n"  # type: ignore[attr-defined]
    for data in (good + "not a pair\n", good + '{"from": "abc", "to": "def"}\n', "\x00", good.rstrip("\n"), ""):
        repo.write(CONFIRMED, data)
        assert report(repo) == before, data[:20]
    repo.path(CONFIRMED).unlink()
    repo.path(CONFIRMED).mkdir()
    assert report(repo) == before


def test_c8_165_the_call_carries_them_and_its_record_is_what_it_was(tmp_path: Path) -> None:
    repo = a.town(tmp_path / "shop")
    rp = r.rp()
    before = rp.gather(repo.root, repo=None, branch=None, github=None)
    confirm(repo, 3, 1)
    after = rp.gather(repo.root, repo=None, branch=None, github=None)
    assert after == before and repr(after) == repr(before)
    assert ONE in rp.render(rp.report(after, inferred=False, earlier=None))
    assert rp.report(after, inferred=False, earlier=None).line == rp.report(before, inferred=False, earlier=None).line
