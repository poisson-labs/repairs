"""No number on the page adds two families: every count is its own family's, no sum of two
families' counts is anywhere, and no place a number is read in holds two families (C8.131)."""

from __future__ import annotations

import itertools
import re
from typing import Any

import pytest

import repairs_dashboard as db

FOUR = ("labeled", "revert", "confirmed", "inferred")
TAGS = ("v0.1.0", "v0.2.0")

#: Each family's own value for each key. Every value is different from every other, and no two
#: of one key add up to any number the page would otherwise hold (checked below).
VALUES: dict[str, dict[str, int]] = {
    "k": {"labeled": 1013, "revert": 2027, "confirmed": 4051, "inferred": 8101},
    "n": {"labeled": 10103, "revert": 20201, "confirmed": 40423, "inferred": 80809},
    "repairing": {"labeled": 1103, "revert": 2207, "confirmed": 4409},
    "repaired": {"labeled": 1201, "revert": 2411, "confirmed": 4801},
    "repaired_in_window": {"labeled": 1301, "revert": 2609, "confirmed": 5209},
    "escapes": {"labeled": 1409, "revert": 2801, "confirmed": 5623, "inferred": 11239},
    "unresolved": {"labeled": 1511, "revert": 3011, "confirmed": 6029},
    "held 0": {"labeled": 1601, "revert": 3203, "confirmed": 6421, "inferred": 12809},
    "shipped 0": {"labeled": 1709, "revert": 3407, "confirmed": 6803, "inferred": 13613},
    "held 1": {"labeled": 1801, "revert": 3607, "confirmed": 7207, "inferred": 14411},
    "shipped 1": {"labeled": 1901, "revert": 3803, "confirmed": 7603, "inferred": 15217},
}
ISSUE_REPAIRS, NEAR_MISSES = 907, 811
#: The inferred family's low rate is the revert family's own counts in a real line; here it has its own, to be found by.
LOW = (8123, 80809)
ALL, MATURED, WITH_PR = 90001, 80809, 70001


def fixture(place: int = 0) -> dict[str, Any]:
    made = db.rich(place, landings={"all": ALL, "matured": MATURED, "with_pr": WITH_PR})
    for name in db.FAMILIES:
        family = made[name]
        family["rate"] = db.rate(VALUES["k"][name], VALUES["n"][name])
        family["repairing"], family["repaired"], family["repaired_in_window"] = (VALUES[key][name] for key in ("repairing", "repaired", "repaired_in_window"))
        family["unresolved"] = {reason: 0 for reason in db.UNRESOLVED} | {"unknown": VALUES["unresolved"][name]}
    made["any_repair"] = {"known": 6007}  # between the largest of the three and their sum, and no sum of two
    made["labeled"] |= {"issue_repairs": ISSUE_REPAIRS, "near_misses": NEAR_MISSES}
    made["inferred"] = db.inferred_on(LOW, (VALUES["k"]["inferred"], VALUES["n"]["inferred"]))
    made["escapes"] = {
        name: db.escapes(VALUES["escapes"][name], [(tag, VALUES[f"held {i}"][name], VALUES[f"shipped {i}"][name]) for i, tag in enumerate(TAGS)]) for name in FOUR
    }
    made["by_class"] = {cls: {"labeled": db.rate(3, 20), "revert": db.rate(2, 30)} for cls in db.CLASSES}
    made["by_node"] = {"cart": {"labeled": db.rate(3, 20), "revert": db.rate(2, 30)}}
    return made


def own(name: str) -> set[int]:
    """The numbers that are this family's alone."""
    found = {values[name] for values in VALUES.values() if name in values}
    if name == "labeled":
        found |= {ISSUE_REPAIRS, NEAR_MISSES}
    if name == "inferred":
        found |= set(LOW)
    return found - ({VALUES["n"]["inferred"]} if name == "inferred" else set())


