"""The call's public names and arguments, the command's options, and how each refusal behaves
(C8.88)."""

from __future__ import annotations

import dataclasses
import inspect
import os
from pathlib import Path
from typing import Any

import pytest
from poisson_graph import defects as d

import repairs_world as w

NAMES = [
    "COLLECT_FORMAT", "COLLECT_REASONS", "DEFAULT_RULES", "CollectError", "Collected", "GitHubAccess", "PathRules",
    "collect", "load_rules", "path_class", "to_line",
]
REASONS = (
    "not_a_checkout", "git", "object_format", "shallow", "repo", "branch", "commit_times", "config", "api_url",
    "github_access", "github_rate_limit", "github_failed", "out",
)


def shop(root: Path, *, origin: str | None = "https://github.com/acme/shop.git", branch: str = "main") -> w.Repo:
    repo = w.Repo(root, origin=origin, branch=branch)
    for n in range(1, 4):
        repo.commit(f"Step {n}", {"src/app.py": w.lines("app", n + 2)})
    return repo


def sealed(tmp_path: Path) -> dict[str, str]:
    """Stops git looking for a repository above the test's own folder."""
    return {"GIT_CEILING_DIRECTORIES": str(tmp_path)}


# --- the call --------------------------------------------------------------------------------------


def test_c8_88_the_public_names_are_exactly_the_eleven() -> None:
    c = w.pkg()
    assert sorted(c.__all__) == sorted(NAMES)
    assert len(c.__all__) == 11
    assert [name for name in NAMES if not hasattr(c, name)] == []


def test_c8_88_the_constants_are_as_stated() -> None:
    c = w.pkg()
    assert c.COLLECT_FORMAT == "poisson-repairs.collect/1"
    assert c.COLLECT_REASONS == REASONS
    assert issubclass(c.CollectError, Exception)


def test_c8_88_every_argument_of_collect_after_the_first_is_keyword_only_with_no_default() -> None:
    c = w.pkg()
    params = list(inspect.signature(c.collect).parameters.values())
    assert [p.name for p in params] == ["checkout", "repo", "branch", "github"]
    assert params[0].kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    assert [p.kind for p in params[1:]] == [inspect.Parameter.KEYWORD_ONLY] * 3
    assert [p.default for p in params] == [inspect.Parameter.empty] * 4


def test_c8_88_the_other_functions_hold_to_the_same_rule() -> None:
    c = w.pkg()
    rules = list(inspect.signature(c.path_class).parameters.values())
    assert [(p.name, p.default) for p in rules] == [("path", inspect.Parameter.empty), ("rules", inspect.Parameter.empty)]
    assert rules[1].kind == inspect.Parameter.KEYWORD_ONLY
    for function, name in ((c.load_rules, "text"), (c.to_line, "collected")):
        only = list(inspect.signature(function).parameters.values())
        assert [(p.name, p.default) for p in only] == [(name, inspect.Parameter.empty)]


@pytest.mark.parametrize(("name", "fields"), [
    ("GitHubAccess", ["api_url", "token"]),
    ("Collected", ["document", "github", "near_misses", "tags_skipped"]),
    ("PathRules", ["ignore", "tests_ci", "docs"]),
])
def test_c8_88_the_records_are_frozen_and_built_with_keywords_only(name: str, fields: list[str]) -> None:
    c = w.pkg()
    record = getattr(c, name)
    assert dataclasses.is_dataclass(record)
    assert [field.name for field in dataclasses.fields(record)] == fields
    assert all(field.kw_only for field in dataclasses.fields(record))
    assert all(field.default is dataclasses.MISSING and field.default_factory is dataclasses.MISSING for field in dataclasses.fields(record))
    values: dict[str, Any] = {
        "GitHubAccess": {"api_url": "https://api.github.com", "token": None},
        "Collected": {"document": d.Document(repo="a/b", branch="main", head=None, known=(), skipped_files=0, releases=(), landings=()),
                      "github": "not_read", "near_misses": 0, "tags_skipped": 0},
        "PathRules": {"ignore": (), "tests_ci": (), "docs": ()},
    }[name]
    built = record(**values)
    assert built == record(**values)
    with pytest.raises(TypeError):
        record(*values.values())
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(built, fields[0], values[fields[0]])


