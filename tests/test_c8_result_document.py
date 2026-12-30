"""The result document, `poisson-repairs.result/1`: its bytes, its keys on every kind of run,
and its values against Graph's engine on the same records (C8.47, C8.108)."""

from __future__ import annotations

import datetime as dt
import json
import re
from importlib.metadata import version
from pathlib import Path
from typing import Any, Callable

import pytest
from poisson_graph import defects as d

import repairs_action as a
import repairs_report as r
import repairs_world as w
import test_c8_private as private
hub = a.hub  # the stand-in GitHub, as a fixture

KEYS = (
    "schema", "repo", "branch", "head", "as_of", "window_days", "min_lines", "versions", "github", "landings", "labeled", "revert",
    "confirmed", "inferred", "escapes", "curve", "periods", "comparisons", "by_class", "by_node", "new_links", "any_repair",
)
RATE = ("k", "n", "share", "lo", "hi", "level", "method")
FAMILY = ("repairing", "repaired", "repaired_in_window", "rate", "unresolved")
REASONS = ("self", "issue", "not_merged", "not_on_branch", "later", "unknown", "other_repo")
COMPARISON = ("before", "after", "at", "p", "p_holm", "difference", "smallest_fall", "word", "first_seen", "hindsight")
LINK = ("from", "to", "from_pr", "to_pr", "basis", "class", "days", "escape")
SECOND = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
NON_ASCII = "révision à la fusion ✓"


def no_changes(given: Any) -> Any:
    return r.rp().Inputs(collected=given.collected, settings=r.settings(), confirmed=given.confirmed, suggestions=given.suggestions)


def no_nodes(given: Any) -> Any:
    """The same branch with no landing in any part of the system."""
    import poisson_repairs.collect as c

    doc = given.collected.document
    bare = tuple(
        d.Landing(id=one.id, at=one.at, pr=one.pr, commits=one.commits, fix_signal=one.fix_signal, repairs=one.repairs, reverts=one.reverts,
                  paths=one.paths, rewrites=one.rewrites, nodes=())
        for one in doc.landings
    )
    read = d.Document(repo=doc.repo, branch=doc.branch, head=doc.head, known=doc.known, skipped_files=doc.skipped_files, releases=doc.releases, landings=bare)
    collected = c.Collected(document=read, github=given.collected.github, near_misses=given.collected.near_misses, tags_skipped=given.collected.tags_skipped)
    return r.rp().Inputs(collected=collected, settings=given.settings, confirmed=given.confirmed, suggestions=given.suggestions)


def no_releases(given: Any) -> Any:
    import poisson_repairs.collect as c

    doc = given.collected.document
    read = d.Document(repo=doc.repo, branch=doc.branch, head=doc.head, known=doc.known, skipped_files=doc.skipped_files, releases=(), landings=doc.landings)
    collected = c.Collected(document=read, github=given.collected.github, near_misses=given.collected.near_misses, tags_skipped=given.collected.tags_skipped)
    return r.rp().Inputs(collected=collected, settings=given.settings, confirmed=given.confirmed, suggestions=given.suggestions)


#: Every kind of run that writes a result document: the inputs, whether inference is on, and the results file read.
RUNS: dict[str, Callable[[], tuple[Any, bool, Any]]] = {
    "a full run, as append computes it": lambda: (r.mixed_case(), False, ""),
    "a full run against earlier lines": lambda: (r.mixed_case(), False, a.made_line(head="c0ffee" + "0" * 34, as_of="2024-03-01T00:00:00Z").decode()),
    "a full run with inference on": lambda: (r.mixed_case(), True, None),
    "an offline report --json": lambda: (r.offline(r.mixed_case()), False, None),
    "an offline run with inference on": lambda: (r.offline(r.mixed_case()), True, None),
    "no node": lambda: (no_nodes(r.mixed_case()), False, ""),
    "no release": lambda: (no_releases(r.mixed_case()), False, ""),
    "no process change": lambda: (no_changes(r.mixed_case()), False, ""),
    "no node, release or process change": lambda: (no_changes(no_releases(no_nodes(r.mixed_case()))), False, None),
    "no matured landing": lambda: (r.young_case(), False, ""),
    "no matured landing, a change and inference on": lambda: (r.young_case(changes=[r.change("review at merge", r.BASE + r.DAY)]), True, ""),
    "no matured landing, offline": lambda: (r.offline(r.young_case()), False, None),
    "periods with no matured landing on one side": lambda: (r.periods_case([(0, 0), (2, 9)]), False, ""),
    "a period with no repair in it": lambda: (r.periods_case([(0, 10), (2, 9)]), False, ""),
    "no repair in any period": lambda: (r.periods_case([(0, 10), (0, 9)]), True, ""),
    "another window": lambda: (r.mixed_case(window=45), False, ""),
}


