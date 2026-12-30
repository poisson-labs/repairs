"""`poisson-repairs init`: the two files it writes into the working tree, what it leaves alone
and what it refuses (C8.117)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import repairs_action as a
import repairs_report as r
import repairs_world as w
hub = a.hub  # the stand-in GitHub, as a fixture

WORKFLOW, CONFIG = a.WORKFLOW_PATH, a.CONFIG_PATH

#: The last line of every run: how to see the numbers the Action keeps.
SEE = (
    "To see the numbers after the first run: git fetch origin poisson-repairs && git show FETCH_HEAD:results.jsonl > ../results.jsonl"
    " && poisson-repairs dashboard --from ../results.jsonl --out ../repairs.html --branch {branch}"
)


def init(repo: w.Repo | Path, *args: Any, env: dict[str, str] | None = None, cwd: Any = None) -> w.Done:
    root = repo.root if isinstance(repo, w.Repo) else repo
    return w.command("init", *args, cwd=cwd or root, env=env)


def said(done: w.Done, branch: str = "main") -> list[str]:
    """A run that was not refused: exit 0, nothing on standard error, one line for each file and
    then the line that says how to see the numbers of the branch. Returns the two."""
    assert done.code == 0, (done.code, done.err)
    assert done.raw_err == b""
    assert done.out.endswith("\n")
    lines = done.out[:-1].split("\n")
    assert len(lines) == 3 and lines.pop() == SEE.format(branch=branch)
    assert len(lines) == 2 and all(line.strip() for line in lines) and lines[0] != lines[1], lines
    return lines


def uncommitted(repo: w.Repo) -> dict[str, Any]:
    """What a commit would have moved."""
    state = a.local_state(repo)
    return {key: state[key] for key in ("HEAD", "branch", "index", "refs", "stash")}


# --- what it writes -------------------------------------------------------------------------------------


def test_c8_117_in_a_checkout_with_neither_file_it_writes_both_and_commits_nothing(tmp_path: Path) -> None:
    repo = a.town(tmp_path / "shop")
    before, tree = uncommitted(repo), a.local_state(repo)["tree"]
    lines = said(init(repo))
    after = a.local_state(repo)
    assert uncommitted(repo) == before
    assert after["status"].split(b"\x00")[:-1] == [f"?? {WORKFLOW}".encode(), f"?? {CONFIG}".encode()]
    assert {name: entry for name, entry in after["tree"].items() if entry != tree.get(name) and entry[0] == "file"}.keys() == {WORKFLOW, CONFIG}
    assert (repo.root / WORKFLOW).read_text(encoding="utf-8") == a.act().workflow_text(branch="main")
    # One fixed line for each: nothing of this checkout is in them.
    other = a.town(tmp_path / "elsewhere" / "another shop")
    assert said(init(other)) == lines
    assert str(tmp_path) not in "".join(lines) and "shop" not in "".join(lines)


def test_c8_117_the_call_returns_what_was_written(tmp_path: Path) -> None:
    repo = a.town(tmp_path / "shop")
    action = a.act()
    done = action.init(repo.root, branch=None)
    assert done == action.Inited(workflow_written=True, config_written=True)
    assert (repo.root / WORKFLOW).read_text(encoding="utf-8") == action.workflow_text(branch="main")
    assert action.init(repo.root, branch=None) == action.Inited(workflow_written=False, config_written=False)
    (repo.root / WORKFLOW).unlink()
    assert action.init(repo.root, branch="main") == action.Inited(workflow_written=True, config_written=False)


def test_c8_117_the_config_it_writes_is_all_comments_and_loads_to_the_defaults(tmp_path: Path) -> None:
    repo = a.town(tmp_path / "shop")
    said(init(repo))
    data = (repo.root / CONFIG).read_bytes()
    text = data.decode("utf-8")
    assert text.strip() != "" and text.endswith("\n")
    for line in text.split("\n"):
        assert line.strip() == "" or line.lstrip().startswith("#"), line
    c, rp = w.pkg(), r.rp()
    assert c.load_rules(data) == c.DEFAULT_RULES == c.load_rules(None)
    assert rp.load_settings(data) == rp.load_settings(None)
    assert rp.load_settings(data) == rp.Settings(window_days=30, min_lines=1, process_changes=())


def test_c8_117_committed_the_template_changes_no_byte_of_a_report(tmp_path: Path) -> None:
    repo = a.town(tmp_path / "shop")
    before = r.json_line(r.cli("report", "--offline", "--json", cwd=repo.root))
    said(init(repo))
    repo.git("add", "--", CONFIG)
    repo.commit("Add the settings template", at=w.T0 + 50 * w.DAY + w.HOUR, staged=True)
    after = r.json_line(r.cli("report", "--offline", "--json", cwd=repo.root))
    assert (after["window_days"], after["min_lines"], after["periods"], after["comparisons"]) == (before["window_days"], before["min_lines"], before["periods"], before["comparisons"])
    assert after["by_class"]["product"]["revert"]["n"] == before["by_class"]["product"]["revert"]["n"]


def test_c8_117_run_again_it_changes_nothing_and_exits_0(tmp_path: Path) -> None:
    repo = a.town(tmp_path / "shop")
    first = said(init(repo))
    held = w.snapshot(repo.root)
    second = said(init(repo))
    assert w.snapshot(repo.root) == held
    # Each file's line says it was left, which is not what the first run said of it.
    assert set(first).isdisjoint(second)
    assert said(init(repo)) == second


def test_c8_117_a_config_already_there_is_left_byte_for_byte_whatever_it_holds(tmp_path: Path) -> None:
    kept = {
        "settings of the repository's own": b'[report]\nwindow_days = 45\n\n[[process_change]]\nname = "review at merge"\nat = 2023-11-17T00:00:00Z\n',
        "an empty file": b"",
        "not TOML at all": b"\x00\xff not = [toml\n",
    }
    wrote = said(init(a.town(tmp_path / "fresh")))
    left: list[list[str]] = []
    for number, (case, data) in enumerate(kept.items()):
        repo = a.town(tmp_path / f"shop-{number}")
        repo.write(CONFIG, data)
        lines = said(init(repo))
        assert (repo.root / CONFIG).read_bytes() == data, case
        assert (repo.root / WORKFLOW).read_text(encoding="utf-8") == a.act().workflow_text(branch="main")
        # One line is the first run's for the workflow; the other says the config was left.
        assert len(set(lines) & set(wrote)) == 1, (case, lines)
        left.append(lines)
        assert a.act().init(repo.root, branch=None) == a.act().Inited(workflow_written=False, config_written=False)
        assert (repo.root / CONFIG).read_bytes() == data
    assert left[0] == left[1] == left[2]


def test_c8_117_the_same_workflow_already_there_is_left_and_the_config_is_still_written(tmp_path: Path) -> None:
    repo = a.town(tmp_path / "shop")
    text = a.act().workflow_text(branch="main")
    repo.write(WORKFLOW, text)
    wrote = said(init(a.town(tmp_path / "fresh")))
    lines = said(init(repo))
    assert len(set(lines) & set(wrote)) == 1
    assert (repo.root / WORKFLOW).read_text(encoding="utf-8") == text and (repo.root / CONFIG).exists()


@pytest.mark.parametrize("config", [None, b"[report]\nwindow_days = 45\n"], ids=["no config", "a config"])
def test_c8_117_a_different_workflow_file_is_refused_and_neither_file_is_touched(tmp_path: Path, config: bytes | None) -> None:
    repo = a.town(tmp_path / "shop")
    action = a.act()
    different = [
        b"name: Something else\non: push\n",
        action.workflow_text(branch="main").encode("utf-8") + b"\n",
        action.workflow_text(branch="main").encode("utf-8").rstrip(b"\n"),
        action.workflow_text(branch="trunk").encode("utf-8"),
        b"",
    ]
    for data in different:
        repo.write(WORKFLOW, data)
        if config is not None:
            repo.write(CONFIG, config)
        held = w.snapshot(repo.root)
        with pytest.raises(action.AppendError) as caught:
            action.init(repo.root, branch=None)
        assert caught.value.reason == "exists"
        assert w.refused(init(repo)) == str(caught.value)
        assert w.snapshot(repo.root) == held
        assert (repo.root / CONFIG).exists() is (config is not None)


# --- the branch -----------------------------------------------------------------------------------------


def branches_in(text: str) -> list[Any]:
    return a.yaml(text)["on"]["push"]["branches"]


def test_c8_117_the_branch_is_the_one_given_or_else_the_current_one(tmp_path: Path) -> None:
    repo = a.town(tmp_path / "shop")
    action = a.act()
    said(init(repo, "--branch", "release/2.x"), "release/2.x")
    text = (repo.root / WORKFLOW).read_text(encoding="utf-8")
    assert text == action.workflow_text(branch="release/2.x") and branches_in(text) == ["release/2.x"]
    (repo.root / WORKFLOW).unlink()
    repo.branch("trunk-1")
    said(init(repo), "trunk-1")
    text = (repo.root / WORKFLOW).read_text(encoding="utf-8")
    assert text == action.workflow_text(branch="trunk-1") and branches_in(text) == ["trunk-1"]
    # The option wins over the branch checked out.
    (repo.root / WORKFLOW).unlink()
    said(init(repo, "--branch", "main"))
    assert branches_in((repo.root / WORKFLOW).read_text(encoding="utf-8")) == ["main"]


def test_c8_117_checkout_names_the_repository_from_anywhere_and_the_files_go_to_its_top(tmp_path: Path) -> None:
    repo = a.town(tmp_path / "shop")
    work = tmp_path / "work"
    work.mkdir()
    said(init(repo, "--checkout", repo.root / "src", cwd=work))
    assert (repo.root / WORKFLOW).is_file() and (repo.root / CONFIG).is_file()
    assert w.names(work) == [] and not (repo.root / "src" / ".github").exists() and not (repo.root / "src" / ".poisson").exists()


def test_c8_117_a_detached_head_is_refused(tmp_path: Path) -> None:
    repo = a.town(tmp_path / "shop")
    repo.git("checkout", "-q", "--detach")
    held = w.snapshot(repo.root)
    action = a.act()
    with pytest.raises(action.AppendError) as caught:
        action.init(repo.root, branch=None)
    assert caught.value.reason == "branch"
    assert w.refused(init(repo)) == str(caught.value)
    assert w.snapshot(repo.root) == held
    # With the branch named, a detached head is no reason to refuse.
    said(init(repo, "--branch", "main"))


BAD_BRANCHES = ("it's", 'say "x"', "has space", "dollar$HOME", "$(id)", "`id`", "caf\u00e9", "x" * 201, "", "semi;colon", "new\nline", "star*", "back\\slash", "a:b", "curly{}", "hash#1", "amp&", "tab\tbed", "comma,x", "bang!")


@pytest.mark.parametrize("name", BAD_BRANCHES)
def test_c8_117_a_branch_name_outside_the_rule_is_refused(tmp_path: Path, name: str) -> None:
    repo = a.town(tmp_path / "shop")
    held = w.snapshot(repo.root)
    action = a.act()
    with pytest.raises(action.AppendError) as caught:
        action.init(repo.root, branch=name)
    assert caught.value.reason == "branch"
    assert w.refused(init(repo, f"--branch={name}")) == str(caught.value)
    assert w.snapshot(repo.root) == held


@pytest.mark.parametrize("name", ["it's-mine", "caf\u00e9", "dollar$x", "semi;colon"])
def test_c8_117_the_current_branch_is_held_to_the_same_rule(tmp_path: Path, name: str) -> None:
    repo = a.town(tmp_path / "shop")
    repo.git("symbolic-ref", "HEAD", f"refs/heads/{name}")
    held = w.snapshot(repo.root)
    action = a.act()
    with pytest.raises(action.AppendError) as caught:
        action.init(repo.root, branch=None)
    assert caught.value.reason == "branch"
    w.refused(init(repo))
    assert w.snapshot(repo.root) == held


@pytest.mark.parametrize("name", ["a", "9", "x" * 200, "Rel_1.2-rc/x.y", "feature/a/b/c", "v1.0"])
def test_c8_117_a_branch_name_inside_the_rule_is_taken_and_written_in_single_quotes(tmp_path: Path, name: str) -> None:
    repo = a.town(tmp_path / "shop")
    said(init(repo, "--branch", name), name)
    text = (repo.root / WORKFLOW).read_text(encoding="utf-8")
    found = branches_in(text)
    assert found == [name] and type(found[0]) is str, "the name is not a quoted scalar"
    assert f"'{name}'" in text


# --- what it runs and asks ------------------------------------------------------------------------------

ALLOWED = ("rev-parse", "symbolic-ref")


def test_c8_117_it_makes_no_request_and_runs_no_git_subcommand_but_the_two(tmp_path: Path, hub: Any) -> None:
    repo = a.town(tmp_path / "shop")
    a.serve(hub, repo.ids)
    stand = a.StandIn(tmp_path / "stand-in")
    runs = [
        (said, []), (said, []), (said, ["--branch", "main"]),
        (w.refused, ["--branch", "not a name"]),
    ]
    for check, args in runs:
        check(init(repo, *args, env={**a.env_for(hub), **stand.env}))
    (repo.root / WORKFLOW).write_text("name: other\n", encoding="utf-8")
    w.refused(init(repo, env={**a.env_for(hub), **stand.env}))
    repo.git("checkout", "-q", "--detach")
    w.refused(init(repo, env={**a.env_for(hub), **stand.env}))
    subs = stand.subs()
    assert subs != [] and set(subs) <= set(ALLOWED), sorted(set(map(str, subs)))
    assert hub.requests == []


def test_c8_117_it_needs_no_origin_and_no_token(tmp_path: Path) -> None:
    repo = a.town(tmp_path / "shop", address=None)
    said(init(repo))
    assert (repo.root / WORKFLOW).is_file() and (repo.root / CONFIG).is_file()


def test_c8_117_on_a_branch_with_no_commit_yet_it_still_writes_both(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    said(init(repo))
    assert branches_in((repo.root / WORKFLOW).read_text(encoding="utf-8")) == ["main"]
    assert (repo.root / CONFIG).is_file()


def test_c8_117_init_takes_its_two_options_and_no_other(tmp_path: Path) -> None:
    repo = a.town(tmp_path / "shop")
    for option in (["--offline"], ["--repo", "acme/shop"], ["--to", "branch:x"], ["--token-env", "X"], ["--force"], ["extra"]):
        done = init(repo, *option)
        assert done.code == 2 and done.raw_out == b"", option
    assert not (repo.root / ".github").exists() and not (repo.root / ".poisson").exists()
    done = r.cli("init", "--help", cwd=tmp_path)
    assert done.code == 0 and "--checkout" in done.out and "--branch" in done.out
