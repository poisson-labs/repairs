"""`append --to branch:`: the commits it makes on `origin`, what happens when another run gets
there first, and whose name the commit carries (C8.49, C8.111, C8.114)."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

import pytest

import repairs_action as a
import repairs_world as w
hub = a.hub  # the stand-in GitHub, as a fixture

OTHER = "c0ffee" + "0" * 34
THIRD = "decade" + "0" * 34


def epoch(stamp: str) -> int:
    return int(dt.datetime.fromisoformat(stamp[:-1]).replace(tzinfo=dt.timezone.utc).timestamp())


def who(origin: a.Origin, rev: str) -> list[str]:
    """Author, committer, both dates as seconds, and the message."""
    return origin.git("log", "-1", "--format=%an <%ae>%n%cn <%ce>%n%at%n%ct%n%B", rev).split("\n")


# --- C8.49 ----------------------------------------------------------------------------------------------


def test_c8_49_on_first_use_the_branch_has_one_commit_with_no_parent_and_the_one_file(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    a.stand_at(repo, 3)
    assert origin.tip() is None
    a.appended(a.append(repo, hub, "--to", "branch:poisson-repairs"))
    tip = origin.tip()
    assert tip is not None and origin.commits() == [tip] and origin.parents(tip) == []
    assert origin.tree(tip) == [("100644", "blob", "results.jsonl")]
    lines = a.rows(origin.file())
    assert len(lines) == 1 and lines[0]["head"] == repo.ids[3]
    assert sorted(origin.refs()) == ["refs/heads/main", "refs/heads/poisson-repairs"]


def test_c8_49_each_later_append_is_one_commit_on_the_tip_before_it(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    held = b""
    tips: list[str] = []
    for place in (2, 3, 5):
        a.stand_at(repo, place)
        a.appended(a.append(repo, hub, "--to", "branch:poisson-repairs"))
        tip = origin.tip()
        assert tip is not None
        assert origin.parents(tip) == tips[-1:]
        assert origin.tree(tip) == [("100644", "blob", "results.jsonl")]
        data = origin.file()
        assert data is not None and data.startswith(held) and data[len(held):].count(b"\n") == 1 and data.endswith(b"\n")
        assert a.rows(data)[-1]["head"] == repo.ids[place]
        held = data
        tips.append(tip)
    assert origin.commits() == tips


def test_c8_49_a_branch_another_name_is_written_the_same_way(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    a.appended(a.append(repo, hub, "--to", "branch:metrics/repairs-1.x"))
    tip = origin.tip("metrics/repairs-1.x")
    assert tip is not None and origin.parents(tip) == [] and origin.tree(tip) == [("100644", "blob", "results.jsonl")]
    assert origin.tip() is None


def forced(call: dict[str, Any]) -> list[str]:
    """The words of one git call that would force a push."""
    found = []
    for word in call["argv"]:
        if word.startswith("--force") or word in ("--mirror", "--delete", "--prune"):
            found.append(word)
        elif call["sub"] == "push" and word.startswith("-") and not word.startswith("--") and ("f" in word or "d" in word):
            found.append(word)
        elif call["sub"] == "push" and word.startswith("+"):
            found.append(word)
    return found


def test_c8_49_no_push_is_forced_on_a_first_use_a_later_append_or_a_retry(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    stand = a.StandIn(tmp_path / "stand-in")
    a.stand_at(repo, 2)
    a.appended(a.append(repo, hub, env=stand.env))
    a.stand_at(repo, 3)
    held = origin.file()
    assert held is not None
    stand.before("push", 2, a.put_command(origin, held + a.made_line(head=OTHER, as_of="2023-11-15T00:00:00Z"), tmp_path / "other"), cwd=tmp_path)
    a.appended(a.append(repo, hub, env=stand.env))
    calls = stand.calls()
    pushes = [one for one in calls if one["sub"] == "push"]
    assert len(pushes) == 3
    assert [word for one in calls for word in forced(one)] == []
    for one in pushes:
        plain = [word for word in one["rest"] if not word.startswith("-")]
        assert len(plain) == 2 and plain[0] == "origin", plain
        commit, colon, ref = plain[1].partition(":")
        assert a.HEX40.fullmatch(commit) and colon == ":" and ref == "refs/heads/poisson-repairs", plain


def test_c8_49_when_another_run_pushed_another_head_first_this_run_reads_again_and_both_lines_are_kept(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    a.stand_at(repo, 3)
    stand = a.StandIn(tmp_path / "stand-in")
    other = a.made_line(head=OTHER, as_of="2023-11-15T00:00:00Z")
    stand.before("push", 1, a.put_command(origin, other, tmp_path / "other"), cwd=tmp_path)
    a.appended(a.append(repo, hub, env=stand.env))
    assert stand.ran("push", 1)["code"] == 0
    assert stand.count("push") == 2
    data = origin.file()
    assert data is not None and data.startswith(other)
    lines = a.rows(data)
    assert [line["head"] for line in lines] == [OTHER, repo.ids[3]]
    commits = origin.commits()
    assert len(commits) == 2 and origin.parents(commits[1]) == [commits[0]]
    assert origin.git("log", "-1", "--format=%s", commits[0]) == "Another run"
    assert len(hub.pages()) == 1


def moving(tmp_path: Path, hub: Any, name: str) -> tuple[w.Repo, a.Origin, a.StandIn, bytes]:
    """A run whose branch moves before its first push and again before its second."""
    repo, origin = a.world(tmp_path, name=name)
    a.serve(hub, repo.ids)
    a.stand_at(repo, 3)
    stand = a.StandIn(tmp_path / f"{name}-stand-in")
    one = a.made_line(head=OTHER, as_of="2023-11-15T00:00:00Z")
    two = one + a.made_line(head=THIRD, as_of="2023-11-15T01:00:00Z")
    stand.before("push", 1, a.put_command(origin, one, tmp_path / f"{name}-one"), cwd=tmp_path)
    stand.before("push", 2, a.put_command(origin, two, tmp_path / f"{name}-two"), cwd=tmp_path)
    return repo, origin, stand, two


def test_c8_49_when_the_branch_moves_again_before_the_second_push_the_run_exits_1_with_moved(tmp_path: Path, hub: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, origin, stand, two = moving(tmp_path, hub, "called")
    with monkeypatch.context() as patch:
        for key, value in stand.env.items():
            patch.setenv(key, value)
        reason, sentence = a.reason_of(lambda: a.call(repo, hub, to="branch:poisson-repairs"))
    assert reason == "moved"
    assert stand.count("push") == 2

    repo, origin, stand, two = moving(tmp_path, hub, "run")
    before = a.local_state(repo)
    done = a.append(repo, hub, env=stand.env)
    assert w.refused(done) == sentence
    assert stand.count("push") == 2
    # origin holds exactly what the other runs pushed
    assert origin.file() == two
    commits = origin.commits()
    assert len(commits) == 2 and [origin.git("log", "-1", "--format=%s", one) for one in commits] == ["Another run", "Another run"]
    assert a.local_state(repo) == before


def test_c8_49_a_push_refused_while_the_tip_did_not_move_exits_1_with_push_after_one_push(tmp_path: Path, hub: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    a.stand_at(repo, 2)
    a.appended(a.append(repo, hub))
    held, refs = origin.file(), origin.refs()
    origin.refuse_pushes()
    a.stand_at(repo, 3)
    reason, sentence = a.reason_of(lambda: a.call(repo, hub, to="branch:poisson-repairs"))
    assert reason == "push"
    stand = a.StandIn(tmp_path / "stand-in")
    done = a.append(repo, hub, env=stand.env)
    assert w.refused(done) == sentence
    assert stand.count("push") == 1
    assert origin.file() == held and origin.refs() == refs


def test_c8_49_a_push_refused_on_first_use_leaves_no_branch(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    origin.refuse_pushes()
    stand = a.StandIn(tmp_path / "stand-in")
    w.refused(a.append(repo, hub, env=stand.env))
    assert stand.count("push") == 1
    assert origin.tip() is None and sorted(origin.refs()) == ["refs/heads/main"]


def test_c8_49_the_commit_is_not_signed_even_where_the_callers_settings_sign(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    repo.config("commit.gpgsign", "true")
    repo.config("gpg.program", "false")
    a.appended(a.append(repo, hub))
    tip = origin.tip()
    assert tip is not None and "gpgsig" not in origin.commit_text(tip)


# --- C8.111 ---------------------------------------------------------------------------------------------


def test_c8_111_two_runs_at_one_head_leave_one_line_and_the_second_exits_0(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    stand = a.StandIn(tmp_path / "stand-in")
    # This run has read origin by the time it pushes; the other run is let in just before.
    stand.before("push", 1, a.append_command("--to", "branch:poisson-repairs"), cwd=repo.root, env=a.env_for(hub))
    done = a.append(repo, hub, "--to", "branch:poisson-repairs", env=stand.env)
    first = stand.ran("push", 1)
    assert first["code"] == 0 and first["out"].endswith(a.APPENDED + "\n"), first
    # Both runs read the same file and the same GitHub, so both made the same commit: git takes
    # the second push as already there. Which of its two lines the run then prints is not held.
    assert done.code == 0 and done.raw_err == b""
    assert done.out == a.ALREADY + "\n" or done.out.endswith("\n" + a.APPENDED + "\n")
    lines = a.rows(origin.file())
    assert [line["head"] for line in lines] == [repo.ids[-1]]
    assert len(origin.commits()) == 1
    # GitHub is read once by each run.
    assert len(hub.pages()) == 2


def test_c8_111_when_the_first_runs_line_differs_the_second_appends_nothing_and_says_so(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    stand = a.StandIn(tmp_path / "stand-in")
    with a.hubs.Hub() as earlier:
        # What GitHub answered the first run: the Repairs line of #2 was not there yet.
        a.serve(earlier, repo.ids)
        earlier.pulls[1]["body"] = ""
        stand.before("push", 1, a.append_command(), cwd=repo.root, env=a.env_for(earlier))
        done = a.append(repo, hub, env=stand.env)
        assert len(earlier.pages()) == 1
    first = stand.ran("push", 1)
    assert first["code"] == 0 and first["out"].endswith(a.APPENDED + "\n"), first
    a.already(done)
    assert stand.count("push") == 1
    lines = a.rows(origin.file())
    assert [line["head"] for line in lines] == [repo.ids[-1]]
    # The line kept is the first run's, which saw no labeled link: this run's own was never pushed over it.
    assert a.links_of(lines[0]) == [(repo.ids[4], repo.ids[3], "revert")]
    assert len(origin.commits()) == 1
    assert len(hub.pages()) == 1


def test_c8_111_the_second_run_did_read_before_the_first_pushed(tmp_path: Path, hub: Any) -> None:
    # The control: without the other run, the same run pushes once and appends.
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    stand = a.StandIn(tmp_path / "stand-in")
    a.appended(a.append(repo, hub, env=stand.env))
    subs = stand.subs()
    assert subs.count("push") == 1 and "ls-remote" in subs[: subs.index("push")]


def test_c8_111_a_retry_computes_the_line_again_against_the_file_that_now_holds_the_other_line(tmp_path: Path, hub: Any) -> None:
    files = {0: {".poisson/repairs.toml": a.PROCESS}}
    repo, origin = a.world(tmp_path, files_at=files)
    early = a.town(tmp_path / "early", files_at=files)
    a.join(early, origin)
    assert early.ids == repo.ids
    a.serve(hub, repo.ids)
    a.stand_at(early, 2)
    link = (repo.ids[2], repo.ids[1], "labeled")

    empty = tmp_path / "empty.jsonl"
    empty.write_bytes(b"")
    before = a.report_json(repo, hub, "--results", empty)
    assert link in a.links_of(before) and before["comparisons"][0]["first_seen"] == before["as_of"]
    asked = len(hub.pages())

    stand = a.StandIn(tmp_path / "stand-in")
    stand.before("push", 1, a.append_command(), cwd=early.root, env=a.env_for(hub))
    report = a.appended(a.append(repo, hub, env=stand.env))
    assert stand.ran("push", 1)["code"] == 0
    assert stand.count("push") == 2
    data = origin.file()
    lines = a.rows(data)
    assert [line["head"] for line in lines] == [repo.ids[2], repo.ids[5]]
    assert link in a.links_of(lines[0]) and link not in a.links_of(lines[1])
    assert lines[1]["comparisons"][0]["first_seen"] == lines[0]["as_of"] != lines[1]["as_of"]
    assert lines[1] != before
    # It is the line a fresh run gives against the file as the other run left it, and so is the report.
    held = tmp_path / "held.jsonl"
    held.write_bytes(a.raw_rows(data)[0] + b"\n")
    assert lines[1] == a.report_json(repo, hub, "--results", held)
    assert report == w.command("report", "--results", held, cwd=repo.root, env=a.env_for(hub)).out
    # GitHub was read once by each of the two runs (the three reports here read it themselves).
    assert len(hub.pages()) == asked + 2 + 2


# --- C8.114 ---------------------------------------------------------------------------------------------

SENTINELS = ("NAMESENTINEL Dev", "mailsentinel@example.invalid", "ENVAUTHOR Sentinel", "envauthor@sentinel.invalid", "ENVCOMMITTER Sentinel", "envcommitter@sentinel.invalid")


def test_c8_114_with_no_name_or_address_set_the_append_succeeds(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    repo.config("user.useConfigOnly", "true")
    assert repo.raw("config", "--get", "user.name", check=False).returncode == 1
    assert repo.raw("config", "--get", "user.email", check=False).returncode == 1
    a.appended(a.append(repo, hub))
    tip = origin.tip()
    assert tip is not None and who(origin, tip)[:2] == [a.WHO, a.WHO]


def test_c8_114_the_commit_names_nobody_whatever_the_caller_has_set(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path)
    a.serve(hub, repo.ids)
    repo.config("user.name", SENTINELS[0])
    repo.config("user.email", SENTINELS[1])
    env = {
        "GIT_AUTHOR_NAME": SENTINELS[2], "GIT_AUTHOR_EMAIL": SENTINELS[3], "GIT_COMMITTER_NAME": SENTINELS[4],
        "GIT_COMMITTER_EMAIL": SENTINELS[5], "GIT_AUTHOR_DATE": "2001-02-03T04:05:06+0900", "GIT_COMMITTER_DATE": "2002-03-04T05:06:07-0700",
        "EMAIL": "emailsentinel@example.invalid",
    }
    for place in (3, 5):
        a.stand_at(repo, place)
        a.appended(a.append(repo, hub, env=env))
        tip = origin.tip()
        assert tip is not None
        line = a.rows(origin.file())[-1]
        author, committer, authored, committed, *message = who(origin, tip)
        assert author == a.WHO and committer == a.WHO
        assert int(authored) == int(committed) == epoch(line["as_of"])
        assert "\n".join(message).strip("\n") == f"poisson-repairs: results for {repo.ids[place]}"
        text = origin.commit_text(tip)
        for sentinel in (*SENTINELS, "emailsentinel", "2001", "2002"):
            assert sentinel not in text
        assert "Test Author" not in text and "Test Committer" not in text


def test_c8_114_two_appends_of_one_head_to_two_fresh_remotes_give_the_same_commit_id(tmp_path: Path, hub: Any) -> None:
    tips = []
    for name, zone, person in (("one", "UTC", "First Person"), ("two", "Asia/Tokyo", "Second Person")):
        repo, origin = a.world(tmp_path, name=name)
        a.serve(hub, repo.ids)
        a.stand_at(repo, 3)
        repo.config("user.name", person)
        repo.config("user.email", f"{name}@example.invalid")
        a.appended(a.append(repo, hub, env={"TZ": zone}))
        tips.append(origin.tip())
    assert tips[0] is not None and tips[0] == tips[1]
