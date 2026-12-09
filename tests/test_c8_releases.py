"""Release tags, the landing each holds and the tags left out (C8.83)."""

from __future__ import annotations

from pathlib import Path

import pytest
from poisson_graph import defects as d

import repairs_world as w


@pytest.fixture()
def tagged(tmp_path: Path) -> dict[str, object]:
    repo = w.Repo(tmp_path / "shop")
    ids = [repo.commit(f"Step {n}", {"src/app.py": w.lines("app", n + 2)}) for n in range(1, 6)]
    repo.branch("release-1")
    side = repo.commit("A fix on the release branch", {"src/app.py": w.lines("side", 3)})
    repo.checkout("main")
    ids += [repo.commit(f"Step {n}", {"src/app.py": w.lines("app", n + 2)}) for n in range(6, 8)]
    repo.git("checkout", "-q", "--orphan", "elsewhere")
    stray = repo.commit("Another history", {"other.txt": "other\n"})
    repo.checkout("main")

    repo.tag("v0.1.0", ids[1])
    repo.tag("v1.0", ids[3], annotated_at=w.T0 + 90 * w.DAY)
    repo.tag("v0.2.0-rc1", ids[2])
    repo.tag("v0.2.0a1", ids[2])
    repo.tag("v1", ids[2])
    repo.tag("nightly", ids[6])
    repo.tag("v1.1.0", side)
    repo.tag("v9.0.0", stray)
    repo.git("update-ref", "refs/tags/v8.0.0", repo.git("rev-parse", f"{ids[0]}^{{tree}}"))
    return {"repo": repo, "ids": ids, "side": side}


def release(tag: str, at: object, landing: str) -> d.Release:
    return d.Release(tag=tag, at=at, landing=landing)


def test_c8_83_final_version_tags_are_releases_and_the_others_are_not(tagged: dict) -> None:
    document = w.collect(tagged["repo"]).document
    assert sorted(item.tag for item in document.releases) == ["v0.1.0", "v1.0", "v1.1.0"]


def test_c8_83_each_release_has_its_landing_and_its_time(tagged: dict) -> None:
    repo, ids, side = tagged["repo"], tagged["ids"], tagged["side"]
    document = w.collect(repo).document
    assert document.releases == (
        release("v0.1.0", repo.time_of(ids[1]), ids[1]),
        release("v1.0", w.utc(w.T0 + 90 * w.DAY), ids[3]),
        release("v1.1.0", repo.time_of(side), ids[4]),
    )
    assert repo.time_of(ids[3]) != w.utc(w.T0 + 90 * w.DAY)


def test_c8_83_a_tag_with_no_landing_and_one_on_a_tree_are_left_out_and_counted(tmp_path: Path, tagged: dict) -> None:
    got = w.collect(tagged["repo"])
    assert got.tags_skipped == 2
    assert {"v9.0.0", "v8.0.0"}.isdisjoint(item.tag for item in got.document.releases)
    done = w.command("collect", "--out", tmp_path / "landings.json", "--offline", "--branch", "main", cwd=tagged["repo"].root)
    assert done.line()["tags_skipped"] == 2
    assert done.line()["releases"] == 3


def test_c8_83_releases_are_in_place_then_time_then_tag_order(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    ids = [repo.commit(f"Step {n}", {"src/app.py": w.lines("app", n + 2)}) for n in range(1, 4)]
    repo.tag("v3.0.0", ids[0])
    repo.tag("v0.1.1", ids[1])
    repo.tag("v0.1.0", ids[1])
    repo.tag("v0.0.9", ids[1], annotated_at=w.T0 + 50 * w.DAY)
    repo.tag("v0.0.1", ids[2])
    document = w.collect(repo).document
    assert [(item.tag, item.landing) for item in document.releases] == [
        ("v3.0.0", ids[0]), ("v0.1.0", ids[1]), ("v0.1.1", ids[1]), ("v0.0.9", ids[1]), ("v0.0.1", ids[2]),
    ]
    assert document.releases[3].at == w.utc(w.T0 + 50 * w.DAY)


def test_c8_83_the_pattern_must_match_the_whole_name(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    one = repo.commit("Step 1", {"src/app.py": w.lines("app", 3)})
    for name in ("v1.2.3", "v1.2.3.4", "v2026.12.07", "xv1.2.3", "v1.2.3.4.5", "v1.2.3-final", "V2.0.0", "v1.x", "release/v1.2.3"):
        repo.tag(name, one)
    got = w.collect(repo)
    assert [item.tag for item in got.document.releases] == ["v1.2.3", "v1.2.3.4", "v2026.12.07"]
    assert got.tags_skipped == 0


def test_c8_83_a_pattern_in_the_settings_file_changes_which_tags_match(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    one = repo.commit("Step 1", {"src/app.py": w.lines("app", 3)})
    two = repo.commit("Name the release tags", {".poisson/repairs.toml": '[releases]\ntag = "release-[0-9]+"\n'})
    repo.tag("v0.1.0", one)
    repo.tag("release-7", one)
    repo.tag("release-12", two)
    repo.tag("release-7b", two)
    document = w.collect(repo).document
    assert [(item.tag, item.landing) for item in document.releases] == [("release-7", one), ("release-12", two)]


def test_c8_83_the_engine_takes_the_releases(tagged: dict) -> None:
    document = w.collect(tagged["repo"]).document
    linked = d.link(document.landings, known=dict(document.known), confirmed=(), inferred=True, window_days=30, min_lines=1)
    shipped = d.escapes(linked.links, landings=document.landings, releases=document.releases)
    assert isinstance(shipped, d.Escapes)
