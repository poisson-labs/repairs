"""The call: `poisson_repairs.report`'s names, signatures, records and refusals, and a `report`
that runs no program, opens no file or connection and reads no clock (C8.92)."""

from __future__ import annotations

import dataclasses
import datetime as dt
import inspect
import json
from importlib.metadata import version
from pathlib import Path
from typing import Any

import pytest

import repairs_report as r
import repairs_world as w

NAMES = (
    "RESULT_FORMAT", "CANDIDATE_FORMAT", "REPORT_REASONS", "WORDS", "DEFAULT_WINDOW_DAYS", "DEFAULT_MIN_LINES", "ReportError",
    "ProcessChange", "Settings", "Inputs", "Report", "Candidate", "load_settings", "load_pairs", "gather", "report", "render",
    "candidates", "confirm",
)
REASONS = ("empty", "config", "confirmed", "suggestions", "results", "newer_results", "pair", "git")
RECORDS = {
    "ProcessChange": ("name", "at"),
    "Settings": ("window_days", "min_lines", "process_changes"),
    "Inputs": ("collected", "settings", "confirmed", "suggestions"),
    "Report": ("inputs", "linked", "suggested", "line"),
    "Candidate": ("repairing", "repairing_pr", "repaired", "repaired_pr", "days", "lines"),
}

A, B = r.ident(1), r.ident(0)


def test_c8_92_the_public_names_are_exactly_the_nineteen() -> None:
    rp = r.rp()
    assert sorted(rp.__all__) == sorted(NAMES)
    assert len(rp.__all__) == 19 and len(set(rp.__all__)) == 19
    assert [name for name in NAMES if not hasattr(rp, name)] == []


def test_c8_92_the_five_constants_and_the_reasons_are_as_stated() -> None:
    rp = r.rp()
    assert rp.RESULT_FORMAT == "poisson-repairs.result/1"
    assert rp.CANDIDATE_FORMAT == "poisson-repairs.candidate/1"
    assert rp.WORDS == ("too small to tell", "lower", "higher", "no significant change")
    assert rp.DEFAULT_WINDOW_DAYS == 30 and type(rp.DEFAULT_WINDOW_DAYS) is int
    assert rp.DEFAULT_MIN_LINES == 1 and type(rp.DEFAULT_MIN_LINES) is int
    assert rp.REPORT_REASONS == REASONS
    assert issubclass(rp.ReportError, Exception)


@pytest.mark.parametrize(("name", "first", "rest"), [
    ("gather", "checkout", ("repo", "branch", "github")),
    ("report", "inputs", ("inferred", "earlier")),
    ("load_pairs", "text", ("kind",)),
    ("confirm", "checkout", ("branch", "repairing", "repaired")),
])
def test_c8_92_every_argument_after_the_first_is_keyword_only_with_no_default(name: str, first: str, rest: tuple[str, ...]) -> None:
    params = list(inspect.signature(getattr(r.rp(), name)).parameters.values())
    assert [p.name for p in params] == [first, *rest]
    assert params[0].kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    assert [p.kind for p in params[1:]] == [inspect.Parameter.KEYWORD_ONLY] * len(rest)
    assert all(p.default is inspect.Parameter.empty for p in params)


@pytest.mark.parametrize(("name", "only"), [("load_settings", "text"), ("render", "report"), ("candidates", "inputs")])
def test_c8_92_the_one_argument_functions_take_one_argument(name: str, only: str) -> None:
    params = list(inspect.signature(getattr(r.rp(), name)).parameters.values())
    assert [p.name for p in params] == [only]
    assert params[0].default is inspect.Parameter.empty


@pytest.mark.parametrize("name", sorted(RECORDS))
def test_c8_92_the_records_are_frozen_and_built_with_keywords_only(name: str) -> None:
    record = getattr(r.rp(), name)
    assert dataclasses.is_dataclass(record)
    fields = dataclasses.fields(record)
    assert tuple(field.name for field in fields) == RECORDS[name]
    assert all(field.kw_only for field in fields)
    assert all(field.default is dataclasses.MISSING and field.default_factory is dataclasses.MISSING for field in fields)
    assert record.__dataclass_params__.frozen is True


