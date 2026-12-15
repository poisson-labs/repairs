"""A file of the wrong kind, a private document that cannot be read, and a file that is not
there or cannot be opened: each is refused with its own reason, naming the option and no path
(C8.127)."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any, Callable

import pytest

import repairs_dashboard as db
import repairs_fixture as fixture
import repairs_world as w

LANDINGS = {"format": "poisson-graph.landings/1", "repo": "acme/shop", "branch": "main", "head": None, "known": {}, "skipped_files": 0, "releases": [], "landings": []}
COLLECT = {"schema": "poisson-repairs.collect/1", **{key: 0 for key in w.LINE_KEYS if key != "schema"}, "repo": "acme/shop", "branch": "main", "github": "read", "head": db.ident(0)}
SESSIONS = {"schema": "poisson-repairs.sessions/1", "session": "00000000-0000-4000-8000-000000000001", "models": {}}
RECORDS = {"schema": "poisson-repairs.records/1", "kind": "build"}
CANDIDATE = {"schema": "poisson-repairs.candidate/1", "from": db.ident(1), "to": db.ident(0)}

OTHER_KINDS: dict[str, dict[str, Any]] = {
    "a landings document": LANDINGS,
    "a collect line": COLLECT,
    "a by-model document": db.by_model(),
    "a by-model document with no landing": db.empty_by_model(),
    "a cost document": db.cost(),
    "a sessions line": SESSIONS,
    "a records line": RECORDS,
    "a candidate line": CANDIDATE,
    "a newer by-model document": db.by_model(schema="poisson-repairs.by-model/2"),
    "a document of a later poisson-graph format": {"format": "poisson-graph.landings/2"},
    "an object of another poisson-graph schema": {"schema": "poisson-graph.change/1"},
    "an object of a poisson-repairs schema not yet made": {"schema": "poisson-repairs.later/1"},
}
FORMS: dict[str, Callable[[dict[str, Any]], bytes]] = {
    "one line": lambda doc: db.blob(doc),
    "one line, no final newline": lambda doc: db.blob(doc, newline=False),
    "several lines": lambda doc: db.blob(doc, indent=2),
    "several lines, no final newline": lambda doc: db.blob(doc, indent=2, newline=False),
    "windows line ends": lambda doc: db.blob(doc, indent=1).replace(b"\n", b"\r\n"),
    "blank lines around it": lambda doc: b"\n\n" + db.blob(doc) + b"\n",
}


# --- given to --from ------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("form", sorted(FORMS))
@pytest.mark.parametrize("case", sorted(OTHER_KINDS))
def test_c8_127_a_document_of_another_kind_given_as_the_results_file_is_refused_as_kind(tmp_path: Path, case: str, form: str) -> None:
    data = FORMS[form](OTHER_KINDS[case])
    for more in ({}, {"repo": "acme/shop", "branch": "main"}):
        assert db.refusal(lambda: db.load(data, **more)) == ("kind", db.KIND["--from"])
    made = db.Files(tmp_path, data)
    assert db.refusal(made.write) == ("kind", db.KIND["--from"])
    assert not made.out.exists()


@pytest.mark.parametrize("name", ("c8_landings_offline.json", "c8_landings_github.json"))
def test_c8_127_a_landings_document_as_it_is_written_is_refused_as_kind(name: str) -> None:
    from poisson_graph import defects

    data = (fixture.FIXTURES / name).read_bytes()
    document = defects.from_json(data.decode("ascii").rstrip("\n"))
    written = defects.to_json(document)
    assert not written.endswith("\n") and "\n" not in written, "the landings document is one line with no newline at its end"
    assert json.loads(written)["format"] == "poisson-graph.landings/1" and "schema" not in json.loads(written)
    for text in (written, written + "\n", written.encode("ascii")):
        assert db.refusal(lambda: db.load(text)) == ("kind", db.KIND["--from"])


@pytest.mark.parametrize("case", sorted(OTHER_KINDS))
@pytest.mark.parametrize("place", (1, 2, 3))
def test_c8_127_a_line_of_another_kind_among_results_lines_is_refused_as_kind(case: str, place: int) -> None:
    lines: list[Any] = [db.line(0), db.line(1), db.line(2)]
    lines[place - 1] = OTHER_KINDS[case]
    assert db.refusal(lambda: db.load(lines)) == ("kind", db.KIND["--from"])
    assert db.refusal(lambda: db.load(lines, repo="acme/shop", branch="main")) == ("kind", db.KIND["--from"])


def test_c8_127_an_earlier_bad_line_decides_before_a_line_of_another_kind() -> None:
    assert db.refusal(lambda: db.load(db.text(["not json", SESSIONS]))) == ("results", db.BAD_LINE.format(n=1))
    assert db.refusal(lambda: db.load(db.text([SESSIONS, "not json"]))) == ("kind", db.KIND["--from"])
    assert db.refusal(lambda: db.load(db.text([db.line(0, schema="poisson-repairs.result/2"), SESSIONS]))) == ("newer_results", db.NEWER_LINE.format(n=1))


def test_c8_127_a_results_file_of_one_line_is_not_taken_for_another_kind() -> None:
    for data in (db.text([db.line(0)]), db.text([db.rich(0)])):
        assert len(db.load(data).lines) == 1
    assert db.refusal(lambda: db.load(db.text([db.line(0)])[:-1])) == ("results", db.NO_NEWLINE)
    assert db.refusal(lambda: db.load(db.blob(db.line(0), indent=2))) == ("results", db.BAD_LINE.format(n=1))


# --- given to --private and --cost ------------------------------------------------------------------------------------------

NOT_BY_MODEL = {name: doc for name, doc in OTHER_KINDS.items() if "by-model" not in name} | {"a results line": db.line(0), "a rich results line": db.rich(0)}
NOT_COST = {name: doc for name, doc in OTHER_KINDS.items() if name != "a cost document"} | {"a results line": db.line(0), "a newer results line": db.line(0, schema="poisson-repairs.result/2")}


@pytest.mark.parametrize("form", ("one line", "one line, no final newline", "several lines"))
@pytest.mark.parametrize("kind, case", [("by-model", case) for case in sorted(NOT_BY_MODEL)] + [("cost", case) for case in sorted(NOT_COST)])
def test_c8_127_a_document_of_another_kind_given_as_a_private_document_is_refused_as_kind(tmp_path: Path, kind: str, case: str, form: str) -> None:
    data = FORMS[form]((NOT_BY_MODEL if kind == "by-model" else NOT_COST)[case])
    option = db.OPTION[kind]
    assert db.refusal(lambda: db.private(data, kind)) == ("kind", db.KIND[option])
    made = db.Files(tmp_path, **{"by_model" if kind == "by-model" else "cost": data})
    assert db.refusal(made.write) == ("kind", db.KIND[option])
    assert not made.out.exists()


def test_c8_127_the_two_private_documents_given_the_wrong_way_round_are_each_refused(tmp_path: Path) -> None:
    made = db.Files(tmp_path, by_model=db.cost(), cost=db.by_model())
    assert db.refusal(made.write) == ("kind", db.KIND["--private"]), "--private is read before --cost"
    made = db.Files(tmp_path / "second", by_model=db.by_model(), cost=db.by_model())
    assert db.refusal(made.write) == ("kind", db.KIND["--cost"])


@pytest.mark.parametrize("kind", ("by-model", "cost"))
@pytest.mark.parametrize("number", (2, 3, 12))
def test_c8_127_a_newer_private_document_is_refused_as_newer(tmp_path: Path, kind: str, number: int) -> None:
    option = db.OPTION[kind]
    sentence = db.NEWER_PRIVATE.format(option=option)
    schema = f"poisson-repairs.{kind}/{number}"
    whole = (db.by_model if kind == "by-model" else db.cost)(schema=schema)
    for document in (whole, {"schema": schema}, {"schema": schema, "repo": 5, "rows": "later"}):
        assert db.refusal(lambda: db.private(document, kind)) == ("newer_private", sentence)
    made = db.Files(tmp_path, **{"by_model" if kind == "by-model" else "cost": whole})
    assert db.refusal(made.write) == ("newer_private", sentence)


def doc_of(kind: str) -> dict[str, Any]:
    return db.by_model() if kind == "by-model" else db.cost()


UNPARSED: dict[str, Callable[[bytes], bytes]] = {
    "not json": lambda data: b"rates go here\n",
    "cut short": lambda data: data[: len(data) // 2],
    "no byte": lambda data: b"",
    "a list": lambda data: b"[" + data.rstrip(b"\n") + b"]\n",
    "two objects on two lines": lambda data: data + data,
    "a number": lambda data: b"7\n",
    "null": lambda data: b"null\n",
    "not utf-8": lambda data: data.replace(b'"shop"', b'"sh\xffp"'),
    "utf-16": lambda data: data.decode("ascii").encode("utf-16"),
    "holds NaN": lambda data: data.replace(b'"repo"', b'"note": NaN, "repo"'),
    "holds Infinity": lambda data: data.replace(b'"repo"', b'"note": Infinity, "repo"'),
    "holds -Infinity": lambda data: data.replace(b'"repo"', b'"note": [-Infinity], "repo"'),
    "a key twice at the top": lambda data: data.replace(b'"repo"', b'"repo": "shop", "repo"'),
    "a key twice inside": lambda data: data.replace(b'"repo"', b'"note": {"a": 1, "a": 1}, "repo"'),
}


@pytest.mark.parametrize("kind", ("by-model", "cost"))
@pytest.mark.parametrize("case", sorted(UNPARSED))
def test_c8_127_a_private_document_that_is_not_one_json_object_is_refused_as_private(tmp_path: Path, kind: str, case: str) -> None:
    data = UNPARSED[case](db.blob(doc_of(kind)))
    sentence = db.PRIVATE.format(option=db.OPTION[kind])
    assert db.refusal(lambda: db.private(data, kind)) == ("private", sentence)
    made = db.Files(tmp_path, **{"by_model" if kind == "by-model" else "cost": data})
    assert db.refusal(made.write) == ("private", sentence)
    assert not made.out.exists()


BY_MODEL_PATHS = (
    "schema", "repo", "branch", "head", "as_of", "window_days", "versions", "rows", "unattributed", "comparisons",
    "versions.poisson-repairs", "versions.poisson-graph", "versions.poisson-prove",
    *(f"rows.0.{key}" for key in ("kind", "model", "landings", "matured", "repaired_in_window", "rate", "by_record", "by_log")),
    "rows.1.model", "rows.0.rate.k", "rows.0.rate.method",
    "unattributed.landings", "unattributed.matured", "unattributed.repaired_in_window", "unattributed.reasons",
    *(f"comparisons.0.{key}" for key in ("kind", "a", "b", "p", "p_holm", "difference", "smallest_difference", "word")),
    "comparisons.0.difference.lo", "comparisons.0.difference.hi", "comparisons.0.difference.level",
)
COST_PATHS = (
    "schema", "repo", "prices", "releases", "unreleased_landings",
    *(f"releases.0.{key}" for key in ("tag", "usd", "at_least", "sessions", "by_cost_record", "by_price_table", "partly_priced", "unpriced", "also_elsewhere")),
    "releases.1.tag",
)


@pytest.mark.parametrize("kind, path", [("by-model", path) for path in BY_MODEL_PATHS] + [("cost", path) for path in COST_PATHS])
def test_c8_127_a_private_document_missing_a_key_is_refused_as_private(kind: str, path: str) -> None:
    document = db.drop(doc_of(kind), path)
    assert db.refusal(lambda: db.private(document, kind)) == ("private", db.PRIVATE.format(option=db.OPTION[kind]))


def test_c8_127_the_missing_key_cases_name_every_key_of_the_two_documents() -> None:
    assert sorted(path for path in BY_MODEL_PATHS if "." not in path) == sorted(db.by_model())
    assert sorted(path for path in COST_PATHS if "." not in path) == sorted(db.cost())
    assert sorted(path.split(".")[2] for path in BY_MODEL_PATHS if path.startswith("rows.0.") and path.count(".") == 2) == sorted(db.by_model()["rows"][0])
    assert sorted(path.split(".")[2] for path in BY_MODEL_PATHS if path.startswith("comparisons.0.") and path.count(".") == 2) == sorted(db.by_model()["comparisons"][0])
    assert sorted(path.split(".")[2] for path in COST_PATHS if path.startswith("releases.0.")) == sorted(db.cost()["releases"][0])


BY_MODEL_WRONG: tuple[tuple[str, Any], ...] = (
    ("repo", "acme/shop"), ("repo", ""), ("repo", "sh op"), ("repo", 5), ("repo", None), ("repo", "shöp"),
    ("branch", "two words"), ("branch", ""), ("branch", None), ("branch", "main\r"),
    ("head", "abc"), ("head", db.ident(0).upper()), ("head", 5),
    ("as_of", "2026-11-01T12:00:00+00:00"), ("as_of", "2026-11-01T12:00:00.1234567Z"), ("as_of", "2026-11-01"), ("as_of", 5),
    ("window_days", True), ("window_days", -1), ("window_days", 30.0), ("window_days", "30"), ("window_days", None),
    ("versions", None), ("versions.poisson-prove", "0.7 .0"), ("versions.poisson-graph", 2),
    ("rows", None), ("rows", {}), ("rows.0", None),
    ("rows.0.kind", "Build"), ("rows.0.kind", "design"), ("rows.0.kind", ""), ("rows.0.kind", None), ("rows.0.kind", "build "),
    ("rows.0.model", "Claude-Opus-5-5"), ("rows.0.model", "claude opus"), ("rows.0.model", "-opus"), ("rows.0.model", ""), ("rows.0.model", None), ("rows.0.model", "claude/opus"),
    ("rows.0.landings", True), ("rows.0.landings", -1), ("rows.0.matured", 30.0), ("rows.0.repaired_in_window", "4"), ("rows.0.by_record", None), ("rows.0.by_log", -1), ("rows.0.by_log", False),
    ("rows.0.rate", 0.1), ("rows.0.rate.share", 1.5), ("rows.0.rate.method", "normal"), ("rows.0.rate.k", 31), ("rows.0.rate.n", 0), ("rows.0.rate.level", 95),
    ("unattributed", None), ("unattributed.landings", True), ("unattributed.matured", -1), ("unattributed.repaired_in_window", 1.0),
    ("unattributed.reasons", None), ("unattributed.reasons", []), ("unattributed.reasons.no_session", -1), ("unattributed.reasons.no_session", True), ("unattributed.reasons.no_session", 13.0),
    ("unattributed.reasons.no_reason", 1), ("unattributed.reasons.No_session", 1), ("unattributed.reasons.other", 0),
    ("comparisons", None), ("comparisons", {}), ("comparisons.0", None),
    ("comparisons.0.kind", "design"), ("comparisons.0.a", "Opus"), ("comparisons.0.b", ""), ("comparisons.0.b", None),
    ("comparisons.0.p", 1.5), ("comparisons.0.p", None), ("comparisons.0.p", True), ("comparisons.0.p_holm", -0.1), ("comparisons.0.p_holm", None), ("comparisons.0.p_holm", "0.5"),
    ("comparisons.0.difference", None), ("comparisons.0.difference", [-0.1, 0.1]), ("comparisons.0.difference.lo", -1.5), ("comparisons.0.difference.hi", 1.5), ("comparisons.0.difference.level", 95),
    ("comparisons.0.smallest_difference", 1.5), ("comparisons.0.smallest_difference", -0.1), ("comparisons.0.smallest_difference", "0.1"), ("comparisons.0.smallest_difference", True),
    ("comparisons.0.word", "no significant change"), ("comparisons.0.word", "better"), ("comparisons.0.word", "Lower"), ("comparisons.0.word", None), ("comparisons.0.word", "too small"),
)
COST_WRONG: tuple[tuple[str, Any], ...] = (
    ("repo", "acme/shop"), ("repo", ""), ("repo", 5), ("repo", "sh op"),
    ("prices", "net"), ("prices", "List"), ("prices", None), ("prices", 1),
    ("releases", None), ("releases", {}), ("releases.0", "v0.1.0"),
    ("releases.0.tag", "v 1"), ("releases.0.tag", ""), ("releases.0.tag", None), ("releases.0.tag", "v1\r"),
    ("releases.0.usd", -1), ("releases.0.usd", "12.50"), ("releases.0.usd", True), ("releases.0.usd", -0.01),
    ("releases.0.at_least", 1), ("releases.0.at_least", None), ("releases.0.at_least", "no"),
    ("releases.0.sessions", True), ("releases.0.sessions", -1), ("releases.0.sessions", 2.0), ("releases.0.by_cost_record", None), ("releases.0.by_price_table", -1),
    ("releases.0.partly_priced", "0"), ("releases.0.unpriced", True), ("releases.0.also_elsewhere", 1.5),
    ("unreleased_landings", -1), ("unreleased_landings", True), ("unreleased_landings", None), ("unreleased_landings", 4.0),
)


@pytest.mark.parametrize(
    "kind, path, value",
    [("by-model", path, value) for path, value in BY_MODEL_WRONG] + [("cost", path, value) for path, value in COST_WRONG],
    ids=[f"{kind} {path}={value!r}"[:70] for kind, rows in (("by-model", BY_MODEL_WRONG), ("cost", COST_WRONG)) for path, value in rows],
)
def test_c8_127_a_private_document_with_a_value_of_the_wrong_type_range_or_form_is_refused_as_private(kind: str, path: str, value: Any) -> None:
    document = db.put(doc_of(kind), path, value)
    assert db.refusal(lambda: db.private(document, kind)) == ("private", db.PRIVATE.format(option=db.OPTION[kind]))


ACROSS: dict[str, tuple[str, Callable[[], dict[str, Any]]]] = {
    "usd null with one session": ("cost", lambda: db.cost(releases=[db.release("v0.1.0", None, sessions=1)])),
    "usd null with three sessions, all unpriced": ("cost", lambda: db.cost(releases=[db.release("v0.1.0", None, sessions=3, unpriced=3)])),
    "usd 0.0 with no session": ("cost", lambda: db.cost(releases=[db.release("v0.1.0", 0.0, sessions=0)])),
    "usd 12.5 with no session": ("cost", lambda: db.cost(releases=[db.release("v0.1.0", 1.0), db.release("v0.2.0", 12.5, sessions=0)])),
    "head null with a row": ("by-model", lambda: db.by_model(head=None, as_of=None)),
    "head null with no row and an unattributed landing": ("by-model", lambda: db.put(db.empty_by_model(), "unattributed.landings", 1)),
    "head null with no row and an unattributed matured landing": ("by-model", lambda: db.put(db.empty_by_model(), "unattributed.matured", 1)),
    "head null with an as_of": ("by-model", lambda: db.empty_by_model(as_of=db.stamp(db.BASE))),
    "as_of null with a head": ("by-model", lambda: db.empty_by_model(head=db.ident(0))),
    "as_of null with a head and rows": ("by-model", lambda: db.by_model(as_of=None)),
    "no schema, by-model": ("by-model", lambda: db.drop(db.by_model(), "schema")),
    "no schema, cost": ("cost", lambda: db.drop(db.cost(), "schema")),
}


@pytest.mark.parametrize("case", sorted(ACROSS))
def test_c8_127_a_private_document_that_breaks_a_check_across_its_keys_is_refused_as_private(case: str) -> None:
    kind, make = ACROSS[case]
    assert db.refusal(lambda: db.private(make(), kind)) == ("private", db.PRIVATE.format(option=db.OPTION[kind]))


def padded(document: dict[str, Any], size: int) -> bytes:
    """The document, made exactly `size` bytes long with white space before its last newline."""
    data = db.blob(document, newline=False)
    return data + b" " * (size - len(data) - 1) + b"\n"


@pytest.mark.parametrize("kind", ("by-model", "cost"))
def test_c8_127_a_private_document_over_16_mib_is_refused_before_it_is_parsed(tmp_path: Path, kind: str) -> None:
    key = "by_model" if kind == "by-model" else "cost"
    sentence = db.PRIVATE.format(option=db.OPTION[kind])
    over = padded(doc_of(kind), 16 * db.MIB + 1)
    assert len(over) == 16 * db.MIB + 1
    made = db.Files(tmp_path / "over", **{key: over})
    assert db.refusal(made.write) == ("private", sentence)
    assert not made.out.exists()
    # Over the size, it is not looked at: a document of another kind, and bytes that are no document, are refused the same way.
    for name, other in (("kind", padded(db.line(0), 16 * db.MIB + 1)), ("junk", b"x" * (16 * db.MIB + 1)), ("newer", padded({"schema": f"poisson-repairs.{kind}/2"}, 16 * db.MIB + 1))):
        made = db.Files(tmp_path / name, **{key: other})
        assert db.refusal(made.write) == ("private", sentence), name
    at = padded(doc_of(kind), 16 * db.MIB)
    assert len(at) == 16 * db.MIB
    made = db.Files(tmp_path / "at", **{key: at})
    assert made.write().private is True
    small = db.Files(tmp_path / "small", **{key: doc_of(kind)})
    small.write()
    assert made.out.read_bytes() == small.out.read_bytes()


# --- what reads -------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("word", db.MODEL_WORDS)
def test_c8_127_a_by_model_document_reads_with_each_of_its_four_words(word: str) -> None:
    document = db.by_model(comparisons=[db.pair("build", db.OPUS, db.SONNET, word=word, smallest=None if word == "too small to tell" else 0.075)])
    assert db.private(document, "by-model") == document
    page = db.page([db.line(0)], by_model=document)
    assert page.table("by-model", 1).column("Word") == [word]


def test_c8_127_the_two_lists_of_words_are_not_one() -> None:
    from poisson_repairs.report import WORDS

    assert WORDS == db.RESULT_WORDS
    assert set(db.MODEL_WORDS) - set(WORDS) == {"no significant difference"} and set(WORDS) - set(db.MODEL_WORDS) == {"no significant change"}
    document = db.by_model(comparisons=[db.pair("build", db.OPUS, db.SONNET, word="no significant change")])
    assert db.refusal(lambda: db.private(document, "by-model")) == ("private", db.PRIVATE.format(option="--private"))
    made = db.rich(1)
    made["comparisons"][0]["word"] = "no significant difference"
    db.refuses_line([db.line(0), made], 2)


def test_c8_127_a_by_model_document_of_a_branch_with_no_landing_reads() -> None:
    document = db.empty_by_model()
    assert (document["head"], document["as_of"], document["rows"], document["comparisons"]) == (None, None, [], [])
    assert db.private(document, "by-model") == document
    for reasons in ({}, {reason: 0 for reason in db.UNATTRIBUTED}, {"no_session": 0}):
        zeros = db.put(db.empty_by_model(), "unattributed.reasons", reasons)
        assert db.private(zeros, "by-model") == zeros


ALLOWED: dict[str, tuple[str, Callable[[], dict[str, Any]]]] = {
    "every reason left out": ("by-model", lambda: db.put(db.by_model(), "unattributed.reasons", {})),
    "every reason written": ("by-model", lambda: db.put(db.by_model(), "unattributed.reasons", {reason: i for i, reason in enumerate(db.UNATTRIBUTED)})),
    "the task type unknown": ("by-model", lambda: db.by_model(rows=[db.row("unknown", db.OPUS, 1, 9, by_log=12)], comparisons=[])),
    "every task type": ("by-model", lambda: db.by_model(rows=[db.row(kind, db.OPUS, 1, 9) for kind in sorted(db.KINDS)], comparisons=[])),
    "a model id of digits dots and dashes": ("by-model", lambda: db.by_model(rows=[db.row("build", "4o-mini.2026_01", 1, 9)], comparisons=[])),
    "a window of no day": ("by-model", lambda: db.by_model(window_days=0)),
    "a null smallest difference": ("by-model", lambda: db.by_model(comparisons=[db.pair("build", db.OPUS, db.SONNET, word="too small to tell", smallest=None)])),
    "no row, with a head": ("by-model", lambda: db.by_model(rows=[], comparisons=[])),
    "a repo named with a dot and a dash": ("by-model", lambda: db.by_model(repo="shop.v2-x_y")),
    "no release": ("cost", lambda: db.cost(releases=[])),
    "a release of no session": ("cost", lambda: db.cost(releases=[db.release("v0.1.0", None, sessions=0)])),
    "a release whose sessions are all unpriced": ("cost", lambda: db.cost(releases=[db.release("v0.1.0", 0.0, sessions=2, unpriced=2, at_least=True)])),
    "a cost written as a whole number": ("cost", lambda: db.cost(releases=[db.release("v0.1.0", 12)])),
    "keys the dashboard does not know": ("cost", lambda: {**db.put(db.cost(), "releases.0.added_later", 5), "added_later": [1]}),
}


@pytest.mark.parametrize("case", sorted(ALLOWED))
def test_c8_127_a_private_document_at_the_edge_of_its_form_reads_and_is_drawn(case: str) -> None:
    kind, make = ALLOWED[case]
    document = make()
    assert db.private(document, kind) == document
    key = "by_model" if kind == "by-model" else "cost"
    if "repo named" in case:
        assert db.page([db.line(0, repo="acme/shop.v2-x_y")], **{key: document}).has(kind)
    else:
        assert db.page([db.line(0)], **{key: document}).has(kind)


def test_c8_127_keys_a_private_document_adds_later_give_the_same_page() -> None:
    model, cost = db.by_model(), db.cost()
    more_model = copy.deepcopy(model) | {"added_later": {"x": 1}}
    more_model["rows"][0]["added_later"] = "QXADDED"
    more_model["rows"][0]["rate"]["added_later"] = "QXADDED"
    more_model["unattributed"]["added_later"] = 7
    more_model["comparisons"][0]["added_later"] = 7
    more_model["comparisons"][0]["difference"]["added_later"] = 7
    more_cost = copy.deepcopy(cost) | {"added_later": "QXADDED"}
    more_cost["releases"][1]["added_later"] = 99
    assert db.html_of([db.rich(0)], by_model=more_model, cost=more_cost) == db.html_of([db.rich(0)], by_model=model, cost=cost)


@pytest.mark.parametrize("form", ("one line, no final newline", "several lines", "several lines, no final newline", "windows line ends"))
def test_c8_127_a_private_document_reads_on_one_line_or_several_with_or_without_a_final_newline(form: str) -> None:
    for kind in ("by-model", "cost"):
        assert db.private(FORMS[form](doc_of(kind)), kind) == doc_of(kind)


# --- a file that is not there, or cannot be opened ------------------------------------------------------------------------

OPTIONS = ("--from", "--private", "--cost")


def spoiled(tmp_path: Path, option: str, how: Callable[[Path], None]) -> db.Files:
    made = db.Files(tmp_path, by_model=db.by_model(), cost=db.cost())
    how({"--from": made.source, "--private": made.by_model, "--cost": made.cost}[option])  # type: ignore[arg-type]
    return made


def as_folder(path: Path) -> None:
    path.unlink()
    path.mkdir()
    (path / "inside.json").write_bytes(db.text([db.line(0)]))


@pytest.mark.parametrize("option", OPTIONS)
def test_c8_127_a_file_that_is_not_there_is_missing(tmp_path: Path, option: str) -> None:
    made = spoiled(tmp_path, option, Path.unlink)
    assert db.refusal(made.write) == ("missing", db.MISSING.format(option=option))
    assert not made.out.exists() and db.temporary(made.out.parent) == []
    # So is one in a folder that is not there.
    made = db.Files(tmp_path / "second", by_model=db.by_model(), cost=db.cost())
    gone = tmp_path / "no-such-folder" / "file.json"
    paths = {"--from": made.source, "--private": made.by_model, "--cost": made.cost} | {option: gone}
    call = lambda: db.dash().write(paths["--from"], out=made.out, by_model=paths["--private"], cost=paths["--cost"], repo=None, branch=None)  # noqa: E731
    assert db.refusal(call) == ("missing", db.MISSING.format(option=option))
    assert not (tmp_path / "no-such-folder").exists()


@pytest.mark.parametrize("option", OPTIONS)
def test_c8_127_a_folder_given_as_a_file_is_unreadable(tmp_path: Path, option: str) -> None:
    made = spoiled(tmp_path, option, as_folder)
    assert db.refusal(made.write) == ("unreadable", db.UNREADABLE.format(option=option))
    assert not made.out.exists() and db.temporary(made.out.parent) == []


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs a user that a file's mode can keep out")
@pytest.mark.parametrize("option", OPTIONS)
def test_c8_127_a_file_this_user_cannot_read_is_unreadable(tmp_path: Path, option: str) -> None:
    made = spoiled(tmp_path, option, lambda path: path.chmod(0o000))
    try:
        assert db.refusal(made.write) == ("unreadable", db.UNREADABLE.format(option=option))
    finally:
        for path in (made.source, made.by_model, made.cost):
            path.chmod(0o600)  # type: ignore[union-attr]
    assert not made.out.exists() and db.temporary(made.out.parent) == []


@pytest.mark.parametrize("option", OPTIONS)
def test_c8_127_any_other_failure_while_a_file_is_read_is_unreadable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, option: str) -> None:
    import builtins
    import io

    made = db.Files(tmp_path, by_model=db.by_model(), cost=db.cost())
    target = {"--from": made.source, "--private": made.by_model, "--cost": made.cost}[option]
    real_open, real_os_open = builtins.open, os.open

    def failing(path: Any, *args: Any, **more: Any) -> Any:
        if isinstance(path, (str, bytes, os.PathLike)) and os.path.abspath(os.fsdecode(path)) == str(target):
            raise OSError(5, "Input/output error", "QXPATHINERROR")
        return real_open(path, *args, **more)

    def failing_os(path: Any, *args: Any, **more: Any) -> Any:
        if isinstance(path, (str, bytes, os.PathLike)) and os.path.abspath(os.fsdecode(path)) == str(target):
            raise OSError(5, "Input/output error", "QXPATHINERROR")
        return real_os_open(path, *args, **more)

    monkeypatch.setattr(builtins, "open", failing)
    monkeypatch.setattr(io, "open", failing)
    monkeypatch.setattr(os, "open", failing_os)
    reason, sentence = db.refusal(made.write)
    assert (reason, sentence) == ("unreadable", db.UNREADABLE.format(option=option))
    assert not made.out.exists()


def test_c8_127_the_files_are_judged_in_the_order_given(tmp_path: Path) -> None:
    made = db.Files(tmp_path, b"not json\n", by_model=b"not json\n", cost=b"not json\n")
    assert db.refusal(made.write) == ("results", db.BAD_LINE.format(n=1))
    made.source.write_bytes(db.text([db.line(0)]))
    assert db.refusal(made.write) == ("private", db.PRIVATE.format(option="--private"))
    made.by_model.write_bytes(db.blob(db.by_model()))  # type: ignore[union-attr]
    assert db.refusal(made.write) == ("private", db.PRIVATE.format(option="--cost"))
    made.cost.unlink()  # type: ignore[union-attr]
    assert db.refusal(made.write) == ("missing", db.MISSING.format(option="--cost"))
    made.by_model.unlink()  # type: ignore[union-attr]
    assert db.refusal(made.write) == ("missing", db.MISSING.format(option="--private"))
    made.source.unlink()
    assert db.refusal(made.write) == ("missing", db.MISSING.format(option="--from"))
    assert not made.out.exists()
