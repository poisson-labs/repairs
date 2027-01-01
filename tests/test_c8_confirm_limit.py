"""`confirm` never writes a confirmed pairs file that every later run would refuse: one mebibyte is
the most a pairs file may hold, the new line included."""

from __future__ import annotations

from pathlib import Path

import pytest

import repairs_report as r
import repairs_world as w

FILE = ".poisson/repairs/confirmed.jsonl"
LIMIT = 1024 * 1024
LINE = 2 * 40 + len('{"from": "", "to": ""}\n')
TOO_LARGE = (
    "the pair was not recorded: with it the confirmed pairs file (.poisson/repairs/confirmed.jsonl) would be larger than one mebibyte, "
    "the most this version reads."
)


def filled(repo: w.Repo, size: int) -> bytes:
    """A confirmed pairs file of `size` bytes: pairs of this form, the last padded with spaces."""
    rows = [f'{{"from": "{n:040x}", "to": "{n + 1:040x}"}}\n' for n in range(size // LINE)]
    data = "".join(rows).encode("ascii")
    data = data[:-1] + b" " * (size - len(data)) + b"\n"
    assert len(data) == size
    repo.write(FILE, data)
    return data


@pytest.mark.parametrize("over", [1, LINE])
def test_a_pair_that_would_take_the_file_over_the_limit_is_refused(tmp_path: Path, over: int) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    data = filled(repo, LIMIT - LINE + over)
    done = r.cli("confirm", ids[2], ids[1], cwd=repo.root)
    assert w.refused(done) == TOO_LARGE
    assert repo.path(FILE).read_bytes() == data, "nothing was written"
    assert w.names(repo.root / ".poisson") == ["repairs", "repairs/confirmed.jsonl"]
    with pytest.raises(r.rp().ReportError) as caught:
        r.rp().confirm(repo.root, branch=None, repairing=ids[2], repaired=ids[1])
    assert caught.value.reason == "confirmed"
    # Every command that reads the pairs still does.
    assert r.cli("report", "--offline", cwd=repo.root).code == 0
    assert len(r.rp().load_pairs(data, kind="confirmed")) == len(data) // LINE


def test_a_pair_that_fills_the_file_to_the_limit_is_recorded_and_read(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    data = filled(repo, LIMIT - LINE)
    done = r.cli("confirm", ids[2], ids[1], cwd=repo.root)
    assert done.code == 0 and done.out.startswith("Recorded."), done.err
    held = repo.path(FILE).read_bytes()
    assert held.startswith(data) and len(held) == LIMIT
    assert r.rp().load_pairs(held, kind="confirmed")[-1] == (ids[2], ids[1])
    # The file is full: a pair it holds is still there, and no other fits.
    assert r.cli("confirm", ids[2], ids[1], cwd=repo.root).out == "Already recorded.\n"
    assert w.refused(r.cli("confirm", ids[3], ids[0], cwd=repo.root)) == TOO_LARGE
