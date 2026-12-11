"""The page is written whole or not at all, every failure while writing is one refusal, and
`--out` never names an input (C8.135)."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any, Callable

import pytest

import repairs_dashboard as db
import repairs_local as lv

OLD = b"<!DOCTYPE html>\n<p>the page that was here before</p>\n"
OUT = ("out", db.OUT)
IS_INPUT = ("out", db.OUT_IS_INPUT)


def no_rename(patch: pytest.MonkeyPatch) -> None:
    """Every way of moving a file onto another fails."""

    def refuse(*args: Any, **more: Any) -> Any:
        raise OSError(18, "Invalid cross-device link", "QXRENAME")

    for name in ("replace", "rename", "renames", "link"):
        patch.setattr(os, name, refuse)
    patch.setattr(shutil, "move", refuse)
    patch.setattr(shutil, "copyfile", refuse)
    patch.setattr(shutil, "copy", refuse)
    patch.setattr(shutil, "copy2", refuse)


def no_room(call: Callable[[], Any]) -> Any:
    """Run `call` with every write to a file failing, as on a full disk: the file can be made and
    nothing can be put in it."""
    import resource

    soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, hard))
    try:
        return call()
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))


def can_limit() -> bool:
    try:
        import resource
        import signal
    except ImportError:
        return False
    return hasattr(resource, "RLIMIT_FSIZE") and signal.getsignal(signal.SIGXFSZ) == signal.SIG_IGN


@pytest.fixture(params=("public", "private"))
def made(tmp_path: Path, request: pytest.FixtureRequest) -> db.Files:
    if request.param == "public":
        return db.Files(tmp_path, [db.rich(0), db.rich(1)])
    return db.Files(tmp_path, [db.rich(0), db.rich(1)], by_model=db.by_model(), cost=db.cost())


def test_c8_135_a_run_writes_the_page_and_leaves_nothing_else(made: db.Files) -> None:
    written = made.write()
    assert written.lines == 2
    assert db.temporary(made.out.parent) == ["page.html"]
    expected = db.html_of([db.rich(0), db.rich(1)], **({"by_model": db.by_model(), "cost": db.cost()} if made.by_model else {}))
    assert made.out.read_bytes() == expected.encode("ascii")


def test_c8_135_a_page_is_written_over_an_old_one(made: db.Files) -> None:
    made.out.write_bytes(OLD)
    made.write()
    assert made.out.read_bytes().startswith(b"<!DOCTYPE html>\n<html lang=\"en\">") and OLD not in made.out.read_bytes()
    assert db.temporary(made.out.parent) == ["page.html"]


@pytest.mark.parametrize("old", (True, False), ids=("an old page there", "no page there"))
def test_c8_135_with_the_rename_made_to_fail_the_old_page_is_as_it_was(made: db.Files, old: bool) -> None:
    if old:
        made.out.write_bytes(OLD)
    with pytest.MonkeyPatch.context() as patch:
        no_rename(patch)
        assert db.refusal(made.write) == OUT
    assert db.temporary(made.out.parent) == (["page.html"] if old else []), "no temporary file is left"
    if old:
        assert made.out.read_bytes() == OLD
    # The command says the same, in its sentence, and names no exception.
    with pytest.MonkeyPatch.context() as patch:
        no_rename(patch)
        done = made.run()
    assert (done.code, done.out, done.err) == (1, "", f"poisson-repairs: {db.OUT}\n")
    assert "OSError" not in done.err and "QXRENAME" not in done.err and "Traceback" not in done.err
    assert db.temporary(made.out.parent) == (["page.html"] if old else [])


@pytest.mark.skipif(not can_limit(), reason="needs a file size limit this process can set")
@pytest.mark.parametrize("old", (True, False), ids=("an old page there", "no page there"))
def test_c8_135_with_the_temporary_file_s_write_made_to_fail_the_old_page_is_as_it_was(made: db.Files, old: bool) -> None:
    if old:
        made.out.write_bytes(OLD)
    assert no_room(lambda: db.refusal(made.write)) == OUT
    assert db.temporary(made.out.parent) == (["page.html"] if old else []), "no temporary file is left"
    if old:
        assert made.out.read_bytes() == OLD
    made.write()
    assert made.out.read_bytes() != OLD and db.temporary(made.out.parent) == ["page.html"]


def test_c8_135_with_the_temporary_file_not_made_the_old_page_is_as_it_was(made: db.Files, monkeypatch: pytest.MonkeyPatch) -> None:
    import builtins
    import io
    import tempfile

    made.out.write_bytes(OLD)
    folder = str(made.out.parent)
    real_open, real_os_open = builtins.open, os.open

    def writing(mode: Any, flags: Any = None) -> bool:
        if flags is not None:
            return bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT))
        return any(letter in str(mode) for letter in "wax+")

    def failing(path: Any, mode: Any = "r", *args: Any, **more: Any) -> Any:
        if isinstance(path, (str, bytes, os.PathLike)) and os.path.dirname(os.path.abspath(os.fsdecode(path))) == folder and writing(mode):
            raise OSError(28, "No space left on device", "QXMAKE")
        return real_open(path, mode, *args, **more)

    def failing_os(path: Any, flags: int, *args: Any, **more: Any) -> Any:
        if isinstance(path, (str, bytes, os.PathLike)) and os.path.dirname(os.path.abspath(os.fsdecode(path))) == folder and writing(None, flags):
            raise OSError(28, "No space left on device", "QXMAKE")
        return real_os_open(path, flags, *args, **more)

    monkeypatch.setattr(builtins, "open", failing)
    monkeypatch.setattr(io, "open", failing)
    monkeypatch.setattr(os, "open", failing_os)
    monkeypatch.setattr(tempfile, "_io", io, raising=False)
    assert db.refusal(made.write) == OUT
    monkeypatch.undo()
    assert made.out.read_bytes() == OLD and db.temporary(made.out.parent) == ["page.html"]


def test_c8_135_a_folder_of_out_that_does_not_exist_is_refused_and_not_made(made: db.Files) -> None:
    before = lv.tree(made.root)
    for out in (made.root / "out" / "new" / "page.html", made.root / "nowhere" / "deeper" / "page.html"):
        assert db.refusal(lambda: made.write(out=out)) == OUT
        done = made.run(out=out)
        assert (done.code, done.out, done.err) == (1, "", f"poisson-repairs: {db.OUT}\n")
    assert lv.tree(made.root) == before, "no folder was made"


def test_c8_135_out_naming_an_existing_folder_is_refused(made: db.Files) -> None:
    folder = made.root / "out" / "pages"
    folder.mkdir()
    (folder / "kept.txt").write_bytes(b"kept\n")
    before = lv.tree(made.root)
    for out in (folder, made.root / "out", str(folder) + os.sep):
        assert db.refusal(lambda: made.write(out=out)) == OUT
    assert lv.tree(made.root) == before
    assert (folder / "kept.txt").read_bytes() == b"kept\n"


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs a user that a folder's mode can keep out")
def test_c8_135_a_folder_without_write_permission_is_refused(made: db.Files) -> None:
    folder = made.out.parent
    made.out.write_bytes(OLD)
    folder.chmod(0o555)
    try:
        assert db.refusal(made.write) == OUT
        done = made.run()
        assert (done.code, done.out, done.err) == (1, "", f"poisson-repairs: {db.OUT}\n")
        assert db.temporary(folder) == ["page.html"] and made.out.read_bytes() == OLD
    finally:
        folder.chmod(0o755)


@pytest.mark.parametrize("which", ("--from", "--private", "--cost"))
def test_c8_135_out_equal_to_an_input_is_refused_and_the_input_is_as_it_was(tmp_path: Path, which: str) -> None:
    made = db.Files(tmp_path, [db.rich(0), db.rich(1)], by_model=db.by_model(), cost=db.cost())
    target = {"--from": made.source, "--private": made.by_model, "--cost": made.cost}[which]
    assert target is not None
    kept = target.read_bytes()
    before = lv.tree(made.root)
    spellings = (target, str(target), target.parent / "." / target.name, target.parent.parent / "in" / ".." / "in" / target.name, os.path.relpath(target, made.root))
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(made.root)
        for out in spellings:
            assert db.refusal(lambda: made.write(out=out)) == IS_INPUT, out
            assert target.read_bytes() == kept
    done = made.run(out=target)
    assert (done.code, done.out, done.err) == (1, "", f"poisson-repairs: {db.OUT_IS_INPUT}\n")
    assert target.read_bytes() == kept and lv.tree(made.root) == before


@pytest.mark.parametrize("which", ("--from", "--private", "--cost"))
def test_c8_135_out_a_symlink_to_an_input_is_refused_and_the_input_is_as_it_was(tmp_path: Path, which: str) -> None:
    made = db.Files(tmp_path, [db.rich(0), db.rich(1)], by_model=db.by_model(), cost=db.cost())
    target = {"--from": made.source, "--private": made.by_model, "--cost": made.cost}[which]
    assert target is not None
    kept = target.read_bytes()
    link = made.root / "out" / "page.html"
    link.symlink_to(target)
    through = made.root / "out" / "inputs"
    through.symlink_to(made.inputs, target_is_directory=True)
    before = lv.tree(made.root)
    for out in (link, through / target.name):
        assert db.refusal(lambda: made.write(out=out)) == IS_INPUT, out
        assert target.read_bytes() == kept
    assert link.is_symlink() and lv.tree(made.root) == before


def test_c8_135_an_input_given_through_a_symlink_is_still_the_same_file_as_out(tmp_path: Path) -> None:
    made = db.Files(tmp_path, [db.rich(0), db.rich(1)])
    kept = made.source.read_bytes()
    link = made.root / "out" / "results-link.jsonl"
    link.symlink_to(made.source)
    call = lambda: db.dash().write(link, out=made.source, by_model=None, cost=None, repo=None, branch=None)  # noqa: E731
    assert db.refusal(call) == IS_INPUT
    assert made.source.read_bytes() == kept


def test_c8_135_out_is_an_input_is_decided_before_the_series_and_before_any_file_is_read(tmp_path: Path) -> None:
    made = db.Files(tmp_path, b"not a results file\n")
    kept = made.source.read_bytes()
    assert db.refusal(lambda: made.write(out=made.source)) == IS_INPUT
    assert db.refusal(lambda: made.write(out=made.source, repo="not a slug", branch="main")) == IS_INPUT
    assert made.source.read_bytes() == kept
    # A page beside its inputs, under another name, is written.
    good = db.Files(tmp_path / "second", [db.rich(0)])
    good.write(out=good.inputs / "page.html")
    assert (good.inputs / "page.html").is_file() and good.source.read_bytes() == db.text([db.rich(0)])


def test_c8_135_a_refused_run_leaves_an_old_page_as_it_was(tmp_path: Path) -> None:
    for name, lines in (("bad", b"not json\n"), ("empty", b""), ("newer", db.text([db.line(0, schema="poisson-repairs.result/2")]))):
        made = db.Files(tmp_path / name, lines)
        made.out.write_bytes(OLD)
        assert db.refusal(made.write)[0] in ("results", "empty", "newer_results")
        assert made.out.read_bytes() == OLD and db.temporary(made.out.parent) == ["page.html"]
    made = db.Files(tmp_path / "mismatch", [db.rich(0)], by_model=db.by_model(repo="store"))
    made.out.write_bytes(OLD)
    assert db.refusal(made.write)[0] == "mismatch"
    assert made.out.read_bytes() == OLD and db.temporary(made.out.parent) == ["page.html"]
