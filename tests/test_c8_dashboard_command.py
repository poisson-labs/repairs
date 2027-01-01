"""The `dashboard` command, run as installed: its options, what it prints, and each refusal as
one line with nothing written (C8.125)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import pytest

import repairs_dashboard as db
import repairs_local as lv
import repairs_world as w

EARLIER = ("collect", "report", "candidates", "confirm", "append", "init", "sessions", "records", "by-model", "cost")
OPTIONS = ("--from", "--out", "--private", "--cost", "--repo", "--branch")


def home(tmp_path: Path) -> dict[str, str]:
    folder = tmp_path / "home"
    folder.mkdir(exist_ok=True)
    return {"HOME": str(folder), "USERPROFILE": str(folder)}


def run(made: db.Files, *more: Any, out: Any = None, args: list[Any] | None = None) -> w.Done:
    """The installed command, in its own interpreter."""
    words = made.args(out=out) if args is None else args
    return lv.cli(*words, *more, cwd=made.root, env=home(made.root.parent if made.root.name == "work" else made.root))


def test_c8_125_the_command_has_its_help_and_its_six_options(tmp_path: Path) -> None:
    done = lv.cli("dashboard", "--help", cwd=tmp_path)
    assert done.code == 0 and done.raw_err == b""
    for option in OPTIONS:
        assert option in done.out, option
    for option in ("--json", "--inferred", "--window-days", "--to", "--logs", "--records", "--landings"):
        assert option not in done.out, option


def test_c8_125_the_command_line_lists_dashboard_and_every_earlier_command(tmp_path: Path) -> None:
    done = lv.cli("--help", cwd=tmp_path)
    assert done.code == 0 and done.raw_err == b""
    for word in ("dashboard", *EARLIER):
        assert word in done.out, word


@pytest.mark.parametrize("command", EARLIER)
def test_c8_125_the_earlier_commands_are_still_there(tmp_path: Path, command: str) -> None:
    done = lv.cli(command, "--help", cwd=tmp_path)
    assert done.code == 0 and done.raw_err == b"" and done.out.strip()


def test_c8_125_a_run_that_writes_prints_one_line_and_exits_0(tmp_path: Path) -> None:
    made = db.Files(tmp_path, [db.rich(0), db.rich(1), db.rich(2)])
    done = run(made)
    assert (done.code, done.raw_out, done.raw_err) == (0, b"Wrote the dashboard from 3 results lines.\n", b"")
    assert made.out.read_bytes() == db.html_of([db.rich(0), db.rich(1), db.rich(2)]).encode("ascii")
    assert db.temporary(made.out.parent) == ["page.html"]


@pytest.mark.parametrize("case", ("--private", "--cost", "both"))
def test_c8_125_a_run_that_writes_a_private_page_prints_the_private_line(tmp_path: Path, case: str) -> None:
    given = {"--private": {"by_model": db.by_model()}, "--cost": {"cost": db.cost()}, "both": {"by_model": db.by_model(), "cost": db.cost()}}[case]
    made = db.Files(tmp_path, [db.rich(0)], **given)
    done = run(made)
    assert (done.code, done.raw_out, done.raw_err) == (0, b"Wrote the private dashboard from 1 results line. It holds model data: keep it out of any repo.\n", b"")
    assert made.out.read_bytes() == db.html_of([db.rich(0)], **given).encode("ascii")


def test_c8_160_one_line_is_one_results_line_in_the_command_and_on_the_page(tmp_path: Path) -> None:
    for count, words in ((1, "1 results line"), (2, "2 results lines")):
        lines = [db.rich(n) for n in range(count)]
        made = db.Files(tmp_path / str(count), lines)
        assert run(made).raw_out == f"Wrote the dashboard from {words}.\n".encode("ascii")
        private = db.Files(tmp_path / f"private-{count}", lines, by_model=db.by_model())
        assert run(private).raw_out == f"Wrote the private dashboard from {words}. It holds model data: keep it out of any repo.\n".encode("ascii")
        assert db.page(lines).section("lines").one("summary").text == f"The numbers behind the charts: {words}"


def test_c8_125_the_count_printed_is_the_series_and_the_two_options_choose_it(tmp_path: Path) -> None:
    lines = [db.rich(0), db.rich(1, repo="acme/store", branch="develop"), db.rich(2), db.rich(3), db.rich(4, repo="acme/store", branch="develop")]
    made = db.Files(tmp_path, lines)
    done = run(made, "--repo", "acme/store", "--branch", "develop")
    assert (done.code, done.raw_out, done.raw_err) == (0, b"Wrote the dashboard from 2 results lines.\n", b"")
    assert made.page().title == "Repairs dashboard, acme/store, develop"
    done = run(made, "--branch", "main", "--repo", "ACME/shop")
    assert (done.code, done.raw_out, done.raw_err) == (0, b"Wrote the dashboard from 3 results lines.\n", b"")
    assert made.page().title == "Repairs dashboard, acme/shop, main"


USAGE: dict[str, Callable[[db.Files], list[Any]]] = {
    "no --from": lambda made: ["dashboard", "--out", made.out],
    "no --out": lambda made: ["dashboard", "--from", made.source],
    "neither": lambda made: ["dashboard"],
    "--repo without --branch": lambda made: [*made.args(), "--repo", "acme/shop"],
    "--json": lambda made: [*made.args(), "--json"],
    "--inferred": lambda made: [*made.args(), "--inferred"],
    "--window-days": lambda made: [*made.args(), "--window-days", "30"],
    "--window-days=45": lambda made: [*made.args(), "--window-days=45"],
    "--from with no value": lambda made: ["dashboard", "--out", made.out, "--from"],
    "a word with no option": lambda made: [*made.args(), "extra"],
    "--to": lambda made: [*made.args(), "--to", "file:results.jsonl"],
}


@pytest.mark.parametrize("case", sorted(USAGE))
def test_c8_125_a_wrong_command_line_is_usage_and_exit_2(tmp_path: Path, case: str) -> None:
    made = db.Files(tmp_path, [db.rich(0)])
    before = lv.tree(tmp_path)
    done = run(made, args=USAGE[case](made))
    assert done.code == 2, (done.code, done.err)
    assert done.raw_out == b"" and "usage: poisson-repairs" in done.err and done.err.count("error:") == 1
    assert "Traceback" not in done.err
    assert "invalid choice" not in done.err, "the command is there, and it is its own options that are wrong"
    assert [name for name in lv.tree(tmp_path) if name != "home/"] == before
    assert not made.out.exists()


def test_c8_125_a_branch_without_a_repo_is_enough_and_writes_its_page(tmp_path: Path) -> None:
    made = db.Files(tmp_path, [db.rich(0), db.rich(1, branch="develop"), db.rich(2, branch="develop")])
    done = run(made, "--branch", "develop")
    assert (done.code, done.raw_out, done.raw_err) == (0, b"Wrote the dashboard from 2 results lines.\n", b"")
    assert made.page().title == "Repairs dashboard, acme/shop, develop"


def checkout_by_hand(made: db.Files) -> Path:
    folder = made.root / "shop"
    (folder / ".git").mkdir(parents=True)
    return folder / "page.html"


def as_folder(path: Path) -> None:
    path.unlink()
    path.mkdir()


#: One way to each reason: what to do to the inputs, any more words, and the sentence. `out` is where the page would go.
REFUSALS: dict[str, tuple[str, Callable[[Path], db.Files], Callable[[db.Files], list[Any]], str]] = {
    "missing: --from not there": ("missing", lambda root: db.Files(root), lambda made: (made.source.unlink(), [])[1], db.MISSING.format(option="--from")),
    "missing: --private not there": ("missing", lambda root: db.Files(root, by_model=db.by_model()), lambda made: (made.by_model.unlink(), [])[1], db.MISSING.format(option="--private")),  # type: ignore[union-attr]
    "missing: --cost not there": ("missing", lambda root: db.Files(root, cost=db.cost()), lambda made: (made.cost.unlink(), [])[1], db.MISSING.format(option="--cost")),  # type: ignore[union-attr]
    "unreadable: --from a folder": ("unreadable", lambda root: db.Files(root), lambda made: (as_folder(made.source), [])[1], db.UNREADABLE.format(option="--from")),
    "unreadable: --private a folder": ("unreadable", lambda root: db.Files(root, by_model=db.by_model()), lambda made: (as_folder(made.by_model), [])[1], db.UNREADABLE.format(option="--private")),  # type: ignore[arg-type]
    "unreadable: --cost a folder": ("unreadable", lambda root: db.Files(root, cost=db.cost()), lambda made: (as_folder(made.cost), [])[1], db.UNREADABLE.format(option="--cost")),  # type: ignore[arg-type]
    "results: a line that is not JSON": ("results", lambda root: db.Files(root, db.text([db.line(0), "QXBADLINE not json", db.line(2)])), lambda made: [], db.BAD_LINE.format(n=2)),
    "results: no final newline": ("results", lambda root: db.Files(root, db.text([db.line(0), db.line(1)])[:-1]), lambda made: [], db.NO_NEWLINE),
    "newer_results": ("newer_results", lambda root: db.Files(root, [db.line(0), db.line(1), db.line(2, schema="poisson-repairs.result/2")]), lambda made: [], db.NEWER_LINE.format(n=3)),
    "empty: no byte": ("empty", lambda root: db.Files(root, b""), lambda made: [], db.EMPTY_FILE),
    "empty: no line of the series asked for": ("empty", lambda root: db.Files(root), lambda made: ["--repo", "acme/store", "--branch", "main"], db.EMPTY),
    "several": ("several", lambda root: db.Files(root, [db.line(0), db.line(1, branch="develop")]), lambda made: [], db.BRANCHES.format(pairs="acme/shop develop, acme/shop main")),
    "several: two repos": ("several", lambda root: db.Files(root, [db.line(0), db.line(1, repo="acme/store", branch="develop")]), lambda made: [], db.SEVERAL.format(pairs="acme/shop main, acme/store develop")),
    "series: a repo that is no slug": ("series", lambda root: db.Files(root), lambda made: ["--repo", "shop", "--branch", "main"], db.SERIES),
    "series: a branch of two words": ("series", lambda root: db.Files(root), lambda made: ["--repo", "acme/shop", "--branch", "two words"], db.SERIES),
    "kind: a by-model document as the results file": ("kind", lambda root: db.Files(root, db.blob(db.by_model())), lambda made: [], db.KIND["--from"]),
    "kind: a results line as the by-model document": ("kind", lambda root: db.Files(root, by_model=db.blob(db.line(0))), lambda made: [], db.KIND["--private"]),
    "kind: a by-model document as the cost document": ("kind", lambda root: db.Files(root, cost=db.by_model()), lambda made: [], db.KIND["--cost"]),
    "private: --private not JSON": ("private", lambda root: db.Files(root, by_model=b"QXBADLINE\n"), lambda made: [], db.PRIVATE.format(option="--private")),
    "private: --cost missing a key": ("private", lambda root: db.Files(root, cost=db.drop(db.cost(), "prices")), lambda made: [], db.PRIVATE.format(option="--cost")),
    "newer_private: --private": ("newer_private", lambda root: db.Files(root, by_model=db.by_model(schema="poisson-repairs.by-model/2")), lambda made: [], db.NEWER_PRIVATE.format(option="--private")),
    "newer_private: --cost": ("newer_private", lambda root: db.Files(root, cost=db.cost(schema="poisson-repairs.cost/3")), lambda made: [], db.NEWER_PRIVATE.format(option="--cost")),
    "mismatch: --private": ("mismatch", lambda root: db.Files(root, by_model=db.by_model(branch="develop")), lambda made: [], db.MISMATCH.format(option="--private")),
    "mismatch: --cost": ("mismatch", lambda root: db.Files(root, cost=db.cost(repo="store")), lambda made: [], db.MISMATCH.format(option="--cost")),
    "checkout": ("checkout", lambda root: db.Files(root, cost=db.cost()), lambda made: ["--out", checkout_by_hand(made)], db.CHECKOUT),
    "out: --out a folder": ("out", lambda root: db.Files(root), lambda made: ["--out", made.out.parent], db.OUT),
    "out: the folder of --out not there": ("out", lambda root: db.Files(root), lambda made: ["--out", made.root / "out" / "new" / "page.html"], db.OUT),
    "out: --out is --from": ("out", lambda root: db.Files(root), lambda made: ["--out", made.source], db.OUT_IS_INPUT),
}


def test_c8_125_the_refusals_reach_every_reason() -> None:
    assert {reason for reason, _, _, _ in REFUSALS.values()} == set(db.dash().DASHBOARD_REASONS) == set(db.REASONS)


@pytest.mark.parametrize("case", sorted(REFUSALS))
def test_c8_125_each_refusal_is_one_line_exit_1_and_nothing_written(tmp_path: Path, case: str) -> None:
    reason, build, change, sentence = REFUSALS[case]
    made = build(tmp_path / "work")
    more = change(made)
    env = home(tmp_path)
    before = lv.tree(tmp_path)
    kept = {path: path.read_bytes() for path in (made.source, made.by_model, made.cost) if path is not None and path.is_file()}
    # A later --out replaces the earlier one, as with any option given twice.
    done = lv.cli(*made.args(), *more, cwd=made.root, env=env)
    assert done.code == 1, (done.code, done.err)
    assert done.raw_out == b""
    assert done.err == f"poisson-repairs: {sentence}\n"
    assert done.err.count("\n") == 1
    for word in ("Traceback", "Error", "Exception", "errno", "Errno", "QXBADLINE", str(tmp_path)):
        assert word not in done.err, word
    assert lv.tree(tmp_path) == before, "no file, no temporary file and no new folder"
    assert not made.out.is_file()
    for path, data in kept.items():
        assert path.read_bytes() == data
    # The call gives the same reason and the same sentence.
    out = more[more.index("--out") + 1] if "--out" in more else made.out
    series = {"repo": more[more.index("--repo") + 1], "branch": more[more.index("--branch") + 1]} if "--repo" in more else {}
    assert db.refusal(lambda: made.write(out=out, **series)) == (reason, sentence)
    assert lv.tree(tmp_path) == before


def test_c8_125_from_a_folder_and_out_a_folder_print_no_traceback_and_no_exception_s_type(tmp_path: Path) -> None:
    made = db.Files(tmp_path / "work")
    env = home(tmp_path)
    folder = made.inputs / "a-folder"
    folder.mkdir()
    done = lv.cli("dashboard", "--from", folder, "--out", made.out, cwd=made.root, env=env)
    assert (done.code, done.out, done.err) == (1, "", f"poisson-repairs: {db.UNREADABLE.format(option='--from')}\n")
    done = lv.cli("dashboard", "--from", made.source, "--out", made.out.parent, cwd=made.root, env=env)
    assert (done.code, done.out, done.err) == (1, "", f"poisson-repairs: {db.OUT}\n")
    for text in ("IsADirectoryError", "PermissionError", "OSError", "unexpected", "Traceback"):
        assert text not in done.err
    assert not made.out.exists() and db.temporary(made.out.parent) == []


def test_c8_125_a_run_with_two_faults_has_the_answer_of_the_first_check(tmp_path: Path) -> None:
    env = home(tmp_path)

    def said(made: db.Files, *more: Any) -> str:
        done = lv.cli(*made.args(), *more, cwd=made.root, env=env)
        assert done.code == 1 and done.out == ""
        return done.err

    # A series option in a wrong form, a results file that cannot be read, and a private document of the wrong kind.
    made = db.Files(tmp_path / "a", b"not json\n", by_model=db.cost())
    assert said(made, "--repo", "shop", "--branch", "main") == f"poisson-repairs: {db.SERIES}\n"
    assert said(made) == f"poisson-repairs: {db.BAD_LINE.format(n=1)}\n"
    # --out an input decides before the series' options; a checkout before both.
    assert said(made, "--out", made.source, "--repo", "shop", "--branch", "main") == f"poisson-repairs: {db.OUT_IS_INPUT}\n"
    assert said(made, "--out", checkout_by_hand(made), "--repo", "shop", "--branch", "main") == f"poisson-repairs: {db.CHECKOUT}\n"
    # The results file's own faults before the private documents'; --private before --cost.
    made = db.Files(tmp_path / "b", [db.line(0), db.line(1, branch="develop")], by_model=b"junk\n", cost=b"junk\n")
    assert said(made) == f"poisson-repairs: {db.BRANCHES.format(pairs='acme/shop develop, acme/shop main')}\n"
    assert said(made, "--repo", "acme/shop", "--branch", "main") == f"poisson-repairs: {db.PRIVATE.format(option='--private')}\n"
    # A private document's faults before the write's.
    made = db.Files(tmp_path / "c", cost=db.cost(repo="store"))
    assert said(made, "--out", made.root / "out" / "new" / "page.html") == f"poisson-repairs: {db.MISMATCH.format(option='--cost')}\n"
