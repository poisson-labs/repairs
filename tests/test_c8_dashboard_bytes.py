"""Same inputs, same bytes: whatever the time zone, the locale, the hash seed, the folder, the
`--out` path and the day; and the page is ASCII with one final newline (C8.134)."""

from __future__ import annotations

import itertools
from pathlib import Path
from typing import Any

import pytest

import repairs_dashboard as db
import repairs_local as lv
import repairs_world as w
from test_c8_as_of import DAYS, FAKED_DAY

ACCENTED = "révision à la fusion"
OTHER_SCRIPT = "审查 \U0001f6e0"


def lines() -> list[dict[str, Any]]:
    """Lines late in the UTC day, with every section, a change of window, and two process changes named outside ASCII."""
    at = [db.stamp(db.BASE + days * db.DAY) for days in (30.7, 31.7)]
    periods = [db.period("baseline", None, at[0], 4, 25), db.period(ACCENTED, at[0], at[1], 1, 15), db.period(OTHER_SCRIPT, at[1], None, 2, 11)]
    comparisons = [db.comparison("baseline", ACCENTED, at[0], hindsight=True), db.comparison(ACCENTED, OTHER_SCRIPT, at[1], word="too small to tell", hindsight=None)]
    made = []
    for place, when in enumerate(("2026-12-01T23:30:00Z", "2026-12-02T23:59:59.999999Z", "2026-12-04T00:30:00Z")):
        made.append(db.rich(place, as_of=when, window_days=30 if place < 2 else 45, periods=periods, comparisons=comparisons))
    made[2]["by_node"] = {name: made[2]["by_node"]["cart"] for name in ("zeta", "(none)", "Alpha", "beta", "10", "9")}
    return made


def private() -> dict[str, Any]:
    reasons = {"several_sessions": 2, "no_model": 1, "no_pull_request": 4, "no_session": 3, "several_build_of": 5}
    return {"by_model": db.by_model(unattributed={"landings": 20, "matured": 15, "repaired_in_window": 2, "reasons": reasons}), "cost": db.cost()}


ENVIRONMENTS: dict[str, dict[str, str]] = {
    "utc, C, seed 0": {"TZ": "UTC", "LANG": "C", "LC_ALL": "C", "PYTHONHASHSEED": "0"},
    "kiritimati, german, seed 1": {"TZ": "Pacific/Kiritimati", "LANG": "de_DE.UTF-8", "LC_ALL": "de_DE.UTF-8", "PYTHONHASHSEED": "1"},
    "pago pago, german, seed 4242": {"TZ": "Pacific/Pago_Pago", "LANG": "de_DE.UTF-8", "LC_ALL": "de_DE.UTF-8", "PYTHONHASHSEED": "4242"},
    "kiritimati, C, a random seed": {"TZ": "Pacific/Kiritimati", "LANG": "C", "LC_ALL": "C", "PYTHONHASHSEED": "random"},
}


def home(tmp_path: Path) -> dict[str, str]:
    folder = tmp_path / "home"
    folder.mkdir(exist_ok=True)
    return {"HOME": str(folder), "USERPROFILE": str(folder)}


@pytest.mark.parametrize("case", ("public", "private"))
def test_c8_134_runs_under_another_zone_locale_seed_folder_and_out_path_write_the_same_bytes(tmp_path: Path, case: str) -> None:
    given = private() if case == "private" else {}
    made = db.Files(tmp_path / "work", lines(), **given)
    pages, printed = [], []
    for place, (name, env) in enumerate(ENVIRONMENTS.items()):
        cwd = tmp_path / f"folder-{place}"
        out = tmp_path / f"out-{place}" / "deeper" / f"page-{place}.html"
        cwd.mkdir()
        out.parent.mkdir(parents=True)
        done = lv.cli(*made.args(out=out), cwd=cwd, env={**home(tmp_path), **env})
        assert done.code == 0 and done.raw_err == b"", (name, done.err)
        pages.append(out.read_bytes())
        printed.append(done.raw_out)
    assert len(set(pages)) == 1, "one page, whatever the machine's settings"
    assert len(set(printed)) == 1
    assert pages[0] == db.html_of(lines(), **given).encode("ascii"), "and the same page the call gives in this process"


