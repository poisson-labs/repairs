"""The join of landings, session records and log sessions: the build session, its model and
task type, the five reasons a landing is unattributed, and who a repair is charged to (C8.56)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import repairs_local as lv

S1, S2, S3 = lv.sid(1), lv.sid(2), lv.sid(3)
ZERO = {reason: 0 for reason in lv.REASONS}


def case(tmp_path: Path, **more: Any) -> lv.Case:
    return lv.Case(tmp_path, **more)


def close(made: lv.Case) -> dict[str, Any]:
    """One last landing with no pull request, 31 days on, so every other landing is old enough
    to count. It is unattributed (`no_pull_request`) in every document of this file."""
    made.land(lv.BASE + 31 * lv.DAY, pr=False)
    return made.by_model()


def rows(doc: dict[str, Any]) -> dict[tuple[str, str], tuple[int, int]]:
    """Each row's landings by basis: (by_record, by_log)."""
    for row in doc["rows"]:
        assert tuple(sorted(row)) == lv.ROW_KEYS
        assert row["by_record"] + row["by_log"] == row["landings"]
    return {(row["kind"], row["model"]): (row["by_record"], row["by_log"]) for row in doc["rows"]}


def why(doc: dict[str, Any]) -> dict[str, int]:
    """The reasons counted, the closing landing's `no_pull_request` taken off."""
    got = lv.reasons(doc)
    assert sum(got.values()) == doc["unattributed"]["landings"]
    got["no_pull_request"] -= 1
    return {reason: count for reason, count in got.items() if count}


# --- the build session -------------------------------------------------------------------------------------


def test_c8_56_build_of_wins_over_every_other_session_of_the_landing(tmp_path: Path) -> None:
    made = case(tmp_path)
    one = made.land()
    made.record(kind="build", model=lv.OPUS, build_of=[lv.ref("acme/shop", one["pr"])], claude_session=S1)
    made.record(kind="review", model=lv.SONNET, pr=[lv.ref("acme/shop", one["pr"])], claude_session=S2)
    made.log(S3, models={lv.HAIKU: (1, 900, 0, 0)}, pulls=[lv.ref("acme/shop", one["pr"])])
    made.record(kind="docs", model=lv.SONNET, pr=[lv.ref("acme/shop", one["pr"])])
    doc = close(made)
    assert rows(doc) == {("build", lv.OPUS): (1, 0)}
    assert why(doc) == {}


def test_c8_56_one_joined_session_is_the_build_session_a_record_alone(tmp_path: Path) -> None:
    made = case(tmp_path)
    one = made.land()
    made.record(kind="fix", model=lv.SONNET, pr=[lv.ref("acme/shop", one["pr"])])
    doc = close(made)
    assert rows(doc) == {("fix", lv.SONNET): (1, 0)} and why(doc) == {}


def test_c8_56_one_joined_session_is_the_build_session_a_log_alone(tmp_path: Path) -> None:
    made = case(tmp_path)
    one = made.land()
    made.log(S1, models={lv.HAIKU: (1, 10, 0, 0), lv.OPUS: (1, 900, 0, 0)}, pulls=[lv.ref("acme/shop", one["pr"])])
    doc = close(made)
    assert rows(doc) == {("unknown", lv.OPUS): (0, 1)} and why(doc) == {}


def test_c8_56_a_record_and_a_log_with_one_session_id_are_one_session(tmp_path: Path) -> None:
    made = case(tmp_path)
    one, two, three = made.land(), made.land(), made.land()
    # Both name the landing.
    made.record(kind="build", model=lv.SONNET, pr=[lv.ref("acme/shop", one["pr"])], claude_session=S1)
    made.log(S1, models={lv.OPUS: (1, 900, 0, 0)}, pulls=[lv.ref("acme/shop", one["pr"])])
    # Only the log names it; the session has a record.
    made.record(kind="tests", model=lv.SONNET, claude_session=S2)
    made.log(S2, models={lv.HAIKU: (1, 900, 0, 0)}, pulls=[lv.ref("acme/shop", two["pr"])])
    # Only the record names it; the session has a log.
    made.record(kind="docs", model=lv.SONNET, build_of=[lv.ref("acme/shop", three["pr"])], claude_session=S3)
    made.log(S3, models={"claude-fable-5-2": (1, 900, 0, 0)})
    doc = close(made)
    # by_record each time, and the model is the log's main model, not the record's.
    assert rows(doc) == {("build", lv.OPUS): (1, 0), ("tests", lv.HAIKU): (1, 0), ("docs", "claude-fable-5-2"): (1, 0)}
    assert why(doc) == {}


