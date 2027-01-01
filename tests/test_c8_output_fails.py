"""What a command prints can fail without the command failing: once its file is saved, a closed pipe
or a full disk under standard output leaves exit code 0, and a character the output's encoding lacks
is printed as `?`. Each run here is the installed command, with a real pipe."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any, Callable

import pytest

import repairs_action as a
import repairs_dashboard as db
import repairs_report as r
import repairs_world as w

hub = a.hub  # the stand-in GitHub, as a fixture

#: A command line, and what says that it saved what it saves.
Job = tuple[list[Any], Callable[[], bool]]


def jobs(tmp_path: Path, repo: w.Repo) -> dict[str, Job]:
    """Each command that saves and then prints, with a place of its own to save to."""
    ids, out = repo.first_parent(), tmp_path / "out"
    out.mkdir()
    (tmp_path / "logs").mkdir()
    lines = tmp_path / "lines.jsonl"
    lines.write_bytes(db.text([db.rich(0)]))

    def made(name: str) -> Callable[[], bool]:
        return lambda: (out / name).is_file() and (out / name).stat().st_size >= 0

    return {
        "append": (["append", "--to", f"file:{out / 'results.jsonl'}"], lambda: len(a.rows((out / "results.jsonl").read_bytes())) == 1),
        "confirm": (["confirm", ids[2], ids[1]], lambda: repo.path(".poisson/repairs/confirmed.jsonl").read_bytes().count(b"\n") == 1),
        "init": (["init", "--branch", "main"], lambda: repo.path(a.WORKFLOW_PATH).is_file() and repo.path(a.CONFIG_PATH).is_file()),
        "collect": (["collect", "--offline", "--out", out / "landings.json"], made("landings.json")),
        "dashboard": (["dashboard", "--from", lines, "--out", out / "page.html"], made("page.html")),
        "sessions": (["sessions", "collect", "--from", tmp_path / "logs", "--out", out / "sessions.jsonl"], made("sessions.jsonl")),
        "records": (["records", "collect", "--from", tmp_path / "logs", "--out", out / "records.jsonl"], made("records.jsonl")),
    }


NAMES = ("append", "confirm", "init", "collect", "dashboard", "sessions", "records")


def started(args: list[Any], *, cwd: Path, env: dict[str, str], stdout: int) -> tuple[int, str]:
    done = subprocess.run([str(w.script()), *map(str, args)], cwd=cwd, env={**os.environ, **env}, stdin=subprocess.DEVNULL, stdout=stdout, stderr=subprocess.PIPE, timeout=120, check=False)
    return done.returncode, done.stderr.decode("utf-8", "replace")


def into_a_closed_pipe(args: list[Any], *, cwd: Path, env: dict[str, str]) -> tuple[int, str]:
    """The reader is gone before the command prints, as with `| true`."""
    ours, theirs = os.pipe()
    os.close(ours)
    try:
        return started(args, cwd=cwd, env=env, stdout=theirs)
    finally:
        os.close(theirs)


def with_no_output(args: list[Any], *, cwd: Path, env: dict[str, str]) -> tuple[int, str]:
    """Started with its standard output closed, as with `>&-`."""
    done = subprocess.run(
        ["/bin/sh", "-c", 'exec "$@" >&-', "sh", str(w.script()), *map(str, args)], cwd=cwd, env={**os.environ, **env},
        stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=120, check=False,
    )
    return done.returncode, done.stderr.decode("utf-8", "replace")


def into_a_full_disk(args: list[Any], *, cwd: Path, env: dict[str, str]) -> tuple[int, str]:
    full = os.open("/dev/full", os.O_WRONLY)
    try:
        return started(args, cwd=cwd, env=env, stdout=full)
    finally:
        os.close(full)


OUTPUTS = [
    into_a_closed_pipe, with_no_output,
    pytest.param(into_a_full_disk, marks=pytest.mark.skipif(not os.path.exists("/dev/full"), reason="this system has no /dev/full")),
]


@pytest.fixture
def shop(tmp_path: Path, hub: Any) -> w.Repo:
    repo = a.town(tmp_path / "shop")
    a.serve(hub, repo.ids)  # type: ignore[attr-defined]
    return repo


@pytest.mark.parametrize("output", OUTPUTS)
@pytest.mark.parametrize("name", NAMES)
def test_a_saved_run_is_a_success_whatever_becomes_of_its_print(tmp_path: Path, hub: Any, shop: w.Repo, name: str, output: Any) -> None:
    args, saved = jobs(tmp_path, shop)[name]
    assert output(args, cwd=shop.root, env=a.env_for(hub)) == (0, "")
    assert saved()
    # Run again with nothing to add, `append` and `confirm` say so, into the same output.
    if name in ("append", "confirm"):
        assert output(args, cwd=shop.root, env=a.env_for(hub)) == (0, "")
        assert saved()


def test_an_append_to_a_branch_is_one_too(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    assert into_a_closed_pipe(["append"], cwd=repo.root, env=a.env_for(hub)) == (0, "")
    assert len(a.rows(origin.file())) == 1


def test_a_refusal_is_still_a_refusal(tmp_path: Path, hub: Any, shop: w.Repo) -> None:
    code, err = into_a_closed_pipe(["append", "--to", f"file:{tmp_path / 'none' / 'results.jsonl'}"], cwd=shop.root, env=a.env_for(hub))
    assert code == 1 and err.startswith("poisson-repairs: ") and err.count("\n") == 1


# --- a character the output's encoding does not have --------------------------------------------------

CHANGE = '[[process_change]]\nname = "Überprüfung 審査"\nat = 2023-11-17T00:00:00Z\n'


@pytest.fixture
def named(tmp_path: Path, hub: Any) -> w.Repo:
    """A town whose settings name a process change in letters outside ASCII."""
    repo = a.town(tmp_path / "named", files_at={0: {a.CONFIG_PATH: CHANGE}})
    a.serve(hub, repo.ids)  # type: ignore[attr-defined]
    return repo


SHOWN = {
    "ascii": ("ascii", "?berpr?fung ??"),
    "latin-1": ("latin-1", "Überprüfung ??"),
    "utf-8": ("utf-8", "Überprüfung 審査"),
    # An output told how to write such a character is given it, and writes it as it did.
    "ascii:backslashreplace": ("ascii", "\\xdcberpr\\xfcfung \\u5be9\\u67fb"),
}


@pytest.mark.parametrize("encoding", SHOWN)
def test_a_character_the_output_lacks_is_a_question_mark(tmp_path: Path, hub: Any, named: w.Repo, encoding: str) -> None:
    codec, name = SHOWN[encoding]
    env = {**a.env_for(hub), "PYTHONIOENCODING": encoding}
    file = tmp_path / "results.jsonl"
    whole = r.cli("report", "--results", "/dev/null", cwd=named.root, env={**env, "PYTHONIOENCODING": "utf-8"}).raw_out.decode("utf-8")
    assert "Überprüfung 審査" in whole
    want = whole.replace("Überprüfung 審査", name).encode(codec)
    report = r.cli("report", "--results", "/dev/null", cwd=named.root, env=env)
    assert (report.code, report.raw_err, report.raw_out) == (0, b"", want)
    done = a.append(named, hub, "--to", f"file:{file}", env=env)
    assert (done.code, done.raw_err, done.raw_out) == (0, b"", want + a.APPENDED.encode() + b"\n")
    assert len(a.rows(file.read_bytes())) == 1


def test_a_plain_c_locale_prints_too(tmp_path: Path, hub: Any, named: w.Repo) -> None:
    env = {**a.env_for(hub), "LC_ALL": "C", "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0"}
    done = a.append(named, hub, "--to", f"file:{tmp_path / 'results.jsonl'}", env=env)
    assert (done.code, done.raw_err) == (0, b"") and "?berpr?fung ??" in done.out


def test_a_call_that_prints_into_text_gets_the_text(hub: Any, named: w.Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    """An output with no encoding of its own, such as a `StringIO`, lacks no character."""
    import contextlib
    import io

    from poisson_repairs.cli import main

    monkeypatch.chdir(named.root)
    for name, value in a.env_for(hub).items():
        monkeypatch.setenv(name, value)
    held = io.StringIO()
    with contextlib.redirect_stdout(held):
        assert main(["report"]) == 0
    assert "Überprüfung 審査" in held.getvalue()
