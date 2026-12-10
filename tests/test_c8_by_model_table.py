"""The by-model table and document: the two opening sentences, comparisons only within a task
type, nothing that names a person, exactly the stated keys; and the results file never reads
the sessions or records files (C8.57)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

import repairs_action as a
import repairs_hub as hubs
import repairs_local as lv
import repairs_report as r
import repairs_world as w

PERSON_WORDS = ("author", "committer", "reviewer", "account", "user", "person", "developer", "engineer", "email", "login")


def mixed(tmp_path: Path, *, by_log: bool = True) -> lv.Case:
    made = lv.Case(tmp_path, repo=f"{lv.MARKS['owner']}/shop")
    made.group("build", lv.OPUS, 5, 23)
    made.group("build", lv.SONNET, 2, 17, young=3)
    made.group("tests", lv.OPUS, 0, 9)
    made.group("tests", lv.HAIKU, 1, 11)
    made.group("docs", lv.SONNET, 0, 0, young=4)
    if by_log:
        made.group("unknown", lv.HAIKU, 1, 6, how="log")
    made.land(pr=True)  # one landing no session names
    return made


# --- the sentences ---------------------------------------------------------------------------------------------


def test_c8_57_every_table_opens_with_the_observational_sentence(tmp_path: Path) -> None:
    for made in (mixed(tmp_path), mixed(tmp_path, by_log=False), lv.Case(tmp_path)):
        if not made.specs():
            made.land(pr=False)
        assert made.table().startswith(lv.FIRST)


def test_c8_57_the_second_sentence_follows_when_a_row_has_a_by_log_landing(tmp_path: Path) -> None:
    made = mixed(tmp_path)
    assert any(row["by_log"] for row in made.by_model()["rows"])
    text = made.table()
    assert text.startswith(lv.FIRST)
    rest = text[len(lv.FIRST):].lstrip()
    assert rest.startswith(lv.SECOND), "the table opens with the two sentences, in this order"
    assert text.count(lv.FIRST) == 1 and text.count(lv.SECOND) == 1


def test_c8_57_the_second_sentence_is_absent_when_no_row_has_a_by_log_landing(tmp_path: Path) -> None:
    made = mixed(tmp_path, by_log=False)
    assert not any(row["by_log"] for row in made.by_model()["rows"])
    text = made.table()
    assert lv.SECOND not in text and "only looked at it" not in text


def test_c8_57_a_log_that_joins_only_an_unattributed_landing_does_not_bring_the_second_sentence(tmp_path: Path) -> None:
    made = mixed(tmp_path, by_log=False)
    extra = made.land()
    for n in (1, 2):  # two logs link it: several sessions, so it is in no row
        made.log(lv.sid(n), models={lv.OPUS: (1, 9, 0, 0)}, pulls=[lv.ref(made.repo, extra["pr"])])
    doc = made.by_model()
    assert lv.reasons(doc)["several_sessions"] == 1 and not any(row["by_log"] for row in doc["rows"])
    assert lv.SECOND not in made.table()


def test_c8_57_one_by_log_landing_is_enough(tmp_path: Path) -> None:
    made = mixed(tmp_path, by_log=False)
    extra = made.land()
    made.log(lv.sid(1), models={lv.OPUS: (1, 9, 0, 0)}, pulls=[lv.ref(made.repo, extra["pr"])])
    assert lv.row_of(made.by_model(), "unknown", lv.OPUS)["by_log"] == 1
    assert lv.SECOND in made.table()


# --- the table ---------------------------------------------------------------------------------------------------


def test_c8_57_the_table_names_models_task_types_and_the_repo_without_its_owner(tmp_path: Path) -> None:
    text = mixed(tmp_path).table()
    for word in (lv.OPUS, lv.SONNET, lv.HAIKU, "build", "tests", "docs", "unknown", "shop"):
        assert word in text, word
    assert lv.MARKS["owner"] not in text.lower()


def test_c8_57_the_table_holds_each_row_s_counts_and_no_matured_landing_where_a_row_has_none(tmp_path: Path) -> None:
    made = mixed(tmp_path)
    text = made.table()
    numbers = r.whole_numbers(text)
    for count in (23, 5, 17, 2, 20, 9, 11, 6):
        assert count in numbers, count
    assert text.count(lv.NO_MATURED) == 1, "one row, docs, has no matured landing"
    for word in ("too small to tell", "no significant difference"):
        assert word in text or word not in {item["word"] for item in made.by_model()["comparisons"]}


def test_c8_57_every_word_of_the_document_s_comparisons_is_in_the_table(tmp_path: Path) -> None:
    groups = {"build": {lv.OPUS: (0, 30), lv.SONNET: (20, 30)}, "fix": {lv.OPUS: (20, 20), lv.SONNET: (20, 20)}, "tests": {lv.OPUS: (4, 20), lv.SONNET: (1, 20)}}
    made = lv.pairs_case(tmp_path, groups)
    words = [item["word"] for item in made.by_model()["comparisons"]]
    assert words == [row["word"] for row in lv.expected_pairs(groups)] == ["higher", "no significant difference", "too small to tell"]
    text = made.table()
    for word in words:
        assert word in text
    assert "no significant change" not in text
    assert lv.NO_MATURED not in text


def test_c8_57_with_out_the_document_is_written_and_nothing_is_printed(tmp_path: Path) -> None:
    made = mixed(tmp_path)
    out = made.folder / "by-model.json"
    done = lv.done_ok(lv.run("by-model", *made.args(), "--out", out))
    assert done.raw_out == b"" and out.exists()
    assert lv.document(out)["schema"] == lv.BY_MODEL_SCHEMA
    before = lv.names_of(made.folder)
    plain = lv.done_ok(lv.run("by-model", *made.args()))
    assert plain.out.startswith(lv.FIRST)
    assert lv.names_of(made.folder) == before, "without --out no file is written"


# --- no person ------------------------------------------------------------------------------------------------------


def keys_of(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {key for item in value.values() for key in keys_of(item)}
    if isinstance(value, list):
        return {key for item in value for key in keys_of(item)}
    return set()


def test_c8_57_no_column_key_or_row_names_a_person(tmp_path: Path) -> None:
    made = mixed(tmp_path)
    for session in made.sessions + made.records:
        session.setdefault("session", None)
    made.records[0].update(session="2026-12-10 QXSESSIONTITLE", prompt="QXPROMPTTEXT.md", spec="QXSPECTEXT.md", claude_session=lv.sid(4242))
    doc = made.by_model()
    text = made.table()
    allowed = {*lv.BY_MODEL_KEYS, *lv.ROW_KEYS, *lv.UNATTRIBUTED_KEYS, *lv.PAIR_KEYS, *lv.REASONS, *r.RATE_KEYS, "hi", "lo", "level", "poisson-repairs", "poisson-graph", "poisson-prove"}
    assert keys_of(doc) <= allowed, keys_of(doc) - allowed
    held = json.dumps(doc).lower()
    for word in ("qxsessiontitle", "qxprompttext", "qxspectext", lv.sid(4242), lv.MARKS["owner"]):
        assert word not in held and word not in text.lower(), word
    for session in made.sessions:
        assert session["session"] not in held and session["session"] not in text
    lowered = text[len(lv.FIRST):].replace(lv.SECOND, "").lower()
    for word in PERSON_WORDS:
        assert not re.search(rf"\b{word}s?\b", lowered), f"the table has a word for a person: {word}"
    assert {row["kind"] for row in doc["rows"]} <= {*lv.KINDS, "unknown"}
    assert all(re.fullmatch(r"[a-z0-9][a-z0-9._-]*", row["model"]) for row in doc["rows"])


# --- the document's keys ----------------------------------------------------------------------------------------------


def test_c8_57_the_document_has_exactly_the_stated_keys(tmp_path: Path) -> None:
    made = mixed(tmp_path)
    doc = made.by_model()
    assert tuple(sorted(doc)) == lv.BY_MODEL_KEYS
    assert doc["schema"] == lv.BY_MODEL_SCHEMA
    assert doc["repo"] == "shop" and doc["branch"] == "main" and doc["window_days"] == 30
    built = made.built()
    assert doc["head"] == built.head == built.landings[-1].id
    assert doc["as_of"] == r.stamp(max(one.at for one in built.landings))
    import importlib.metadata as metadata

    import poisson_repairs

    assert doc["versions"] == {
        "poisson-repairs": poisson_repairs.__version__, "poisson-graph": metadata.version("poisson-graph"), "poisson-prove": metadata.version("poisson-prove"),
    }
    assert doc["rows"] and doc["comparisons"]
    for row in doc["rows"]:
        assert tuple(sorted(row)) == lv.ROW_KEYS
        assert row["rate"] is None or tuple(sorted(row["rate"])) == r.RATE_KEYS
        for key in ("landings", "matured", "repaired_in_window", "by_record", "by_log"):
            assert type(row[key]) is int
    assert tuple(sorted(doc["unattributed"])) == lv.UNATTRIBUTED_KEYS
    lv.reasons(doc)
    for item in doc["comparisons"]:
        assert tuple(sorted(item)) == lv.PAIR_KEYS and tuple(sorted(item["difference"])) == ("hi", "level", "lo")
        assert item["word"] in lv.WORDS


def test_c8_57_rows_are_sorted_by_task_type_then_model(tmp_path: Path) -> None:
    doc = mixed(tmp_path).by_model()
    order = [(row["kind"], row["model"]) for row in doc["rows"]]
    assert order == sorted(order) == [
        ("build", lv.OPUS), ("build", lv.SONNET), ("docs", lv.SONNET), ("tests", lv.HAIKU), ("tests", lv.OPUS), ("unknown", lv.HAIKU),
    ]


def test_c8_57_a_rate_is_the_results_file_s_and_null_with_no_matured_landing(tmp_path: Path) -> None:
    doc = mixed(tmp_path).by_model()
    assert lv.row_of(doc, "build", lv.OPUS)["rate"] == r.rate(5, 23)
    assert lv.row_of(doc, "build", lv.SONNET)["rate"] == r.rate(2, 17)
    assert lv.row_of(doc, "tests", lv.OPUS)["rate"] == r.rate(0, 9)
    assert lv.row_of(doc, "docs", lv.SONNET)["rate"] is None and lv.row_of(doc, "docs", lv.SONNET)["matured"] == 0
    assert "rate" not in doc["unattributed"]


@pytest.mark.parametrize("window", [7, 30, 45])
def test_c8_57_window_days_is_the_option_s_and_30_without_it(tmp_path: Path, window: int) -> None:
    made = lv.Case(tmp_path, window=window)
    made.group("build", lv.OPUS, 2, 8, late=3, young=2)
    doc = made.by_model()
    assert doc["window_days"] == window and type(doc["window_days"]) is int
    assert lv.counts(lv.row_of(doc, "build", lv.OPUS)) == (10, 8, 2)


def test_c8_57_the_sessions_and_records_files_default_to_the_two_under_the_home_folder(tmp_path: Path) -> None:
    made = mixed(tmp_path)
    landings, sessions, records = made.write()
    home = tmp_path / "home"
    (home / ".poisson" / "repairs").mkdir(parents=True)
    (home / ".poisson" / "repairs" / "sessions.jsonl").write_bytes(sessions.read_bytes())
    (home / ".poisson" / "repairs" / "records.jsonl").write_bytes(records.read_bytes())
    out = tmp_path / "defaults.json"
    lv.done_ok(lv.run("by-model", "--landings", landings, "--out", out, env={"HOME": str(home), "USERPROFILE": str(home)}))
    assert lv.document(out) == made.by_model()


# --- only within one task type -----------------------------------------------------------------------------------------


def test_c8_57_two_models_are_compared_only_within_one_task_type(tmp_path: Path) -> None:
    made = lv.pairs_case(tmp_path, {
        "build": {lv.OPUS: (3, 20), lv.SONNET: (9, 20), lv.HAIKU: (5, 20)}, "tests": {lv.OPUS: (1, 12)}, "fix": {lv.SONNET: (2, 15)},
        "docs": {lv.OPUS: (0, 10), lv.HAIKU: (4, 10)},
    })
    got = [(item["kind"], item["a"], item["b"]) for item in made.by_model()["comparisons"]]
    assert got == [("build", lv.HAIKU, lv.OPUS), ("build", lv.HAIKU, lv.SONNET), ("build", lv.OPUS, lv.SONNET), ("docs", lv.HAIKU, lv.OPUS)]


def test_c8_57_one_model_in_each_of_two_task_types_gives_no_comparison(tmp_path: Path) -> None:
    made = lv.pairs_case(tmp_path, {"build": {lv.OPUS: (3, 20)}, "tests": {lv.SONNET: (9, 20)}, "fix": {lv.OPUS: (1, 9)}})
    assert made.by_model()["comparisons"] == []


# --- the results file never reads them -----------------------------------------------------------------------------------


def test_c8_57_append_and_the_result_document_never_read_the_sessions_or_records_files(tmp_path: Path) -> None:
    repo, _ = a.world(tmp_path)
    home = tmp_path / "home"
    folder = home / ".poisson" / "repairs"
    folder.mkdir(parents=True)
    lv.write_lines(folder / "sessions.jsonl", [lv.session_line(lv.sid(1), models={"qxmodel-in-sessions": (1, 2, 3, 4)}, pulls=[lv.ref("acme/shop", 1)])])
    lv.write_lines(folder / "records.jsonl", [lv.record_line(kind="build", model="qxmodel-in-records", build_of=[lv.ref("shop", 1)])])
    guard = lv.NO_LOCAL_FILES
    results = tmp_path / "results.jsonl"
    with hubs.Hub() as hub:
        a.serve(hub, repo.first_parent())
        env = {**a.env_for(hub), "HOME": str(home)}
        runs = [
            w.fresh_command("append", "--to", f"file:{results}", cwd=repo.root, report=tmp_path / "seen-0.json", preamble=guard, env=env),
            w.fresh_command("report", "--json", cwd=repo.root, report=tmp_path / "seen-1.json", preamble=guard, env=env),
            w.fresh_command("report", cwd=repo.root, report=tmp_path / "seen-2.json", preamble=guard, env=env),
        ]
    for done, seen in runs:
        assert done.code == 0 and seen["code"] == 0, done.err
        for blob in (done.out, done.err):
            assert "qxmodel" not in blob and lv.sid(1) not in blob
        for name in ("poisson_repairs.sessions", "poisson_repairs.records", "poisson_repairs.bymodel", "poisson_repairs.cost"):
            assert not [loaded for loaded in seen["all"] if loaded == name or loaded.startswith(name + ".")], name
    line = results.read_text(encoding="ascii")
    assert "qxmodel" not in line and "model" not in json.loads(line) and lv.sid(1) not in line
    assert not {"sessions", "records", "model", "models", "by_model", "cost", "usd"} & keys_of(json.loads(line))


def test_c8_57_the_guard_does_stop_a_read_of_either_file(tmp_path: Path) -> None:
    guard = lv.NO_LOCAL_FILES
    for name in ("sessions.jsonl", "records.jsonl"):
        (tmp_path / name).write_text("{}\n")
        code = "import sys\n" + guard + f"open({str(tmp_path / name)!r}).read()\n"
        done = w.subprocess.run([w.sys.executable, "-I", "-c", code], capture_output=True, text=True, check=False)
        assert done.returncode != 0 and "must not be read" in done.stderr
    fine = w.subprocess.run([w.sys.executable, "-I", "-c", "import sys\n" + guard + f"open({str(tmp_path / 'other.txt')!r}, 'w').write('x')\n"], capture_output=True, text=True, check=False)
    assert fine.returncode == 0, fine.stderr