def test_c8_56_the_model_is_the_log_s_main_model_else_the_record_s(tmp_path: Path) -> None:
    made = case(tmp_path)
    one, two, three = made.land(), made.land(), made.land()
    made.record(kind="build", model=lv.SONNET, build_of=[lv.ref("acme/shop", one["pr"])], claude_session=S1)
    made.log(S1, models={lv.OPUS: (1, 900, 0, 0)})
    made.record(kind="build", model=lv.SONNET, build_of=[lv.ref("acme/shop", two["pr"])], claude_session=S2)
    made.log(S2)  # a log with no counted message: its main model is null
    made.record(kind="build", model=lv.HAIKU, build_of=[lv.ref("acme/shop", three["pr"])], claude_session=lv.sid(404))  # no such log
    doc = close(made)
    assert rows(doc) == {("build", lv.OPUS): (1, 0), ("build", lv.SONNET): (1, 0), ("build", lv.HAIKU): (1, 0)}


@pytest.mark.parametrize("held, unreadable", [(None, []), ("unreadable", ["claude_session"])])
def test_c8_56_a_record_with_no_readable_claude_session_is_a_session_of_its_own(tmp_path: Path, held: Any, unreadable: list[str]) -> None:
    made = case(tmp_path)
    one, two = made.land(), made.land()
    # The record and the log both name the first landing, and nothing says they are one session.
    made.record(kind="build", model=lv.OPUS, pr=[lv.ref("acme/shop", one["pr"])], claude_session=held, unreadable=unreadable)
    made.log(S1, models={lv.OPUS: (1, 900, 0, 0)}, pulls=[lv.ref("acme/shop", one["pr"])])
    # Two such records name the second.
    made.record(kind="build", model=lv.OPUS, pr=[lv.ref("acme/shop", two["pr"])], claude_session=held, unreadable=unreadable)
    made.record(kind="build", model=lv.OPUS, pr=[lv.ref("acme/shop", two["pr"])], claude_session=held, unreadable=unreadable)
    doc = close(made)
    assert rows(doc) == {} and why(doc) == {"several_sessions": 2}


def test_c8_56_the_same_two_with_one_session_id_are_one_session(tmp_path: Path) -> None:
    made = case(tmp_path)
    one = made.land()
    made.record(kind="build", model=lv.OPUS, pr=[lv.ref("acme/shop", one["pr"])], claude_session=S1)
    made.log(S1, models={lv.OPUS: (1, 900, 0, 0)}, pulls=[lv.ref("acme/shop", one["pr"])])
    doc = close(made)
    assert rows(doc) == {("build", lv.OPUS): (1, 0)} and why(doc) == {}


# --- unattributed: the five reasons ---------------------------------------------------------------------------


def test_c8_56_no_pull_request(tmp_path: Path) -> None:
    made = case(tmp_path)
    one = made.land(pr=False)
    built = made.built()
    # A record's `merged` commit is the landing's id, and that is not used to join.
    made.record(kind="build", model=lv.OPUS, merged=built.landings[0].id, pr=[], build_of=[lv.ref("acme/shop", 1)], claude_session=S1)
    made.log(S1, models={lv.OPUS: (1, 900, 0, 0)}, pulls=[lv.ref("acme/shop", 1)])
    assert one["pr"] is None
    doc = close(made)
    assert rows(doc) == {} and why(doc) == {"no_pull_request": 1}