def made(case: str) -> Any:
    given, inferred, earlier = RUNS[case]()
    return r.run(given, inferred=inferred, earlier=earlier)


def keys_everywhere(value: Any) -> list[str]:
    if isinstance(value, dict):
        return [*value, *(key for inner in value.values() for key in keys_everywhere(inner))]
    if isinstance(value, list):
        return [key for inner in value for key in keys_everywhere(inner)]
    return []


def is_whole(value: Any) -> bool:
    return type(value) is int


def is_number(value: Any) -> bool:
    return type(value) in (int, float)


def check_rate(rate: Any) -> None:
    if rate is None:
        return
    assert tuple(sorted(rate)) == tuple(sorted(RATE)), rate
    assert is_whole(rate["k"]) and is_whole(rate["n"]) and rate["n"] > 0 and 0 <= rate["k"] <= rate["n"]
    assert type(rate["share"]) is float and rate["share"] == rate["k"] / rate["n"] and 0.0 <= rate["share"] <= 1.0
    assert type(rate["lo"]) is float and type(rate["hi"]) is float and type(rate["level"]) is float
    assert rate["method"] == "wilson"


def check_family(family: Any, *, labeled: bool) -> None:
    assert tuple(sorted(family)) == tuple(sorted(FAMILY + (("issue_repairs", "near_misses", "near_miss_pulls") if labeled else ())))
    for key in ("repairing", "repaired", "repaired_in_window", *(("issue_repairs", "near_misses") if labeled else ())):
        assert is_whole(family[key]), key
    check_rate(family["rate"])
    assert tuple(sorted(family["unresolved"])) == tuple(sorted(REASONS))
    assert all(is_whole(count) for count in family["unresolved"].values())


def check_escapes(found: Any) -> None:
    assert sorted(found) == ["links", "releases"] and is_whole(found["links"]) and isinstance(found["releases"], list)
    for one in found["releases"]:
        assert sorted(one) == ["held", "shipped", "tag"] and isinstance(one["tag"], str) and is_whole(one["held"]) and is_whole(one["shipped"])


