"""The number of a results line's format may have any count of digits: a later one is refused as a line
of a newer version, and what is no number of a format as no result line."""

from __future__ import annotations

from typing import Any

import pytest

import repairs_dashboard as db
import repairs_report as r

LINE = "line {n} of the results file is not a result line this version reads."


def given() -> Any:
    return r.inputs([r.landing(n, r.BASE + n * r.DAY, pr=n + 1) for n in range(3)])


def reason(earlier: bytes) -> tuple[str, str]:
    with pytest.raises(r.rp().ReportError) as caught:
        r.run(given(), earlier=earlier)
    return caught.value.reason, str(caught.value)


@pytest.mark.parametrize("digits", ["2", "10", "11", "9" * 5000])
def test_a_later_format_is_told_by_its_number_however_long(digits: str) -> None:
    data = db.dumps({"schema": f"poisson-repairs.result/{digits}"}).encode("ascii") + b"\n"
    got = reason(data)
    assert got[0] == "newer_results" and got == reason(b'{"schema": "poisson-repairs.result/2"}\n')
    assert db.refusal(lambda: db.load(data))[0] == db.refusal(lambda: db.load(b'{"schema": "poisson-repairs.result/2"}\n'))[0]


@pytest.mark.parametrize("digits", ["0", "01", "0" * 5000 + "2", "1.0", "-1", ""])
def test_what_is_no_format_s_number_is_no_result_line(digits: str) -> None:
    assert reason(db.dumps({"schema": f"poisson-repairs.result/{digits}"}).encode("ascii") + b"\n") == ("results", LINE.format(n=1))
