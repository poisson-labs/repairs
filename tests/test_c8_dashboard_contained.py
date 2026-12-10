"""The page is self-contained: only the elements and attributes it may use, no script, nothing
that names a host, a stylesheet that can draw no word and load nothing, and every text from a
file escaped wherever it is written (C8.133)."""

from __future__ import annotations

import functools
import html
import re
from typing import Any

import pytest

import repairs_dashboard as db

SCRIPT = "<script>x</script>"
IMG = f'"><img src=http://{db.HOST}/a>'
URL = f"url(https://{db.HOST}/b)"
CHANGES = (SCRIPT, IMG, URL)
NODE = "pay<ments&more>"
TAG = "v1.0<&>"
BRANCH = "main<&\"'>"


def times() -> list[str]:
    return [db.stamp(db.BASE + days * db.DAY) for days in (1, 2, 3)]


def hostile(place: int, *, names: tuple[str, ...] = CHANGES, node: str = NODE, tag: str = TAG, branch: str = BRANCH) -> dict[str, Any]:
    """A line that declares three process changes, each named with markup, with a node id and a tag that hold `<` and `&`."""
    at = times()
    bounds = [None, *at, None]
    periods = [db.period(name, bounds[i], bounds[i + 1], 2 + i, 20 + i) for i, name in enumerate(("baseline", *names))]
    comparisons = [db.comparison(("baseline", *names)[i], names[i], at[i], hindsight=bool(i % 2)) for i in range(3)]
    made = db.rich(place, as_of=db.stamp(db.BASE + (0, 2.5, 5)[place] * db.DAY), branch=branch, periods=periods, comparisons=comparisons)
    made["by_node"] = {node: made["by_node"]["cart"], "(none)": made["by_node"]["(none)"]}
    for name in ("labeled", "revert", "confirmed", "inferred"):
        made["escapes"][name]["releases"][0]["tag"] = tag
    made["new_links"][0]["escape"] = tag
    made["versions"] = {"poisson-repairs": "0.1.0+<b>", "poisson-graph": "0.2.0&amp;", "poisson-prove": "0.7.0\"'"}
    return made


def lines() -> list[dict[str, Any]]:
    """Three lines whose times span the start of each of the three changes."""
    return [hostile(0), hostile(1), hostile(2)]


@functools.cache
def pages() -> dict[str, db.Page]:
    return {
        "plain": db.page([db.rich(0), db.rich(1, window_days=45), db.rich(2)]),
        "hostile": db.page(lines()),
        "private": db.page(lines(), by_model=db.by_model(branch=BRANCH), cost=db.cost(releases=[db.release(TAG, 12.5), db.release("v2", None, sessions=0)])),
        "not read": db.page([hostile(0), db.not_read(hostile(1))]),
        "one line": db.page([db.line(0)]),
    }


CASES = ("hostile", "not read", "one line", "plain", "private")


@pytest.mark.parametrize("case", CASES)
def test_c8_133_the_page_has_only_the_elements_and_attributes_it_may_use(case: str) -> None:
    page = pages()[case]
    for node in page.nodes:
        assert node.tag in db.ELEMENTS, node.tag
        for key, value in node.attrs:
            assert key in db.ATTRIBUTES, (node.tag, key)
            assert value is not None, (node.tag, key)
    # `title` is an element of the head and of a chart, and of nothing else; the chart's elements are inside a chart.
    for node in page.nodes:
        if node.tag == "title":
            assert node.parent is not None and node.parent.tag in ("head", "svg")
        if node.tag in ("g", "path", "line", "text"):
            assert node.inside("svg"), node.tag
        if node.tag == "svg":
            assert not node.inside("svg") and all(child.tag in ("title", "g", "path", "line", "text") for child in node.walk()[1:])


@pytest.mark.parametrize("case", CASES)
def test_c8_133_every_chart_starts_with_the_same_text(case: str) -> None:
    page = pages()[case]
    charts = page.charts()
    assert page.raw.count("<svg") == len(charts) == page.raw.count(db.CHART_START)
    assert page.raw.count("viewBox") == len(charts) and "viewbox" not in page.raw
    for svg in charts:
        assert svg.get("viewbox") == "0 0 720 240"
        section = svg.parent.get("id") if svg.parent is not None else None
        assert section is not None
        db.check_svg(svg, section)
    if case != "one line":
        assert len(charts) >= 4


