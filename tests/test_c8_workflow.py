"""The workflow `workflow_text` returns, `action.yml` and its lock file, read as text
(C8.51, C8.118). Nothing here runs a workflow."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

import pytest

import repairs_action as a
import repairs_world as w

ACTION_FILE = a.REPO_ROOT / "action.yml"
LOCK_FILE = a.REPO_ROOT / "action" / "requirements.txt"
PERMISSIONS = {"contents": "write", "pull-requests": "read", "issues": "read"}
OTHER_EVENTS = ("pull_request", "pull_request_target", "workflow_dispatch", "schedule", "workflow_run", "workflow_call", "repository_dispatch", "issue_comment", "release", "merge_group")
HOSTS = ("pypi.org", "files.pythonhosted.org", "github.com")
BRANCHES = ("main", "release/2.x", "trunk-1", "true", "on", "123", "1.0", "null", "no", "x" * 200)


def text_for(branch: str = "main") -> str:
    found = a.act().workflow_text(branch=branch)
    assert isinstance(found, str) and found.endswith("\n")
    return found


def workflow(branch: str = "main") -> dict[str, Any]:
    found = a.yaml(text_for(branch))
    assert isinstance(found, dict)
    return found


def the_job(found: dict[str, Any]) -> dict[str, Any]:
    assert isinstance(found.get("jobs"), dict) and len(found["jobs"]) == 1, "the workflow has one job"
    (job,) = found["jobs"].values()
    return job


def action_text() -> str:
    assert ACTION_FILE.is_file(), "there is no action.yml at the top of the repository"
    return ACTION_FILE.read_text(encoding="utf-8")


def action() -> dict[str, Any]:
    found = a.yaml(action_text())
    assert isinstance(found, dict)
    return found


def version() -> str:
    import poisson_repairs

    return poisson_repairs.__version__


# --- the reader itself ----------------------------------------------------------------------------------


def test_the_small_reader_reads_the_yaml_a_workflow_is_written_in() -> None:
    text = (
        "# a comment\nname: Example  # trailing\non:\n  push:\n    branches: ['main', \"x\", plain]\n    tags:\n    - v1\n"
        "jobs:\n  one:\n    if: ${{ github.x == 'y' }}\n    steps:\n      - uses: a/b@c\n        with:\n          fetch-depth: 0\n"
        "      - name: Run\n        env: {A: b, C: 'd'}\n        run: |\n          echo one\n          echo \"${X}\"  # kept\n\n      - run: >-\n          folded\n          text\n"
        "empty:\nquoted: 'it''s'\n"
    )
    found = a.yaml(text)
    assert found["name"] == "Example" and found["on"]["push"] == {"branches": ["main", "x", "plain"], "tags": ["v1"]}
    assert [type(one) is str for one in found["on"]["push"]["branches"]] == [True, True, False]
    steps = found["jobs"]["one"]["steps"]
    assert steps[0] == {"uses": "a/b@c", "with": {"fetch-depth": "0"}}
    assert steps[1] == {"name": "Run", "env": {"A": "b", "C": "d"}, "run": 'echo one\necho "${X}"  # kept\n'}
    assert steps[2] == {"run": "folded text"} and found["empty"] is None and found["quoted"] == "it's"
    assert found["jobs"]["one"]["if"] == "${{ github.x == 'y' }}"
    for unread in ("a: &x 1\n", "a: *x\n", "a: !!str 1\n", "a:\n\tb: 1\n", "a: 'open\n", "a: [1,\n  2]\n", "a: 1\na: 2\n", "- a\nb: 1\n"):
        with pytest.raises(AssertionError):
            a.yaml(unread)


# --- C8.51 ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("branch", BRANCHES)
def test_c8_51_it_runs_on_push_only_to_the_one_branch_given(branch: str) -> None:
    found = workflow(branch)
    assert "on" in found and True not in found, "the trigger's key is `on`"
    trigger = found["on"]
    assert isinstance(trigger, dict) and list(trigger) == ["push"], trigger
    assert isinstance(trigger["push"], dict) and list(trigger["push"]) == ["branches"], trigger["push"]
    branches = trigger["push"]["branches"]
    assert branches == [branch]
    # In single quotes, so that no name is read as anything but text.
    assert type(branches[0]) is str and f"'{branch}'" in text_for(branch)


def test_c8_51_it_names_no_other_event() -> None:
    text = text_for()
    found = workflow()
    for event in OTHER_EVENTS:
        assert event not in found["on"]
        assert re.search(rf"^\s*-?\s*['\"]?{event}['\"]?\s*:", text, flags=re.M) is None, event
        assert re.search(rf"\bon\s*:\s*\[?[^\n]*\b{event}\b", text) is None, event
    assert "branches-ignore" not in text and "tags" not in found["on"]["push"] and "paths" not in found["on"]["push"]


def test_c8_51_it_grants_exactly_the_three_permissions_at_the_job() -> None:
    found = workflow()
    job = the_job(found)
    assert job.get("permissions") == PERMISSIONS
    assert all(isinstance(value, a.Plain) for value in job["permissions"].values())
    # Nothing more is granted for the whole workflow.
    assert found.get("permissions") in (None, {}, PERMISSIONS)
    assert "write-all" not in text_for() and "read-all" not in text_for()
    assert len(re.findall(r"^\s*permissions\s*:", text_for(), flags=re.M)) == (1 if "permissions" not in found else 2)


def test_c8_51_it_checks_out_with_fetch_depth_0() -> None:
    steps = a.steps_of(workflow())
    checkouts = [step for step in steps if str(step.get("uses", "")).startswith("actions/checkout@")]
    assert len(checkouts) == 1
    assert a.HEX40.fullmatch(checkouts[0]["uses"].split("@", 1)[1])
    assert isinstance(checkouts[0].get("with"), dict) and checkouts[0]["with"].get("fetch-depth") == "0"


@pytest.mark.parametrize("branch", ["main", "release/2.x"])
def test_c8_51_it_names_the_action_by_action_commit_after_the_checkout(branch: str) -> None:
    commit = a.act().ACTION_COMMIT
    assert a.HEX40.fullmatch(commit)
    steps = a.steps_of(workflow(branch))
    uses = [str(step.get("uses", "")) for step in steps]
    named = [one for one in uses if one.startswith("poisson-labs/repairs")]
    assert named == [f"poisson-labs/repairs@{commit}"]
    place = uses.index(named[0])
    assert any(one.startswith("actions/checkout@") for one in uses[:place])
    # The action is given the branch to measure, which it requires.
    given = steps[place].get("with")
    assert isinstance(given, dict) and given.get("branch") == branch and type(given["branch"]) is str
    assert set(given) <= {"branch", "to", "token"}
    assert given.get("to", "branch:poisson-repairs") == "branch:poisson-repairs"


def test_c8_51_it_sets_the_one_concurrency_group_and_never_cancels_a_run() -> None:
    found = workflow()
    places = [value["concurrency"] for value in (found, the_job(found)) if "concurrency" in value]
    assert len(places) == 1
    assert places[0] == {"group": "poisson-repairs", "cancel-in-progress": "false"}
    assert isinstance(places[0]["cancel-in-progress"], a.Plain)
    assert len(re.findall(r"cancel-in-progress", text_for())) == 1 and len(re.findall(r"^\s*concurrency\s*:", text_for(), flags=re.M)) == 1


def test_c8_51_the_text_differs_only_by_the_branch() -> None:
    assert text_for("main").replace("'main'", "'release/2.x'") == text_for("release/2.x")
    assert text_for("main") == text_for("main")
    assert text_for().isascii()


def test_c8_51_the_file_init_writes_is_that_text(tmp_path: Path) -> None:
    repo = a.town(tmp_path / "shop")
    assert w.command("init", cwd=repo.root).code == 0
    assert (repo.root / a.WORKFLOW_PATH).read_bytes() == text_for("main").encode("utf-8")
    other = a.town(tmp_path / "other")
    assert w.command("init", "--branch", "release/2.x", cwd=other.root).code == 0
    assert (other.root / a.WORKFLOW_PATH).read_bytes() == text_for("release/2.x").encode("utf-8")


# --- C8.118: the workflow -------------------------------------------------------------------------------


def test_c8_118_every_uses_in_the_workflow_names_a_full_commit() -> None:
    text = text_for()
    read = [str(step["uses"]) for step in a.steps_of(workflow()) if "uses" in step]
    assert sorted(a.uses_in(text)) == sorted(read) and len(read) == text.count("uses:") >= 2
    for one in read:
        name, at, commit = one.partition("@")
        assert at == "@" and a.HEX40.fullmatch(commit), one
        assert not name.startswith(("./", "docker:")), one


def test_c8_118_no_run_text_in_the_workflow_holds_an_expression() -> None:
    for step in a.steps_of(workflow("release/2.x")):
        assert "${{" not in str(step.get("run", "")), step
    for line in text_for().split("\n"):
        assert not (re.match(r"\s*(-\s+)?run\s*:", line) and "${{" in line), line


# --- C8.118: action.yml ---------------------------------------------------------------------------------


def test_c8_118_action_yml_is_a_composite_action_with_its_three_inputs() -> None:
    found = action()
    assert found["runs"]["using"] == "composite"
    inputs = found["inputs"]
    assert sorted(inputs) == ["branch", "to", "token"]
    assert inputs["branch"].get("required") == "true" and "default" not in inputs["branch"]
    assert inputs["to"].get("default") == "branch:poisson-repairs" == a.act().DEFAULT_TO
    assert re.fullmatch(r"\$\{\{\s*github\.token\s*\}\}", inputs["token"].get("default", "")), inputs["token"]
    assert inputs["to"].get("required", "false") == "false" and inputs["token"].get("required", "false") == "false"


def test_c8_118_every_uses_in_action_yml_names_a_full_commit() -> None:
    text = action_text()
    read = [str(step["uses"]) for step in a.steps_of(action()) if "uses" in step]
    assert sorted(a.uses_in(text)) == sorted(read) and len(read) == text.count("uses:") >= 1
    for one in read:
        name, at, commit = one.partition("@")
        assert at == "@" and a.HEX40.fullmatch(commit), one


def test_c8_118_no_run_text_in_action_yml_holds_an_expression() -> None:
    steps = a.steps_of(action())
    runs = [str(step["run"]) for step in steps if "run" in step]
    assert runs
    for run in runs:
        assert "${{" not in run, run
    for line in action_text().split("\n"):
        assert not (re.match(r"\s*(-\s+)?run\s*:", line) and "${{" in line), line


def test_c8_118_action_yml_sets_up_python_3_12_first() -> None:
    steps = a.steps_of(action())
    first = steps[0]
    assert str(first.get("uses", "")).startswith("actions/setup-python@")
    assert isinstance(first.get("with"), dict) and first["with"].get("python-version") == "3.12"
    assert [step for step in steps[1:] if "setup-python" in str(step.get("uses", ""))] == []


def test_c8_118_it_installs_the_lock_with_hashes_and_then_the_package_at_exactly_its_version_with_no_deps() -> None:
    steps = a.steps_of(action())
    script = "\n".join(str(step.get("run", "")) for step in steps)
    lines = [line.strip() for line in script.replace("\\\n", " ").split("\n") if line.strip()]
    installs = [line for line in lines if re.search(r"\bpip\b.*\binstall\b", line)]
    locked = [line for line in installs if "--require-hashes" in line]
    assert len(locked) == 1 and "action/requirements.txt" in locked[0] and re.search(r"(-r|--requirement)[ =]", locked[0]), installs
    pinned = [line for line in installs if "poisson-repairs" in line]
    assert len(pinned) == 1 and pinned[0] != locked[0], installs
    assert re.search(rf"(?<![\w.=-])poisson-repairs=={re.escape(version())}(?![\w.*])", pinned[0]), pinned[0]
    assert "--no-deps" in pinned[0]
    assert installs.index(locked[0]) < installs.index(pinned[0])
    # Nothing else is installed, and nothing without a pin.
    assert len(installs) == 2, installs
    assert re.search(r"poisson-repairs(?!==)", script.replace("poisson-repairs append", "")) is None
    for line in installs:
        assert not re.search(r"(--index-url|--extra-index-url|--find-links|-i |-f |--pre\b|--upgrade\b|-U\b|git\+|https?://)", line), line


def test_c8_118_it_runs_append_with_each_input_from_the_steps_environment() -> None:
    steps = a.steps_of(action())
    runs = [step for step in steps if re.search(r"\bpoisson-repairs\s+append\b", str(step.get("run", "")))]
    assert len(runs) == 1
    step = runs[0]
    env = step.get("env")
    assert isinstance(env, dict)
    assert re.fullmatch(r"\$\{\{\s*inputs\.token\s*\}\}", env.get("GITHUB_TOKEN", "")), env

    def holder(name: str) -> str:
        found = [key for key, value in env.items() if re.fullmatch(rf"\$\{{\{{\s*inputs\.{name}\s*\}}\}}", str(value))]
        assert len(found) == 1, (name, env)
        return found[0]

    branch, to = holder("branch"), holder("to")
    run = str(step["run"]).replace("\\\n", " ")
    # Each reaches the command as a quoted shell variable.
    assert re.search(rf"""--branch[ =]"\$\{{?{branch}\}}?\"""", run), run
    assert re.search(rf"""--to[ =]"\$\{{?{to}\}}?\"""", run), run
    assert "--token-env" not in run and "--offline" not in run
    # No input reaches any other step's command, and none is written into a command.
    for other in steps:
        assert "inputs." not in str(other.get("run", ""))
    assert steps.index(step) == len(steps) - 1


