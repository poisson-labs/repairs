"""The dashboard's call: nine public names, keyword-only arguments with no default, frozen
records, and a `render` that touches nothing outside what it is given (C8.58)."""

from __future__ import annotations

import builtins
import dataclasses
import inspect
import json
import locale
import os
import random
import socket
import subprocess
from pathlib import Path
from typing import Any

import pytest

import repairs_dashboard as db
import repairs_local as lv
from test_c8_as_of import ClockRead, no_clock


def test_c8_58_the_public_names_are_exactly_the_nine() -> None:
    m = db.dash()
    assert sorted(m.__all__) == sorted(db.NAMES) and len(m.__all__) == 9
    for name in db.NAMES:
        assert hasattr(m, name), name


def test_c8_58_the_reasons_and_the_private_line_have_their_values() -> None:
    m = db.dash()
    assert m.DASHBOARD_REASONS == db.REASONS and len(m.DASHBOARD_REASONS) == 13
    assert type(m.DASHBOARD_REASONS) is tuple
    assert m.PRIVATE_LINE == "Private: holds model data"
    assert issubclass(m.DashboardError, Exception)


@pytest.mark.parametrize(
    "name, first, rest",
    [
        ("load_results", "text", ("repo", "branch")),
        ("load_private", "text", ("kind",)),
        ("render", "results", ("by_model", "cost")),
        ("write", "source", ("out", "by_model", "cost", "repo", "branch")),
    ],
)
def test_c8_58_every_argument_after_the_first_is_keyword_only_with_no_default(name: str, first: str, rest: tuple[str, ...]) -> None:
    params = list(inspect.signature(getattr(db.dash(), name)).parameters.values())
    assert [param.name for param in params] == [first, *rest]
    assert params[0].kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    for param in params:
        assert param.default is inspect.Parameter.empty, param.name
    for param in params[1:]:
        assert param.kind is inspect.Parameter.KEYWORD_ONLY, param.name


def test_c8_58_a_call_that_leaves_an_argument_out_is_a_type_error(tmp_path: Path) -> None:
    m = db.dash()
    made = db.Files(tmp_path)
    results = db.load([db.line(0)])
    for call in (
        lambda: m.load_results(db.text([db.line(0)])),
        lambda: m.load_results(db.text([db.line(0)]), repo=None),
        lambda: m.load_results(db.text([db.line(0)]), None, None),
        lambda: m.load_private(db.blob(db.cost())),
        lambda: m.load_private(db.blob(db.cost()), "cost"),
        lambda: m.render(results),
        lambda: m.render(results, by_model=None),
        lambda: m.render(results, None, None),
        lambda: m.write(made.source, out=made.out, by_model=None, repo=None, branch=None),
        lambda: m.write(made.source, out=made.out, by_model=None, cost=None),
        lambda: m.write(made.source, made.out, None, None, None, None),
    ):
        with pytest.raises(TypeError):
            call()
    assert not made.out.exists()


def test_c8_58_the_two_records_are_frozen_and_built_with_keywords_only() -> None:
    m = db.dash()
    for record, fields in ((m.Results, ("repo", "branch", "lines")), (m.Written, ("lines", "private"))):
        assert dataclasses.is_dataclass(record)
        assert tuple(field.name for field in dataclasses.fields(record)) == fields
    results = m.Results(repo="acme/shop", branch="main", lines=())
    written = m.Written(lines=3, private=False)
    with pytest.raises(TypeError):
        m.Results("acme/shop", "main", ())
    with pytest.raises(TypeError):
        m.Written(3, False)
    with pytest.raises(dataclasses.FrozenInstanceError):
        results.repo = "other/thing"  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        written.lines = 4  # type: ignore[misc]


@pytest.mark.parametrize("as_text", (False, True), ids=("bytes", "str"))
def test_c8_58_load_results_returns_the_series_and_its_lines_in_file_order(as_text: bool) -> None:
    m = db.dash()
    lines = [db.rich(2), db.line(0), db.rich(1)]
    data: Any = db.text(lines)
    got = m.load_results(data.decode("ascii") if as_text else data, repo=None, branch=None)
    assert isinstance(got, m.Results)
    assert (got.repo, got.branch) == ("acme/shop", "main")
    assert type(got.lines) is tuple and list(got.lines) == lines


def test_c8_58_a_series_written_in_two_cases_takes_the_slug_of_its_last_line() -> None:
    lines = [db.line(0, repo="Acme/Shop"), db.line(1, repo="acme/shop"), db.line(2, repo="ACME/shop")]
    assert db.load(lines).repo == "ACME/shop"
    assert db.load(lines[:2]).repo == "acme/shop"
    assert db.load(lines, repo="acme/SHOP", branch="main").repo == "ACME/shop"
    made = db.page(lines)
    assert made.fact("Repo") == "ACME/shop" and made.title == "Repairs dashboard, ACME/shop, main"


