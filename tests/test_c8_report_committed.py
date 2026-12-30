"""A suggestion changes no count, and everything the document reads is read as committed
(C8.43, C8.102)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import repairs_fixture as fixture
import repairs_report as r
import repairs_world as w

SUGGESTIONS = ".poisson/repairs/suggestions.jsonl"
CONFIRMED = ".poisson/repairs/confirmed.jsonl"
SETTINGS = ".poisson/repairs.toml"
WAITING = "Waiting: 1 pair in .poisson/repairs/confirmed.jsonl is not committed on the measured branch yet. A pair counts once it is."


def pair(a: str, b: str) -> str:
    return json.dumps({"from": a, "to": b}) + "\n"


def both(repo: w.Repo, *args: Any) -> tuple[bytes, str]:
    """The document's bytes and the plain report of one head."""
    doc = r.cli("report", "--offline", "--json", *args, cwd=repo.root)
    plain = r.cli("report", "--offline", *args, cwd=repo.root)
    assert doc.code == 0 and plain.code == 0, (doc.err, plain.err)
    return doc.raw_out, plain.out


def without_block_11(text: str) -> dict[str, list[str]]:
    return {heading: lines for heading, lines in r.blocks(text).items() if heading != "Suggested, not counted"}


# --- C8.43 ----------------------------------------------------------------------------------------------