@pytest.mark.parametrize("case", ("public", "private"))
def test_c8_134_runs_days_apart_write_the_same_bytes(tmp_path: Path, case: str) -> None:
    given = private() if case == "private" else {}
    made = db.Files(tmp_path / "work", lines(), **given)
    pages = []
    for place, (name, day) in enumerate(DAYS.items()):
        out = tmp_path / f"page-{place}.html"
        done, seen = w.fresh_command(
            *made.args(out=out), cwd=made.root, report=tmp_path / f"seen-{place}.json", preamble=FAKED_DAY,
            env={**home(tmp_path), "REPAIRS_TEST_NOW": str(day.timestamp()), "TZ": ("UTC", "Pacific/Kiritimati")[place]},
        )
        assert done.code == 0 and seen["code"] == 0 and done.raw_err == b"", (name, done.err)
        pages.append(out.read_bytes())
    assert pages[0] == pages[1]
    assert pages[0] == db.html_of(lines(), **given).encode("ascii")
    for year in ("2025", "2031"):
        assert year.encode() not in pages[0], "no time but those of the inputs"


def test_c8_134_the_order_of_keys_in_the_inputs_does_not_change_the_page(tmp_path: Path) -> None:
    import json

    def reordered(value: Any) -> Any:
        if isinstance(value, dict):
            return {key: reordered(value[key]) for key in reversed(list(value))}
        return [reordered(item) for item in value] if isinstance(value, list) else value

    def written(document: Any) -> bytes:
        return (json.dumps(reordered(document), ensure_ascii=True) + "\n").encode("ascii")

    given = private()
    sorted_page = db.html_of(lines(), **given)
    by_node_order = db.Page(sorted_page).table("by-node").column("Part of the system")
    assert by_node_order == ["10", "9", "Alpha", "beta", "zeta", "(none)"]
    made = db.Files(tmp_path, b"".join(written(made) for made in lines()), by_model=written(given["by_model"]), cost=written(given["cost"]))
    made.write()
    assert made.out.read_bytes() == sorted_page.encode("ascii")


@pytest.mark.parametrize("case", ("public", "private"))
def test_c8_134_the_page_is_ascii_ends_in_one_newline_and_holds_no_carriage_return(tmp_path: Path, case: str) -> None:
    made = db.Files(tmp_path, lines(), **(private() if case == "private" else {}))
    made.write()
    data = made.out.read_bytes()
    assert data.isascii()
    assert data.endswith(b"</html>\n") and not data.endswith(b"\n\n")
    assert b"\r" not in data and b"\x00" not in data and b"\t" not in data
    assert not data.startswith(b"\xef\xbb\xbf") and data.startswith(b"<!DOCTYPE html>\n")


def test_c8_134_a_process_change_named_outside_ascii_is_written_as_character_references() -> None:
    raw = db.html_of(lines())
    assert raw.isascii()
    accented = "r&#xe9;vision &#xe0; la fusion"
    other = "&#x5ba1;&#x67e5; &#x1f6e0;"
    # In the periods table, as before and after in the comparisons, and on each of the four charts over time.
    assert raw.lower().count(accented) == 1 + 2 + 4
    assert raw.lower().count(other) == 1 + 1 + 4
    assert "&eacute;" not in raw and "\\u" not in raw and "&#233;" not in raw
    page = db.Page(raw)
    assert page.table("periods").column("Period") == ["baseline", ACCENTED, OTHER_SCRIPT], "a reader sees the names themselves"
    for name in ("labeled", "revert", "confirmed", "inferred"):
        assert db.labels(page.chart(name), "period") == [ACCENTED, OTHER_SCRIPT]


