"""The parts of the system a landing's paths belong to, read from the setup file at the head
(C8.85)."""

from __future__ import annotations

import datetime as dt
import tomllib
from pathlib import Path

import pytest
from poisson_graph import defects as d
from poisson_graph import map as graph_map

import repairs_world as w

SETUP = """[system]
name = "shop"

[depends.shop]
kind = "agent"
repo = "shop"
paths = ["agent"]
version_from = "git"
deploys = "branch"
tools = ["quote"]
cited = ["shop:agent/main.py:1"]

[depends.pricing]
kind = "service"
repo = "shop"
paths = ["services/pricing"]
tools = ["quote"]
version_from = "git"
deploys = "branch"
cited = ["shop:services/pricing/app.py:1"]

[depends.catalog]
kind = "service"
repo = "shop"
paths = ["services/catalog"]
tools = ["find"]
version_from = "git"
deploys = "branch"
cited = ["shop:services/catalog/app.py:1"]

[[scenarios]]
id = "refund_request"
"""

#: The same file with the agent's table named otherwise than the system, which the reader refuses.
BROKEN = SETUP.replace("[depends.shop]", "[depends.shop-agent]")

SLUG = "Acme/Shop"


def build(root: Path, setup: str | None = SETUP, rules: str | None = None) -> tuple[w.Repo, list[str]]:
    repo = w.Repo(root)
    first = {
        "agent/main.py": w.lines("agent", 5), "services/pricing/app.py": w.lines("pricing", 5),
        "services/catalog/app.py": w.lines("catalog", 5), "README.md": "The shop\n",
    }
    if setup is not None:
        first["poisson.toml"] = setup
    if rules is not None:
        first[".poisson/repairs.toml"] = rules
    ids = [repo.commit("Start the shop", first)]
    ids.append(repo.commit("Change the agent", {"agent/main.py": w.lines("agent", 6)}))
    ids.append(repo.commit("Change the readme", {"README.md": "The shop, again\n"}))
    ids.append(repo.commit("Change two services and the agent", {
        "services/pricing/extra.py": "x\n", "services/pricing/more.py": "y\n", "agent/extra.py": "z\n",
        "services/catalog/app.py": w.lines("catalog", 6),
    }))
    repo.move("services/pricing/app.py", "lib/app.py")
    ids.append(repo.commit("Move a file out of pricing"))
    ids.append(repo.commit("Delete a file of the agent", {"agent/extra.py": None}))
    ids.append(repo.commit("Change a generated file of the agent", {"agent/gen/out.py": "generated\n"}))
    return repo, ids


EXPECTED = [
    ("catalog", "pricing", "shop"),
    ("shop",),
    (),
    ("catalog", "pricing", "shop"),
    ("pricing",),
    ("shop",),
    ("shop",),
]


def nodes_of(repo: w.Repo) -> list[tuple[str, ...]]:
    return [landing.nodes for landing in w.collect(repo, slug=SLUG).document.landings]


def test_c8_85_the_setup_file_is_one_the_reader_loads() -> None:
    assert graph_map.check_setup(SETUP.encode("utf-8")) == ()
    assert graph_map.check_setup(BROKEN.encode("utf-8")) != ()


def test_c8_85_each_landing_has_the_nodes_of_its_paths_sorted_each_once(tmp_path: Path) -> None:
    repo, _ = build(tmp_path / "shop")
    assert nodes_of(repo) == EXPECTED


def test_c8_85_they_are_the_names_the_map_gives_for_the_paths(tmp_path: Path) -> None:
    repo, ids = build(tmp_path / "shop")
    parsed = tomllib.loads(SETUP)
    built = graph_map.from_setup(
        system=parsed["system"]["name"], environment="local", depends=parsed["depends"],
        scenarios=[entry["id"] for entry in parsed["scenarios"]], granted=("shop",),
        as_of=dt.datetime(2000, 1, 1, tzinfo=dt.timezone.utc),
    )
    expected = []
    for ident in ids:
        parent = repo.git("log", "-1", "--format=%P", ident)
        base = parent or "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
        changed = repo.git("diff-tree", "-r", "--name-only", "--no-renames", base, ident).split("\n")
        touch = graph_map.PathTouch(repo="shop", paths=tuple(changed), renamed_from=(), whole=False)
        items, _ = graph_map.changed_from_paths(built, touches=(touch,), services=())
        expected.append(tuple(sorted({item.name for item in items})))
    assert expected == EXPECTED
    assert nodes_of(repo) == expected


