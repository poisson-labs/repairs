"""`poisson_repairs.action` as a module and `poisson-repairs append` as a command: its names,
its options, what it prints, that a line is never written without GitHub, and an empty branch
(C8.107, C8.109, and `append` under C8.99)."""

from __future__ import annotations

import dataclasses
import inspect
import os
from pathlib import Path
from typing import Any

import pytest

import repairs_action as a
import repairs_report as r
import repairs_world as w
hub = a.hub  # the stand-in GitHub, as a fixture

# --- C8.107: the call -----------------------------------------------------------------------------------


def test_c8_107_the_public_names_are_exactly_the_eleven() -> None:
    action = a.act()
    assert sorted(action.__all__) == sorted(a.NAMES) and len(action.__all__) == 11
    for name in a.NAMES:
        assert hasattr(action, name), name


def test_c8_107_the_constants_are_the_stated_ones() -> None:
    action = a.act()
    assert action.APPEND_REASONS == a.REASONS and isinstance(action.APPEND_REASONS, tuple)
    assert action.DEFAULT_TO == "branch:poisson-repairs"
    assert action.WORKFLOW_PATH == a.WORKFLOW_PATH
    assert action.CONFIG_PATH == a.CONFIG_PATH
    assert isinstance(action.ACTION_COMMIT, str) and a.HEX40.fullmatch(action.ACTION_COMMIT)


def keyword_only(function: Any, first: str | None, rest: tuple[str, ...]) -> None:
    found = inspect.signature(function).parameters
    assert list(found) == ([first] if first else []) + list(rest)
    for name in rest:
        assert found[name].kind is inspect.Parameter.KEYWORD_ONLY, name
    for one in found.values():
        assert one.default is inspect.Parameter.empty, one.name
        assert one.kind not in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)


def test_c8_107_every_argument_after_the_first_is_keyword_only_and_none_has_a_default() -> None:
    action = a.act()
    keyword_only(action.append, "checkout", ("repo", "branch", "github", "to"))
    keyword_only(action.init, "checkout", ("branch",))
    found = inspect.signature(action.workflow_text).parameters
    assert list(found) == ["branch"] and found["branch"].default is inspect.Parameter.empty


@pytest.mark.parametrize("name, fields, example", [
    ("Appended", ("head", "written", "line"), {"head": "a" * 40, "written": True, "line": "{}"}),
    ("Inited", ("workflow_written", "config_written"), {"workflow_written": True, "config_written": False}),
])
def test_c8_107_the_two_records_are_frozen_and_built_with_keywords_only(name: str, fields: tuple[str, ...], example: dict[str, Any]) -> None:
    record = getattr(a.act(), name)
    assert dataclasses.is_dataclass(record)
    assert tuple(field.name for field in dataclasses.fields(record)) == fields
    made = record(**example)
    assert made == record(**example)
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(made, fields[0], example[fields[0]])
    with pytest.raises(TypeError):
        record(*example.values())
    with pytest.raises(TypeError):
        record(**{key: example[key] for key in fields[1:]})


def test_c8_107_append_error_is_an_exception_with_a_reason_and_one_sentence(tmp_path: Path, hub: Any) -> None:
    action = a.act()
    assert issubclass(action.AppendError, Exception)
    assert not issubclass(action.AppendError, (r.rp().ReportError, w.pkg().CollectError))
    repo = a.town(tmp_path / "shop")
    with pytest.raises(action.AppendError) as caught:
        a.call(repo, hub, to="branch:a..b")
    assert caught.value.reason == "to" and caught.value.reason in action.APPEND_REASONS
    sentence = str(caught.value)
    assert sentence.strip() == sentence and "\n" not in sentence and len(sentence) > 10


