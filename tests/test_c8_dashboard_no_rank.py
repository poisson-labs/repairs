"""No rank, badge or score: every list is in its stated order and never the order of a number,
none of the words is on the page, and a comparison's word looks the same whatever it is
(C8.132)."""

from __future__ import annotations

import difflib
from typing import Any

import pytest

import repairs_dashboard as db

ROWS = [("build", "a-model", 1, 40), ("build", "b-model", 10, 40), ("build", "c-model", 20, 40), ("fix", "a-model", 2, 40), ("fix", "z-model", 39, 40), ("unknown", "m-model", 0, 0)]


def test_c8_132_the_by_model_table_is_in_the_document_s_order_whatever_the_rates() -> None:
    # Rates that rise with the text order, then the same rows with rates that fall with it: the order is the document's each time.
    for rows in (ROWS, [(kind, model, 40 - k if n else 0, n) for kind, model, k, n in ROWS]):
        document = db.by_model(rows=[db.row(*found) for found in rows], comparisons=[])
        table = db.page([db.line(0)], by_model=document).table("by-model")
        assert [(row[0], row[1]) for row in table.rows] == [(kind, model) for kind, model, _, _ in rows]
    # And a document whose rows are in neither the order of a rate nor text order is drawn as it is.
    mixed = [ROWS[2], ROWS[0], ROWS[4], ROWS[1], ROWS[5], ROWS[3]]
    document = db.by_model(rows=[db.row(*found) for found in mixed], comparisons=[])
    table = db.page([db.line(0)], by_model=document).table("by-model")
    assert [(row[0], row[1]) for row in table.rows] == [(kind, model) for kind, model, _, _ in mixed]


def test_c8_132_the_by_model_comparisons_are_in_the_document_s_order() -> None:
    pairs = [db.pair("build", "a-model", "c-model", p=0.9), db.pair("build", "a-model", "b-model", p=0.001), db.pair("fix", "a-model", "z-model", p=0.5)]
    table = db.page([db.line(0)], by_model=db.by_model(comparisons=pairs)).table("by-model", 1)
    assert [(row[0], row[1], row[2]) for row in table.rows] == [("build", "a-model", "c-model"), ("build", "a-model", "b-model"), ("fix", "a-model", "z-model")]


@pytest.mark.parametrize("falling", (False, True))
def test_c8_132_the_parts_of_the_system_are_in_text_order_with_none_last_whatever_the_rates(falling: bool) -> None:
    names = ["(none)", "alpha", "beta", "delta", "gamma"]
    made = db.rich(0)
    made["by_node"] = {name: {"labeled": db.rate((4 - i if falling else i) * 5 + 1, 40), "revert": db.rate((i if falling else 4 - i) * 5, 40)} for i, name in enumerate(names)}
    assert list(made["by_node"]) == sorted(made["by_node"]), "sorted keys put (none) first in the line"
    assert db.page([made]).table("by-node").column("Part of the system") == ["alpha", "beta", "delta", "gamma", "(none)"]


@pytest.mark.parametrize("falling", (False, True))
def test_c8_132_the_releases_are_in_the_line_s_order_whatever_the_counts(falling: bool) -> None:
    tags = ["v0.3.0", "v0.1.0", "v0.2.0", "v0.10.0"]
    counts = [9, 5, 7, 1] if falling else [1, 7, 5, 9]
    made = db.rich(0)
    made["escapes"] = {name: db.escapes(sum(counts), list(zip(tags, counts, reversed(counts)))) for name in ("labeled", "revert", "confirmed", "inferred")}
    costs = [db.release(tag, float(count * 100), sessions=count) for tag, count in zip(tags, counts)]
    page = db.page([made], cost=db.cost(releases=costs))
    for node in page.section("escapes").all("table"):
        assert db.Table(node).column("Release") == tags
    assert page.table("cost").column("Release") == tags


def test_c8_132_the_classes_the_reasons_and_the_lines_are_in_their_stated_orders_whatever_the_counts() -> None:
    made = db.rich(1)
    made["by_class"] = {"docs": {"labeled": db.rate(30, 40), "revert": db.rate(30, 40)}, "product": {"labeled": db.rate(1, 40), "revert": db.rate(1, 40)}, "tests_ci": {"labeled": db.rate(15, 40), "revert": db.rate(15, 40)}}
    made["labeled"]["unresolved"] = dict(zip(db.UNRESOLVED, (1, 50, 3, 40, 5, 30, 7)))
    first = db.rich(0)
    first["labeled"]["rate"] = db.rate(39, 40)
    page = db.page([first, made], by_model=db.by_model(unattributed={"landings": 9, "matured": 9, "repaired_in_window": 1, "reasons": {"no_model": 1, "no_session": 5, "several_sessions": 3}}))
    assert page.table("by-class").column("Class") == ["product", "tests_ci", "docs"]
    assert page.table("labeled").column("Reason") == list(db.UNRESOLVED)
    assert page.table("lines").column("As of") == [first["as_of"], made["as_of"]]
    assert [item.text for item in page.section("by-model").one("ul").kids] == ["no_session: 5", "several_sessions: 3", "no_model: 1"]


