"""Where the four local commands may write: never inside a git checkout, however the path gets
there; whole or not at all; and what each does with nothing to read (C8.75)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

import repairs_local as lv
import repairs_world as w


@pytest.fixture
def made(tmp_path: Path) -> lv.Inputs:
    return lv.Inputs(tmp_path)


def checkout(root: Path) -> w.Repo:
    repo = w.Repo(root)
    repo.commit("Start the shop", {"src/app.py": w.lines("app", 4)})
    return repo


def refuses(made: lv.Inputs, command: str, out: Path, watched: Path, **more: Any) -> str:
    """The command refuses `out`, leaving everything under `watched` as it was. Returns the sentence."""
    before = lv.tree(watched)
    sentence = lv.refused(made.run(command, out, **more))
    assert lv.tree(watched) == before, "a refusal leaves no file and no new folder"
    assert not os.path.lexists(out)
    return sentence


# --- in a checkout --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("command", lv.COMMANDS)
def test_c8_75_an_output_path_in_a_checkout_is_refused(tmp_path: Path, made: lv.Inputs, command: str) -> None:
    repo = checkout(tmp_path / "shop")
    (repo.root / "data").mkdir()
    for out in (repo.root / "out.json", repo.root / "data" / "out.json", repo.root / "src" / "out.json"):
        refuses(made, command, out, tmp_path)
    assert repo.git("status", "--porcelain") == "?? data/" or repo.git("status", "--porcelain") == ""


@pytest.mark.parametrize("command", lv.COMMANDS)
def test_c8_75_a_folder_not_yet_made_inside_a_checkout_is_refused_and_not_made(tmp_path: Path, made: lv.Inputs, command: str) -> None:
    repo = checkout(tmp_path / "shop")
    refuses(made, command, repo.root / "new" / "deeper" / "out.json", tmp_path)
    assert not (repo.root / "new").exists()


@pytest.mark.parametrize("command", lv.COMMANDS)
def test_c8_75_a_path_below_a_symlink_into_a_checkout_is_refused(tmp_path: Path, made: lv.Inputs, command: str) -> None:
    repo = checkout(tmp_path / "shop")
    (repo.root / "data").mkdir()
    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / "link").symlink_to(repo.root / "data", target_is_directory=True)
    (plain / "to-root").symlink_to(repo.root, target_is_directory=True)
    for out in (plain / "link" / "out.json", plain / "to-root" / "out.json", plain / "link" / "new" / "out.json"):
        refuses(made, command, out, tmp_path)
    assert list((repo.root / "data").iterdir()) == []


@pytest.mark.parametrize("command", lv.COMMANDS)
def test_c8_75_a_symlink_out_of_a_checkout_to_a_plain_folder_is_written(tmp_path: Path, made: lv.Inputs, command: str) -> None:
    # The path is judged where it resolves to: this one names a checkout and lands outside it.
    repo = checkout(tmp_path / "shop")
    plain = tmp_path / "plain"
    plain.mkdir()
    (repo.root / "outside").symlink_to(plain, target_is_directory=True)
    lv.done_ok(made.run(command, repo.root / "outside" / "out.json"))
    assert (plain / "out.json").is_file()


@pytest.mark.parametrize("command", lv.COMMANDS)
def test_c8_75_a_linked_worktree_is_refused(tmp_path: Path, made: lv.Inputs, command: str) -> None:
    repo = checkout(tmp_path / "shop")
    tree = tmp_path / "shop-topic"
    repo.git("worktree", "add", "-q", "-b", "topic", str(tree))
    assert (tree / ".git").is_file(), "a linked worktree has a .git file, not a folder"
    refuses(made, command, tree / "out.json", tmp_path)
    refuses(made, command, tree / "src" / "out.json", tmp_path)


@pytest.mark.parametrize("command", lv.COMMANDS)
def test_c8_75_a_path_inside_the_git_folder_is_refused(tmp_path: Path, made: lv.Inputs, command: str) -> None:
    repo = checkout(tmp_path / "shop")
    for out in (repo.root / ".git" / "out.json", repo.root / ".git" / "info" / "out.json", repo.root / ".git" / "made" / "out.json"):
        refuses(made, command, out, tmp_path)


@pytest.mark.parametrize("command", lv.COMMANDS)
def test_c8_75_any_part_named_git_is_refused_though_no_such_folder_exists(tmp_path: Path, made: lv.Inputs, command: str) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    refuses(made, command, plain / ".git" / "out.json", tmp_path)
    refuses(made, command, plain / "a" / ".git" / "b" / "out.json", tmp_path)


@pytest.mark.parametrize("command", lv.COMMANDS)
def test_c8_75_a_bare_repo_is_refused(tmp_path: Path, made: lv.Inputs, command: str) -> None:
    bare = tmp_path / "shop.git"
    w.subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True, capture_output=True)
    assert not (bare / ".git").exists() and all((bare / name).exists() for name in ("HEAD", "objects", "refs"))
    refuses(made, command, bare / "out.json", tmp_path)
    refuses(made, command, bare / "hooks" / "out.json", tmp_path)
    refuses(made, command, bare / "new" / "out.json", tmp_path)


@pytest.mark.parametrize("command", lv.COMMANDS)
def test_c8_75_a_folder_holding_only_some_of_a_bare_repo_s_names_is_written(tmp_path: Path, made: lv.Inputs, command: str) -> None:
    plain = tmp_path / "plain"
    (plain / "objects").mkdir(parents=True)
    (plain / "refs").mkdir()
    (plain / "git").mkdir()  # not `.git`
    lv.done_ok(made.run(command, plain / "git" / "out.json"))
    assert (plain / "git" / "out.json").is_file()


@pytest.mark.parametrize("command", lv.COMMANDS)
def test_c8_75_the_check_runs_no_git(tmp_path: Path, made: lv.Inputs, command: str) -> None:
    repo = checkout(tmp_path / "shop")
    env, log = w.stand_in_git(tmp_path / "bin")
    refuses(made, command, repo.root / "out.json", repo.root, env=env)
    lv.done_ok(made.run(command, tmp_path / "fine.json", env=env))
    assert w.git_calls(log) == []


@pytest.mark.parametrize("command", lv.COMMANDS)
def test_c8_75_an_old_file_at_a_refused_path_is_left_as_it_was(tmp_path: Path, made: lv.Inputs, command: str) -> None:
    repo = checkout(tmp_path / "shop")
    old = repo.root / "out.json"
    old.write_text("the old file\n")
    before = lv.tree(tmp_path)
    lv.refused(made.run(command, old))
    assert old.read_text() == "the old file\n" and lv.tree(tmp_path) == before


@pytest.mark.parametrize("command", ("sessions collect", "records collect"))
def test_c8_75_a_home_folder_that_is_a_checkout_refuses_the_default_path(tmp_path: Path, made: lv.Inputs, command: str) -> None:
    home = checkout(tmp_path / "home").root
    env = {"HOME": str(home), "USERPROFILE": str(home)}
    before = lv.tree(home)
    sentence = lv.refused(made.run(command, None, env=env))
    assert "--out" in sentence, "the sentence says to pass --out a path outside it"
    assert lv.tree(home) == before and not (home / ".poisson").exists()
    assert str(home) not in sentence
    # Passing a path outside it is taken.
    lv.done_ok(made.run(command, tmp_path / "elsewhere.jsonl", env=env))


@pytest.mark.parametrize("command", ("sessions collect", "records collect"))
def test_c8_75_the_default_path_is_under_the_home_folder_and_its_folders_are_made(tmp_path: Path, made: lv.Inputs, command: str) -> None:
    home = tmp_path / "home"
    home.mkdir()
    lv.done_ok(made.run(command, None, env={"HOME": str(home), "USERPROFILE": str(home)}))
    name = {"sessions collect": "sessions.jsonl", "records collect": "records.jsonl"}[command]
    assert len(lv.jsonl(home / ".poisson" / "repairs" / name)) == 1


@pytest.mark.parametrize("command", ("by-model", "cost"))
def test_c8_75_a_table_printed_in_a_checkout_is_not_a_file(tmp_path: Path, made: lv.Inputs, command: str) -> None:
    repo = checkout(tmp_path / "shop")
    before = lv.tree(repo.root)
    done = lv.done_ok(made.run(command, None, cwd=repo.root))
    assert done.out.strip() and lv.tree(repo.root) == before


@pytest.mark.parametrize("command", lv.COMMANDS)
def test_c8_75_a_refusal_names_no_path(tmp_path: Path, made: lv.Inputs, command: str) -> None:
    repo = checkout(tmp_path / ("qx" + "pathpart"))
    sentence = refuses(made, command, repo.root / "deep" / "qxfilename.json", tmp_path)
    assert "qxpathpart" not in sentence.lower() and "qxfilename" not in sentence.lower() and str(tmp_path) not in sentence


# --- written whole ------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("command", lv.COMMANDS)
def test_c8_75_a_run_whose_rename_fails_leaves_the_old_file(tmp_path: Path, made: lv.Inputs, command: str, monkeypatch: pytest.MonkeyPatch) -> None:
    out = tmp_path / "plain" / "out.json"
    out.parent.mkdir()
    lv.done_ok(made.run(command, out))
    good = out.read_bytes()
    assert good
    # The inputs change, so a second run would write something else.
    lv.write_log(made.logs, lv.sid(2), [lv.user(0), lv.assistant(1000)])
    lv.write_record(made.notes, "two.md", {"kind": "docs"})
    made.landings.write_text(made.landings.read_text(encoding="ascii").replace('"main"', '"trunk"'), encoding="ascii")
    changed = made.sessions.read_text(encoding="utf-8").replace('"cost_usd": 1.5', '"cost_usd": 2.5')
    assert changed != made.sessions.read_text(encoding="utf-8")
    made.sessions.write_text(changed, encoding="utf-8")

    def broken(*args: Any, **more: Any) -> Any:
        raise OSError(28, lv.MARKS["bad line"])

    monkeypatch.setattr(os, "replace", broken)
    monkeypatch.setattr(os, "rename", broken)
    done = made.run(command, out)
    monkeypatch.undo()
    assert done.code != 0 and done.raw_out == b""
    assert out.read_bytes() == good, "a failed run leaves the old file"
    assert lv.marked(done.raw_err) == [] and b"Traceback" not in done.raw_err, "the exception's text is not printed"
    assert "OSError" in done.err
    # Without the fault the same run does write the new output.
    lv.done_ok(made.run(command, out))
    assert out.read_bytes() != good


@pytest.mark.parametrize("command", lv.COMMANDS)
def test_c8_75_the_output_is_written_beside_the_target_and_renamed_over_it(tmp_path: Path, made: lv.Inputs, command: str, monkeypatch: pytest.MonkeyPatch) -> None:
    out = tmp_path / "plain" / "out.json"
    out.parent.mkdir()
    out.write_text("the old file\n")
    moves: list[tuple[str, str, bytes]] = []
    reals = {"replace": os.replace, "rename": os.rename}

    def watch(name: str) -> None:
        def moved(src: Any, dst: Any, *rest: Any, **more: Any) -> Any:
            moves.append((os.path.abspath(os.fspath(src)), os.path.abspath(os.fspath(dst)), out.read_bytes()))
            return reals[name](src, dst, *rest, **more)

        monkeypatch.setattr(os, name, moved)

    watch("replace")
    watch("rename")
    lv.done_ok(made.run(command, out))
    monkeypatch.undo()
    onto = [move for move in moves if move[1] == str(out)]
    assert len(onto) == 1, "one rename over the target"
    source, _, at_that_moment = onto[0]
    assert os.path.dirname(source) == str(out.parent) and source != str(out), "the temporary file is in the target's folder"
    assert at_that_moment == b"the old file\n", "the target is not touched before the rename"
    assert out.read_bytes() != b"the old file\n"


# --- nothing to read --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("command", ("sessions collect", "records collect"))
def test_c8_75_a_folder_that_does_not_exist_is_exit_code_1_and_no_file(tmp_path: Path, command: str) -> None:
    out = tmp_path / "out" / "lines.jsonl"
    before = lv.tree(tmp_path)
    sentence = lv.refused(lv.run(*command.split(), "--from", tmp_path / "qxnosuchfolder", "--out", out))
    assert lv.tree(tmp_path) == before and not out.parent.exists()
    assert "qxnosuchfolder" not in sentence.lower() and str(tmp_path) not in sentence


def test_c8_75_a_missing_logs_folder_leaves_an_old_sessions_file(tmp_path: Path) -> None:
    out = tmp_path / "sessions.jsonl"
    out.write_text("the old file\n")
    lv.refused(lv.run("sessions", "collect", "--from", tmp_path / "none", "--out", out))
    assert out.read_text() == "the old file\n"


def test_c8_75_a_logs_folder_with_no_session_file_gives_an_empty_file_and_0_sessions(tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    (logs / "-made-project" / "memory").mkdir(parents=True)
    (logs / "-made-project" / "notes.txt").write_text("not a session\n")
    (logs / "-made-project" / "not-an-id.jsonl").write_text("{}\n")
    (logs / "stray.jsonl").write_text("{}\n")
    out = tmp_path / "sessions.jsonl"
    out.write_text("the old file\n")
    done = lv.done_ok(lv.run("sessions", "collect", "--from", logs, "--out", out))
    assert out.read_bytes() == b"" and "0 sessions" in done.out
    bare = tmp_path / "bare"
    bare.mkdir()
    done = lv.done_ok(lv.run("sessions", "collect", "--from", bare, "--out", tmp_path / "second.jsonl"))
    assert (tmp_path / "second.jsonl").read_bytes() == b"" and "0 sessions" in done.out


def test_c8_75_a_records_folder_with_no_record_gives_an_empty_file(tmp_path: Path) -> None:
    notes = tmp_path / "notes"
    (notes / "below").mkdir(parents=True)
    (notes / "below" / "list.txt").write_text("---\nkind: build\n---\n")
    out = tmp_path / "records.jsonl"
    out.write_text("the old file\n")
    done = lv.done_ok(lv.run("records", "collect", "--from", notes, "--out", out))
    assert out.read_bytes() == b""
    assert 0 in lv.r.whole_numbers(done.out)


@pytest.mark.parametrize("command", ("by-model", "cost"))
@pytest.mark.parametrize("missing", ("landings", "sessions", "records"))
def test_c8_75_a_missing_file_is_exit_code_1_and_nothing_written(tmp_path: Path, made: lv.Inputs, command: str, missing: str) -> None:
    getattr(made, missing).rename(made.root / ("qxmovedaway-" + missing))
    out = tmp_path / "out" / "doc.json"
    before = lv.tree(tmp_path)
    for target in (out, None):
        done = made.run(command, target)
        sentence = lv.refused(done)
        assert lv.tree(tmp_path) == before
        assert str(tmp_path) not in sentence and "Traceback" not in sentence
    old = tmp_path / "old.json"
    old.write_text("the old file\n")
    lv.refused(made.run(command, old))
    assert old.read_text() == "the old file\n"


@pytest.mark.parametrize("command", ("by-model", "cost"))
def test_c8_75_missing_default_sessions_and_records_files_are_exit_code_1(tmp_path: Path, made: lv.Inputs, command: str) -> None:
    home = tmp_path / "home"
    home.mkdir()
    out = tmp_path / "doc.json"
    done = lv.run(command, "--landings", made.landings, "--out", out, cwd=made.root, env={"HOME": str(home), "USERPROFILE": str(home)})
    lv.refused(done)
    assert not out.exists() and list(home.iterdir()) == []


@pytest.mark.parametrize("command", ("by-model", "cost"))
def test_c8_75_empty_sessions_and_records_files_give_a_document_with_no_session(tmp_path: Path, made: lv.Inputs, command: str) -> None:
    made.sessions.write_bytes(b"")
    made.records.write_bytes(b"")
    out = tmp_path / "doc.json"
    lv.done_ok(made.run(command, out))
    doc = lv.document(out)
    if command == "by-model":
        assert doc["rows"] == [] and doc["comparisons"] == []
        assert doc["unattributed"]["landings"] == 2 and lv.reasons(doc)["no_session"] == 1 and lv.reasons(doc)["no_pull_request"] == 1
        assert lv.done_ok(made.run(command, None)).out.startswith(lv.FIRST)
    else:
        (row,) = doc["releases"]
        assert (row["sessions"], row["usd"]) == (0, None) and doc["unreleased_landings"] == 1
        assert "no session joined" in lv.done_ok(made.run(command, None)).out
