"""What a run takes from the earlier lines of a results file: when a change was first declared,
and which links are new (C8.45, C8.106)."""

from __future__ import annotations

import json
from typing import Any

import pytest

import repairs_report as r

YEAR = 365 * r.DAY


def branch(count: int, *, changes: list[Any], repo: str = "acme/shop", name: str = "main") -> Any:
    """The first `count` landings of one history: a landing a day, pull requests #1 on. Number
    2 repairs #1, number 5 reverts number 3 and has no pull request, number 8 repairs #1 again
    and #7, and (9, 4) is a confirmed pair."""
    extra: dict[int, dict[str, Any]] = {2: {"repairs": [1]}, 5: {"reverts": [3], "pr": None}, 8: {"repairs": [1, 7]}}
    built = [r.landing(n, r.BASE + n * r.DAY, **{"pr": n + 1, **extra.get(n, {})}) for n in range(count)]
    confirmed = [(9, 4)] if count > 9 else []
    releases = [r.release("v0.1.0", built, 1)] if count > 1 else []
    return r.inputs(built, changes=changes, confirmed=confirmed, releases=releases, repo=repo, branch=name)


def file_of(*lines: str) -> str:
    return "".join(line + "\n" for line in lines)


def only(doc: dict[str, Any]) -> dict[str, Any]:
    assert len(doc["comparisons"]) == 1
    return doc["comparisons"][0]


def ahead() -> Any:
    return r.change("review at merge", r.BASE + 10 * r.DAY)


# --- C8.45 ----------------------------------------------------------------------------------------------


def test_c8_45_with_no_results_file_read_both_are_null_and_the_report_says_so() -> None:
    for changes in ([ahead()], [r.change("review at merge", r.BASE - YEAR)]):
        made = r.run(branch(6, changes=changes), earlier=None)
        item = only(r.document(made))
        assert (item["first_seen"], item["hindsight"]) == (None, None)
        text = r.rp().render(made)
        assert r.sentence(9) in r.block(text, "Periods")
        assert r.sentence(10) not in text


@pytest.mark.parametrize("empty", ["", b""])
def test_c8_45_with_a_file_that_has_no_line_for_the_change_first_seen_is_this_runs_as_of(empty: Any) -> None:
    made = r.run(branch(6, changes=[ahead()]), earlier=empty)
    doc = r.document(made)
    item = only(doc)
    assert doc["as_of"] == r.stamp(r.BASE + 5 * r.DAY)
    assert item["first_seen"] == doc["as_of"]
    # The change's `at` is after `as_of`: it was declared ahead of time.
    assert item["hindsight"] is False
    text = r.rp().render(made)
    assert r.sentence(9) not in text and r.sentence(10) not in text


def test_c8_45_a_change_dated_a_year_back_on_a_first_line_is_hindsight() -> None:
    made = r.run(branch(6, changes=[r.change("review at merge", r.BASE - YEAR)]), earlier="")
    doc = r.document(made)
    item = only(doc)
    assert item["at"] == r.stamp(r.BASE - YEAR)
    assert item["first_seen"] == doc["as_of"] and item["hindsight"] is True
    text = r.rp().render(made)
    assert r.sentence(10) in r.block(text, "Periods")
    assert r.sentence(9) not in text


def test_c8_45_first_seen_is_the_as_of_of_the_first_earlier_line_with_the_same_after_and_at() -> None:
    first = r.run(branch(4, changes=[ahead()]), earlier="").line
    second = r.run(branch(7, changes=[ahead()]), earlier=file_of(first)).line
    assert only(json.loads(second))["first_seen"] == r.stamp(r.BASE + 3 * r.DAY)
    # By the third run the change has taken effect; it was declared on the first line, before it did.
    made = r.run(branch(13, changes=[ahead()]), earlier=file_of(first, second))
    doc = r.document(made)
    item = only(doc)
    assert doc["as_of"] == r.stamp(r.BASE + 12 * r.DAY)
    assert item["first_seen"] == r.stamp(r.BASE + 3 * r.DAY)
    assert item["hindsight"] is False
    assert r.sentence(10) not in r.rp().render(made)
    # The same file as bytes.
    assert r.run(branch(13, changes=[ahead()]), earlier=file_of(first, second).encode("ascii")).line == made.line


