"""Nothing private is in what `append` and `init` print, on a run that succeeds and on each
refusal a test can reach; and what `report` and `append` contact (C8.115, C8.121).

The repository and GitHub's answers are the ones the collectors' own privacy test builds, with a
marker in every name, address, message, line of code, path, side branch and field of a pull
request. This file adds markers where append or init could leak one: the bare repository `origin` stands
for, the target file's path, the target branch's name, a tag that is no release, and the words a
failing git prints.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

import repairs_action as a
import repairs_hub as hubs
import repairs_report as r
import repairs_world as w
import test_c8_private as private
hub = a.hub  # the stand-in GitHub, as a fixture

MARKS = private.MARKS
MORE = {
    "bare folder": "qxbarefolder",
    "target folder": "qxtargetfolder",
    "target branch": "qxtargetbranch",
    "plain tag": "qxplaintag",
    "git says": MARKS["git error"],
    "hook says": "HOOKSENTINEL",
    "token": a.TOKEN,
    "local name": "Qxlocalname",
    "local address": "qxlocaladdress",
}
ADDRESS = f"https://{MARKS['origin user']}:{MARKS['origin secret']}@{MARKS['origin host']}.example.invalid/acme/shop.git"
TARGET = MORE["target branch"]
HEX7 = re.compile(r"[0-9a-f]{7,}")


def clean(*blobs: Any, where: str) -> None:
    private.clean(*blobs, where=where)
    for blob in blobs:
        text = blob.decode("utf-8", "replace") if isinstance(blob, bytes) else blob
        found = [what for what, mark in MORE.items() if mark.lower() in text.lower()]
        assert found == [], (where, found)


def marked(tmp_path: Path) -> tuple[w.Repo, a.Origin]:
    """The collectors' marked repository with a landing fifty days on, joined to a bare origin
    whose own path is marked, under an address with a user and a secret in it."""

    def more(repo: w.Repo) -> None:
        path = f"src/{MARKS['file path']}/app.py"
        repo.commit(f"Later {MARKS['commit subject']}", {path: w.lines("app", 4) + MARKS["added line"] + "\n"}, body=MARKS["commit body"], env=private.WHO, at=w.T0 + 50 * w.DAY)

    repo = private.build(tmp_path, extra=more)
    origin = a.Origin(tmp_path / MORE["bare folder"] / "origin.git")
    a.join(repo, origin, address=ADDRESS)
    repo.git("push", "-q", "origin", MARKS["side branch"])
    repo.git("tag", MORE["plain tag"], "HEAD~1")
    repo.config("user.name", MORE["local name"])
    repo.config("user.email", MORE["local address"] + "@example.invalid")
    repo.ids = repo.first_parent()  # type: ignore[attr-defined]
    return repo, origin


def run(tmp_path: Path, repo: w.Repo, found: Any, *args: Any, env: dict[str, str] | None = None, command: str = "append") -> w.Done:
    """Run the command from a folder of its own and read everything it printed."""
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    done = w.command(command, *args, "--checkout", repo.root, cwd=work, env={**a.env_for(found), **(env or {})})
    clean(done.raw_out, done.raw_err, where=" ".join(str(one) for one in (command, *args[:2])))
    return done


def refused(done: w.Done, repo: w.Repo) -> str:
    """A refusal: one fixed line, with no commit id in it, whole or cut short."""
    sentence = w.refused(done)
    for one in repo.ids:  # type: ignore[attr-defined]
        assert one[:7] not in sentence
    assert HEX7.search(sentence) is None, sentence
    assert "/" not in sentence.replace(".github/workflows/poisson-repairs.yml", "").replace(".poisson/repairs.toml", "").replace("owner/name", ""), sentence
    return sentence


# --- C8.115: runs that succeed -------------------------------------------------------------------------


def test_c8_115_a_run_that_appends_to_a_branch_says_nothing_private(tmp_path: Path, hub: Any) -> None:
    repo, origin = marked(tmp_path)
    private.serve(hub, repo)
    stand = a.StandIn(tmp_path / "stand-in")
    done = run(tmp_path, repo, hub, "--to", f"branch:{TARGET}", env=stand.env)
    a.appended(done)
    data = origin.file(TARGET)
    assert data is not None and len(a.rows(data)) == 1
    tip = origin.tip(TARGET)
    assert tip is not None
    clean(data, origin.commit_text(tip), where="what was pushed")
    # A second run at the head, and a run at the next head.
    a.already(run(tmp_path, repo, hub, "--to", f"branch:{TARGET}", env=stand.env))
    repo.commit(f"Next {MARKS['commit subject']}", {"src/next.py": MARKS["added line"] + "\n"}, body=MARKS["commit body"], env=private.WHO, at=w.T0 + 51 * w.DAY)
    a.appended(run(tmp_path, repo, hub, "--to", f"branch:{TARGET}", env=stand.env))
    tip = origin.tip(TARGET)
    assert tip is not None
    clean(origin.file(TARGET), origin.commit_text(tip), where="what was pushed")
    # The token is in no git argument and no file.
    assert stand.count("push") == 2
    for call in stand.calls():
        assert a.TOKEN not in json.dumps(call["argv"])
    assert a.holds(repo.root, a.TOKEN.encode()) == [] and a.holds(origin.root, a.TOKEN.encode()) == []
    assert hub.requests and all(request.headers.get("authorization") == f"Bearer {a.TOKEN}" for request in hub.requests)


def test_c8_115_a_run_that_appends_to_a_file_says_nothing_private(tmp_path: Path, hub: Any) -> None:
    repo, origin = marked(tmp_path)
    private.serve(hub, repo)
    folder = tmp_path / MORE["target folder"]
    folder.mkdir()
    target = folder / "results.jsonl"
    a.appended(run(tmp_path, repo, hub, "--to", f"file:{target}"))
    clean(target.read_bytes(), where="the results file")
    a.already(run(tmp_path, repo, hub, "--to", f"file:{target}"))
    assert a.TOKEN.encode() not in target.read_bytes() and a.holds(repo.root, a.TOKEN.encode()) == []
    assert w.names(folder) == ["results.jsonl"]


def test_c8_115_the_line_holds_none_of_it_either(tmp_path: Path, hub: Any) -> None:
    repo, origin = marked(tmp_path)
    private.serve(hub, repo)
    done = a.call(repo, hub, to=f"branch:{TARGET}", slug="acme/shop")
    clean(done.line, repr(done), where="what the call returns")
    assert json.loads(done.line)["labeled"]["repairing"] >= 1


# --- C8.115: refusals -----------------------------------------------------------------------------------


def said_nothing(tmp_path: Path, repo: w.Repo, found: Any, to: str, *, reason: str | None, env: dict[str, str] | None = None, more: tuple[str, ...] = ()) -> str:
    """Refused by the call and by the command, with the same sentence and nothing private in
    either. Returns the sentence."""
    action = a.act()
    with pytest.MonkeyPatch.context() as patch:
        for key, value in (env or {}).items():
            patch.setenv(key, value)
        try:
            a.call(repo, found, to=to, slug="acme/shop" if "--repo" in more else None)
        except (action.AppendError, r.rp().ReportError, w.pkg().CollectError) as error:
            clean(w.said(error), where=f"the exception for {reason}")
            got, sentence = error.reason, str(error)
        else:
            raise AssertionError("the call was not refused")
    if reason is not None:
        assert got == reason
    assert got in action.APPEND_REASONS + r.rp().REPORT_REASONS + w.pkg().COLLECT_REASONS
    done = run(tmp_path, repo, found, "--to", to, *more, env=env)
    assert refused(done, repo) == sentence
    return sentence


def test_c8_115_each_refusal_of_append_says_one_fixed_sentence_and_nothing_private(tmp_path: Path, hub: Any) -> None:
    repo, origin = marked(tmp_path)
    private.serve(hub, repo)
    said: dict[str, str] = {}

    said["to"] = said_nothing(tmp_path, repo, hub, f"branch:{TARGET}..{TARGET}", reason="to")
    assert said_nothing(tmp_path, repo, hub, f"branch:+{TARGET}:{TARGET}", reason="to") == said["to"]

    origin.put({"results.jsonl": b"", f"{MARKS['file path']}.txt": b"kept\n"}, name=TARGET)
    said["target"] = said_nothing(tmp_path, repo, hub, f"branch:{TARGET}", reason="target")
    origin.git("update-ref", "-d", f"refs/heads/{TARGET}")
    assert said_nothing(tmp_path, repo, hub, f"branch:{MARKS['side branch']}", reason="target") == said["target"]

    (tmp_path / MORE["target folder"]).mkdir()
    missing = tmp_path / MORE["target folder"] / "missing" / "results.jsonl"
    said["out"] = said_nothing(tmp_path, repo, hub, f"file:{missing}", reason="out")

    unreadable = tmp_path / MORE["target folder"] / "results.jsonl"
    unreadable.write_bytes(('{"schema": "' + MARKS["settings file"] + '"}\n').encode() + b"{" + MARKS["title"].encode() + b"\n")
    said["results"] = said_nothing(tmp_path, repo, hub, f"file:{unreadable}", reason="results")
    origin.put({"results.jsonl": unreadable.read_bytes()}, name=TARGET)
    assert said_nothing(tmp_path, repo, hub, f"branch:{TARGET}", reason="results") == said["results"]
    newer = json.dumps({"schema": "poisson-repairs.result/2", "note": MARKS["title"]}).encode() + b"\n"
    unreadable.write_bytes(newer)
    said["newer_results"] = said_nothing(tmp_path, repo, hub, f"file:{unreadable}", reason="newer_results")
    origin.git("update-ref", "-d", f"refs/heads/{TARGET}")

    # A push the remote's own hook refuses, with words of its own.
    origin.refuse_pushes()
    said["push"] = said_nothing(tmp_path, repo, hub, f"branch:{TARGET}", reason="push")
    assert origin.tip(TARGET) is None
    assert len({said[key] for key in said}) == len(said)


def test_c8_115_what_a_failing_git_prints_is_never_passed_on(tmp_path: Path, hub: Any) -> None:
    repo, origin = marked(tmp_path)
    private.serve(hub, repo)
    words = f"{MORE['git says']} remote: {ADDRESS} denied to {MARKS['origin user']}"
    # A push that fails with words of its own, the tip unmoved.
    stand = a.StandIn(tmp_path / "push")
    stand.fail("push", 1, words, code=1)
    stand.fail("push", 2, words, code=1)
    sentence = said_nothing(tmp_path, repo, hub, f"branch:{TARGET}", reason="push", env=stand.env)
    assert stand.count("push") == 2  # once by the call, once by the command
    # A fetch and an ls-remote that fail: whatever the reason, one fixed sentence.
    origin.put({"results.jsonl": b""}, name=TARGET)
    for sub in ("fetch", "ls-remote"):
        stand = a.StandIn(tmp_path / sub)
        stand.fail(sub, 1, words)
        stand.fail(sub, 2, words)
        said_nothing(tmp_path, repo, hub, f"branch:{TARGET}", reason=None, env=stand.env)
        assert stand.count(sub) >= 1
    assert origin.file(TARGET) == b""
    assert sentence


def test_c8_115_moved_says_nothing_private(tmp_path: Path, hub: Any) -> None:
    repo, origin = marked(tmp_path)
    private.serve(hub, repo)
    one = a.made_line(head="c0ffee" + "0" * 34, as_of="2023-11-15T00:00:00Z")
    two = one + a.made_line(head="decade" + "0" * 34, as_of="2023-11-15T01:00:00Z")
    stand = a.StandIn(tmp_path / "stand-in")
    stand.before("push", 1, a.put_command(origin, one, tmp_path / "one", name=TARGET), cwd=tmp_path)
    stand.before("push", 2, a.put_command(origin, two, tmp_path / "two", name=TARGET), cwd=tmp_path)
    done = run(tmp_path, repo, hub, "--to", f"branch:{TARGET}", env=stand.env)
    sentence = refused(done, repo)
    assert stand.count("push") == 2 and origin.file(TARGET) == two
    assert sentence != ""


def test_c8_115_no_origin_says_nothing_private(tmp_path: Path, hub: Any) -> None:
    repo = private.build(tmp_path)
    repo.git("config", "--unset", "remote.origin.url")
    repo.ids = repo.first_parent()  # type: ignore[attr-defined]
    private.serve(hub, repo)
    said_nothing(tmp_path, repo, hub, f"branch:{TARGET}", reason="remote", more=("--repo", "acme/shop"))


def test_c8_115_not_read_says_nothing_private(tmp_path: Path) -> None:
    repo, origin = marked(tmp_path)
    action = a.act()
    with pytest.raises(action.AppendError) as caught:
        action.append(repo.root, repo=None, branch=None, github=None, to=f"branch:{TARGET}")
    assert caught.value.reason == "not_read"
    clean(w.said(caught.value), where="not_read")


def test_c8_115_when_github_refuses_the_token_is_in_no_output(tmp_path: Path, hub: Any) -> None:
    repo, origin = marked(tmp_path)
    private.serve(hub, repo)
    hub.rule = lambda seen: hubs.answer(401, {"message": f"Bad credentials {MARKS['error message']}"})
    done = run(tmp_path, repo, hub, "--to", f"branch:{TARGET}")
    refused(done, repo)
    assert origin.tip(TARGET) is None


# --- C8.115: init ---------------------------------------------------------------------------------------


def test_c8_115_init_says_nothing_private_when_it_writes_when_it_leaves_and_when_it_refuses(tmp_path: Path, hub: Any) -> None:
    repo, origin = marked(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    first = run(tmp_path, repo, hub, command="init")
    assert first.code == 0 and first.raw_err == b""
    clean((repo.root / a.WORKFLOW_PATH).read_bytes(), (repo.root / a.CONFIG_PATH).read_bytes(), where="the two files")
    second = run(tmp_path, repo, hub, command="init")
    assert second.code == 0 and second.raw_err == b""
    # exists
    (repo.root / a.WORKFLOW_PATH).write_text(f"name: {MARKS['title']}\n", encoding="utf-8")
    refused(run(tmp_path, repo, hub, command="init"), repo)
    # branch: a name outside the rule, and a detached head
    refused(run(tmp_path, repo, hub, "--branch", f"{MARKS['asked branch']} $x", command="init"), repo)
    repo.git("checkout", "-q", "--detach")
    refused(run(tmp_path, repo, hub, command="init"), repo)
    assert hub.requests == []
    action = a.act()
    for branch in (f"{MARKS['asked branch']}'", None):
        with pytest.raises(action.AppendError) as caught:
            action.init(repo.root, branch=branch)
        assert caught.value.reason == "branch"
        clean(w.said(caught.value), where="init, branch")


def test_c8_115_init_that_cannot_write_says_nothing_private(tmp_path: Path, hub: Any) -> None:
    repo, origin = marked(tmp_path)
    # `.github` is a file, so the workflow's folder cannot be made.
    repo.write(".github", MARKS["added line"] + "\n")
    before = w.snapshot(repo.root)
    action = a.act()
    with pytest.raises(action.AppendError) as caught:
        action.init(repo.root, branch=None)
    assert caught.value.reason == "out"
    clean(w.said(caught.value), where="init, out")
    assert refused(run(tmp_path, repo, hub, command="init"), repo) == str(caught.value)
    assert w.snapshot(repo.root) == before


# --- C8.121 ---------------------------------------------------------------------------------------------

#: Every connection and every name lookup is written down, and any that is not to the one
#: address allowed is refused. The address is given in the environment.
WATCH = '''
import json, os, socket
_allowed = (os.environ["REPAIRS_TEST_ALLOWED_HOST"], int(os.environ["REPAIRS_TEST_ALLOWED_PORT"]))
_seen = os.environ["REPAIRS_TEST_CONNECTIONS"]
def _note(kind, address):
    host, port = (address[0], address[1]) if isinstance(address, tuple) else (str(address), None)
    with open(_seen, "a", encoding="utf-8") as held:
        held.write(json.dumps([kind, str(host), port]) + "\\n")
    if (str(host), port if port is None else int(port)) != _allowed:
        raise ConnectionRefusedError("a connection to another address was tried")
_connect, _connect_ex, _lookup = socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo
def _watched_connect(self, address):
    _note("connect", address)
    return _connect(self, address)
def _watched_connect_ex(self, address):
    _note("connect", address)
    return _connect_ex(self, address)
def _watched_lookup(host, port, *args, **more):
    _note("lookup", (host, port))
    return _lookup(host, port, *args, **more)
socket.socket.connect = _watched_connect
socket.socket.connect_ex = _watched_connect_ex
socket.getaddrinfo = _watched_lookup
'''


def watched(tmp_path: Path, found: Any, repo: w.Repo, *args: Any, env: dict[str, str] | None = None) -> tuple[w.Done, list[list[Any]]]:
    """Run the command whole in a fresh interpreter that may connect to the stand-in alone."""
    seen = tmp_path / f"connections-{len(list(tmp_path.glob('connections-*')))}.jsonl"
    seen.write_text("", encoding="utf-8")
    watch = {"REPAIRS_TEST_ALLOWED_HOST": "127.0.0.1", "REPAIRS_TEST_ALLOWED_PORT": str(found.port), "REPAIRS_TEST_CONNECTIONS": str(seen)}
    done, _ = w.fresh_command(*args, cwd=repo.root, report=tmp_path / "seen.json", preamble=WATCH, env={**a.env_for(found), **watch, **(env or {})})
    return done, [json.loads(row) for row in seen.read_text(encoding="utf-8").splitlines()]


def only_the_stand_in(found: Any, connections: list[list[Any]]) -> None:
    assert connections, "the run opened no connection at all"
    assert {(host, port) for _, host, port in connections} == {("127.0.0.1", found.port)}
    assert found.requests
    for request in found.requests:
        assert request.method == "GET"
        assert request.path.startswith("/repos/acme/shop/"), request.target
        assert request.headers.get("host") == found.host


def test_c8_121_the_watch_does_stop_a_connection_to_another_address(tmp_path: Path, hub: Any) -> None:
    # The control: under the same watch, a program that connects elsewhere fails and is written down.
    seen = tmp_path / "connections.jsonl"
    seen.write_text("", encoding="utf-8")
    env = {**w.os.environ, "REPAIRS_TEST_ALLOWED_HOST": "127.0.0.1", "REPAIRS_TEST_ALLOWED_PORT": str(hub.port), "REPAIRS_TEST_CONNECTIONS": str(seen)}
    code = WATCH + "import urllib.request\nurllib.request.urlopen('http://127.0.0.1:9/')\n"
    done = w.subprocess.run([w.sys.executable, "-I", "-c", code], capture_output=True, text=True, check=False, env=env)
    assert done.returncode != 0 and "another address" in done.stderr
    assert [row[1:] for row in map(json.loads, seen.read_text(encoding="utf-8").splitlines())] == [["127.0.0.1", 9]]


@pytest.mark.parametrize("args", [["report"], ["report", "--json"], ["report", "--inferred"], ["candidates"]])
def test_c8_121_report_and_candidates_make_only_the_get_requests_and_open_no_other_connection(tmp_path: Path, hub: Any, args: list[str]) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    done, connections = watched(tmp_path, hub, repo, *args)
    assert done.code == 0, done.err
    only_the_stand_in(hub, connections)
    # The requests are the ones `collect` makes for the same branch.
    asked = hub.targets()
    hub.requests.clear()
    w.command("collect", "--out", tmp_path / "landings.json", cwd=repo.root, env=a.env_for(hub)).line()
    assert asked == hub.targets()


def test_c8_121_append_to_a_file_makes_only_the_get_requests_and_opens_no_other_connection(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    target = tmp_path / "results.jsonl"
    stand = a.StandIn(tmp_path / "stand-in")
    done, connections = watched(tmp_path, hub, repo, "append", "--to", f"file:{target}", env=stand.env)
    a.appended(done)
    only_the_stand_in(hub, connections)
    assert hub.targets() == ["/repos/acme/shop/pulls?state=all&sort=created&direction=asc&per_page=100&page=1", "/repos/acme/shop/issues/40"]
    # git reached nothing: only read-only subcommands ran.
    assert set(stand.subs()) <= set(w.READ_ONLY)
    # At a head that has a line: no request and no connection at all.
    hub.requests.clear()
    done, connections = watched(tmp_path, hub, repo, "append", "--to", f"file:{target}", env=stand.env)
    a.already(done)
    assert connections == [] and hub.requests == []


REMOTE = ("ls-remote", "fetch", "push")
#: Subcommands that could reach a remote and that `append` never runs.
NEVER = ("clone", "pull", "remote", "submodule", "archive", "send-pack", "fetch-pack", "bundle", "credential", "request-pull", "send-email", "daemon")


def test_c8_121_append_to_a_branch_adds_only_gits_own_three_to_origin(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    stand = a.StandIn(tmp_path / "stand-in")
    for place in (3, 5):
        a.stand_at(repo, place)
        hub.requests.clear()
        done, connections = watched(tmp_path, hub, repo, "append", env=stand.env)
        a.appended(done)
        only_the_stand_in(hub, connections)
    calls = stand.calls()
    subs = [one["sub"] for one in calls]
    assert all(name in subs for name in REMOTE) and [name for name in subs if name in NEVER] == []
    for one in calls:
        words = [word for word in one["rest"] if not word.startswith("-")]
        if one["sub"] in REMOTE:
            # The remote is named `origin`; no address is given.
            assert words and words[0] == "origin", one["argv"]
        for word in one["argv"]:
            assert "://" not in word and str(origin.root) not in word and "github.com" not in word, one["argv"]
    assert len(a.rows(origin.file())) == 2


@pytest.mark.parametrize("command", ["init", "confirm", "report --offline", "candidates --offline"])
def test_c8_121_a_command_that_does_not_read_github_opens_no_connection(tmp_path: Path, hub: Any, command: str) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    args = command.split() + ([repo.ids[4], repo.ids[3]] if command == "confirm" else [])
    done, connections = watched(tmp_path, hub, repo, *args)
    assert done.code == 0, done.err
    assert connections == [] and hub.requests == []