@pytest.mark.parametrize("case", CASES)
def test_c8_133_the_page_has_no_script(case: str) -> None:
    page = pages()[case]
    assert [node.tag for node in page.nodes if node.tag == "script"] == []
    assert "<script" not in page.raw.lower()
    for tag, key, value in page.attribute_values():
        assert not key.startswith("on"), (tag, key)
        assert "javascript:" not in value.lower(), (tag, key)
    assert "javascript:" not in page.raw.lower()


@pytest.mark.parametrize("case", CASES)
def test_c8_133_the_head_is_the_frame_with_the_policy_s_exact_content(case: str) -> None:
    page = pages()[case]
    assert page.head.tags() == ["meta", "meta", "meta", "title", "style"]
    equivs = [node for node in page.nodes if node.tag == "meta" and node.get("http-equiv") is not None]
    assert [node.attrs for node in equivs] == [[("http-equiv", "Content-Security-Policy"), ("content", "default-src 'none'; style-src 'unsafe-inline'")]]
    assert [node for node in page.nodes if node.tag == "meta" and node.parent is not page.head] == []
    assert "refresh" not in page.raw.lower()
    assert len([node for node in page.nodes if node.tag == "style"]) == 1


@pytest.mark.parametrize("case", CASES)
def test_c8_133_no_element_names_an_address(case: str) -> None:
    page = pages()[case]
    for node in page.nodes:
        assert node.tag not in db.NO_ELEMENTS, node.tag
        for key, _ in node.attrs:
            assert key not in db.ADDRESS_ATTRIBUTES, (node.tag, key)
            assert key != "style", (node.tag, "a style attribute")
    for tag, key, value in page.attribute_values():
        assert "//" not in value, (tag, key, value)
        assert "url(" not in value.lower() and "@import" not in value.lower(), (tag, key, value)


@pytest.mark.parametrize("case", CASES)
def test_c8_133_the_stylesheet_holds_nothing_that_loads_or_draws_a_word(case: str) -> None:
    style = pages()[case].style
    assert style.strip() != ""
    assert style.isascii()
    lowered = style.lower()
    for banned in ("url(", "@import", "@font-face", "\\", "//", "<"):
        assert banned not in lowered, banned
    assert re.search(r"content\s*:", lowered) is None, "a content property"
    ats = re.findall(r"@[^{;]*", style)
    assert style.count("@") == len(ats) and 1 <= len(ats) <= 2
    for found in ats:
        assert re.fullmatch(r"@media \(prefers-color-scheme: (light|dark)\)\s*", found), found
    assert "prefers-color-scheme" in style
    assert db.HOST not in style and "sentinel" not in lowered
    assert style == pages()["one line"].style, "the stylesheet is fixed text"


@pytest.mark.parametrize("case", CASES)
def test_c8_133_no_attribute_value_holds_text_from_an_input(case: str) -> None:
    page = pages()[case]
    fixed_ids = {"top", *(name for name, _ in db.SECTIONS), *(f"{name}-chart" for name, _ in db.SECTIONS)}
    for tag, key, value in page.attribute_values():
        if key in ("id", "aria-labelledby"):
            assert value in fixed_ids, (tag, key, value)
        elif key == "class":
            assert re.fullmatch(r"[a-z][a-z -]*", value), (tag, key, value)
        elif key in ("x", "y", "x1", "y1", "x2", "y2", "width", "height", "colspan"):
            assert re.fullmatch(r"-?\d+(\.\d+)?", value), (tag, key, value)
        elif key == "d":
            assert re.fullmatch(r"[MLHVh0-9. -]*", value), (tag, key, value)
        for text in (db.HOST, "script", "<", "&", "payments", "v1.0", "main", "acme", db.ident(0)[:8], "0.7.0"):
            assert text not in value, (tag, key, value)


