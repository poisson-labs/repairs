"""How the dashboard reads a results file: line by line, split at the line feed alone, each
line whole and every key in its type, range and form, the first bad line deciding (C8.126)."""

from __future__ import annotations

import copy
import json
from typing import Any, Callable

import pytest

import repairs_dashboard as db

OTHER = "other/thing"


def around(bad: Any) -> bytes:
    """A three-line file whose second line is `bad`."""
    return db.text([db.line(0), bad, db.line(2)])


def raw(made: dict[str, Any]) -> str:
    return db.dumps(made)


def for_series(made: dict[str, Any], where: str) -> dict[str, Any]:
    """The line as one of the series drawn, or as one of another series in the same file."""
    made = copy.deepcopy(made)
    if where == "another series":
        made["repo"] = OTHER
    return made


WHERE = ("the series", "another series")


def refused_at_two(bad: Any) -> None:
    """Refused at line 2, whether or not the series is named."""
    db.refuses_line(around(bad), 2)
    db.refuses_line(around(bad), 2, repo="acme/shop", branch="main")


# --- the file as a whole ----------------------------------------------------------------------------------------------


def test_c8_126_a_whole_file_reads() -> None:
    lines = [db.rich(0), db.line(1), db.not_read(db.rich(2)), db.rich(3)]
    got = db.load(lines)
    assert list(got.lines) == lines
    assert db.page(lines).has("limits")


def test_c8_126_a_file_of_no_bytes_is_empty() -> None:
    assert db.refusal(lambda: db.load(b"")) == ("empty", db.EMPTY_FILE)
    assert db.refusal(lambda: db.load("")) == ("empty", db.EMPTY_FILE)
    assert db.refusal(lambda: db.load(b"", repo="acme/shop", branch="main")) == ("empty", db.EMPTY_FILE)


@pytest.mark.parametrize("where", WHERE)
def test_c8_126_a_last_line_with_no_newline_is_refused_with_its_own_sentence(where: str) -> None:
    data = db.text([db.line(0), for_series(db.line(1), where)])[:-1]
    for more in ({}, {"repo": "acme/shop", "branch": "main"}):
        assert db.refusal(lambda: db.load(data, **more)) == ("results", db.NO_NEWLINE)
    assert db.refusal(lambda: db.load(db.text([db.line(0)])[:-1])) == ("results", db.NO_NEWLINE)


@pytest.mark.parametrize("cut", (1, 2, 40, 400))
def test_c8_126_a_last_line_cut_short_in_its_json_is_refused_with_the_same_sentence(cut: int) -> None:
    data = db.text([db.line(0), db.line(1)])
    assert db.refusal(lambda: db.load(data[: -cut - 1])) == ("results", db.NO_NEWLINE)
    whole_first = db.text([db.line(0)])
    assert db.refusal(lambda: db.load(whole_first + b'{"schema": "poisson-repairs.resu')) == ("results", db.NO_NEWLINE)
    assert db.refusal(lambda: db.load(whole_first + b" ")) == ("results", db.NO_NEWLINE)


def test_c8_126_a_last_line_with_no_newline_still_shows_a_newer_line_or_another_kind() -> None:
    first = db.text([db.line(0)])
    newer = db.dumps(db.line(1, schema="poisson-repairs.result/2")).encode("ascii")
    assert db.refusal(lambda: db.load(first + newer)) == ("newer_results", db.NEWER_LINE.format(n=2))
    sessions = b'{"schema": "poisson-repairs.sessions/1", "session": "x"}'
    assert db.refusal(lambda: db.load(first + sessions)) == ("kind", db.KIND["--from"])


