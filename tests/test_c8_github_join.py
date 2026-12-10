"""How pull requests join landings, and what is known of the numbers a body names (C8.79, C8.80)."""

from __future__ import annotations

from pathlib import Path

import pytest
from poisson_graph import defects as d

import repairs_hub as hubs
import repairs_world as w


def ref(number: int, repo: str | None = None) -> d.RepairRef:
    return d.RepairRef(repo=repo, number=number)


BODY_ONE = (
    "What this does.\n\n"
    "Repairs #9\n"
    "Repairs #2\n"
    "- Repairs #3.\n"
    "Repairs #4\n"
    "Repairs #5\n"
    "Repairs #6\n"
    "Repairs #7\n"
    "Repairs #8\n"
    "Repairs #10\n"
    "Repairs other/thing#44\n"
    "Repairs ACME/Shop#12\n"
    "repairs #11\n"
)
BODY_THIRTEEN = "repairs #1\nRepairs: #2\n"
BODY_OPEN = "This one is open.\nrepairs #1\nrepairs #2\nrepairs #3\nrepairs #4\n"


@pytest.fixture()
def joined(tmp_path: Path) -> dict[str, object]:
    repo = w.Repo(tmp_path / "shop")
    subjects = ["Start the shop", "Add the cart", "Fix the crash", "Tidy", "Fix the docs build", "Add a page"]
    ids = [repo.commit(subject, {"src/app.py": w.lines("app", n + 3)}) for n, subject in enumerate(subjects)]
    assert [d.parse_repairs(text, repo="acme/shop").near_misses for text in (BODY_ONE, BODY_THIRTEEN, BODY_OPEN)] == [1, 2, 4]
    with hubs.Hub() as hub:
        hub.pulls = [
            hubs.pull(1, merged=ids[1], title="Fix the cart total", body=BODY_ONE),
            hubs.pull(2, merged=ids[2], title="Add the list view", body=None),
            hubs.pull(3, title="Still open", body=BODY_OPEN, state="open"),
            hubs.pull(4, title="Closed, never merged", state="closed", sha="e" * 40),
            hubs.pull(5, merged="f" * 40, title="Merged into another branch"),
            hubs.pull(12, merged=ids[3], title=None, body=None),
            hubs.pull(13, merged=ids[5], title="Add a page", body=BODY_THIRTEEN),
        ]
        hub.issues = {
            6: hubs.issue(6), 7: 404, 8: 410, 10: 301, 9: hubs.issue(9, is_pull=True),
            44: hubs.issue(44), 11: hubs.issue(11), 1: hubs.issue(1), 2: hubs.issue(2),
        }
        hub.late_pulls = {9: hubs.pull(9, merged="d" * 40, title="Opened after the list was read")}
        got = w.collect(repo, github=w.access(hub.url))
        targets = hub.targets()
    return {"repo": repo, "ids": ids, "got": got, "targets": targets}


def test_c8_79_a_landing_has_the_pull_request_merged_as_its_commit(joined: dict) -> None:
    landings = joined["got"].document.landings
    assert [landing.pr for landing in landings] == [None, 1, 2, 12, None, 13]


def test_c8_79_the_fix_signal_is_the_titles_when_there_is_a_pull_request(joined: dict) -> None:
    landings = joined["got"].document.landings
    # 1: a title with a fix word over a subject with none. 2: the reverse. 3: a null title.
    assert [landing.fix_signal for landing in landings] == [False, True, False, False, True, False]


def test_c8_79_the_repairs_are_the_bodys_refs_in_order(joined: dict) -> None:
    landings = joined["got"].document.landings
    assert landings[1].repairs == (
        ref(9), ref(2), ref(3), ref(4), ref(5), ref(6), ref(7), ref(8), ref(10), ref(44, "other/thing"), ref(12),
    )
    assert landings[1].repairs == d.parse_repairs(BODY_ONE, repo="acme/shop").refs
    assert [landing.repairs for n, landing in enumerate(landings) if n != 1] == [(), (), (), (), ()]


def test_c8_79_a_landing_with_no_pull_request_has_its_subjects_signal_and_no_refs(joined: dict) -> None:
    landings = joined["got"].document.landings
    assert (landings[4].pr, landings[4].fix_signal, landings[4].repairs) == (None, True, ())
    assert (landings[0].pr, landings[0].fix_signal, landings[0].repairs) == (None, False, ())


def test_c8_79_known_holds_exactly_the_named_numbers_no_landing_carries(joined: dict) -> None:
    assert joined["got"].document.known == (
        (3, "pull_unmerged"), (4, "pull_unmerged"), (5, "pull_merged"), (6, "issue"), (9, "pull_merged"),
    )


def test_c8_79_only_the_numbers_the_list_did_not_hold_are_looked_up(joined: dict) -> None:
    looked_up = sorted(target.rsplit("/", 2)[-2:] for target in joined["targets"] if "?" not in target)
    assert looked_up == sorted([["issues", "6"], ["issues", "7"], ["issues", "8"], ["issues", "9"], ["issues", "10"], ["pulls", "9"]])


def test_c8_79_the_record_says_github_was_read_and_sums_the_near_misses(tmp_path: Path, joined: dict) -> None:
    got = joined["got"]
    assert got.github == "read"
    assert got.near_misses == 3
    line = __import__("json").loads(w.pkg().to_line(got))
    assert (line["github"], line["near_misses"], line["with_pr"], line["landings"]) == ("read", 3, 4, 6)