def test_c8_134_text_outside_ascii_from_each_input_is_written_as_references(tmp_path: Path) -> None:
    branch, tag, node = "café", "v1-ü", "payé"
    made = db.rich(0, branch=branch)
    made["by_node"] = {node: made["by_node"]["cart"]}
    for name in ("labeled", "revert", "confirmed", "inferred"):
        made["escapes"][name]["releases"][0]["tag"] = tag
    files = db.Files(tmp_path, [made], by_model=db.by_model(branch=branch), cost=db.cost(releases=[db.release(tag, 1.0)]))
    files.write()
    data = files.out.read_bytes()
    assert data.isascii()
    page = files.page()
    assert page.fact("Branch") == branch and page.title == f"Private: Repairs dashboard, acme/shop, {branch}"
    assert page.table("by-node").column("Part of the system") == [node]
    assert page.table("cost").column("Release") == [tag]
    assert b"caf&#xe9;" in data.lower() and b"v1-&#xfc;" in data.lower() and b"pay&#xe9;" in data.lower()


@pytest.mark.parametrize("zone", ("UTC", "Pacific/Kiritimati", "Pacific/Pago_Pago", "Asia/Kolkata"))
def test_c8_134_a_line_at_half_past_eleven_at_night_utc_is_dated_that_day_under_every_zone(tmp_path: Path, zone: str) -> None:
    made = db.Files(tmp_path, [db.line(0, as_of="2026-12-01T23:30:00Z"), db.line(1, as_of="2026-12-05T00:15:00Z")])
    done = lv.cli(*made.args(), cwd=made.root, env={**home(tmp_path), "TZ": zone})
    assert done.code == 0 and done.raw_err == b"", done.err
    page = made.page()
    for name in db.FAMILIES:
        svg = page.chart(name)
        assert sorted(label for label in db.labels(svg, "axis") if label.startswith("20")) == ["2026-12-01", "2026-12-05"], (zone, name)
        assert svg.kids[0].text.endswith(", each results line from 2026-12-01 to 2026-12-05, UTC")
    for other in ("2026-12-02", "2026-11-30", "2026-12-04", "2026-12-06"):
        assert other not in page.raw, (zone, other)
    assert page.fact("As of") == "2026-12-05T00:15:00Z"


def test_c8_134_the_installed_version_is_not_on_the_page() -> None:
    import poisson_repairs

    made = db.rich(0, versions={"poisson-repairs": "9.8.7", "poisson-graph": "6.5.4", "poisson-prove": "3.2.1"})
    page = db.page([made])
    assert poisson_repairs.__version__ not in page.header.text and poisson_repairs.__version__ not in page.head.text
    assert page.fact("Computed with") == "poisson-repairs 9.8.7, poisson-graph 6.5.4, poisson-prove 3.2.1"


def test_c8_134_two_calls_in_one_process_give_the_same_text_and_every_pair_of_inputs_its_own() -> None:
    cases = {"public": {}, "by-model": {"by_model": db.by_model()}, "cost": {"cost": db.cost()}, "both": private()}
    pages = {name: db.html_of(lines(), **given) for name, given in cases.items()}
    for name, given in cases.items():
        assert db.html_of(lines(), **given) == pages[name]
    for a, b in itertools.combinations(pages, 2):
        assert pages[a] != pages[b], (a, b)


@pytest.mark.parametrize("text", ("review\rat merge", "review at merge\r", "review\r\nat merge"))
def test_c8_134_a_process_change_named_with_a_carriage_return_never_reaches_a_page(tmp_path: Path, text: str) -> None:
    made = db.rich(1)
    made["periods"][1]["name"] = made["comparisons"][0]["after"] = text
    files = db.Files(tmp_path, [db.rich(0), made])
    assert db.refusal(files.write) == ("results", db.BAD_LINE.format(n=2))
    assert not files.out.exists(), "no page is written, so no page holds a carriage return"
    done = lv.cli(*files.args(), cwd=files.root, env=home(tmp_path))
    assert (done.code, done.out, done.err) == (1, "", f"poisson-repairs: {db.BAD_LINE.format(n=2)}\n")
    assert not files.out.exists()