def sums() -> dict[int, str]:
    """Every sum of two or more families' values for one key, with what it adds."""
    found: dict[int, str] = {}
    for key, values in VALUES.items():
        for size in range(2, len(values) + 1):
            for names in itertools.combinations(values, size):
                found[sum(values[name] for name in names)] = f"{key}: {' + '.join(names)}"
    for name in FOUR:  # a total over the releases of one family
        for kind in ("held", "shipped"):
            found[VALUES[f"{kind} 0"][name] + VALUES[f"{kind} 1"][name]] = f"{kind}, both releases: {name}"
        found[VALUES["held 0"][name] + VALUES["shipped 0"][name]] = f"held + shipped, first release: {name}"
    found[LOW[0] + VALUES["k"]["inferred"]] = "k: inferred low + high"
    found[LOW[0] + VALUES["k"]["revert"]] = "k: inferred low + revert"
    return found


def numbers_in(text: str) -> set[int]:
    return {int(found) for found in re.findall(r"\d+", text)}


def test_c8_131_the_fixture_s_values_differ_and_no_sum_is_a_number_the_page_would_hold() -> None:
    every = [value for values in VALUES.values() for value in values.values()] + [ISSUE_REPAIRS, NEAR_MISSES, LOW[0]]
    assert len(set(every)) == len(every), "each family's value for each key is its own"
    held = set(every) | {ALL, MATURED, WITH_PR, 30, 7, 14, 3, 20, 2, 40, 95}
    made = fixture()
    held |= numbers_in(made["as_of"]) | numbers_in(db.CHANGED_AT) | {4, 25, 1, 15, 0}
    for total, what in sums().items():
        assert total not in held, what
        assert total > 2100, what


@pytest.fixture(scope="module")
def page() -> db.Page:
    return db.page([fixture(0), fixture(1)])


def test_c8_131_no_sum_of_two_families_values_is_anywhere_on_the_page(page: db.Page) -> None:
    found = numbers_in(page.raw)
    for total, what in sums().items():
        assert total not in found, what
        assert str(total) not in page.raw, what


@pytest.mark.parametrize("name", db.FAMILIES)
def test_c8_131_every_count_in_a_family_s_section_is_that_family_s_own(page: db.Page, name: str) -> None:
    made = fixture(1)
    k, n = VALUES["k"][name], VALUES["n"][name]
    paragraphs = page.paragraphs(name)
    assert paragraphs[0] == f"Defect rate: {db.rate_line(made[name]['rate'])}" and f"({k} of {n})" in paragraphs[0]
    tail = f", {ISSUE_REPAIRS} of them naming an issue" if name == "labeled" else ""
    assert paragraphs[1] == f"Repair share: {db.share(VALUES['repairing'][name] / ALL)} ({VALUES['repairing'][name]} of {ALL}){tail}"
    if name == "labeled":
        assert paragraphs[2] == f"Near misses: {NEAR_MISSES}"
    assert page.table(name).rows[5] == ["unknown", str(VALUES["unresolved"][name])]
    section = page.section(name)
    text = section.text
    for other in FOUR:
        if other != name:
            for value in own(other):
                assert str(value) not in text, (other, value)


def test_c8_131_the_inferred_section_s_counts_are_the_inferred_family_s_own(page: db.Page) -> None:
    made = fixture(1)
    paragraphs = page.paragraphs("inferred")
    assert paragraphs[3] == f"Low, reverts only: {db.rate_line(made['inferred']['low'])}" and f"({LOW[0]} of {LOW[1]})" in paragraphs[3]
    assert paragraphs[4] == f"High, reverts and inferred links, each change once: {db.rate_line(made['inferred']['high'])}"
    assert f"({VALUES['k']['inferred']} of {VALUES['n']['inferred']})" in paragraphs[4]
    assert paragraphs[5] == f"Range: {db.share(made['inferred']['interval']['lo'])} to {db.share(made['inferred']['interval']['hi'])}"
    text = page.section("inferred").text
    for other in db.FAMILIES:
        for value in own(other):
            assert str(value) not in text, (other, value)


def test_c8_131_each_escapes_count_is_its_family_s_own_under_its_own_heading(page: db.Page) -> None:
    section = page.section("escapes")
    assert section.tags() == ["h2", *(["h3", "p", "table"] * 4)]
    assert [node.text for node in section.all("h3")] == ["Labeled", "Reverts", "Confirmed links", "Inferred"]
    tables = [db.Table(node) for node in section.all("table")]
    for name, paragraph, table in zip(FOUR, section.all("p"), tables):
        assert paragraph.text == f"Escapes: {VALUES['escapes'][name]}"
        assert table.head == ["Release", "Held a change repaired later", "Shipped a repair of a released change"], "no column beyond the three"
        assert table.rows == [[tag, str(VALUES[f"held {i}"][name]), str(VALUES[f"shipped {i}"][name])] for i, tag in enumerate(TAGS)], "one row per release and no other"
        for cells in table.cells:
            assert all(cell.get("colspan") is None for cell in cells)
    assert len(tables) == 4 and section.all("ul") == []


