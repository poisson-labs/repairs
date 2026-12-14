"""No address comes from an answer, and the configured address is held to its rule (C8.82)."""

from __future__ import annotations

from pathlib import Path

import pytest

import repairs_hub as hubs
import repairs_world as w

TOKEN = "test-token-sentinel-address-never-forwarded"


def shop(root: Path) -> tuple[w.Repo, list[str]]:
    repo = w.Repo(root)
    ids = [repo.commit(f"Step {n}", {"src/app.py": w.lines("app", n + 2)}) for n in range(1, 4)]
    return repo, ids


def test_c8_82_a_redirect_is_not_followed(tmp_path: Path) -> None:
    repo, ids = shop(tmp_path / "shop")
    out = tmp_path / "landings.json"
    with hubs.Hub() as other, hubs.Hub() as hub:
        other.pulls = [hubs.pull(1, merged=ids[1])]
        for status in (301, 302, 303, 307, 308):
            hub.rule = lambda seen, status=status: hubs.answer(status, {"message": "Moved"}, headers={"Location": other.url + seen.target})
            reason, _ = w.reason_of(lambda: w.collect(repo, github=w.access(hub.url, TOKEN)))
            assert reason == "github_failed", status
        done = w.command("collect", "--out", out, cwd=repo.root, env={"GITHUB_API_URL": hub.url, "GITHUB_TOKEN": TOKEN})
        assert len(hub.requests) == 6
        assert other.requests == []
    w.refused(done, out=out)


def test_c8_82_link_headers_and_url_fields_cause_no_request(tmp_path: Path) -> None:
    repo, ids = shop(tmp_path / "shop")
    with hubs.Hub() as other, hubs.Hub() as hub:
        there = other.url
        hub.pulls = [hubs.pull(n, elsewhere=there) for n in range(1, 151)]
        hub.pulls[149] = hubs.pull(150, merged=ids[2], body="Repairs #400\nRepairs #401\n", elsewhere=there)
        hub.issues = {400: hubs.issue(400, is_pull=True, elsewhere=there), 401: hubs.issue(401, elsewhere=there)}
        hub.late_pulls = {400: hubs.pull(400, elsewhere=there)}
        hub.headers = {
            "Link": f'<{there}/repos/acme/shop/pulls?state=all&per_page=100&page=2>; rel="next", <{there}/repos/acme/shop/pulls?page=9>; rel="last"',
            "Location": f"{there}/repos/acme/shop/pulls",
            "Content-Location": f"{there}/repos/acme/shop/pulls",
        }
        got = w.collect(repo, github=w.access(hub.url, TOKEN))
        assert [page.query["page"] for page in hub.pages()] == [["1"], ["2"]]
        assert sorted(target for target in hub.targets() if "?" not in target) == [
            "/repos/acme/shop/issues/400", "/repos/acme/shop/issues/401", "/repos/acme/shop/pulls/400",
        ]
        assert other.requests == []
    assert got.document.landings[2].pr == 150
    assert got.document.known == ((400, "pull_unmerged"), (401, "issue"))


def test_c8_82_a_moved_issue_is_not_followed(tmp_path: Path) -> None:
    repo, ids = shop(tmp_path / "shop")
    with hubs.Hub() as other, hubs.Hub() as hub:
        other.issues = {7: hubs.issue(7)}
        hub.pulls = [hubs.pull(1, merged=ids[1], body="Repairs #7\n")]
        hub.rule = lambda seen: (
            hubs.answer(301, {"message": "Moved Permanently", "url": other.url + seen.target}, headers={"Location": other.url + seen.target})
            if "/issues/" in seen.path else None
        )
        got = w.collect(repo, github=w.access(hub.url, TOKEN))
        assert other.requests == []
    assert got.document.known == ()


def refused_before_any_request(tmp_path: Path, repo: w.Repo, url: str) -> None:
    c = w.pkg()
    with pytest.raises(c.CollectError) as caught:
        w.collect(repo, github=w.access(url, TOKEN))
    assert caught.value.reason == "api_url"
    out = tmp_path / "landings.json"
    done = w.command("collect", "--out", out, cwd=repo.root, env={"GITHUB_API_URL": url, "GITHUB_TOKEN": TOKEN})
    w.refused(done, out=out)


@pytest.mark.parametrize("shape", ["http://someone@{host}", "http://someone:placeholder@{host}", "http://{host}?page=1", "http://{host}/api/v3?x=1", "http://{host}#top", "http://{host}/#"],
                         ids=["a-user", "a-user-and-password", "a-query", "a-query-after-a-prefix", "a-fragment", "an-empty-fragment"])
def test_c8_82_an_address_with_a_user_a_query_or_a_fragment_is_refused_before_any_request(tmp_path: Path, shape: str) -> None:
    repo, ids = shop(tmp_path / "shop")
    with hubs.Hub() as hub:
        hub.pulls = [hubs.pull(1, merged=ids[1])]
        refused_before_any_request(tmp_path, repo, shape.format(host=hub.host))
        assert hub.requests == []


@pytest.mark.parametrize(
    "url",
    [
        "http://repairs-test.invalid", "http://repairs-test.invalid:8080/api/v3", "http://127.0.0.1.repairs-test.invalid",
        "http://localhost.repairs-test.invalid", "http://10.255.255.1", "ftp://repairs-test.invalid",
        "file:///tmp/api", "repairs-test.invalid", "//repairs-test.invalid", "", "https://",
        "https://someone@repairs-test.invalid", "https://someone:placeholder@repairs-test.invalid",
        "https://repairs-test.invalid?x=1", "https://repairs-test.invalid#top",
    ],
)
def test_c8_82_an_address_that_is_not_https_or_loopback_http_is_refused(tmp_path: Path, url: str) -> None:
    repo, _ = shop(tmp_path / "shop")
    refused_before_any_request(tmp_path, repo, url)


def test_c8_82_http_to_a_loopback_name_is_taken(tmp_path: Path) -> None:
    repo, ids = shop(tmp_path / "shop")
    with hubs.Hub() as hub:
        hub.pulls = [hubs.pull(1, merged=ids[1])]
        for host in ("127.0.0.1", "localhost"):
            got = w.collect(repo, github=w.access(f"http://{host}:{hub.port}", TOKEN))
            assert got.document.landings[1].pr == 1


@pytest.mark.parametrize("url", ["https://api.github.com", "https://github.example.com/api/v3", "https://github.example.com:8443/api/v3/", "http://[::1]:8080", "http://localhost"])
def test_c8_82_an_https_address_and_a_loopback_one_make_an_access_record(url: str) -> None:
    held = w.access(url, None)
    assert held.api_url == url