def check_shape(doc: dict[str, Any]) -> None:
    """Every object of the document has exactly its stated keys, whatever the run."""
    assert tuple(sorted(doc)) == tuple(sorted(KEYS))
    read = doc["github"] == "read"
    assert doc["schema"] == "poisson-repairs.result/1" and doc["github"] in ("read", "not_read")
    assert isinstance(doc["repo"], str) and isinstance(doc["branch"], str) and a.HEX40.fullmatch(doc["head"])
    assert SECOND.fullmatch(doc["as_of"])
    assert is_whole(doc["window_days"]) and is_whole(doc["min_lines"])
    assert sorted(doc["versions"]) == ["poisson-graph", "poisson-prove", "poisson-repairs"] and all(isinstance(one, str) for one in doc["versions"].values())
    assert sorted(doc["landings"]) == ["all", "matured", "oldest", "with_pr"] and SECOND.fullmatch(doc["landings"]["oldest"]) and is_whole(doc["landings"]["all"]) and is_whole(doc["landings"]["matured"])
    assert is_whole(doc["landings"]["with_pr"]) if read else doc["landings"]["with_pr"] is None
    if read:
        check_family(doc["labeled"], labeled=True)
    else:
        assert doc["labeled"] is None
    check_family(doc["revert"], labeled=False)
    check_family(doc["confirmed"], labeled=False)

    inferred = doc["inferred"]
    if inferred["on"] is False:
        assert inferred == {"on": False}
    else:
        assert inferred["on"] is True and sorted(inferred) == ["high", "interval", "low", "on"]
        check_rate(inferred["low"])
        check_rate(inferred["high"])
        assert (inferred["low"] is None) == (inferred["high"] is None) == (inferred["interval"] is None)
        if inferred["interval"] is not None:
            assert sorted(inferred["interval"]) == ["hi", "level", "lo"] and all(is_number(one) for one in inferred["interval"].values())

    assert sorted(doc["escapes"]) == ["confirmed", "inferred", "labeled", "revert"]
    check_escapes(doc["escapes"]["revert"])
    check_escapes(doc["escapes"]["confirmed"])
    assert (doc["escapes"]["labeled"] is None) == (not read)
    assert (doc["escapes"]["inferred"] is None) == (inferred["on"] is False)
    for basis in ("labeled", "inferred"):
        if doc["escapes"][basis] is not None:
            check_escapes(doc["escapes"][basis])

    if read:
        curve = doc["curve"]
        assert sorted(curve) == ["days", "family", "repaired_share"] and curve["family"] == "labeled"
        assert all(is_whole(day) for day in curve["days"]) and all(type(share) is float for share in curve["repaired_share"])
        assert len(curve["days"]) == len(curve["repaired_share"])
        assert isinstance(doc["periods"], list) and isinstance(doc["comparisons"], list)
        for period in doc["periods"]:
            assert sorted(period) == ["from", "name", "rate", "to"] and isinstance(period["name"], str)
            assert all(period[key] is None or SECOND.fullmatch(period[key]) for key in ("from", "to"))
            check_rate(period["rate"])
        for found in doc["comparisons"]:
            assert tuple(sorted(found)) == tuple(sorted(COMPARISON))
            assert isinstance(found["before"], str) and isinstance(found["after"], str) and SECOND.fullmatch(found["at"])
            assert all(found[key] is None or type(found[key]) is float for key in ("p", "p_holm", "smallest_fall"))
            assert found["difference"] is None or sorted(found["difference"]) == ["hi", "level", "lo"]
            assert found["word"] in r.rp().WORDS
            assert found["first_seen"] is None or SECOND.fullmatch(found["first_seen"])
            assert found["hindsight"] is None or type(found["hindsight"]) is bool
            assert (found["first_seen"] is None) == (found["hindsight"] is None)
    else:
        assert doc["curve"] is None and doc["periods"] is None and doc["comparisons"] is None

    assert sorted(doc["by_class"]) == ["docs", "product", "tests_ci"]
    groups = [*doc["by_class"].values(), *(doc["by_node"] or {}).values()]
    for pair in groups:
        assert sorted(pair) == ["confirmed", "labeled", "revert"]
        check_rate(pair["confirmed"])
        check_rate(pair["labeled"])
        check_rate(pair["revert"])
        if not read:
            assert pair["labeled"] is None
    assert doc["by_node"] is None or (isinstance(doc["by_node"], dict) and doc["by_node"] != {})

    assert isinstance(doc["new_links"], list)
    for link in doc["new_links"]:
        assert tuple(sorted(link)) == tuple(sorted(LINK))
        assert a.HEX40.fullmatch(link["from"]) and a.HEX40.fullmatch(link["to"])
        assert all(link[key] is None or is_whole(link[key]) for key in ("from_pr", "to_pr"))
        assert link["basis"] in d.BASES and link["class"] in d.CLASSES and is_number(link["days"])
        assert link["escape"] is None or type(link["escape"]) is str


# --- C8.47 ----------------------------------------------------------------------------------------------


def test_c8_47_the_stated_keys_are_twenty_two() -> None:
    assert len(KEYS) == len(set(KEYS)) == 22 and tuple(sorted(KEYS)) == r.RESULT_KEYS


@pytest.mark.parametrize("case", sorted(RUNS))
def test_c8_47_the_line_is_one_line_of_sorted_ascii_json(case: str) -> None:
    line = made(case).line
    assert isinstance(line, str) and "\n" not in line and "\r" not in line and line.isascii()
    doc = r.document(made(case))
    assert line == json.dumps(doc, sort_keys=True, ensure_ascii=True, allow_nan=False)
    assert "NaN" not in line and "Infinity" not in line and r.finite(doc)


@pytest.mark.parametrize("case", sorted(RUNS))
def test_c8_47_every_key_is_there_on_every_run(case: str) -> None:
    doc = r.document(made(case))
    assert tuple(sorted(doc)) == tuple(sorted(KEYS))
    check_shape(doc)


