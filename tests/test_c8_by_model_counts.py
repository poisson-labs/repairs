"""`by-model` counts nothing itself: every row is the engine's `labeled` tally for the same
landings, links and grouping, and the unattributed row is the `(none)` group's (C8.76). Also
what the document holds when the landings document has no landing."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from poisson_graph import defects as d

import repairs_local as lv
import repairs_report as r


def same_as_engine(made: lv.Case, doc: dict[str, Any]) -> dict[str, Any]:
    """Hold every row and the unattributed row to the engine's tallies. Returns them."""
    tallies = made.engine()
    groups = {f"{row['kind']}/{row['model']}" for row in doc["rows"]}
    assert groups == set(tallies) - {"(none)"}
    for row in doc["rows"]:
        tally = tallies[f"{row['kind']}/{row['model']}"]
        assert lv.counts(row) == (tally.landings, tally.matured, tally.repaired_in_window), (row["kind"], row["model"])
        assert row["rate"] == r.tally_rate(tally)
    un = doc["unattributed"]
    if "(none)" in tallies:
        none = tallies["(none)"]
        assert (un["landings"], un["matured"], un["repaired_in_window"]) == (none.landings, none.matured, none.repaired_in_window)
    else:
        assert (un["landings"], un["matured"], un["repaired_in_window"]) == (0, 0, 0)
    assert sum(lv.reasons(doc).values()) == un["landings"]
    return tallies


def rich(tmp_path: Path, window: int = 30) -> lv.Case:
    made = lv.Case(tmp_path, window=window)
    made.group("build", lv.OPUS, 5, 23, late=4, young=3, young_repaired=2)
    made.group("build", lv.SONNET, 2, 17, late=1)
    made.group("tests", lv.OPUS, 0, 9, late=9)
    made.group("fix", lv.HAIKU, 6, 6, young=2)
    made.group("docs", lv.SONNET, 0, 0, young=4, young_repaired=4)
    made.group("unknown", lv.HAIKU, 1, 6, how="log")
    return made


def test_c8_76_each_row_equals_the_engine_s_labeled_tally(tmp_path: Path) -> None:
    made = rich(tmp_path)
    doc = made.by_model()
    tallies = same_as_engine(made, doc)
    # What the fixture was built to hold, so the comparison above is not of two empty things.
    assert lv.counts(lv.row_of(doc, "build", lv.OPUS)) == (26, 23, 5)
    assert lv.counts(lv.row_of(doc, "tests", lv.OPUS)) == (9, 9, 0)
    assert lv.counts(lv.row_of(doc, "fix", lv.HAIKU)) == (8, 6, 6)
    assert lv.counts(lv.row_of(doc, "docs", lv.SONNET)) == (4, 0, 0)
    assert tallies["build/claude-opus-5-5"].repaired == 5 + 4 + 2, "the engine saw the late repairs and the young ones too"
    for kind, model in made.rows:
        assert lv.counts(lv.row_of(doc, kind, model)) == tuple(made.rows[(kind, model)][key] for key in ("landings", "matured", "repaired_in_window"))


def test_c8_76_a_repair_that_came_after_the_window_is_not_counted(tmp_path: Path) -> None:
    made = lv.Case(tmp_path)
    made.group("build", lv.OPUS, 0, 10, late=7)
    made.group("build", lv.SONNET, 3, 10, late=7)
    doc = made.by_model()
    same_as_engine(made, doc)
    assert lv.counts(lv.row_of(doc, "build", lv.OPUS)) == (10, 10, 0)
    assert lv.counts(lv.row_of(doc, "build", lv.SONNET)) == (10, 10, 3)
    assert lv.row_of(doc, "build", lv.OPUS)["rate"] == r.rate(0, 10)


def test_c8_76_a_repaired_landing_too_young_to_count_is_not_counted(tmp_path: Path) -> None:
    made = lv.Case(tmp_path)
    made.group("build", lv.OPUS, 1, 5, young=6, young_repaired=6)
    doc = made.by_model()
    same_as_engine(made, doc)
    assert lv.counts(lv.row_of(doc, "build", lv.OPUS)) == (11, 5, 1)


@pytest.mark.parametrize("window", [1, 7, 30, 90])
def test_c8_76_the_window_is_the_one_given(tmp_path: Path, window: int) -> None:
    made = rich(tmp_path, window=window)
    same_as_engine(made, made.by_model())


