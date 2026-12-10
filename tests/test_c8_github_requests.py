"""What is asked of GitHub and where the token goes (C8.32)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import repairs_hub as hubs
import repairs_world as w

TOKEN = "ghs_Zq7TokenValueNeverShown0123456789abcd"


def shop(root: Path) -> tuple[w.Repo, list[str]]:
    repo = w.Repo(root)
    ids = [repo.commit(f"Step {n}", {"src/app.py": w.lines("app", n + 2)}) for n in range(1, 4)]
    return repo, ids


def serve(hub: hubs.Hub, ids: list[str]) -> None:
    """One merged pull request whose body names an issue here and two numbers in other repos."""
    hub.pulls = [
        hubs.pull(1, merged=ids[1], title="Fix the total", body="Repairs #7\nRepairs other/thing#44\nRepairs acme/other#45\n"),
        hubs.pull(2, title="Still open"),
    ]
    hub.issues = {7: hubs.issue(7), 44: hubs.issue(44), 45: hubs.issue(45)}


def test_c8_32_every_request_is_a_get_to_the_configured_host_under_the_repo(tmp_path: Path) -> None:
    repo, ids = shop(tmp_path / "shop")
    with hubs.Hub() as hub:
        serve(hub, ids)
        got = w.collect(repo, github=w.access(hub.url, TOKEN))
        seen = list(hub.requests)
    assert got.document.landings[1].pr == 1
    assert len(seen) >= 2
    assert {request.method for request in seen} == {"GET"}
    assert {request.headers["host"] for request in seen} == {hub.host}
    assert [request.path for request in seen if not request.path.startswith("/repos/acme/shop/")] == []
    assert "/repos/acme/shop/issues/7" in [request.path for request in seen]


def test_c8_32_a_line_naming_another_repo_causes_no_request(tmp_path: Path) -> None:
    repo, ids = shop(tmp_path / "shop")
    with hubs.Hub() as hub:
        serve(hub, ids)
        got = w.collect(repo, github=w.access(hub.url, TOKEN))
        targets = hub.targets()
    assert [target for target in targets if "44" in target or "45" in target or "other" in target] == []
    assert got.document.known == ((7, "issue"),)


def test_c8_32_the_token_goes_in_the_authorization_header_and_nowhere_else(tmp_path: Path) -> None:
    repo, ids = shop(tmp_path / "shop")
    with hubs.Hub() as hub:
        serve(hub, ids)
        w.collect(repo, github=w.access(hub.url, TOKEN))
        seen = list(hub.requests)
    assert seen
    for request in seen:
        assert request.headers.get("authorization") == f"Bearer {TOKEN}"
        assert TOKEN not in request.target
        assert [key for key, value in request.headers.items() if TOKEN in value and key != "authorization"] == []


def test_c8_32_with_no_token_no_authorization_header_is_sent(tmp_path: Path) -> None:
    repo, ids = shop(tmp_path / "shop")
    with hubs.Hub() as hub:
        serve(hub, ids)
        got = w.collect(repo, github=w.access(hub.url, None))
        seen = list(hub.requests)
    assert got.github == "read"
    assert len(seen) >= 2
    assert [request.target for request in seen if "authorization" in request.headers] == []


def test_c8_32_the_command_sends_the_token_from_the_named_variable(tmp_path: Path) -> None:
    repo, ids = shop(tmp_path / "shop")
    with hubs.Hub() as hub:
        serve(hub, ids)
        env = {"GITHUB_API_URL": hub.url, "REPAIRS_TEST_TOKEN": TOKEN, "GITHUB_TOKEN": "the-default-variable-is-not-read"}
        done = w.command("collect", "--out", tmp_path / "landings.json", "--token-env", "REPAIRS_TEST_TOKEN", cwd=repo.root, env=env)
        seen = list(hub.requests)
    assert done.line()["github"] == "read"
    assert {request.headers.get("authorization") for request in seen} == {f"Bearer {TOKEN}"}
    assert {request.method for request in seen} == {"GET"}


def test_c8_32_the_command_reads_github_token_by_default(tmp_path: Path) -> None:
    repo, ids = shop(tmp_path / "shop")
    with hubs.Hub() as hub:
        serve(hub, ids)
        done = w.command("collect", "--out", tmp_path / "landings.json", cwd=repo.root, env={"GITHUB_API_URL": hub.url, "GITHUB_TOKEN": TOKEN})
        seen = list(hub.requests)
    assert done.code == 0, done.err
    assert {request.headers.get("authorization") for request in seen} == {f"Bearer {TOKEN}"}


def test_c8_32_a_path_prefix_of_the_address_is_kept(tmp_path: Path) -> None:
    repo, ids = shop(tmp_path / "shop")
    with hubs.Hub(prefix="/api/v3") as hub:
        serve(hub, ids)
        for url in (hub.url, hub.url + "/"):
            hub.requests.clear()
            got = w.collect(repo, github=w.access(url, TOKEN))
            seen = list(hub.requests)
            assert got.document.landings[1].pr == 1 and got.document.known == ((7, "issue"),)
            assert [request.path for request in seen if not request.path.startswith("/api/v3/repos/acme/shop/")] == []


def test_c8_32_the_measured_repo_is_the_one_asked_for(tmp_path: Path) -> None:
    repo, ids = shop(tmp_path / "shop")
    with hubs.Hub(slug="Other-Org/the.repo_x") as hub:
        hub.pulls = [hubs.pull(1, merged=ids[2], body="Repairs #7\n")]
        hub.issues = {7: hubs.issue(7)}
        got = w.collect(repo, slug="Other-Org/the.repo_x", github=w.access(hub.url, TOKEN))
        seen = list(hub.requests)
    assert got.document.landings[2].pr == 1 and got.document.known == ((7, "issue"),)
    assert [request.path for request in seen if not request.path.startswith("/repos/Other-Org/the.repo_x/")] == []


# --- the token's value is nowhere -------------------------------------------------------------------

FAILURES: dict[str, Any] = {
    "success": None,
    "401": hubs.answer(401, {"message": "Bad credentials"}),
    "500": hubs.answer(500, {"message": "Server Error"}),
    "closed": hubs.CLOSE,
    "not-json": hubs.answer(200, body=b"<html>not json</html>"),
}


@pytest.mark.parametrize("how", list(FAILURES))
def test_c8_32_the_token_is_in_no_output_and_no_file(tmp_path: Path, how: str) -> None:
    repo, ids = shop(tmp_path / "shop")
    work = tmp_path / "work"
    work.mkdir()
    with hubs.Hub() as hub:
        serve(hub, ids)
        if FAILURES[how] is not None:
            hub.rule = lambda seen: FAILURES[how]
        env = {"GITHUB_API_URL": hub.url, "REPAIRS_TEST_TOKEN": TOKEN}
        done = w.command("collect", "--out", work / "landings.json", "--checkout", repo.root, "--token-env", "REPAIRS_TEST_TOKEN", cwd=work, env=env)
        assert hub.requests and hub.requests[0].headers.get("authorization") == f"Bearer {TOKEN}"
    assert done.code == (0 if how == "success" else 1), done.err
    secret = TOKEN.encode("ascii")
    assert secret not in done.raw_out
    assert secret not in done.raw_err
    for name, entry in w.snapshot(tmp_path).items():
        if entry[0] == "file":
            assert secret not in entry[2], name
        assert TOKEN not in name


@pytest.mark.parametrize("how", [name for name in FAILURES if name != "success"])
def test_c8_32_the_token_is_in_no_exception_text(tmp_path: Path, how: str) -> None:
    c = w.pkg()
    repo, ids = shop(tmp_path / "shop")
    with hubs.Hub() as hub:
        serve(hub, ids)
        hub.rule = lambda seen: FAILURES[how]
        with pytest.raises(c.CollectError) as caught:
            w.collect(repo, github=w.access(hub.url, TOKEN))
    assert TOKEN not in w.said(caught.value)
    assert "Bearer" not in w.said(caught.value)


def test_c8_32_the_access_record_does_not_show_the_token() -> None:
    held = w.access("https://api.github.com", TOKEN)
    assert held.token == TOKEN
    assert TOKEN not in repr(held)
    assert TOKEN not in str(held)
