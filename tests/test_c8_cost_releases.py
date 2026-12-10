"""Cost per shipped release: which landings a release has, which sessions are counted in it,
and each session counted once, in one release (C8.72)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import repairs_local as lv

S = [lv.sid(n) for n in range(40)]


def branch(tmp_path: Path, landings: int = 9) -> tuple[lv.Case, list[int]]:
    """`landings` landings an hour apart, each with a pull request. Returns the case and the numbers."""
    made = lv.Case(tmp_path)
    prs = [made.land(lv.BASE + n * lv.HOUR)["pr"] for n in range(landings)]
    return made, prs


def log(made: lv.Case, session: str, *prs: int, usd: float = 1.0) -> None:
    made.log(session, models={lv.OPUS: (1, 2, 3, 4)}, pulls=[lv.ref("acme/shop", number) for number in prs], cost_usd=usd, cost_covers="all")


def releases(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    for row in doc["releases"]:
        assert tuple(sorted(row)) == lv.RELEASE_KEYS
        assert row["sessions"] == row["by_cost_record"] + row["by_price_table"] + row["unpriced"]
    return {row["tag"]: row for row in doc["releases"]}


def counted(doc: dict[str, Any]) -> dict[str, tuple[int, int]]:
    """Each release's (sessions, also_elsewhere)."""
    return {row["tag"]: (row["sessions"], row["also_elsewhere"]) for row in doc["releases"]}


# --- a release's landings ----------------------------------------------------------------------------------------


def test_c8_72_the_first_release_takes_the_branch_s_start_and_each_later_one_what_came_after_the_one_before(tmp_path: Path) -> None:
    made, prs = branch(tmp_path)
    made.tag("v0.1.0", 2)
    made.tag("v0.2.0", 5)
    for place, number in enumerate(prs):
        log(made, S[place], number, usd=10.0 ** (place % 3))  # 1, 10 or 100 dollars
    doc = made.cost()
    assert [row["tag"] for row in doc["releases"]] == ["v0.1.0", "v0.2.0"]
    got = releases(doc)
    assert (got["v0.1.0"]["sessions"], got["v0.1.0"]["usd"]) == (3, 111.0)  # landings 0, 1, 2
    assert (got["v0.2.0"]["sessions"], got["v0.2.0"]["usd"]) == (3, 111.0)  # landings 3, 4, 5
    assert doc["unreleased_landings"] == 3  # landings 6, 7, 8 are in no release
    assert counted(doc) == {"v0.1.0": (3, 0), "v0.2.0": (3, 0)}


def test_c8_72_a_release_s_own_landing_is_its_last(tmp_path: Path) -> None:
    made, prs = branch(tmp_path, 4)
    made.tag("v1", 0)
    made.tag("v2", 3)
    log(made, S[0], prs[0], usd=1.0)
    log(made, S[1], prs[1], usd=20.0)
    log(made, S[3], prs[3], usd=300.0)
    doc = made.cost()
    assert releases(doc)["v1"]["usd"] == 1.0 and releases(doc)["v2"]["usd"] == 320.0
    assert doc["unreleased_landings"] == 0


def test_c8_72_releases_are_ordered_by_place_then_time_then_tag_not_as_the_document_lists_them(tmp_path: Path) -> None:
    made, prs = branch(tmp_path, 6)
    made.tag("v0.3.0", 5)
    made.tag("v0.1.0", 1)
    made.tag("v0.2.0", 3, after=-48 * lv.HOUR)  # tagged with a time before the first release's: place decides, not time
    for place, number in enumerate(prs):
        log(made, S[place], number)
    doc = made.cost()
    assert [row["tag"] for row in doc["releases"]] == ["v0.1.0", "v0.2.0", "v0.3.0"]
    assert counted(doc) == {"v0.1.0": (2, 0), "v0.2.0": (2, 0), "v0.3.0": (2, 0)}


def test_c8_72_a_second_tag_on_one_landing_takes_no_landing(tmp_path: Path) -> None:
    made, prs = branch(tmp_path, 4)
    made.tag("v0.1.0", 2, after=lv.HOUR)
    made.tag("v0.1.0-again", 2, after=2 * lv.HOUR)
    made.tag("a-same-time", 2, after=2 * lv.HOUR)  # the same landing and time: the tag's text decides
    for place, number in enumerate(prs):
        log(made, S[place], number)
    doc = made.cost()
    assert [row["tag"] for row in doc["releases"]] == ["v0.1.0", "a-same-time", "v0.1.0-again"]
    got = releases(doc)
    assert got["v0.1.0"]["sessions"] == 3
    for tag in ("a-same-time", "v0.1.0-again"):
        assert (got[tag]["sessions"], got[tag]["usd"]) == (0, None)
    assert doc["unreleased_landings"] == 1