def test_c8_45_a_line_with_the_same_name_and_another_at_does_not_count() -> None:
    first = r.run(branch(4, changes=[ahead()]), earlier="").line
    second = r.run(branch(7, changes=[ahead()]), earlier=file_of(first)).line
    moved = r.change("review at merge", r.BASE + 11 * r.DAY)
    made = r.run(branch(13, changes=[moved]), earlier=file_of(first, second))
    doc = r.document(made)
    item = only(doc)
    assert item["first_seen"] == doc["as_of"] == r.stamp(r.BASE + 12 * r.DAY)
    assert item["hindsight"] is True
    assert r.sentence(10) in r.rp().render(made)


def test_c8_45_a_line_with_the_same_at_and_another_name_does_not_count() -> None:
    first = r.run(branch(4, changes=[ahead()]), earlier="").line
    renamed = r.change("pairing", ahead().at)
    item = only(r.result(branch(13, changes=[renamed]), earlier=file_of(first)))
    assert item["first_seen"] == r.stamp(r.BASE + 12 * r.DAY) and item["hindsight"] is True


def test_c8_45_each_change_is_matched_on_its_own() -> None:
    late = r.change("pairing", r.BASE + 11 * r.DAY)
    first = r.run(branch(4, changes=[ahead()]), earlier="").line
    doc = r.result(branch(13, changes=[ahead(), late]), earlier=file_of(first))
    one, two = doc["comparisons"]
    assert (one["first_seen"], one["hindsight"]) == (r.stamp(r.BASE + 3 * r.DAY), False)
    assert (two["first_seen"], two["hindsight"]) == (r.stamp(r.BASE + 12 * r.DAY), True)


def test_c8_45_first_seen_equal_to_at_is_not_hindsight() -> None:
    # The change takes effect at the very time of the head landing of the run that first sees it.
    exact = r.change("review at merge", r.BASE + 5 * r.DAY)
    item = only(r.result(branch(6, changes=[exact]), earlier=""))
    assert item["first_seen"] == item["at"] == r.stamp(r.BASE + 5 * r.DAY)
    assert item["hindsight"] is False
    late = only(r.result(branch(7, changes=[exact]), earlier=""))
    assert late["hindsight"] is True


def test_c8_45_a_line_of_another_repo_or_branch_does_not_say_when_a_change_was_seen() -> None:
    elsewhere = r.run(branch(4, changes=[ahead()], repo="acme/other"), earlier="").line
    side = r.run(branch(4, changes=[ahead()], name="release"), earlier="").line
    item = only(r.result(branch(13, changes=[ahead()]), earlier=file_of(elsewhere, side)))
    assert item["first_seen"] == r.stamp(r.BASE + 12 * r.DAY) and item["hindsight"] is True


def test_c8_45_a_line_written_offline_holds_no_comparison_and_is_read() -> None:
    offline = r.run(r.offline(branch(4, changes=[ahead()])), earlier="").line
    assert json.loads(offline)["comparisons"] is None
    item = only(r.result(branch(13, changes=[ahead()]), earlier=file_of(offline)))
    assert item["first_seen"] == r.stamp(r.BASE + 12 * r.DAY)


# --- C8.106 ---------------------------------------------------------------------------------------------


def as_written(made: Any) -> list[tuple[str, str, str]]:
    return [(link.repairing, link.repaired, link.basis) for link in made.linked.links]


def test_c8_106_with_no_results_file_every_link_is_listed_in_the_engines_order() -> None:
    for earlier in (None, ""):
        made = r.run(r.mixed_case(), inferred=True, earlier=earlier)
        doc = r.document(made)
        assert [(link["from"], link["to"], link["basis"]) for link in doc["new_links"]] == as_written(made)
        assert len(doc["new_links"]) == 19
        by_id = {one.id: one for one in made.inputs.collected.document.landings}
        for link, engine in zip(doc["new_links"], made.linked.links):
            assert tuple(sorted(link)) == r.LINK_KEYS
            assert (link["class"], link["days"]) == (engine.cls, engine.days)
            assert (link["from_pr"], link["to_pr"]) == (by_id[engine.repairing].pr, by_id[engine.repaired].pr)
            assert link["escape"] == "v1.0.0"
            assert type(link["days"]) is float
        assert {link["class"] for link in doc["new_links"]} == {"product"}