def test_c8_126_with_two_faults_the_earlier_line_decides() -> None:
    data = b"not json\n" + db.dumps(db.line(1)).encode("ascii")
    assert db.refusal(lambda: db.load(data)) == ("results", db.BAD_LINE.format(n=1))
    data = db.text([db.line(0), "not json", db.line(2, schema="poisson-repairs.result/2")])
    assert db.refusal(lambda: db.load(data)) == ("results", db.BAD_LINE.format(n=2))
    data = db.text([db.line(0, schema="poisson-repairs.result/2"), "not json"])
    assert db.refusal(lambda: db.load(data)) == ("newer_results", db.NEWER_LINE.format(n=1))
    data = db.text([db.changed(db.line(0), window_days=0), db.line(1), "[]"])
    assert db.refusal(lambda: db.load(data)) == ("results", db.BAD_LINE.format(n=1))


# --- a line that is not a results line at all ---------------------------------------------------------------------------

NOT_LINES: dict[str, bytes] = {
    "blank": b"",
    "only spaces": b"   ",
    "only a carriage return": b"\r",
    "not json": b"results go here",
    "json cut short": b'{"schema": "poisson-repairs.result/1"',
    "a list": b"[]",
    "a list holding a line": b"[" + db.dumps(db.line(1)).encode("ascii") + b"]",
    "a number": b"7",
    "a text": b'"poisson-repairs.result/1"',
    "null": b"null",
    "two objects": db.dumps(db.line(1)).encode("ascii") + b" " + db.dumps(db.line(1)).encode("ascii"),
    "not utf-8": db.dumps(db.line(1)).encode("ascii").replace(b"acme/shop", b"acme/sh\xffp"),
    "not utf-8 in a key the page does not read": b'{"note": "\xc3\x28", ' + db.dumps(db.line(1)).encode("ascii")[1:],
    "utf-16": db.dumps(db.line(1)).encode("utf-16"),
}


@pytest.mark.parametrize("case", sorted(NOT_LINES))
def test_c8_126_a_line_that_is_not_one_json_object_in_utf_8_is_refused_at_its_number(case: str) -> None:
    bad = NOT_LINES[case]
    if b"\n" in bad:  # (UTF-16 holds the line feed's byte inside its characters: the file is split there too)
        assert db.refusal(lambda: db.load(around(bad)))[0] == "results"
        return
    refused_at_two(bad)


@pytest.mark.parametrize("where", WHERE)
@pytest.mark.parametrize("constant", ("NaN", "Infinity", "-Infinity"))
@pytest.mark.parametrize("path", ("labeled.rate.share", "labeled.rate.hi", "curve.repaired_share.3", "comparisons.0.p", "new_links.0.days", "extra"))
def test_c8_126_a_line_holding_nan_or_an_infinity_is_refused(where: str, constant: str, path: str) -> None:
    made = for_series(db.rich(1), where)
    made["extra"] = 0.0
    text = raw(db.put(made, path, 0.123456789))
    assert text.count("0.123456789") == 1
    refused_at_two(text.replace("0.123456789", constant))


@pytest.mark.parametrize("where", WHERE)
def test_c8_126_a_key_written_twice_is_refused_at_the_top_and_inside_a_rate(where: str) -> None:
    made = for_series(db.rich(1), where)
    text = raw(made)
    refused_at_two('{"window_days": 30, ' + text[1:])
    refused_at_two(text[:-1] + ', "window_days": 30}')
    refused_at_two(text[:-1] + ', "schema": "poisson-repairs.result/1"}')
    assert '"k": 5, ' in text
    refused_at_two(text.replace('"k": 5, ', '"k": 5, "k": 5, ', 1))
    # A key the page does not read, written twice with one value, is the same fault.
    refused_at_two(text[:-1] + ', "note": 1, "note": 1}')
    refused_at_two(text.replace('"k": 5, ', '"k": 5, "note": {"a": 1, "a": 1}, ', 1))


@pytest.mark.parametrize("where", WHERE)
@pytest.mark.parametrize(
    "schema",
    (None, "missing", "", "poisson-repairs.result/0", "result/1", "poisson_repairs.result/1", "Poisson-Repairs.result/1", " poisson-repairs.result/1", 1, True, ["poisson-repairs.result/1"]),
    ids=repr,
)
def test_c8_126_a_line_with_no_schema_or_one_that_is_not_the_results_schema_is_refused(where: str, schema: Any) -> None:
    made = for_series(db.line(1), where)
    if schema == "missing":
        del made["schema"]
    else:
        made["schema"] = schema
    refused_at_two(made)


