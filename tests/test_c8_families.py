"""Four kinds of evidence, each counted on its own; the inferred range; escapes per family
(C8.41, C8.42, C8.98)."""

from __future__ import annotations

from typing import Any

import pytest
from poisson_graph import defects as d

import repairs_report as r

M = r.MIXED

#: Sums across families that no output may hold. `code` (revert or inferred, a landing counted
#: once) is the inferred family's own definition and is not one of them; revert plus inferred with
#: the shared landing counted twice is.
ACROSS = {
    M["labeled"] + M["revert"], M["labeled"] + M["inferred"], M["labeled"] + M["confirmed"], M["labeled"] + M["code"],
    M["confirmed"] + M["revert"], M["confirmed"] + M["inferred"], M["confirmed"] + M["code"], M["revert"] + M["inferred"],
    M["labeled"] + M["revert"] + M["confirmed"], M["labeled"] + M["inferred"] + M["confirmed"],
    M["labeled"] + M["revert"] + M["inferred"], M["revert"] + M["inferred"] + M["confirmed"],
    M["labeled"] + M["code"] + M["confirmed"], M["labeled"] + M["revert"] + M["inferred"] + M["confirmed"],
}


def family(given: Any, linked: Any, overall: dict[tuple[str, str], Any], name: str) -> dict[str, Any]:
    tally = overall[(name, "all")]
    value: dict[str, Any] = {
        "repairing": tally.repairing, "repaired": tally.repaired, "repaired_in_window": tally.repaired_in_window,
        "rate": r.tally_rate(tally),
        "unresolved": {
            reason: sum(1 for line in linked.unresolved if line.basis == name and line.reason == reason) for reason in d.UNRESOLVED_REASONS
        },
    }
    if name == "labeled":
        value["issue_repairs"] = tally.issue_repairs
        value["near_misses"] = given.collected.near_misses
        value["near_miss_pulls"] = []  # a record built by hand has a count and no numbers
    return value


def escapes_of(given: Any, linked: Any, basis: str) -> dict[str, Any]:
    doc = given.collected.document
    got = d.escapes([link for link in linked.links if link.basis == basis], landings=doc.landings, releases=doc.releases)
    return {
        "links": len(got.escapes),
        "releases": [{"tag": tag, "held": sum(1 for e in got.escapes if e.release == tag), "shipped": count} for tag, count in got.shipped],
    }


def test_c8_41_the_branch_is_what_the_test_says_it_is() -> None:
    # The fixture's own check, against the engine: the four families differ, and so does `code`.
    given = r.mixed_case()
    linked, overall, _ = r.engine(given, inferred=True)
    counts = {name: overall[(name, "all")].repaired_in_window for name in d.FAMILIES}
    assert counts == {name: M[name] for name in d.FAMILIES}
    assert len({counts[name] for name in ("labeled", "revert", "confirmed", "inferred")}) == 4
    assert overall[("labeled", "all")].matured == M["matured"] and overall[("labeled", "all")].landings == M["landings"]
    pairs = [(link.repairing, link.repaired) for link in linked.links]
    assert len(pairs) - len(set(pairs)) == 1, "one pair is linked on two bases"
    for basis in d.BASES:
        assert escapes_of(given, linked, basis)["links"] >= 1
    own = {M[name] for name in d.FAMILIES} | {M["landings"], M["matured"], M["near_misses"], 30, 0, 1, 2}
    assert ACROSS & own == set()


def test_c8_41_each_familys_key_holds_that_familys_counts_alone() -> None:
    given = r.mixed_case()
    doc = r.result(given, inferred=True)
    linked, overall, _ = r.engine(given, inferred=True)
    assert tuple(sorted(doc)) == r.RESULT_KEYS
    for name in ("labeled", "revert", "confirmed"):
        assert doc[name] == family(given, linked, overall, name)
    assert doc["labeled"]["repaired_in_window"] == M["labeled"]
    assert doc["revert"]["repaired_in_window"] == M["revert"]
    assert doc["confirmed"]["repaired_in_window"] == M["confirmed"]
    assert doc["labeled"]["unresolved"] == {"self": 0, "issue": 2, "not_merged": 0, "not_on_branch": 0, "later": 0, "unknown": 0, "other_repo": 1}
    assert (doc["labeled"]["repairing"], doc["labeled"]["issue_repairs"], doc["labeled"]["near_misses"]) == (2, 1, M["near_misses"])
    assert "issue_repairs" not in doc["revert"] and "near_misses" not in doc["revert"]
    assert "issue_repairs" not in doc["confirmed"] and "near_misses" not in doc["confirmed"]
    assert doc["inferred"]["low"] == r.rate(M["revert"], M["matured"])
    assert doc["inferred"]["high"] == r.rate(M["code"], M["matured"])
    assert doc["landings"] == {"all": M["landings"], "matured": M["matured"], "with_pr": M["with_pr"], "oldest": r.stamp(r.BASE)}


