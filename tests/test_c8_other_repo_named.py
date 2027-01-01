"""When `poisson.toml` loads and no part of it is in the repo measured, the report says which name
it looked for and which the file has (C8.168)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import repairs_action as a
import repairs_report as r
import repairs_world as w
from test_c8_nodes import BROKEN, SETUP, build
hub = a.hub  # the stand-in GitHub, as a fixture

HEADING = "By part of the system"
NOT_LOADED = (
    "poisson.toml at the measured commit does not load, so there are no rates by part. To see what is wrong with it, run "
    "poisson-graph downstream --working-tree in its folder."
)
README = Path(__file__).resolve().parent.parent / "README.md"

#: Two parts in other repos and one in none.
OTHERS = SETUP.replace('repo = "shop"\npaths = ["services/pricing"]', 'repo = "prices"\npaths = ["services/pricing"]').replace('repo = "shop"', 'repo = "harbor"').replace("shop:services/pricing", "prices:services/pricing").replace("shop:", "harbor:")


def said(repo: w.Repo, slug: str, *args: str) -> list[str] | None:
    done = r.cli("report", "--offline", "--repo", slug, *args, cwd=repo.root)
    assert done.code == 0 and done.raw_err == b"", done.err
    return r.blocks(done.out).get(HEADING)


def test_c8_168_the_name_looked_for_and_the_names_the_file_has(tmp_path: Path) -> None:
    repo, _ = build(tmp_path / "shop")
    assert said(repo, "acme/box") == ["poisson.toml has no part in a repo named box. The repos its parts name: shop."]
    repo, _ = build(tmp_path / "others", setup=OTHERS)
    # Each name once, in text order.
    assert said(repo, "acme/shop") == ["poisson.toml has no part in a repo named shop. The repos its parts name: harbor, prices."]


def test_c8_168_with_one_part_in_the_repo_nothing_is_said(tmp_path: Path) -> None:
    repo, _ = build(tmp_path / "shop")
    for slug in ("acme/shop", "Acme/Shop", "other/SHOP"):
        lines = said(repo, slug)
        assert lines is not None and any(line.startswith("pricing, reverts") for line in lines)
        assert not any("poisson.toml" in line for line in lines)
    # One part of the three is enough, and so is a part none of whose files was touched.
    repo, _ = build(tmp_path / "others", setup=OTHERS)
    lines = said(repo, "acme/prices")
    assert lines is not None and not any("poisson.toml" in line for line in lines)
    repo, _ = build(tmp_path / "untouched", setup=OTHERS.replace('"services/pricing"', '"nowhere"'))
    assert said(repo, "acme/prices") is None


def test_c8_168_a_file_that_says_nothing_of_a_part_says_nothing_here(tmp_path: Path) -> None:
    empty = '[system]\nname = "shop"\n'
    for number, setup in enumerate((None, BROKEN, empty)):
        repo, _ = build(tmp_path / str(number), setup=setup)
        # A file that does not load has its own line, and nothing about a part.
        assert said(repo, "acme/box") == ([NOT_LOADED] if setup is BROKEN else None), setup


def test_c8_168_parts_that_name_no_repo(tmp_path: Path) -> None:
    bare = '[system]\nname = "shop"\n\n[depends.gpt]\nkind = "model"\nversion_from = "trace"\ncited = ["shop:agent/main.py:1"]\n'
    from poisson_graph import map as graph_map

    assert graph_map.check_setup(bare.encode()) == ()
    repo, _ = build(tmp_path / "shop", setup=bare)
    assert said(repo, "acme/box") == ["poisson.toml has no part in a repo named box. None of its parts names a repo."]


def test_c8_168_the_file_is_the_heads_and_the_document_does_not_change(tmp_path: Path) -> None:
    repo, _ = build(tmp_path / "shop")
    doc = r.json_line(r.cli("report", "--offline", "--json", "--repo", "acme/box", cwd=repo.root))
    assert doc["by_node"] is None and "poisson.toml" not in str(doc) and a.valid(doc) == []
    # An edit of the working tree changes nothing.
    repo.write("poisson.toml", OTHERS)
    assert said(repo, "acme/box") == ["poisson.toml has no part in a repo named box. The repos its parts name: shop."]


def test_c8_168_with_github_read_and_from_append_it_is_said_too(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path, files_at={0: {"poisson.toml": OTHERS}})
    a.serve(hub, repo.ids)
    line = "poisson.toml has no part in a repo named shop. The repos its parts name: harbor, prices."
    assert r.blocks(r.cli("report", cwd=repo.root, env=a.env_for(hub)).out)[HEADING] == [line]
    assert r.blocks(a.appended(a.append(repo, hub)))[HEADING] == [line]
    assert b"harbor" not in (origin.file() or b"")


def test_c8_168_the_record_is_what_it_was(tmp_path: Path) -> None:
    repo, _ = build(tmp_path / "shop")
    got = w.collect(repo, slug="acme/box")
    plain = type(got)(document=got.document, github=got.github, near_misses=got.near_misses, tags_skipped=got.tags_skipped)
    assert got == plain and repr(got) == repr(plain) and hash(got) == hash(plain)


def test_c8_168_the_readme_says_which_name_has_to_match() -> None:
    text = re.sub(r"\s+", " ", README.read_text(encoding="utf-8"))
    assert "A part's `repo` there has to be what follows the slash of `owner/name`, in lower case." in text


def test_c8_168_a_record_built_by_hand_says_nothing_of_the_file() -> None:
    assert HEADING not in r.blocks(r.plain(r.inputs([r.landing(0, r.BASE, pr=1)], repo="acme/box")))