@pytest.mark.parametrize("where", WHERE)
@pytest.mark.parametrize("number", (2, 3, 10, 2026))
def test_c8_126_a_newer_line_is_refused_before_any_other_key_is_read(where: str, number: int) -> None:
    newer = f"poisson-repairs.result/{number}"
    sentence = db.NEWER_LINE.format(n=2)
    for bad in (for_series(db.line(1, schema=newer), where), {"schema": newer}, {"schema": newer, "repo": 5, "window_days": "soon", "labeled": []}):
        for more in ({}, {"repo": "acme/shop", "branch": "main"}):
            assert db.refusal(lambda: db.load(around(bad), **more)) == ("newer_results", sentence)


# --- every key, missing ---------------------------------------------------------------------------------------------------

TOP = (
    "as_of", "branch", "by_class", "by_node", "comparisons", "confirmed", "curve", "escapes", "github", "head", "inferred", "labeled",
    "landings", "min_lines", "new_links", "periods", "repo", "revert", "versions", "window_days",
)
NESTED = (
    "versions.poisson-repairs", "versions.poisson-graph", "versions.poisson-prove",
    "landings.all", "landings.matured", "landings.with_pr",
    "labeled.repairing", "labeled.repaired", "labeled.repaired_in_window", "labeled.rate", "labeled.unresolved", "labeled.issue_repairs", "labeled.near_misses",
    "revert.repairing", "revert.repaired", "revert.repaired_in_window", "revert.rate", "revert.unresolved",
    "confirmed.repairing", "confirmed.repaired", "confirmed.repaired_in_window", "confirmed.rate", "confirmed.unresolved",
    "labeled.rate.k", "labeled.rate.n", "labeled.rate.share", "labeled.rate.lo", "labeled.rate.hi", "labeled.rate.level", "labeled.rate.method",
    "revert.rate.method", "confirmed.rate.n",
    "inferred.on", "inferred.low", "inferred.high", "inferred.interval", "inferred.interval.lo", "inferred.interval.hi", "inferred.interval.level", "inferred.low.share", "inferred.high.method",
    "escapes.labeled", "escapes.revert", "escapes.confirmed", "escapes.inferred",
    "escapes.labeled.links", "escapes.labeled.releases", "escapes.revert.links", "escapes.confirmed.releases", "escapes.inferred.links",
    "escapes.labeled.releases.0.tag", "escapes.revert.releases.1.held", "escapes.inferred.releases.0.shipped",
    "curve.family", "curve.days", "curve.repaired_share",
    "periods.0.name", "periods.0.from", "periods.0.to", "periods.0.rate", "periods.1.name", "periods.1.from", "periods.1.to", "periods.1.rate", "periods.1.rate.hi",
    *(f"comparisons.0.{key}" for key in ("before", "after", "at", "p", "p_holm", "difference", "smallest_fall", "word", "first_seen", "hindsight")),
    "comparisons.0.difference.lo", "comparisons.0.difference.hi", "comparisons.0.difference.level",
    "by_class.product.labeled", "by_class.tests_ci.revert", "by_class.docs.labeled", "by_class.product.revert.share",
    "by_node.billing.labeled", "by_node.(none).revert", "by_node.cart.labeled.k",
    *(f"new_links.0.{key}" for key in ("from", "to", "from_pr", "to_pr", "basis", "class", "days", "escape")),
    "new_links.1.days",
)


@pytest.mark.parametrize("where", WHERE)
@pytest.mark.parametrize("path", (*TOP, *NESTED))
def test_c8_126_a_missing_key_is_refused(where: str, path: str) -> None:
    made = for_series(db.rich(1), where)
    refused_at_two(db.drop(made, path))