def test_c8_41_no_count_in_the_document_is_a_sum_across_families() -> None:
    doc = r.result(r.mixed_case(), inferred=True)
    # The counts of repairs written at the top of each family, and each family's escapes. (The
    # counts by class, by node and by period are each held to the engine's own in `test_c8_rates.py`.)
    whole: set[int] = set()
    for name in ("labeled", "revert", "confirmed"):
        whole |= {doc[name]["repairing"], doc[name]["repaired"], doc[name]["repaired_in_window"], doc[name]["rate"]["k"]}
    whole |= {doc["inferred"]["low"]["k"], doc["inferred"]["high"]["k"]}
    whole |= {int(n) for n in r.numbers(doc["escapes"])}
    assert whole & ACROSS == set()
    assert whole == {0, 1, 2, M["labeled"], M["revert"], M["confirmed"], M["inferred"], M["code"]}


def test_c8_41_escapes_are_each_familys_own() -> None:
    given = r.mixed_case()
    doc = r.result(given, inferred=True)
    linked, _, _ = r.engine(given, inferred=True)
    assert set(doc["escapes"]) == {"labeled", "revert", "confirmed", "inferred"}
    for basis in d.BASES:
        assert doc["escapes"][basis] == escapes_of(given, linked, basis)
    assert [doc["escapes"][basis]["links"] for basis in ("labeled", "revert", "confirmed", "inferred")] == [10, 3, 1, 5]
    together = d.escapes(linked.links, landings=given.collected.document.landings, releases=given.collected.document.releases)
    assert len(together.escapes) == 19
    assert 19 not in {n for n in r.numbers(doc["escapes"])}


def test_c8_41_the_report_keeps_the_four_in_separate_blocks() -> None:
    given = r.mixed_case()
    text = r.plain(given, inferred=True)
    found = r.blocks(text)
    matured = M["matured"]
    assert "Defect rate: " + r.rate_line(M["labeled"], matured) in found["Labeled repairs"]
    assert "Defect rate: " + r.rate_line(M["revert"], matured) in found["Reverts"]
    assert "Defect rate: " + r.rate_line(M["confirmed"], matured) in found["Confirmed links"]
    inferred = "\n".join(found["Inferred from code alone"])
    assert r.rate_line(M["revert"], matured) in inferred and r.rate_line(M["code"], matured) in inferred
    for heading, own in (("Labeled repairs", "labeled"), ("Reverts", "revert"), ("Confirmed links", "confirmed")):
        rates = [line for line in found[heading] if "% interval" in line]
        assert rates == ["Defect rate: " + r.rate_line(M[own], matured)]


def test_c8_41_no_number_in_the_report_is_a_sum_across_families() -> None:
    text = r.plain(r.mixed_case(), inferred=True)
    for heading, lines in r.blocks(text).items():
        if heading not in ("Labeled repairs", "Reverts", "Confirmed links", "Inferred from code alone", "Escapes"):
            continue
        # the fixed sentence under the inferred heading carries its own numbers, which are no count of this report
        seen = set(r.whole_numbers("\n".join(lines).replace(r.S[4], "")))
        assert seen & ACROSS == set(), heading


def test_c8_41_every_whole_number_in_a_familys_block_is_that_familys_own() -> None:
    given = r.mixed_case()
    doc = r.result(given, inferred=True)
    linked, _, _ = r.engine(given, inferred=True)
    found = r.blocks(r.plain(given, inferred=True))
    for heading, name in (("Labeled repairs", "labeled"), ("Reverts", "revert"), ("Confirmed links", "confirmed")):
        value = doc[name]
        links = sum(1 for link in linked.links if link.basis == name)
        lines = sum(1 for line in linked.unresolved if line.basis == name)
        own = {value["repairing"], value["repaired"], value["repaired_in_window"], links, lines, M["landings"], M["matured"], 30, 0}
        own |= set(value["unresolved"].values()) | {value.get("issue_repairs", 0), value.get("near_misses", 0)}
        seen = set(r.whole_numbers("\n".join(found[heading])))
        assert seen <= own, (heading, sorted(seen - own))
    first = set(r.whole_numbers("\n".join(found["Repairs report"])))
    assert first == {30, M["landings"], M["matured"], M["with_pr"]}, sorted(first)