def test_c8_79_the_engine_takes_the_document(joined: dict) -> None:
    document = joined["got"].document
    assert d.from_json(d.to_json(document)) == document
    linked = d.link(document.landings, known=dict(document.known), confirmed=(), inferred=True, window_days=30, min_lines=1)
    ids = joined["ids"]
    reasons = {item.reason for item in linked.unresolved if item.repairing == ids[1]}
    assert reasons == {"issue", "not_merged", "not_on_branch", "unknown", "other_repo", "later"}


def test_c8_79_with_no_pull_requests_every_landing_is_as_git_gives_it(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    repo.commit("Start the shop", {"src/app.py": w.lines("app", 3)})
    repo.commit("Fix it", {"src/app.py": w.lines("app", 4)}, body="Repairs #1\n")
    with hubs.Hub() as hub:
        got = w.collect(repo, github=w.access(hub.url))
        assert len(hub.pages()) == 1 and len(hub.requests) == 1
    assert got.github == "read" and got.near_misses == 0
    assert [(x.pr, x.fix_signal, x.repairs) for x in got.document.landings] == [(None, False, ()), (None, True, ())]
    assert got.document.known == ()


# --- one pull request, one landing -------------------------------------------------------------------


@pytest.fixture()
def merged_every_way(tmp_path: Path) -> dict[str, object]:
    repo = w.Repo(tmp_path / "shop")
    ids = [repo.commit("Start the shop", {"src/app.py": w.lines("app", 3)})]
    repo.branch("cart")
    inner = [repo.commit(f"Cart step {n}", {f"src/cart_{n}.py": "x\n"}) for n in (1, 2)]
    repo.checkout("main")
    ids.append(repo.merge("cart", "Merge pull request #1 from acme/cart"))
    repo.branch("search")
    repo.commit("Search step 1", {"src/search.py": "a\n"})
    repo.commit("Search step 2", {"src/search.py": "b\n"})
    repo.checkout("main")
    ids.append(repo.squash("search", "Add search (#2)"))
    ids += [repo.commit(f"Rebased step {n}", {"src/rebased.py": w.lines("r", n)}) for n in (1, 2, 3)]
    ids += [repo.commit(f"Forwarded step {n}", {"src/forward.py": w.lines("f", n)}) for n in (1, 2)]
    ids.append(repo.commit("Two pull requests, one commit", {"src/both.py": "x\n"}))
    ids.append(repo.commit("The last one", {"src/last.py": "x\n"}))
    assert repo.first_parent() == ids and len(ids) == 10
    with hubs.Hub() as hub:
        hub.pulls = [
            hubs.pull(1, merged=ids[1], title="The cart"),
            hubs.pull(2, merged=ids[2], title="Search"),
            hubs.pull(3, merged=ids[5], title="Rebase merged, three commits"),
            hubs.pull(4, merged=ids[7], title="Fast-forwarded, two commits"),
            hubs.pull(6, merged=ids[8], title="The higher number"),
            hubs.pull(5, merged=ids[8], title="The lower number"),
            hubs.pull(7, merged=ids[9], title="Names the one that lost", body="Repairs #6\nRepairs #5\n"),
            hubs.pull(8, merged=inner[0], title="Merged as a commit inside another landing"),
            hubs.pull(9, merged="a" * 40, title="Merged as a commit this branch lacks"),
            hubs.pull(10, sha=ids[4], title="Never merged, though its test merge commit is a landing"),
        ]
        got = w.collect(repo, github=w.access(hub.url))
    return {"repo": repo, "ids": ids, "inner": inner, "got": got}


def test_c8_80_each_way_of_merging_gives_the_number_to_one_landing(merged_every_way: dict) -> None:
    landings = merged_every_way["got"].document.landings
    assert [landing.pr for landing in landings] == [None, 1, 2, None, None, 3, None, 4, 5, 7]


def test_c8_80_no_two_landings_carry_one_pull_request(merged_every_way: dict) -> None:
    carried = [landing.pr for landing in merged_every_way["got"].document.landings if landing.pr is not None]
    assert len(carried) == len(set(carried))


def test_c8_80_the_earlier_commits_of_a_rebase_merge_are_landings_of_their_own(merged_every_way: dict) -> None:
    landings = merged_every_way["got"].document.landings
    assert [(landing.pr, landing.repairs, landing.commits) for landing in landings[3:5]] == [
        (None, (), (landings[3].id,)), (None, (), (landings[4].id,)),
    ]


def test_c8_80_the_lower_number_wins_a_shared_commit_and_the_other_is_known_as_merged(merged_every_way: dict) -> None:
    document = merged_every_way["got"].document
    assert document.landings[8].pr == 5
    assert document.landings[9].repairs == (d.RepairRef(repo=None, number=6), d.RepairRef(repo=None, number=5))
    assert document.known == ((6, "pull_merged"),)


def test_c8_80_a_pull_request_merged_as_no_landing_changes_no_landing(merged_every_way: dict) -> None:
    carried = {landing.pr for landing in merged_every_way["got"].document.landings}
    assert carried.isdisjoint({8, 9, 10})


def test_c8_80_the_engine_links_the_document_without_complaint(merged_every_way: dict) -> None:
    document = merged_every_way["got"].document
    linked = d.link(document.landings, known=dict(document.known), confirmed=(), inferred=True, window_days=30, min_lines=1)
    ids = merged_every_way["ids"]
    assert (ids[9], ids[8]) in {(link.repairing, link.repaired) for link in linked.links if link.basis == "labeled"}
    assert {item.reason for item in linked.unresolved if item.repairing == ids[9]} == {"not_on_branch"}