def clean_inputs() -> dict[str, Any]:
    """A page with every section, from inputs that hold none of the words."""
    at = db.stamp(db.BASE + db.DAY)
    periods = [db.period("baseline", None, at, 4, 25), db.period("review at merge", at, None, 1, 15)]
    lines = [db.rich(0), db.rich(1, window_days=45), db.rich(2, periods=periods, comparisons=[db.comparison("baseline", "review at merge", at, word="lower", hindsight=True)])]
    return {"lines": lines, "by_model": db.by_model(), "cost": db.cost()}


@pytest.mark.parametrize("private", (False, True), ids=("public", "private"))
def test_c8_132_none_of_the_words_is_on_the_page(private: bool) -> None:
    given = clean_inputs()
    page = db.page(given["lines"], **({"by_model": given["by_model"], "cost": given["cost"]} if private else {}))
    assert page.has("periods") and page.has("inferred") and page.has("by-node")
    words = page.words()
    assert len(words) > 300
    for word in db.NO_WORDS:
        count = words.count(word)
        assert count == (1 if word == "top" else 0), (word, count)
    assert page.header.get("id") == "top"
    assert [node.tag for node in page.nodes if node.get("id") == "top"] == ["header"]
    assert [node.tag for node in page.nodes if "top" in (node.get("class") or "").lower().split()] == []


@pytest.mark.parametrize("private", (False, True), ids=("public", "private"))
def test_c8_132_no_id_or_class_holds_a_word_that_judges(private: bool) -> None:
    given = clean_inputs()
    page = db.page(given["lines"], **({"by_model": given["by_model"], "cost": given["cost"]} if private else {}))
    for node in page.nodes:
        for key in ("id", "class"):
            value = (node.get(key) or "").lower()
            if (node.tag, key, value) == ("header", "id", "top"):
                continue
            for word in db.NO_NAMES:
                assert word not in value, (node.tag, key, value, word)


def test_c8_132_the_word_check_does_see_a_word_in_text_in_an_id_and_in_a_class() -> None:
    # The control: the reader finds such a word wherever one could be, and leaves the stylesheet's own words alone.
    made = db.Page(
        '<!DOCTYPE html>\n<html lang="en"><head><title>Best</title><style>td { vertical-align: top; margin-top: 1px }</style></head>'
        '<body><header id="top"><p class="rank-1">The Winner</p></header><main><svg><title id="score-chart">x</title><text>medal</text></svg></main></body></html>\n'
    )
    words = made.words()
    assert [word for word in db.NO_WORDS if word in words] == ["rank", "score", "best", "winner", "medal", "top"]
    assert words.count("top") == 1 and "vertical" not in words and "margin" not in words


def differing(a: str, b: str) -> list[tuple[str, str]]:
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return [(a[i1:i2], b[j1:j2]) for op, i1, i2, j1, j2 in matcher.get_opcodes() if op != "equal"]


@pytest.mark.parametrize("first, second", (("lower", "higher"), ("lower", "no significant change"), ("higher", "too small to tell")))
def test_c8_132_two_pages_that_differ_in_a_period_s_word_differ_only_in_its_letters(first: str, second: str) -> None:
    def made(word: str) -> str:
        at = db.stamp(db.BASE + db.DAY)
        periods = [db.period("baseline", None, at, 4, 25), db.period("review at merge", at, None, 1, 15)]
        # The same numbers under both words, and no note that follows a word.
        change = db.comparison("baseline", "review at merge", at, word=word, p=0.01, p_holm=0.02, lo=-0.3, hi=-0.1, smallest_fall=0.05, hindsight=False)
        if word == "too small to tell":
            return db.html_of([db.rich(0), db.rich(2, periods=periods, comparisons=[change])]).replace(f"<td>{db.sentence(7)}</td>", "<td></td>")
        return db.html_of([db.rich(0), db.rich(2, periods=periods, comparisons=[change])])

    a, b = made(first), made(second)
    assert a.count(f">{first}<") == 1 and b.count(f">{second}<") == 1
    assert a.replace(f">{first}<", ">WORD<") == b.replace(f">{second}<", ">WORD<")
    assert a != b


@pytest.mark.parametrize("first, second", (("lower", "higher"), ("lower", "no significant difference"), ("higher", "too small to tell")))
def test_c8_132_two_pages_that_differ_in_a_model_pair_s_word_differ_only_in_its_letters(first: str, second: str) -> None:
    def made(word: str) -> str:
        return db.html_of([db.rich(0)], by_model=db.by_model(comparisons=[db.pair("build", db.OPUS, db.SONNET, word=word)]))

    a, b = made(first), made(second)
    assert a.count(f">{first}<") == 1 and b.count(f">{second}<") == 1
    assert a.replace(f">{first}<", ">WORD<") == b.replace(f">{second}<", ">WORD<")
    for old, new in differing(a, b):
        assert set(old + new) <= set(first + second), (old, new)


def test_c8_132_a_rate_s_markup_is_the_same_whatever_the_rate() -> None:
    def made(k: int) -> str:
        line = db.line(0)
        for name in db.FAMILIES:
            line[name]["rate"] = db.rate(k, 40)
        return db.html_of([line])

    low, high = db.Page(made(1)), db.Page(made(39))
    assert [(node.tag, node.attrs) for node in low.nodes if node.tag not in ("path", "text")] == [(node.tag, node.attrs) for node in high.nodes if node.tag not in ("path", "text")]
    assert [(node.tag, node.get("class")) for node in low.nodes] == [(node.tag, node.get("class")) for node in high.nodes]
