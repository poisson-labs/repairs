"""Landings are the branch's first-parent entries, and each holds the commits it brought (C8.27)."""

from __future__ import annotations

from pathlib import Path

import pytest

import repairs_world as w


@pytest.fixture()
def history(tmp_path: Path) -> dict[str, object]:
    """A direct first commit, a merge commit that brings five commits, a squashed commit and a
    direct commit."""
    repo = w.Repo(tmp_path / "shop")
    first = repo.commit("Start the shop", {"src/app.py": w.lines("app", 6)})
    repo.branch("cart")
    side = [repo.commit(f"Cart part {n}", {f"src/cart_{n}.py": w.lines(f"cart{n}", 3)}) for n in range(1, 6)]
    repo.checkout("main")
    merged = repo.merge("cart", "Merge the cart")
    repo.branch("search")
    repo.commit("Search step 1", {"src/search.py": w.lines("search", 3)})
    repo.commit("Search step 2", {"src/search.py": w.lines("search", 5)})
    repo.checkout("main")
    squashed = repo.squash("search", "Add search")
    direct = repo.commit("Tidy the app", {"src/app.py": w.lines("app", 7)})
    return {"repo": repo, "first": first, "side": side, "merged": merged, "squashed": squashed, "direct": direct}


def test_c8_27_landings_are_the_first_parent_entries_oldest_first(history: dict) -> None:
    repo = history["repo"]
    document = w.collect(repo).document
    expected = [history["first"], history["merged"], history["squashed"], history["direct"]]
    assert repo.first_parent() == expected
    assert [landing.id for landing in document.landings] == expected
    assert document.head == history["direct"]


def test_c8_27_a_commit_inside_a_merge_is_not_a_landing(history: dict) -> None:
    document = w.collect(history["repo"]).document
    ids = {landing.id for landing in document.landings}
    assert ids.isdisjoint(history["side"])
    assert len(document.landings) == 4


def test_c8_27_a_merge_holds_the_commits_it_brought_its_own_id_first_the_rest_as_text(history: dict) -> None:
    repo = history["repo"]
    merged, side = history["merged"], history["side"]
    # The order git gives them in is not text order, so a collector that keeps git's order fails.
    assert repo.brought(merged)[1:] not in (sorted(side), sorted(side, reverse=True))
    assert side not in (sorted(side), sorted(side, reverse=True))
    landing = w.collect(repo).document.landings[1]
    assert landing.commits == (merged, *sorted(side))


def test_c8_27_a_squashed_and_a_direct_commit_hold_themselves(history: dict) -> None:
    document = w.collect(history["repo"]).document
    assert document.landings[2].commits == (history["squashed"],)
    assert document.landings[3].commits == (history["direct"],)


def test_c8_27_the_first_commit_is_a_landing_that_holds_itself(history: dict) -> None:
    first = w.collect(history["repo"]).document.landings[0]
    assert first.id == history["first"]
    assert first.commits == (history["first"],)


def test_c8_27_each_landing_carries_its_committer_time(history: dict) -> None:
    repo = history["repo"]
    document = w.collect(repo).document
    assert [landing.at for landing in document.landings] == [repo.time_of(landing.id) for landing in document.landings]
    assert document.landings[0].at == w.utc(w.T0)