def test_c8_106_escape_is_a_tag_or_null_and_a_pull_request_a_number_or_null() -> None:
    doc = r.result(branch(13, changes=[]))
    links = {(link["from"], link["to"], link["basis"]): link for link in doc["new_links"]}
    assert list(links) == [
        (r.ident(2), r.ident(0), "labeled"), (r.ident(5), r.ident(3), "revert"), (r.ident(8), r.ident(0), "labeled"),
        (r.ident(8), r.ident(6), "labeled"), (r.ident(9), r.ident(4), "confirmed"),
    ]
    # `v0.1.0` holds numbers 0 and 1: the two repairs of number 0 are escapes, the others are not.
    assert [link["escape"] for link in links.values()] == ["v0.1.0", None, "v0.1.0", None, None]
    assert [(link["from_pr"], link["to_pr"]) for link in links.values()] == [(3, 1), (None, 4), (9, 1), (9, 7), (10, 5)]
    for link in links.values():
        assert link["escape"] is None or type(link["escape"]) is str
        assert type(link["escape"]) is not bool
        assert all(link[key] is None or type(link[key]) is int for key in ("from_pr", "to_pr"))
        assert link["days"] == (int(link["from"][:8], 16) - int(link["to"][:8], 16)) * 1.0


def test_c8_106_a_link_listed_on_an_earlier_line_is_left_out() -> None:
    first = r.run(branch(4, changes=[]), earlier="")
    assert [(link["from"], link["basis"]) for link in r.document(first)["new_links"]] == [(r.ident(2), "labeled")]
    second = r.run(branch(7, changes=[]), earlier=file_of(first.line))
    assert [(link["from"], link["basis"]) for link in r.document(second)["new_links"]] == [(r.ident(5), "revert")]
    third = r.run(branch(13, changes=[]), earlier=file_of(first.line, second.line))
    assert [(link["from"], link["to"], link["basis"]) for link in r.document(third)["new_links"]] == [
        (r.ident(8), r.ident(0), "labeled"), (r.ident(8), r.ident(6), "labeled"), (r.ident(9), r.ident(4), "confirmed"),
    ]
    # Nothing else of the line moves: the counts are of every link, new or not.
    whole = r.result(branch(13, changes=[]))
    again = r.document(third)
    assert {key: value for key, value in again.items() if key != "new_links"} == {key: value for key, value in whole.items() if key != "new_links"}
    assert len(third.linked.links) == 5


def test_c8_106_the_same_pair_on_another_basis_is_kept() -> None:
    # Number 2 repairs #1 by its Repairs line. Later the same pair is also confirmed.
    built = [r.landing(n, r.BASE + n * r.DAY, pr=n + 1, **({"repairs": [1]} if n == 2 else {})) for n in range(5)]
    first = r.run(r.inputs(built[:4]), earlier="")
    assert [(link["from"], link["to"], link["basis"]) for link in r.document(first)["new_links"]] == [(r.ident(2), r.ident(0), "labeled")]
    second = r.result(r.inputs(built, confirmed=[(2, 0)]), earlier=file_of(first.line))
    assert [(link["from"], link["to"], link["basis"]) for link in second["new_links"]] == [(r.ident(2), r.ident(0), "confirmed")]


def test_c8_106_a_line_for_another_repo_or_branch_is_passed_over() -> None:
    elsewhere = r.run(branch(13, changes=[], repo="acme/other"), earlier="").line
    side = r.run(branch(13, changes=[], name="release"), earlier="").line
    assert len(json.loads(elsewhere)["new_links"]) == 5
    doc = r.result(branch(13, changes=[]), earlier=file_of(elsewhere, side))
    assert len(doc["new_links"]) == 5
    assert doc == r.result(branch(13, changes=[]), earlier="")


def test_c8_106_the_repos_slug_is_compared_without_case() -> None:
    first = r.run(branch(7, changes=[], repo="Acme/Shop"), earlier="").line
    doc = r.result(branch(13, changes=[]), earlier=file_of(first))
    assert [(link["from"], link["basis"]) for link in doc["new_links"]] == [(r.ident(8), "labeled"), (r.ident(8), "labeled"), (r.ident(9), "confirmed")]
    other_case = r.run(branch(7, changes=[], name="Main"), earlier="").line
    assert len(r.result(branch(13, changes=[]), earlier=file_of(other_case))["new_links"]) == 5


