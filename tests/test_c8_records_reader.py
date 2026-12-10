"""The records reader gives every field one of three results, in the field's own form: its
value, null when it is absent or blank, or `unreadable` (C8.55)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import repairs_local as lv
import repairs_report as r

BAD = "unreadable"
SID = lv.sid(77)

FULL = [
    ("session", "2026-12-10 A Made Session"), ("chat", "a made chat"), ("kind", "build"), ("spec", "specs/Made Spec.md, section 4"),
    ("task", "a task"), ("repo", "shop"), ("branch", lv.MARKS["branch"]), ("mac_tests", "yes"), ("state", "done"),
    ("started", "2026-12-10 09:01"), ("ended", "2026-12-10 10:21"), ("model", "claude-opus-5-5"), ("effort", "high"),
    ("account", lv.MARKS["account"]), ("claude_session", f"{SID}, project folder -Users-{lv.MARKS['session folder']}-code"),
    ("tokens", "from log"), ("wait_minutes", "12"), ("cpu", "982"), ("tests", "419 run, 0 failed, touched only"),
    ("pr", "#3, tools#4, acme/kit#5, https://github.com/acme/site/pull/6"), ("merged", "77105FFabc"), ("repairs", "none"),
    ("prompt", "prompts/2026-12-10/A Made Prompt.md"), ("release", "v0.2.0"), ("caught", "3 (frozen tests: link, CI: link)"),
    ("build_of", "#3"), ("reviewed", "none"),
]
WANT = {
    "schema": lv.RECORDS_SCHEMA, "session": "2026-12-10 A Made Session", "kind": "build", "repo": "shop", "model": "claude-opus-5-5",
    "effort": "high", "claude_session": SID, "started": "2026-12-10 09:01", "ended": "2026-12-10 10:21", "wait_minutes": 12,
    "pr": [lv.ref("shop", 3), lv.ref("tools", 4), lv.ref("acme/kit", 5), lv.ref("acme/site", 6)], "repairs": [],
    "build_of": [lv.ref("shop", 3)], "merged": "77105ffabc", "caught": 3, "release": "0.2.0",
    "prompt": "prompts/2026-12-10/A Made Prompt.md", "spec": "specs/Made Spec.md, section 4", "unreadable": [],
}


def one(tmp_path: Path, **fields: Any) -> dict[str, Any]:
    return lv.read_one(tmp_path, {"repo": "shop", **fields})


def result(tmp_path: Path, field: str, value: Any, **more: Any) -> Any:
    """What the reader makes of `field: value`, having checked that the line's `unreadable`
    names the field exactly when its result is `unreadable`."""
    line = one(tmp_path, **{field: value}, **more)
    assert (field in line["unreadable"]) == (line[field] == BAD and field not in ("session", "prompt", "spec"))
    return line[field]


# --- the whole line -------------------------------------------------------------------------------------


def test_c8_55_every_field_of_a_full_record_in_its_own_form(tmp_path: Path) -> None:
    assert lv.read_one(tmp_path, FULL) == WANT


def test_c8_55_the_line_has_the_seventeen_fields_the_schema_and_unreadable_and_no_other_key(tmp_path: Path) -> None:
    line = lv.read_one(tmp_path, FULL)
    assert tuple(sorted(line)) == lv.RECORD_KEYS and len(lv.RECORD_KEYS) == 19
    for name in ("account", "branch", "chat", "task", "mac_tests", "state", "tokens", "cpu", "tests", "reviewed"):
        assert name not in line


def test_c8_55_an_absent_field_is_null_never_unreadable(tmp_path: Path) -> None:
    line = lv.read_one(tmp_path, {"state": "live"})
    assert line == {"schema": lv.RECORDS_SCHEMA, **{name: None for name in lv.RECORD_FIELDS}, "unreadable": []}


def test_c8_55_a_blank_field_is_null_never_unreadable(tmp_path: Path) -> None:
    for blank in ("", " ", "   \t"):
        line = lv.read_one(tmp_path, [(name, blank) for name in lv.RECORD_FIELDS])
        assert line == {"schema": lv.RECORDS_SCHEMA, **{name: None for name in lv.RECORD_FIELDS}, "unreadable": []}, repr(blank)


def test_c8_55_unreadable_lists_the_unreadable_fields_sorted(tmp_path: Path) -> None:
    line = lv.read_one(tmp_path, [
        ("repo", "shop"), ("wait_minutes", "a while"), ("model", "Opus (claude-opus-5-5)"), ("kind", "building"), ("build_of", "none"),
        ("caught", "none"), ("pr", "#3"), ("effort", "high"),
    ])
    assert line["unreadable"] == ["build_of", "caught", "kind", "model", "wait_minutes"]
    for name in line["unreadable"]:
        assert line[name] == BAD
    assert line["pr"] == [lv.ref("shop", 3)] and line["effort"] == "high"


def test_c8_55_surrounding_whitespace_and_one_pair_of_quotes_are_removed(tmp_path: Path) -> None:
    text = "---\nsession:    A Made Session   \nmodel: \"claude-opus-5-5\"\nkind: 'tests'\neffort:\t high\t\nrepo: \"shop\"\npr: \"#3\"\n---\nbody\n"
    folder = tmp_path / "quoted"
    lv.write_record(folder, "one.md", text=text)
    out = tmp_path / "quoted.jsonl"
    lv.done_ok(lv.run("records", "collect", "--from", folder, "--out", out))
    (line,) = lv.jsonl(out)
    assert (line["session"], line["model"], line["kind"], line["effort"], line["repo"], line["pr"]) == (
        "A Made Session", "claude-opus-5-5", "tests", "high", "shop", [lv.ref("shop", 3)])
    assert line["unreadable"] == []


def test_c8_55_lines_that_are_not_key_value_and_fields_after_the_front_matter_are_ignored(tmp_path: Path) -> None:
    text = (
        "---\n# a comment\nkind: build\n  - a list item\nModel: claude-sonnet-5-5\nNot a key at all\nwait-minutes: 4\n\nmodel: claude-opus-5-5\n---\n"
        "kind: fix\nrelease: 9.9.9\n---\ncaught: 5\n"
    )
    folder = tmp_path / "odd"
    lv.write_record(folder, "one.md", text=text)
    out = tmp_path / "odd.jsonl"
    lv.done_ok(lv.run("records", "collect", "--from", folder, "--out", out))
    (line,) = lv.jsonl(out)
    assert (line["kind"], line["model"], line["wait_minutes"], line["release"], line["caught"]) == ("build", "claude-opus-5-5", None, None, None)
    assert line["unreadable"] == []


# --- each field's form ------------------------------------------------------------------------------------

CASES: list[tuple[str, str, Any]] = [
    # kind: one of the eight
    *[("kind", kind, kind) for kind in lv.KINDS],
    ("kind", "Tests", BAD), ("kind", "testing", BAD), ("kind", "build and tests", BAD), ("kind", "unknown", BAD),
    # repo
    ("repo", "repairs", "repairs"), ("repo", "poisson-labs/repairs", "poisson-labs/repairs"), ("repo", "Task_Generator.v2", "Task_Generator.v2"),
    ("repo", "vault only", None), ("repo", "none", None), ("repo", "two words", BAD), ("repo", "a/b/c", BAD), ("repo", "repairs, graph", BAD),
    ("repo", "https://github.com/acme/shop", BAD),
    # model: a model id, alone
    ("model", "claude-fable-5-2", "claude-fable-5-2"), ("model", "gpt-5.2_mini", "gpt-5.2_mini"), ("model", "Opus (claude-opus-5-5)", BAD),
    ("model", "Opus", BAD), ("model", "opus 5.5", BAD), ("model", "claude-opus-5-5, claude-haiku-5-5", BAD), ("model", "as run", BAD),
    # effort: one word of lower-case letters
    ("effort", "high", "high"), ("effort", "xhigh", "xhigh"), ("effort", "very high", BAD), ("effort", "High", BAD), ("effort", "10", BAD),
    # claude_session: text that holds exactly one session id
    ("claude_session", SID, SID), ("claude_session", f"{SID}, project folder -Users-someone", SID), ("claude_session", f"id {SID} (-Users-x)", SID),
    ("claude_session", f"{SID}, {lv.sid(78)}", BAD), ("claude_session", "not recorded", BAD), ("claude_session", SID.upper().replace("0", "A"), BAD),
    ("claude_session", SID[:-2], BAD),
    # started, ended
    ("started", "2026-12-10 13:14", "2026-12-10 13:14"), ("ended", "2026-12-10 00:00", "2026-12-10 00:00"), ("started", "2026-12-10", BAD),
    ("started", "2026-12-10 9:05", BAD), ("ended", "2026-12-10T13:14", BAD), ("ended", "2026-12-10 13:14:55", BAD), ("ended", "this afternoon", BAD),
    ("started", "2026-12-10 13:14 Eastern", BAD),
    # wait_minutes: a whole number, alone
    ("wait_minutes", "0", 0), ("wait_minutes", "415", 415), ("wait_minutes", "about 12", BAD), ("wait_minutes", "12 minutes", BAD),
    ("wait_minutes", "1.5", BAD), ("wait_minutes", "twelve", BAD),
    # pr, repairs
    ("pr", "none", []), ("repairs", "none", []), ("pr", "#7", [lv.ref("shop", 7)]), ("repairs", "#1,#2", [lv.ref("shop", 1), lv.ref("shop", 2)]),
    ("pr", "tools#12", [lv.ref("tools", 12)]), ("pr", "Acme/Shop#12", [lv.ref("Acme/Shop", 12)]),
    ("repairs", "https://github.com/acme/shop/pull/44", [lv.ref("acme/shop", 44)]),
    ("pr", "#3 ,  kit#4", [lv.ref("shop", 3), lv.ref("kit", 4)]),
    ("pr", "#0", BAD), ("pr", "#-1", BAD), ("pr", "#3 and #4", BAD), ("pr", "3", BAD), ("pr", "opened #3", BAD),
    ("pr", "pull request 3", BAD), ("repairs", "#x", BAD), ("pr", "https://example.com/acme/shop/pull/3", BAD), ("pr", "a/b/c#3", BAD),
    ("repairs", "none (nothing repaired)", BAD),
    # build_of: refs; `none` is not its form
    ("build_of", "#7, kit#8", [lv.ref("shop", 7), lv.ref("kit", 8)]), ("build_of", "none", BAD), ("build_of", "the pull request above", BAD),
    # merged: 7 to 40 hex characters, written in lower case
    ("merged", "77105ff", "77105ff"), ("merged", "ABCDEF0123", "abcdef0123"), ("merged", "a" * 40, "a" * 40), ("merged", "77105f", BAD),
    ("merged", "a" * 41, BAD), ("merged", "77105fg", BAD), ("merged", "77105ff (main)", BAD), ("merged", "yes", BAD),
    # caught: starts with a whole number
    ("caught", "0", 0), ("caught", "3 (frozen tests: a link, CI: a link)", 3), ("caught", "12 (outside review: a link)", 12), ("caught", "none", BAD),
    ("caught", "(frozen tests) 3", BAD), ("caught", "three", BAD),
    # release: a version, with or without a leading v
    ("release", "0.2.0", "0.2.0"), ("release", "v0.2.0", "0.2.0"), ("release", "v10.4.17", "10.4.17"), ("release", "the next one", BAD),
    ("release", "version 0.2.0", BAD),
    # session, prompt, spec: any text
    ("session", "2026-12-10 Anything At All: with, punctuation #3", "2026-12-10 Anything At All: with, punctuation #3"),
    ("prompt", "none", None), ("spec", "none", None), ("prompt", "engineering/prompts/2026-12-10/A Prompt.md", "engineering/prompts/2026-12-10/A Prompt.md"),
    ("spec", "Made Spec, parts 8 and 11", "Made Spec, parts 8 and 11"),
    # an absolute path is cut to its last part
    ("prompt", f"/Users/{lv.MARKS['prompt path']}/notes/prompts/A Prompt.md", "A Prompt.md"),
    ("spec", f"~/{lv.MARKS['prompt path']}/specs/Made Spec.md", "Made Spec.md"),
    ("prompt", f"C:\\Users\\{lv.MARKS['prompt path']}\\prompts\\A Prompt.md", "A Prompt.md"),
    ("spec", f"D:/{lv.MARKS['prompt path']}/specs/Made Spec.md", "Made Spec.md"),
]


@pytest.mark.parametrize("field, value, want", CASES, ids=[f"{field}: {value}"[:60] for field, value, _ in CASES])
def test_c8_55_each_field_in_its_form(tmp_path: Path, field: str, value: str, want: Any) -> None:
    got = result(tmp_path, field, value)
    assert got == want and type(got) is type(want)


def test_c8_55_a_model_in_brackets_after_a_name_is_unreadable(tmp_path: Path) -> None:
    line = one(tmp_path, model="Opus (claude-opus-5-5)")
    assert line["model"] == BAD and line["unreadable"] == ["model"]


def test_c8_55_a_claude_session_holding_an_id_and_a_folder_gives_the_id_alone(tmp_path: Path) -> None:
    folder = tmp_path / "records"
    lv.write_record(folder, "one.md", {"claude_session": f"{SID}, project folder -Users-{lv.MARKS['session folder']}-code-shop"})
    out = tmp_path / "records.jsonl"
    done = lv.done_ok(lv.run("records", "collect", "--from", folder, "--out", out))
    (line,) = lv.jsonl(out)
    assert line["claude_session"] == SID
    assert lv.marked(out.read_bytes(), done.raw_out, done.raw_err) == []
    assert b"project folder" not in out.read_bytes() and b"-Users-" not in out.read_bytes()


def test_c8_55_a_blank_build_of_is_null_and_build_of_none_is_unreadable(tmp_path: Path) -> None:
    blank = one(tmp_path, build_of="")
    assert blank["build_of"] is None and blank["unreadable"] == []
    absent = one(tmp_path)
    assert absent["build_of"] is None
    none = one(tmp_path, build_of="none")
    assert none["build_of"] == BAD and none["unreadable"] == ["build_of"]


def test_c8_55_a_blank_pr_is_null_and_none_is_the_empty_list(tmp_path: Path) -> None:
    line = one(tmp_path, pr="", repairs="none")
    assert line["pr"] is None and line["repairs"] == [] and line["unreadable"] == []


@pytest.mark.parametrize("repo, unreadable", [("", []), ("vault only", []), ("none", []), ("two words", ["repo"])])
def test_c8_55_a_bare_number_in_a_record_with_no_readable_repo_makes_the_field_unreadable(tmp_path: Path, repo: str, unreadable: list[str]) -> None:
    line = lv.read_one(tmp_path, {"repo": repo, "pr": "#3", "repairs": "kit#4, #5", "build_of": "acme/shop#6"})
    assert line["pr"] == BAD and line["repairs"] == BAD
    assert line["build_of"] == [lv.ref("acme/shop", 6)], "a ref that names its repo needs none from the record"
    assert line["unreadable"] == sorted(["pr", "repairs", *unreadable])


def test_c8_55_a_bare_number_takes_the_record_s_repo_as_given(tmp_path: Path) -> None:
    line = lv.read_one(tmp_path, {"repo": "poisson-labs/repairs", "pr": "#3, graph#4", "build_of": "#3"})
    assert line["pr"] == [lv.ref("poisson-labs/repairs", 3), lv.ref("graph", 4)]
    assert line["build_of"] == [lv.ref("poisson-labs/repairs", 3)]


def test_c8_55_started_and_ended_get_no_zone(tmp_path: Path) -> None:
    line = one(tmp_path, started="2026-12-10 13:14", ended="2026-12-10 23:59")
    assert (line["started"], line["ended"]) == ("2026-12-10 13:14", "2026-12-10 23:59")


# --- which files, in which order -----------------------------------------------------------------------------


def test_c8_55_one_line_per_record_in_the_text_order_of_the_paths(tmp_path: Path) -> None:
    folder = tmp_path / "records"
    for name in ("c.md", "b/x.md", "a.md", "b/a/deep.md", "B.md", "b-side.md", "sessions/2026-W49/old.md"):
        lv.write_record(folder, name, {"session": name})
    lv.write_record(folder, "notes.md", text="No front matter here.\n\nsession: not a record\n")
    lv.write_record(folder, "late.md", text="\n---\nsession: the first line is blank\n---\n")
    lv.write_record(folder, "README.md", text="# Running sessions\n\n```\n---\nsession: <exact title>\n---\n```\n")
    lv.write_record(folder, "d.txt", text=lv.front({"session": "not an .md file"}))
    lv.write_record(folder, "e.md.bak", text=lv.front({"session": "not an .md file"}))
    out = tmp_path / "records.jsonl"
    lv.done_ok(lv.run("records", "collect", "--from", folder, "--out", out))
    assert [line["session"] for line in lv.jsonl(out)] == ["B.md", "a.md", "b-side.md", "b/a/deep.md", "b/x.md", "c.md", "sessions/2026-W49/old.md"]


def test_c8_55_it_opens_no_file_a_prompt_or_spec_value_names(tmp_path: Path) -> None:
    folder = tmp_path / "records"
    prompt = tmp_path / "prompts" / "A Prompt.md"
    spec = folder / "specs" / "Made Spec.txt"
    inside = folder / "Inside Prompt.txt"
    for path in (prompt, spec, inside):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(lv.MARKS["message text"])
    lv.write_record(folder, "one.md", {"prompt": str(prompt), "spec": "specs/Made Spec.txt"})
    lv.write_record(folder, "two.md", {"prompt": "Inside Prompt.txt", "spec": str(spec)})
    out = tmp_path / "records.jsonl"
    with lv.opened() as seen:
        lv.clean(lv.done_ok(lv.run("records", "collect", "--from", folder, "--out", out), ), out)
    names = {Path(path).name for path in seen}
    assert {"one.md", "two.md"} <= names
    assert names & {"A Prompt.md", "Made Spec.txt", "Inside Prompt.txt"} == set()
    lines = lv.jsonl(out)
    assert [(line["prompt"], line["spec"]) for line in lines] == [("A Prompt.md", "specs/Made Spec.txt"), ("Inside Prompt.txt", "Made Spec.txt")]


def test_c8_55_it_reads_no_account_and_no_branch(tmp_path: Path) -> None:
    folder = tmp_path / "records"
    lv.write_record(folder, "one.md", [("account", lv.MARKS["account"]), ("branch", lv.MARKS["branch"]), ("kind", "fix")])
    out = tmp_path / "records.jsonl"
    done = lv.clean(lv.done_ok(lv.run("records", "collect", "--from", folder, "--out", out)), out)
    (line,) = lv.jsonl(out)
    assert "account" not in line and "branch" not in line and line["kind"] == "fix"
    assert "account" not in done.out and "branch" not in done.out


# --- what is printed -------------------------------------------------------------------------------------------


def printed_case(folder: Path, bad: dict[str, int], records: int) -> None:
    """`records` records, of which the first `bad[field]` have `field` unreadable."""
    wrong = {"model": "Opus (claude-opus-5-5)", "kind": "building", "pr": "the third", "caught": "none", "build_of": "none", "merged": "yes", "wait_minutes": "a while"}
    for n in range(records):
        lv.write_record(folder, f"record-{n:02d}.md", {"repo": "shop", "session": f"record {n}", **{field: wrong[field] for field, count in bad.items() if n < count}})


@pytest.mark.parametrize("bad, records", [
    ({"model": 5, "kind": 7, "pr": 3, "caught": 11, "build_of": 2}, 13),
    ({"model": 9, "merged": 6, "wait_minutes": 4}, 17),
])
def test_c8_55_the_printed_counts_match_and_no_value_is_printed(tmp_path: Path, bad: dict[str, int], records: int) -> None:
    folder = tmp_path / "records"
    printed_case(folder, bad, records)
    out = tmp_path / "records.jsonl"
    done = lv.clean(lv.done_ok(lv.run("records", "collect", "--from", folder, "--out", out)), out)
    lines = lv.jsonl(out)
    assert len(lines) == records
    counted = {field: sum(1 for line in lines if field in line["unreadable"]) for field in lv.RECORD_FIELDS}
    assert {field: count for field, count in counted.items() if count} == bad
    numbers = r.whole_numbers(done.out)
    assert records in numbers, "the count of records is printed"
    for field, count in bad.items():
        assert field in done.out, f"the field {field} is named"
        assert count in numbers, f"the count of records with {field} unreadable is printed"
    for value in ("Opus", "claude-opus-5-5", "building", "the third", "a while", "record 3", "shop"):
        assert value not in done.out and value not in done.err, f"a field's value was printed: {value}"