def test_c8_43_a_suggestion_is_listed_and_changes_no_byte_of_the_document(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    doc, plain = both(repo)
    assert "Suggested, not counted" not in r.blocks(plain)

    # A suggestions file that merely exists, empty, changes nothing.
    repo.write(SUGGESTIONS, "")
    assert both(repo) == (doc, plain)

    repo.write(SUGGESTIONS, pair(ids[2], ids[1]))
    doc_suggested, plain_suggested = both(repo)
    assert doc_suggested == doc
    listed = r.blocks(plain_suggested)["Suggested, not counted"]
    assert len(listed) == 1 and ids[2] in listed[0] and ids[1] in listed[0]
    assert without_block_11(plain_suggested) == r.blocks(plain)
    assert json.loads(doc)["confirmed"]["repaired"] == 0


def test_c8_43_after_confirm_and_before_a_commit_nothing_is_counted_yet(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    doc, plain = both(repo)
    repo.write(SUGGESTIONS, pair(ids[2], ids[1]))
    _, plain_suggested = both(repo)

    done = r.cli("confirm", ids[2], ids[1], cwd=repo.root)
    assert done.code == 0, done.err
    assert repo.path(CONFIRMED).read_text(encoding="utf-8") == pair(ids[2], ids[1])
    assert repo.first_parent() == ids, "confirm commits nothing"
    doc_confirmed, plain_confirmed = both(repo)
    assert doc_confirmed == doc, "a confirmation counts once it is committed, not before"
    assert plain_confirmed.replace(WAITING + "\n", "") == plain_suggested, "the pair is still listed"
    assert plain_confirmed.count(WAITING) == 1, "and one line says that it waits"


def test_c8_43_once_committed_the_pair_is_a_confirmed_link_and_is_no_longer_listed(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    before = json.loads(both(repo)[0])
    repo.write(SUGGESTIONS, pair(ids[2], ids[1]) + pair(ids[3], ids[0]))
    assert r.cli("confirm", ids[2], ids[1], cwd=repo.root).code == 0
    repo.git("add", "--", CONFIRMED)
    head = repo.commit("Record a confirmed repair", staged=True, at=w.T0 + 51 * w.DAY)
    assert repo.git("status", "--porcelain", "--", SUGGESTIONS).startswith("??"), "the suggestions file is not committed"

    doc_bytes, plain = both(repo)
    doc = json.loads(doc_bytes)
    assert doc["head"] == head
    assert before["confirmed"]["repaired"] == 0 and before["confirmed"]["rate"] == r.rate(0, 5)
    assert (doc["confirmed"]["repairing"], doc["confirmed"]["repaired"], doc["confirmed"]["repaired_in_window"]) == (1, 1, 1)
    assert doc["confirmed"]["rate"] == r.rate(1, 5)
    assert [(link["from"], link["to"]) for link in doc["new_links"] if link["basis"] == "confirmed"] == [(ids[2], ids[1])]
    found = r.blocks(plain)
    # The confirmed pair is counted and no longer listed; the other suggestion still is.
    listed = found["Suggested, not counted"]
    assert len(listed) == 1 and ids[3] in listed[0] and ids[0] in listed[0]
    assert any(ids[2] in line and ids[1] in line for line in found["Confirmed links"])
    assert "Defect rate: " + r.rate_line(1, 5) in found["Confirmed links"]
    # With the last suggestion gone from the file, the block is gone.
    repo.write(SUGGESTIONS, pair(ids[2], ids[1]))
    assert "Suggested, not counted" not in r.blocks(both(repo)[1])
    assert both(repo)[0] == doc_bytes


def test_c8_43_a_suggestion_does_not_become_a_candidate_or_a_link_by_being_committed(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    repo.write(SUGGESTIONS, pair(ids[2], ids[1]))
    repo.git("add", "--", SUGGESTIONS)
    repo.commit("Keep the suggestions", staged=True, at=w.T0 + 51 * w.DAY)
    doc_bytes, plain = both(repo)
    doc = json.loads(doc_bytes)
    assert doc["confirmed"]["repaired"] == 0 and [link for link in doc["new_links"] if link["basis"] == "confirmed"] == []
    assert len(r.blocks(plain)["Suggested, not counted"]) == 1
    repo.path(SUGGESTIONS).unlink()
    assert both(repo)[0] == doc_bytes
    assert "Suggested, not counted" not in r.blocks(both(repo)[1])


# --- C8.102 ---------------------------------------------------------------------------------------------


def committed(root: Path) -> tuple[w.Repo, list[str]]:
    """A branch whose head holds all three files the document reads: settings (a window of 20,
    a declared change), the system map, and a confirmed pair."""
    repo = w.Repo(root)
    settings = '[report]\nwindow_days = 20\n\n[[process_change]]\nname = "review at merge"\nat = 2023-11-16T00:00:00Z\n'
    repo.commit("Start the shop", {
        "poisson.toml": fixture.SETUP, SETTINGS: settings, "agent/main.py": w.lines("agent", 6),
        "services/pricing/app.py": w.lines("price", 6), "docs/guide.md": w.lines("guide", 3),
    }, at=w.T0)
    repo.commit("Add the cart", {"agent/cart.py": w.lines("cart", 5)}, at=w.T0 + w.DAY)
    repo.commit("Change the prices", {"services/pricing/app.py": w.lines("price", 6).replace("price 3\n", "cost 3\n")}, at=w.T0 + 2 * w.DAY)
    ids = repo.first_parent()
    repo.commit("Record a confirmed repair", {CONFIRMED: pair(ids[2], ids[0])}, at=w.T0 + 3 * w.DAY)
    repo.commit("Add the receipt", {"agent/receipt.py": w.lines("receipt", 3)}, at=w.T0 + 30 * w.DAY)
    return repo, repo.first_parent()


def test_c8_102_the_committed_branch_is_what_the_test_says(tmp_path: Path) -> None:
    repo, ids = committed(tmp_path / "shop")
    doc = json.loads(both(repo)[0])
    assert doc["window_days"] == 20 and doc["landings"] == {"all": 5, "matured": 4, "with_pr": None, "oldest": "2023-11-14T22:13:20Z"}
    assert doc["comparisons"] is None and doc["periods"] is None
    assert set(doc["by_node"]) == {"shop", "pricing", "(none)"}
    assert [(link["from"], link["to"], link["basis"]) for link in doc["new_links"]] == [(ids[2], ids[0], "confirmed")]
    assert doc["confirmed"]["rate"] == r.rate(1, 4)


def test_c8_102_each_file_edited_in_the_working_tree_changes_no_byte(tmp_path: Path) -> None:
    repo, ids = committed(tmp_path / "shop")
    doc, plain = both(repo)
    # But for one line of the plain report, which says that a pair of the working tree waits.
    after = "Links: 1\nUnresolved lines: 0\n"
    assert plain.count(after) == 1
    waits = plain.replace(after, after + WAITING + "\n")
    edits = {
        SETTINGS: '[report]\nwindow_days = 1\nmin_lines = 9\n\n[[process_change]]\nname = "another"\nat = 2023-11-15T00:00:00Z\n',
        "poisson.toml": fixture.SETUP.replace('paths = ["agent"]', 'paths = ["docs"]').replace('paths = ["services/pricing"]', 'paths = ["agent"]'),
        CONFIRMED: pair(ids[2], ids[0]) + pair(ids[1], ids[0]),
    }
    for name, text in edits.items():
        kept = repo.path(name).read_bytes()
        want = (doc, waits if name == CONFIRMED else plain)
        repo.write(name, text)
        assert both(repo) == want, name
        # Staged and not committed is still not committed.
        repo.git("add", "--", name)
        assert both(repo) == want, name
        repo.git("reset", "-q", "--", name)
        repo.write(name, kept)
    for name in edits:
        repo.write(name, edits[name])
    assert both(repo) == (doc, waits)


def test_c8_102_each_file_broken_in_the_working_tree_changes_no_byte(tmp_path: Path) -> None:
    repo, _ = committed(tmp_path / "shop")
    doc, plain = both(repo)
    for name, text in ((SETTINGS, "[report]\nwindow_days = 0\n"), ("poisson.toml", "this is not toml ["), (CONFIRMED, "not a pair\n")):
        kept = repo.path(name).read_bytes()
        repo.write(name, text)
        assert both(repo) == (doc, plain), name
        repo.write(name, kept)


def test_c8_102_each_file_deleted_in_the_working_tree_changes_no_byte(tmp_path: Path) -> None:
    repo, _ = committed(tmp_path / "shop")
    doc, plain = both(repo)
    for name in (SETTINGS, "poisson.toml", CONFIRMED):
        kept = repo.path(name).read_bytes()
        repo.path(name).unlink()
        assert both(repo) == (doc, plain), name
        repo.git("rm", "-q", "--cached", "--", name)
        assert both(repo) == (doc, plain), name
        repo.write(name, kept)
        repo.git("add", "--", name)
    for name in (SETTINGS, "poisson.toml", CONFIRMED):
        repo.path(name).unlink()
    repo.path(".poisson/repairs").rmdir()
    assert both(repo) == (doc, plain)


def test_c8_102_a_commit_of_each_file_does_change_the_document(tmp_path: Path) -> None:
    # The control: the three files are read. Committed, each edit moves the document.
    repo, ids = committed(tmp_path / "shop")
    doc = json.loads(both(repo)[0])
    repo.commit("Another window", {SETTINGS: "[report]\nwindow_days = 25\n"}, at=w.T0 + 31 * w.DAY)
    assert json.loads(both(repo)[0])["window_days"] == 25
    repo.commit("No map", {"poisson.toml": None}, at=w.T0 + 32 * w.DAY)
    assert doc["by_node"] is not None and json.loads(both(repo)[0])["by_node"] is None
    repo.commit("No confirmed pair", {CONFIRMED: ""}, at=w.T0 + 33 * w.DAY)
    assert json.loads(both(repo)[0])["confirmed"]["repaired"] == 0


def test_c8_102_from_another_folder_with_another_branch_checked_out_the_bytes_are_the_same(tmp_path: Path) -> None:
    repo, ids = committed(tmp_path / "shop")
    doc, plain = both(repo)
    repo.branch("side", ids[0])
    repo.commit("Side work", {SETTINGS: "[report]\nwindow_days = 3\n", "poisson.toml": None, "side.py": "x\n"}, at=w.T0 + 60 * w.DAY)
    assert not repo.path(CONFIRMED).exists(), "the checked-out branch has no confirmed file"
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    args = ["--offline", "--checkout", str(repo.root), "--branch", "main"]
    assert r.cli("report", "--json", *args, cwd=elsewhere).raw_out == doc
    assert r.cli("report", *args, cwd=elsewhere).out == plain
    assert r.cli("report", "--json", "--offline", "--branch", "main", cwd=repo.root / "agent").raw_out == doc
    # A detached head, with the branch named.
    repo.git("checkout", "-q", "--detach", ids[1])
    assert r.cli("report", "--json", *args, cwd=elsewhere).raw_out == doc


def test_c8_102_the_suggestions_file_is_read_from_the_working_tree_and_changes_block_11_alone(tmp_path: Path) -> None:
    repo, ids = committed(tmp_path / "shop")
    doc, plain = both(repo)
    repo.write(SUGGESTIONS, pair(ids[4], ids[1]) + pair(ids[2], ids[0]))
    doc_now, plain_now = both(repo)
    assert doc_now == doc
    assert plain_now != plain
    assert without_block_11(plain_now) == r.blocks(plain)
    listed = r.blocks(plain_now)["Suggested, not counted"]
    # The second pair is the confirmed one, so one is listed.
    assert len(listed) == 1 and ids[4] in listed[0] and ids[1] in listed[0]
    # It is the working tree of --checkout that is read, not the current folder's.
    elsewhere = tmp_path / "elsewhere"
    (elsewhere / ".poisson/repairs").mkdir(parents=True)
    (elsewhere / SUGGESTIONS).write_text(pair(ids[3], ids[0]), encoding="utf-8")
    there = r.cli("report", "--offline", "--checkout", repo.root, cwd=elsewhere)
    assert there.out == plain_now
