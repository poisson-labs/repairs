"""Nothing private in a message or a file: with a marker in every private place of the logs and
the records, no standard output, standard error or output file of the four commands holds one;
and the by-model and cost outputs name the repo without its owner and no session (C8.70)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import repairs_local as lv
import repairs_world as w

OWNER = "zqowner"
TITLE = "2026-12-10 Zqsessiontitle"
PROMPT = "Zqpromptname.md"
SPEC = "Zqspecname.md"
S1, S2, S3 = lv.sid(0xA1), lv.sid(0xB2), lv.sid(0xC3)

#: Fail the run, with a marker in the exception's text, when it writes under a folder named `faulty`.
FAULT = '''
def _fault(event, args):
    if event == "open" and args and isinstance(args[0], (str, bytes)):
        name = args[0] if isinstance(args[0], str) else args[0].decode("utf-8", "replace")
        if "/faulty/" in name:
            raise RuntimeError("MARK")
sys.addaudithook(_fault)
'''.replace("MARK", lv.MARKS["bad line"])


class World:
    """Logs and records with a marker in every private place, and a landings document they join."""

    def __init__(self, tmp_path: Path) -> None:
        self.root = tmp_path / "world"
        self.root.mkdir()
        self.count = 0
        case = lv.Case(self.root, repo=f"{OWNER}/shop")
        first, second = case.land()["pr"], case.land()["pr"]
        case.land(lv.BASE + lv.HOUR, repairs=[first])
        case.land(lv.BASE + 40 * lv.DAY, pr=False)
        case.tag("v0.1.0", 2)
        self.landings = case.write()[0]

        self.logs = self.root / "logs"
        project = "-Users-" + lv.MARKS["project folder"] + "-code-shop"
        rows = [
            lv.user(0), lv.assistant(1000, tools=1), lv.user(2000, tool_result=True), lv.assistant(3000), *lv.passed_over(4000),
            lv.pr_link(f"{OWNER}/shop", first), lv.cost_state(1.25, {lv.OPUS: 40}),
        ]
        path = lv.write_log(self.logs, S1, rows, project=project, subagents={"agent-" + "a" * 8: [lv.assistant(500, model=lv.HAIKU)]})
        with path.open("ab") as handle:  # a line cut short, as a crash leaves one
            handle.write(b'{"type":"assistant","timestamp":"2026-12-01T00:00:09.000Z","message":{"content":"' + lv.MARKS["bad line"].encode())
        other = lv.write_log(self.logs, S2, [lv.user(0), lv.assistant(1000, model=lv.SONNET), lv.pr_link(f"{OWNER}/shop", second)], project=project)
        with other.open("ab") as handle:
            handle.write(b"\n" + lv.MARKS["bad line"].encode() + b" not json at all\n[1, 2]\n\"" + lv.MARKS["bad line"].encode() + b"\"\n")

        self.notes = self.root / "notes"
        lv.write_record(self.notes, "one.md", [
            ("session", TITLE), ("kind", "build"), ("model", lv.OPUS), ("build_of", f"shop#{first}"),
            ("claude_session", f"{S1}, project folder -Users-{lv.MARKS['session folder']}-code-shop"),
            ("account", lv.MARKS["account"]), ("branch", lv.MARKS["branch"]),
            ("prompt", f"/Users/{lv.MARKS['prompt path']}/notes/prompts/{PROMPT}"), ("spec", f"/Users/{lv.MARKS['prompt path']}/specs/{SPEC}"),
        ])
        lv.write_record(self.notes, "below/two.md", [
            ("session", TITLE + " two"), ("kind", lv.MARKS["front matter value"]), ("model", f"Opus ({lv.MARKS['front matter value']})"),
            ("build_of", lv.MARKS["front matter value"]), ("pr", f"shop#{lv.MARKS['front matter value']}"), ("started", lv.MARKS["front matter value"]),
            ("tokens", lv.MARKS["front matter value"]), ("release", lv.MARKS["front matter value"] + " 1.0"), ("claude_session", lv.MARKS["session folder"]),
            ("account", lv.MARKS["account"]), ("branch", lv.MARKS["branch"]),
        ])
        lv.write_record(self.notes, "three.md", text=(
            f"---\nkind: fix\nNot A Key: {lv.MARKS['front matter value']}\n{lv.MARKS['front matter value']} with no colon\n"
            f"claude_session: {S3}\npr: shop#{second}\n---\n\n{lv.MARKS['message text']}\n"
        ))
        lv.write_record(self.notes, "four.md", text=f"No front matter here: {lv.MARKS['front matter value']}\n")
        lv.write_record(self.notes, "five.md", text=f"---\nkind: build\nbranch: {lv.MARKS['branch']}\n{lv.MARKS['front matter value']}\n")  # never closed

    def fresh(self, *args: Any, preamble: str = "", env: dict[str, str] | None = None) -> w.Done:
        self.count += 1
        done, _ = w.fresh_command(*(str(arg) for arg in args), cwd=self.root, report=self.root / f"seen-{self.count}.json", preamble=preamble, env=env)
        return done

    def collect(self) -> tuple[Path, Path]:
        """Run the two collectors. Returns the sessions file and the records file."""
        sessions, records = self.root / "sessions.jsonl", self.root / "records.jsonl"
        lv.clean(lv.done_ok(self.fresh("sessions", "collect", "--from", self.logs, "--out", sessions)), sessions, where="sessions collect")
        lv.clean(lv.done_ok(self.fresh("records", "collect", "--from", self.notes, "--out", records)), records, where="records collect")
        return sessions, records


def test_c8_70_the_two_collectors_print_and_write_no_marker(tmp_path: Path) -> None:
    world = World(tmp_path)
    sessions, records = world.collect()
    rows = {row["session"]: row for row in lv.jsonl(sessions)}
    assert set(rows) == {S1, S2}
    assert rows[S1]["bad_lines"] == 1 and rows[S2]["bad_lines"] >= 1, "a bad line is counted, not shown"
    assert rows[S1]["cost_usd"] == 1.25 and rows[S1]["pulls"] == [{"repo": f"{OWNER}/shop", "number": 1}]
    held = lv.jsonl(records)
    assert len(held) == 3  # four.md has no front matter and five.md's is never closed
    one = next(row for row in held if row["session"] == TITLE)
    assert one["claude_session"] == S1, "the id alone, without the folder that follows it"
    assert (one["prompt"], one["spec"]) == (PROMPT, SPEC), "the file's name, not its path"
    two = next(row for row in held if row["session"] == TITLE + " two")
    assert {"kind", "model", "build_of", "pr", "started", "release", "claude_session"} <= set(two["unreadable"])
    for row in held:
        assert "account" not in row and "branch" not in row


def test_c8_70_the_collectors_messages_hold_no_path_under_the_logs_folder(tmp_path: Path) -> None:
    world = World(tmp_path)
    for args in (("sessions", "collect", "--from", world.logs), ("records", "collect", "--from", world.notes)):
        done = lv.done_ok(world.fresh(*args, "--out", world.root / "out.jsonl"))
        assert lv.marked(done.raw_out) == []
        for private in (str(world.logs), "-code-shop", S1 + ".jsonl", "agent-aaaaaaaa", "subagents"):
            assert private not in done.out, private


@pytest.mark.parametrize("command", ("by-model", "cost"))
def test_c8_70_the_outputs_hold_the_repo_without_its_owner_and_nothing_of_a_session(tmp_path: Path, command: str) -> None:
    world = World(tmp_path)
    sessions, records = world.collect()
    args = (command, "--landings", world.landings, "--sessions", sessions, "--records", records)
    out = world.root / "doc.json"
    printed = lv.clean(lv.done_ok(world.fresh(*args)), where=command)
    written = lv.clean(lv.done_ok(world.fresh(*args, "--out", out)), out, where=command + " --out")
    assert written.raw_out == b""
    doc = lv.document(out)
    assert doc["repo"] == "shop"
    if command == "by-model":
        assert [(row["kind"], row["model"], row["landings"], row["repaired_in_window"]) for row in doc["rows"]] == [("build", lv.OPUS, 1, 1)]
        assert lv.reasons(doc)["several_sessions"] == 1  # a log and another session's record both name the second landing
        assert "shop" in printed.out
    else:
        assert (doc["releases"][0]["sessions"], doc["releases"][0]["usd"]) == (3, 1.25)
    for text in (printed.out, json.dumps(doc), out.read_text(encoding="utf-8")):
        lowered = text.lower()
        for private in (OWNER, S1, S2, S3, "zqsessiontitle", "zqpromptname", "zqspecname", TITLE.lower(), "aaaaaaaa"):
            assert private not in lowered, private


@pytest.mark.parametrize("command", ("by-model", "cost"))
def test_c8_70_a_line_that_cannot_be_read_is_not_shown(tmp_path: Path, command: str) -> None:
    world = World(tmp_path)
    sessions, records = world.collect()
    for path in (sessions, records):
        broken = world.root / ("broken-" + path.name)
        broken.write_bytes(path.read_bytes() + b'{"schema": "' + lv.MARKS["bad line"].encode() + b'", "session": \n' + lv.MARKS["bad line"].encode() + b"\n")
        pair = {"--sessions": sessions, "--records": records, "--" + path.name.split(".")[0]: broken}
        for more in ((), ("--out", world.root / "doc.json")):
            done = world.fresh(command, "--landings", world.landings, "--sessions", pair["--sessions"], "--records", pair["--records"], *more)
            lv.clean(done, world.root / "doc.json", where=f"{command} with a broken {path.name}")
            assert done.code in (0, 1)
    landings = world.root / "broken-landings.json"
    landings.write_text('{"schema": "' + lv.MARKS["bad line"] + '", "landings": [', encoding="ascii")
    done = world.fresh(command, "--landings", landings, "--sessions", sessions, "--records", records)
    lv.clean(done, where=f"{command} with a broken landings document")
    assert done.code == 1 and done.raw_out == b""


@pytest.mark.parametrize("command", lv.COMMANDS)
def test_c8_70_a_failure_nobody_planned_for_prints_the_exception_s_type_and_none_of_its_text(tmp_path: Path, command: str) -> None:
    world = World(tmp_path)
    sessions, records = world.collect()
    args = {
        "sessions collect": ("sessions", "collect", "--from", world.logs), "records collect": ("records", "collect", "--from", world.notes),
        "by-model": ("by-model", "--landings", world.landings, "--sessions", sessions, "--records", records),
        "cost": ("cost", "--landings", world.landings, "--sessions", sessions, "--records", records),
    }[command]
    faulty = world.root / "faulty"
    faulty.mkdir()
    done = world.fresh(*args, "--out", faulty / "out.json", preamble=FAULT)
    assert done.code != 0 and done.raw_out == b""
    assert "RuntimeError" in done.err
    assert b"Traceback" not in done.raw_err and 'File "' not in done.err
    assert lv.marked(done.raw_err) == [], "nothing of the exception's text"
    assert str(world.root) not in done.err
    assert list(faulty.iterdir()) == []
    # The same run without the fault is clean.
    lv.done_ok(world.fresh(*args, "--out", world.root / "fine.json", preamble=FAULT))


def test_c8_70_the_fault_does_fail_a_write() -> None:
    code = "import sys\n" + FAULT + "open('/nowhere/faulty/x', 'w')\n"
    done = w.subprocess.run([w.sys.executable, "-I", "-c", code], capture_output=True, text=True, check=False)
    assert done.returncode != 0 and "RuntimeError" in done.stderr


def test_c8_70_a_bad_front_matter_is_reported_by_file_and_field_name_only(tmp_path: Path) -> None:
    world = World(tmp_path)
    done = lv.done_ok(world.fresh("records", "collect", "--from", world.notes, "--out", world.root / "records.jsonl"))
    assert lv.marked(done.raw_out) == []
    for value in (TITLE, PROMPT, SPEC, S1, S3, lv.OPUS):
        assert value not in done.out, "never a value"