def test_c8_126_the_missing_key_cases_name_every_key_a_line_holds() -> None:
    # The control: the list above reaches every key of the line at the top, and every key of each kind of object inside.
    assert sorted((*TOP, "schema", "any_repair")) == sorted(db.rich(1))
    made = db.rich(1)
    for path in NESTED:
        db.get(made, path)


# --- every key, with a wrong value ----------------------------------------------------------------------------------------

LONG = "x" * 81
WRONG: tuple[tuple[str, Any], ...] = (
    ("repo", "shop"), ("repo", "acme/shop/more"), ("repo", "acme/sh op"), ("repo", 5), ("repo", None), ("repo", ""),
    ("branch", "two words"), ("branch", ""), ("branch", None), ("branch", 5), ("branch", "x" * 256),
    ("head", "abc"), ("head", db.ident(1).upper()), ("head", db.ident(1)[:-1]), ("head", None), ("head", "g" * 40),
    ("as_of", "2026-11-02T12:00:00+00:00"), ("as_of", "2026-11-02T12:00:00.1234567Z"), ("as_of", "2026-11-02T12:00:00"),
    ("as_of", "2026-02-30T12:00:00Z"), ("as_of", "2026-11-02 12:00:00Z"), ("as_of", "2026-11-02T24:00:00Z"), ("as_of", "2026-11-02"),
    ("as_of", 1793620800), ("as_of", None), ("as_of", "2026-11-02T12:00:00.1234567Z"), ("as_of", "2026-11-02t12:00:00z"),
    ("window_days", 0), ("window_days", 3651), ("window_days", True), ("window_days", 30.0), ("window_days", "30"), ("window_days", None), ("window_days", -30),
    ("min_lines", 0), ("min_lines", 1_000_001), ("min_lines", True), ("min_lines", 1.5), ("min_lines", None),
    ("versions", None), ("versions", "0.1.0"), ("versions.poisson-repairs", "0.1 .0"), ("versions.poisson-graph", 2), ("versions.poisson-prove", ""), ("versions.poisson-prove", None),
    ("github", "yes"), ("github", True), ("github", None), ("github", "Read"),
    ("landings", None), ("landings.all", 0), ("landings.all", True), ("landings.all", 120.0), ("landings.all", None), ("landings.matured", -1), ("landings.matured", 4.5),
    ("landings.matured", None), ("landings.with_pr", "90"), ("landings.with_pr", -1), ("landings.with_pr", False),
    ("revert", None), ("confirmed", None), ("labeled", []), ("revert", 5),
    ("labeled.repairing", True), ("labeled.repairing", -1), ("revert.repaired", -1), ("revert.repaired", None), ("confirmed.repaired_in_window", 1.5),
    ("labeled.issue_repairs", None), ("labeled.issue_repairs", -1), ("labeled.near_misses", "1"), ("labeled.near_misses", True),
    ("labeled.rate", 0.125), ("labeled.rate", []), ("labeled.rate.k", True), ("labeled.rate.k", -1), ("labeled.rate.k", 5.0), ("labeled.rate.n", 40.0), ("labeled.rate.n", None),
    ("labeled.rate.share", 1.5), ("labeled.rate.share", -0.1), ("labeled.rate.share", "0.125"), ("labeled.rate.share", True), ("labeled.rate.share", None),
    ("revert.rate.lo", -0.1), ("revert.rate.lo", None), ("revert.rate.hi", 1.01), ("revert.rate.hi", False), ("confirmed.rate.level", 95), ("confirmed.rate.level", "95%"),
    ("labeled.rate.method", "normal"), ("revert.rate.method", "Wilson"), ("confirmed.rate.method", None),
    ("labeled.unresolved", None), ("labeled.unresolved.self", -1), ("revert.unresolved.issue", True), ("confirmed.unresolved.later", 1.0), ("labeled.unresolved.unknown", None),
    ("inferred", None), ("inferred", True), ("inferred.on", "yes"), ("inferred.on", 1), ("inferred.on", None),
    ("inferred.low", 0.1), ("inferred.low.share", 2), ("inferred.high.method", "normal"), ("inferred.high.k", True),
    ("inferred.interval", [0.0, 0.5]), ("inferred.interval.lo", -0.5), ("inferred.interval.hi", 1.5), ("inferred.interval.level", "0.95"), ("inferred.interval.level", 95),
    ("escapes", None), ("escapes.revert", None), ("escapes.confirmed", None), ("escapes.revert.links", -1), ("escapes.revert.links", True), ("escapes.labeled.links", 2.0),
    ("escapes.confirmed.releases", None), ("escapes.confirmed.releases", {}), ("escapes.labeled.releases.0", "v0.1.0"),
    ("escapes.labeled.releases.0.tag", "v 1"), ("escapes.labeled.releases.0.tag", ""), ("escapes.labeled.releases.0.tag", None), ("escapes.labeled.releases.0.tag", 1),
    ("escapes.revert.releases.1.held", True), ("escapes.revert.releases.1.held", -1), ("escapes.inferred.releases.0.shipped", 1.0), ("escapes.inferred.releases.0.shipped", None),
    ("curve", []), ("curve.family", "revert"), ("curve.family", None), ("curve.days", None), ("curve.repaired_share", None),
    ("curve.repaired_share.2", 1.5), ("curve.repaired_share.2", -0.1), ("curve.repaired_share.2", True), ("curve.repaired_share.2", None), ("curve.days.2", True), ("curve.days.2", "2"),
    ("periods", {}), ("periods.1", None), ("periods.1.name", " review"), ("periods.1.name", "review "), ("periods.1.name", LONG), ("periods.1.name", ""), ("periods.1.name", 5),
    ("periods.1.name", None), ("periods.1.from", "yesterday"), ("periods.1.from", 5), ("periods.1.from", "2026-10-22T12:00:00+00:00"), ("periods.1.to", 5), ("periods.0.to", "2026-10-22"),
    ("periods.1.rate", 0.1), ("periods.1.rate.k", -1), ("periods.0.rate.method", "normal"),
    ("comparisons", {}), ("comparisons.0", None), ("comparisons.0.before", ""), ("comparisons.0.before", None), ("comparisons.0.before", " baseline"), ("comparisons.0.after", 5),
    ("comparisons.0.after", LONG), ("comparisons.0.at", None), ("comparisons.0.at", "2026-10-22"), ("comparisons.0.at", 5),
    ("comparisons.0.p", 1.5), ("comparisons.0.p", -0.01), ("comparisons.0.p", "0.25"), ("comparisons.0.p", True), ("comparisons.0.p_holm", -0.1), ("comparisons.0.p_holm", 2),
    ("comparisons.0.difference", 0.1), ("comparisons.0.difference", [-0.1, 0.1]), ("comparisons.0.difference.lo", -1.5), ("comparisons.0.difference.lo", None),
    ("comparisons.0.difference.hi", 1.5), ("comparisons.0.difference.hi", "0.1"), ("comparisons.0.difference.level", 2), ("comparisons.0.difference.level", -0.95),
    ("comparisons.0.smallest_fall", "0.1"), ("comparisons.0.smallest_fall", True), ("comparisons.0.smallest_fall", []),
    ("comparisons.0.word", "better"), ("comparisons.0.word", "no significant difference"), ("comparisons.0.word", "Lower"), ("comparisons.0.word", None), ("comparisons.0.word", 1),
    ("comparisons.0.first_seen", "soon"), ("comparisons.0.first_seen", 5), ("comparisons.0.first_seen", "2026-10-22T12:00:00.1234567Z"),
    ("comparisons.0.hindsight", "no"), ("comparisons.0.hindsight", 1), ("comparisons.0.hindsight", 0),
    ("by_class", None), ("by_class", []), ("by_class.product", None), ("by_class.product.labeled", 0), ("by_class.product.labeled.share", 1.5), ("by_class.docs.revert", 0),
    ("by_class.tests_ci.revert.method", "normal"), ("by_class.docs.labeled.k", True),
    ("by_node", {}), ("by_node", []), ("by_node", "billing"), ("by_node.billing", None), ("by_node.billing.revert.method", "normal"), ("by_node.(none).labeled", 0.1), ("by_node.cart.labeled.hi", 2),
    ("new_links", None), ("new_links", {}), ("new_links.0", None), ("new_links.0.from", "abc"), ("new_links.0.from", None), ("new_links.0.to", 5), ("new_links.0.to", db.ident(2).upper()),
    ("new_links.0.from_pr", 0), ("new_links.0.from_pr", -3), ("new_links.0.from_pr", "7"), ("new_links.0.from_pr", 7.0), ("new_links.0.to_pr", True), ("new_links.0.to_pr", 0),
    ("new_links.0.basis", "guessed"), ("new_links.0.basis", "code"), ("new_links.0.basis", None), ("new_links.0.class", "infra"), ("new_links.0.class", None),
    ("new_links.0.days", -1.0), ("new_links.0.days", True), ("new_links.0.days", "3.0"), ("new_links.0.days", None), ("new_links.1.days", -0.5),
    ("new_links.0.escape", "v 1"), ("new_links.0.escape", ""), ("new_links.0.escape", 1), ("new_links.0.escape", False),
)