def test_c8_58_a_repo_without_a_branch_is_refused_and_a_branch_alone_is_not() -> None:
    assert db.refusal(lambda: db.load([db.line(0)], repo="acme/shop", branch=None)) == ("series", db.SERIES)
    assert db.load([db.line(0)], repo=None, branch="main") == db.load([db.line(0)], repo="acme/shop", branch="main")


@pytest.mark.parametrize("kind", ("by-model", "cost"))
@pytest.mark.parametrize("as_text", (False, True), ids=("bytes", "str"))
def test_c8_58_load_private_returns_the_document_parsed(kind: str, as_text: bool) -> None:
    document = db.by_model() if kind == "by-model" else db.cost()
    data: Any = db.blob(document)
    got = db.dash().load_private(data.decode("ascii") if as_text else data, kind=kind)
    assert type(got) is dict and got == document


@pytest.mark.parametrize("kind", ("results", "by_model", "model", "", "COST", "by-model/1"))
def test_c8_58_load_private_with_another_kind_is_a_value_error(kind: str) -> None:
    for document in (db.by_model(), db.cost(), db.line(0)):
        with pytest.raises(ValueError) as caught:
            db.dash().load_private(db.blob(document), kind=kind)
        assert not isinstance(caught.value, db.dash().DashboardError)


def test_c8_58_a_wrong_type_for_an_argument_is_a_type_error(tmp_path: Path) -> None:
    m = db.dash()
    made = db.Files(tmp_path, by_model=db.by_model(), cost=db.cost())
    data = db.text([db.line(0)])
    results = db.load(data)
    for call in (
        lambda: m.load_results(5, repo=None, branch=None),
        lambda: m.load_results(None, repo=None, branch=None),
        lambda: m.load_results([data], repo=None, branch=None),
        lambda: m.load_results(data, repo=5, branch="main"),
        lambda: m.load_results(data, repo="acme/shop", branch=5),
        lambda: m.load_results(data, repo=b"acme/shop", branch=b"main"),
        lambda: m.load_private(5, kind="cost"),
        lambda: m.load_private(None, kind="by-model"),
        lambda: m.load_private(db.blob(db.cost()), kind=5),
        lambda: m.load_private(db.blob(db.cost()), kind=None),
        lambda: m.render(None, by_model=None, cost=None),
        lambda: m.render(data, by_model=None, cost=None),
        lambda: m.render({"repo": "acme/shop", "branch": "main", "lines": ()}, by_model=None, cost=None),
        lambda: m.render(results, by_model="by-model", cost=None),
        lambda: m.render(results, by_model=None, cost=5),
        lambda: m.write(5, out=made.out, by_model=None, cost=None, repo=None, branch=None),
        lambda: m.write(None, out=made.out, by_model=None, cost=None, repo=None, branch=None),
        lambda: m.write(made.source, out=5, by_model=None, cost=None, repo=None, branch=None),
        lambda: m.write(made.source, out=None, by_model=None, cost=None, repo=None, branch=None),
        lambda: m.write(made.source, out=made.out, by_model=5, cost=None, repo=None, branch=None),
        lambda: m.write(made.source, out=made.out, by_model=None, cost=5, repo=None, branch=None),
        lambda: m.write(made.source, out=made.out, by_model=None, cost=None, repo=5, branch="main"),
        lambda: m.write(made.source, out=made.out, by_model=None, cost=None, repo="acme/shop", branch=5),
    ):
        with pytest.raises(TypeError):
            call()
    assert not made.out.exists()


def test_c8_58_render_returns_one_str_ending_in_a_newline() -> None:
    got = db.html_of([db.rich(0), db.rich(1)], by_model=db.by_model(), cost=db.cost())
    assert type(got) is str and got.endswith("</html>\n") and not got.endswith("\n\n")


def test_c8_58_render_given_no_line_is_refused_as_empty() -> None:
    m = db.dash()
    for by_model, cost in ((None, None), (db.private(db.by_model(), "by-model"), db.private(db.cost(), "cost"))):
        assert db.refusal(lambda: m.render(m.Results(repo="acme/shop", branch="main", lines=()), by_model=by_model, cost=cost)) == ("empty", db.EMPTY)


class Touched(AssertionError):
    pass


def _refuse(what: str) -> Any:
    def raiser(*args: Any, **more: Any) -> Any:
        raise Touched(f"render used {what}")

    return raiser


class _NoEnvironment(dict):  # type: ignore[type-arg]
    def _no(self, *args: Any, **more: Any) -> Any:
        raise Touched("render read the environment")

    __getitem__ = get = __contains__ = __iter__ = keys = items = values = copy = _no  # type: ignore[assignment]


