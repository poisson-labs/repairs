"""Nothing of the machine is printed or written: no path, no folder or file name, no user name
and no part of a bad line reaches a page, standard output or standard error (C8.136)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import pytest

import repairs_dashboard as db
import repairs_local as lv
import repairs_world as w

MARKS = {
    "the folder of --from": "QXFROMFOLDER",
    "the file of --from": "QXFROMFILE",
    "the folder of --out": "QXOUTFOLDER",
    "the file of --out": "QXOUTFILE",
    "the folder of --private": "QXPRIVATEFOLDER",
    "the file of --private": "QXPRIVATEFILE",
    "the folder of --cost": "QXCOSTFOLDER",
    "the file of --cost": "QXCOSTFILE",
    "the current folder": "QXCURRENTFOLDER",
    "HOME": "QXHOMEFOLDER",
    "USER": "qxusername",
    "LOGNAME": "qxlogname",
    "a bad line's value": "QXBADVALUE",
    "a bad line's key": "QXBADKEY",
}


class Made:
    """The inputs, each in a folder and under a file name that carries a marker, and a marked place for the page."""

    def __init__(self, root: Path, *, private: bool, lines: Any = None, by_model: Any = None, cost: Any = None) -> None:
        self.root = root
        self.cwd = root / MARKS["the current folder"]
        self.home = root / MARKS["HOME"]
        self.source = root / MARKS["the folder of --from"] / f"{MARKS['the file of --from']}.jsonl"
        self.out = root / MARKS["the folder of --out"] / f"{MARKS['the file of --out']}.html"
        self.by_model = root / MARKS["the folder of --private"] / f"{MARKS['the file of --private']}.json"
        self.cost = root / MARKS["the folder of --cost"] / f"{MARKS['the file of --cost']}.json"
        for path in (self.cwd, self.home, self.source.parent, self.out.parent, self.by_model.parent, self.cost.parent):
            path.mkdir(parents=True)
        self.private = private
        self.source.write_bytes(db.data_of([db.rich(0), db.rich(1)] if lines is None else lines))
        if private:
            self.by_model.write_bytes(db.blob(db.by_model()) if by_model is None else by_model)
            self.cost.write_bytes(db.blob(db.cost()) if cost is None else cost)

    def args(self, **changed: Any) -> list[Any]:
        words = ["dashboard", "--from", changed.get("source", self.source), "--out", changed.get("out", self.out)]
        if self.private:
            words += ["--private", changed.get("by_model", self.by_model), "--cost", changed.get("cost", self.cost)]
        return [*words, *changed.get("more", ())]

    def run(self, **changed: Any) -> w.Done:
        """The installed command, in its own interpreter, in the marked folder and as the marked user."""
        env = {"HOME": str(self.home), "USERPROFILE": str(self.home), "USER": MARKS["USER"], "LOGNAME": MARKS["LOGNAME"], "USERNAME": MARKS["USER"]}
        return lv.cli(*self.args(**changed), cwd=self.cwd, env=env)


def unmarked(*blobs: bytes) -> None:
    for blob in blobs:
        text = blob.decode("utf-8", "replace")
        for what, mark in MARKS.items():
            assert mark not in text and mark.lower() not in text.lower(), what
        assert "pytest" not in text, "a part of the temporary folder's path"


@pytest.mark.parametrize("private", (False, True), ids=("public", "private"))
def test_c8_136_a_run_that_writes_holds_none_of_them(tmp_path: Path, private: bool) -> None:
    made = Made(tmp_path, private=private)
    done = made.run()
    assert done.code == 0 and done.raw_err == b"", done.err
    assert done.out == (db.WROTE_PRIVATE if private else db.WROTE).format(n=2)
    page = made.out.read_bytes()
    unmarked(page, done.raw_out, done.raw_err)
    assert str(tmp_path).encode() not in page and tmp_path.name.encode() not in page
    title = db.Page(page.decode("ascii")).title
    assert title == ("Private: " if private else "") + "Repairs dashboard, acme/shop, main"
    # The same page as from unmarked places: nothing of where it was read from or written to is in it.
    plain = db.html_of([db.rich(0), db.rich(1)], **({"by_model": db.by_model(), "cost": db.cost()} if private else {}))
    assert page == plain.encode("ascii")


@pytest.mark.parametrize("private", (False, True), ids=("public", "private"))
def test_c8_136_a_run_with_relative_paths_holds_none_of_them(tmp_path: Path, private: bool) -> None:
    import os

    made = Made(tmp_path, private=private)
    relative = {name: os.path.relpath(path, made.cwd) for name, path in (("source", made.source), ("out", made.out), ("by_model", made.by_model), ("cost", made.cost))}
    done = made.run(**relative)
    assert done.code == 0 and done.raw_err == b"", done.err
    unmarked(made.out.read_bytes(), done.raw_out, done.raw_err)


BAD_VALUE = db.changed(db.rich(1), github=MARKS["a bad line's value"])
BAD_KEY = {**db.drop(db.rich(1), "window_days"), MARKS["a bad line's key"]: 30}
BAD_NAME = db.rich(1)
BAD_NAME["periods"][1]["name"] = BAD_NAME["comparisons"][0]["after"] = MARKS["a bad line's value"] + "\r"

#: A way to each refusal, with a marker wherever a text of the inputs could be repeated.
REFUSALS: dict[str, tuple[str, dict[str, Any], Callable[[Made], dict[str, Any]]]] = {
    "missing --from": ("missing", {}, lambda made: {"source": made.source.parent / f"{MARKS['the file of --from']}-gone.jsonl"}),
    "missing --private": ("missing", {}, lambda made: {"by_model": made.by_model.parent / f"{MARKS['the file of --private']}-gone.json"}),
    "missing --cost": ("missing", {}, lambda made: {"cost": made.cost.parent / f"{MARKS['the file of --cost']}-gone.json"}),
    "unreadable --from": ("unreadable", {}, lambda made: {"source": made.source.parent}),
    "unreadable --cost": ("unreadable", {}, lambda made: {"cost": made.cost.parent}),
    "results, a line that is not JSON": ("results", {"lines": db.text([db.rich(0), MARKS["a bad line's value"] + " {"])}, lambda made: {}),
    "results, a bad value": ("results", {"lines": [db.rich(0), BAD_VALUE]}, lambda made: {}),
    "results, a missing key beside an unknown one": ("results", {"lines": [db.rich(0), BAD_KEY]}, lambda made: {}),
    "results, a name with a carriage return": ("results", {"lines": [db.rich(0), BAD_NAME]}, lambda made: {}),
    "results, no final newline": ("results", {"lines": db.text([db.rich(0)]) + MARKS["a bad line's value"].encode()}, lambda made: {}),
    "newer_results": ("newer_results", {"lines": [db.rich(0, schema="poisson-repairs.result/2", note=MARKS["a bad line's value"])]}, lambda made: {}),
    "empty": ("empty", {"lines": [db.rich(0, repo="other/" + MARKS["a bad line's value"])]}, lambda made: {"more": ["--repo", "acme/shop", "--branch", "main"]}),
    "several": ("several", {"lines": [db.rich(0), db.rich(1, branch="develop", note=MARKS["a bad line's value"])]}, lambda made: {}),
    "series": ("series", {}, lambda made: {"more": ["--repo", MARKS["a bad line's value"], "--branch", "main"]}),
    "kind": ("kind", {"lines": db.blob({"schema": "poisson-repairs.sessions/1", "session": MARKS["a bad line's value"]})}, lambda made: {}),
    "private": ("private", {"by_model": (MARKS["a bad line's value"] + "\n").encode()}, lambda made: {}),
    "private, a bad value": ("private", {"cost": db.blob(db.cost(prices=MARKS["a bad line's value"]))}, lambda made: {}),
    "newer_private": ("newer_private", {"by_model": db.blob({**db.by_model(schema="poisson-repairs.by-model/2"), "note": MARKS["a bad line's value"]})}, lambda made: {}),
    "mismatch": ("mismatch", {"by_model": db.blob(db.by_model(branch=MARKS["a bad line's value"]))}, lambda made: {}),
    "checkout": ("checkout", {}, lambda made: {"out": by_hand(made) / f"{MARKS['the file of --out']}.html"}),
    "out, a folder": ("out", {}, lambda made: {"out": made.out.parent}),
    "out, a folder not there": ("out", {}, lambda made: {"out": made.out.parent / "QXNEWFOLDER" / "page.html"}),
    "out, an input": ("out", {}, lambda made: {"out": made.source}),
}


def by_hand(made: Made) -> Path:
    folder = made.root / "QXCHECKOUTFOLDER"
    (folder / ".git").mkdir(parents=True, exist_ok=True)
    return folder


def test_c8_136_the_refusals_reach_every_reason() -> None:
    assert {reason for reason, _, _ in REFUSALS.values()} == set(db.REASONS)


@pytest.mark.parametrize("case", sorted(REFUSALS))
def test_c8_136_each_refusal_holds_none_of_them(tmp_path: Path, case: str) -> None:
    reason, inputs, change = REFUSALS[case]
    made = Made(tmp_path, private=True, **inputs)
    done = made.run(**change(made))
    assert done.code == 1 and done.raw_out == b"", (done.code, done.out, done.err)
    assert done.err.startswith("poisson-repairs: ") and done.err.count("\n") == 1
    unmarked(done.raw_err)
    for word in ("QXNEWFOLDER", "QXCHECKOUTFOLDER", str(tmp_path), "/", "\\"):
        # The one refusal that names a series writes its slug and its branch, and nothing else of the file.
        assert word not in done.err.replace("owner/name", "").replace("It holds: acme/shop develop, acme/shop main.", ""), word
    assert not made.out.is_file()
    # The call's error holds none either, in its text or in what it carries.
    paths = {"source": made.source, "out": made.out, "by_model": made.by_model, "cost": made.cost} | {key: value for key, value in change(made).items() if key != "more"}
    more = change(made).get("more", [])
    series = {"repo": more[1], "branch": more[3]} if more else {"repo": None, "branch": None}
    m = db.dash()
    with pytest.raises(m.DashboardError) as caught:
        m.write(paths["source"], out=paths["out"], by_model=paths["by_model"], cost=paths["cost"], **series)
    error = caught.value
    assert error.reason == reason
    unmarked(str(error).encode(), repr(error).encode(), repr(error.args).encode())
    assert str(tmp_path) not in repr(error) and str(tmp_path) not in str(error.args)


def test_c8_136_a_usage_error_names_no_path_it_was_not_given(tmp_path: Path) -> None:
    made = Made(tmp_path, private=False)
    done = lv.cli("dashboard", "--from", made.source, cwd=made.cwd, env={"HOME": str(made.home), "USER": MARKS["USER"], "LOGNAME": MARKS["LOGNAME"]})
    assert done.code == 2 and done.raw_out == b"" and "invalid choice" not in done.err
    for what in ("the current folder", "HOME", "USER", "LOGNAME", "the folder of --out"):
        assert MARKS[what] not in done.err, what


def test_c8_136_a_public_page_holds_no_model_no_dollar_and_no_private(tmp_path: Path) -> None:
    lines = [db.rich(0), db.rich(1), db.not_read(db.rich(2))]
    document = db.by_model()
    models = sorted({row["model"] for row in document["rows"]} | {pair[key] for pair in document["comparisons"] for key in ("a", "b")})
    assert len(models) >= 2
    public = db.html_of(lines)
    for model in models:
        assert model not in public, model
    assert "$" not in public
    assert "Private" not in public and "private" not in db.Page(public).seen().lower()
    for word in ("claude", "opus", "sonnet", "haiku", "token", "list prices", "Unattributed", "Task type"):
        assert word.lower() not in public.lower(), word
    # The private page of the same lines does hold them, so the check above could have failed.
    private = db.html_of(lines, by_model=document, cost=db.cost())
    assert all(model in private for model in models) and "$" in private and "Private" in private
    # And the public run of the command writes that same public page with the private files lying beside the inputs.
    made = Made(tmp_path, private=False)
    made.by_model.write_bytes(db.blob(document))
    made.cost.write_bytes(db.blob(db.cost()))
    (made.source.parent / "by-model.json").write_bytes(db.blob(document))
    (made.source.parent / "cost.json").write_bytes(db.blob(db.cost()))
    (made.cwd / "by-model.json").write_bytes(db.blob(document))
    home_files = made.home / ".poisson" / "repairs"
    home_files.mkdir(parents=True)
    for name, data in (("by-model.json", document), ("cost.json", db.cost())):
        (home_files / name).write_bytes(db.blob(data))
    made.source.write_bytes(db.text(lines))
    done = made.run()
    assert (done.code, done.out, done.err) == (0, db.WROTE.format(n=3), "")
    assert made.out.read_bytes() == public.encode("ascii"), "the dashboard never looks for a file it was not given"
