"""The plain report: its blocks, its numbers and its fixed sentences; and what a run that did
not read GitHub may say (C8.105, C8.46, C8.91)."""

from __future__ import annotations

import re
from typing import Any

import pytest

import repairs_report as r

M = r.MIXED


def headings(text: str) -> list[str]:
    return [line for line in text.split("\n") if line in r.HEADINGS]


def one_landing() -> Any:
    return r.inputs([r.landing(0, r.BASE, pr=1)])


def plain_branch() -> Any:
    """No process change, no node, no suggestion; matured landings of all three classes."""
    built = [r.landing(n, r.BASE + n * r.HOUR, pr=n + 1, paths=[(1, 0, 0), (0, 1, 0), (0, 0, 1)][n % 3]) for n in range(6)]
    built.append(r.landing(6, r.BASE + r.DAY, pr=7, repairs=[1]))
    built.append(r.landing(7, r.BASE + 40 * r.DAY, pr=8))
    return r.inputs(built)


def with_suggestions(given: Any, pairs: list[tuple[int, int]]) -> Any:
    return r.rp().Inputs(
        collected=given.collected, settings=given.settings, confirmed=given.confirmed,
        suggestions=tuple((r.ident(a), r.ident(b)) for a, b in pairs),
    )


# --- C8.105: blocks -------------------------------------------------------------------------------------


def test_c8_105_every_heading_is_on_a_line_of_its_own_in_the_tables_order() -> None:
    given = with_suggestions(r.mixed_case(), [(20, 3)])
    text = r.plain(given, inferred=True)
    assert headings(text) == list(r.HEADINGS)
    assert text.split("\n")[0] == "Repairs report"
    assert text.endswith("\n") and not text.endswith("\n\n")


def test_c8_105_a_block_marked_when_is_absent_otherwise() -> None:
    assert headings(r.plain(plain_branch())) == list(r.ALWAYS)
    assert headings(r.plain(one_landing())) == list(r.ALWAYS)


def test_c8_105_the_inferred_block_is_there_only_with_inference_on() -> None:
    given = plain_branch()
    assert "Inferred from code alone" not in headings(r.plain(given, inferred=False))
    on = headings(r.plain(given, inferred=True))
    assert on == [h for h in r.HEADINGS if h in r.ALWAYS or h == "Inferred from code alone"]


def test_c8_105_the_periods_block_is_there_only_with_a_declared_change() -> None:
    assert "Periods" not in headings(r.plain(plain_branch()))
    assert "Periods" in headings(r.plain(r.periods_case([(3, 40), (10, 40)])))


def test_c8_105_the_node_block_is_there_only_when_a_landing_has_a_node() -> None:
    assert "By part of the system" not in headings(r.plain(plain_branch()))
    assert "By part of the system" in headings(r.plain(r.mixed_case()))


def test_c8_105_the_suggested_block_is_there_only_with_a_pair_that_is_not_confirmed() -> None:
    given = r.mixed_case()
    assert "Suggested, not counted" not in headings(r.plain(given))
    # The one suggested pair is the confirmed one: nothing is left to list.
    assert "Suggested, not counted" not in headings(r.plain(with_suggestions(given, [(17, 0)])))
    text = r.plain(with_suggestions(given, [(17, 0), (20, 3)]))
    lines = r.blocks(text)["Suggested, not counted"]
    assert len(lines) == 1 and r.ident(20) in lines[0] and r.ident(3) in lines[0]
    assert lines[0].index(r.ident(20)) < lines[0].index(r.ident(3))
    assert f"{r.ident(20)} (#21)" in lines[0] and f"{r.ident(3)} (#4)" in lines[0]


def test_c8_105_suggested_pairs_are_listed_in_the_files_order_as_written() -> None:
    stranger = "9" * 40
    given = r.mixed_case()
    given = r.rp().Inputs(
        collected=given.collected, settings=given.settings, confirmed=given.confirmed,
        suggestions=((r.ident(21), r.ident(2)), (stranger, r.ident(1)), (r.ident(20), r.ident(3))),
    )
    made = r.run(given)
    assert made.suggested == ((r.ident(21), r.ident(2)), (stranger, r.ident(1)), (r.ident(20), r.ident(3)))
    lines = r.blocks(r.rp().render(made))["Suggested, not counted"]
    assert len(lines) == 3
    assert r.ident(21) in lines[0] and stranger in lines[1] and r.ident(1) in lines[1] and r.ident(20) in lines[2]