def test_c8_92_a_record_cannot_be_built_by_position_or_changed() -> None:
    rp = r.rp()
    at = dt.datetime(2026, 12, 10, tzinfo=dt.timezone.utc)
    with pytest.raises(TypeError):
        rp.ProcessChange("review at merge", at)
    with pytest.raises(TypeError):
        rp.Settings(30, 1, ())
    one = rp.ProcessChange(name="review at merge", at=at)
    with pytest.raises(dataclasses.FrozenInstanceError):
        one.name = "other"  # type: ignore[misc]
    chosen = rp.Settings(window_days=30, min_lines=1, process_changes=(one,))
    with pytest.raises(dataclasses.FrozenInstanceError):
        chosen.window_days = 45  # type: ignore[misc]
    assert hash(one) == hash(rp.ProcessChange(name="review at merge", at=at))


def test_c8_92_a_report_holds_its_inputs_the_engines_links_the_suggested_pairs_and_the_line() -> None:
    given = r.mixed_case()
    given = r.rp().Inputs(
        collected=given.collected, settings=given.settings, confirmed=given.confirmed, suggestions=((r.ident(20), r.ident(3)), (r.ident(17), r.ident(0))),
    )
    made = r.run(given, inferred=True)
    assert isinstance(made, r.rp().Report)
    assert made.inputs is given or made.inputs == given
    linked, _, _ = r.engine(given, inferred=True)
    assert made.linked == linked
    assert made.suggested == ((r.ident(20), r.ident(3)),) and isinstance(made.suggested, tuple)
    assert isinstance(made.line, str) and "\n" not in made.line
    doc = json.loads(made.line)
    assert made.line == json.dumps(doc, sort_keys=True, ensure_ascii=True, allow_nan=False)
    assert doc["schema"] == "poisson-repairs.result/1"
    assert (doc["repo"], doc["branch"], doc["head"]) == ("acme/shop", "main", r.ident(25))
    text = r.rp().render(made)
    assert isinstance(text, str) and text.endswith("\n")


def test_c8_92_the_line_names_the_three_installed_versions() -> None:
    import poisson_repairs

    doc = r.result(r.mixed_case())
    assert doc["versions"] == {
        "poisson-repairs": poisson_repairs.__version__, "poisson-graph": version("poisson-graph"), "poisson-prove": version("poisson-prove"),
    }
    assert version("poisson-repairs") == poisson_repairs.__version__


def test_c8_92_report_runs_no_program_opens_no_file_or_connection_and_reads_no_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    import builtins
    import os
    import socket
    import subprocess
    import time

    given = r.mixed_case()
    first = r.run(given, inferred=True, earlier="")
    plain = r.rp().render(first)

    def refuse(what: str) -> Any:
        def raiser(*args: Any, **more: Any) -> Any:
            raise AssertionError(f"report used {what}")

        return raiser

    with monkeypatch.context() as patch:
        patch.setattr(builtins, "open", refuse("open"))
        patch.setattr(os, "open", refuse("os.open"))
        patch.setattr(subprocess, "Popen", refuse("subprocess"))
        patch.setattr(subprocess, "run", refuse("subprocess"))
        patch.setattr(os, "system", refuse("os.system"))
        for name in ("time", "time_ns"):
            patch.setattr(time, name, refuse("the clock"))
        patch.setattr(socket.socket, "connect", refuse("a connection"))
        patch.setattr(socket.socket, "connect_ex", refuse("a connection"))
        patch.setattr(socket, "create_connection", refuse("a connection"))
        patch.setattr(socket, "getaddrinfo", refuse("a name lookup"))
        again = r.rp().report(given, inferred=True, earlier="")
        text = r.rp().render(again)
    assert isinstance(again, r.rp().Report)
    assert again.line == first.line and text == plain
    assert json.loads(again.line)["schema"] == "poisson-repairs.result/1"


