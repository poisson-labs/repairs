"""A branch where GitHub was read and no landing is tied to a pull request: a Repairs line is
read from a pull request's description alone, so none could have been seen. Every labeled value
is withheld as it is offline, never written or printed as a zero; reverts and confirmed links
stay whole. From the first landing with a pull request on, the labeled numbers are given."""

from __future__ import annotations

from typing import Any

import repairs_action as a
import repairs_dashboard as db
import repairs_report as r

NO_PULL_REQUEST = "Labeled repairs were not read: no change on this branch is tied to a pull request."
LABELED_KEYS = ("labeled", "curve", "periods", "comparisons")


def pushed(*, with_pr: bool = False, changes: bool = True) -> Any:
    """Six landings pushed straight to the branch, 60 days and more old, the fourth reverting the
    second; with `with_pr` the last one was merged as a pull request."""
    built = [r.landing(n, r.BASE + n * r.DAY, reverts=[1] if n == 3 else ()) for n in range(5)]
    built.append(r.landing(5, r.BASE + 60 * r.DAY, pr=7 if with_pr else None))
    declared = [r.change("review at merge", r.BASE + 2 * r.DAY)] if changes else []
    return r.inputs(built, changes=declared)


def test_with_github_read_and_no_pull_request_every_labeled_value_of_the_document_is_null() -> None:
    doc = r.result(pushed())
    assert doc["github"] == "read" and doc["landings"] == {"all": 6, "matured": 5, "with_pr": 0, "oldest": r.stamp(r.BASE)}
    assert [doc[key] for key in LABELED_KEYS] == [None] * 4 and doc["escapes"]["labeled"] is None
    assert all(pair["labeled"] is None for pair in doc["by_class"].values())
    # Reverts are read from git alone and are complete.
    assert doc["revert"]["rate"] == r.rate(1, 5) and doc["escapes"]["revert"] is not None
    assert doc["by_class"]["product"]["revert"] == r.rate(1, 5)
    assert [link["basis"] for link in doc["new_links"]] == ["revert"]
    assert a.valid(doc) == []


def test_the_document_differs_from_the_offline_one_only_in_github_and_with_pr() -> None:
    given = pushed()
    read, offline = r.result(given), r.result(r.offline(given))
    assert offline["github"] == "not_read" and offline["landings"]["with_pr"] is None
    offline["github"], offline["landings"]["with_pr"] = "read", 0
    assert read == offline


def test_the_report_prints_no_labeled_number_and_says_why() -> None:
    text = r.plain(pushed())
    found = r.blocks(text)
    assert found["Labeled repairs"] == [NO_PULL_REQUEST, r.sentence(3)]
    assert found["Share repaired by day"] == [NO_PULL_REQUEST]
    assert found["Periods"] == [NO_PULL_REQUEST]
    assert "Landings tied to a pull request: 0" in found["Repairs report"]
    assert not any(line.startswith("Labeled") for line in found["Escapes"])
    assert [line.split(":")[0] for line in found["By class"]] == [f"{cls}, {name}" for cls in ("product", "tests_ci", "docs") for name in ("reverts", "confirmed")]
    rest = text.replace("Labeled repairs\n", "").replace(NO_PULL_REQUEST, "").replace(r.sentence(3), "").replace(r.sentence(13), "")
    assert "labeled" not in rest.lower()
    assert r.sentence(2) not in text, "GitHub was read"
    # The revert block still has its rate.
    assert found["Reverts"][0] == "Defect rate: " + r.rate_line(1, 5)


def test_with_no_process_change_there_is_no_periods_block() -> None:
    assert "Periods" not in r.blocks(r.plain(pushed(changes=False)))
    assert r.result(pushed(changes=False))["comparisons"] is None


def test_one_landing_tied_to_a_pull_request_gives_the_labeled_numbers() -> None:
    doc = r.result(pushed(with_pr=True))
    assert doc["landings"]["with_pr"] == 1
    assert doc["labeled"]["rate"] == r.rate(0, 5) and doc["curve"] is not None
    assert doc["periods"] is not None and len(doc["comparisons"]) == 1
    assert all(pair["labeled"] is not None for name, pair in doc["by_class"].items() if name == "product")
    text = r.plain(pushed(with_pr=True))
    assert NO_PULL_REQUEST not in text and r.sentence(3) not in text
    assert r.blocks(text)["Labeled repairs"][0] == "Defect rate: " + r.rate_line(0, 5)


# --- the dashboard --------------------------------------------------------------------------------


def withheld(made: dict[str, Any]) -> dict[str, Any]:
    """The same line as a run that read GitHub and found no landing tied to a pull request."""
    return db.put(db.put(db.not_read(made), "github", "read"), "landings.with_pr", 0)


def test_the_dashboard_reads_the_line_report_writes_and_draws_no_labeled_number() -> None:
    made = r.result(pushed())
    assert list(db.load([made]).lines) == [made]
    page = db.page([made])
    assert page.fact("Tied to a pull request") == "0"
    assert page.paragraphs("labeled")[:2] == [NO_PULL_REQUEST, r.sentence(3)]
    assert page.paragraphs("curve") == [NO_PULL_REQUEST] and not page.has("periods")
    assert NO_PULL_REQUEST in page.paragraphs("escapes")
    assert set(page.table("by-class").column("Labeled")) == {"not read"}
    assert r.sentence(2) not in page.seen()


def test_the_dashboard_draws_such_a_line_among_others() -> None:
    made = withheld(db.rich(1))
    for lines in ([made], [db.rich(0), made], [made, db.rich(2)], [db.not_read(db.rich(0)), made]):
        assert list(db.load(lines).lines) == lines
        assert db.page(lines).has("labeled")
    # When a later line has labeled numbers, the page is that line's.
    assert NO_PULL_REQUEST not in db.page([made, db.rich(2)]).seen()


BROKEN = {
    "no pull request and a labeled family": lambda made: db.put(withheld(made), "labeled", db.family(0, 40, labeled=True)),
    "no pull request and a curve": lambda made: db.put(withheld(made), "curve", db.curve([0.0, 0.0])),
    "no pull request and labeled escapes": lambda made: db.put(withheld(made), "escapes.labeled", db.escapes()),
    "no pull request and periods": lambda made: db.put(withheld(made), "periods", [db.period("baseline", None, None, 0, 0)]),
    "no pull request and comparisons": lambda made: db.put(withheld(made), "comparisons", []),
    "no pull request and a labeled rate in by_class": lambda made: db.put(withheld(made), "by_class.docs.labeled", db.rate(0, 20)),
    "no pull request and every labeled value": lambda made: db.put(made, "landings.with_pr", 0),
    "a pull request and no labeled family": lambda made: db.put(withheld(made), "landings.with_pr", 1),
}


def test_the_dashboard_refuses_a_line_that_gives_a_labeled_value_with_no_pull_request_read() -> None:
    for name, broken in BROKEN.items():
        made = broken(db.rich(1))
        reason, _ = db.refusal(lambda: db.load([db.rich(0), made]))
        assert reason == "results", name
