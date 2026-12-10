"""A private page says so first, and is never written inside a git checkout, however the path
gets there; a public page may be (C8.137)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

import repairs_dashboard as db
import repairs_local as lv
import repairs_world as w

PRIVATE: dict[str, dict[str, Any]] = {
    "--private": {"by_model": db.by_model()},
    "--cost": {"cost": db.cost()},
    "both": {"by_model": db.by_model(), "cost": db.cost()},
}
CASES = sorted(PRIVATE)
CHECKOUT = ("checkout", db.CHECKOUT)


def first_text(node: db.Node) -> str:
    """The first run of text inside that is not white space, in the page's order."""
    for child in node.children:
        found = child.strip() if isinstance(child, str) else first_text(child)
        if found:
            return found
    return ""


def files(root: Path, case: str | None) -> db.Files:
    return db.Files(root, [db.rich(0), db.rich(1)], **(PRIVATE[case] if case else {}))


# --- the private line ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("case", CASES)
def test_c8_137_the_first_text_of_a_private_page_s_body_is_the_private_line(tmp_path: Path, case: str) -> None:
    made = files(tmp_path, case)
    written = made.write()
    assert written.private is True
    page = made.page()
    first = first_text(page.body)
    assert first == db.dash().PRIVATE_LINE == "Private: holds model data"
    assert page.header.kids[0].tag == "p" and page.header.kids[0].attrs == [("class", "private")]
    assert page.title.startswith("Private: ") and page.title == "Private: Repairs dashboard, acme/shop, main"
    assert page.raw.count("Private: holds model data") == 1
    assert page.has("by-model") is ("by_model" in PRIVATE[case]) and page.has("cost") is ("cost" in PRIVATE[case])
    done = made.run()
    assert (done.code, done.out, done.err) == (0, db.WROTE_PRIVATE.format(n=2), "")


def test_c8_137_a_public_page_has_no_private_line(tmp_path: Path) -> None:
    made = files(tmp_path, None)
    assert made.write().private is False
    page = made.page()
    assert "Private" not in page.raw and "private" not in page.seen().lower()
    assert page.header.tags() == ["h1", "table"] and page.title == "Repairs dashboard, acme/shop, main"
    assert [node for node in page.nodes if node.get("class") == "private"] == []


@pytest.mark.parametrize("case", CASES)
def test_c8_137_render_marks_the_page_private_with_either_document(case: str) -> None:
    page = db.page([db.rich(0)], **PRIVATE[case])
    assert first_text(page.body) == db.PRIVATE_LINE
    assert page.title.startswith("Private: ")


# --- where a private page may not go -----------------------------------------------------------------------------------


def checkout(root: Path) -> w.Repo:
    repo = w.Repo(root)
    repo.commit("Start the shop", {"src/app.py": w.lines("app", 4)})
    return repo


def refuses(made: db.Files, out: Path, watched: Path) -> None:
    """Both the call and the command refuse `out`, leaving everything under `watched` as it was."""
    before = lv.tree(watched)
    assert db.refusal(lambda: made.write(out=out)) == CHECKOUT, out
    done = made.run(out=out)
    assert (done.code, done.out, done.err) == (1, "", f"poisson-repairs: {db.CHECKOUT}\n"), out
    assert lv.tree(watched) == before, "a refusal leaves no file and no new folder"
    assert not os.path.lexists(out)


@pytest.mark.parametrize("case", CASES)
def test_c8_137_a_private_page_in_a_checkout_is_refused(tmp_path: Path, case: str) -> None:
    repo = checkout(tmp_path / "shop")
    (repo.root / "data").mkdir()
    made = files(tmp_path / "plain", case)
    for out in (repo.root / "page.html", repo.root / "data" / "page.html", repo.root / "src" / "page.html", repo.root / "new" / "deeper" / "page.html"):
        refuses(made, out, tmp_path)
    assert not (repo.root / "new").exists()
    assert repo.git("status", "--porcelain") == ""


