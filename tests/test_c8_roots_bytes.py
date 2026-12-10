"""First commits, branches with no commit, bytes that are not UTF-8, and commit times (C8.87)."""

from __future__ import annotations

from pathlib import Path

import pytest
from poisson_graph import defects as d

import repairs_world as w


def test_c8_87_the_first_landing_counts_every_file_it_adds(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    repo.commit("Start the shop", {
        "src/app.py": w.lines("app", 3), "src/cart.py": w.lines("cart", 3), "pyproject.toml": "[project]\n",
        "tests/test_app.py": "x\n", "tests/test_cart.py": "y\n", "README.md": "The shop\n",
    })
    first = w.collect(repo).document.landings[0]
    assert first.paths == d.Paths(product=3, tests_ci=2, docs=1)
    assert first.rewrites == ()


def test_c8_87_a_branch_with_no_commit_gives_an_empty_document(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    for branch in (None, "main"):
        got = w.collect(repo, branch=branch)
        assert got.document == d.Document(
            repo="acme/shop", branch="main", head=None, known=(), skipped_files=0, releases=(), landings=(),
        )
        assert got.tags_skipped == 0


def test_c8_87_the_command_writes_the_empty_document(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    out = tmp_path / "landings.json"
    line = w.command("collect", "--out", out, "--offline", cwd=repo.root).line()
    assert (line["head"], line["landings"], line["releases"], line["branch"]) == (None, 0, 0, "main")
    document = d.from_json(out.read_text(encoding="ascii"))
    assert document.head is None and document.landings == () and document.releases == () and document.known == ()


def test_c8_87_a_message_that_is_not_utf_8_is_read(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    one = repo.commit("Start the shop", {"src/app.py": w.lines("app", 3)})
    other = "9" * 40
    repo.commit(b"Fix the caf\xe9 crash \xff\xfe", {"src/app.py": w.lines("app", 4)},
                body=b"Voil\xe0 \xff.\nThis reverts commit " + other.encode() + b".\n\xfe\xff")
    repo.commit(b"\xff\xfe\xfd", {"src/app.py": w.lines("app", 5)})
    document = w.collect(repo).document
    assert [landing.fix_signal for landing in document.landings] == [False, True, False]
    assert [landing.reverts for landing in document.landings] == [(), (other,), ()]
    assert document.landings[0].id == one


ODD = [
    (b"src/caf\xe9.py", "product"),
    (b"tests/\xff\xfe.py", "tests_ci"),
    (b"docs/notes \xe9t\xe9.md", "docs"),
    ("src/a b/naïve file.py".encode("utf-8"), "product"),
    (b"src/new\nline.py", "product"),
    (b"docs/tab\there \"quoted\".rst", "docs"),
    ("tests/ünï cödé/test_ø.py".encode("utf-8"), "tests_ci"),
]


def test_c8_87_paths_with_odd_bytes_are_classified_and_read(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    for name, _ in ODD:
        repo.plant(name, w.lines("row", 6))
    one = repo.commit("Start with odd paths", staged=True)
    for name, _ in ODD:
        repo.plant(name, w.lines("row", 6).replace("row 2\n", "edit 2\n").replace("row 5\n", "edit 5\n"))
    repo.commit("Change two lines of each", staged=True)
    document = w.collect(repo).document
    assert document.landings[0].paths == d.Paths(product=3, tests_ci=2, docs=2)
    assert document.landings[1].paths == d.Paths(product=3, tests_ci=2, docs=2)
    assert document.landings[1].rewrites == (
        d.Rewrite(target=one, cls="product", lines=6),
        d.Rewrite(target=one, cls="tests_ci", lines=4),
        d.Rewrite(target=one, cls="docs", lines=4),
    )
    assert document.skipped_files == 0


def test_c8_87_the_command_writes_ascii_for_a_history_with_odd_bytes(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    for name, _ in ODD:
        repo.plant(name, w.lines("row", 3))
    repo.commit(b"Fix \xff", staged=True)
    out = tmp_path / "landings.json"
    done = w.command("collect", "--out", out, "--offline", cwd=repo.root)
    assert done.line()["landings"] == 1
    assert done.raw_err == b""
    out.read_bytes().decode("ascii")


def test_c8_87_the_time_is_the_committer_time_in_utc(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    repo.commit("Start the shop", {"src/app.py": w.lines("app", 3)})
    when = w.T0 + 5 * w.HOUR + 17
    env = {"GIT_AUTHOR_DATE": f"{w.T0 - 400 * w.DAY} +0900", "GIT_COMMITTER_DATE": f"{when} -0730"}
    two = repo.commit("Written long ago, committed now", {"src/app.py": w.lines("app", 4)}, at=when, env=env)
    assert repo.git("log", "-1", "--format=%ct %cI", two).split()[1].endswith("-07:30")
    landing = w.collect(repo).document.landings[1]
    assert landing.at == w.utc(when)
    assert landing.at.utcoffset().total_seconds() == 0


def test_c8_87_a_malformed_time_zone_is_read(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    repo.commit("Start the shop", {"src/app.py": w.lines("app", 3)})
    repo.commit("Second", {"src/app.py": w.lines("app", 4)})
    raw = repo.raw("cat-file", "commit", "HEAD").stdout
    when = w.T0 + 2 * w.HOUR + 5
    crafted = raw.replace(f"committer Test Committer <committer@example.invalid> {w.T0 + w.HOUR} +0000".encode(),
                          f"committer Test Committer <committer@example.invalid> {when} +051800".encode())
    assert crafted != raw
    odd = repo.git("hash-object", "-t", "commit", "-w", "--literally", "--stdin", feed=crafted)
    repo.git("update-ref", "refs/heads/main", odd)
    repo.git("reset", "-q", "--hard")
    repo.commit("Third", {"src/app.py": w.lines("app", 5)}, at=when + w.HOUR)
    assert int(repo.git("log", "-1", "--format=%ct", odd)) == when
    document = w.collect(repo).document
    assert [landing.at for landing in document.landings] == [w.utc(w.T0), w.utc(when), w.utc(when + w.HOUR)]
    assert document.landings[1].id == odd


def stepped(root: Path, offsets: list[int]) -> w.Repo:
    """A branch whose commits are dated at `offsets` hours after the first."""
    repo = w.Repo(root)
    for n, hours in enumerate(offsets):
        repo.commit(f"Step {n}", {"src/app.py": w.lines("app", n + 2)}, at=w.T0 + hours * w.HOUR)
    return repo


@pytest.mark.parametrize("offsets", [[0, 48, 23], [0, 48, 30, 23], [0, 100, 0], [0, 25, 26, 0, 27]],
                         ids=["one-step-back", "back-from-the-latest-not-the-last", "back-to-the-start", "in-the-middle"])
def test_c8_87_a_step_back_of_more_than_a_day_is_refused(tmp_path: Path, offsets: list[int]) -> None:
    repo = stepped(tmp_path / "shop", offsets)
    reason, _ = w.reason_of(lambda: w.collect(repo))
    assert reason == "commit_times"
    out = tmp_path / "landings.json"
    w.refused(w.command("collect", "--out", out, "--offline", cwd=repo.root), out=out)


@pytest.mark.parametrize("offsets", [[0, 48, 25], [0, 48, 24], [0, 48, 30, 25, 47], [0, 0, 0]],
                         ids=["23-hours", "exactly-a-day", "twice-within-a-day", "the-same-second"])
def test_c8_87_a_step_back_within_a_day_is_read(tmp_path: Path, offsets: list[int]) -> None:
    repo = stepped(tmp_path / "shop", offsets)
    document = w.collect(repo).document
    assert [landing.at for landing in document.landings] == [w.utc(w.T0 + hours * w.HOUR) for hours in offsets]
    d.link(document.landings, known={}, confirmed=(), inferred=True, window_days=30, min_lines=1)