# --- C8.118: the lock -----------------------------------------------------------------------------------


def requirements() -> list[str]:
    assert LOCK_FILE.is_file(), "there is no action/requirements.txt"
    text = LOCK_FILE.read_text(encoding="utf-8")
    joined = re.sub(r"\\\n", " ", text)
    return [line.strip() for line in joined.split("\n") if line.strip() and not line.strip().startswith("#")]


def test_c8_118_every_line_of_the_lock_pins_one_version_with_a_hash() -> None:
    lines = requirements()
    names = []
    for line in lines:
        assert not line.startswith("-"), f"an option line: {line}"
        found = re.match(r"([A-Za-z0-9][A-Za-z0-9._-]*)(\[[^\]]*\])?\s*==\s*([A-Za-z0-9][A-Za-z0-9.!+_-]*)(\s|;|$)", line)
        assert found is not None, line
        assert "*" not in found.group(3)
        hashes = re.findall(r"--hash[ =]sha256:([0-9a-f]{64})\b", line)
        assert len(hashes) >= 1 and len(hashes) == line.count("--hash"), line
        assert "://" not in line and " @ " not in line, line
        names.append(re.sub(r"[-_.]+", "-", found.group(1)).lower())
    assert "poisson-graph" in names and "poisson-prove" in names
    assert len(names) == len(set(names)), "a distribution is pinned twice"
    assert "poisson-repairs" not in names


