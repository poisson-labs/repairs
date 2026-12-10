"""Reverts are read from git's own revert line and from nothing else (C8.28)."""

from __future__ import annotations

from pathlib import Path

import pytest
from poisson_graph import defects as d

import repairs_world as w

OTHER = "0123456789abcdef0123456789abcdef01234567"


def start(tmp_path: Path) -> tuple[w.Repo, str]:
    repo = w.Repo(tmp_path / "shop")
    first = repo.commit("Start the shop", {"src/app.py": w.lines("app", 6)})
    return repo, first


def reverts_of(repo: w.Repo) -> list[tuple[str, ...]]:
    return [landing.reverts for landing in w.collect(repo).document.landings]


def test_c8_28_git_revert_is_read_from_its_message(tmp_path: Path) -> None:
    repo, _ = start(tmp_path)
    change = repo.commit("Change the app", {"src/app.py": w.lines("app", 4)})
    undo = repo.revert(change)
    assert f"This reverts commit {change}." in repo.git("log", "-1", "--format=%B", undo)
    assert reverts_of(repo) == [(), (), (change,)]


def test_c8_28_a_revert_of_a_merge_is_read(tmp_path: Path) -> None:
    repo, _ = start(tmp_path)
    repo.branch("cart")
    repo.commit("Cart step", {"src/cart.py": w.lines("cart", 3)})
    repo.checkout("main")
    merged = repo.merge("cart", "Merge the cart")
    undo = repo.revert(merged, "-m", "1")
    assert f"This reverts commit {merged}, reversing" in repo.git("log", "-1", "--format=%B", undo)
    assert reverts_of(repo) == [(), (), (merged,)]


def test_c8_28_a_revert_of_a_revert_gives_two_links(tmp_path: Path) -> None:
    repo, _ = start(tmp_path)
    one = repo.commit("Change the app", {"src/app.py": w.lines("app", 4)})
    two = repo.revert(one)
    three = repo.revert(two)
    document = w.collect(repo).document
    assert [landing.reverts for landing in document.landings] == [(), (), (one,), (two,)]
    linked = d.link(document.landings, known=dict(document.known), confirmed=(), inferred=False, window_days=30, min_lines=1)
    pairs = {(link.repairing, link.repaired) for link in linked.links if link.basis == "revert"}
    assert pairs == {(two, one), (three, two)}


@pytest.mark.parametrize(
    "body",
    [
        None,
        "It undoes the change made in " + OTHER,
        "    This reverts commit " + OTHER + ".",
        "\tThis reverts commit " + OTHER + ".",
        "> This reverts commit " + OTHER + ".",
        ">This reverts commit " + OTHER + ".",
        "This reverts commit " + OTHER[:7] + ".",
        "This reverts commit " + OTHER[:39] + ".",
        "This reverts commit " + OTHER.upper() + ".",
        "This reverts commit " + OTHER,
        "This reverts commit " + OTHER + ". And more.",
        "this reverts commit " + OTHER + ".",
        "Note: This reverts commit " + OTHER + ".",
    ],
    ids=["no-body", "prose", "indented", "tabbed", "quoted", "quoted-tight", "short-id", "39-hex", "upper-case",
         "no-full-stop", "text-after", "lower-case-this", "text-before"],
)
def test_c8_28_a_subject_that_starts_revert_with_no_such_line_gives_none(tmp_path: Path, body: str | None) -> None:
    repo, _ = start(tmp_path)
    repo.commit('Revert "Change the app"', {"src/app.py": w.lines("app", 5)}, body=body)
    assert reverts_of(repo) == [(), ()]


@pytest.mark.parametrize(
    "body",
    [
        "This reverts commit " + OTHER + ".",
        "Some words first.\n\nThis reverts commit " + OTHER + ".\n\nAnd some after.",
        "This reverts commit " + OTHER + ", reversing\nchanges made to " + "f" * 40 + ".",
    ],
    ids=["alone", "among-other-lines", "reversing"],
)
def test_c8_28_the_line_is_read_wherever_it_starts_a_line(tmp_path: Path, body: str) -> None:
    repo, _ = start(tmp_path)
    repo.commit("Undo it", {"src/app.py": w.lines("app", 5)}, body=body)
    assert reverts_of(repo) == [(), (OTHER,)]


def test_c8_28_trailing_whitespace_and_a_carriage_return_are_dropped(tmp_path: Path) -> None:
    repo, _ = start(tmp_path)
    message = b"Undo it\r\n\r\nThis reverts commit " + OTHER.encode() + b".  \r\n"
    repo.commit(message, {"src/app.py": w.lines("app", 5)}, cleanup="verbatim")
    assert b"\r" in repo.raw("cat-file", "commit", "HEAD").stdout
    assert reverts_of(repo) == [(), (OTHER,)]


def test_c8_28_a_revert_of_a_commit_of_the_same_landing_is_kept(tmp_path: Path) -> None:
    repo, _ = start(tmp_path)
    repo.branch("cart")
    inner = repo.commit("Cart step", {"src/cart.py": w.lines("cart", 3)})
    repo.revert(inner)
    repo.checkout("main")
    merged = repo.merge("cart", "Merge the cart")
    landing = w.collect(repo).document.landings[1]
    assert landing.id == merged
    assert inner in landing.commits
    assert landing.reverts == (inner,)


def test_c8_28_each_id_is_held_once_sorted_as_text(tmp_path: Path) -> None:
    repo, _ = start(tmp_path)
    named = ["c" * 40, "a" * 40, "b" * 40]
    repo.branch("undo")
    repo.commit("Undo one", {"a.txt": "1\n"}, body=f"This reverts commit {named[0]}.")
    repo.commit("Undo two", {"a.txt": "2\n"}, body=f"This reverts commit {named[1]}.\nThis reverts commit {named[0]}.")
    repo.commit("Undo three", {"a.txt": "3\n"}, body=f"This reverts commit {named[2]}.\n\nThis reverts commit {named[1]}.")
    repo.checkout("main")
    repo.merge("undo", "Merge the undoing")
    landing = w.collect(repo).document.landings[1]
    assert landing.reverts == ("a" * 40, "b" * 40, "c" * 40)


def test_c8_28_a_revert_line_in_the_landing_commit_and_in_one_it_brought_are_both_read(tmp_path: Path) -> None:
    repo, _ = start(tmp_path)
    repo.branch("undo")
    repo.commit("Undo one", {"a.txt": "1\n"}, body=f"This reverts commit {'e' * 40}.")
    repo.checkout("main")
    when = repo.tick()
    repo.git("merge", "-q", "--no-ff", "-m", f"Merge the undoing\n\nThis reverts commit {'d' * 40}.", "undo", at=when)
    landing = w.collect(repo).document.landings[1]
    assert landing.reverts == ("d" * 40, "e" * 40)
