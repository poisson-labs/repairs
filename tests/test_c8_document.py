"""One head gives one document: what the command writes and prints (C8.86)."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pytest
from poisson_graph import defects as d

import repairs_fixture as fixture
import repairs_hub as hubs
import repairs_world as w

OFFLINE = fixture.FIXTURES / "c8_landings_offline.json"
GITHUB = fixture.FIXTURES / "c8_landings_github.json"

#: Moves the clock two years on for the interpreter the command runs in.
CLOCK_MOVED = '''
import time, datetime
_shift = 2 * 365 * 86400
_time, _time_ns = time.time, time.time_ns
time.time = lambda: _time() + _shift
time.time_ns = lambda: _time_ns() + _shift * 10**9
class _Moved(datetime.datetime):
    @classmethod
    def now(cls, tz=None):
        return cls.fromtimestamp(time.time(), tz)
    @classmethod
    def utcnow(cls):
        return cls.fromtimestamp(time.time(), datetime.timezone.utc).replace(tzinfo=None)
    @classmethod
    def today(cls):
        return cls.now()
datetime.datetime = _Moved
'''


@pytest.fixture()
def shop(tmp_path: Path) -> w.Repo:
    repo = fixture.build(tmp_path / "shop")
    assert tuple(repo.first_parent()) == fixture.LANDINGS, "git gave this history other ids than the fixture files hold"
    assert tuple(reversed(repo.brought(fixture.LANDINGS[1])[1:])) == fixture.BROUGHT
    return repo


def test_c8_86_the_offline_file_is_the_one_written_by_hand(tmp_path: Path, shop: w.Repo) -> None:
    out = tmp_path / "landings.json"
    done = w.command("collect", "--out", out, "--offline", cwd=shop.root)
    assert done.code == 0, done.err
    assert out.read_bytes() == OFFLINE.read_bytes()


def test_c8_86_the_file_with_github_read_is_the_one_written_by_hand(tmp_path: Path, shop: w.Repo) -> None:
    out = tmp_path / "landings.json"
    with hubs.Hub() as hub:
        fixture.serve(hub)
        done = w.command("collect", "--out", out, cwd=shop.root, env={"GITHUB_API_URL": hub.url})
    assert done.code == 0, done.err
    assert out.read_bytes() == GITHUB.read_bytes()
    assert done.line() == {
        "schema": "poisson-repairs.collect/1", "repo": "acme/shop", "branch": "main", "head": fixture.LANDINGS[4],
        "github": "read", "landings": 5, "with_pr": 3, "releases": 2, "skipped_files": 1, "near_misses": 1, "tags_skipped": 1,
    }


@pytest.mark.parametrize("path", [OFFLINE, GITHUB], ids=["offline", "github"])
def test_c8_86_the_hand_written_files_are_documents_the_engine_reads(path: Path) -> None:
    text = path.read_text(encoding="ascii")
    assert text.endswith("\n") and text.count("\n") == 1
    document = d.from_json(text)
    assert d.to_json(document) + "\n" == text
    assert tuple(landing.id for landing in document.landings) == fixture.LANDINGS
    assert document.landings[1].commits == (fixture.LANDINGS[1], *sorted(fixture.BROUGHT))


def test_c8_86_the_file_is_the_document_and_one_newline(tmp_path: Path, shop: w.Repo) -> None:
    out = tmp_path / "landings.json"
    assert w.command("collect", "--out", out, "--offline", cwd=shop.root).code == 0
    got = w.collect(shop, github=None)
    text = out.read_bytes().decode("ascii")
    assert text == d.to_json(got.document) + "\n"
    assert d.from_json(text) == got.document
    assert d.from_json(text[:-1]) == got.document


def test_c8_86_the_same_holds_with_github_read(tmp_path: Path, shop: w.Repo) -> None:
    out = tmp_path / "landings.json"
    with hubs.Hub() as hub:
        fixture.serve(hub)
        assert w.command("collect", "--out", out, cwd=shop.root, env={"GITHUB_API_URL": hub.url}).code == 0
        got = w.collect(shop, github=w.access(hub.url))
    text = out.read_text(encoding="ascii")
    assert text == d.to_json(got.document) + "\n"
    assert d.from_json(text) == got.document
    assert (got.github, got.near_misses, got.tags_skipped) == ("read", 1, 1)


@pytest.mark.parametrize("path", [OFFLINE, GITHUB], ids=["offline", "github"])
def test_c8_86_the_engine_links_counts_and_finds_escapes_without_complaint(path: Path) -> None:
    document = d.from_json(path.read_text(encoding="ascii"))
    linked = d.link(document.landings, known=dict(document.known), confirmed=(), inferred=True, window_days=30, min_lines=1)
    as_of = dt.datetime(2024, 6, 1, tzinfo=dt.timezone.utc)
    for by in (None, "class", "node"):
        assert d.tally(document.landings, linked=linked, as_of=as_of, window_days=30, by=by)
    shipped = d.escapes(linked.links, landings=document.landings, releases=document.releases)
    pairs = {(link.repairing, link.repaired, link.basis) for link in linked.links}
    assert (fixture.LANDINGS[3], fixture.LANDINGS[2], "revert") in pairs
    assert isinstance(shipped, d.Escapes)


def dirty(repo: w.Repo) -> None:
    """Everything a working tree and an index can hold that a commit does not."""
    repo.branch("elsewhere", fixture.LANDINGS[2])
    repo.write("agent/main.py", "rewritten and not committed\n")
    repo.write("agent/cart.py", "another file, staged\n")
    repo.git("add", "agent/cart.py")
    repo.write("untracked/new.py", "never added\n")
    repo.write(".gitattributes", "* binary\n*.py -diff\n")
    repo.write("poisson.toml", "not a setup file [")
    repo.write(".poisson/repairs.toml", '[paths]\nignore = ["**"]\n[releases]\ntag = "nothing"\n')
    repo.path("README.md").unlink()


def test_c8_86_two_offline_runs_at_one_head_give_the_same_bytes(tmp_path: Path, shop: w.Repo) -> None:
    first = tmp_path / "first.json"
    one = w.command("collect", "--out", first, "--offline", cwd=shop.root)
    assert one.code == 0, one.err

    dirty(shop)
    away = tmp_path / "away"
    away.mkdir()
    second = away / "second.json"
    two, seen = w.fresh_command(
        "collect", "--out", second, "--offline", "--checkout", shop.root, "--branch", "main", cwd=away,
        report=tmp_path / "report.json", preamble=CLOCK_MOVED,
    )
    assert two.code == 0, two.err
    assert second.read_bytes() == first.read_bytes()
    assert second.read_bytes() == OFFLINE.read_bytes()
    assert two.raw_out == one.raw_out


def test_c8_86_the_call_gives_the_same_document_over_a_dirty_tree(shop: w.Repo) -> None:
    before = w.collect(shop)
    dirty(shop)
    assert w.collect(shop) == before
    assert d.to_json(before.document) + "\n" == OFFLINE.read_text(encoding="ascii")


def test_c8_86_two_runs_with_the_same_answers_from_github_give_the_same_bytes(tmp_path: Path, shop: w.Repo) -> None:
    first, second = tmp_path / "first.json", tmp_path / "second.json"
    with hubs.Hub() as hub:
        fixture.serve(hub)
        env = {"GITHUB_API_URL": hub.url}
        one = w.command("collect", "--out", first, cwd=shop.root, env=env)
        dirty(shop)
        two = w.command("collect", "--out", second, "--checkout", shop.root, "--branch", "main", cwd=tmp_path, env=env)
    assert one.code == 0 and two.code == 0, one.err + two.err
    assert first.read_bytes() == second.read_bytes() == GITHUB.read_bytes()
    assert one.raw_out == two.raw_out


def test_c8_86_the_collect_line_is_one_sorted_object_with_exactly_its_keys(tmp_path: Path, shop: w.Repo) -> None:
    done = w.command("collect", "--out", tmp_path / "landings.json", "--offline", cwd=shop.root)
    assert done.code == 0, done.err
    assert done.raw_err == b""
    text = done.raw_out.decode("ascii")
    assert text.endswith("\n") and text.count("\n") == 1
    pairs = json.loads(text, object_pairs_hook=list)
    keys = [key for key, _ in pairs]
    assert keys == sorted(keys)
    assert tuple(keys) == w.LINE_KEYS
    assert dict(pairs) == {
        "schema": "poisson-repairs.collect/1", "repo": "acme/shop", "branch": "main", "head": fixture.LANDINGS[4],
        "github": "not_read", "landings": 5, "with_pr": 0, "releases": 2, "skipped_files": 1, "near_misses": 0, "tags_skipped": 1,
    }
    assert MARKER not in text


#: The document is never printed: its format name is nowhere on standard output.
MARKER = "poisson-graph.landings/1"


def test_c8_86_to_line_is_the_printed_line_without_its_newline(tmp_path: Path, shop: w.Repo) -> None:
    c = w.pkg()
    done = w.command("collect", "--out", tmp_path / "landings.json", "--offline", cwd=shop.root)
    line = c.to_line(w.collect(shop))
    assert isinstance(line, str) and "\n" not in line
    assert done.out == line + "\n"
    assert json.loads(line)["schema"] == c.COLLECT_FORMAT == "poisson-repairs.collect/1"


def test_c8_86_the_file_is_written_whole_over_an_earlier_one(tmp_path: Path, shop: w.Repo) -> None:
    folder = tmp_path / "out"
    folder.mkdir()
    out = folder / "landings.json"
    out.write_text("an earlier file, longer than nothing\n" * 2000, encoding="ascii")
    done = w.command("collect", "--out", out, "--offline", cwd=shop.root)
    assert done.code == 0, done.err
    assert out.read_bytes() == OFFLINE.read_bytes()
    assert w.names(folder) == ["landings.json"]