def test_c8_92_as_of_is_the_latest_landing_time_and_never_the_clock() -> None:
    # The times step back by an hour at the head: the latest landing is not the last one.
    built = [r.landing(0, r.BASE, pr=1), r.landing(1, r.BASE + 2 * r.HOUR, pr=2), r.landing(2, r.BASE + r.HOUR, pr=3)]
    doc = r.result(r.inputs(built))
    assert doc["as_of"] == r.stamp(r.BASE + 2 * r.HOUR) == "2024-03-01T02:00:00Z"
    assert doc["head"] == r.ident(2)
    # Years before today, the same inputs give the same line.
    assert r.run(r.inputs(built)).line == r.run(r.inputs(built)).line


def test_c8_92_a_wrong_type_for_an_argument_is_a_type_error() -> None:
    rp = r.rp()
    given = r.mixed_case()
    for call in (
        lambda: rp.report(None, inferred=False, earlier=None),
        lambda: rp.report("inputs", inferred=False, earlier=None),
        lambda: rp.report(given.collected, inferred=False, earlier=None),
        lambda: rp.report(given, inferred="yes", earlier=None),
        lambda: rp.report(given, inferred=None, earlier=None),
        lambda: rp.report(given, inferred=False, earlier=7),
        lambda: rp.report(given, inferred=False, earlier=["a line"]),
        lambda: rp.load_settings(7),
        lambda: rp.load_settings(["[report]"]),
        lambda: rp.load_pairs(7, kind="confirmed"),
        lambda: rp.load_pairs("", kind=7),
        lambda: rp.render("a report"),
        lambda: rp.render(given),
        lambda: rp.candidates("inputs"),
        lambda: rp.candidates(given.collected),
        lambda: rp.confirm(7, branch=None, repairing=A, repaired=B),
        lambda: rp.confirm(".", branch=7, repairing=A, repaired=B),
        lambda: rp.confirm(".", branch=None, repairing=7, repaired=B),
        lambda: rp.gather(7, repo=None, branch=None, github=None),
        lambda: rp.gather(".", repo=None, branch=None, github="token"),
    ):
        with pytest.raises(TypeError):
            call()


def test_c8_92_a_collect_error_passes_through_gather_unchanged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import poisson_repairs.collect as c

    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    empty = tmp_path / "not-a-repository"
    empty.mkdir()
    with pytest.raises(c.CollectError) as caught:
        r.rp().gather(empty, repo="acme/shop", branch="main", github=None)
    assert caught.value.reason == "not_a_checkout"
    assert not isinstance(caught.value, r.rp().ReportError)
    with pytest.raises(c.CollectError) as direct:
        c.collect(empty, repo="acme/shop", branch="main", github=None)
    assert str(caught.value) == str(direct.value)
    with pytest.raises(c.CollectError) as slug:
        r.rp().gather(tmp_path, repo="not a slug", branch="main", github=None)
    assert slug.value.reason == "repo"