@pytest.mark.parametrize("case", CASES)
def test_c8_137_a_private_page_below_a_symlink_into_a_checkout_is_refused(tmp_path: Path, case: str) -> None:
    repo = checkout(tmp_path / "shop")
    (repo.root / "data").mkdir()
    made = files(tmp_path / "plain", case)
    (made.root / "link").symlink_to(repo.root / "data", target_is_directory=True)
    (made.root / "to-root").symlink_to(repo.root, target_is_directory=True)
    for out in (made.root / "link" / "page.html", made.root / "to-root" / "page.html", made.root / "link" / "new" / "page.html"):
        refuses(made, out, tmp_path)
    assert list((repo.root / "data").iterdir()) == []


@pytest.mark.parametrize("case", CASES)
def test_c8_137_a_private_page_in_a_linked_worktree_is_refused(tmp_path: Path, case: str) -> None:
    repo = checkout(tmp_path / "shop")
    tree = tmp_path / "second-tree"
    repo.git("worktree", "add", "-q", "-b", "side", str(tree))
    assert (tree / ".git").is_file(), "a linked worktree holds a .git file, not a folder"
    (tree / "docs").mkdir()
    made = files(tmp_path / "plain", case)
    for out in (tree / "page.html", tree / "docs" / "page.html"):
        refuses(made, out, tmp_path)


@pytest.mark.parametrize("case", CASES)
def test_c8_137_a_private_page_inside_the_git_folder_is_refused(tmp_path: Path, case: str) -> None:
    repo = checkout(tmp_path / "shop")
    made = files(tmp_path / "plain", case)
    for out in (repo.root / ".git" / "page.html", repo.root / ".git" / "info" / "page.html", repo.root / ".git" / "new" / "page.html"):
        refuses(made, out, tmp_path)
    # A path with a part named .git is refused though no checkout is there.
    lone = tmp_path / "lone" / ".git"
    lone.mkdir(parents=True)
    refuses(made, lone / "page.html", tmp_path)
    refuses(made, tmp_path / "lone" / "sub" / ".git" / "page.html", tmp_path)


@pytest.mark.parametrize("case", CASES)
def test_c8_137_a_private_page_in_a_bare_repository_is_refused(tmp_path: Path, case: str) -> None:
    repo = checkout(tmp_path / "shop")
    bare = tmp_path / "shop-bare"
    repo.git("clone", "-q", "--bare", str(repo.root), str(bare))
    assert not (bare / ".git").exists() and all((bare / name).exists() for name in ("HEAD", "objects", "refs"))
    made = files(tmp_path / "plain", case)
    for out in (bare / "page.html", bare / "hooks" / "page.html", bare / "pages" / "page.html"):
        refuses(made, out, tmp_path)


@pytest.mark.parametrize("case", CASES)
def test_c8_137_the_checkout_is_judged_without_git_made_by_hand(tmp_path: Path, case: str) -> None:
    # No git made these: an entry named .git, as a folder and as a file, and the three names of a bare repository.
    made = files(tmp_path / "plain", case)
    folder = tmp_path / "by-hand-folder"
    (folder / ".git").mkdir(parents=True)
    (folder / "deep" / "er").mkdir(parents=True)
    as_file = tmp_path / "by-hand-file"
    as_file.mkdir()
    (as_file / ".git").write_bytes(b"gitdir: /nowhere\n")
    bare = tmp_path / "by-hand-bare"
    for name in ("objects", "refs"):
        (bare / name).mkdir(parents=True)
    (bare / "HEAD").write_bytes(b"ref: refs/heads/main\n")
    for out in (folder / "page.html", folder / "deep" / "er" / "page.html", as_file / "page.html", bare / "page.html"):
        refuses(made, out, tmp_path)
    # Two of the three names are not a repository.
    partly = tmp_path / "partly"
    for name in ("objects", "refs"):
        (partly / name).mkdir(parents=True)
    made.write(out=partly / "page.html")
    assert (partly / "page.html").is_file()