def test_c8_56_no_session(tmp_path: Path) -> None:
    made = case(tmp_path)
    one = made.land()
    made.record(kind="build", model=lv.OPUS, build_of=[lv.ref("acme/shop", one["pr"] + 50)])
    made.record(kind="build", model=lv.OPUS, build_of="unreadable", pr=None)
    made.log(S1, models={lv.OPUS: (1, 900, 0, 0)}, pulls=[lv.ref("acme/kit", one["pr"])])
    doc = close(made)
    assert rows(doc) == {} and why(doc) == {"no_session": 1}


def test_c8_56_several_build_of(tmp_path: Path) -> None:
    made = case(tmp_path)
    one, two = made.land(), made.land()
    made.record(kind="build", model=lv.OPUS, build_of=[lv.ref("acme/shop", one["pr"])], claude_session=S1)
    made.record(kind="build", model=lv.OPUS, build_of=[lv.ref("acme/shop", one["pr"])], claude_session=S2)
    # Neither has a session id: still two different sessions' records.
    made.record(kind="fix", model=lv.SONNET, build_of=[lv.ref("acme/shop", two["pr"])])
    made.record(kind="fix", model=lv.SONNET, build_of=[lv.ref("acme/shop", two["pr"])])
    doc = close(made)
    assert rows(doc) == {} and why(doc) == {"several_build_of": 2}


def test_c8_56_several_sessions(tmp_path: Path) -> None:
    made = case(tmp_path)
    one, two, three = made.land(), made.land(), made.land()
    made.log(S1, models={lv.OPUS: (1, 900, 0, 0)}, pulls=[lv.ref("acme/shop", one["pr"])])
    made.log(S2, models={lv.OPUS: (1, 900, 0, 0)}, pulls=[lv.ref("acme/shop", one["pr"])])
    made.record(kind="build", model=lv.OPUS, pr=[lv.ref("acme/shop", two["pr"])], claude_session=lv.sid(11))
    made.record(kind="review", model=lv.OPUS, pr=[lv.ref("acme/shop", two["pr"])], claude_session=lv.sid(12))
    made.record(kind="build", model=lv.OPUS, pr=[lv.ref("acme/shop", three["pr"])], claude_session=lv.sid(13))
    made.log(S3, models={lv.OPUS: (1, 900, 0, 0)}, pulls=[lv.ref("acme/shop", three["pr"])])
    doc = close(made)
    assert rows(doc) == {} and why(doc) == {"several_sessions": 3}


def test_c8_56_no_model(tmp_path: Path) -> None:
    made = case(tmp_path)
    prs = [made.land()["pr"] for _ in range(5)]
    made.record(kind="build", build_of=[lv.ref("acme/shop", prs[0])])  # no log, a blank model
    made.record(kind="build", model="unreadable", build_of=[lv.ref("acme/shop", prs[1])])  # no log, an unreadable model
    made.log(S1, pulls=[lv.ref("acme/shop", prs[2])])  # a log with no counted message and no record
    made.record(kind="build", pr=[lv.ref("acme/shop", prs[3])], claude_session=S2)  # a log with no counted message, a record with no model
    made.log(S2)
    made.record(kind="build", model="unreadable", build_of=[lv.ref("acme/shop", prs[4])], claude_session=lv.sid(404))  # the log is not in the file
    doc = close(made)
    assert rows(doc) == {} and why(doc) == {"no_model": 5}


def test_c8_56_the_first_reason_that_fits_wins(tmp_path: Path) -> None:
    made = case(tmp_path)
    one, two, three = made.land(), made.land(), made.land()
    # Two build_of records and a third session; none of them has a model: several_build_of, not several_sessions or no_model.
    made.record(kind="build", build_of=[lv.ref("acme/shop", one["pr"])])
    made.record(kind="build", build_of=[lv.ref("acme/shop", one["pr"])])
    made.log(S1, pulls=[lv.ref("acme/shop", one["pr"])])
    # Two sessions with no model and no build_of: several_sessions, not no_model.
    made.record(kind="build", pr=[lv.ref("acme/shop", two["pr"])])
    made.log(S2, pulls=[lv.ref("acme/shop", two["pr"])])
    # One build_of record with no model, beside another session that has one: build_of wins, so no_model.
    made.record(kind="build", build_of=[lv.ref("acme/shop", three["pr"])])
    made.log(S3, models={lv.OPUS: (1, 900, 0, 0)}, pulls=[lv.ref("acme/shop", three["pr"])])
    doc = close(made)
    assert rows(doc) == {}
    assert why(doc) == {"several_build_of": 1, "several_sessions": 1, "no_model": 1}