@pytest.mark.parametrize("case", sorted(RUNS))
def test_c8_47_the_document_validates_against_the_schema_file(case: str) -> None:
    assert a.valid(r.document(made(case))) == []


def test_c8_47_the_runs_are_the_ones_named() -> None:
    # The controls: each run is what its name says.
    docs = {case: r.document(made(case)) for case in RUNS}
    assert docs["no node"]["by_node"] is None and docs["a full run, as append computes it"]["by_node"] is not None
    assert docs["no release"]["escapes"]["revert"]["releases"] == [] and docs["a full run, as append computes it"]["escapes"]["revert"]["releases"] != []
    assert docs["no process change"]["comparisons"] == [] and [one["name"] for one in docs["no process change"]["periods"]] == ["baseline"]
    assert docs["no matured landing"]["landings"]["matured"] == 0 and docs["no matured landing"]["labeled"]["rate"] is None
    assert docs["no matured landing, a change and inference on"]["inferred"] == {"on": True, "low": None, "high": None, "interval": None}
    assert docs["an offline report --json"]["github"] == "not_read" and docs["an offline report --json"]["labeled"] is None
    assert docs["a full run with inference on"]["inferred"]["on"] is True
    assert docs["a full run against earlier lines"]["comparisons"][0]["first_seen"] == "2024-04-11T00:00:00Z"
    assert docs["another window"]["window_days"] == 45


def test_c8_47_a_process_change_named_outside_ascii_is_written_with_escapes() -> None:
    given = r.periods_case([(2, 10), (1, 8)])
    renamed = r.rp().Inputs(
        collected=given.collected, settings=r.settings(changes=[r.change(NON_ASCII, given.settings.process_changes[0].at)]),
        confirmed=(), suggestions=(),
    )
    done = r.run(renamed, earlier="")
    assert done.line.isascii()
    for escape in ("\\u00e9", "\\u00e0", "\\u2713"):
        assert escape in done.line
    doc = r.document(done)
    assert doc["comparisons"][0]["after"] == NON_ASCII and doc["periods"][1]["name"] == NON_ASCII
    assert a.valid(doc) == []
    check_shape(doc)


@pytest.mark.parametrize("case", sorted(RUNS))
def test_c8_47_no_key_is_named_for_a_model_a_token_count_or_a_cost(case: str) -> None:
    for key in keys_everywhere(r.document(made(case))):
        low = key.lower()
        for word in ("model", "token", "cost", "price", "spend", "dollar", "usd", "author", "title", "body", "path", "message", "email"):
            assert word not in low, key


def test_c8_47_with_a_sentinel_in_every_title_body_path_author_and_line_of_code_it_holds_none(tmp_path: Path, hub: Any) -> None:
    def more(repo: w.Repo) -> None:
        path = f"src/{private.MARKS['file path']}/app.py"
        repo.commit(f"Later {private.MARKS['commit subject']}", {path: w.lines("app", 4) + private.MARKS["added line"] + "\n"}, body=private.MARKS["commit body"], env=private.WHO, at=w.T0 + 50 * w.DAY)

    repo = private.build(tmp_path, extra=more)
    private.serve(hub, repo)
    rp = r.rp()
    for github, inferred in ((w.access(hub.url, a.TOKEN), False), (w.access(hub.url, a.TOKEN), True), (None, False)):
        done = rp.report(rp.gather(repo.root, repo=None, branch=None, github=github), inferred=inferred, earlier="")
        private.clean(done.line, where="the result document")
        assert a.TOKEN not in done.line
        doc = r.document(done)
        check_shape(doc)
        assert a.valid(doc) == []
        assert doc["landings"]["all"] == 4 and (doc["labeled"] is None) == (github is None)
    printed = r.json_line(r.cli("report", "--json", cwd=repo.root, env=a.env_for(hub)))
    private.clean(json.dumps(printed), where="report --json")
    assert printed["labeled"]["repairing"] >= 1 and printed["labeled"]["near_misses"] == 1


