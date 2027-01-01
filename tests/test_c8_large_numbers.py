"""A number no float holds is out of range wherever a file gives one: it is refused in the words of a
line, or of a document, that cannot be read."""

from __future__ import annotations

import json
from typing import Any, Iterator

import pytest

import repairs_dashboard as db
import repairs_report as r

LINE = "line {n} of the results file is not a result line this version reads."
#: Just over the largest float, far over it, and with more digits than Python turns to a number.
LARGE = {"over the largest float": str(2 * 10**308), "four hundred digits": "9" * 400, "five thousand digits": "9" * 5000, "a float's text": "1e999"}


def numbers(value: Any, at: tuple[Any, ...] = ()) -> Iterator[tuple[Any, ...]]:
    """The way to every number a document holds."""
    if isinstance(value, dict):
        for key, held in value.items():
            yield from numbers(held, (*at, key))
    elif isinstance(value, list):
        for place, held in enumerate(value):
            yield from numbers(held, (*at, place))
    elif type(value) in (int, float):
        yield at


def put(document: dict[str, Any], at: tuple[Any, ...], text: str) -> bytes:
    """The document's JSON with the number at `at` written as `text`."""
    made = json.loads(json.dumps(document))
    held = made
    for key in at[:-1]:
        held = held[key]
    held[at[-1]] = "NUMBER"
    return json.dumps(made, sort_keys=True).replace('"NUMBER"', text).encode("ascii")


def one_of_each(document: dict[str, Any]) -> list[tuple[Any, ...]]:
    """One way to each key that holds a number: the same key of two classes is one case."""
    seen: dict[tuple[Any, ...], tuple[Any, ...]] = {}
    for at in numbers(document):
        seen.setdefault((at[0], *[key for key in at[1:] if isinstance(key, str)][-1:]), at)
    return list(seen.values())


RICH = db.rich(0, repo="acme/shop", branch="main")


@pytest.mark.parametrize("large", LARGE)
def test_the_dashboard_refuses_the_line_by_its_number(large: str) -> None:
    for at in numbers(RICH):
        db.refuses_line(db.dumps(RICH).encode("ascii") + b"\n" + put(RICH, at, LARGE[large]) + b"\n", 2)


@pytest.mark.parametrize("large", LARGE)
@pytest.mark.parametrize("kind", ["by-model", "cost"])
def test_the_dashboard_refuses_a_private_document_with_one(kind: str, large: str) -> None:
    document = db.by_model() if kind == "by-model" else db.cost()
    db.private(document, kind)
    wrong = db.refusal(lambda: db.private(put(document, ("schema",), "7"), kind))
    for at in numbers(document):
        assert db.refusal(lambda at=at: db.private(put(document, at, LARGE[large]) + b"\n", kind)) == (wrong[0], db.refusal(lambda: db.private(b"[]", kind))[1])


@pytest.mark.parametrize("value", ["1e308", "1" + "0" * 308, "1e300"])
def test_every_number_a_float_holds_is_drawn_or_refused(value: str) -> None:
    """Nothing between: no line that loads stops the page."""
    for at in one_of_each(RICH):
        try:
            db.html_of(put(RICH, at, value) + b"\n")
        except db.dash().DashboardError as refusal:
            assert refusal.reason == "results"
    for kind, document in (("by_model", db.by_model()), ("cost", db.cost())):
        for at in one_of_each(document):
            try:
                db.html_of([db.rich(0)], **{kind: put(document, at, value) + b"\n"})
            except db.dash().DashboardError as refusal:
                assert refusal.reason == "private"


def given() -> Any:
    return r.inputs([r.landing(n, r.BASE + n * r.DAY, pr=n + 1) for n in range(3)])


def reason(earlier: bytes) -> tuple[str, str]:
    with pytest.raises(r.rp().ReportError) as caught:
        r.run(given(), earlier=earlier)
    return caught.value.reason, str(caught.value)


@pytest.mark.parametrize("large", LARGE)
@pytest.mark.parametrize("key", ["days", "from_pr", "to_pr"])
def test_the_report_refuses_a_link_with_one(key: str, large: str) -> None:
    data = db.dumps(RICH).encode("ascii") + b"\n" + put(RICH, ("new_links", 0, key), LARGE[large]) + b"\n"
    assert reason(data) == ("results", LINE.format(n=2))
