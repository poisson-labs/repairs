"""Every rate is Prove's Wilson interval on the same counts, and a branch with no matured landing
has no rate at all (C8.36, C8.40)."""

from __future__ import annotations

from typing import Any

import pytest

import repairs_report as r


def rates_in(value: Any) -> list[dict[str, Any]]:
    """Every rate written anywhere in a document: an object with a rate's seven keys."""
    if isinstance(value, dict):
        own = [value] if tuple(sorted(value)) == r.RATE_KEYS else []
        return own + [found for item in value.values() for found in rates_in(item)]
    if isinstance(value, list):
        return [found for item in value for found in rates_in(item)]
    return []


def test_c8_36_every_rate_in_the_document_is_proves_wilson_interval_to_the_last_digit() -> None:
    doc = r.result(r.mixed_case(), inferred=True)
    found = rates_in(doc)
    # labeled, revert, confirmed; the inferred low and high; two periods; three classes and three
    # node groups, each with a labeled, a revert and a confirmed rate.
    assert len(found) == 3 + 2 + 2 + 9 + 9
    s = r.stats()
    for rate in found:
        k, n = rate["k"], rate["n"]
        assert type(k) is int and type(n) is int and 0 <= k <= n and n > 0
        want = s.wilson(k, n, level=s.WILSON_LEVEL)
        assert (rate["lo"], rate["hi"], rate["level"], rate["method"]) == (want.lo, want.hi, want.level, want.method)
        assert rate["share"] == k / n
        assert rate["method"] == "wilson" and rate["level"] == s.WILSON_LEVEL
    assert any(rate["k"] == 0 for rate in found), "the branch has a rate with no repair"
    assert any(rate["k"] == rate["n"] for rate in found), "the branch has a rate with every landing repaired"


def test_c8_36_each_place_a_rate_is_written_has_that_places_own_counts() -> None:
    given = r.mixed_case()
    doc = r.result(given, inferred=True)
    linked, overall, _ = r.engine(given, inferred=True)
    assert doc["labeled"]["rate"] == r.tally_rate(overall[("labeled", "all")]) == r.rate(r.MIXED["labeled"], r.MIXED["matured"])
    assert doc["revert"]["rate"] == r.tally_rate(overall[("revert", "all")]) == r.rate(r.MIXED["revert"], r.MIXED["matured"])
    assert doc["confirmed"]["rate"] == r.tally_rate(overall[("confirmed", "all")]) == r.rate(r.MIXED["confirmed"], r.MIXED["matured"])
    classes = r.tallies(given, linked, "class")
    assert set(doc["by_class"]) == {"product", "tests_ci", "docs"}
    for cls, rates in doc["by_class"].items():
        assert set(rates) == {"labeled", "revert", "confirmed"}
        assert rates["labeled"] == r.tally_rate(classes[("labeled", cls)])
        assert rates["revert"] == r.tally_rate(classes[("revert", cls)])
        assert rates["confirmed"] == r.tally_rate(classes[("confirmed", cls)])
    nodes = r.tallies(given, linked, "node")
    assert set(doc["by_node"]) == {"agent", "pricing", "(none)"}
    for group, rates in doc["by_node"].items():
        assert rates["labeled"] == r.tally_rate(nodes[("labeled", group)])
        assert rates["revert"] == r.tally_rate(nodes[("revert", group)])
        assert rates["confirmed"] == r.tally_rate(nodes[("confirmed", group)])
    assert [period["rate"] for period in doc["periods"]] == [r.rate(10, 17), r.rate(0, 8)]


@pytest.mark.parametrize(("k", "n"), [(0, 1), (1, 1), (0, 20), (20, 20), (3, 40), (5, 40), (1, 50), (45, 50), (59, 60)])
def test_c8_36_a_periods_rate_equals_wilson_on_its_counts_at_zero_and_at_all(k: int, n: int) -> None:
    doc = r.result(r.periods_case([(k, n), (2, 9)]))
    s = r.stats()
    want = s.wilson(k, n, level=s.WILSON_LEVEL)
    got = doc["periods"][0]["rate"]
    assert got == {"k": k, "n": n, "share": k / n, "lo": want.lo, "hi": want.hi, "level": want.level, "method": want.method}
    if k == 0:
        assert got["lo"] == 0.0
    if k == n:
        assert got["hi"] == 1.0
    assert doc["periods"][1]["rate"] == r.rate(2, 9)
    assert doc["labeled"]["rate"] == r.rate(k + 2, n + 9)