@pytest.mark.parametrize("where", WHERE)
@pytest.mark.parametrize("path, value", WRONG, ids=[f"{path}={value!r}"[:70] for path, value in WRONG])
def test_c8_126_a_value_of_the_wrong_type_range_or_form_is_refused(where: str, path: str, value: Any) -> None:
    made = for_series(db.rich(1), where)
    refused_at_two(db.put(made, path, value))


def test_c8_126_the_wrong_value_cases_reach_every_key_a_line_holds() -> None:
    # The control: every key of the line, and of each kind of object inside it, has at least one wrong value above.
    reached = {path for path, _ in WRONG}
    for key in TOP:
        assert any(path == key or path.startswith(key + ".") for path in reached), key
    for key in ("k", "n", "share", "lo", "hi", "level", "method"):
        assert any(path.endswith(f"rate.{key}") or path.endswith(f"labeled.{key}") for path in reached), key
    for key in ("before", "after", "at", "p", "p_holm", "difference", "smallest_fall", "word", "first_seen", "hindsight"):
        assert f"comparisons.0.{key}" in reached, key
    for key in ("from", "to", "from_pr", "to_pr", "basis", "class", "days", "escape"):
        assert f"new_links.0.{key}" in reached, key
    for key in ("name", "from", "to", "rate"):
        assert any(path.startswith("periods.") and path.split(".")[2] == key for path in reached if path.count(".") >= 2), key