def test_c8_72_landings_after_the_last_release_are_in_no_release_and_their_sessions_are_counted_nowhere(tmp_path: Path) -> None:
    made, prs = branch(tmp_path, 8)
    made.tag("v0.1.0", 1)
    log(made, S[0], prs[0])
    log(made, S[1], prs[5], prs[6], usd=500.0)  # only landings after the last release
    doc = made.cost()
    assert counted(doc) == {"v0.1.0": (1, 0)} and releases(doc)["v0.1.0"]["usd"] == 1.0
    assert doc["unreleased_landings"] == 6


# --- a release's sessions ------------------------------------------------------------------------------------------


def test_c8_72_every_session_of_a_landing_is_counted_not_only_the_build_session(tmp_path: Path) -> None:
    made, prs = branch(tmp_path, 3)
    made.tag("v0.1.0", 2)
    made.record(kind="build", model=lv.OPUS, build_of=[lv.ref("shop", prs[0])], claude_session=S[1])
    log(made, S[1], usd=1.0)
    made.record(kind="review", model=lv.OPUS, pr=[lv.ref("acme/shop", prs[0])], claude_session=S[2])
    log(made, S[2], usd=20.0)
    log(made, S[3], prs[0], usd=300.0)  # a log that only links the pull request
    log(made, S[4], prs[0], usd=4000.0)
    log(made, S[5], prs[1], prs[2], usd=50000.0)
    doc = made.cost()
    assert counted(doc) == {"v0.1.0": (5, 0)} and releases(doc)["v0.1.0"]["usd"] == 54321.0


def test_c8_72_a_session_is_counted_once_however_many_of_a_release_s_landings_it_has(tmp_path: Path) -> None:
    made, prs = branch(tmp_path, 4)
    made.tag("v0.1.0", 3)
    log(made, S[1], *prs, usd=7.0)
    made.record(kind="build", model=lv.OPUS, build_of=[lv.ref("shop", number) for number in prs], pr=[lv.ref("shop", number) for number in prs], claude_session=S[1])
    doc = made.cost()
    assert counted(doc) == {"v0.1.0": (1, 0)} and releases(doc)["v0.1.0"]["usd"] == 7.0


def test_c8_72_a_session_with_landings_in_two_releases_is_counted_in_the_later_one_only(tmp_path: Path) -> None:
    made, prs = branch(tmp_path, 6)
    made.tag("v0.1.0", 1)
    made.tag("v0.2.0", 3)
    made.tag("v0.3.0", 5)
    log(made, S[1], prs[0], prs[2], usd=1.0)  # the first and the second release
    log(made, S[2], prs[1], prs[5], usd=20.0)  # the first and the third
    log(made, S[3], prs[4], prs[0], prs[3], usd=300.0)  # all three, named out of order
    log(made, S[4], prs[0], usd=4000.0)  # the first alone
    doc = made.cost()
    got = releases(doc)
    assert (got["v0.1.0"]["sessions"], got["v0.1.0"]["usd"], got["v0.1.0"]["also_elsewhere"]) == (1, 4000.0, 0)
    assert (got["v0.2.0"]["sessions"], got["v0.2.0"]["usd"], got["v0.2.0"]["also_elsewhere"]) == (1, 1.0, 1)
    assert (got["v0.3.0"]["sessions"], got["v0.3.0"]["usd"], got["v0.3.0"]["also_elsewhere"]) == (2, 320.0, 2)
    assert sum(row["sessions"] for row in doc["releases"]) == 4, "the distinct sessions joined, each once"
    assert sum(row["usd"] for row in doc["releases"]) == 4321.0, "no session is charged twice"


def test_c8_72_a_session_with_a_landing_after_the_last_release_too_is_counted_in_its_latest_release(tmp_path: Path) -> None:
    made, prs = branch(tmp_path, 6)
    made.tag("v0.1.0", 1)
    made.tag("v0.2.0", 3)
    log(made, S[1], prs[0], prs[5], usd=3.0)
    doc = made.cost()
    assert counted(doc) == {"v0.1.0": (1, 0), "v0.2.0": (0, 0)}


