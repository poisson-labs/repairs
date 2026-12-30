"""`report` and `append` run whole on a repository GitHub shows no pull request for: the line
holds no labeled number, and a Repairs line in a commit message is not read as one."""

from __future__ import annotations

from pathlib import Path

import repairs_action as a
import repairs_hub as hubs
import repairs_report as r
import repairs_world as w

NO_PULL_REQUEST = "Labeled repairs were not read: no change on this branch is tied to a pull request."


def test_with_no_pull_request_on_github_report_and_append_withhold_the_labeled_numbers(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    # A Repairs line in a commit message, where it is not read from.
    repo.commit("Mend the receipt", {"src/receipt.py": w.lines("slip", 3)}, body="Repairs #1", at=w.T0 + 51 * w.DAY)
    target = tmp_path / "results.jsonl"
    with hubs.Hub() as hub:
        hub.pulls = []
        env = {"GITHUB_API_URL": hub.url, "GITHUB_TOKEN": "a-token"}
        doc = r.json_line(r.cli("report", "--json", cwd=repo.root, env=env))
        plain = r.cli("report", cwd=repo.root, env=env)
        done = r.cli("append", "--to", f"file:{target}", cwd=repo.root, env=env)
    assert doc["github"] == "read" and doc["landings"] == {"all": 7, "matured": 5, "with_pr": 0, "oldest": "2023-11-14T22:13:20Z"}
    assert doc["labeled"] is None and doc["curve"] is None and doc["periods"] is None and doc["comparisons"] is None
    assert doc["escapes"]["labeled"] is None and all(pair["labeled"] is None for pair in doc["by_class"].values())
    assert doc["revert"]["rate"] == r.rate(1, 5)
    assert a.valid(doc) == []

    found = r.blocks(plain.out)
    assert plain.code == 0 and found["Labeled repairs"] == [NO_PULL_REQUEST, r.sentence(3)]
    assert "0.0%" not in "\n".join(found["Labeled repairs"] + found["Share repaired by day"])

    assert done.code == 0, done.err
    (line,) = a.rows(target.read_bytes())
    assert line == doc