def test_c8_47_what_append_writes_and_what_report_json_prints_are_the_same_document(tmp_path: Path, hub: Any) -> None:
    repo, origin = a.world(tmp_path, files_at={0: {".poisson/repairs.toml": a.PROCESS, "poisson.toml": '[system]\nname = "shop"\n'}})
    a.serve(hub, repo.ids)
    repo.tag("v1.0.0", repo.ids[3])
    target = tmp_path / "results.jsonl"
    a.appended(a.append(repo, hub, "--to", f"file:{target}"))
    data = target.read_bytes()
    (doc,) = a.rows(data)
    assert data == json.dumps(doc, sort_keys=True, ensure_ascii=True, allow_nan=False).encode("ascii") + b"\n"
    check_shape(doc)
    assert a.valid(doc) == []
    empty = tmp_path / "empty.jsonl"
    empty.write_bytes(b"")
    assert doc == a.report_json(repo, hub, "--results", empty)
    offline = r.json_line(r.cli("report", "--offline", "--json", cwd=repo.root))
    check_shape(offline)
    assert a.valid(offline) == [] and sorted(offline) == sorted(doc)


# --- C8.108 ---------------------------------------------------------------------------------------------

#: The inputs whose values are checked against the engine, with whether inference is on.
CHECKED: dict[str, Callable[[], tuple[Any, bool]]] = {
    "mixed": lambda: (r.mixed_case(), False),
    "mixed, inference on": lambda: (r.mixed_case(), True),
    "mixed, another window and min_lines": lambda: (r.mixed_case(window=45), False),
    "mixed, offline": lambda: (r.offline(r.mixed_case()), False),
    "young": lambda: (r.young_case(), False),
    "periods": lambda: (r.periods_case([(2, 10), (1, 8), (3, 7)]), False),
}


def counted(case: str) -> tuple[Any, bool, dict[str, Any], Any, dict[tuple[str, str], Any]]:
    given, inferred = CHECKED[case]()
    linked, overall, _ = r.engine(given, inferred=inferred)
    return given, inferred, r.result(given, inferred=inferred, earlier=""), linked, overall


@pytest.mark.parametrize("case", sorted(CHECKED))
def test_c8_108_landings_are_the_engines_counts_and_the_landings_that_carry_a_pull_request(case: str) -> None:
    given, _, doc, _, overall = counted(case)
    landings = given.collected.document.landings
    tally = overall[("revert", "all")]
    read = given.collected.github == "read"
    assert doc["landings"] == {"all": tally.landings, "matured": tally.matured, "with_pr": sum(one.pr is not None for one in landings) if read else None, "oldest": r.stamp(min(one.at for one in landings))}
    assert doc["landings"]["all"] == len(landings)
    assert doc["github"] == given.collected.github
    assert (doc["repo"], doc["branch"], doc["head"]) == (given.collected.document.repo, given.collected.document.branch, landings[-1].id)


@pytest.mark.parametrize("case", sorted(CHECKED))
def test_c8_108_each_familys_five_counts_are_its_tallys_and_its_unresolved_has_all_seven_reasons(case: str) -> None:
    given, _, doc, linked, overall = counted(case)
    read = given.collected.github == "read"
    assert tuple(d.UNRESOLVED_REASONS) == REASONS
    for family in ("labeled", "revert", "confirmed"):
        if family == "labeled" and not read:
            assert doc["labeled"] is None
            continue
        tally, found = overall[(family, "all")], doc[family]
        assert (found["repairing"], found["repaired"], found["repaired_in_window"]) == (tally.repairing, tally.repaired, tally.repaired_in_window)
        assert found["rate"] == r.tally_rate(tally)
        wanted = {reason: sum(1 for one in linked.unresolved if one.basis == family and one.reason == reason) for reason in REASONS}
        assert found["unresolved"] == wanted and list(found["unresolved"]) == sorted(REASONS)
        assert all(type(count) is int for count in found["unresolved"].values())
        if family == "labeled":
            assert found["issue_repairs"] == tally.issue_repairs and found["near_misses"] == given.collected.near_misses
            assert sorted(found) == sorted(FAMILY + ("issue_repairs", "near_misses", "near_miss_pulls"))
        else:
            assert sorted(found) == sorted(FAMILY)


