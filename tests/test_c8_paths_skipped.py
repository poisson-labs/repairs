"""Files changed per class, and the files too large or too binary to read line by line (C8.84)."""

from __future__ import annotations

from pathlib import Path

import pytest
from poisson_graph import defects as d

import repairs_world as w

MIB = 1_048_576
BINARY = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + bytes(range(256))


def sized(size: int, mark: str = "row") -> bytes:
    """Text of exactly `size` bytes, in lines of 16 bytes, each different from every other."""
    rows = [f"{mark} {n:011d}\n".encode("ascii") for n in range(size // 16)]
    assert all(len(row) == 16 for row in rows)
    return b"".join(rows) + b"x" * (size % 16)


def swap(data: bytes, rows: tuple[int, ...]) -> bytes:
    """`data` with the 16-byte lines at `rows` (from 0) changed, the size kept."""
    out = bytearray(data)
    for row in rows:
        out[row * 16:row * 16 + 3] = b"new"
    return bytes(out)


def paths(product: int = 0, tests_ci: int = 0, docs: int = 0) -> d.Paths:
    return d.Paths(product=product, tests_ci=tests_ci, docs=docs)


def test_c8_84_each_entry_of_the_diff_counts_once_in_its_class(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    one = repo.commit("Start the shop", {
        "src/gone.py": w.lines("gone", 4), "src/mode.sh": "#!/bin/sh\necho hello\n", "src/moved.py": w.lines("moved", 6),
        "README.md": "The shop\n",
    })
    repo.move("src/moved.py", "docs/moved.txt")
    repo.path("src/mode.sh").chmod(0o755)
    repo.commit("Five kinds of change", {"src/new.py": w.lines("new", 3), "src/gone.py": None, "tests/__init__.py": ""})
    assert repo.git("diff-tree", "-r", "--name-status", "-M100%", "HEAD^", "HEAD").split() == [
        "R100", "src/moved.py", "docs/moved.txt", "D", "src/gone.py", "M", "src/mode.sh", "A", "src/new.py", "A", "tests/__init__.py",
    ]
    document = w.collect(repo).document
    assert document.landings[0].paths == paths(product=3, docs=1)
    assert document.landings[1].paths == paths(product=3, tests_ci=1, docs=1)
    assert document.landings[1].rewrites == (d.Rewrite(target=one, cls="product", lines=4),)
    assert document.skipped_files == 0


def test_c8_84_a_landing_with_an_empty_diff_has_no_paths(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    repo.commit("Start the shop", {"src/app.py": w.lines("app", 3)})
    repo.commit("Nothing changed")
    assert w.collect(repo).document.landings[1].paths == paths()


@pytest.fixture(scope="module")
def heavy(tmp_path_factory: pytest.TempPathFactory) -> dict[str, object]:
    """A binary file, a file one byte over the bound and a file exactly at it, each modified;
    the large one in three landings. Built once: the files are a megabyte each."""
    repo = w.Repo(tmp_path_factory.mktemp("heavy") / "shop")
    over, exact = sized(MIB + 1, "ovr"), sized(MIB, "exa")
    assert len(over) == MIB + 1 and len(exact) == MIB
    one = repo.commit("Start the shop", {
        "docs/pic.png": BINARY, "src/over.txt": over, "src/exact.txt": exact, "src/app.py": w.lines("app", 5),
        "src/grow.txt": w.lines("grow", 4),
    })
    repo.commit("Change all three", {
        "docs/pic.png": BINARY + b"\x00more", "src/over.txt": swap(over, (10,)), "src/exact.txt": swap(exact, (5, 700)),
    })
    repo.commit("Change the large one again", {"src/over.txt": swap(over, (10, 20))})
    repo.commit("And again", {"src/over.txt": swap(over, (10, 20, 30)), "src/app.py": w.lines("app", 4)})
    repo.commit("Add a binary file", {"src/new.bin": BINARY})
    repo.commit("Grow a small file past the bound", {"src/grow.txt": sized(MIB + 1, "grw")})
    repo.commit("Delete the binary file", {"docs/pic.png": None})
    return {"repo": repo, "one": one, "got": w.collect(repo)}


def test_c8_84_a_binary_and_a_large_file_count_in_paths(heavy: dict) -> None:
    landings = heavy["got"].document.landings
    assert landings[0].paths == paths(product=4, docs=1)
    assert landings[1].paths == paths(product=2, docs=1)
    assert landings[2].paths == paths(product=1)
    assert landings[4].paths == paths(product=1)


def test_c8_84_they_give_no_rewrites_and_a_file_exactly_at_the_bound_is_read(heavy: dict) -> None:
    landings, one = heavy["got"].document.landings, heavy["one"]
    assert landings[1].rewrites == (d.Rewrite(target=one, cls="product", lines=2),)
    assert landings[2].rewrites == ()
    assert landings[3].rewrites == (d.Rewrite(target=one, cls="product", lines=1),)
    assert landings[5].rewrites == ()
    assert landings[6].rewrites == ()


def test_c8_84_skipped_files_counts_each_landing_and_path(heavy: dict) -> None:
    # The binary file modified once and deleted once: 2. The large file modified in three
    # landings: 3. The file that grew past the bound: 1. The added binary file: 0.
    assert heavy["got"].document.skipped_files == 6


def test_c8_84_the_count_is_on_the_collect_line(tmp_path: Path, heavy: dict) -> None:
    done = w.command("collect", "--out", tmp_path / "landings.json", "--offline", cwd=heavy["repo"].root)
    assert done.line()["skipped_files"] == 6


def test_c8_84_an_added_binary_file_adds_nothing(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    repo.commit("Start the shop", {"src/app.py": w.lines("app", 3)})
    repo.commit("Add a binary file and a large one", {"src/new.bin": BINARY, "src/large.txt": sized(MIB + 1)})
    document = w.collect(repo).document
    assert document.landings[1].paths == paths(product=2)
    assert document.skipped_files == 0


def test_c8_84_an_ignored_path_adds_nothing_anywhere(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    big = sized(MIB + 1, "vnd")
    one = repo.commit("Start the shop", {
        ".poisson/repairs.toml": '[paths]\nignore = ["vendor/**", "uv.lock"]\n',
        "vendor/lib.js": w.lines("lib", 8), "vendor/blob.bin": BINARY, "vendor/big.txt": big, "uv.lock": w.lines("lock", 5),
        "src/app.py": w.lines("app", 6),
    })
    repo.commit("Change vendored files and one of ours", {
        "vendor/lib.js": w.lines("lib", 4), "vendor/blob.bin": BINARY + b"\x00", "vendor/big.txt": swap(big, (3,)),
        "uv.lock": w.lines("lock", 2), "src/app.py": w.lines("app", 5),
    })
    repo.commit("Change vendored files alone", {"vendor/lib.js": w.lines("lib", 2), "vendor/new.js": "x\n", "uv.lock": None})
    document = w.collect(repo).document
    assert document.landings[0].paths == paths(product=2)
    assert document.landings[1].paths == paths(product=1)
    assert document.landings[1].rewrites == (d.Rewrite(target=one, cls="product", lines=1),)
    assert document.landings[2].paths == paths()
    assert document.landings[2].rewrites == ()
    assert document.skipped_files == 0


def test_c8_84_a_link_a_type_change_and_a_submodule_entry_count_once_and_are_not_read(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    repo.plant(b"src/app.py", w.lines("app", 6))
    repo.plant(b"src/plain.txt", w.lines("plain", 4))
    repo.commit("Start the shop", staged=True)
    repo.plant(b"src/link", "app.py", mode="120000")
    repo.raw("update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},libs/sub")
    repo.commit("Add a link and a submodule", staged=True)
    repo.plant(b"src/link", "plain.txt", mode="120000")
    repo.plant(b"src/plain.txt", "app.py", mode="120000")
    repo.raw("update-index", "--add", "--cacheinfo", f"160000,{'2' * 40},libs/sub")
    repo.commit("Change all three", staged=True)
    assert repo.git("diff-tree", "-r", "--name-status", "HEAD^", "HEAD").split() == ["M", "libs/sub", "M", "src/link", "T", "src/plain.txt"]
    document = w.collect(repo).document
    assert document.landings[1].paths == paths(product=2)
    assert document.landings[2].paths == paths(product=3)
    assert document.landings[1].rewrites == () and document.landings[2].rewrites == ()
    assert document.skipped_files == 0