def test_c8_72_a_session_whose_record_names_the_release_is_counted_there_with_or_without_v(tmp_path: Path) -> None:
    made, prs = branch(tmp_path, 6)
    made.tag("v0.1.0", 1)
    made.tag("0.2.0", 3)
    made.tag("v0.3.0", 5)
    # The release session of each: no landing of its own.
    made.record(kind="release", release="0.1.0", claude_session=S[1])
    log(made, S[1], usd=1.0)
    made.record(kind="release", release="0.2.0", claude_session=S[2])  # the tag has no v; the reader wrote the record's without one too
    log(made, S[2], usd=20.0)
    # Its landings are in the third release; its record names the first.
    made.record(kind="release", release="0.1.0", build_of=[lv.ref("shop", prs[4]), lv.ref("shop", prs[5])], claude_session=S[3])
    log(made, S[3], usd=300.0)
    # Its record names the third; its landing is in the first.
    made.record(kind="release", release="0.3.0", pr=[lv.ref("shop", prs[0])], claude_session=S[4])
    log(made, S[4], usd=4000.0)
    # A record with no log names the second.
    made.record(kind="release", release="0.2.0")
    doc = made.cost()
    got = releases(doc)
    assert (got["v0.1.0"]["sessions"], got["v0.1.0"]["usd"], got["v0.1.0"]["also_elsewhere"]) == (2, 301.0, 1)
    assert (got["0.2.0"]["sessions"], got["0.2.0"]["usd"], got["0.2.0"]["also_elsewhere"], got["0.2.0"]["unpriced"]) == (2, 20.0, 0, 1)
    assert (got["v0.3.0"]["sessions"], got["v0.3.0"]["usd"], got["v0.3.0"]["also_elsewhere"]) == (1, 4000.0, 1)
    assert sum(row["sessions"] for row in doc["releases"]) == 5


def test_c8_72_also_elsewhere_counts_the_sessions_with_a_landing_in_another_release(tmp_path: Path) -> None:
    made, prs = branch(tmp_path, 4)
    made.tag("v0.1.0", 1)
    made.tag("v0.2.0", 3)
    log(made, S[1], prs[0], prs[1])  # two landings, one release
    log(made, S[2], prs[2], prs[3])
    log(made, S[3], prs[1], prs[2])  # both releases
    log(made, S[4], prs[0], prs[3])  # both releases
    log(made, S[5], prs[3])
    doc = made.cost()
    assert counted(doc) == {"v0.1.0": (1, 0), "v0.2.0": (4, 2)}


def test_c8_72_the_sessions_counted_over_all_releases_are_the_distinct_sessions_joined(tmp_path: Path) -> None:
    made, prs = branch(tmp_path, 9)
    made.tag("v0.1.0", 2)
    made.tag("v0.2.0", 5)
    made.tag("v0.3.0", 8)
    joined = 0
    for n in range(1, 21):  # each session links one to three landings, spread over the branch
        log(made, S[n], *{prs[(n * 5) % 9], prs[(n * 7 + 1) % 9], prs[(n * 2) % 9]}, usd=1.0)
        joined += 1
    for n in range(21, 25):  # records with no log, and no session id
        made.record(kind="build", model=lv.OPUS, build_of=[lv.ref("shop", prs[n % 9])])
        joined += 1
    made.record(kind="docs", model=lv.OPUS, pr=[lv.ref("shop", 999)])  # joins nothing
    log(made, S[30], usd=77.0)  # joins nothing
    doc = made.cost()
    assert sum(row["sessions"] for row in doc["releases"]) == joined == 24
    assert sum(row["usd"] for row in doc["releases"]) == 20.0
    assert sum(row["unpriced"] for row in doc["releases"]) == 4
    assert doc["unreleased_landings"] == 0


def test_c8_72_a_record_and_a_log_with_one_id_are_one_session_here_too(tmp_path: Path) -> None:
    made, prs = branch(tmp_path, 2)
    made.tag("v0.1.0", 1)
    made.record(kind="build", model=lv.OPUS, build_of=[lv.ref("shop", prs[0])], claude_session=S[1])
    log(made, S[1], prs[0], prs[1], usd=5.0)
    made.record(kind="build", model=lv.OPUS, build_of=[lv.ref("shop", prs[1])])  # no session id: a session of its own
    doc = made.cost()
    got = releases(doc)["v0.1.0"]
    assert (got["sessions"], got["by_cost_record"], got["unpriced"], got["usd"]) == (2, 1, 1, 5.0)


def test_c8_72_a_ref_joins_as_it_does_for_by_model(tmp_path: Path) -> None:
    made, prs = branch(tmp_path, 3)
    made.tag("v0.1.0", 2)
    made.log(S[1], pulls=[lv.ref("ACME/Shop", prs[0])], cost_usd=1.0, cost_covers="all")
    made.log(S[2], pulls=[lv.ref("acme/kit", prs[1])], cost_usd=20.0, cost_covers="all")
    made.record(kind="build", pr=[lv.ref("shop", prs[2])], claude_session=S[3])
    made.log(S[3], cost_usd=300.0, cost_covers="all")
    made.record(kind="build", pr=[lv.ref("kit", prs[2])], claude_session=S[4])
    made.log(S[4], cost_usd=4000.0, cost_covers="all")
    doc = made.cost()
    assert counted(doc) == {"v0.1.0": (2, 0)} and releases(doc)["v0.1.0"]["usd"] == 301.0
