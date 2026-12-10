"""`as_of` is the latest landing time on the branch and never the clock (C8.50)."""

from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

import repairs_action as a
import repairs_report as r
import repairs_world as w
hub = a.hub  # the stand-in GitHub, as a fixture

#: Replaces every way of asking the time of day. `_now()` gives the answer, or raises.
CLOCK = '''
import datetime as _dt, time as _time
_real_datetime, _real_date = _dt.datetime, _dt.date
class _Same(type):
    def __instancecheck__(cls, value):
        return isinstance(value, cls._real)
    def __subclasscheck__(cls, other):
        return issubclass(other, cls._real)
class _Datetime(_real_datetime, metaclass=_Same):
    _real = _real_datetime
    @classmethod
    def now(cls, tz=None):
        return _real_datetime.fromtimestamp(_now(), tz)
    @classmethod
    def utcnow(cls):
        return _real_datetime.fromtimestamp(_now(), _dt.timezone.utc).replace(tzinfo=None)
    @classmethod
    def today(cls):
        return _real_datetime.fromtimestamp(_now())
class _Date(_real_date, metaclass=_Same):
    _real = _real_date
    @classmethod
    def today(cls):
        return _real_datetime.fromtimestamp(_now()).date()
_real_gmtime, _real_localtime, _real_strftime = _time.gmtime, _time.localtime, _time.strftime
def _gmtime(seconds=None):
    return _real_gmtime(_now() if seconds is None else seconds)
def _localtime(seconds=None):
    return _real_localtime(_now() if seconds is None else seconds)
def _strftime(form, moment=None):
    return _real_strftime(form, _real_localtime(_now()) if moment is None else moment)
_FAKES = {
    (_dt, "datetime"): _Datetime, (_dt, "date"): _Date,
    (_time, "time"): lambda: float(_now()), (_time, "time_ns"): lambda: int(_now() * 1_000_000_000),
    (_time, "gmtime"): _gmtime, (_time, "localtime"): _localtime, (_time, "strftime"): _strftime,
}
'''
#: In a fresh interpreter: the `time` module's time of day is the one the environment gives.
#: The `datetime` classes are left as they are there, because a compiled module that is loaded
#: after they are replaced does not start, and the settings reader takes a time only as the
#: class itself. The calls of `report` made in this process replace them too.
FAKED_DAY = CLOCK + '''
import os as _os
def _now():
    return float(_os.environ["REPAIRS_TEST_NOW"])
for (_module, _name), _fake in _FAKES.items():
    if _module is _time:
        setattr(_module, _name, _fake)
'''
DAYS = {"the first day": dt.datetime(2025, 1, 2, 3, 4, 5, tzinfo=dt.timezone.utc), "years later": dt.datetime(2031, 6, 15, 22, 0, 0, tzinfo=dt.timezone.utc)}


class ClockRead(AssertionError):
    pass


def no_clock(patch: pytest.MonkeyPatch) -> None:
    """Every way of asking the time of day raises."""
    scope: dict[str, Any] = {}

    def refuse() -> float:
        raise ClockRead("the clock was read")

    exec(CLOCK, scope)  # noqa: S102  (the test's own text)
    scope["_now"] = refuse
    for (module, name), fake in scope["_FAKES"].items():
        patch.setattr(module, name, fake)
    for name in ("monotonic", "monotonic_ns", "perf_counter", "perf_counter_ns", "process_time", "process_time_ns"):
        patch.setattr(time, name, lambda *args: refuse())


# --- U --------------------------------------------------------------------------------------------------


