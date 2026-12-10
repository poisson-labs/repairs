"""The two private sections: the rate by model and the cost per shipped release, and a private
document that is not this series' (C8.138)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import repairs_dashboard as db

FIRST = "Observational. Sessions were not assigned to models at random, so a difference between models may come from the work each was given."
SECOND = (
    "Where no session record names the build session, the one session whose log links the pull request is taken as its author; "
    "a session that only looked at it would be counted the same way."
)
D4 = "Under a subscription this is what the tokens would have cost at list prices, not what was paid."
ROWS_HEAD = ["Task type", "Model", "Changes", "Matured", "Repaired within the window", "Rate", "Build session named by a record", "Taken from a log alone"]
PAIRS_HEAD = ["Task type", "Model a", "Model b", "Word", "p", "p after Holm", "Difference, b minus a", "Smallest difference it could catch"]
COST_HEAD = ["Release", "Cost", "Sessions", "From a cost record", "From the price table", "Partly priced", "Unpriced", "Also had a change in another release"]


def test_c8_138_the_fixed_sentences_are_the_ones_the_by_model_command_prints() -> None:
    assert (db.FIRST, db.SECOND, db.D[4]) == (FIRST, SECOND, D4)


def model_page(document: dict[str, Any]) -> db.Page:
    return db.page([db.rich(0), db.rich(1)], by_model=document)


def test_c8_138_rate_by_model_is_whole() -> None:
    rows = [
        db.row("build", db.OPUS, 4, 30, landings=41, by_record=28, by_log=0),
        db.row("build", db.SONNET, 9, 28, landings=33, by_record=20, by_log=0),
        db.row("fix", db.HAIKU, 0, 0, landings=3, by_record=3, by_log=0),
    ]
    document = db.by_model(
        head=db.ident(41), as_of="2026-10-30T08:00:00Z", window_days=21, rows=rows,
        unattributed={"landings": 17, "matured": 12, "repaired_in_window": 2, "reasons": {"no_session": 3, "no_model": 0, "several_sessions": 5}},
        comparisons=[db.pair("build", db.OPUS, db.SONNET, word="higher", p=0.03125, p_holm=0.0625, lo=0.0123, hi=0.25, smallest=0.0751)],
    )
    page = model_page(document)
    section = page.section("by-model")
    assert section.tags() == ["h2", "p", "p", "table", "p", "ul", "table"]
    assert page.paragraphs("by-model") == [
        FIRST,
        f"Computed for shop, main, head {db.ident(41)}, as of 2026-10-30T08:00:00Z, window 21 days.",
        "Unattributed: 17 changes, 12 matured, 2 repaired within the window.",
    ]
    table, pairs = page.tables("by-model")
    assert table.head == ROWS_HEAD
    assert table.rows == [
        ["build", db.OPUS, "41", "30", "4", db.rate_line(rows[0]["rate"]), "28", "0"],
        ["build", db.SONNET, "33", "28", "9", db.rate_line(rows[1]["rate"]), "20", "0"],
        ["fix", db.HAIKU, "3", "0", "0", "no matured landing", "3", "0"],
    ]
    items = section.one("ul").kids
    assert [(item.tag, item.text) for item in items] == [("li", "no_session: 3"), ("li", "several_sessions: 5")]
    for item in items:
        assert item.tags() == ["code"] and item.kids[0].text in ("no_session", "several_sessions")
    assert "<li><code>no_session</code>: 3</li>" in page.raw and "<li><code>several_sessions</code>: 5</li>" in page.raw
    assert "no_model" not in page.raw
    assert pairs.head == PAIRS_HEAD
    assert pairs.rows == [["build", db.OPUS, db.SONNET, "higher", "0.0312", "0.0625", "1.2 to 25.0 points, 95% interval", "7.5 points"]]
    # The document's head, time and window, not the latest line's.
    assert page.fact("Head") != db.ident(41) and page.fact("Window") == "30 days"


@pytest.mark.parametrize("logs, shown", (((0, 0), False), ((0, 1), True), ((7, 0), True), ((3, 4), True)))
def test_c8_138_the_second_sentence_is_there_exactly_when_a_row_was_taken_from_a_log(logs: tuple[int, int], shown: bool) -> None:
    rows = [db.row("build", db.OPUS, 4, 30, by_log=logs[0]), db.row("build", db.SONNET, 9, 28, by_log=logs[1])]
    page = model_page(db.by_model(rows=rows))
    paragraphs = page.paragraphs("by-model")
    assert paragraphs[0] == FIRST
    assert (paragraphs[1] == SECOND) is shown and (SECOND in page.raw) is shown
    assert paragraphs[2 if shown else 1].startswith("Computed for shop, main, head ")
    assert page.table("by-model").column("Taken from a log alone") == [str(logs[0]), str(logs[1])]


def test_c8_138_a_document_with_no_landing_says_so() -> None:
    document = db.empty_by_model(window_days=21)
    page = model_page(document)
    section = page.section("by-model")
    assert section.tags() == ["h2", "p", "p", "p", "p", "p"]
    assert page.paragraphs("by-model") == [
        FIRST,
        "Computed for shop, main, with no landing, window 21 days.",
        "No landing was attributed.",
        "Unattributed: 0 changes, 0 matured, 0 repaired within the window.",
        "No two models of one task type both have a matured landing.",
    ]
    assert "None" not in page.raw and "null" not in page.raw and "head ," not in page.raw
    assert section.all("table") == [] and section.all("ul") == []


def test_c8_138_no_row_with_a_head_and_no_comparison_each_have_their_sentence() -> None:
    document = db.by_model(rows=[], comparisons=[], unattributed={"landings": 9, "matured": 4, "repaired_in_window": 1, "reasons": {"no_pull_request": 9}})
    page = model_page(document)
    assert page.section("by-model").tags() == ["h2", "p", "p", "p", "p", "ul", "p"]
    paragraphs = page.paragraphs("by-model")
    assert paragraphs[1].startswith("Computed for shop, main, head ") and paragraphs[2] == "No landing was attributed."
    assert paragraphs[3] == "Unattributed: 9 changes, 4 matured, 1 repaired within the window."
    assert paragraphs[4] == "No two models of one task type both have a matured landing."
    assert [item.text for item in page.section("by-model").one("ul").kids] == ["no_pull_request: 9"]


@pytest.mark.parametrize(
    "reasons, expected",
    (
        ({}, None),
        ({reason: 0 for reason in db.UNATTRIBUTED}, None),
        ({"no_model": 0, "no_session": 0}, None),
        ({reason: 5 - i for i, reason in enumerate(db.UNATTRIBUTED)}, [f"{reason}: {5 - i}" for i, reason in enumerate(db.UNATTRIBUTED)]),
        ({"no_model": 2, "several_sessions": 0, "several_build_of": 7, "no_session": 1, "no_pull_request": 30}, ["no_pull_request: 30", "no_session: 1", "several_build_of: 7", "no_model: 2"]),
        ({"no_model": 1}, ["no_model: 1"]),
    ),
    ids=("none held", "every one held with 0", "two held with 0", "every one with a count", "held out of order, one with 0", "the last alone"),
)
def test_c8_138_the_reasons_with_a_count_are_listed_in_their_order_and_one_with_0_is_written_nowhere(reasons: dict[str, int], expected: list[str] | None) -> None:
    document = db.by_model(unattributed={"landings": 40, "matured": 20, "repaired_in_window": 3, "reasons": reasons})
    page = model_page(document)
    section = page.section("by-model")
    if expected is None:
        assert section.all("ul") == [] and section.all("li") == []
    else:
        assert [item.text for item in section.one("ul").kids] == expected
    for reason, count in reasons.items():
        assert (reason in page.raw) is (count > 0), reason
    for reason in set(db.UNATTRIBUTED) - set(reasons):
        assert reason not in page.raw


def test_c8_138_the_page_is_the_same_whether_zeros_are_written_or_left_out() -> None:
    def made(reasons: dict[str, int]) -> str:
        return db.html_of([db.rich(0)], by_model=db.by_model(unattributed={"landings": 4, "matured": 2, "repaired_in_window": 0, "reasons": reasons}))

    assert made({"no_session": 3}) == made({"no_session": 3, "no_model": 0, "no_pull_request": 0, "several_build_of": 0, "several_sessions": 0})
    assert made({}) == made({reason: 0 for reason in db.UNATTRIBUTED})


@pytest.mark.parametrize("word", ("lower", "higher", "too small to tell", "no significant difference"))
def test_c8_138_each_comparison_has_its_word_and_its_smallest_difference(word: str) -> None:
    assert word in db.MODEL_WORDS
    pairs = [db.pair("build", db.OPUS, db.SONNET, word=word, smallest=0.0751), db.pair("fix", db.OPUS, db.SONNET, word=word, smallest=None)]
    table = model_page(db.by_model(comparisons=pairs)).table("by-model", 1)
    assert table.column("Word") == [word, word]
    assert table.column("Smallest difference it could catch") == ["7.5 points", "not given"]


COSTS: tuple[tuple[str, dict[str, Any], str], ...] = (
    ("priced", {"usd": 12.5, "sessions": 3}, "$12.50 at list prices"),
    ("at least", {"usd": 12.5, "sessions": 3, "at_least": True, "partly_priced": 1}, "at least $12.50 at list prices"),
    ("at least, one of three unpriced", {"usd": 4.0, "sessions": 3, "at_least": True, "unpriced": 1}, "at least $4.00 at list prices"),
    ("no session", {"usd": None, "sessions": 0}, "no session joined"),
    ("no session, at_least true", {"usd": None, "sessions": 0, "at_least": True}, "no session joined"),
    ("every session unpriced", {"usd": 0.0, "sessions": 2, "unpriced": 2, "at_least": True}, "no session priced"),
    ("every session unpriced, at_least false", {"usd": 0.0, "sessions": 1, "unpriced": 1}, "no session priced"),
    ("under half a cent", {"usd": 0.004, "sessions": 2}, "$0.00 at list prices"),
    ("priced at nothing", {"usd": 0.0, "sessions": 2}, "$0.00 at list prices"),
    ("under half a cent, at least", {"usd": 0.0049, "sessions": 2, "at_least": True, "unpriced": 1}, "at least $0.00 at list prices"),
    ("thousands", {"usd": 1234567.891, "sessions": 900}, "$1,234,567.89 at list prices"),
)


@pytest.mark.parametrize("case, fields, expected", COSTS, ids=[case for case, _, _ in COSTS])
def test_c8_138_the_cost_cell_is_the_first_form_that_fits(case: str, fields: dict[str, Any], expected: str) -> None:
    more = {key: value for key, value in fields.items() if key != "usd"}
    made = db.release("v0.3.0", fields["usd"], **more)
    page = db.page([db.rich(0)], cost=db.cost(releases=[db.release("v0.2.0", 1.0), made]))
    assert page.table("cost").column("Cost") == ["$1.00 at list prices", expected]
    if expected.startswith("no session"):
        assert "$0.00" not in page.raw, "no price is written for a release with no priced session"


def test_c8_138_cost_per_shipped_release_is_whole() -> None:
    releases = [
        db.release("v0.2.0", 12.5, sessions=5, by_cost_record=3, by_price_table=2, partly_priced=1, unpriced=0, also_elsewhere=2),
        db.release("v0.1.0", None, sessions=0, by_cost_record=0),
        db.release("v0.10.0", 0.0, sessions=4, by_cost_record=0, by_price_table=0, unpriced=4, at_least=True),
    ]
    page = db.page([db.rich(0)], cost=db.cost(releases=releases, unreleased_landings=6))
    section = page.section("cost")
    assert section.tags() == ["h2", "table", "p", "p"]
    table = page.table("cost")
    assert table.head == COST_HEAD
    assert table.rows == [
        ["v0.2.0", "$12.50 at list prices", "5", "3", "2", "1", "0", "2"],
        ["v0.1.0", "no session joined", "0", "0", "0", "0", "0", "0"],
        ["v0.10.0", "no session priced", "4", "0", "0", "0", "4", "0"],
    ]
    assert page.paragraphs("cost") == ["6 changes merged after the last release are in no release.", D4]
    assert page.raw.count("$") == 1


def test_c8_138_with_no_release_the_cost_section_says_so() -> None:
    page = db.page([db.rich(0)], cost=db.cost(releases=[], unreleased_landings=0))
    assert page.section("cost").tags() == ["h2", "p", "p", "p"]
    assert page.paragraphs("cost") == ["No release tag found.", "0 changes merged after the last release are in no release.", D4]
    assert "$" not in page.raw


def test_c8_138_the_cost_section_holds_no_model_and_no_token_count() -> None:
    page = db.page([db.rich(0)], cost=db.cost())
    text = page.section("cost").text.replace(D4, "").lower()
    assert D4 in page.section("cost").text
    for word in ("token", "claude", "opus", "sonnet", "haiku", "model"):
        assert word not in text, word


MISMATCHES: dict[str, dict[str, Any]] = {
    "a by-model document of another repo name": {"by_model": db.by_model(repo="store")},
    "a by-model document of another branch": {"by_model": db.by_model(branch="develop")},
    "a by-model document whose repo differs in more than case": {"by_model": db.by_model(repo="shop2")},
    "a by-model document whose branch differs in case": {"by_model": db.by_model(branch="Main")},
    "a by-model document with no landing, of another repo": {"by_model": db.empty_by_model(repo="store")},
    "a cost document of another repo name": {"cost": db.cost(repo="store")},
    "a cost document of the owner's name": {"cost": db.cost(repo="acme")},
    "a by-model document of this series and a cost document of another": {"by_model": db.by_model(), "cost": db.cost(repo="store")},
}


@pytest.mark.parametrize("case", sorted(MISMATCHES))
def test_c8_138_a_private_document_of_another_repo_or_branch_is_refused(tmp_path: Path, case: str) -> None:
    given = MISMATCHES[case]
    lines = [db.rich(0), db.rich(1)]
    results = db.load(lines)
    call = lambda: db.dash().render(results, by_model=db.private(given.get("by_model"), "by-model"), cost=db.private(given.get("cost"), "cost"))  # noqa: E731
    assert db.refusal(call) == ("mismatch", db.MISMATCH.format(option="--cost" if "cost" in given else "--private"))
    made = db.Files(tmp_path, lines, **given)
    assert db.refusal(made.write) == ("mismatch", db.MISMATCH.format(option="--cost" if "cost" in given else "--private"))
    assert not made.out.exists() and db.temporary(made.out.parent) == []
    done = made.run()
    assert (done.code, done.out) == (1, "") and done.err == "poisson-repairs: " + db.MISMATCH.format(option="--cost" if "cost" in given else "--private") + "\n"


def test_c8_138_the_repo_name_is_compared_without_case_and_the_branch_exactly() -> None:
    page = db.page([db.rich(0, repo="Acme/Shop")], by_model=db.by_model(repo="shop"), cost=db.cost(repo="SHOP"))
    assert page.has("by-model") and page.has("cost")
    assert "Computed for shop, main, head" in page.paragraphs("by-model")[1]


def test_c8_138_the_series_chosen_decides_which_document_fits() -> None:
    lines = [db.rich(0), db.rich(1, repo="acme/store", branch="develop")]
    store = db.by_model(repo="store", branch="develop")
    assert db.page(lines, repo="acme/store", branch="develop", by_model=store).has("by-model")
    results = db.load(lines, repo="acme/shop", branch="main")
    assert db.refusal(lambda: db.dash().render(results, by_model=db.private(store, "by-model"), cost=None))[0] == "mismatch"