def test_c8_131_the_header_holds_no_family_s_count(page: db.Page) -> None:
    assert len(page.facts()) == 10
    header = page.header.text
    for name in FOUR:
        for value in own(name):
            assert str(value) not in header, (name, value)
    assert page.fact("Changes merged") == str(ALL) and page.fact("Changes at least 30 days old") == str(MATURED) and page.fact("Tied to a pull request") == str(WITH_PR)


def families_in(text: str) -> set[str]:
    found = numbers_in(text)
    return {name for name in FOUR if own(name) & found}


def test_c8_131_no_paragraph_list_item_table_cell_or_chart_holds_numbers_of_two_families(page: db.Page) -> None:
    seen: set[str] = set()
    for node in page.nodes:
        if node.tag in ("p", "li", "td", "th", "svg", "summary", "caption", "h1", "h2", "h3"):
            found = families_in(node.text)
            assert len(found) <= 1, (node.tag, node.text[:200], found)
            seen |= found
    assert seen == set(FOUR), "each family's numbers were found somewhere, so the check above looked at them"


def test_c8_131_the_inferred_numbers_are_in_their_three_places_and_nowhere_else(page: db.Page) -> None:
    inferred = {str(value) for value in own("inferred")}
    section_12 = page.table("lines")
    column = section_12.head.index("Inferred")
    allowed: list[db.Node] = [page.section("inferred")]
    kids = page.section("escapes").kids
    start = [i for i, node in enumerate(kids) if node.tag == "h3" and node.text == "Inferred"][0]
    allowed += kids[start:]
    allowed += [cells[column] for cells in section_12.cells]
    inside = {id(node) for top in allowed for node in top.walk()}
    for node in page.nodes:
        if id(node) in inside or node.tag == "style":
            continue
        for value in inferred:
            assert value not in node.own, (node.tag, node.own[:120], value)
    assert all(any(value in top.text for top in allowed) for value in inferred)
    # Section 12: one column per family, each cell its own family's rate and no other family's count.
    made = fixture(0)
    for row in section_12.records():
        assert row["Labeled"] == db.rate_line(made["labeled"]["rate"]) and row["Reverts"] == db.rate_line(made["revert"]["rate"]) and row["Confirmed"] == db.rate_line(made["confirmed"]["rate"])
        low, high, interval = made["inferred"]["low"], made["inferred"]["high"], made["inferred"]["interval"]
        assert row["Inferred"] == f"{db.share(low['share'])} to {db.share(high['share'])}, interval {db.share(interval['lo'])} to {db.share(interval['hi'])}"


def test_c8_131_with_inference_off_everywhere_no_inferred_number_is_on_the_page() -> None:
    lines = []
    for place in (0, 1):
        made = fixture(place)
        made["inferred"] = {"on": False, "low": db.rate(*LOW), "high": db.rate(VALUES["k"]["inferred"], VALUES["n"]["inferred"])}
        made["escapes"]["inferred"] = None
        lines.append(made)
    page = db.page(lines)
    for value in own("inferred"):
        assert str(value) not in page.raw, value
    assert "Inferred" not in page.seen()


def test_c8_131_the_links_table_has_one_row_per_link_its_family_in_basis() -> None:
    made = fixture(0)
    made["new_links"] = [db.link(1, 2, basis=basis) for basis in db.BASES]
    page = db.page([made])
    assert page.table("links").column("Basis") == list(db.BASES)
    assert "all families" not in page.seen().lower() and "combined" not in page.seen().lower()


@pytest.mark.parametrize("word", ("total", "totals", "sum", "overall", "combined", "average", "mean", "altogether"))
def test_c8_131_no_figure_is_named_as_a_combination(page: db.Page, word: str) -> None:
    private = db.page([fixture(0)], by_model=db.by_model(), cost=db.cost())
    for made in (page, private):
        assert word not in made.words(), word
