"""Rewrites name the landing that wrote each line a later landing changed or deleted (C8.29)."""

from __future__ import annotations

from pathlib import Path

from poisson_graph import defects as d

import repairs_world as w


def changed(text: str, numbers: tuple[int, ...], mark: str) -> str:
    """`text` with the lines at `numbers` (from 1) replaced by new ones."""
    rows = text.splitlines(keepends=True)
    for number in numbers:
        rows[number - 1] = f"{mark} {number}\n"
    return "".join(rows)


def rewrite(target: str, cls: str, lines: int) -> d.Rewrite:
    return d.Rewrite(target=target, cls=cls, lines=lines)


def test_c8_29_changed_lines_are_charged_to_the_landing_that_wrote_them(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    app = w.lines("app", 10)
    one = repo.commit("Start the shop", {"src/app.py": app})
    two = repo.commit("Add lines only", {"src/app.py": app + w.lines("more", 4), "src/new.py": w.lines("new", 3)})
    three = repo.commit("Change three lines", {"src/app.py": changed(app, (2, 5, 9), "edit") + w.lines("more", 4)})
    document = w.collect(repo).document
    assert [landing.id for landing in document.landings] == [one, two, three]
    assert document.landings[0].rewrites == ()
    assert document.landings[1].rewrites == ()
    assert document.landings[2].rewrites == (rewrite(one, "product", 3),)


def test_c8_29_deleted_lines_are_charged_too(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    one = repo.commit("Start the shop", {"src/app.py": w.lines("app", 10), "src/gone.py": w.lines("gone", 4)})
    repo.commit("Drop lines and a file", {"src/app.py": w.lines("app", 8), "src/gone.py": None})
    assert w.collect(repo).document.landings[1].rewrites == (rewrite(one, "product", 6),)


def test_c8_29_an_unedited_rename_gives_no_rewrites_and_counts_as_one_path(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    repo.commit("Start the shop", {"src/old_name.py": w.lines("body", 8), "src/app.py": w.lines("app", 3)})
    repo.move("src/old_name.py", "src/new_name.py")
    repo.commit("Rename the module")
    landing = w.collect(repo).document.landings[1]
    assert landing.rewrites == ()
    assert landing.paths == d.Paths(product=1, tests_ci=0, docs=0)


def test_c8_29_an_edit_after_a_rename_is_charged_to_the_landing_that_wrote_the_lines(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    body = w.lines("body", 8)
    one = repo.commit("Start the shop", {"src/old_name.py": body, "src/app.py": w.lines("app", 3)})
    repo.move("src/old_name.py", "src/new_name.py")
    renamed = repo.commit("Rename the module")
    repo.commit("Edit three lines", {"src/new_name.py": changed(body, (1, 4, 8), "edit")})
    landing = w.collect(repo).document.landings[2]
    assert landing.rewrites == (rewrite(one, "product", 3),)
    assert all(item.target != renamed for item in landing.rewrites)


def test_c8_29_a_rename_with_edits_is_a_deletion_and_an_addition(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    body = w.lines("body", 12)
    one = repo.commit("Start the shop", {"src/old_name.py": body, "src/app.py": w.lines("app", 3)})
    two = repo.commit("Edit two lines", {"src/old_name.py": changed(body, (3, 4), "edit")})
    repo.move("src/old_name.py", "src/new_name.py")
    repo.commit("Rename and edit", {"src/new_name.py": changed(changed(body, (3, 4), "edit"), (10,), "again")})
    landing = w.collect(repo).document.landings[2]
    assert landing.paths == d.Paths(product=2, tests_ci=0, docs=0)
    assert landing.rewrites == (rewrite(one, "product", 10), rewrite(two, "product", 2))


def test_c8_29_lines_a_merge_brought_are_charged_to_the_merge(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    repo.commit("Start the shop", {"src/app.py": w.lines("app", 3)})
    repo.branch("cart")
    cart = w.lines("cart", 6)
    inner = repo.commit("Cart step", {"src/cart.py": cart})
    repo.checkout("main")
    merged = repo.merge("cart", "Merge the cart")
    repo.commit("Change the cart", {"src/cart.py": changed(cart, (2, 3), "edit")})
    landing = w.collect(repo).document.landings[2]
    assert landing.rewrites == (rewrite(merged, "product", 2),)
    assert inner not in {item.target for item in landing.rewrites}


def test_c8_29_rewrites_are_summed_per_target_and_class_in_branch_then_class_order(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    app, checks, guide = w.lines("app", 10), w.lines("check", 6), w.lines("guide", 6)
    one = repo.commit("Start the shop", {
        "src/app.py": app, "src/util.py": w.lines("util", 5), "tests/test_app.py": checks, "docs/guide.md": guide,
    })
    extra = w.lines("extra", 5)
    more_checks = w.lines("later", 4)
    two = repo.commit("Add more", {"src/extra.py": extra, "tests/test_extra.py": more_checks})
    repo.commit("Touch everything", {
        "docs/guide.md": changed(guide, (1,), "edit"),
        "tests/test_extra.py": changed(more_checks, (1, 2, 3), "edit"),
        "tests/test_app.py": changed(checks, (2, 3), "edit"),
        "src/extra.py": changed(extra, (5,), "edit"),
        "src/util.py": changed(w.lines("util", 5), (1, 2), "edit"),
        "src/app.py": changed(app, (1, 2, 3, 4), "edit"),
    })
    landing = w.collect(repo).document.landings[2]
    assert landing.rewrites == (
        rewrite(one, "product", 6),
        rewrite(one, "tests_ci", 2),
        rewrite(one, "docs", 1),
        rewrite(two, "product", 1),
        rewrite(two, "tests_ci", 3),
    )


def test_c8_29_the_first_landing_gives_none(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    repo.commit("Start the shop", {"src/app.py": w.lines("app", 10)})
    assert w.collect(repo).document.landings[0].rewrites == ()