def test_c8_41_the_escapes_block_has_a_line_per_family_and_no_total() -> None:
    given = r.mixed_case()
    lines = r.blocks(r.plain(given, inferred=True))["Escapes"]
    assert len(lines) == 4
    assert sorted(r.whole_numbers(line)[0] for line in lines) == [1, 3, 5, 10]
    for line in lines:
        assert "v1.0.0" in line and "v1.1.0" in line
        count = r.whole_numbers(line)[0]
        assert set(r.whole_numbers(line)) <= {count, 0}
    without = r.blocks(r.plain(given, inferred=False))["Escapes"]
    assert len(without) == 3
    assert sorted(r.whole_numbers(line)[0] for line in without) == [1, 3, 10]


def test_c8_41_the_pair_linked_on_two_bases_is_counted_in_each_and_added_to_neither() -> None:
    given = r.mixed_case()
    doc = r.result(given, inferred=True)
    both = [link for link in doc["new_links"] if (link["from"], link["to"]) == (r.ident(17), r.ident(0))]
    assert sorted(link["basis"] for link in both) == ["confirmed", "labeled"]
    assert doc["labeled"]["repaired"] == 10 and doc["confirmed"]["repaired"] == 1


# --- C8.42 ----------------------------------------------------------------------------------------------


def test_c8_42_with_inference_off_nothing_inferred_is_written() -> None:
    given = r.mixed_case()
    made = r.run(given, inferred=False)
    doc = r.document(made)
    assert doc["inferred"] == {"on": False}
    assert doc["escapes"]["inferred"] is None
    assert [link for link in doc["new_links"] if link["basis"] == "inferred"] == []
    assert [link for link in made.linked.links if link.basis == "inferred"] == []
    assert {link["basis"] for link in doc["new_links"]} == {"labeled", "revert", "confirmed"}
    text = r.rp().render(made)
    assert "Inferred from code alone" not in r.blocks(text)
    assert r.sentence(4) not in text and r.sentence(5) not in text


def test_c8_42_with_inference_on_the_range_runs_from_the_revert_rate_to_the_code_rate() -> None:
    given = r.mixed_case()
    doc = r.result(given, inferred=True)
    s = r.stats()
    n = M["matured"]
    assert tuple(sorted(doc["inferred"])) == ("high", "interval", "low", "on")
    assert doc["inferred"]["on"] is True
    assert doc["inferred"]["low"] == r.rate(M["revert"], n)
    assert doc["inferred"]["high"] == r.rate(M["code"], n)
    assert doc["inferred"]["interval"] == {
        "lo": s.wilson(M["revert"], n, level=s.WILSON_LEVEL).lo, "hi": s.wilson(M["code"], n, level=s.WILSON_LEVEL).hi, "level": s.WILSON_LEVEL,
    }
    # Neither end is the inferred family's own count, nor the labeled one.
    assert doc["inferred"]["high"]["k"] not in (M["inferred"], M["labeled"])
    assert doc["escapes"]["inferred"] is not None
    assert len([link for link in doc["new_links"] if link["basis"] == "inferred"]) == 5


def test_c8_42_the_blocks_heading_is_followed_by_s4_and_s5() -> None:
    text = r.plain(r.mixed_case(), inferred=True)
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    at = lines.index("Inferred from code alone")
    assert lines[at + 1:at + 3] == [r.sentence(4), r.sentence(5)]
    block = r.blocks(text)["Inferred from code alone"]
    n = M["matured"]
    assert len([line for line in block if r.rate_line(M["revert"], n) in line]) == 1
    assert len([line for line in block if r.rate_line(M["code"], n) in line]) == 1
    s = r.stats()
    low, high = s.wilson(M["revert"], n, level=s.WILSON_LEVEL).lo, s.wilson(M["code"], n, level=s.WILSON_LEVEL).hi
    assert any(r.share(low) in line and r.share(high) in line for line in block)


@pytest.mark.parametrize("window", [30, 45])
def test_c8_42_with_inference_on_and_no_matured_landing_the_range_is_null(window: int) -> None:
    built = [
        r.landing(0, r.BASE, pr=1),
        r.landing(1, r.BASE + r.DAY, pr=2, fix=True, rewrites=[(0, "product", 4)]),
        r.landing(2, r.BASE + 2 * r.DAY, pr=3, reverts=[0]),
    ]
    given = r.inputs(built, window=window)
    made = r.run(given, inferred=True)
    doc = r.document(made)
    assert doc["inferred"] == {"on": True, "low": None, "high": None, "interval": None}
    assert [link["basis"] for link in doc["new_links"]] == ["inferred", "revert"]
    text = r.rp().render(made)
    block = r.blocks(text)["Inferred from code alone"]
    assert block[:2] == [r.sentence(4), r.sentence(5)]
    assert "% interval" not in "\n".join(block)
    assert r.sentence(1, window) in "\n".join(block)