def sealed(patch: pytest.MonkeyPatch) -> None:
    """The clock, files, the environment, the locale, random numbers, programs and connections all raise."""
    no_clock(patch)
    patch.setattr(builtins, "open", _refuse("open"))
    patch.setattr(os, "open", _refuse("os.open"))
    patch.setattr(os, "environ", _NoEnvironment())
    patch.setattr(os, "getenv", _refuse("the environment"))
    for name in ("setlocale", "getlocale", "localeconv", "getpreferredencoding", "format_string", "str"):
        patch.setattr(locale, name, _refuse("the locale"))
    for name in ("random", "randint", "randrange", "choice", "getrandbits", "shuffle", "sample", "uniform", "seed"):
        patch.setattr(random, name, _refuse("a random number"))
    patch.setattr(os, "urandom", _refuse("a random number"))
    for name in ("Popen", "run", "call", "check_call", "check_output"):
        patch.setattr(subprocess, name, _refuse("a program"))
    patch.setattr(os, "system", _refuse("a program"))
    patch.setattr(socket.socket, "connect", _refuse("a connection"))
    patch.setattr(socket.socket, "connect_ex", _refuse("a connection"))
    patch.setattr(socket, "create_connection", _refuse("a connection"))
    patch.setattr(socket, "getaddrinfo", _refuse("a name lookup"))


def test_c8_58_the_seal_does_stop_each_of_them(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # The control: under the seal each of these raises.
    import datetime as dt
    import time

    with monkeypatch.context() as patch:
        sealed(patch)
        for ask in (
            lambda: open(tmp_path / "x", "w"), lambda: os.environ["HOME"], lambda: os.environ.get("TZ"), lambda: os.getenv("LANG"),
            lambda: locale.setlocale(locale.LC_ALL, ""), random.random, lambda: subprocess.run(["true"]), lambda: socket.create_connection(("127.0.0.1", 9)),
        ):
            with pytest.raises(Touched):
                ask()
        for ask in (time.time, dt.datetime.now, lambda: time.strftime("%Y")):
            with pytest.raises(ClockRead):
                ask()


@pytest.mark.parametrize("private", (False, True), ids=("public", "private"))
def test_c8_58_render_returns_the_page_with_everything_outside_it_made_to_raise(monkeypatch: pytest.MonkeyPatch, private: bool) -> None:
    m = db.dash()
    results = db.load([db.rich(0), db.changed(db.rich(1), window_days=45), db.rich(2)])
    by_model = db.private(db.by_model(), "by-model") if private else None
    cost = db.private(db.cost(), "cost") if private else None
    plain = m.render(results, by_model=by_model, cost=cost)
    with monkeypatch.context() as patch:
        sealed(patch)
        again = m.render(results, by_model=by_model, cost=cost)
    assert again == plain and db.Page(again).has("limits")
    assert (db.PRIVATE_LINE in again) is private


def test_c8_58_only_write_opens_a_file(tmp_path: Path) -> None:
    m = db.dash()
    made = db.Files(tmp_path, [db.rich(0)], by_model=db.by_model(), cost=db.cost())
    data, model, cost = made.source.read_bytes(), made.by_model.read_bytes(), made.cost.read_bytes()  # type: ignore[union-attr]
    with lv.opened() as seen:
        results = m.load_results(data, repo=None, branch=None)
        m.render(results, by_model=m.load_private(model, kind="by-model"), cost=m.load_private(cost, kind="cost"))
    assert [name for name in seen if name.startswith(str(tmp_path))] == []
    with lv.opened() as seen:
        made.write()
    assert str(made.source) in seen and str(made.by_model) in seen and str(made.cost) in seen


@pytest.mark.parametrize("private", (False, True), ids=("public", "private"))
def test_c8_58_write_returns_the_count_of_the_series_lines_and_whether_the_page_is_private(tmp_path: Path, private: bool) -> None:
    m = db.dash()
    lines = [db.line(0), db.line(1), db.line(2, repo="other/thing"), db.line(3)]
    made = db.Files(tmp_path, lines, cost=db.cost() if private else None)
    got = made.write(repo="acme/shop", branch="main")
    assert got == m.Written(lines=3, private=private)
    assert type(got.lines) is int and type(got.private) is bool
    assert made.out.read_bytes().decode("ascii") == db.html_of(lines, cost=db.cost() if private else None, repo="acme/shop", branch="main")


def test_c8_58_write_takes_a_str_or_a_path_for_each_file(tmp_path: Path) -> None:
    made = db.Files(tmp_path, by_model=db.by_model(), cost=db.cost())
    m = db.dash()
    m.write(str(made.source), out=str(made.out), by_model=str(made.by_model), cost=str(made.cost), repo=None, branch=None)
    first = made.out.read_bytes()
    made.out.unlink()
    m.write(made.source, out=made.out, by_model=made.by_model, cost=made.cost, repo=None, branch=None)
    assert made.out.read_bytes() == first and first.endswith(b"</html>\n")


def test_c8_58_a_refusal_is_a_dashboard_error_whose_text_is_its_one_sentence() -> None:
    m = db.dash()
    with pytest.raises(m.DashboardError) as caught:
        db.load(b"")
    assert caught.value.reason == "empty" and str(caught.value) == db.EMPTY_FILE
    assert json.dumps(caught.value.reason) == '"empty"'