def test_c8_118_the_lock_pins_versions_the_package_accepts() -> None:
    from importlib.metadata import requires

    pins = {re.sub(r"[-_.]+", "-", line.split("==")[0].strip()).lower(): re.split(r"[\s;\\]", line.split("==")[1].strip())[0] for line in requirements()}
    wanted = [one for one in (requires("poisson-repairs") or []) if "extra ==" not in one]
    assert any(one.startswith("poisson-graph") for one in wanted) and any(one.startswith("poisson-prove") for one in wanted)

    def number(text: str) -> tuple[int, ...]:
        return tuple(int(part) for part in re.findall(r"\d+", text)[:3])

    assert (0, 1, 2) <= number(pins["poisson-graph"]) < (0, 3)
    floor = next(re.search(r">=\s*([0-9][0-9.]*)", one).group(1) for one in wanted if one.startswith("poisson-prove"))
    assert number(pins["poisson-prove"]) >= number(floor) >= (0, 7, 1)


# --- C8.118: the action's commit, and the hosts ----------------------------------------------------------


def git(*args: str) -> subprocess.CompletedProcess[bytes]:
    assert w.GIT is not None
    return subprocess.run([w.GIT, *args], cwd=a.REPO_ROOT, capture_output=True, check=False, stdin=subprocess.DEVNULL)


