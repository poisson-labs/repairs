"""No pull request title or body is kept anywhere (C8.33)."""

from __future__ import annotations

from pathlib import Path

from poisson_graph import defects as d

import repairs_hub as hubs
import repairs_world as w

MARK = "ZQXSENTINEL7731"


def test_c8_33_no_title_or_body_reaches_a_file_or_an_output(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    ids = [repo.commit(f"Step {n}", {"src/app.py": w.lines("app", n + 2)}) for n in range(1, 5)]
    work = tmp_path / "work"
    work.mkdir()
    out = work / "landings.json"
    with hubs.Hub() as hub:
        hub.pulls = [
            hubs.pull(1, merged=ids[1], title=f"Fix the {MARK} crash", body=f"{MARK} first line\nRepairs #2\nRepairs #7\nRepairs #8\nrepairs #9 {MARK}\n"),
            hubs.pull(2, title=f"Open {MARK}", body=f"Body {MARK}\nRepairs #1\n"),
            hubs.pull(3, merged=ids[2], title=f"{MARK}", body=f"{MARK}"),
            hubs.pull(4, merged="f" * 40, title=f"Merged elsewhere {MARK}", body=f"{MARK} Repairs #1"),
        ]
        hub.issues = {7: hubs.issue(7, title=f"Issue {MARK}", body=f"Issue body {MARK}"), 8: hubs.issue(8, is_pull=True, title=MARK, body=MARK)}
        hub.late_pulls = {8: hubs.pull(8, title=f"Late {MARK}", body=f"Late body {MARK}")}
        before = w.snapshot(tmp_path)
        done = w.command("collect", "--out", out, "--checkout", repo.root, cwd=work, env={"GITHUB_API_URL": hub.url})
        asked = hub.targets()
    line = done.line()
    assert line["github"] == "read" and line["with_pr"] == 2 and line["near_misses"] == 1
    assert any(target.endswith("/issues/7") for target in asked) and any(target.endswith("/pulls/8") for target in asked)

    mark = MARK.encode("ascii")
    assert mark not in done.raw_out
    assert mark not in done.raw_err
    after = w.snapshot(tmp_path)
    assert sorted(set(after) - set(before)) == ["work/landings.json"]
    for name, entry in after.items():
        if entry[0] == "file" and before.get(name) != entry:
            assert mark not in entry[2], name

    document = d.from_json(out.read_text(encoding="ascii"))
    assert document.landings[1].pr == 1 and document.landings[1].fix_signal is True
    assert document.landings[1].repairs == (d.RepairRef(repo=None, number=2), d.RepairRef(repo=None, number=7), d.RepairRef(repo=None, number=8))
    assert document.known == ((2, "pull_unmerged"), (7, "issue"), (8, "pull_unmerged"))
    assert MARK not in d.to_json(document)


def test_c8_33_the_record_the_call_returns_holds_no_title_or_body(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    ids = [repo.commit(f"Step {n}", {"src/app.py": w.lines("app", n + 2)}) for n in range(1, 3)]
    with hubs.Hub() as hub:
        hub.pulls = [hubs.pull(1, merged=ids[1], title=f"Fix {MARK}", body=f"{MARK}\nRepairs #5\n"), hubs.pull(5, title=MARK, body=MARK)]
        got = w.collect(repo, github=w.access(hub.url))
    assert got.document.landings[1].pr == 1
    assert MARK not in repr(got)
    assert MARK not in w.pkg().to_line(got)