def test_c8_50_the_patch_does_stop_each_way_of_reading_the_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    # The control: under the patch each of these raises, and a time that is given is still read.
    with monkeypatch.context() as patch:
        no_clock(patch)
        asks = (
            time.time, time.time_ns, time.gmtime, time.localtime, time.monotonic, time.perf_counter, lambda: time.strftime("%Y"),
            dt.datetime.now, lambda: dt.datetime.now(dt.timezone.utc), dt.datetime.utcnow, dt.datetime.today, dt.date.today,
        )
        for ask in asks:
            with pytest.raises(ClockRead):
                ask()
        made = dt.datetime(2024, 3, 1, tzinfo=dt.timezone.utc)
        assert isinstance(r.BASE, dt.datetime) and isinstance(made, dt.datetime) and made == r.BASE
        assert dt.datetime.fromtimestamp(0, dt.timezone.utc).year == 1970 and time.gmtime(0).tm_year == 1970
        assert dt.datetime.fromisoformat("2024-03-01T00:00:00+00:00") == r.BASE
    assert dt.datetime.now(dt.timezone.utc).year >= 2025


CASES = {
    "mixed": lambda: (r.mixed_case(), False, ""),
    "mixed, inference on, earlier lines": lambda: (r.mixed_case(), True, a.made_line(head="c0ffee" + "0" * 34, as_of="2024-03-01T00:00:00Z").decode()),
    "offline": lambda: (r.offline(r.mixed_case()), False, None),
    "young": lambda: (r.young_case(changes=[r.change("review at merge", r.BASE + r.DAY)]), False, ""),
    "periods": lambda: (r.periods_case([(2, 10), (1, 8)]), False, ""),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_c8_50_report_returns_with_every_clock_call_patched_to_raise(monkeypatch: pytest.MonkeyPatch, case: str) -> None:
    given, inferred, earlier = CASES[case]()
    rp = r.rp()
    first = rp.report(given, inferred=inferred, earlier=earlier)
    text = rp.render(first)
    with monkeypatch.context() as patch:
        no_clock(patch)
        again = rp.report(given, inferred=inferred, earlier=earlier)
        plain = rp.render(again)
    assert again.line == first.line and plain == text
    assert json.loads(again.line)["as_of"] == r.stamp(max(one.at for one in given.collected.document.landings))


def test_c8_50_as_of_is_the_latest_landing_time_when_the_head_is_23_hours_earlier() -> None:
    landings = [r.landing(0, r.BASE, pr=1), r.landing(1, r.BASE + 2 * r.DAY, pr=2, repairs=[1]), r.landing(2, r.BASE + 2 * r.DAY - 23 * r.HOUR, pr=3)]
    doc = r.result(r.inputs(landings, changes=[r.change("review at merge", r.BASE + r.DAY)]), earlier="")
    assert doc["head"] == r.ident(2)
    assert doc["as_of"] == "2024-03-03T00:00:00Z" != r.stamp(landings[2].at)
    assert doc["comparisons"][0]["first_seen"] == "2024-03-03T00:00:00Z"


def test_c8_50_as_of_does_not_move_with_the_day_the_call_is_made(monkeypatch: pytest.MonkeyPatch) -> None:
    given = r.mixed_case()
    lines = []
    for day in DAYS.values():
        with monkeypatch.context() as patch:
            scope: dict[str, Any] = {}
            exec(CLOCK, scope)  # noqa: S102
            scope["_now"] = day.timestamp
            for (module, name), fake in scope["_FAKES"].items():
                patch.setattr(module, name, fake)
            assert dt.datetime.now(dt.timezone.utc) == day
            lines.append(r.rp().report(given, inferred=True, earlier="").line)
    assert lines[0] == lines[1] and json.loads(lines[0])["as_of"] == "2024-04-11T00:00:00Z"


# --- G --------------------------------------------------------------------------------------------------


def stepped(tmp_path: Path) -> tuple[w.Repo, a.Origin]:
    """The town with one more landing at its head, dated 23 hours before the landing under it."""
    repo, origin = a.world(tmp_path, files_at={0: {".poisson/repairs.toml": a.PROCESS}})
    repo.commit("Add the ledger", {"src/ledger.py": w.lines("ledger", 3)}, at=w.T0 + 50 * w.DAY - 23 * w.HOUR)
    repo.ids = repo.first_parent()  # type: ignore[attr-defined]
    return repo, origin


def serve_stepped(found: Any, repo: w.Repo) -> None:
    a.serve(found, repo.ids[:6])  # type: ignore[attr-defined]


def test_c8_50_on_a_branch_whose_head_is_23_hours_before_the_landing_under_it_as_of_is_the_later_time(tmp_path: Path, hub: Any) -> None:
    repo, origin = stepped(tmp_path)
    serve_stepped(hub, repo)
    head, under = repo.ids[6], repo.ids[5]
    assert repo.time_of(head) == repo.time_of(under) - dt.timedelta(hours=23)
    later = r.stamp(repo.time_of(under))
    offline = r.json_line(r.cli("report", "--offline", "--json", cwd=repo.root))
    assert offline["head"] == head and offline["as_of"] == later != r.stamp(repo.time_of(head))
    assert a.report_json(repo, hub)["as_of"] == later
    target = tmp_path / "results.jsonl"
    a.appended(a.append(repo, hub, "--to", f"file:{target}"))
    (line,) = a.rows(target.read_bytes())
    assert line["head"] == head and line["as_of"] == later
    assert line["comparisons"][0]["first_seen"] == later
    # The branch target's commit is dated by it too.
    a.appended(a.append(repo, hub))
    tip = origin.tip()
    assert tip is not None
    assert origin.git("log", "-1", "--format=%at %ct", tip) == f"{w.T0 + 50 * w.DAY} {w.T0 + 50 * w.DAY}"


def on_day(day: dt.datetime, repo: w.Repo, found: Any, tmp_path: Path, *args: Any) -> w.Done:
    done, _ = w.fresh_command(*args, cwd=repo.root, report=tmp_path / "seen.json", preamble=FAKED_DAY, env={**a.env_for(found), "REPAIRS_TEST_NOW": repr(day.timestamp())})
    return done


def test_c8_50_the_faked_day_is_the_day_a_fresh_interpreter_sees() -> None:
    # The control for the runs below.
    code = FAKED_DAY + "import time, json\nprint(json.dumps([time.time(), time.time_ns() // 10**9, time.gmtime().tm_year, time.strftime('%Y', time.gmtime())]))\n"
    for day in DAYS.values():
        done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, check=False, env={**w.os.environ, "REPAIRS_TEST_NOW": repr(day.timestamp())})
        assert done.returncode == 0, done.stderr
        assert json.loads(done.stdout) == [day.timestamp(), int(day.timestamp()), day.year, str(day.year)]