def test_c8_56_each_reason_once_in_one_document_and_the_row_counts_them(tmp_path: Path) -> None:
    made = case(tmp_path)
    made.land(pr=False)
    made.land()  # no session
    both, many, bare, fine = made.land(), made.land(), made.land(), made.land()
    for _ in range(2):
        made.record(kind="build", model=lv.OPUS, build_of=[lv.ref("acme/shop", both["pr"])])
        made.record(kind="build", model=lv.OPUS, pr=[lv.ref("acme/shop", many["pr"])])
    made.record(kind="build", build_of=[lv.ref("acme/shop", bare["pr"])])
    made.record(kind="build", model=lv.OPUS, build_of=[lv.ref("acme/shop", fine["pr"])])
    doc = close(made)
    assert rows(doc) == {("build", lv.OPUS): (1, 0)}
    assert lv.reasons(doc) == {"no_pull_request": 2, "no_session": 1, "several_build_of": 1, "several_sessions": 1, "no_model": 1}
    un = doc["unattributed"]
    assert tuple(sorted(un)) == lv.UNATTRIBUTED_KEYS
    assert (un["landings"], un["matured"], un["repaired_in_window"]) == (6, 5, 0)


# --- the task type ------------------------------------------------------------------------------------------------


def test_c8_56_a_missing_blank_or_unreadable_kind_is_the_one_task_type_unknown(tmp_path: Path) -> None:
    made = case(tmp_path)
    prs = [made.land()["pr"] for _ in range(4)]
    made.log(S1, models={lv.OPUS: (1, 900, 0, 0)}, pulls=[lv.ref("acme/shop", prs[0])])  # no record
    made.record(model=lv.OPUS, build_of=[lv.ref("acme/shop", prs[1])])  # a blank kind
    made.record(kind="unreadable", model=lv.OPUS, build_of=[lv.ref("acme/shop", prs[2])])  # an unreadable kind
    made.record(kind="build", model=lv.OPUS, build_of=[lv.ref("acme/shop", prs[3])])
    doc = close(made)
    assert rows(doc) == {("unknown", lv.OPUS): (2, 1), ("build", lv.OPUS): (1, 0)}
    assert [row["kind"] for row in doc["rows"]] == ["build", "unknown"]
    assert "unreadable" not in {row["kind"] for row in doc["rows"]}
    assert lv.row_of(doc, "unknown", lv.OPUS)["landings"] == 3


# --- which ref names a landing ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("repo, joins", [
    ("acme/shop", True), ("Acme/SHOP", True), ("shop", True),
    ("acme/kit", False), ("kit", False), ("other/shop", False), ("acme", False), ("acme/shop-2", False),
])
def test_c8_56_a_ref_names_a_landing_by_number_and_repo(tmp_path: Path, repo: str, joins: bool) -> None:
    made = case(tmp_path)
    one, two, three, four = made.land(), made.land(), made.land(), made.land()
    made.record(kind="build", model=lv.OPUS, build_of=[lv.ref(repo, one["pr"])])
    made.record(kind="build", model=lv.OPUS, pr=[lv.ref(repo, two["pr"])])
    if "/" in repo:  # a log's link always holds a slug
        made.log(S1, models={lv.OPUS: (1, 900, 0, 0)}, pulls=[lv.ref(repo, three["pr"])])
    made.record(kind="build", model=lv.OPUS, build_of=[lv.ref(repo, four["pr"] + 100)])  # the right repo, a number no landing has
    doc = close(made)
    logs = 1 if "/" in repo else 0
    if joins:
        assert rows(doc) == {("build", lv.OPUS): (2, 0), **({("unknown", lv.OPUS): (0, 1)} if logs else {})}
        assert why(doc) == {"no_session": 2 - logs}
    else:
        assert rows(doc) == {} and why(doc) == {"no_session": 4}


