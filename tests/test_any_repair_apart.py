"""The count of changes that needed a repair is the one place where kinds of evidence meet. No other
count of changes in the document, the report or the page takes in two of them, but the top of the
inferred range, which is that range's own; and the page's limits say both."""

from __future__ import annotations

import itertools
from typing import Any

import pytest

import repairs_counted as counted
import repairs_dashboard as db
import repairs_report as r

#: Which of the changes each kind of evidence shows as repaired. Every kind overlaps the next, and
#: no count of two or three kinds together, as a union or as a sum, is a number of any one kind.
SHOWN = {"labeled": range(0, 41), "revert": range(37, 90), "confirmed": range(80, 151), "inferred": range(75, 92)}
MATURED = 211
OLD = 3000  # the pull requests' numbers start here, away from every count


def together() -> dict[int, str]:
    """Every number that takes in two kinds or more, but the inferred range's own top."""
    found = {}
    for size in (2, 3, 4):
        for names in itertools.combinations(SHOWN, size):
            if set(names) != {"revert", "inferred"}:
                found[len(set().union(*(SHOWN[name] for name in names)))] = " or ".join(names)
            found[sum(len(SHOWN[name]) for name in names)] = " + ".join(names)
    return found


KNOWN = len({*SHOWN["labeled"], *SHOWN["revert"], *SHOWN["confirmed"]})
ALONE = {len(shown) for shown in SHOWN.values()} | {len({*SHOWN["revert"], *SHOWN["inferred"]})}


@pytest.fixture(scope="module")
def made() -> Any:
    """One run of a branch on which all four kinds are there, with inference on and two releases."""
    pull, minute = OLD.__add__, r.DAY / 1440
    built = [r.landing(n, r.BASE + n * minute, pr=pull(n), nodes=("till",)) for n in range(MATURED)]
    end = MATURED
    built.append(r.landing(end, r.BASE + r.DAY, pr=pull(end), repairs=[pull(n) for n in SHOWN["labeled"]], reverts=SHOWN["revert"]))
    for n in SHOWN["inferred"]:
        built.append(r.landing(len(built), r.BASE + r.DAY + len(built) * minute, pr=pull(len(built)), fix=True, rewrites=[(n, "product", 4)]))
    built.append(r.landing(len(built), r.BASE + 31 * r.DAY - 12 * r.HOUR, pr=pull(len(built))))
    releases = [r.release("v1.0.0", built, MATURED - 1), r.release("v1.1.0", built, len(built) - 2)]
    given = r.inputs(built, releases=releases, confirmed=[(end, n) for n in SHOWN["confirmed"]])
    return r.run(given, inferred=True)


def test_the_branch_holds_what_the_test_says_and_no_number_is_two_things(made: Any) -> None:
    doc = r.document(made)
    assert {name: doc[name]["repaired_in_window"] for name in db.FAMILIES} == {name: len(SHOWN[name]) for name in db.FAMILIES}
    assert doc["inferred"]["low"]["k"] == len(SHOWN["revert"]) and doc["inferred"]["high"]["k"] == len({*SHOWN["revert"], *SHOWN["inferred"]})
    assert doc["escapes"]["inferred"]["links"] == len(SHOWN["inferred"]) and doc["landings"]["matured"] == MATURED
    others = ALONE | {MATURED, doc["landings"]["all"], doc["landings"]["with_pr"], *range(32)}
    assert KNOWN in together() and not others & set(together())


def test_the_document_holds_it_under_its_own_key_and_nowhere_else(made: Any) -> None:
    doc = r.document(made)
    assert doc.pop("any_repair") == {"known": KNOWN}
    held = {number: what for number, what in together().items() if number in r.numbers(doc)}
    assert held == {}


def test_the_report_holds_it_in_its_own_block_and_nowhere_else(made: Any) -> None:
    blocks = r.blocks(r.rp().render(made))
    (line,) = blocks.pop(counted.HEADING)
    assert r.whole_numbers(line) == [KNOWN, MATURED, 30, 30]
    for heading, lines in blocks.items():
        text = "\n".join(lines).replace(r.S[4], "")
        held = {number: what for number, what in together().items() if number in r.whole_numbers(text)}
        assert held == {}, heading
        assert "At least" not in text and "needed a repair" not in text, heading


def test_the_page_holds_it_in_its_first_section_and_nowhere_else(made: Any) -> None:
    page = db.page(made.line + "\n")
    assert r.whole_numbers(counted.shown(page)) == [KNOWN, MATURED, 30, 30]
    # The closed table of links says how many rows it has, of every kind: links, not changes.
    rows = page.section("links").one("summary")
    assert rows.text == f"Links, as each results line first listed them: {len(page.table('links').rows)}"
    first = {id(node) for node in [rows, *page.section(counted.SECTION).walk()]}
    seen = 0
    for node in page.nodes:
        if node.tag == "style" or id(node) in first:
            continue
        seen += 1
        held = {number: what for number, what in together().items() if number in r.whole_numbers(node.own)}
        assert held == {}, (node.tag, node.own[:200])
        assert "At least" not in node.own and "needed a repair" not in node.own, node.own[:200]
    assert seen > 100


def test_a_line_whose_count_is_its_own_shows_it_once_on_the_page() -> None:
    # Two lines written by hand, each with a count found nowhere else in it. Neither the table of every
    # line nor a chart holds it, and the earlier line's is nowhere at all.
    first, last = db.rich(0), db.rich(1)
    for made, known in ((first, 6011), (last, 7013)):
        made["landings"] |= {"all": 20011, "matured": 20000}
        for name, count in (("labeled", 4001), ("revert", 3001), ("confirmed", 2003)):
            made[name]["repaired_in_window"] = count
        made["any_repair"] = {"known": known}
    page = db.page([first, last])
    assert page.raw.count("7013") == 1 and "7013 of the 20000" in counted.shown(page)
    assert "6011" not in page.raw


# --- the limits ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("lines", [[db.line(0)], [db.rich(0), db.rich(1)], [db.not_read(db.line(0))]], ids=["a line", "a line with everything", "GitHub not read"])
def test_the_limits_say_what_is_apart_and_what_the_first_section_counts(lines: Any) -> None:
    said = [node.text for node in db.page(lines).section("limits").all("li")]
    assert said[3] == (
        "Labeled, revert, confirmed and inferred repairs are counted apart; no number on this page adds two of them. The first section counts a change once, "
        "whether a Repairs line, a revert or a confirmed pair shows its repair."
    )
    assert len(said) == 5 and [text for text in said if "counted apart" in text or "first section" in text] == [said[3]]