@pytest.mark.parametrize("case", CASES)
def test_c8_137_the_checkout_is_refused_before_any_input_is_opened(tmp_path: Path, case: str) -> None:
    repo = checkout(tmp_path / "shop")
    made = files(tmp_path / "plain", case)
    out = repo.root / "page.html"
    gone = made.inputs / "no-such-results.jsonl"
    paths = {"by_model": made.by_model, "cost": made.cost}
    call = lambda: db.dash().write(gone, out=out, **paths, repo=None, branch=None)  # noqa: E731
    assert db.refusal(call) == CHECKOUT, "a missing --from there still gives checkout"
    # Every input unusable, the series' options wrong, and --out an input's own name inside the checkout: still checkout.
    made.source.write_bytes(b"not json\n")
    for path in (made.by_model, made.cost):
        if path is not None:
            path.write_bytes(b"not json\n")
    assert db.refusal(lambda: made.write(out=out)) == CHECKOUT
    assert db.refusal(lambda: made.write(out=out, repo="not a slug", branch="main")) == CHECKOUT
    with lv.opened() as seen:
        assert db.refusal(lambda: made.write(out=out)) == CHECKOUT
    inputs = {str(path) for path in (made.source, made.by_model, made.cost) if path is not None}
    assert [path for path in seen if path in inputs] == [], "no input was opened"
    inside = db.Files(repo.root / "kept", [db.rich(0)], **PRIVATE[case])
    target = inside.by_model or inside.cost
    assert db.refusal(lambda: inside.write(out=target)) == CHECKOUT, "the checkout is judged before --out is compared with the inputs"


@pytest.mark.parametrize("case", CASES)
def test_c8_137_the_check_runs_no_program(tmp_path: Path, case: str, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = checkout(tmp_path / "shop")
    made = files(tmp_path / "plain", case)

    def refuse(*args: Any, **more: Any) -> Any:
        raise AssertionError("a program was started")

    for name in ("Popen", "run", "call", "check_call", "check_output", "getoutput", "getstatusoutput"):
        monkeypatch.setattr(subprocess, name, refuse)
    monkeypatch.setattr(os, "system", refuse)
    monkeypatch.setattr(os, "popen", refuse)
    monkeypatch.setenv("PATH", "")
    assert db.refusal(lambda: made.write(out=repo.root / "page.html")) == CHECKOUT
    assert db.refusal(lambda: made.write(out=repo.root / ".git" / "page.html")) == CHECKOUT
    assert made.write().private is True and made.out.is_file()


def test_c8_137_a_private_page_outside_any_checkout_is_written_through_a_symlink_out_of_one(tmp_path: Path) -> None:
    # The path is judged where it resolves to: this one names a checkout and lands outside it.
    repo = checkout(tmp_path / "shop")
    made = files(tmp_path / "plain", "both")
    (repo.root / "outside").symlink_to(made.root / "out", target_is_directory=True)
    made.write(out=repo.root / "outside" / "page.html")
    assert (made.root / "out" / "page.html").is_file()


def test_c8_137_a_public_page_is_written_inside_a_checkout(tmp_path: Path) -> None:
    repo = checkout(tmp_path / "shop")
    tree = tmp_path / "second-tree"
    repo.git("worktree", "add", "-q", "-b", "side", str(tree))
    (repo.root / "docs").mkdir()
    made = files(tmp_path / "plain", None)
    for out in (repo.root / "page.html", repo.root / "docs" / "page.html", tree / "page.html"):
        assert made.write(out=out).private is False
        assert out.read_bytes() == made.out.read_bytes() if made.out.exists() else out.is_file()
        done = made.run(out=out)
        assert (done.code, done.out, done.err) == (0, db.WROTE.format(n=2), "")
    assert repo.git("status", "--porcelain").splitlines() == ["?? docs/", "?? page.html"]
    # The results file itself may sit in a checkout, and so may the private documents: only --out is judged.
    inside = db.Files(repo.root / "kept", [db.rich(0)], by_model=db.by_model(), cost=db.cost())
    assert inside.write(out=tmp_path / "plain" / "out" / "private.html").private is True