def test_c8_56_a_bare_name_ref_joins_the_document_s_owner_and_name(tmp_path: Path) -> None:
    made = case(tmp_path, repo="poisson-labs/repairs")
    one = made.land()
    made.record(kind="build", model=lv.OPUS, repo="repairs", build_of=[lv.ref("repairs", one["pr"])])
    doc = close(made)
    assert rows(doc) == {("build", lv.OPUS): (1, 0)} and doc["repo"] == "repairs"


def test_c8_56_a_session_may_build_several_landings(tmp_path: Path) -> None:
    made = case(tmp_path)
    prs = [made.land()["pr"] for _ in range(6)]
    made.record(kind="build", model=lv.OPUS, build_of=[lv.ref("shop", number) for number in prs[:4]], claude_session=S1)
    made.log(S2, models={lv.SONNET: (1, 900, 0, 0)}, pulls=[lv.ref("acme/shop", number) for number in prs[4:]])
    doc = close(made)
    assert rows(doc) == {("build", lv.OPUS): (4, 0), ("unknown", lv.SONNET): (0, 2)}


# --- who a repair is charged to ----------------------------------------------------------------------------------------


def test_c8_56_a_repair_is_charged_to_the_repaired_landing_s_build_session(tmp_path: Path) -> None:
    made = case(tmp_path)
    broken = made.land()
    made.land()
    made.land()
    repair = made.land(lv.BASE + lv.HOUR, repairs=[broken["pr"]])
    made.record(kind="build", model=lv.OPUS, build_of=[lv.ref("shop", number) for number in (1, 2, 3)])
    made.record(kind="build", model=lv.SONNET, build_of=[lv.ref("shop", repair["pr"])])
    doc = close(made)
    assert lv.counts(lv.row_of(doc, "build", lv.OPUS)) == (3, 3, 1)
    assert lv.counts(lv.row_of(doc, "build", lv.SONNET)) == (1, 1, 0), "the repairing session's model is not charged"
    assert lv.row_of(doc, "build", lv.OPUS)["rate"]["k"] == 1 and lv.row_of(doc, "build", lv.SONNET)["rate"]["k"] == 0


def test_c8_56_a_repair_by_a_session_of_another_task_type_is_charged_the_same_way(tmp_path: Path) -> None:
    made = case(tmp_path)
    broken = made.land()
    repair = made.land(lv.BASE + lv.HOUR, repairs=[broken["pr"]])
    again = made.land(lv.BASE + 2 * lv.HOUR, repairs=[repair["pr"]])
    made.log(S1, models={lv.HAIKU: (1, 900, 0, 0)}, pulls=[lv.ref("acme/shop", broken["pr"])])
    made.record(kind="fix", model=lv.OPUS, build_of=[lv.ref("shop", repair["pr"])])
    made.record(kind="fix", model=lv.SONNET, build_of=[lv.ref("shop", again["pr"])])
    doc = close(made)
    assert lv.counts(lv.row_of(doc, "unknown", lv.HAIKU)) == (1, 1, 1)
    assert lv.counts(lv.row_of(doc, "fix", lv.OPUS)) == (1, 1, 1)
    assert lv.counts(lv.row_of(doc, "fix", lv.SONNET)) == (1, 1, 0)


def test_c8_56_a_repair_of_an_unattributed_landing_is_charged_to_no_model(tmp_path: Path) -> None:
    made = case(tmp_path)
    broken = made.land()  # no session
    repair = made.land(lv.BASE + lv.HOUR, repairs=[broken["pr"]])
    made.record(kind="fix", model=lv.OPUS, build_of=[lv.ref("shop", repair["pr"])])
    doc = close(made)
    assert lv.counts(lv.row_of(doc, "fix", lv.OPUS)) == (1, 1, 0)
    assert (doc["unattributed"]["landings"], doc["unattributed"]["matured"], doc["unattributed"]["repaired_in_window"]) == (2, 1, 1)