def test_c8_76_the_window_decides_which_repairs_count(tmp_path: Path) -> None:
    # Three landings, each repaired 10 days later; the branch ends 100 days on.
    made = lv.Case(tmp_path)
    prs = [made.land()["pr"] for _ in range(3)]
    made.land(lv.BASE + 10 * lv.DAY, repairs=prs)
    made.land(lv.BASE + 100 * lv.DAY, pr=False)
    made.record(kind="build", model=lv.OPUS, build_of=[lv.ref("shop", number) for number in prs])
    for number in prs:
        made.groups[number] = f"build/{lv.OPUS}"
    for window, repaired in ((9, 0), (10, 3), (30, 3)):
        made.window = window
        doc = made.by_model()
        same_as_engine(made, doc)
        assert lv.counts(lv.row_of(doc, "build", lv.OPUS)) == (3, 3, repaired), window


def test_c8_76_only_labeled_links_are_counted(tmp_path: Path) -> None:
    made = lv.Case(tmp_path)
    first, second, third = made.land(), made.land(), made.land()
    made.land(lv.BASE + lv.HOUR, reverts=[0])  # a revert of the first landing: not a labeled repair
    made.known = {900: "issue", 901: "pull_unmerged", 902: "pull_merged"}
    made.land(lv.BASE + 2 * lv.HOUR, repairs=[second["pr"], 900, 901, 902, 903, ("other/tool", third["pr"])])
    made.land(lv.BASE + 40 * lv.DAY, pr=False)
    made.record(kind="build", model=lv.OPUS, build_of=[lv.ref("shop", one["pr"]) for one in (first, second, third)])
    for one in (first, second, third):
        made.groups[one["pr"]] = f"build/{lv.OPUS}"
    doc = made.by_model()
    tallies = same_as_engine(made, doc)
    assert lv.counts(lv.row_of(doc, "build", lv.OPUS)) == (3, 3, 1)
    assert tallies["(none)"].repairing == 1
    un = doc["unattributed"]
    assert (un["landings"], un["matured"], un["repaired_in_window"]) == (3, 2, 0)


def test_c8_76_with_no_unattributed_landing_the_row_is_all_zeros(tmp_path: Path) -> None:
    made = lv.Case(tmp_path)
    prs = [made.land()["pr"], made.land()["pr"], made.land(lv.BASE + 31 * lv.DAY)["pr"]]
    made.record(kind="build", model=lv.OPUS, build_of=[lv.ref("shop", number) for number in prs])
    for number in prs:
        made.groups[number] = f"build/{lv.OPUS}"
    doc = made.by_model()
    same_as_engine(made, doc)
    assert doc["unattributed"]["landings"] == doc["unattributed"]["matured"] == doc["unattributed"]["repaired_in_window"] == 0
    assert set(lv.reasons(doc).values()) == {0}
    assert lv.counts(lv.row_of(doc, "build", lv.OPUS)) == (3, 2, 0)


def test_c8_76_with_none_attributed_there_is_no_row_and_the_unattributed_counts(tmp_path: Path) -> None:
    made = lv.Case(tmp_path)
    one = made.land()
    made.land(lv.BASE + lv.HOUR, repairs=[one["pr"]])
    made.land(lv.BASE + 31 * lv.DAY, pr=False)
    doc = made.by_model()
    same_as_engine(made, doc)
    assert doc["rows"] == [] and doc["comparisons"] == []
    un = doc["unattributed"]
    assert (un["landings"], un["matured"], un["repaired_in_window"]) == (3, 2, 1)
    assert lv.reasons(doc) == {"no_pull_request": 1, "no_session": 2, "several_build_of": 0, "several_sessions": 0, "no_model": 0}
    text = made.table()
    assert text.startswith(lv.FIRST) and lv.SECOND not in text


# --- what is asked of the engine -------------------------------------------------------------------------------