def test_c8_108_the_mixed_branch_has_zero_counts_and_counts_that_are_not_zero() -> None:
    # The control: zeros are written as zeros, beside reasons that have a count.
    doc = r.result(r.mixed_case(), earlier="")
    assert doc["labeled"]["unresolved"] == {"self": 0, "issue": 2, "not_merged": 0, "not_on_branch": 0, "later": 0, "unknown": 0, "other_repo": 1}
    assert doc["revert"]["unresolved"] == dict.fromkeys(REASONS, 0) == doc["confirmed"]["unresolved"]
    assert doc["labeled"]["issue_repairs"] == 1 and doc["labeled"]["near_misses"] == r.MIXED["near_misses"]
    assert "issue_repairs" not in doc["revert"] and "near_misses" not in doc["confirmed"]


def test_c8_108_versions_are_the_three_installed_versions() -> None:
    import poisson_repairs

    doc = r.result(r.young_case(), earlier="")
    assert doc["versions"] == {"poisson-repairs": poisson_repairs.__version__, "poisson-graph": version("poisson-graph"), "poisson-prove": version("poisson-prove")}
    assert doc["versions"]["poisson-repairs"] == version("poisson-repairs")


@pytest.mark.parametrize("window, min_lines", [(30, 1), (45, 3), (7, 2)])
def test_c8_108_window_days_and_min_lines_are_the_settings(window: int, min_lines: int) -> None:
    doc = r.result(r.inputs(r.mixed_case().collected.document.landings, window=window, min_lines=min_lines), earlier="")
    assert (doc["window_days"], doc["min_lines"]) == (window, min_lines)
    assert type(doc["window_days"]) is int and type(doc["min_lines"]) is int


@pytest.mark.parametrize("case", sorted(CHECKED))
def test_c8_108_by_class_has_all_three_classes_each_with_the_engines_counts(case: str) -> None:
    given, _, doc, linked, _ = counted(case)
    by_class = r.tallies(given, linked, "class")
    read = given.collected.github == "read"
    assert sorted(doc["by_class"]) == sorted(d.CLASSES) == ["docs", "product", "tests_ci"]
    for cls in d.CLASSES:
        assert doc["by_class"][cls] == {
            "labeled": r.tally_rate(by_class[("labeled", cls)]) if read and ("labeled", cls) in by_class else None,
            "revert": r.tally_rate(by_class[("revert", cls)]) if ("revert", cls) in by_class else None,
            "confirmed": r.tally_rate(by_class[("confirmed", cls)]) if ("confirmed", cls) in by_class else None,
        }


def test_c8_108_by_node_is_null_when_no_landing_has_a_node() -> None:
    for given in (r.young_case(), no_nodes(r.mixed_case()), r.offline(no_nodes(r.mixed_case()))):
        assert all(one.nodes == () for one in given.collected.document.landings)
        doc = r.result(given, earlier=None)
        assert "by_node" in doc and doc["by_node"] is None


@pytest.mark.parametrize("offline", [False, True])
def test_c8_108_by_node_holds_none_when_some_landing_has_a_node_and_another_has_not(offline: bool) -> None:
    given = r.offline(r.mixed_case()) if offline else r.mixed_case()
    linked, _, _ = r.engine(given, inferred=False)
    by_node = r.tallies(given, linked, "node")
    groups = sorted({group for _, group in by_node})
    assert groups == ["(none)", "agent", "pricing"]
    doc = r.result(given, earlier=None)
    assert sorted(doc["by_node"]) == groups
    for group in groups:
        assert doc["by_node"][group] == {"labeled": None if offline else r.tally_rate(by_node[("labeled", group)]), "revert": r.tally_rate(by_node[("revert", group)]), "confirmed": r.tally_rate(by_node[("confirmed", group)])}


def test_c8_108_by_node_has_no_none_group_when_every_landing_has_a_node() -> None:
    landings = [r.landing(0, r.BASE, pr=1, nodes=("agent",)), r.landing(1, r.BASE + r.DAY, pr=2, repairs=[1], nodes=("agent", "pricing")), r.landing(2, r.BASE + 40 * r.DAY, pr=3, nodes=("pricing",))]
    doc = r.result(r.inputs(landings), earlier="")
    assert sorted(doc["by_node"]) == ["agent", "pricing"]


def times_in(doc: dict[str, Any]) -> list[str]:
    found = [doc["as_of"]]
    for period in doc["periods"] or []:
        found += [period[key] for key in ("from", "to") if period[key] is not None]
    for one in doc["comparisons"] or []:
        found += [one[key] for key in ("at", "first_seen") if one[key] is not None]
    return found