CLOSED: dict[str, Callable[[dict[str, Any]], Any]] = {
    "unresolved with six reasons": lambda made: db.drop(made, "revert.unresolved.later"),
    "unresolved with eight reasons": lambda made: db.put(made, "labeled.unresolved.somewhere", 0),
    "unresolved with a reason in capitals": lambda made: db.put(db.drop(made, "confirmed.unresolved.self"), "confirmed.unresolved.Self", 0),
    "by_class with a fourth class": lambda made: db.put(made, "by_class.infra", copy.deepcopy(made["by_class"]["docs"])),
    "by_class with two classes": lambda made: db.drop(made, "by_class.tests_ci"),
    "by_class with another name for one": lambda made: db.put(db.drop(made, "by_class.docs"), "by_class.documentation", copy.deepcopy(made["by_class"]["product"])),
    "by_node of no part": lambda made: db.put(made, "by_node", {}),
    "by_node with a part named in two words": lambda made: db.put(made, "by_node.two words", copy.deepcopy(made["by_node"]["cart"])),
    "by_node with a part of no name": lambda made: db.put(made, "by_node.", copy.deepcopy(made["by_node"]["cart"])),
    "by_node with a part named with a tab": lambda made: db.put(made, "by_node.a\tb", copy.deepcopy(made["by_node"]["cart"])),
}


