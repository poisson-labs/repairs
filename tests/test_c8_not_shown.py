"""A repository GitHub does not show: each command names a way out that it takes, and speaks of a
token only when one was given (C8.151)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import repairs_action as a
import repairs_hub as hubs
import repairs_world as w
hub = a.hub  # the stand-in GitHub, as a fixture

GIVE = "set GITHUB_TOKEN, or the variable --token-env names, to a token that can read it"
APPEND = "append writes no line without GitHub; report --offline reads the branch without it."

#: Whether a token is given, and what a command that takes `--offline` says of a 404.
READS = {
    True: "GitHub answered 404: it does not show this repository to this token. The repository may be private or its name wrong; pass a token that can read it, or --offline.",
    False: f"GitHub answered 404: it does not show this repository without a token. The repository may be private or its name wrong; {GIVE}, or pass --offline.",
}
APPENDS = {
    True: f"GitHub answered 404: it does not show this repository to this token. The repository may be private or its name wrong; pass a token that can read it. {APPEND}",
    False: f"GitHub answered 404: it does not show this repository without a token. The repository may be private or its name wrong; {GIVE}. {APPEND}",
}
LIMITS = {
    True: "GitHub answered 429: its rate limit for this token is reached; run again later, or with a token.",
    False: "GitHub answered 429: its rate limit without a token is reached; run again later, or with a token.",
}


def env(hub: Any, token: bool) -> dict[str, str]:
    return a.env_for(hub) if token else {"GITHUB_API_URL": hub.url}


@pytest.mark.parametrize("token", [True, False], ids=["a token", "no token"])
def test_c8_151_a_command_that_takes_offline_names_it(tmp_path: Path, hub: Any, token: bool) -> None:
    repo = a.town(tmp_path / "shop")
    hub.rule = lambda seen: hubs.answer(404, {"message": "Not Found"})
    for args in (("collect", "--out", tmp_path / "landings.json"), ("report",), ("report", "--json"), ("candidates",)):
        assert w.refused(w.command(*args, cwd=repo.root, env=env(hub, token))) == READS[token], args
        assert w.command(*args, "--offline", cwd=repo.root, env=env(hub, token)).code == 0, "the way out is one the command takes"


@pytest.mark.parametrize("token", [True, False], ids=["a token", "no token"])
@pytest.mark.parametrize("to", ["branch", "file"])
def test_c8_151_append_names_the_way_out_it_has(tmp_path: Path, hub: Any, token: bool, to: str) -> None:
    repo, origin = a.world(tmp_path)
    hub.rule = lambda seen: hubs.answer(404, {"message": "Not Found"})
    file = tmp_path / "results.jsonl"
    done = w.command("append", *(["--to", f"file:{file}"] if to == "file" else []), cwd=repo.root, env=env(hub, token))
    assert w.refused(done) == APPENDS[token]
    assert not file.exists() and origin.file() is None
    assert w.command("append", "--offline", cwd=repo.root, env=env(hub, token)).code == 2
    assert w.command("report", "--offline", cwd=repo.root, env=env(hub, token)).code == 0


def test_c8_151_the_call_says_what_the_command_says_and_keeps_its_reason(tmp_path: Path, hub: Any) -> None:
    repo = a.town(tmp_path / "shop")
    for status in (401, 403, 404):
        hub.rule = lambda seen, status=status: hubs.answer(status, {"message": "no"})
        for token in (a.TOKEN, None):
            given = token is not None
            reason, sentence = w.reason_of(lambda token=token: w.collect(repo, github=w.access(hub.url, token)))
            assert (reason, sentence) == ("github_access", READS[given].replace("404", str(status)))
            reason, sentence = w.reason_of(lambda token=token: a.call(repo, hub, to=f"file:{tmp_path / 'results.jsonl'}", token=token))
            assert (reason, sentence) == ("github_access", APPENDS[given].replace("404", str(status)))


@pytest.mark.parametrize("token", [True, False], ids=["a token", "no token"])
def test_c8_151_the_rate_limit_is_a_tokens_only_when_one_was_given(tmp_path: Path, hub: Any, token: bool) -> None:
    repo, _ = a.world(tmp_path)
    hub.rule = lambda seen: hubs.answer(429, {"message": "Too many"})
    for args in (("report",), ("append",)):
        assert w.refused(w.command(*args, cwd=repo.root, env=env(hub, token))) == LIMITS[token], args