def test_c8_76_the_engine_is_called_as_stated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    made = lv.Case(tmp_path, window=14)
    # The branch's times step back: the head is not the latest landing.
    one, two = made.land(), made.land(lv.BASE + lv.HOUR)
    late = made.land(lv.BASE + 20 * lv.DAY, repairs=[one["pr"], 500])
    made.land(lv.BASE + 20 * lv.DAY - 3 * lv.HOUR, pr=False)
    made.known = {500: "issue"}
    made.record(kind="build", model=lv.OPUS, build_of=[lv.ref("shop", one["pr"]), lv.ref("shop", two["pr"])])
    made.record(kind="fix", model=lv.SONNET, build_of=[lv.ref("shop", late["pr"])])
    built = made.built()
    seen: dict[str, list[Any]] = {"from_json": [], "link": [], "tally": []}
    reals = {name: getattr(d, name) for name in seen}

    def watch(name: str) -> None:
        def watched(*args: Any, **more: Any) -> Any:
            seen[name].append((args, more))
            return reals[name](*args, **more)

        monkeypatch.setattr(d, name, watched)

    for name in seen:
        watch(name)
    lv.forget_local_modules()
    try:
        doc = made.by_model()
    finally:
        monkeypatch.undo()
        lv.forget_local_modules()
    assert len(seen["from_json"]) == 1 and len(seen["link"]) == 1 and len(seen["tally"]) == 1
    (landings, *rest), more = seen["link"][0]
    assert rest == [] and tuple(landings) == built.landings
    assert dict(more["known"]) == {500: "issue"} and tuple(more["confirmed"]) == () and more["inferred"] is False
    assert more["window_days"] == 14
    (landings, *rest), more = seen["tally"][0]
    assert rest == [] and tuple(landings) == built.landings
    assert more["window_days"] == 14
    assert more["as_of"] == lv.BASE + 20 * lv.DAY, "as_of is the latest landing time, not the head's"
    by = {key: tuple(names) for key, names in dict(more["by"]).items()}
    ids = [one.id for one in built.landings]
    assert by == {ids[0]: (f"build/{lv.OPUS}",), ids[1]: (f"build/{lv.OPUS}",), ids[2]: (f"fix/{lv.SONNET}",)}
    assert doc["as_of"] == r.stamp(lv.BASE + 20 * lv.DAY) and doc["head"] == ids[3]
    assert lv.counts(lv.row_of(doc, "build", lv.OPUS)) == (2, 2, 0), "the repair came 20 days on, after the 14-day window"


def test_c8_76_as_of_is_the_latest_landing_time_when_the_head_is_earlier(tmp_path: Path) -> None:
    made = lv.Case(tmp_path)
    prs = [made.land()["pr"], made.land(lv.BASE + 30 * lv.DAY)["pr"], made.land(lv.BASE + 30 * lv.DAY - 5 * lv.HOUR)["pr"]]
    made.record(kind="build", model=lv.OPUS, build_of=[lv.ref("shop", number) for number in prs])
    for number in prs:
        made.groups[number] = f"build/{lv.OPUS}"
    doc = made.by_model()
    same_as_engine(made, doc)
    assert doc["as_of"] == r.stamp(lv.BASE + 30 * lv.DAY)
    assert lv.counts(lv.row_of(doc, "build", lv.OPUS)) == (3, 1, 0), "the first landing is exactly 30 days old at as_of"


# --- a landings document with no landing --------------------------------------------------------------------------


def test_c8_76_with_no_landing_head_and_as_of_are_null_and_every_key_is_still_written(tmp_path: Path) -> None:
    made = lv.Case(tmp_path)
    made.record(kind="build", model=lv.OPUS, build_of=[lv.ref("shop", 1)])
    made.log(lv.sid(1), models={lv.OPUS: (1, 2, 3, 4)}, pulls=[lv.ref("acme/shop", 1)])
    assert made.built().head is None
    doc = made.by_model()
    assert tuple(sorted(doc)) == lv.BY_MODEL_KEYS
    assert doc["head"] is None and doc["as_of"] is None
    assert doc["rows"] == [] and doc["comparisons"] == []
    assert tuple(sorted(doc["unattributed"])) == lv.UNATTRIBUTED_KEYS
    assert (doc["unattributed"]["landings"], doc["unattributed"]["matured"], doc["unattributed"]["repaired_in_window"]) == (0, 0, 0)
    assert set(lv.reasons(doc).values()) == {0}
    assert (doc["schema"], doc["repo"], doc["branch"], doc["window_days"]) == (lv.BY_MODEL_SCHEMA, "shop", "main", 30)
    assert set(doc["versions"]) == {"poisson-repairs", "poisson-graph", "poisson-prove"}
    assert made.table().startswith(lv.FIRST)


def test_c8_76_head_and_as_of_are_null_only_then(tmp_path: Path) -> None:
    made = lv.Case(tmp_path)
    made.land(pr=False)  # one landing, attributed to nobody
    doc = made.by_model()
    assert doc["head"] == made.built().head and doc["as_of"] == r.stamp(lv.BASE)
    assert doc["rows"] == [] and doc["unattributed"]["landings"] == 1