@pytest.mark.parametrize("where", WHERE)
@pytest.mark.parametrize("case", sorted(CLOSED))
def test_c8_126_a_map_keyed_by_data_is_closed(where: str, case: str) -> None:
    refused_at_two(CLOSED[case](for_series(db.rich(1), where)))


# --- what is allowed --------------------------------------------------------------------------------------------------------

ALLOWED: dict[str, Callable[[dict[str, Any]], Any]] = {
    "a null pull request number": lambda made: db.put(made, "new_links.0.from_pr", None),
    "whole numbers written as bounds": lambda made: db.put(db.put(made, "labeled.rate.lo", 0), "labeled.rate.hi", 1),
    "the widest window": lambda made: db.put(made, "window_days", 3650),
    "the narrowest window and min_lines": lambda made: db.put(db.put(made, "window_days", 1), "min_lines", 1),
    "the widest min_lines": lambda made: db.put(made, "min_lines", 1_000_000),
    "a time with six digits of fraction": lambda made: db.put(made, "as_of", "2026-11-02T12:00:00.250000Z"),
    "a difference from -1 to 1": lambda made: db.put(db.put(made, "comparisons.0.difference.lo", -1), "comparisons.0.difference.hi", 1.0),
    "a null difference, p and smallest fall": lambda made: db.put(db.put(db.put(db.put(db.put(made, "comparisons.0.difference", None), "comparisons.0.p", None), "comparisons.0.p_holm", None), "comparisons.0.smallest_fall", None), "comparisons.0.word", "too small to tell"),
    "a process change named in 80 characters with spaces inside": lambda made: db.put(db.put(made, "periods.1.name", "a " * 39 + "bc"), "comparisons.0.after", "a " * 39 + "bc"),
    "a link of no days": lambda made: db.put(made, "new_links.0.days", 0),
    "a part named (none)": lambda made: db.put(made, "by_node", {"(none)": copy.deepcopy(made["by_node"]["cart"])}),
    "a null rate": lambda made: db.put(db.put(made, "revert.rate", None), "by_class.docs.revert", None),
    "no node": lambda made: db.put(made, "by_node", None),
    "a version of 255 characters": lambda made: db.put(made, "versions.poisson-prove", "9" * 255),
}


@pytest.mark.parametrize("case", sorted(ALLOWED))
def test_c8_126_a_value_at_the_edge_of_its_form_reads_and_is_drawn(case: str) -> None:
    made = ALLOWED[case](db.rich(1))
    lines = [db.line(0), made, db.line(2)]
    assert list(db.load(lines).lines) == lines
    for latest in (lines, [db.line(0), db.line(2), made]):
        assert db.page(latest).has("limits")


# --- where a line ends ------------------------------------------------------------------------------------------------------

SEPARATORS = {"U+2028": " ", "U+2029": " ", "U+0085": "\x85", "a carriage return": "\r", "a form feed": "\x0c", "a vertical tab": "\x0b", "U+001C": "\x1c", "U+001E": "\x1e"}


@pytest.mark.parametrize("case", sorted(SEPARATORS))
def test_c8_126_the_file_is_split_at_the_line_feed_alone(case: str) -> None:
    mark = SEPARATORS[case]
    # Inside the text of a key the page does not read, written as the character itself where JSON allows it.
    made = db.line(0)
    if mark in (" ", " ", "\x85"):
        first = json.dumps({**made, "note": f"a{mark}b"}, sort_keys=True, ensure_ascii=False).encode("utf-8")
        assert mark.encode("utf-8") in first
    else:
        # A control character cannot stand bare inside a JSON text: it stands between two tokens, as white space or not at all.
        first = db.dumps(made).encode("ascii")
        if mark != "\r":
            assert db.refusal(lambda: db.load(first[:1] + mark.encode("ascii") + first[1:] + b"\n")) == ("results", db.BAD_LINE.format(n=1))
            return
        first = first[:1] + b"\r" + first[1:]
    assert list(db.load(first + b"\n").lines) in ([{**made, "note": f"a{mark}b"}], [made])
    data = first + b"\n" + b"not json\n"
    assert db.refusal(lambda: db.load(data)) == ("results", db.BAD_LINE.format(n=2))
    data = first + b"\n" + db.text([db.line(1)]) + b"not json\n"
    assert db.refusal(lambda: db.load(data)) == ("results", db.BAD_LINE.format(n=3))