def test_c8_133_each_process_change_s_name_is_escaped_in_each_place_it_is_written() -> None:
    page = pages()["hostile"]
    periods, comparisons = page.tables("periods")
    assert periods.column("Period") == ["baseline", *CHANGES]
    assert comparisons.column("Before") == ["baseline", SCRIPT, IMG] and comparisons.column("After") == list(CHANGES)
    # Every chart over time draws each change's name, and the reader sees the name itself: it was text, not markup.
    for section in ("labeled", "revert", "confirmed", "inferred"):
        svg = page.chart(section)
        assert db.labels(svg, "period") == list(CHANGES), section
        assert db.marks(svg, "period") == [db.fx(db.x_at(lines(), when)) for when in times()]
    assert db.labels(page.chart("curve"), "period") == []
    for name in CHANGES:
        escaped = html.escape(name, quote=True)
        assert page.raw.count(escaped) == 4 + {SCRIPT: 3, IMG: 3, URL: 2}[name], name
        if name != URL:  # (the third name holds nothing to escape: it is text wherever it is, as the reader showed)
            assert escaped != name and name not in page.raw, name
    assert "&lt;script&gt;x&lt;/script&gt;" in page.raw
    assert f"&quot;&gt;&lt;img src=http://{db.HOST}/a&gt;" in page.raw


@pytest.mark.parametrize("case", ("hostile", "private"))
def test_c8_133_the_sentinel_host_appears_only_as_escaped_text(case: str) -> None:
    page = pages()[case]
    assert db.HOST in page.raw
    for tag, key, value in page.attribute_values():
        assert db.HOST not in value and "sentinel" not in value, (tag, key)
    assert db.HOST not in page.style
    assert [node.tag for node in page.nodes if node.tag in ("img", "script")] == []
    in_text = sum(text.count(db.HOST) for text in page.texts())
    assert in_text == page.raw.count(db.HOST), "every place the host is written is text a reader sees"
    assert f"src=http://{db.HOST}/a>" not in page.raw and f"http://{db.HOST}/a&gt;" in page.raw


def test_c8_133_a_node_id_a_tag_a_branch_and_a_version_are_escaped_where_they_are_written() -> None:
    page = pages()["hostile"]
    assert page.table("by-node").column("Part of the system") == [NODE, "(none)"]
    for node in page.section("escapes").all("table"):
        assert db.Table(node).column("Release") == [TAG, "v0.2.0"]
    assert TAG in page.table("links").column("Escape")
    assert page.fact("Branch") == BRANCH and page.title == f"Repairs dashboard, acme/shop, {BRANCH}"
    assert page.fact("Computed with") == "poisson-repairs 0.1.0+<b>, poisson-graph 0.2.0&amp;, poisson-prove 0.7.0\"'"
    for raw_text in (NODE, TAG, BRANCH, "0.1.0+<b>"):
        assert raw_text not in page.raw
        assert html.escape(raw_text, quote=True) in page.raw
    assert "poisson-graph 0.2.0&amp;amp;," in page.raw
    private = pages()["private"]
    assert private.table("cost").column("Release") == [TAG, "v2"]
    assert f"Computed for shop, {BRANCH}, head" in private.paragraphs("by-model")[1]


def test_c8_133_text_from_a_private_document_is_escaped() -> None:
    model = "a.b_c-<"  # (not a model id: refused, so nothing of it is ever written)
    assert db.refusal(lambda: db.private(db.by_model(rows=[db.row("build", model, 1, 9)], comparisons=[]), "by-model"))[0] == "private"
    branch = "rel<ease>&\"x\""
    page = db.page([db.line(0, branch=branch)], by_model=db.by_model(branch=branch, repo="shop"), cost=db.cost(releases=[db.release("<b>&", 1.0)]))
    assert branch not in page.raw and "<b>&" not in page.raw
    assert f"Computed for shop, {branch}, head" in page.section("by-model").text
    assert page.table("cost").column("Release") == ["<b>&"]


@pytest.mark.parametrize("quote", ('"', "'"))
def test_c8_133_quotes_are_escaped_too(quote: str) -> None:
    name = f"a{quote}b{quote}c"
    made = hostile(2, names=(name, "second", "third"))
    page = db.page([hostile(0, names=(name, "second", "third")), made])
    assert page.table("periods").column("Period")[1] == name
    assert name not in page.raw and html.escape(name, quote=True) in page.raw
    assert ("&quot;" if quote == '"' else "&#x27;") in page.raw


def test_c8_133_a_two_sentence_note_is_one_run_of_text_with_no_markup() -> None:
    at = times()
    made = hostile(2)
    made["comparisons"][1] |= {"word": "too small to tell", "hindsight": True}
    page = db.page([hostile(0), made])
    cell = page.table("periods", 1).cells[1][-1]
    assert cell.text == f"{db.sentence(7)} {db.sentence(10)}" and cell.kids == []
    assert "<br" not in page.raw.lower()
    assert at[1] in page.table("periods", 1).column("Took effect")
