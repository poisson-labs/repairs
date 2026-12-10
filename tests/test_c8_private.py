"""Nothing private is in any message, on a run that succeeds and on every refusal (C8.89).

A marker is planted in every place a repository and GitHub's answers hold private text. None may
appear on standard output, on standard error, in a file written or in an exception's text. The
landings document and the collect line hold the repo's slug, the measured branch, tags, ids and
node names, and nothing else of the repository.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

import repairs_hub as hubs
import repairs_world as w

MARKS = {
    "author name": "Qxauthorname",
    "author address": "qxauthoraddr",
    "committer name": "Qxcommittername",
    "committer address": "qxcommitteraddr",
    "tagger name": "Qxtaggername",
    "commit subject": "Qxsubject",
    "commit body": "Qxbody",
    "added line": "qxaddedline",
    "deleted line": "qxdeletedline",
    "file path": "qxfilepath",
    "side branch": "qxsidebranch",
    "origin user": "qxoriginuser",
    "origin secret": "qxoriginsecret",
    "origin host": "qxoriginhost",
    "checkout folder": "qxcheckoutfolder",
    "user login": "qxuserlogin",
    "merged by": "qxmergedby",
    "reviewer": "qxreviewer",
    "head ref": "qxheadref",
    "base ref": "qxbaseref",
    "response header": "qxresponseheader",
    "title": "qxtitle",
    "pull body": "qxpullbody",
    "error message": "qxerrormessage",
    "git error": "qxgiterror",
    "token": "qxtokenvalue",
    "out folder": "qxoutfolder",
    "settings file": "qxsettings",
    "asked branch": "qxaskedbranch",
    "address": "qxaddress",
}

#: The stand-in git's record of its calls: this suite's own file, not one the collector wrote.
OWN_LOG = "calls.jsonl"

WHO = {
    "GIT_AUTHOR_NAME": MARKS["author name"], "GIT_AUTHOR_EMAIL": MARKS["author address"] + "@example.invalid",
    "GIT_COMMITTER_NAME": MARKS["committer name"], "GIT_COMMITTER_EMAIL": MARKS["committer address"] + "@example.invalid",
}


def clean(*blobs: bytes | str, where: str) -> None:
    for blob in blobs:
        text = blob.decode("utf-8", "replace") if isinstance(blob, bytes) else blob
        low = text.lower()
        found = [what for what, mark in MARKS.items() if mark.lower() in low]
        assert found == [], (where, found)


def build(tmp_path: Path, *, extra: Any = None) -> w.Repo:
    origin = f"https://{MARKS['origin user']}:{MARKS['origin secret']}@{MARKS['origin host']}.example.invalid/acme/shop.git"
    repo = w.Repo(tmp_path / MARKS["checkout folder"] / "shop", origin=origin)
    path = f"src/{MARKS['file path']}/app.py"
    repo.commit(f"Start {MARKS['commit subject']}", {path: w.lines("app", 5) + MARKS["deleted line"] + "\n"}, body=MARKS["commit body"], env=WHO)
    repo.branch(MARKS["side branch"])
    repo.commit(f"Side {MARKS['commit subject']}", {"src/side.py": MARKS["added line"] + "\n"}, body=MARKS["commit body"], env=WHO)
    repo.checkout("main")
    when = repo.tick()
    repo.git("merge", "-q", "--no-ff", "-m", f"Merge branch '{MARKS['side branch']}'", MARKS["side branch"], env={**repo.env(when), **WHO})
    repo.commit(f"Fix {MARKS['commit subject']}", {path: w.lines("app", 5) + MARKS["added line"] + "\n"}, body=MARKS["commit body"], env=WHO)
    repo.git("tag", "-a", "-m", MARKS["commit body"], "v0.1.0", "HEAD", env={**repo.env(repo.clock), **WHO, "GIT_COMMITTER_NAME": MARKS["tagger name"]})
    if extra is not None:
        extra(repo)
    return repo


def serve(hub: hubs.Hub, repo: w.Repo) -> None:
    ids = repo.first_parent()
    private = {
        "user": {"login": MARKS["user login"], "id": 1},
        "merged_by": {"login": MARKS["merged by"], "id": 2},
        "requested_reviewers": [{"login": MARKS["reviewer"], "id": 3}],
        "head": {"label": "acme:x", "ref": MARKS["head ref"], "sha": "1" * 40, "repo": None},
        "base": {"label": "acme:y", "ref": MARKS["base ref"], "sha": "2" * 40},
    }
    hub.pulls = [
        hubs.pull(1, merged=ids[1], title=f"Add {MARKS['title']}", body=f"{MARKS['pull body']}\nRepairs #7\n", extra=private),
        hubs.pull(2, merged=ids[2], title=f"Fix {MARKS['title']}", body=f"{MARKS['pull body']}\nRepairs #1\nrepairs #1\n", extra=private),
        hubs.pull(3, title=MARKS["title"], body=MARKS["pull body"], extra=private),
    ]
    hub.issues = {7: {**hubs.issue(7, title=MARKS["title"], body=MARKS["pull body"]), "user": private["user"]}}
    hub.headers = {"X-Private-Thing": MARKS["response header"], "X-GitHub-Request-Id": MARKS["response header"]}


def run(tmp_path: Path, repo: w.Repo, *args: Any, env: dict[str, str] | None = None, out: Path | None = None) -> w.Done:
    """Run the command from a folder of its own, then read everything it printed and wrote."""
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    target = out if out is not None else work / "landings.json"
    before = w.snapshot(tmp_path)
    done = w.command("collect", "--out", target, "--checkout", repo.root, *args, cwd=work, env=env)
    clean(done.raw_out, done.raw_err, where="output")
    after = w.snapshot(tmp_path)
    assert after == {**after, **{name: entry for name, entry in before.items() if "/.git/" in f"/{name}/"}}, "the repository changed"
    for name, entry in after.items():
        if before.get(name) != entry and entry[0] == "file" and not name.endswith(OWN_LOG):
            clean(entry[2], where=name)
    return done


def call(repo: w.Repo, **given: Any) -> BaseException | None:
    """The call in this process: what it returns is read, and so is what it raises."""
    c = w.pkg()
    try:
        got = w.collect(repo, **{"slug": None, "branch": None, **given})
    except c.CollectError as error:
        clean(w.said(error), where="exception text")
        return error
    clean(c.to_line(got), where="collect line")
    return None


def test_c8_89_a_run_that_succeeds_offline_says_nothing_private(tmp_path: Path) -> None:
    repo = build(tmp_path)
    done = run(tmp_path, repo, "--offline")
    assert done.line()["landings"] == 3 and done.line()["releases"] == 1
    assert done.raw_err == b""
    assert call(repo) is None


def test_c8_89_a_run_that_succeeds_with_github_read_says_nothing_private(tmp_path: Path) -> None:
    repo = build(tmp_path)
    with hubs.Hub() as hub:
        serve(hub, repo)
        done = run(tmp_path, repo, "--token-env", "REPAIRS_TEST_TOKEN", env={"GITHUB_API_URL": hub.url, "REPAIRS_TEST_TOKEN": MARKS["token"]})
        assert call(repo, github=w.access(hub.url, MARKS["token"])) is None
        assert hub.requests[0].headers["authorization"] == "Bearer " + MARKS["token"]
    line = done.line()
    assert (line["github"], line["with_pr"], line["near_misses"]) == ("read", 2, 1)
    assert done.raw_err == b""


def detach(repo: w.Repo) -> None:
    repo.git("checkout", "-q", "--detach", "HEAD")


def step_back(repo: w.Repo) -> None:
    repo.commit(f"Dated long before {MARKS['commit subject']}", {"src/late.py": "x\n"}, at=w.T0 - 30 * w.DAY, env=WHO)


def bad_settings(repo: w.Repo) -> None:
    repo.commit("Add settings", {".poisson/repairs.toml": f'[paths]\n{MARKS["settings file"]} = ["{MARKS["settings file"]}/**"]\n'}, env=WHO)


def odd_origin(repo: w.Repo) -> None:
    repo.config("remote.origin.url", f"https://{MARKS['origin user']}:{MARKS['origin secret']}@{MARKS['origin host']}.example.invalid/only-one-part")


REFUSALS: dict[str, tuple[Any, list[str], str]] = {
    "repo": (odd_origin, ["--offline"], "repo"),
    "branch, detached": (detach, ["--offline"], "branch"),
    "branch, not found": (None, ["--offline", "--branch", MARKS["asked branch"]], "branch"),
    "commit_times": (step_back, ["--offline"], "commit_times"),
    "config": (bad_settings, ["--offline"], "config"),
}


@pytest.mark.parametrize("what", list(REFUSALS))
def test_c8_89_a_refusal_says_nothing_private(tmp_path: Path, what: str) -> None:
    extra, args, expected = REFUSALS[what]
    repo = build(tmp_path, extra=extra)
    done = run(tmp_path, repo, *args)
    w.refused(done, out=tmp_path / "work" / "landings.json")
    branch = args[args.index("--branch") + 1] if "--branch" in args else None
    error = call(repo, branch=branch)
    assert error is not None and error.reason == expected


def test_c8_89_a_shallow_clone_is_refused_with_nothing_private(tmp_path: Path) -> None:
    source = build(tmp_path)
    shallow = tmp_path / MARKS["checkout folder"] / "shallow"
    w.subprocess.run([w.GIT, "clone", "-q", "--depth", "1", source.root.as_uri(), str(shallow)], check=True, capture_output=True, env=source.env())
    repo = w.Repo.__new__(w.Repo)
    repo.root, repo.clock = shallow, source.clock
    done = run(tmp_path, repo, "--offline", "--repo", "acme/shop")
    w.refused(done)
    error = call(repo, slug="acme/shop")
    assert error is not None and error.reason == "shallow"


def test_c8_89_a_repository_with_longer_ids_is_refused_with_nothing_private(tmp_path: Path) -> None:
    if w.git_version() < (2, 29):
        pytest.skip("this git cannot make a repository with 64-character ids")
    repo = w.Repo(tmp_path / MARKS["checkout folder"] / "shop", fmt="sha256")
    repo.commit(f"Start {MARKS['commit subject']}", {f"src/{MARKS['file path']}.py": MARKS["added line"] + "\n"}, env=WHO)
    done = run(tmp_path, repo, "--offline")
    w.refused(done)
    error = call(repo)
    assert error is not None and error.reason == "object_format"


def test_c8_89_a_folder_that_is_no_repository_is_refused_with_nothing_private(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    plain = tmp_path / MARKS["checkout folder"] / "plain"
    plain.mkdir(parents=True)
    repo = w.Repo.__new__(w.Repo)
    repo.root, repo.clock = plain, w.T0
    w.refused(run(tmp_path, repo, "--offline", "--repo", "acme/shop", "--branch", "main"))
    error = call(repo, slug="acme/shop", branch="main")
    assert error is not None and error.reason == "not_a_checkout"


def test_c8_89_a_file_that_cannot_be_written_is_refused_with_nothing_private(tmp_path: Path) -> None:
    repo = build(tmp_path)
    taken = tmp_path / MARKS["out folder"]
    taken.mkdir()
    w.refused(run(tmp_path, repo, "--offline", out=taken))


@pytest.mark.parametrize("sub", ["rev-list", "log", "diff-tree", "blame", "for-each-ref", "cat-file", "symbolic-ref", "diff", "config", "merge-base"])
def test_c8_89_a_git_command_that_fails_says_nothing_of_gits_own_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sub: str) -> None:
    repo = build(tmp_path)
    env, log = w.stand_in_git(tmp_path / "bin")
    env = {**env, "REPAIRS_TEST_GIT_FAIL": sub, "REPAIRS_TEST_GIT_SAY": f"{MARKS['git error']} in {repo.root}"}
    done = run(tmp_path, repo, "--offline", env=env)
    assert done.code in (0, 1), done.err
    assert "fatal:" not in done.err
    if done.code == 1:
        w.refused(done)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    error = call(repo)
    assert (error is None) == (done.code == 0)
    if error is not None and sub not in ("symbolic-ref", "config"):
        assert error.reason == "git"


def test_c8_89_a_failing_history_read_is_refused_as_a_git_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # The history is read with rev-list or with log: with both failing, no collector can go on.
    repo = build(tmp_path)
    refused = 0
    for sub in ("rev-list", "log"):
        env, _ = w.stand_in_git(tmp_path / f"bin-{sub}")
        env = {**env, "REPAIRS_TEST_GIT_FAIL": sub, "REPAIRS_TEST_GIT_SAY": MARKS["git error"]}
        done = run(tmp_path, repo, "--offline", env=env)
        if done.code == 1:
            with monkeypatch.context() as patch:
                for name, value in env.items():
                    patch.setenv(name, value)
                error = call(repo)
            assert error is not None and error.reason == "git"
            refused += 1
    assert refused >= 1


def test_c8_89_a_missing_git_is_refused_with_nothing_private(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = build(tmp_path)
    empty = tmp_path / "no-programs"
    empty.mkdir()
    w.refused(run(tmp_path, repo, "--offline", env={"PATH": str(empty)}))
    monkeypatch.setenv("PATH", str(empty))
    error = call(repo)
    assert error is not None and error.reason == "git"


def test_c8_89_an_old_git_is_refused(tmp_path: Path) -> None:
    repo = build(tmp_path)
    old = tmp_path / "old-git"
    old.mkdir()
    shim = old / "git"
    shim.write_text(
        f"#!{w.sys.executable}\nimport os, sys\n"
        "if sys.argv[1:] and sys.argv[-1] in ('version', '--version'):\n    print('git version 2.23.4'); sys.exit(0)\n"
        f"os.execv({w.GIT!r}, [{w.GIT!r}, *sys.argv[1:]])\n", encoding="utf-8",
    )
    shim.chmod(0o755)
    done = run(tmp_path, repo, "--offline", env={"PATH": str(old) + os.pathsep + os.environ["PATH"]})
    w.refused(done)


GITHUB_REFUSALS: dict[str, tuple[Any, str]] = {
    "github_access": (lambda: hubs.answer(404, {"message": MARKS["error message"], "documentation_url": "https://" + MARKS["address"]}), "github_access"),
    "github_rate_limit": (lambda: hubs.answer(429, {"message": MARKS["error message"]}, headers={"retry-after": "7"}), "github_rate_limit"),
    "github_failed, a status": (lambda: hubs.answer(500, {"message": MARKS["error message"]}), "github_failed"),
    "github_failed, not JSON": (lambda: hubs.answer(200, body=MARKS["error message"].encode()), "github_failed"),
    "github_failed, a closed connection": (lambda: hubs.CLOSE, "github_failed"),
    "github_failed, a redirect": (lambda: hubs.answer(302, {"message": "Moved"}, headers={"Location": f"http://127.0.0.1:9/{MARKS['address']}"}), "github_failed"),
    "github_failed, a wrong shape": (lambda: hubs.answer(200, [{"number": MARKS["error message"], "title": MARKS["title"]}]), "github_failed"),
}


@pytest.mark.parametrize("what", list(GITHUB_REFUSALS))
def test_c8_89_a_refused_read_from_github_says_nothing_private(tmp_path: Path, what: str) -> None:
    make, expected = GITHUB_REFUSALS[what]
    repo = build(tmp_path)
    with hubs.Hub() as hub:
        serve(hub, repo)
        hub.rule = lambda seen: make()
        done = run(tmp_path, repo, env={"GITHUB_API_URL": hub.url, "GITHUB_TOKEN": MARKS["token"]})
        error = call(repo, github=w.access(hub.url, MARKS["token"]))
    w.refused(done, out=tmp_path / "work" / "landings.json")
    assert error is not None and error.reason == expected


def test_c8_89_a_refused_address_says_nothing_of_the_address(tmp_path: Path) -> None:
    c = w.pkg()
    repo = build(tmp_path)
    url = f"http://{MARKS['origin user']}:{MARKS['origin secret']}@{MARKS['address']}.invalid/{MARKS['address']}?{MARKS['address']}=1"
    w.refused(run(tmp_path, repo, env={"GITHUB_API_URL": url, "GITHUB_TOKEN": MARKS["token"]}))
    with pytest.raises(c.CollectError) as caught:
        w.collect(repo, slug="acme/shop", github=w.access(url, MARKS["token"]))
    assert caught.value.reason == "api_url"
    clean(w.said(caught.value), where="exception text")


def test_c8_89_every_reason_but_the_three_no_test_can_reach_is_covered() -> None:
    covered = {
        "not_a_checkout", "git", "object_format", "shallow", "repo", "branch", "commit_times", "config", "api_url",
        "github_access", "github_rate_limit", "github_failed", "out",
    }
    assert covered == set(w.pkg().COLLECT_REASONS)