@pytest.mark.parametrize("case", sorted(CHECKED))
def test_c8_108_every_time_is_in_utc_with_z_as_the_landings_document_writes_one(case: str) -> None:
    given, inferred, doc, _, _ = counted(case)
    as_of = max(one.at for one in given.collected.document.landings)
    assert doc["as_of"] == r.stamp(as_of)
    found = times_in(doc)
    for one in found:
        assert SECOND.fullmatch(one), one
    changes = given.settings.process_changes
    if changes and doc["comparisons"] is not None:
        assert [one["at"] for one in doc["comparisons"]] == [r.stamp(change.at) for change in changes]
        assert doc["periods"][0]["from"] is None and doc["periods"][-1]["to"] is None
        assert [period["from"] for period in doc["periods"][1:]] == [r.stamp(change.at) for change in changes]
    # The landings document writes the same instant the same way.
    assert f'"at":"{doc["as_of"]}"' in d.to_json(given.collected.document).replace(" ", "")


def test_c8_108_a_time_given_with_an_offset_or_a_fraction_is_written_in_the_same_form() -> None:
    east = dt.timezone(dt.timedelta(hours=9))
    landings = [
        r.landing(0, dt.datetime(2024, 3, 1, 9, 0, 0, tzinfo=east), pr=1),
        r.landing(1, dt.datetime(2024, 3, 2, 9, 0, 0, tzinfo=east), pr=2, repairs=[1]),
        r.landing(2, dt.datetime(2024, 4, 20, 9, 30, 0, tzinfo=east), pr=3),
    ]
    at = dt.datetime(2024, 3, 1, 12, 0, 0, tzinfo=east)
    doc = r.result(r.inputs(landings, changes=[r.change("review at merge", at)]), earlier="")
    assert doc["as_of"] == "2024-04-20T00:30:00Z"
    assert doc["comparisons"][0]["at"] == "2024-03-01T03:00:00Z" == doc["periods"][1]["from"] == doc["periods"][0]["to"]
    assert doc["comparisons"][0]["first_seen"] == doc["as_of"]


@pytest.mark.parametrize("case", sorted(CHECKED))
def test_c8_108_a_whole_number_is_never_a_bool_and_a_share_is_k_over_n(case: str) -> None:
    _, _, doc, _, _ = counted(case)
    check_shape(doc)

    def rates(value: Any) -> list[dict[str, Any]]:
        if isinstance(value, dict):
            own = [value] if set(RATE) <= set(value) else []
            return own + [found for inner in value.values() for found in rates(inner)]
        if isinstance(value, list):
            return [found for inner in value for found in rates(inner)]
        return []

    found = rates(doc)
    assert found or doc["landings"]["matured"] == 0
    for rate in found:
        assert rate["share"] == rate["k"] / rate["n"] and rate["lo"] <= rate["share"] <= rate["hi"]
        assert rate == r.rate(rate["k"], rate["n"])


@pytest.mark.parametrize("case", ["mixed", "mixed, inference on", "mixed, offline"])
def test_c8_108_new_links_are_the_engines_links_in_its_order_with_each_field(case: str) -> None:
    given, inferred, doc, linked, _ = counted(case)
    document = given.collected.document
    pr = {one.id: one.pr for one in document.landings}
    held = {}
    for basis in d.BASES:
        own = tuple(link for link in linked.links if link.basis == basis)
        for escape in d.escapes(own, landings=document.landings, releases=document.releases).escapes:
            held[(escape.link.repairing, escape.link.repaired, basis)] = escape.release
    wanted = [
        {"from": link.repairing, "to": link.repaired, "from_pr": pr[link.repairing], "to_pr": pr[link.repaired], "basis": link.basis, "class": link.cls,
         "days": link.days, "escape": held.get((link.repairing, link.repaired, link.basis))}
        for link in linked.links
    ]
    assert doc["new_links"] == wanted and len(wanted) >= 4
    assert {link["basis"] for link in doc["new_links"]} == ({"labeled", "revert", "confirmed", "inferred"} if inferred else {"revert", "confirmed"} if case.endswith("offline") else {"labeled", "revert", "confirmed"})
    assert any(link["escape"] == "v1.0.0" for link in doc["new_links"])
