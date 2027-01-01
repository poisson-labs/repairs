"""A line that gives one key twice says two things, and which one counts depends on the reader: it is
refused wherever a line is read, as `dashboard` refuses it."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

import pytest

import repairs_action as a
import repairs_dashboard as db
import repairs_report as r

hub = a.hub  # the stand-in GitHub, as a fixture

CONFIRMED, SUGGESTIONS = ".poisson/repairs/confirmed.jsonl", ".poisson/repairs/suggestions.jsonl"
RESULT_LINE = "line {n} of the results file is not a result line this version reads."


def reason(call: Callable[[], Any]) -> tuple[str, str]:
    with pytest.raises(r.rp().ReportError) as caught:
        call()
    return caught.value.reason, str(caught.value)


def given() -> Any:
    return r.inputs([r.landing(n, r.BASE + n * r.DAY, pr=n + 1) for n in range(3)])


# --- the two files of pairs ---------------------------------------------------------------------------

A, B, C = (f"{n:040x}" for n in (10, 11, 12))
PAIR = f'{{"from": "{A}", "to": "{B}"}}'
TWICE = {
    "from, with two values": f'{{"from": "{A}", "from": "{C}", "to": "{B}"}}',
    "to, with two values": f'{{"from": "{A}", "to": "{B}", "to": "{C}"}}',
    "to, with one value": f'{{"from": "{A}", "to": "{B}", "to": "{B}"}}',
    "from, once spelled with an escape": f'{{"from": "{A}", "fr\\u006fm": "{C}", "to": "{B}"}}',
}


@pytest.mark.parametrize("kind", ["confirmed", "suggestions"])
@pytest.mark.parametrize("case", TWICE)
def test_such_a_line_of_a_pairs_file_is_not_a_pair(kind: str, case: str) -> None:
    load = r.rp().load_pairs
    got = reason(lambda: load(f"{PAIR}\n{TWICE[case]}\n", kind=kind))
    # The same refusal, to the letter, as a line with a key that is not one of the two.
    assert got == reason(lambda: load(f'{PAIR}\n{{"from": "{A}", "to": "{B}", "by": "sam"}}\n', kind=kind))
    assert got[0] == kind and got[1].startswith("line 2 of ")
    assert load(f"{PAIR}\n", kind=kind) == ((A, B),)


def test_confirm_adds_nothing_to_such_a_file_and_the_report_refuses_it_once_committed(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    data = f'{{"from": "{ids[2]}", "to": "{ids[1]}", "to": "{ids[0]}"}}\n'.encode("ascii")
    repo.write(CONFIRMED, data)
    done = r.cli("confirm", ids[3], ids[0], cwd=repo.root)
    assert done.code == 1 and done.raw_out == b"" and "line 1 of the confirmed pairs file" in done.err
    assert repo.path(CONFIRMED).read_bytes() == data
    repo.git("add", "--", CONFIRMED)
    repo.commit("Record it", at=1_710_000_000, staged=True)
    assert "line 1 of the confirmed pairs file" in r.cli("report", "--offline", cwd=repo.root).err


def test_the_report_refuses_such_a_suggestion(tmp_path: Path) -> None:
    repo = r.street(tmp_path / "shop")
    ids = repo.first_parent()
    repo.write(SUGGESTIONS, f'{{"from": "{ids[2]}", "to": "{ids[1]}", "to": "{ids[0]}"}}\n')
    done = r.cli("report", "--offline", cwd=repo.root)
    assert done.code == 1 and "line 1 of the suggested pairs file" in done.err


# --- the earlier lines of a results file ----------------------------------------------------------------


def doubled(line: dict[str, Any], key: str, first: Any) -> str:
    """The line's text with `key` given twice, `first` and then its own value."""
    text = json.dumps(line, sort_keys=True)
    assert text.count(f'"{key}": ') >= 1
    return text.replace(f'"{key}": ', f'"{key}": {json.dumps(first)}, "{key}": ', 1)


CASES = {"head": A, "branch": "release", "as_of": "2020-01-01T00:00:00Z", "basis": "revert", "k": 0, "schema": "poisson-repairs.result/1"}


@pytest.mark.parametrize("key", CASES)
def test_such_an_earlier_line_is_refused_with_its_number(key: str) -> None:
    line = db.rich(0, repo="acme/shop", branch="main")
    file = json.dumps(line, sort_keys=True) + "\n" + doubled(line, key, CASES[key]) + "\n"
    assert reason(lambda: r.run(given(), earlier=file)) == ("results", RESULT_LINE.format(n=2))
    db.refuses_line(file, 2)


@pytest.mark.parametrize("schemas", [("1", "2"), ("2", "1"), ("2", "2")])
def test_a_line_that_gives_its_schema_twice_is_of_neither(schemas: tuple[str, str]) -> None:
    first, second = (f"poisson-repairs.result/{n}" for n in schemas)
    line = {**db.rich(0, repo="acme/shop", branch="main"), "schema": second}
    file = doubled(line, "schema", first) + "\n"
    assert reason(lambda: r.run(given(), earlier=file)) == ("results", RESULT_LINE.format(n=1))
    db.refuses_line(file, 1)


def test_append_leaves_a_file_with_such_a_line_as_it_is(tmp_path: Path, hub: Any) -> None:
    repo = a.town(tmp_path / "shop")
    a.serve(hub, repo.ids)  # type: ignore[attr-defined]
    file = tmp_path / "results.jsonl"
    data = (doubled(db.rich(0, repo="acme/shop", branch="main"), "head", A) + "\n").encode("ascii")
    file.write_bytes(data)
    assert a.reason_of(lambda: a.call(repo, hub, to=f"file:{file}")) == ("results", RESULT_LINE.format(n=1))
    assert file.read_bytes() == data and hub.targets() == []