# --- C8.105: numbers ------------------------------------------------------------------------------------


def test_c8_105_the_rate_line_of_five_of_forty() -> None:
    text = r.plain(r.periods_case([(5, 40), (0, 0)]))
    assert r.rate_line(5, 40) == "12.5% (5 of 40), 95% interval 5.5% to 26.1%"
    assert "Defect rate: 12.5% (5 of 40), 95% interval 5.5% to 26.1%" in r.blocks(text)["Labeled repairs"]
    assert any(line.endswith("12.5% (5 of 40), 95% interval 5.5% to 26.1%") for line in r.blocks(text)["Periods"])


@pytest.mark.parametrize(("k", "n"), [(0, 20), (20, 20), (1, 3), (3, 40), (59, 60)])
def test_c8_105_a_rate_line_is_share_counts_level_and_interval(k: int, n: int) -> None:
    text = r.plain(r.periods_case([(k, n), (0, 0)]))
    assert "Defect rate: " + r.rate_line(k, n) in r.blocks(text)["Labeled repairs"]


def test_c8_105_the_first_block_holds_what_was_measured() -> None:
    given = r.mixed_case(window=45)
    doc = r.result(given)
    first = "\n".join(r.blocks(r.plain(given))["Repairs report"])
    assert "acme/shop" in first and "main" in first
    assert doc["head"] == r.ident(25) and doc["head"] in first
    assert doc["as_of"] == "2024-04-11T00:00:00Z" and doc["as_of"] in first
    # Under a window of 45 no landing of this branch has matured.
    assert doc["landings"]["matured"] == 0
    assert set(r.whole_numbers(first)) == {45, M["landings"], 0, M["with_pr"]}


def test_c8_105_a_difference_and_a_smallest_fall_are_in_points_and_p_in_three_figures() -> None:
    given = r.periods_case([(20, 60), (22, 60)])
    item = r.result(given)["comparisons"][0]
    assert item["word"] == "no significant change"
    periods = r.block(r.plain(given), "Periods")
    assert "no significant change" in periods
    assert r.points(item["difference"]["lo"]) in periods
    assert r.points(item["difference"]["hi"]) + " points" in periods
    assert r.points(item["smallest_fall"]) + " points" in periods
    assert format(item["p"], ".3g") in periods and format(item["p_holm"], ".3g") in periods
    assert re.fullmatch(r"-\d+\.\d", r.points(item["difference"]["lo"])) and re.fullmatch(r"\d+\.\d", r.points(item["difference"]["hi"]))


def test_c8_105_a_fall_is_printed_with_its_sign() -> None:
    given = r.periods_case([(10, 20), (2, 20)])
    item = r.result(given)["comparisons"][0]
    periods = r.block(r.plain(given), "Periods")
    assert (r.points(item["difference"]["lo"]), r.points(item["difference"]["hi"])) == ("-63.0", "-12.0")
    assert "-63.0" in periods and "-12.0 points" in periods
    assert "lower" in periods
    assert format(item["p"], ".3g") in periods


def test_c8_105_a_period_is_printed_with_its_name_bounds_and_rate() -> None:
    counts = [(3, 40), (10, 40), (0, 0)]
    given = r.periods_case(counts)
    lines = r.blocks(r.plain(given))["Periods"]
    names = r.period_names(3)
    for name, (k, n) in zip(names, counts):
        want = r.rate_line(k, n) if n else r.sentence(1)
        assert any(name in line and want in line for line in lines) or (any(name in line for line in lines) and want in "\n".join(lines))
    text = "\n".join(lines)
    assert r.stamp(r.BASE + r.DAY) in text and r.stamp(r.BASE + 2 * r.DAY) in text
    assert "baseline" in text and "review at merge" in text and "pairing" in text


def test_c8_105_a_link_is_two_landings_each_with_its_pull_request_and_the_days() -> None:
    found = r.blocks(r.plain(r.mixed_case()))
    labeled = found["Labeled repairs"]
    for target in range(10):
        rows = [line for line in labeled if r.ident(target) in line and r.ident(17) in line]
        assert len(rows) == 1, target
        assert f"{r.ident(17)} (#18)" in rows[0] and f"{r.ident(target)} (#{target + 1})" in rows[0]
        assert format((24 - target) / 24, ".1f") in rows[0]
    reverts = found["Reverts"]
    assert len([line for line in reverts if r.ident(18) in line]) == 3
    assert any(f"{r.ident(18)} (#19)" in line and f"{r.ident(12)} (#13)" in line for line in reverts)
    confirmed = found["Confirmed links"]
    assert len([line for line in confirmed if r.ident(17) in line and r.ident(0) in line]) == 1
    # A landing with no pull request is its id alone.
    inferred = r.blocks(r.plain(r.mixed_case(), inferred=True))
    assert r.ident(16) + " (#" not in "\n".join(sum(inferred.values(), []))