def test_c8_50_two_runs_at_one_head_on_different_days_write_the_same_line_byte_for_byte(tmp_path: Path, hub: Any) -> None:
    repo, origin = stepped(tmp_path)
    serve_stepped(hub, repo)
    written, printed, offline = [], [], []
    for number, day in enumerate(DAYS.values()):
        target = tmp_path / f"results-{number}.jsonl"
        a.appended(on_day(day, repo, hub, tmp_path, "append", "--to", f"file:{target}"))
        written.append(target.read_bytes())
        empty = tmp_path / "empty.jsonl"
        empty.write_bytes(b"")
        done = on_day(day, repo, hub, tmp_path, "report", "--json", "--results", empty)
        assert done.code == 0, done.err
        printed.append(done.raw_out)
        done = on_day(day, repo, hub, tmp_path, "report", "--offline", "--json")
        assert done.code == 0, done.err
        offline.append(done.raw_out)
    assert written[0] == written[1] and len(a.rows(written[0])) == 1
    assert printed[0] == printed[1] == written[0]
    assert offline[0] == offline[1]
    assert a.rows(written[0])[0]["as_of"] == r.stamp(repo.time_of(repo.ids[5]))
    for day in DAYS.values():
        assert str(day.year).encode() not in written[0]


def test_c8_50_two_runs_on_different_days_push_the_same_commit(tmp_path: Path, hub: Any) -> None:
    tips, files = [], []
    for number, day in enumerate(DAYS.values()):
        repo, origin = stepped(tmp_path / f"world-{number}")
        serve_stepped(hub, repo)
        a.appended(on_day(day, repo, hub, tmp_path, "append"))
        tips.append(origin.tip())
        files.append(origin.file())
    assert tips[0] is not None and tips[0] == tips[1] and files[0] == files[1]