def test_c8_126_windows_line_ends_give_the_same_page() -> None:
    lines = [db.rich(0), db.rich(1), db.line(2)]
    plain = db.text(lines)
    windows = plain.replace(b"\n", b"\r\n")
    assert windows.count(b"\r\n") == 3
    assert list(db.load(windows).lines) == lines
    assert db.html_of(windows) == db.html_of(plain)
    assert "\r" not in db.html_of(windows)


def test_c8_126_a_line_of_only_a_carriage_return_is_not_a_blank_end_of_file() -> None:
    assert db.refusal(lambda: db.load(db.text([db.line(0)]) + b"\r\n")) == ("results", db.BAD_LINE.format(n=2))
    assert db.refusal(lambda: db.load(db.text([db.line(0)]) + b"\n")) == ("results", db.BAD_LINE.format(n=2))
    assert db.refusal(lambda: db.load(b"\n" + db.text([db.line(0)]))) == ("results", db.BAD_LINE.format(n=1))


# --- keys the dashboard does not know ---------------------------------------------------------------------------------------


def with_more(made: dict[str, Any]) -> dict[str, Any]:
    made = copy.deepcopy(made)
    made["added_later"] = {"anything": [1, "two", None]}
    made["zz_note"] = "<script>alert(1)</script>"
    for name in db.FAMILIES:
        made[name]["added_later"] = 77123
        made[name]["rate"]["added_later"] = "wide"
    for item in made["new_links"]:
        item["added_later"] = True
    made["landings"]["added_later"] = 1
    made["versions"]["poisson-later"] = "9.9.9"
    made["inferred"]["added_later"] = 1
    made["inferred"]["interval"]["added_later"] = 1
    made["escapes"]["added_later"] = None
    made["escapes"]["revert"]["added_later"] = 5
    made["escapes"]["revert"]["releases"][0]["added_later"] = 5
    made["curve"]["added_later"] = [0.5]
    made["periods"][1]["added_later"] = "x"
    made["comparisons"][0]["added_later"] = "x"
    made["comparisons"][0]["difference"]["added_later"] = "x"
    made["by_class"]["product"]["added_later"] = "x"
    made["by_node"]["cart"]["added_later"] = "x"
    return made


def test_c8_126_a_key_the_dashboard_does_not_know_gives_the_same_page_byte_for_byte() -> None:
    lines = [db.rich(0), db.rich(1), db.rich(2)]
    more = [with_more(made) for made in lines]
    assert db.text(more) != db.text(lines)
    assert list(db.load(more).lines) == more
    assert db.html_of(more) == db.html_of(lines)
    for place in range(3):
        mixed = [more[i] if i == place else lines[i] for i in range(3)]
        assert db.html_of(mixed) == db.html_of(lines), place


def test_c8_126_inferred_off_passes_over_its_other_keys() -> None:
    lines = [db.line(0), db.line(1)]
    more = [db.changed(made, inferred={"on": False, "low": "anything", "high": None, "interval": 7}) for made in lines]
    assert db.html_of(more) == db.html_of(lines)


def test_c8_126_by_node_with_a_none_key_reads() -> None:
    made = db.page([db.rich(0)])
    assert made.table("by-node").column("Part of the system") == ["billing", "cart", "(none)"]