def test_c8_88_the_call_returns_a_collected_record_and_writes_and_prints_nothing(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    c = w.pkg()
    repo = shop(tmp_path / "shop")
    before = w.snapshot(tmp_path)
    got = c.collect(repo.root, repo="acme/shop", branch="main", github=None)
    assert isinstance(got, c.Collected)
    assert isinstance(got.document, d.Document)
    assert (got.github, got.near_misses, got.tags_skipped) == ("not_read", 0, 0)
    assert c.collect(str(repo.root), repo=None, branch=None, github=None) == got
    assert c.collect(repo.root / "src", repo=None, branch=None, github=None) == got
    assert w.snapshot(tmp_path) == before
    assert capfd.readouterr() == ("", "")


@pytest.mark.parametrize("bad", [
    {"checkout": 7}, {"checkout": None}, {"repo": 7}, {"repo": b"acme/shop"}, {"branch": 7}, {"branch": b"main"},
    {"github": "https://api.github.com"}, {"github": True},
], ids=lambda bad: f"{next(iter(bad))}={next(iter(bad.values()))!r}")
def test_c8_88_a_wrong_type_is_a_type_error(tmp_path: Path, bad: dict[str, Any]) -> None:
    c = w.pkg()
    repo = shop(tmp_path / "shop")
    given: dict[str, Any] = {"checkout": repo.root, "repo": "acme/shop", "branch": "main", "github": None, **bad}
    with pytest.raises(TypeError):
        c.collect(given.pop("checkout"), **given)


@pytest.mark.parametrize("slug", ["acme", "acme/shop/extra", "acme/sh op", "/shop", "acme/", "acme/sh*p", "ac me/shop", ""])
def test_c8_88_a_repo_that_is_not_a_slug_is_refused(tmp_path: Path, slug: str) -> None:
    repo = shop(tmp_path / "shop")
    reason, _ = w.reason_of(lambda: w.collect(repo, slug=slug))
    assert reason == "repo"
    out = tmp_path / "landings.json"
    w.refused(w.command("collect", "--out", out, "--offline", "--repo", slug, cwd=repo.root), out=out)


@pytest.mark.parametrize("branch", ["", "has space", "x" * 256, "tab\there", "line\nbreak"])
def test_c8_88_a_branch_that_is_not_a_name_is_refused(tmp_path: Path, branch: str) -> None:
    repo = shop(tmp_path / "shop")
    reason, _ = w.reason_of(lambda: w.collect(repo, branch=branch))
    assert reason == "branch"
    out = tmp_path / "landings.json"
    w.refused(w.command("collect", "--out", out, "--offline", "--branch", branch, cwd=repo.root), out=out)


# --- the repo's slug ----------------------------------------------------------------------------------

ORIGINS = [
    "https://github.com/acme/shop",
    "https://github.com/acme/shop.git",
    "https://someone:placeholder@github.example.com/acme/shop.git",
    "https://token-only@github.example.com/acme/shop",
    "ssh://git@github.com/acme/shop",
    "ssh://git@github.com/acme/shop.git",
    "git@github.com:acme/shop",
    "git@github.com:acme/shop.git",
]


@pytest.mark.parametrize("origin", ORIGINS)
def test_c8_88_the_slug_is_taken_from_origin(tmp_path: Path, origin: str) -> None:
    repo = shop(tmp_path / "shop", origin=origin)
    out = tmp_path / "landings.json"
    done = w.command("collect", "--out", out, "--offline", cwd=repo.root)
    assert done.line()["repo"] == "acme/shop"
    assert d.from_json(out.read_text(encoding="ascii")).repo == "acme/shop"
    assert "s3cr3t-part" not in done.out + done.err + out.read_text(encoding="ascii")
    assert w.collect(repo, slug=None).document.repo == "acme/shop"


def test_c8_88_the_slug_keeps_its_case_and_its_dots(tmp_path: Path) -> None:
    repo = shop(tmp_path / "shop", origin="git@github.com:Acme-Org/the.shop_2.git")
    assert w.collect(repo, slug=None).document.repo == "Acme-Org/the.shop_2"


def test_c8_88_repo_given_wins_over_origin(tmp_path: Path) -> None:
    repo = shop(tmp_path / "shop")
    done = w.command("collect", "--out", tmp_path / "landings.json", "--offline", "--repo", "other/name", cwd=repo.root)
    assert done.line()["repo"] == "other/name"


@pytest.mark.parametrize("origin", [None, "/srv/git/shop.git", "file:///srv/git/acme/shop.git", "https://github.com/acme", "https://github.com/acme/shop/extra", "git://github.com/acme/shop.git", "../shop"],
                         ids=["no-origin", "a-path", "a-file-address", "one-part", "three-parts", "the-git-protocol", "a-relative-path"])
def test_c8_88_no_origin_or_another_form_is_refused_and_says_to_pass_repo(tmp_path: Path, origin: str | None) -> None:
    repo = shop(tmp_path / "shop", origin=origin)
    out = tmp_path / "landings.json"
    sentence = w.refused(w.command("collect", "--out", out, "--offline", cwd=repo.root), out=out)
    assert "--repo" in sentence
    reason, _ = w.reason_of(lambda: w.collect(repo, slug=None))
    assert reason == "repo"
    assert w.command("collect", "--out", out, "--offline", "--repo", "acme/shop", cwd=repo.root).code == 0


# --- the branch ---------------------------------------------------------------------------------------


def test_c8_88_with_no_branch_the_current_branch_is_measured(tmp_path: Path) -> None:
    repo = shop(tmp_path / "shop", branch="trunk")
    repo.branch("topic")
    extra = repo.commit("On the topic branch", {"src/topic.py": "x\n"})
    out = tmp_path / "landings.json"
    line = w.command("collect", "--out", out, "--offline", cwd=repo.root).line()
    assert (line["branch"], line["head"], line["landings"]) == ("topic", extra, 4)
    line = w.command("collect", "--out", out, "--offline", "--branch", "trunk", cwd=repo.root).line()
    assert (line["branch"], line["landings"]) == ("trunk", 3)
    assert d.from_json(out.read_text(encoding="ascii")).branch == "trunk"


def test_c8_88_a_detached_head_is_refused_and_says_to_pass_branch(tmp_path: Path) -> None:
    repo = shop(tmp_path / "shop")
    repo.git("checkout", "-q", "--detach", "HEAD")
    out = tmp_path / "landings.json"
    sentence = w.refused(w.command("collect", "--out", out, "--offline", cwd=repo.root), out=out)
    assert "--branch" in sentence
    reason, _ = w.reason_of(lambda: w.collect(repo, branch=None))
    assert reason == "branch"
    assert w.command("collect", "--out", out, "--offline", "--branch", "main", cwd=repo.root).line()["branch"] == "main"


def test_c8_88_a_branch_that_exists_only_under_origin_is_read(tmp_path: Path) -> None:
    repo = shop(tmp_path / "shop")
    ids = repo.first_parent()
    repo.git("update-ref", "refs/remotes/origin/ci-only", ids[1])
    repo.git("checkout", "-q", "--detach", ids[2])
    out = tmp_path / "landings.json"
    line = w.command("collect", "--out", out, "--offline", "--branch", "ci-only", cwd=repo.root).line()
    assert (line["branch"], line["head"], line["landings"]) == ("ci-only", ids[1], 2)
    assert d.from_json(out.read_text(encoding="ascii")).branch == "ci-only"


def test_c8_88_the_local_branch_is_read_before_the_one_under_origin(tmp_path: Path) -> None:
    repo = shop(tmp_path / "shop")
    ids = repo.first_parent()
    repo.git("update-ref", "refs/remotes/origin/main", ids[0])
    assert w.collect(repo, branch="main").document.head == ids[2]


def test_c8_88_a_branch_that_is_not_found_is_refused(tmp_path: Path) -> None:
    repo = shop(tmp_path / "shop")
    repo.tag("v0.1.0")
    out = tmp_path / "landings.json"
    for missing in ("no-such-branch", "v0.1.0", "HEAD", repo.head()):
        w.refused(w.command("collect", "--out", out, "--offline", "--branch", missing, cwd=repo.root), out=out)
        reason, _ = w.reason_of(lambda: w.collect(repo, branch=missing))
        assert reason == "branch", missing


# --- other refusals ------------------------------------------------------------------------------------


def test_c8_88_a_folder_outside_any_repository_is_refused(tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    out = tmp_path / "landings.json"
    env = sealed(tmp_path)
    for folder in (plain, tmp_path / "does-not-exist"):
        done = w.command("collect", "--out", out, "--offline", "--repo", "acme/shop", "--branch", "main", "--checkout", folder, cwd=tmp_path, env=env)
        w.refused(done, out=out)
    w.refused(w.command("collect", "--out", out, "--offline", "--repo", "acme/shop", cwd=plain, env=env), out=out)
    assert w.names(plain) == [] and not (tmp_path / "does-not-exist").exists()


def test_c8_88_the_call_names_the_reason_for_a_folder_outside_any_repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    plain = tmp_path / "plain"
    plain.mkdir()
    for folder in (plain, tmp_path / "does-not-exist"):
        reason, _ = w.reason_of(lambda: w.collect(folder))
        assert reason == "not_a_checkout"


@pytest.mark.parametrize("rules", ['[paths]\nproduct = ["src/**"]\n', "[paths\n", '[releases]\ntag = "v[0-9"\n', '[paths]\nignore = ["/abs"]\n'],
                         ids=["a-product-key", "not-toml", "a-tag-that-does-not-compile", "a-pattern-from-the-root"])
def test_c8_88_a_settings_file_at_the_head_that_breaks_the_rules_is_refused(tmp_path: Path, rules: str) -> None:
    repo = shop(tmp_path / "shop")
    repo.commit("Add settings", {".poisson/repairs.toml": rules})
    out = tmp_path / "landings.json"
    w.refused(w.command("collect", "--out", out, "--offline", cwd=repo.root), out=out)
    reason, _ = w.reason_of(lambda: w.collect(repo))
    assert reason == "config"


def test_c8_88_a_broken_settings_file_only_in_the_working_tree_is_not_read(tmp_path: Path) -> None:
    repo = shop(tmp_path / "shop")
    repo.write(".poisson/repairs.toml", "[paths\n")
    assert w.command("collect", "--out", tmp_path / "landings.json", "--offline", cwd=repo.root).code == 0


def test_c8_88_a_refusal_leaves_no_file_no_temporary_file_and_no_new_folder(tmp_path: Path) -> None:
    repo = shop(tmp_path / "shop")
    repo.git("checkout", "-q", "--detach", "HEAD")
    folder = tmp_path / "out"
    folder.mkdir()
    before = w.snapshot(tmp_path)
    w.refused(w.command("collect", "--out", folder / "landings.json", "--offline", cwd=repo.root))
    w.refused(w.command("collect", "--out", tmp_path / "new" / "deeper" / "landings.json", "--offline", cwd=repo.root))
    assert w.snapshot(tmp_path) == before


def test_c8_88_a_file_that_cannot_be_written_is_refused(tmp_path: Path) -> None:
    repo = shop(tmp_path / "shop")
    taken = tmp_path / "a-folder"
    taken.mkdir()
    before = w.snapshot(tmp_path)
    w.refused(w.command("collect", "--out", taken, "--offline", cwd=repo.root))
    assert w.snapshot(tmp_path) == before


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs a user that a folder's mode can stop")
def test_c8_88_a_folder_that_cannot_be_written_to_is_refused(tmp_path: Path) -> None:
    repo = shop(tmp_path / "shop")
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0o555)
    try:
        w.refused(w.command("collect", "--out", locked / "landings.json", "--offline", cwd=repo.root))
        assert w.names(locked) == []
    finally:
        locked.chmod(0o755)


# --- the command line -----------------------------------------------------------------------------------


def test_c8_88_a_run_without_out_exits_2(tmp_path: Path) -> None:
    repo = shop(tmp_path / "shop")
    before = w.snapshot(tmp_path)
    done = w.command("collect", "--offline", cwd=repo.root)
    assert done.code == 2
    assert done.out == ""
    assert "usage" in done.err.lower() and "--out" in done.err
    assert w.snapshot(tmp_path) == before


@pytest.mark.parametrize("args", [["--out"], ["--out", "x.json", "--no-such-option"], ["--out", "x.json", "extra-word"], ["--out", "x.json", "--token-env"]],
                         ids=["out-with-no-value", "an-unknown-option", "a-stray-word", "token-env-with-no-value"])
def test_c8_88_a_wrong_command_line_exits_2_and_writes_nothing(tmp_path: Path, args: list[str]) -> None:
    repo = shop(tmp_path / "shop")
    before = w.snapshot(tmp_path)
    done = w.command("collect", "--offline", *args, cwd=repo.root)
    assert done.code == 2
    assert done.out == ""
    assert w.snapshot(tmp_path) == before


def test_c8_88_checkout_names_the_repository_from_anywhere(tmp_path: Path) -> None:
    repo = shop(tmp_path / "shop")
    away = tmp_path / "away"
    away.mkdir()
    here = w.command("collect", "--out", tmp_path / "here.json", "--offline", cwd=repo.root)
    there = w.command("collect", "--out", "there.json", "--offline", "--checkout", repo.root, cwd=away, env=sealed(tmp_path))
    inside = w.command("collect", "--out", tmp_path / "inside.json", "--offline", "--checkout", repo.root / "src", cwd=away, env=sealed(tmp_path))
    assert here.code == there.code == inside.code == 0, here.err + there.err + inside.err
    assert (tmp_path / "here.json").read_bytes() == (away / "there.json").read_bytes() == (tmp_path / "inside.json").read_bytes()
    assert here.raw_out == there.raw_out == inside.raw_out


def test_c8_88_the_file_may_be_written_inside_the_checkout(tmp_path: Path) -> None:
    repo = shop(tmp_path / "shop")
    done = w.command("collect", "--out", "landings.json", "--offline", cwd=repo.root)
    assert done.code == 0, done.err
    assert d.from_json((repo.root / "landings.json").read_text(encoding="ascii")).head == repo.head()
    assert repo.git("status", "--porcelain").split() == ["??", "landings.json"]