def test_c8_107_a_refusal_of_collect_or_of_the_report_passes_through_unchanged(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    c, rp = w.pkg(), r.rp()
    target = tmp_path / "results.jsonl"
    for to in ("branch:poisson-repairs", f"file:{target}"):
        with pytest.raises(c.CollectError) as refused:
            a.call(repo, hub, to=to, branch="no-such-branch")
        assert refused.value.reason == "branch"
        assert str(refused.value) == w.reason_of(lambda: w.collect(repo, branch="no-such-branch"))[1]
        with pytest.raises(c.CollectError) as refused:
            a.call(repo, hub, to=to, slug="not a slug")
        assert refused.value.reason == "repo"
    # A settings file the report refuses, committed at the head.
    repo.commit("Break the settings", {".poisson/repairs.toml": "[report]\nwindow_days = 0\n"}, at=w.T0 + 51 * w.DAY)
    for to in ("branch:poisson-repairs", f"file:{target}"):
        with pytest.raises(rp.ReportError) as stopped:
            a.call(repo, hub, to=to)
        assert stopped.value.reason == "config"
    assert not target.exists() and origin.tip() is None
    want = w.refused(r.cli("report", "--json", cwd=repo.root, env=a.env_for(hub)))
    assert w.refused(a.append(repo, hub)) == want
    assert w.refused(a.append(repo, hub, "--to", f"file:{target}")) == want
    assert not target.exists() and origin.tip() is None


# --- C8.107: the command --------------------------------------------------------------------------------


def test_c8_107_with_no_to_the_target_is_the_branch_poisson_repairs(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    a.appended(a.append(repo, hub))
    assert sorted(origin.refs()) == ["refs/heads/main", "refs/heads/poisson-repairs"]
    assert [line["head"] for line in a.rows(origin.file())] == [repo.ids[-1]]


@pytest.mark.parametrize("kind", ["branch", "file"])
def test_c8_107_a_run_that_appends_prints_the_plain_report_and_then_the_one_line(tmp_path: Path, hub: Any, kind: str) -> None:
    repo, origin = a.world(tmp_path, files_at={0: {".poisson/repairs.toml": a.PROCESS}})
    a.serve(hub, repo.ids)
    target = tmp_path / "results.jsonl"
    to = "branch:poisson-repairs" if kind == "branch" else f"file:{target}"
    empty = tmp_path / "empty.jsonl"
    empty.write_bytes(b"")
    a.stand_at(repo, 3)
    done = a.append(repo, hub, "--to", to)
    report = a.appended(done)
    # The report is the one `report` prints against the file as it stood: here, a file with no line.
    assert report == r.cli("report", "--results", empty, cwd=repo.root, env=a.env_for(hub)).out
    assert list(r.blocks(report))[0] == "Repairs report" and r.sentence(9) not in report
    first = origin.file() if kind == "branch" else target.read_bytes()
    assert first is not None
    held = tmp_path / "held.jsonl"
    held.write_bytes(first)
    # At the next head the report is the one against the file that holds the first line.
    a.stand_at(repo, 5)
    again = a.appended(a.append(repo, hub, "--to", to))
    assert again == r.cli("report", "--results", held, cwd=repo.root, env=a.env_for(hub)).out
    # Neither is the report of a run that read no results file, which says so (S9).
    assert r.sentence(9) not in again and r.sentence(9) in r.cli("report", cwd=repo.root, env=a.env_for(hub)).out


@pytest.mark.parametrize("kind", ["branch", "file"])
def test_c8_107_a_run_at_a_head_that_has_a_line_prints_only_the_one_sentence(tmp_path: Path, hub: Any, kind: str) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    to = "branch:poisson-repairs" if kind == "branch" else f"file:{tmp_path / 'results.jsonl'}"
    a.appended(a.append(repo, hub, "--to", to))
    done = a.append(repo, hub, "--to", to)
    assert (done.code, done.raw_out, done.raw_err) == (0, b"This head already has a line. Nothing was appended.\n", b"")


def test_c8_107_the_two_fixed_lines_are_the_stated_ones() -> None:
    assert a.APPENDED == "Appended one line for this head."
    assert a.ALREADY == "This head already has a line. Nothing was appended."


@pytest.mark.parametrize("option", [["--offline"], ["--inferred"], ["--window-days", "45"], ["--window-days=45"], ["--results", "x.jsonl"], ["--json"], ["--out", "x.json"], ["--min-lines", "2"], ["extra"]])
def test_c8_107_an_option_append_does_not_have_exits_2(tmp_path: Path, hub: Any, option: list[str]) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    target = tmp_path / "results.jsonl"
    for to in (["--to", f"file:{target}"], []):
        done = a.append(repo, hub, *to, *option)
        assert done.code == 2, (done.code, done.err)
        assert done.raw_out == b""
    assert not target.exists() and origin.tip() is None and hub.requests == []
    # The control: the same command without the option appends.
    a.appended(a.append(repo, hub, "--to", f"file:{target}"))


def test_c8_107_append_takes_its_five_options(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    repo.git("branch", "release", repo.ids[3])
    work = tmp_path / "elsewhere"
    work.mkdir()
    target = tmp_path / "results.jsonl"
    env = {"GITHUB_TOKEN": "the-default-variable-is-not-read", "OTHER_TOKEN": a.TOKEN}
    done = a.append(repo, hub, "--to", f"file:{target}", "--checkout", repo.root, "--repo", "acme/shop", "--branch", "release", "--token-env", "OTHER_TOKEN", cwd=work, env=env)
    a.appended(done)
    (line,) = a.rows(target.read_bytes())
    assert (line["repo"], line["branch"], line["head"]) == ("acme/shop", "release", repo.ids[3])
    assert hub.requests and {request.headers.get("authorization") for request in hub.requests} == {f"Bearer {a.TOKEN}"}
    assert w.names(work) == []
    # The same options with the branch target: `--to` given as one word.
    a.appended(a.append(repo, hub, "--to=branch:poisson-repairs", "--checkout", repo.root, "--repo", "acme/shop", "--branch", "release", "--token-env", "OTHER_TOKEN", cwd=work, env=env))
    assert origin.file() == target.read_bytes()


def test_c8_107_the_usage_names_the_five_options_and_no_other(tmp_path: Path) -> None:
    done = r.cli("append", "--help", cwd=tmp_path)
    assert done.code == 0
    for option in ("--to", "--checkout", "--repo", "--branch", "--token-env"):
        assert option in done.out, option
    for option in ("--offline", "--inferred", "--window-days", "--results", "--json"):
        assert option not in done.out, option


def test_c8_107_the_line_is_computed_with_inference_off_and_the_settings_committed_at_the_head(tmp_path: Path, hub: Any) -> None:
    settings = "[report]\nwindow_days = 45\nmin_lines = 2\n"
    repo, origin = a.world(tmp_path, files_at={0: {".poisson/repairs.toml": settings}})
    a.serve(hub, repo.ids)
    # An edit in the working tree, not committed, changes nothing.
    repo.write(".poisson/repairs.toml", "[report]\nwindow_days = 7\n")
    a.appended(a.append(repo, hub))
    (line,) = a.rows(origin.file())
    assert (line["window_days"], line["min_lines"]) == (45, 2)
    assert line["inferred"] == {"on": False} and line["escapes"]["inferred"] is None
    assert all(link["basis"] != "inferred" for link in line["new_links"])
    assert line == a.report_json(repo, hub, "--results", os.devnull)


def test_c8_107_the_build_holds_the_earlier_commands_and_these_two(tmp_path: Path) -> None:
    for command in ("collect", "report", "candidates", "confirm", "append", "init"):
        done = r.cli(command, "--help", cwd=tmp_path)
        assert done.code == 0 and done.out.startswith("usage: poisson-repairs " + command), command
    done = r.cli("--version", cwd=tmp_path)
    assert done.code == 0 and done.out.startswith("poisson-repairs ")
    repo = a.town(tmp_path / "shop")
    assert w.command("collect", "--out", tmp_path / "landings.json", "--offline", cwd=repo.root).line()["landings"] == 6
    assert r.json_line(r.cli("report", "--offline", "--json", cwd=repo.root))["head"] == repo.ids[-1]


# --- C8.109 ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["branch", "file"])
def test_c8_109_the_call_without_github_is_refused_and_nothing_is_written(tmp_path: Path, hub: Any, kind: str) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    target = tmp_path / "results.jsonl"
    to = "branch:poisson-repairs" if kind == "branch" else f"file:{target}"
    action = a.act()
    before, refs = a.local_state(repo), origin.refs()
    with pytest.raises(action.AppendError) as caught:
        action.append(repo.root, repo=None, branch=None, github=None, to=to)
    assert caught.value.reason == "not_read"
    assert not target.exists() and origin.refs() == refs and a.local_state(repo) == before and hub.requests == []
    # With a file and a branch that already hold a line: each is as it was.
    a.stand_at(repo, 3)
    a.appended(a.append(repo, hub, "--to", to))
    held, refs = (origin.file() if kind == "branch" else target.read_bytes()), origin.refs()
    a.stand_at(repo, 5)
    with pytest.raises(action.AppendError) as caught:
        action.append(repo.root, repo=None, branch=None, github=None, to=to)
    assert caught.value.reason == "not_read"
    assert (origin.file() if kind == "branch" else target.read_bytes()) == held and origin.refs() == refs


def test_c8_109_append_offline_exits_2_and_writes_nothing(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    target = tmp_path / "results.jsonl"
    for more in ((), ("--to", f"file:{target}")):
        done = a.append(repo, hub, "--offline", *more)
        assert done.code == 2 and done.raw_out == b"" and "--offline" in done.err
    assert not target.exists() and origin.tip() is None and hub.requests == []
    # It is the option that is refused: without it the same command writes the line.
    a.appended(a.append(repo, hub, "--to", f"file:{target}"))


@pytest.mark.parametrize("kind", ["branch", "file"])
def test_c8_109_after_an_offline_report_at_a_head_append_writes_that_heads_line_with_github_read(tmp_path: Path, hub: Any, kind: str) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    target = tmp_path / "results.jsonl"
    to = "branch:poisson-repairs" if kind == "branch" else f"file:{target}"
    offline = r.json_line(r.cli("report", "--offline", "--json", cwd=repo.root))
    assert offline["github"] == "not_read" and offline["labeled"] is None and offline["head"] == repo.ids[-1]
    assert hub.requests == [] and not target.exists() and origin.tip() is None
    a.appended(a.append(repo, hub, "--to", to))
    (line,) = a.rows(origin.file() if kind == "branch" else target.read_bytes())
    assert line["head"] == offline["head"] and line["github"] == "read"
    assert line["labeled"] is not None and line["labeled"]["repairing"] == 2 and line["labeled"]["rate"] == r.rate(1, 5)
    assert line["landings"]["with_pr"] == 5 and line["curve"] is not None and line["periods"] is not None and line["comparisons"] == []
    assert line["escapes"]["labeled"] is not None


def test_c8_109_a_missing_token_is_no_reason_to_skip_the_read(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    done = w.command("append", cwd=repo.root, env={"GITHUB_API_URL": hub.url})
    a.appended(done)
    (line,) = a.rows(origin.file())
    assert line["github"] == "read" and line["labeled"] is not None
    assert hub.requests and all("authorization" not in request.headers for request in hub.requests)


def test_c8_109_when_github_cannot_be_read_nothing_is_written(tmp_path: Path) -> None:
    # The sealed environment points GitHub at a closed port: the read fails, and there is no fall back.
    repo, origin = a.world(tmp_path)
    target = tmp_path / "results.jsonl"
    for to in ([], ["--to", f"file:{target}"]):
        done = w.command("append", *to, cwd=repo.root)
        assert w.refused(done) == w.refused(w.command("report", "--json", cwd=repo.root))
    assert not target.exists() and origin.tip() is None


# --- C8.99, for append ----------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["branch", "file"])
def test_c8_99_append_on_an_empty_branch_is_refused(tmp_path: Path, hub: Any, kind: str) -> None:
    repo = w.Repo(tmp_path / "shop")
    origin = a.Origin(tmp_path / "origin.git")
    repo.config(f"url.{origin.root}.insteadOf", a.ADDRESS)
    target = tmp_path / "results.jsonl"
    to = "branch:poisson-repairs" if kind == "branch" else f"file:{target}"
    before = w.snapshot(repo.root)
    reason, sentence = a.reason_of(lambda: a.call(repo, hub, to=to))
    assert reason == "empty"
    done = a.append(repo, hub, "--to", to)
    assert w.refused(done) == sentence == w.refused(r.cli("report", "--offline", cwd=repo.root))
    assert not target.exists() and origin.refs() == {}
    after = w.snapshot(repo.root)
    assert {name: entry for name, entry in after.items() if entry != before.get(name) and not name.startswith(".git/objects") and name != ".git/FETCH_HEAD"} == {}
