"""The links an earlier results line lists are held to the document's own forms, every field of
them, by `report --results` and `append` as by `dashboard`; and each line a release wrote is read."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

import pytest

import repairs_action as a
import repairs_dashboard as db
import repairs_report as r

hub = a.hub  # the stand-in GitHub, as a fixture

#: One line from each release so far, as its own `append` wrote it for one history.
RELEASES = (Path(__file__).parent / "fixtures" / "c8_lines_of_releases.jsonl").read_bytes()
REFUSED = "line {n} of the results file is not a result line this version reads."

MISSING = object()
ID = "ab" * 20

#: Field by field, values the document never holds there.
BAD: dict[str, tuple[Any, ...]] = {
    "from": (MISSING, None, 7, "", "abc", ID.upper(), ID + "0", ID + "\n"),
    "to": (MISSING, None, 7, "", "abc", ID.upper(), ID[:-1]),
    "from_pr": (MISSING, 0, -1, 1.0, True, "2", [2]),
    "to_pr": (MISSING, 0, -1, 1.5, False, "1", {}),
    "basis": (MISSING, None, "", "guessed", "Labeled", ["labeled"]),
    "class": (MISSING, None, "", "code", ["product"]),
    "days": (MISSING, None, -0.5, -1, "1.0", True, float("inf"), float("-inf"), float("nan")),
    "escape": (MISSING, 3, "", "v0 1", "v0\t1", "v" * 256, ["v0.1.0"]),
}
#: Values it may hold there.
GOOD: dict[str, tuple[Any, ...]] = {
    "from_pr": (None, 1, 10**6), "to_pr": (None, 1), "basis": ("labeled", "revert", "confirmed", "inferred"),
    "class": ("product", "tests_ci", "docs"), "days": (0, 0.0, 3, 1e6), "escape": (None, "v0.1.0", "v" * 255),
}


def with_link(field: str, value: Any) -> dict[str, Any]:
    """A whole result line whose last link has `value` in `field`, or has no such field."""
    line = json.loads(json.dumps(db.rich(0, repo="acme/shop", branch="main")))
    assert line["new_links"], "the line has a link to change"
    if value is MISSING:
        del line["new_links"][-1][field]
    else:
        line["new_links"][-1][field] = value
    return line


def file_of(*lines: dict[str, Any]) -> bytes:
    """`json.dumps` writes an infinity as `Infinity`, which Python's reader takes back."""
    return b"".join(json.dumps(line, sort_keys=True).encode("ascii") + b"\n" for line in lines)


def given() -> Any:
    return r.inputs([r.landing(n, r.BASE + n * r.DAY, pr=n + 1) for n in range(3)])


def reason(call: Callable[[], Any]) -> tuple[str, str]:
    with pytest.raises(r.rp().ReportError) as caught:
        call()
    return caught.value.reason, str(caught.value)


@pytest.mark.parametrize(("field", "value"), [(field, value) for field, values in BAD.items() for value in values], ids=lambda v: "missing" if v is MISSING else repr(v)[:24])
def test_a_link_with_a_field_outside_its_form_refuses_the_line(field: str, value: Any) -> None:
    whole, file = db.rich(0, repo="acme/shop", branch="main"), file_of(db.rich(0), with_link(field, value))
    assert reason(lambda: r.run(given(), earlier=file)) == ("results", REFUSED.format(n=2))
    # The line may be another repo's or branch's: the file is one file.
    other = {**with_link(field, value), "branch": "release"}
    assert reason(lambda: r.run(given(), earlier=file_of(other, whole))) == ("results", REFUSED.format(n=1))
    db.refuses_line(file, 2)


@pytest.mark.parametrize(("field", "value"), [(field, value) for field, values in GOOD.items() for value in values], ids=lambda v: repr(v)[:24])
def test_a_link_with_every_field_in_its_form_is_read(field: str, value: Any) -> None:
    file = file_of(with_link(field, value))
    assert json.loads(r.run(given(), earlier=file).line)["new_links"] == []
    db.load(file)


def test_a_key_a_later_release_may_add_to_a_link_is_passed_over() -> None:
    line = with_link("days", 1.0)
    line["new_links"][-1]["later"] = {"more": 1}
    r.run(given(), earlier=file_of(line))
    db.load(file_of(line))


def test_append_leaves_such_a_file_as_it_is(tmp_path: Path, hub: Any) -> None:
    repo = a.town(tmp_path / "shop")
    a.serve(hub, repo.ids)  # type: ignore[attr-defined]
    file = tmp_path / "results.jsonl"
    data = file_of(with_link("from", "abc"))
    file.write_bytes(data)
    assert a.reason_of(lambda: a.call(repo, hub, to=f"file:{file}")) == ("results", REFUSED.format(n=1))
    assert file.read_bytes() == data and hub.targets() == [], "nothing was written, and nothing of GitHub read"


def test_every_line_a_release_wrote_is_read() -> None:
    lines = a.rows(RELEASES)
    assert [line["versions"]["poisson-repairs"] for line in lines] == ["0.1.0", "0.1.1", "0.1.2", "0.1.3"]
    assert {link["basis"] for line in lines for link in line["new_links"]} == {"labeled", "revert", "confirmed"}
    for line in (*([one] for one in lines), lines):
        file = file_of(*line)
        r.run(given(), earlier=file)
        db.load(file)


def test_append_goes_on_after_the_lines_of_every_release(tmp_path: Path, hub: Any) -> None:
    """The same history one landing later: no link those lines list is new again."""
    repo = a.town(tmp_path / "shop")
    a.serve(hub, repo.ids)  # type: ignore[attr-defined]
    file = tmp_path / "results.jsonl"
    file.write_bytes(RELEASES)
    a.appended(a.append(repo, hub, "--to", f"file:{file}"))
    data = file.read_bytes()
    assert data.startswith(RELEASES) and len(a.rows(data)) == 5