def test_c8_105_the_labeled_block_counts_links_unresolved_lines_and_near_misses() -> None:
    labeled = r.blocks(r.plain(r.mixed_case()))["Labeled repairs"]
    text = "\n".join(labeled)
    seen = r.whole_numbers(text)
    assert 10 in seen, "ten links"
    assert M["near_misses"] in seen
    assert "issue" in text and "other_repo" in text
    # One line per unresolved line: the landing, the target as the engine gives it, the reason.
    issue = [line for line in labeled if "#99" in line]
    assert len(issue) == 2 and any(r.ident(17) in line for line in issue) and any(r.ident(24) in line for line in issue)
    assert all("issue" in line for line in issue)
    other = [line for line in labeled if "another repo, #1" in line]
    assert len(other) == 1 and r.ident(17) in other[0] and "other_repo" in other[0]
    assert "alice" not in text and "secret-archive" not in text
    for heading in ("Reverts", "Confirmed links"):
        assert M["near_misses"] not in r.whole_numbers("\n".join(r.blocks(r.plain(r.mixed_case()))[heading]))


def test_c8_105_the_repair_share_is_over_all_landings() -> None:
    given = r.mixed_case()
    doc = r.result(given)
    found = r.blocks(r.plain(given))
    for heading, name in (("Labeled repairs", "labeled"), ("Reverts", "revert"), ("Confirmed links", "confirmed")):
        rows = [line for line in found[heading] if line.startswith("Repair share: ")]
        assert len(rows) == 1
        assert r.share(doc[name]["repairing"] / M["landings"]) in rows[0]
        assert {doc[name]["repairing"], M["landings"]} <= set(r.whole_numbers(rows[0]))
    labeled = [line for line in found["Labeled repairs"] if line.startswith("Repair share: ")][0]
    assert "7.7%" in labeled


def test_c8_105_by_class_gives_the_labeled_and_the_revert_rate_of_each_class() -> None:
    given = r.mixed_case()
    doc = r.result(given)
    lines = r.blocks(r.plain(given))["By class"]
    text = "\n".join(lines)
    for cls in ("product", "tests_ci", "docs"):
        assert cls in text
        for family in ("labeled", "revert", "confirmed"):
            rate = doc["by_class"][cls][family]
            assert r.rate_line(rate["k"], rate["n"]) in text
    assert len([line for line in lines if "% interval" in line]) == 9


def test_c8_105_by_node_gives_each_group_and_none_last() -> None:
    given = r.mixed_case()
    doc = r.result(given)
    lines = r.blocks(r.plain(given))["By part of the system"]
    text = "\n".join(lines)
    for group in ("agent", "pricing", "(none)"):
        for family in ("labeled", "revert", "confirmed"):
            rate = doc["by_node"][group][family]
            assert r.rate_line(rate["k"], rate["n"]) in text
    assert len([line for line in lines if "% interval" in line]) == 9
    assert max(text.index("agent"), text.index("pricing")) < text.index("(none)")


