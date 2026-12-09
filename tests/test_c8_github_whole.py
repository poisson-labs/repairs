"""A read from GitHub is whole or the run is refused (C8.81)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from poisson_graph import defects as d

import repairs_hub as hubs
import repairs_world as w

LIST_QUERY = {"state": ["all"], "sort": ["created"], "direction": ["asc"], "per_page": ["100"]}


@pytest.fixture(scope="module")
def shop(tmp_path_factory: pytest.TempPathFactory) -> tuple[w.Repo, list[str]]:
    repo = w.Repo(tmp_path_factory.mktemp("whole") / "shop")
    ids = [repo.commit(f"Step {n}", {"src/app.py": w.lines("app", n + 2)}) for n in range(1, 5)]
    return repo, ids


def many(count: int, ids: list[str]) -> list[dict[str, Any]]:
    """`count` pull requests, numbered from 1. Number 150 and the last are merged as landings."""
    pulls = [hubs.pull(n, title=f"Change {n}") for n in range(1, count + 1)]
    if count >= 150:
        pulls[149] = hubs.pull(150, merged=ids[1], title="Change 150")
    pulls[-1] = hubs.pull(count, merged=ids[3], title="The last one", body=f"Repairs #{count - 1}\nRepairs #150\n")
    return pulls


def test_c8_81_250_pull_requests_are_read_over_three_pages(shop: tuple) -> None:
    repo, ids = shop
    with hubs.Hub() as hub:
        hub.pulls = many(250, ids)
        got = w.collect(repo, github=w.access(hub.url))
        pages, total = hub.pages(), len(hub.requests)
    assert [page.query for page in pages] == [{**LIST_QUERY, "page": [str(n)]} for n in (1, 2, 3)]
    assert total == 3
    assert [landing.pr for landing in got.document.landings] == [None, 150, None, 250]
    assert got.document.landings[3].repairs == (d.RepairRef(repo=None, number=249), d.RepairRef(repo=None, number=150))
    assert got.document.known == ((249, "pull_unmerged"),)


@pytest.mark.parametrize(("count", "asked"), [(0, [1]), (99, [1]), (100, [1, 2]), (101, [1, 2]), (200, [1, 2, 3])])
def test_c8_81_pages_are_asked_for_until_one_holds_fewer_than_100(shop: tuple, count: int, asked: list[int]) -> None:
    repo, ids = shop
    with hubs.Hub() as hub:
        hub.pulls = many(count, ids) if count else []
        got = w.collect(repo, github=w.access(hub.url))
        pages = hub.pages()
    assert [page.query for page in pages] == [{**LIST_QUERY, "page": [str(n)]} for n in asked]
    assert got.document.landings[3].pr == (count or None)


def test_c8_81_a_number_seen_on_two_pages_is_taken_once(shop: tuple) -> None:
    repo, ids = shop
    with hubs.Hub() as hub:
        pulls = many(150, ids)
        hub.pulls = pulls[:100] + [pulls[99]] + pulls[100:] + [pulls[149]]
        got = w.collect(repo, github=w.access(hub.url))
        assert len(hub.pages()) == 2
    assert [landing.pr for landing in got.document.landings] == [None, None, None, 150]
    assert got.document.known == ((149, "pull_unmerged"),)


RATE = {"x-ratelimit-remaining": "0", "x-ratelimit-limit": "60"}
ITEM = hubs.pull(1)
NO_NUMBER = {key: value for key, value in ITEM.items() if key != "number"}

#: What goes wrong, and the reason when it happens on the first request and on a later one.
FAILURES: dict[str, tuple[Any, str, str]] = {
    "401": (hubs.answer(401, {"message": "Bad credentials"}), "github_access", "github_failed"),
    "403": (hubs.answer(403, {"message": "Forbidden"}), "github_access", "github_failed"),
    "404": (hubs.answer(404, {"message": "Not Found"}), "github_access", "github_failed"),
    "429": (hubs.answer(429, {"message": "Too many"}), "github_rate_limit", "github_rate_limit"),
    "403 with no requests remaining": (hubs.answer(403, {"message": "rate limit"}, headers=RATE), "github_rate_limit", "github_rate_limit"),
    "403 with retry-after": (hubs.answer(403, {"message": "slow down"}, headers={"retry-after": "60"}), "github_rate_limit", "github_rate_limit"),
    "500": (hubs.answer(500, {"message": "Server Error"}), "github_failed", "github_failed"),
    "503": (hubs.answer(503, {"message": "Unavailable"}), "github_failed", "github_failed"),
    "302": (hubs.answer(302, {"message": "Moved"}, headers={"Location": "http://127.0.0.1:9/elsewhere"}), "github_failed", "github_failed"),
    "204": (hubs.answer(204, body=b""), "github_failed", "github_failed"),
    "a closed connection": (hubs.CLOSE, "github_failed", "github_failed"),
    "not JSON": (hubs.answer(200, body=b"<html>busy</html>"), "github_failed", "github_failed"),
    "an object, not a list": (hubs.answer(200, {"message": "ok", "items": []}), "github_failed", "github_failed"),
    "an item that is not an object": (hubs.answer(200, [7]), "github_failed", "github_failed"),
    "an item with no number": (hubs.answer(200, [NO_NUMBER]), "github_failed", "github_failed"),
    "a number that is a text": (hubs.answer(200, [{**ITEM, "number": "1"}]), "github_failed", "github_failed"),
    "a number that is zero": (hubs.answer(200, [{**ITEM, "number": 0}]), "github_failed", "github_failed"),
    "a merge commit that is no id": (hubs.answer(200, [{**ITEM, "merge_commit_sha": "abc123"}]), "github_failed", "github_failed"),
    "a title that is a number": (hubs.answer(200, [{**ITEM, "title": 5}]), "github_failed", "github_failed"),
    "a body that is a list": (hubs.answer(200, [{**ITEM, "body": ["x"]}]), "github_failed", "github_failed"),
    "a merge time that is a number": (hubs.answer(200, [{**ITEM, "merged_at": 1700000000}]), "github_failed", "github_failed"),
}


@pytest.mark.parametrize("page", [1, 2])
@pytest.mark.parametrize("what", list(FAILURES))
def test_c8_81_a_failed_page_refuses_the_run(tmp_path: Path, shop: tuple, what: str, page: int) -> None:
    repo, ids = shop
    reply, first, later = FAILURES[what]
    folder = tmp_path / "out"
    folder.mkdir()
    out = folder / "landings.json"
    with hubs.Hub() as hub:
        hub.pulls = many(150, ids)
        hub.rule = hubs.on_page(page, reply)
        reason, _ = w.reason_of(lambda: w.collect(repo, github=w.access(hub.url, "a-token")))
        done = w.command("collect", "--out", out, cwd=repo.root, env={"GITHUB_API_URL": hub.url, "GITHUB_TOKEN": "a-token"})
        asked = [seen.query["page"] for seen in hub.pages()]
    assert reason == (first if page == 1 else later)
    w.refused(done, out=out)
    assert w.names(folder) == []
    assert asked == [[str(n)] for n in range(1, page + 1)] * 2, "a failed request was asked again, or the read went on"


def test_c8_81_the_sentence_for_a_repo_github_does_not_show_names_the_two_ways_out(tmp_path: Path, shop: tuple) -> None:
    repo, _ = shop
    with hubs.Hub() as hub:
        hub.rule = lambda seen: hubs.answer(404, {"message": "Not Found"})
        reason, sentence = w.reason_of(lambda: w.collect(repo, github=w.access(hub.url)))
    assert reason == "github_access"
    assert "--offline" in sentence
    assert "token" in sentence.lower()
    assert "private" in sentence.lower()


LOOKUPS: dict[str, tuple[Any, str]] = {
    "500": (hubs.answer(500, {"message": "Server Error"}), "github_failed"),
    "401": (hubs.answer(401, {"message": "Bad credentials"}), "github_failed"),
    "429": (hubs.answer(429, {"message": "Too many"}), "github_rate_limit"),
    "403 with no requests remaining": (hubs.answer(403, {"message": "rate limit"}, headers=RATE), "github_rate_limit"),
    "a closed connection": (hubs.CLOSE, "github_failed"),
    "not JSON": (hubs.answer(200, body=b"{"), "github_failed"),
    "a list, not an object": (hubs.answer(200, [1]), "github_failed"),
}


@pytest.mark.parametrize("what", list(LOOKUPS))
def test_c8_81_a_failed_lookup_refuses_the_run(tmp_path: Path, shop: tuple, what: str) -> None:
    repo, ids = shop
    reply, expected = LOOKUPS[what]
    out = tmp_path / "landings.json"
    with hubs.Hub() as hub:
        hub.pulls = [hubs.pull(1, merged=ids[1], body="Repairs #7\n")]
        hub.issues = {7: hubs.issue(7)}
        hub.rule = lambda seen: reply if "/issues/" in seen.path else None
        reason, _ = w.reason_of(lambda: w.collect(repo, github=w.access(hub.url)))
        done = w.command("collect", "--out", out, cwd=repo.root, env={"GITHUB_API_URL": hub.url})
    assert reason == expected
    w.refused(done, out=out)


def test_c8_81_a_refused_read_leaves_an_earlier_file_as_it_was(tmp_path: Path, shop: tuple) -> None:
    repo, ids = shop
    folder = tmp_path / "out"
    folder.mkdir()
    out = folder / "landings.json"
    assert w.command("collect", "--out", out, "--offline", cwd=repo.root).code == 0
    earlier = out.read_bytes()
    with hubs.Hub() as hub:
        hub.pulls = many(150, ids)
        hub.rule = hubs.on_page(2, hubs.answer(500, {"message": "Server Error"}))
        done = w.command("collect", "--out", out, cwd=repo.root, env={"GITHUB_API_URL": hub.url})
    w.refused(done)
    assert out.read_bytes() == earlier
    assert w.names(folder) == ["landings.json"]


def test_c8_81_an_answer_over_64_mib_refuses_the_run_and_one_of_64_mib_is_read(shop: tuple) -> None:
    repo, _ = shop
    bound = 64 * 1024 * 1024
    with hubs.Hub() as hub:
        hub.rule = lambda seen: hubs.answer(200, body=b"[" + b" " * (bound - 2) + b"]")
        assert w.collect(repo, github=w.access(hub.url)).github == "read"
        hub.rule = lambda seen: hubs.answer(200, body=b"[" + b" " * (bound - 1) + b"]")
        reason, _ = w.reason_of(lambda: w.collect(repo, github=w.access(hub.url)))
    assert reason == "github_failed"