# --- C8.98 ----------------------------------------------------------------------------------------------


def shipped_case(*, releases: bool = True) -> Any:
    """`v0.1.0` holds T1 and T2 (numbers 0 and 1); `v0.1.1` holds a labeled repair of T1 and a
    revert of T2."""
    built = [
        r.landing(0, r.BASE, pr=1),
        r.landing(1, r.BASE + r.HOUR, pr=2),
        r.landing(2, r.BASE + r.DAY, pr=3, repairs=[1]),
        r.landing(3, r.BASE + r.DAY + r.HOUR, pr=4, reverts=[1]),
        r.landing(4, r.BASE + 40 * r.DAY, pr=5),
    ]
    tags = [r.release("v0.1.0", built, 1), r.release("v0.1.1", built, 3)] if releases else []
    return r.inputs(built, releases=tags)


def test_c8_98_each_family_has_its_own_escapes_and_no_value_is_two() -> None:
    given = shipped_case()
    doc = r.result(given)
    per_release = [{"tag": "v0.1.0", "held": 1, "shipped": 0}, {"tag": "v0.1.1", "held": 0, "shipped": 1}]
    assert doc["escapes"]["labeled"] == {"links": 1, "releases": per_release}
    assert doc["escapes"]["revert"] == {"links": 1, "releases": per_release}
    assert doc["escapes"]["confirmed"] == {"links": 0, "releases": [{"tag": "v0.1.0", "held": 0, "shipped": 0}, {"tag": "v0.1.1", "held": 0, "shipped": 0}]}
    assert doc["escapes"]["inferred"] is None
    assert 2 not in r.numbers(doc["escapes"])
    linked, _, _ = r.engine(given, inferred=False)
    for basis in ("labeled", "revert", "confirmed"):
        assert doc["escapes"][basis] == escapes_of(given, linked, basis)
    assert sorted((link["basis"], link["escape"]) for link in doc["new_links"]) == [("labeled", "v0.1.0"), ("revert", "v0.1.0")]


def test_c8_98_the_report_gives_each_family_its_line_and_never_one_count() -> None:
    lines = r.blocks(r.plain(shipped_case()))["Escapes"]
    assert len(lines) == 3
    assert 2 not in r.whole_numbers("\n".join(lines))
    named = [line for line in lines if "v0.1.0" in line and "v0.1.1" in line]
    assert len(named) == 2, "the labeled line and the revert line each name both releases"
    assert all(set(r.whole_numbers(line)) == {0, 1} for line in named)


def test_c8_98_every_release_is_listed_zero_counts_included() -> None:
    built = [r.landing(n, r.BASE + n * r.HOUR, pr=n + 1) for n in range(4)]
    built.append(r.landing(4, r.BASE + r.DAY, pr=5, repairs=[1]))
    built.append(r.landing(5, r.BASE + 40 * r.DAY, pr=6))
    tags = [r.release("v0.1.0", built, 1), r.release("v0.2.0", built, 2), r.release("v0.3.0", built, 3), r.release("v0.4.0", built, 4)]
    doc = r.result(r.inputs(built, releases=tags))
    assert doc["escapes"]["labeled"] == {"links": 1, "releases": [
        {"tag": "v0.1.0", "held": 1, "shipped": 0}, {"tag": "v0.2.0", "held": 0, "shipped": 0},
        {"tag": "v0.3.0", "held": 0, "shipped": 0}, {"tag": "v0.4.0", "held": 0, "shipped": 1},
    ]}
    assert [item["tag"] for item in doc["escapes"]["revert"]["releases"]] == ["v0.1.0", "v0.2.0", "v0.3.0", "v0.4.0"]


def test_c8_98_a_repair_in_the_same_release_is_no_escape() -> None:
    built = [r.landing(0, r.BASE, pr=1), r.landing(1, r.BASE + r.DAY, pr=2, repairs=[1]), r.landing(2, r.BASE + 40 * r.DAY, pr=3)]
    doc = r.result(r.inputs(built, releases=[r.release("v0.1.0", built, 1)]))
    assert doc["escapes"]["labeled"] == {"links": 0, "releases": [{"tag": "v0.1.0", "held": 0, "shipped": 0}]}
    assert [link["escape"] for link in doc["new_links"]] == [None]


def test_c8_98_a_repo_with_no_release_gives_empty_lists() -> None:
    doc = r.result(shipped_case(releases=False))
    for basis in ("labeled", "revert", "confirmed"):
        assert doc["escapes"][basis] == {"links": 0, "releases": []}
    assert doc["escapes"]["inferred"] is None
    assert r.result(shipped_case(releases=False), inferred=True)["escapes"]["inferred"] == {"links": 0, "releases": []}