def test_c8_36_wilson_is_never_called_with_no_matured_landing(monkeypatch: pytest.MonkeyPatch) -> None:
    s = r.stats()
    real = s.wilson
    calls: list[tuple[int, int]] = []

    def guarded(k: int, n: int, *args: Any, **more: Any) -> Any:
        calls.append((k, n))
        if n == 0:
            raise RuntimeError("wilson was called with no landing")
        return real(k, n, *args, **more)

    monkeypatch.setattr(s, "wilson", guarded)
    for given in (r.young_case(), r.young_case(changes=[r.change("review at merge", r.BASE + r.DAY)])):
        for inferred in (False, True):
            made = r.run(given, inferred=inferred)
            assert rates_in(r.document(made)) == []
            assert r.rp().render(made).endswith("\n")
    assert [call for call in calls if call[1] == 0] == []
    # The control: on a branch with matured landings the same guard sees the calls.
    r.result(r.mixed_case())
    assert calls != []


def test_c8_36_wilson_is_always_given_the_level_by_name(monkeypatch: pytest.MonkeyPatch) -> None:
    s = r.stats()
    real = s.wilson
    seen: list[dict[str, Any]] = []

    def watched(k: int, n: int, *args: Any, **more: Any) -> Any:
        assert args == ()
        seen.append(more)
        return real(k, n, **more)

    monkeypatch.setattr(s, "wilson", watched)
    r.result(r.mixed_case(), inferred=True)
    assert seen != [] and all(more == {"level": s.WILSON_LEVEL} for more in seen)


# --- C8.40 ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("window", [30, 45])
def test_c8_40_with_no_matured_landing_every_rate_is_null(window: int) -> None:
    given = r.young_case(window=window, changes=[r.change("review at merge", r.BASE + r.DAY)])
    doc = r.result(given, inferred=True)
    assert doc["landings"] == {"all": 4, "matured": 0, "with_pr": 4, "oldest": r.stamp(r.BASE)}
    assert doc["labeled"]["rate"] is None and doc["revert"]["rate"] is None and doc["confirmed"]["rate"] is None
    assert (doc["inferred"]["low"], doc["inferred"]["high"], doc["inferred"]["interval"]) == (None, None, None)
    assert [period["rate"] for period in doc["periods"]] == [None, None]
    assert all(rates == {"labeled": None, "revert": None, "confirmed": None} for rates in doc["by_class"].values())
    assert rates_in(doc) == []
    # The counts that are not rates are still true counts.
    assert doc["labeled"]["repairing"] == 1 and doc["labeled"]["repaired"] == 1 and doc["labeled"]["repaired_in_window"] == 0


@pytest.mark.parametrize("window", [30, 45])
def test_c8_40_the_report_says_so_with_the_windows_own_number(window: int) -> None:
    text = r.plain(r.young_case(window=window))
    assert f"No change is {window} days old yet, so there is no rate." in text
    if window != 30:
        assert "30 days" not in text
    assert [line for line in text.split("\n") if line.startswith("Defect rate:") and "%" in line] == []
    assert "0.0% (0 of 0)" not in text and "(0 of 0)" not in text and "nan" not in text.lower()


def test_c8_40_no_rate_line_is_printed_anywhere_and_the_repair_share_still_is() -> None:
    text = r.plain(r.young_case(), inferred=True)
    assert "% interval" not in text
    found = r.blocks(text)
    shares = [line for line in found["Labeled repairs"] if line.startswith("Repair share: ")]
    assert len(shares) == 1
    # One of the four landings is a repair: the share is over all landings, matured or not.
    assert "25.0%" in shares[0]
    assert {1, 4} <= set(r.whole_numbers(shares[0]))
    for heading in ("Reverts", "Confirmed links"):
        assert len([line for line in found[heading] if line.startswith("Repair share: ")]) == 1


def test_c8_40_a_repair_share_of_zero_is_printed_as_a_true_count() -> None:
    built = [r.landing(n, r.BASE + n * r.DAY, pr=n + 1) for n in range(3)]
    text = r.plain(r.inputs(built))
    shares = [line for line in r.blocks(text)["Labeled repairs"] if line.startswith("Repair share: ")]
    assert len(shares) == 1 and "0.0%" in shares[0]
    assert r.sentence(1) in text