def test_c8_106_a_file_that_already_holds_this_heads_line_gives_that_line_again() -> None:
    first = r.run(branch(4, changes=[ahead()]), earlier="").line
    second = r.run(branch(7, changes=[ahead()]), earlier=file_of(first)).line
    third = r.run(branch(13, changes=[ahead()]), earlier=file_of(first, second)).line
    assert json.loads(third)["new_links"] != [] and third != r.run(branch(13, changes=[ahead()]), earlier="").line
    assert r.run(branch(13, changes=[ahead()]), earlier=file_of(first, second, third)).line == third
    assert r.run(branch(7, changes=[ahead()]), earlier=file_of(first, second, third)).line == second
    assert r.run(branch(4, changes=[ahead()]), earlier=file_of(first, second, third)).line == first
    # A line for another repo in between changes nothing.
    elsewhere = r.run(branch(13, changes=[ahead()], repo="acme/other"), earlier="").line
    assert r.run(branch(13, changes=[ahead()]), earlier=file_of(first, elsewhere, second, third)).line == third


def test_c8_106_a_key_a_reader_does_not_know_is_passed_over() -> None:
    first = json.loads(r.run(branch(7, changes=[ahead()]), earlier="").line)
    first["added_later"] = {"anything": [1, 2, 3]}
    first["new_links"][0]["added_later"] = True
    line = json.dumps(first, sort_keys=True)
    doc = r.result(branch(13, changes=[ahead()]), earlier=file_of(line))
    assert len(doc["new_links"]) == 3
    assert only(doc)["first_seen"] == r.stamp(r.BASE + 6 * r.DAY)


# --- a results file that cannot be read ------------------------------------------------------------------


def reason(earlier: Any) -> str:
    rp = r.rp()
    with pytest.raises(rp.ReportError) as caught:
        r.run(branch(13, changes=[ahead()]), earlier=earlier)
    assert caught.value.reason in rp.REPORT_REASONS
    assert "\n" not in str(caught.value) and str(caught.value).strip() != ""
    return caught.value.reason


def test_c8_106_a_results_file_that_breaks_the_rule_is_refused() -> None:
    good = r.run(branch(7, changes=[ahead()]), earlier="").line
    value = json.loads(good)

    def without(key: str) -> str:
        return json.dumps({k: v for k, v in value.items() if k != key}, sort_keys=True)

    def with_(key: str, new: Any) -> str:
        return json.dumps({**value, key: new}, sort_keys=True)

    assert reason(good) == "results", "the file does not end in a newline"
    assert reason(file_of(good) + good) == "results"
    assert reason(file_of(good, "not json")) == "results"
    assert reason(file_of(good, "")) == "results", "an empty line is not a result"
    assert reason(file_of("[]")) == "results"
    assert reason(file_of('"poisson-repairs.result/1"')) == "results"
    assert reason(file_of(with_("schema", "poisson-repairs.collect/1"))) == "results"
    assert reason(file_of(with_("schema", "poisson-repairs.result/0"))) == "results"
    for key in ("schema", "repo", "branch", "head", "as_of", "new_links", "comparisons"):
        assert reason(file_of(without(key))) == "results", key
    assert reason(file_of(with_("repo", 7))) == "results"
    assert reason(file_of(with_("branch", None))) == "results"
    assert reason(file_of(with_("head", None))) == "results"
    assert reason(file_of(with_("as_of", 1_700_000_000))) == "results"
    assert reason(file_of(with_("new_links", {}))) == "results"
    assert reason(file_of(with_("comparisons", "none"))) == "results"


@pytest.mark.parametrize("number", [2, 3, 10, 123])
def test_c8_106_a_line_of_a_later_schema_is_refused_as_newer(number: int) -> None:
    good = r.run(branch(7, changes=[ahead()]), earlier="").line
    newer = json.dumps({**json.loads(good), "schema": f"poisson-repairs.result/{number}"}, sort_keys=True)
    assert reason(file_of(newer)) == "newer_results"
    assert reason(file_of(good, newer)) == "newer_results"
    assert reason(file_of(newer, good)) == "newer_results"
    # Even a line for another repo: the file is one this build cannot read.
    other = json.dumps({**json.loads(good), "schema": f"poisson-repairs.result/{number}", "repo": "acme/other"}, sort_keys=True)
    assert reason(file_of(good, other)) == "newer_results"