def test_c8_92_gather_reads_the_settings_and_the_confirmed_file_at_the_head_and_the_suggestions_in_the_tree(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    first = repo.commit("Start the shop", {"src/app.py": w.lines("app", 4)})
    second = repo.commit("Change the app", {"src/app.py": w.lines("app", 5)})
    pair = json.dumps({"from": second, "to": first}) + "\n"
    repo.commit("Settings", {
        ".poisson/repairs.toml": '[report]\nwindow_days = 45\nmin_lines = 2\n\n[[process_change]]\nname = "review at merge"\nat = 2026-12-10T09:00:00+09:00\n',
        ".poisson/repairs/confirmed.jsonl": pair,
    })
    third = repo.commit("Another", {"src/app.py": w.lines("app", 6)})
    repo.write(".poisson/repairs/suggestions.jsonl", json.dumps({"from": third, "to": first}) + "\n")
    rp = r.rp()
    got = rp.gather(repo.root, repo="acme/shop", branch="main", github=None)
    assert isinstance(got, rp.Inputs)
    assert got.collected.github == "not_read" and got.collected.document.head == third
    assert got.settings == rp.Settings(
        window_days=45, min_lines=2, process_changes=(rp.ProcessChange(name="review at merge", at=dt.datetime(2026, 12, 10, tzinfo=dt.timezone.utc)),),
    )
    assert got.confirmed == ((second, first),) and got.suggestions == ((third, first),)
    assert got.collected == w.collect(repo, github=None)
    # A folder inside the repository is the same checkout.
    inside = rp.gather(repo.root / "src", repo="acme/shop", branch="main", github=None)
    assert inside == got


def test_c8_92_gather_with_no_file_gives_the_defaults(tmp_path: Path) -> None:
    repo = w.Repo(tmp_path / "shop")
    repo.commit("Start the shop", {"src/app.py": w.lines("app", 4)})
    rp = r.rp()
    got = rp.gather(repo.root, repo=None, branch=None, github=None)
    assert got.settings == rp.load_settings(None) and got.confirmed == () and got.suggestions == ()
    assert got.collected.document.repo == "acme/shop" and got.collected.document.branch == "main"


# --- pairs files ----------------------------------------------------------------------------------------


def pairs(text: Any, kind: str = "confirmed") -> Any:
    return r.rp().load_pairs(text, kind=kind)


def row(a: str, b: str) -> str:
    return json.dumps({"from": a, "to": b}) + "\n"


def test_c8_92_load_pairs_reads_each_pair_once_in_file_order() -> None:
    c, d = r.ident(5), r.ident(4)
    text = row(A, B) + row(c, d) + row(A, B) + row(c, B)
    for kind in ("confirmed", "suggestions"):
        assert pairs(text, kind) == ((A, B), (c, d), (c, B))
        assert pairs(text.encode("utf-8"), kind) == ((A, B), (c, d), (c, B))
        assert pairs(None, kind) == () and pairs("", kind) == () and pairs(b"", kind) == ()
    assert pairs(json.dumps({"to": B, "from": A}) + "\n") == ((A, B),)
    assert isinstance(pairs(text), tuple) and all(isinstance(pair, tuple) for pair in pairs(text))


@pytest.mark.parametrize("kind", ["confirmed", "suggestions"])
@pytest.mark.parametrize(("text", "line"), [
    (row(A, B)[:-1], None),
    (row(A, B) + row(A, B)[:-1], None),
    (b"\xff\xfe" + row(A, B).encode(), None),
    (row(A, B) + "QXSECRET not json\n", 2),
    ("QXSECRET\n" + row(A, B), 1),
    (row(A, B) + row(A, B) + "\n", 3),
    ("\n", 1),
    (json.dumps([A, B]) + "\n", 1),
    (json.dumps({"from": A, "to": B, "name": "QXSECRET"}) + "\n", 1),
    (json.dumps({"from": A, "to": B, "note": "QXSECRET"}) + "\n", 1),
    (row(A, B) + json.dumps({"from": A}) + "\n", 2),
    (json.dumps({"to": B}) + "\n", 1),
    (json.dumps({"from": A[:12], "to": B}) + "\n", 1),
    (json.dumps({"from": A.upper(), "to": B}) + "\n", 1),
    (json.dumps({"from": A, "to": 7}) + "\n", 1),
    (json.dumps({"from": A, "to": B + "0"}) + "\n", 1),
    (json.dumps({"from": "QXSECRET", "to": B}) + "\n", 1),
    (row(A, B) * 3 + "{}\n", 4),
])
def test_c8_92_a_pairs_file_that_breaks_the_form_is_refused_with_its_kind(kind: str, text: Any, line: int | None) -> None:
    rp = r.rp()
    with pytest.raises(rp.ReportError) as caught:
        rp.load_pairs(text, kind=kind)
    assert caught.value.reason == kind
    said = w.said(caught.value)
    assert "QXSECRET" not in said and A not in said and B not in said
    assert "\n" not in str(caught.value)
    if line is not None:
        assert r.whole_numbers(str(caught.value)) == [line], str(caught.value)


def test_c8_92_a_pairs_file_over_one_mebibyte_is_refused() -> None:
    rp = r.rp()
    each = row(A, B)
    under = each * (1024 * 1024 // len(each))
    assert len(under) <= 1024 * 1024
    assert pairs(under) == ((A, B),)
    over = each * (1024 * 1024 // len(each) + 1)
    assert len(over) > 1024 * 1024
    for kind in ("confirmed", "suggestions"):
        with pytest.raises(rp.ReportError) as caught:
            rp.load_pairs(over, kind=kind)
        assert caught.value.reason == kind