def test_c8_105_a_time_is_written_as_the_document_writes_it() -> None:
    given = r.periods_case([(3, 40), (10, 40)])
    doc = r.result(given)
    text = r.plain(given)
    stamps = re.findall(r"\d{4}-\d{2}-\d{2}T[0-9:.+-]*Z?", text)
    assert stamps != [] and all(re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", stamp) for stamp in stamps)
    assert doc["as_of"] in stamps and doc["comparisons"][0]["at"] in stamps


# --- C8.105: sentences ----------------------------------------------------------------------------------


def expected_sentences(doc: dict[str, Any], *, inferred: bool, changes: bool) -> set[int]:
    """Which of S1 to S13 the report of this document holds, by each sentence's own row."""
    read = doc["github"] == "read"
    rates: list[Any] = [doc["revert"]["rate"], doc["confirmed"]["rate"]]
    rates += [rates_["revert"] for rates_ in doc["by_class"].values()]
    rates += [rates_["revert"] for rates_ in (doc["by_node"] or {}).values()]
    if read:
        rates.append(doc["labeled"]["rate"])
        rates += [rates_["labeled"] for rates_ in doc["by_class"].values()]
        rates += [rates_["labeled"] for rates_ in (doc["by_node"] or {}).values()]
        if changes:
            rates += [period["rate"] for period in doc["periods"]]
    if inferred:
        rates += [doc["inferred"]["low"], doc["inferred"]["high"]]
    want = {11, 12, 13}
    if any(rate is None for rate in rates):
        want.add(1)
    if not read:
        want |= {2, 3}
    if inferred:
        want |= {4, 5}
    if read:
        if doc["curve"]["days"] != [0]:
            want.add(8)
        comparisons = doc["comparisons"]
        if any(item["p"] is None for item in comparisons):
            want.add(6)
        if any(item["p"] is not None and item["word"] == "too small to tell" for item in comparisons):
            want.add(7)
        if any(item["hindsight"] is None for item in comparisons):
            want.add(9)
        if any(item["hindsight"] is True for item in comparisons):
            want.add(10)
    return want


CASES: dict[str, tuple[Any, dict[str, Any]]] = {
    "mixed, inference on, no results file": (lambda: r.mixed_case(), {"inferred": True}),
    "mixed, inference off, a first line": (lambda: r.mixed_case(), {"earlier": ""}),
    "mixed, a window of 45": (lambda: r.mixed_case(window=45), {"inferred": True, "earlier": ""}),
    "mixed, offline": (lambda: r.offline(r.mixed_case()), {"inferred": True}),
    "mixed, offline, inference off": (lambda: r.offline(r.mixed_case()), {"earlier": ""}),
    "no change declared": (plain_branch, {}),
    "no matured landing": (lambda: r.young_case(), {"inferred": True}),
    "no matured landing, a change declared": (lambda: r.young_case(changes=[r.change("review at merge", r.BASE + r.DAY)]), {}),
    "no matured landing, offline": (lambda: r.offline(r.young_case(window=45)), {}),
    "one landing": (one_landing, {}),
    "one landing, offline": (lambda: r.offline(one_landing()), {"inferred": True}),
    "a side with no matured landing": (lambda: r.periods_case([(4, 30), (0, 0)]), {"earlier": ""}),
    "a fall that cannot be caught": (lambda: r.periods_case([(4, 40), (4, 40)]), {"earlier": ""}),
    "no repair before": (lambda: r.periods_case([(0, 40), (0, 40)]), {"earlier": ""}),
    "a rise": (lambda: r.periods_case([(1, 50), (45, 50)]), {"earlier": ""}),
    "no significant change, no results file": (lambda: r.periods_case([(20, 60), (22, 60)]), {}),
    "three comparisons of three kinds": (lambda: r.periods_case([(20, 60), (22, 60), (0, 0), (4, 40)]), {"earlier": ""}),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_c8_105_each_sentence_appears_in_its_case_and_in_no_other(case: str) -> None:
    build, more = CASES[case]
    given = build()
    made = r.run(given, inferred=more.get("inferred", False), earlier=more.get("earlier"))
    doc = r.document(made)
    text = r.rp().render(made)
    window = doc["window_days"]
    want = expected_sentences(doc, inferred=more.get("inferred", False), changes=bool(given.settings.process_changes))
    got = {number for number in r.S if r.sentence(number, window) in text}
    assert got == want, case
    lines = [line.strip() for line in text.split("\n")]
    for number in got:
        assert any(line.endswith(r.sentence(number, window)) for line in lines), f"S{number} is cut or joined to other text"


def test_c8_105_the_cases_between_them_print_every_sentence() -> None:
    seen: set[int] = set()
    for build, more in CASES.values():
        given = build()
        doc = r.result(given, inferred=more.get("inferred", False), earlier=more.get("earlier"))
        seen |= expected_sentences(doc, inferred=more.get("inferred", False), changes=bool(given.settings.process_changes))
    hindsight = r.inputs([r.landing(n, r.BASE + n * r.DAY, pr=n + 1) for n in range(3)], changes=[r.change("review at merge", r.BASE - r.DAY)])
    text = r.plain(hindsight, earlier="")
    assert r.sentence(10) in r.block(text, "Periods")
    assert seen | {10} == set(r.S)


def test_c8_105_the_window_in_a_sentence_is_the_runs_own() -> None:
    text = r.plain(r.periods_case([(0, 0), (4, 30)], window=45))
    assert "No change is 45 days old yet, so there is no rate." in text
    assert "Too small to tell: one of the two periods has no change 45 days old yet." in text
    assert "A change younger than 45 days is not in any rate." in text
    assert "30 days" not in text


def test_c8_105_where_each_sentence_stands() -> None:
    given = r.periods_case([(4, 30), (0, 0), (4, 40), (4, 40)])
    found = r.blocks(r.plain(given, inferred=True))
    assert r.sentence(4) in found["Inferred from code alone"] and r.sentence(5) in found["Inferred from code alone"]
    assert r.sentence(8) in found["Share repaired by day"]
    periods = "\n".join(found["Periods"])
    assert r.sentence(6) in periods and r.sentence(7) in periods and r.sentence(9) in periods
    assert r.sentence(1) in periods
    for number in (11, 12, 13):
        assert r.sentence(number) in found["Limits"]


# --- C8.46 ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("case", ["mixed, inference on, no results file", "mixed, offline", "no matured landing", "one landing", "one landing, offline", "mixed, a window of 45", "no matured landing, offline"])
def test_c8_46_the_limits_are_printed_every_time(case: str) -> None:
    build, more = CASES[case]
    given = build()
    text = r.plain(given, inferred=more.get("inferred", False), earlier=more.get("earlier"))
    window = given.settings.window_days
    limits = r.blocks(text)["Limits"]
    assert sorted(limits) == sorted([r.sentence(11), r.sentence(12, window), r.sentence(13)])
    assert headings(text)[-1] == "Limits"
    assert text.count(r.sentence(11)) == 1 and text.count(r.sentence(12, window)) == 1 and text.count(r.sentence(13)) == 1


# --- C8.91 ----------------------------------------------------------------------------------------------


def test_c8_91_offline_the_document_holds_no_labeled_number() -> None:
    read = r.mixed_case()
    given = r.offline(read)
    assert given.settings.process_changes != () and given.collected.github == "not_read"
    for inferred in (False, True):
        doc = r.result(given, inferred=inferred)
        on = r.result(read, inferred=inferred)
        assert tuple(sorted(doc)) == r.RESULT_KEYS
        assert doc["github"] == "not_read" and on["github"] == "read"
        assert doc["labeled"] is None
        assert doc["landings"] == {"all": M["landings"], "matured": M["matured"], "with_pr": None, "oldest": r.stamp(r.BASE)}
        assert doc["escapes"]["labeled"] is None
        assert doc["curve"] is None and doc["periods"] is None and doc["comparisons"] is None
        assert set(doc["by_class"]) == {"product", "tests_ci", "docs"} and set(doc["by_node"]) == {"agent", "pricing", "(none)"}
        for rates in [*doc["by_class"].values(), *doc["by_node"].values()]:
            assert set(rates) == {"labeled", "revert", "confirmed"} and rates["labeled"] is None and rates["revert"] is not None and rates["confirmed"] is not None
        # Reverts and confirmed links are whole, and equal to the same branch read with GitHub.
        assert doc["revert"] == on["revert"] and doc["revert"]["rate"] == r.rate(M["revert"], M["matured"])
        assert doc["confirmed"] == on["confirmed"] and doc["confirmed"]["rate"] == r.rate(M["confirmed"], M["matured"])
        assert doc["escapes"]["revert"] == on["escapes"]["revert"] and doc["escapes"]["revert"]["links"] == 3
        assert doc["escapes"]["confirmed"] == on["escapes"]["confirmed"] and doc["escapes"]["confirmed"]["links"] == 1
        for group in doc["by_class"]:
            assert doc["by_class"][group]["revert"] == on["by_class"][group]["revert"]
        for group in doc["by_node"]:
            assert doc["by_node"][group]["revert"] == on["by_node"][group]["revert"]
        assert [link for link in doc["new_links"] if link["basis"] == "labeled"] == []
        assert (doc["as_of"], doc["head"], doc["window_days"]) == (on["as_of"], on["head"], on["window_days"])


def test_c8_91_offline_no_labeled_zero_is_written_anywhere() -> None:
    doc = r.result(r.offline(r.mixed_case()), inferred=True)

    def labeled_values(value: Any) -> list[Any]:
        if isinstance(value, dict):
            return [v for k, v in value.items() if k == "labeled"] + [x for v in value.values() for x in labeled_values(v)]
        if isinstance(value, list):
            return [x for v in value for x in labeled_values(v)]
        return []

    found = labeled_values(doc)
    assert len(found) == 1 + 1 + 3 + 3
    assert all(value is None for value in found)


def test_c8_91_offline_the_report_follows_the_rule_in_every_block() -> None:
    read = r.mixed_case()
    given = r.offline(read)
    doc = r.result(given, inferred=True)
    text = r.plain(given, inferred=True)
    found = r.blocks(text)
    online = r.blocks(r.plain(read, inferred=True))
    assert list(found) == [h for h in r.HEADINGS if h != "Suggested, not counted"]
    # Block 2 holds S2 and S3 and nothing else.
    assert found["Labeled repairs"] == [r.sentence(2), r.sentence(3)]
    # Block 1 gives no count of pull requests.
    assert set(r.whole_numbers("\n".join(found["Repairs report"]))) == {30, M["landings"], M["matured"]}
    assert set(r.whole_numbers("\n".join(online["Repairs report"]))) == {30, M["landings"], M["matured"], M["with_pr"]}
    # Block 6 has no labeled line.
    assert len(found["Escapes"]) == 3 and len(online["Escapes"]) == 4
    assert sorted(r.whole_numbers(line)[0] for line in found["Escapes"]) == sorted([3, 1, doc["escapes"]["inferred"]["links"]])
    # Blocks 7 and 8 hold S2 and nothing else.
    assert found["Share repaired by day"] == [r.sentence(2)]
    assert found["Periods"] == [r.sentence(2)]
    # Blocks 9 and 10 give the revert and the confirmed rate, and no labeled one.
    for heading, key in (("By class", "by_class"), ("By part of the system", "by_node")):
        rates = [line for line in found[heading] if "% interval" in line]
        assert len(rates) == 6
        for group, both in doc[key].items():
            assert any(r.rate_line(both["revert"]["k"], both["revert"]["n"]) in line for line in rates), group
            assert any(r.rate_line(both["confirmed"]["k"], both["confirmed"]["n"]) in line for line in rates), group
        assert len([line for line in online[heading] if "% interval" in line]) == 9
    # No labeled number anywhere: not the near misses, not the ten links, not the curve's sentence.
    assert r.sentence(8) not in text
    assert "another repo" not in text and "#99" not in text
    assert M["near_misses"] not in r.whole_numbers(text)
    assert r.rate_line(M["labeled"], M["matured"]) not in text
    for word in ("too small to tell", "no significant change", "lower", "higher"):
        assert word not in text.lower().replace(r.sentence(2).lower(), "")
    # Reverts and confirmed links are complete: what the same branch prints with GitHub read,
    # but for the pull request numbers, which were not read.
    strip = lambda lines: [re.sub(r" \(#\d+\)", "", line) for line in lines]  # noqa: E731
    assert found["Reverts"] == strip(online["Reverts"])
    assert found["Confirmed links"] == strip(online["Confirmed links"])
    assert "(#" not in text
    assert sorted(found["Limits"]) == sorted([r.sentence(11), r.sentence(12), r.sentence(13)])


def test_c8_91_offline_with_no_change_declared_there_is_no_periods_block() -> None:
    given = r.offline(plain_branch())
    found = r.blocks(r.plain(given))
    assert "Periods" not in found
    assert found["Labeled repairs"] == [r.sentence(2), r.sentence(3)]
    assert found["Share repaired by day"] == [r.sentence(2)]
    doc = r.result(given)
    assert doc["periods"] is None and doc["comparisons"] is None and doc["by_node"] is None


def test_c8_91_offline_with_no_matured_landing() -> None:
    given = r.offline(r.young_case(changes=[r.change("review at merge", r.BASE + r.DAY)]))
    doc = r.result(given)
    assert doc["labeled"] is None and doc["revert"]["rate"] is None and doc["revert"]["repaired"] == 1
    found = r.blocks(r.plain(given))
    assert found["Labeled repairs"] == [r.sentence(2), r.sentence(3)]
    assert found["Periods"] == [r.sentence(2)]
    assert r.sentence(1) in "\n".join(found["Reverts"])


def test_c8_91_when_github_was_read_the_near_miss_count_is_the_collectors() -> None:
    for count in (0, 21, 1234):
        given = r.mixed_case()
        collected = type(given.collected)(document=given.collected.document, github="read", near_misses=count, tags_skipped=0)
        given = r.rp().Inputs(collected=collected, settings=given.settings, confirmed=given.confirmed, suggestions=())
        made = r.run(given)
        assert r.document(made)["labeled"]["near_misses"] == count
        labeled = "\n".join(r.blocks(r.rp().render(made))["Labeled repairs"])
        assert count in r.whole_numbers(labeled)
