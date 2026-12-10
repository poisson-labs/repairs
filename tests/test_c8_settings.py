"""The settings file and the periods it declares (C8.94)."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

import repairs_report as r

UTC = dt.timezone.utc


def load(text: Any) -> Any:
    return r.rp().load_settings(text)


def refused(text: Any) -> str:
    rp = r.rp()
    with pytest.raises(rp.ReportError) as caught:
        rp.load_settings(text)
    assert caught.value.reason == "config"
    assert caught.value.reason in rp.REPORT_REASONS
    said = str(caught.value)
    assert said.strip() != "" and "\n" not in said
    return said


def changes(*rows: str) -> str:
    return "".join(f"[[process_change]]\n{row}\n" for row in rows)


ONE = 'name = "review at merge"\nat = 2026-12-10T00:00:00Z'


def test_c8_94_no_file_gives_the_defaults_and_one_period() -> None:
    rp = r.rp()
    got = load(None)
    assert got == rp.Settings(window_days=30, min_lines=1, process_changes=())
    assert (rp.DEFAULT_WINDOW_DAYS, rp.DEFAULT_MIN_LINES) == (30, 1)
    assert load("") == got and load(b"") == got
    assert load('[paths]\nignore = ["vendor/**"]\n') == got


def test_c8_94_a_file_with_every_setting() -> None:
    text = '[report]\nwindow_days = 30\nmin_lines = 1\n\n[[process_change]]\nname = "review at merge"\nat = 2026-12-10T00:00:00Z\n'
    rp = r.rp()
    want = rp.Settings(window_days=30, min_lines=1, process_changes=(rp.ProcessChange(name="review at merge", at=dt.datetime(2026, 12, 10, tzinfo=UTC)),))
    assert load(text) == want
    assert load(text.encode("utf-8")) == want
    assert isinstance(load(text).process_changes, tuple)


@pytest.mark.parametrize(("text", "window", "lines"), [
    ("[report]\nwindow_days = 45\n", 45, 1),
    ("[report]\nmin_lines = 3\n", 30, 3),
    ("[report]\nwindow_days = 1\nmin_lines = 1000000\n", 1, 1_000_000),
    ("[report]\nwindow_days = 3650\n", 3650, 1),
    ("[report]\n", 30, 1),
])
def test_c8_94_the_window_and_min_lines_are_read(text: str, window: int, lines: int) -> None:
    got = load(text)
    assert (got.window_days, got.min_lines, got.process_changes) == (window, lines, ())
    assert type(got.window_days) is int and type(got.min_lines) is int


@pytest.mark.parametrize("text", [
    "[report]\nwindow_days = 0\n",
    "[report]\nwindow_days = true\n",
    '[report]\nwindow_days = "30"\n',
    "[report]\nwindow_days = -1\n",
    "[report]\nwindow_days = 3651\n",
    "[report]\nwindow_days = 30.0\n",
    "[report]\nmin_lines = 0\n",
    "[report]\nmin_lines = false\n",
    "[report]\nmin_lines = 1000001\n",
    '[report]\nmin_lines = "1"\n',
    "[report]\nwindow = 30\n",
    "[report]\nwindow_days = 30\ninferred = true\n",
    "report = 30\n",
    'report = "30"\n',
    "[[report]]\nwindow_days = 30\n",
])
def test_c8_94_a_report_table_that_breaks_the_rule_is_refused(text: str) -> None:
    refused(text)


@pytest.mark.parametrize("row", [
    'name = "review at merge"',
    "at = 2026-12-10T00:00:00Z",
    'name = "review at merge"\nat = 2026-12-10T00:00:00',
    'name = "review at merge"\nat = 2026-12-10',
    'name = "review at merge"\nat = "2026-12-10T00:00:00Z"',
    'name = "review at merge"\nat = 1796860800',
    'name = "review at merge"\nat = 00:00:00',
    'name = ""\nat = 2026-12-10T00:00:00Z',
    'name = "baseline"\nat = 2026-12-10T00:00:00Z',
    'name = "review at merge "\nat = 2026-12-10T00:00:00Z',
    'name = " review at merge"\nat = 2026-12-10T00:00:00Z',
    'name = "review\\tat merge"\nat = 2026-12-10T00:00:00Z',
    'name = "review\\nat merge"\nat = 2026-12-10T00:00:00Z',
    'name = 7\nat = 2026-12-10T00:00:00Z',
    f'name = "{"n" * 81}"\nat = 2026-12-10T00:00:00Z',
    ONE + '\nnote = "why"',
    ONE + "\nwindow_days = 30",
])
def test_c8_94_a_process_change_that_breaks_the_rule_is_refused(row: str) -> None:
    refused(changes(row))


def test_c8_94_a_name_used_twice_is_refused() -> None:
    refused(changes(ONE, 'name = "review at merge"\nat = 2026-12-11T00:00:00Z'))


@pytest.mark.parametrize("second", ["2026-12-10T00:00:00Z", "2026-12-09T23:59:59Z", "2026-12-10T08:59:59+09:00", "2026-12-10T09:00:00+09:00", "2025-01-01T00:00:00Z"])
def test_c8_94_an_at_equal_to_or_before_the_one_above_is_refused(second: str) -> None:
    refused(changes(ONE, f'name = "pairing"\nat = {second}'))


@pytest.mark.parametrize("text", ["process_change = 3\n", '[process_change]\nname = "review at merge"\nat = 2026-12-10T00:00:00Z\n', 'process_change = ["review at merge"]\n'])
def test_c8_94_process_change_that_is_not_an_array_of_tables_is_refused(text: str) -> None:
    refused(text)


def many(count: int) -> str:
    start = dt.datetime(2026, 1, 1, tzinfo=UTC)
    return changes(*(f'name = "change {n}"\nat = {r.stamp(start + n * r.DAY)}' for n in range(count)))


def test_c8_94_fifty_changes_are_read_and_fifty_one_refused() -> None:
    got = load(many(50))
    assert [one.name for one in got.process_changes] == [f"change {n}" for n in range(50)]
    refused(many(51))


def test_c8_94_other_tables_are_passed_over() -> None:
    text = (
        '[paths]\nignore = ["vendor/**"]\ntests_ci = ["checks/**"]\n\n[releases]\npattern = "v*"\n\n[something_else]\nkey = 1\n\n'
        '[[another]]\nname = "baseline"\n\n[report]\nwindow_days = 45\n\n' + changes(ONE)
    )
    got = load(text)
    assert got.window_days == 45 and [one.name for one in got.process_changes] == ["review at merge"]


@pytest.mark.parametrize("name", ["review at merge", "a", "n" * 80, "two  spaces", "revisión al fusionar", "p1", "(none)", "all", "Baseline"])
def test_c8_94_a_name_is_taken_as_written(name: str) -> None:
    got = load(changes(f'name = "{name}"\nat = 2026-12-10T00:00:00Z'))
    assert [one.name for one in got.process_changes] == [name]


def test_c8_94_an_at_with_an_offset_is_converted_to_utc() -> None:
    got = load(changes('name = "review at merge"\nat = 2026-12-10T09:00:00+09:00', 'name = "pairing"\nat = 2026-12-10T00:00:01-05:00'))
    first, second = got.process_changes
    assert first.at == dt.datetime(2026, 12, 10, tzinfo=UTC) and first.at.utcoffset() == dt.timedelta(0)
    assert second.at == dt.datetime(2026, 12, 10, 5, 0, 1, tzinfo=UTC) and second.at.utcoffset() == dt.timedelta(0)


def test_c8_94_an_offset_at_is_written_to_the_document_in_utc() -> None:
    chosen = load('[report]\nwindow_days = 45\n' + changes('name = "review at merge"\nat = 2024-03-02T09:00:00+09:00'))
    built = [r.landing(0, r.BASE, pr=1), r.landing(1, r.BASE + 2 * r.DAY, pr=2), r.landing(2, r.BASE + 60 * r.DAY, pr=3)]
    given = r.inputs(built)
    given = r.rp().Inputs(collected=given.collected, settings=chosen, confirmed=(), suggestions=())
    made = r.run(given)
    doc = r.document(made)
    assert doc["window_days"] == 45 and doc["min_lines"] == 1
    assert doc["comparisons"][0]["at"] == "2024-03-02T00:00:00Z"
    assert doc["periods"][1]["from"] == "2024-03-02T00:00:00Z" and doc["periods"][0]["to"] == "2024-03-02T00:00:00Z"
    assert "+09:00" not in made.line and "T09:00:00" not in made.line
    assert "2024-03-02T00:00:00Z" in r.block(r.rp().render(made), "Periods")


# --- periods ------------------------------------------------------------------------------------------


def test_c8_94_periods_are_baseline_then_each_change_in_file_order() -> None:
    doc = r.result(r.periods_case([(1, 5), (2, 6), (0, 7), (3, 8)]))
    names = r.period_names(4)
    starts = [None, *(r.stamp(r.BASE + n * r.DAY) for n in (1, 2, 3))]
    assert [tuple(sorted(period)) for period in doc["periods"]] == [("from", "name", "rate", "to")] * 4
    assert [period["name"] for period in doc["periods"]] == names
    assert [period["from"] for period in doc["periods"]] == starts
    assert [period["to"] for period in doc["periods"]] == [*starts[1:], None]
    assert [period["rate"] for period in doc["periods"]] == [r.rate(1, 5), r.rate(2, 6), r.rate(0, 7), r.rate(3, 8)]
    assert [(item["before"], item["after"], item["at"]) for item in doc["comparisons"]] == [
        (names[0], names[1], starts[1]), (names[1], names[2], starts[2]), (names[2], names[3], starts[3]),
    ]


def test_c8_94_with_no_change_there_is_one_period_and_no_comparison() -> None:
    built = [r.landing(n, r.BASE + n * r.HOUR, pr=n + 1) for n in range(5)]
    built.append(r.landing(5, r.BASE + r.DAY, pr=6, repairs=[1, 2]))
    built.append(r.landing(6, r.BASE + 40 * r.DAY, pr=7))
    given = r.inputs(built)
    doc = r.result(given)
    assert doc["periods"] == [{"name": "baseline", "from": None, "to": None, "rate": r.rate(2, 6)}]
    assert doc["comparisons"] == []
    assert doc["periods"][0]["rate"] == doc["labeled"]["rate"]
    assert "Periods" not in r.blocks(r.plain(given))


def boundary() -> Any:
    at = r.BASE + r.DAY
    built = [
        r.landing(0, r.BASE, pr=1),
        r.landing(1, at, pr=2),
        r.landing(2, at + r.HOUR, pr=3, repairs=[2]),
        r.landing(3, r.BASE + 40 * r.DAY, pr=4),
    ]
    return r.inputs(built, changes=[r.change("review at merge", at)])


def test_c8_94_a_landing_at_exactly_a_changes_at_is_in_the_period_the_change_opens() -> None:
    doc = r.result(boundary())
    assert [period["rate"] for period in doc["periods"]] == [r.rate(0, 1), r.rate(1, 2)]


def test_c8_94_a_landing_one_second_before_a_changes_at_is_in_the_period_before() -> None:
    at = r.BASE + r.DAY
    built = [
        r.landing(0, r.BASE, pr=1),
        r.landing(1, at - dt.timedelta(seconds=1), pr=2),
        r.landing(2, at + r.HOUR, pr=3, repairs=[2]),
        r.landing(3, r.BASE + 40 * r.DAY, pr=4),
    ]
    doc = r.result(r.inputs(built, changes=[r.change("review at merge", at)]))
    assert [period["rate"] for period in doc["periods"]] == [r.rate(1, 2), r.rate(0, 1)]


def test_c8_94_a_repair_from_the_next_period_counts_in_the_repaired_landings_period() -> None:
    built = [
        r.landing(0, r.BASE, pr=1),
        r.landing(1, r.BASE + 2 * r.DAY, pr=2, repairs=[1]),
        r.landing(2, r.BASE + 40 * r.DAY, pr=3),
    ]
    doc = r.result(r.inputs(built, changes=[r.change("review at merge", r.BASE + r.DAY)]))
    assert [period["rate"] for period in doc["periods"]] == [r.rate(1, 1), r.rate(0, 1)]
    doc = r.result(r.periods_case([(6, 6), (0, 4), (4, 4)]))
    assert [period["rate"] for period in doc["periods"]] == [r.rate(6, 6), r.rate(0, 4), r.rate(4, 4)]


def test_c8_94_membership_is_by_the_landings_time_not_its_place() -> None:
    # A landing whose clock is an hour behind the one before it: by time it is before the change.
    at = r.BASE + r.DAY
    built = [
        r.landing(0, at + r.HOUR, pr=1),
        r.landing(1, at - r.HOUR, pr=2),
        r.landing(2, at + 2 * r.HOUR, pr=3, repairs=[2]),
        r.landing(3, r.BASE + 40 * r.DAY, pr=4),
    ]
    doc = r.result(r.inputs(built, changes=[r.change("review at merge", at)]))
    assert [period["rate"] for period in doc["periods"]] == [r.rate(1, 1), r.rate(0, 2)]


@pytest.mark.parametrize("names", [["p2", "p1", "p0"], ["(none)", "all", "labeled"], ["a b", "a  b", "b a"], ["revisión", "レビュー", "x" * 80]])
def test_c8_94_a_changes_own_name_never_reaches_the_engine(names: list[str]) -> None:
    counts = [(1, 5), (2, 6), (0, 7), (3, 8)]
    given = r.periods_case(counts)
    renamed = [r.change(name, old.at) for name, old in zip(names, given.settings.process_changes)]
    given = r.rp().Inputs(collected=given.collected, settings=r.settings(changes=renamed), confirmed=(), suggestions=())
    made = r.run(given)
    doc = r.document(made)
    assert [period["name"] for period in doc["periods"]] == ["baseline", *names]
    assert [period["rate"] for period in doc["periods"]] == [r.rate(k, n) for k, n in counts]
    assert [(item["before"], item["after"]) for item in doc["comparisons"]] == list(zip(["baseline", *names], names))
    periods = r.block(r.rp().render(made), "Periods")
    for name in names:
        assert name in periods