def test_c8_85_an_uncommitted_edit_of_the_setup_file_changes_nothing(tmp_path: Path) -> None:
    repo, _ = build(tmp_path / "shop")
    repo.write("poisson.toml", SETUP.replace('paths = ["agent"]', 'paths = ["services"]').replace('paths = ["services/pricing"]', 'paths = ["agent"]'))
    assert nodes_of(repo) == EXPECTED
    repo.write("poisson.toml", "this is not a setup file [")
    assert nodes_of(repo) == EXPECTED


def test_c8_85_deleting_the_setup_file_from_the_working_tree_changes_nothing(tmp_path: Path) -> None:
    repo, _ = build(tmp_path / "shop")
    repo.path("poisson.toml").unlink()
    assert nodes_of(repo) == EXPECTED


def test_c8_85_a_setup_file_only_in_the_working_tree_gives_no_nodes(tmp_path: Path) -> None:
    repo, ids = build(tmp_path / "shop", setup=None)
    repo.write("poisson.toml", SETUP)
    assert nodes_of(repo) == [()] * len(ids)


def test_c8_85_no_setup_file_at_the_head_gives_no_nodes(tmp_path: Path) -> None:
    repo, ids = build(tmp_path / "shop", setup=None)
    assert nodes_of(repo) == [()] * len(ids)


def test_c8_85_a_setup_file_deleted_before_the_head_gives_no_nodes(tmp_path: Path) -> None:
    repo, ids = build(tmp_path / "shop")
    repo.commit("Drop the setup file", {"poisson.toml": None})
    assert nodes_of(repo) == [()] * (len(ids) + 1)


@pytest.mark.parametrize("setup", [BROKEN, "[system]\n", "not toml [", '[system]\nname = "shop"\n\n[depends.shop]\nkind = "nope"\n'],
                         ids=["agent-misnamed", "no-system-name", "not-toml", "unknown-kind"])
def test_c8_85_a_setup_file_with_a_problem_gives_no_nodes(tmp_path: Path, setup: str) -> None:
    assert graph_map.check_setup(setup.encode("utf-8")) != ()
    repo, ids = build(tmp_path / "shop", setup=setup)
    assert nodes_of(repo) == [()] * len(ids)


def test_c8_85_an_ignored_path_maps_to_no_node(tmp_path: Path) -> None:
    repo, _ = build(tmp_path / "shop", rules='[paths]\nignore = ["agent/gen/**"]\n')
    assert nodes_of(repo) == [*EXPECTED[:-1], ()]


def test_c8_85_the_order_is_text_order_whatever_order_the_map_gives(tmp_path: Path) -> None:
    # The map gives its names from a set, whose order moves with the interpreter's hash seed.
    repo, _ = build(tmp_path / "shop")
    seen = set()
    for seed in range(12):
        out = tmp_path / f"landings-{seed}.json"
        done = w.command("collect", "--out", out, "--offline", "--repo", SLUG, cwd=repo.root, env={"PYTHONHASHSEED": str(seed)})
        assert done.code == 0, done.err
        text = out.read_text(encoding="ascii")
        seen.add(text)
        assert [landing.nodes for landing in d.from_json(text).landings] == EXPECTED, seed
    assert len(seen) == 1


def test_c8_85_the_collector_sorts_the_names_itself(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # The map happens to give its names in text order today. Given back to front, they must
    # still be written in text order, each once.
    real = graph_map.changed_from_paths

    def back_to_front(*args: object, **more: object) -> tuple[tuple[object, ...], tuple[str, ...]]:
        items, unmatched = real(*args, **more)
        turned = tuple(sorted(items, key=lambda item: item.name, reverse=True))
        return turned + turned, unmatched

    repo, _ = build(tmp_path / "shop")
    monkeypatch.setattr(graph_map, "changed_from_paths", back_to_front)
    assert nodes_of(repo) == EXPECTED