def test_c8_118_action_commit_is_an_ancestor_of_the_head_and_its_action_installs_this_version() -> None:
    commit = a.act().ACTION_COMMIT
    assert a.HEX40.fullmatch(commit)
    top = git("rev-parse", "--show-toplevel")
    assert top.returncode == 0 and Path(top.stdout.decode().strip()).resolve() == a.REPO_ROOT, "these tests are not in a git checkout of the repository"
    assert git("cat-file", "-e", f"{commit}^{{commit}}").returncode == 0, "ACTION_COMMIT is not a commit of this repository (a shallow clone does not hold it)"
    assert git("merge-base", "--is-ancestor", commit, "HEAD").returncode == 0, "ACTION_COMMIT is not an ancestor of the head"
    assert git("rev-parse", "HEAD").stdout.decode().strip() != commit
    then = git("cat-file", "blob", f"{commit}:action.yml")
    assert then.returncode == 0, "the commit has no action.yml"
    held = then.stdout.decode("utf-8")
    assert re.search(rf"(?<![\w.=-])poisson-repairs=={re.escape(version())}(?![\w.*])", held)
    assert re.findall(r"poisson-repairs==([^\s\"']+)", held) == [version()]
    assert git("cat-file", "-e", f"{commit}:action/requirements.txt").returncode == 0, "the commit has no lock file"
    # The action is the same at the head as at the commit the workflow names.
    assert held == action_text()
    assert git("cat-file", "blob", f"{commit}:action/requirements.txt").stdout == LOCK_FILE.read_bytes()


def hosts_in(text: str) -> set[str]:
    return {found.lower() for found in re.findall(r"[a-z][a-z0-9+.-]*://(?:[^/\s@'\"]*@)?([^/\s:'\"?#]+)", text, flags=re.I)}


def test_c8_118_no_address_in_either_file_is_outside_the_three_hosts() -> None:
    for text in (action_text(), LOCK_FILE.read_text(encoding="utf-8"), text_for()):
        assert hosts_in(text) <= set(HOSTS), hosts_in(text)
        assert "poissonlabs" not in text.lower() and "telemetry" not in text.lower()
        assert re.search(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b(?!\s*--hash)", re.sub(r"==\S+", "", text)) is None
    assert hosts_in("see https://PyPI.org/x and http://someone:placeholder@evil.example/y") == {"pypi.org", "evil.example"}
    assert "curl" not in action_text() and "wget" not in action_text()
