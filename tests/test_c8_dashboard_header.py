"""The page's frame, its title and the header's ten facts (C8.145)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import repairs_dashboard as db

FRAME = (
    "<!DOCTYPE html>\n"
    '<html lang="en">\n'
    "<head>\n"
    '<meta charset="utf-8">\n'
    "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">\n"
    '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
    "<title>{title}</title>\n"
    "<style>"
)
PRIVATE = {"public": {}, "by-model": {"by_model": db.by_model()}, "cost": {"cost": db.cost()}, "both": {"by_model": db.by_model(), "cost": db.cost()}}


@pytest.mark.parametrize("case", sorted(PRIVATE))
def test_c8_145_the_frame_is_as_written(case: str) -> None:
    page = db.page([db.rich(0), db.rich(1)], **PRIVATE[case])
    title = ("" if case == "public" else "Private: ") + "Repairs dashboard, acme/shop, main"
    assert page.raw.startswith(FRAME.format(title=title))
    assert page.raw.endswith("</main>\n</body>\n</html>\n")
    assert page.declarations == ["DOCTYPE html"]
    assert page.html.attrs == [("lang", "en")]
    assert page.head.tags() == ["meta", "meta", "meta", "title", "style"]
    assert [node.attrs for node in page.head.kids] == [
        [("charset", "utf-8")],
        [("http-equiv", "Content-Security-Policy"), ("content", db.POLICY)],
        [("name", "viewport"), ("content", "width=device-width, initial-scale=1")],
        [],
        [],
    ]
    assert page.body.attrs == [] and page.body.tags() == ["header", "main"]
    assert page.header.attrs == [("id", "top")] and page.main.attrs == []
    assert set(page.main.tags()) == {"section"}
    assert [text for text in page.document.children if isinstance(text, str) and text.strip()] == [], "no text outside the html element"


@pytest.mark.parametrize("case", sorted(PRIVATE))
@pytest.mark.parametrize("repo, branch", (("acme/shop", "main"), ("Acme-Co/shop.v2", "release/1.x"), ("a/b", "x")))
def test_c8_145_the_title_is_the_slug_and_the_branch_and_nothing_else(case: str, repo: str, branch: str) -> None:
    more = {key: {**value, "repo": repo.split("/")[1]} | ({"branch": branch} if key == "by_model" else {}) for key, value in PRIVATE[case].items()}
    page = db.page([db.rich(0, repo=repo, branch=branch)], **more)
    assert page.title == ("" if case == "public" else "Private: ") + f"Repairs dashboard, {repo}, {branch}"


def test_c8_145_the_title_escapes_a_branch_that_holds_markup() -> None:
    branch = "a<b>&c\"d'e"
    page = db.page([db.line(0, branch=branch)])
    assert page.title == f"Repairs dashboard, acme/shop, {branch}"
    assert "<title>Repairs dashboard, acme/shop, a&lt;b&gt;&amp;c&quot;d&#x27;e</title>" in page.raw
    assert page.fact("Branch") == branch


@pytest.mark.parametrize("case", sorted(PRIVATE))
def test_c8_145_the_header_holds_the_private_line_the_heading_and_one_table(case: str) -> None:
    page = db.page([db.rich(0)], **PRIVATE[case])
    if case == "public":
        assert page.header.tags() == ["h1", "table"]
    else:
        assert page.header.tags() == ["p", "h1", "table"]
        first = page.header.kids[0]
        assert first.attrs == [("class", "private")] and first.text == db.PRIVATE_LINE == "Private: holds model data"
    assert page.header.one("h1").text == "Repairs dashboard" and page.header.one("h1").attrs == []
    assert len([node for node in page.nodes if node.tag == "h1"]) == 1


def latest() -> dict[str, Any]:
    return db.rich(
        2, head="c" * 40, as_of="2026-12-24T08:09:10Z", window_days=45, landings={"all": 1234, "matured": 987, "with_pr": 1100},
        versions={"poisson-repairs": "0.1.3", "poisson-graph": "0.2.1", "poisson-prove": "0.7.5rc1"},
    )


def test_c8_145_the_header_table_has_its_ten_rows_in_order_each_the_latest_line_s() -> None:
    lines = [db.rich(0), db.rich(1), latest()]
    assert db.page(lines).facts() == [
        ("Repo", "acme/shop"),
        ("Branch", "main"),
        ("Head", "c" * 40),
        ("As of", "2026-12-24T08:09:10Z"),
        ("Window", "45 days"),
        ("Changes merged", "1234"),
        ("Changes at least 45 days old", "987"),
        ("Tied to a pull request", "1100"),
        ("Results lines", "3, as of 2026-11-01T12:00:00Z to 2026-12-24T08:09:10Z"),
        ("Computed with", "poisson-repairs 0.1.3, poisson-graph 0.2.1, poisson-prove 0.7.5rc1"),
    ]
    # The latest line is the last in the file, whatever its time: the same line first gives the last line's facts.
    first = db.page([latest(), db.rich(0), db.rich(1)]).facts()
    assert first[2:8] == [("Head", db.ident(1)), ("As of", "2026-11-02T12:00:00Z"), ("Window", "30 days"), ("Changes merged", "120"), ("Changes at least 30 days old", "40"), ("Tied to a pull request", "90")]
    assert first[8] == ("Results lines", "3, as of 2026-11-01T12:00:00Z to 2026-12-24T08:09:10Z")
    assert first[9] == ("Computed with", "poisson-repairs 0.1.0, poisson-graph 0.2.0, poisson-prove 0.7.0")


@pytest.mark.parametrize("case", sorted(PRIVATE))
def test_c8_145_the_rows_are_the_same_ten_on_a_private_page(case: str) -> None:
    page = db.page([db.rich(0)], **PRIVATE[case])
    assert [name for name, _ in page.facts()] == [name.replace("{W}", "30") for name in db.HEADER_ROWS]
    assert len(page.facts()) == 10


def test_c8_145_a_line_that_did_not_read_github_says_not_read() -> None:
    page = db.page([db.rich(0), db.not_read(db.rich(1))])
    assert page.fact("Tied to a pull request") == "not read"
    assert db.page([db.not_read(db.rich(0)), db.rich(1)]).fact("Tied to a pull request") == "90"
    assert db.page([db.put(db.put(db.not_read(db.line(0)), "github", "read"), "landings.with_pr", 0)]).fact("Tied to a pull request") == "0"


def test_c8_145_results_lines_gives_the_earliest_and_the_latest_as_of_as_instants() -> None:
    def at(place: int, when: str) -> dict[str, Any]:
        return db.line(place, as_of=when)

    # A file whose last line has the earliest time gives that line's time first.
    lines = [at(0, "2026-12-03T00:00:00Z"), at(1, "2026-12-05T00:00:00Z"), at(2, "2026-12-01T00:00:00Z")]
    assert db.page(lines).fact("Results lines") == "3, as of 2026-12-01T00:00:00Z to 2026-12-05T00:00:00Z"
    assert db.page(lines).fact("As of") == "2026-12-01T00:00:00Z"
    # Half a second later is later, though its text sorts first; each time is written as its line writes it.
    half, whole = "2026-12-01T12:00:00.500000Z", "2026-12-01T12:00:00Z"
    assert half < whole
    for order in ([at(0, half), at(1, whole)], [at(0, whole), at(1, half)]):
        assert db.page(order).fact("Results lines") == f"2, as of {whole} to {half}"
    assert db.page([at(0, half), at(1, "2026-12-01T12:00:01Z")]).fact("Results lines") == f"2, as of {half} to 2026-12-01T12:00:01Z"
    assert db.page([at(0, "2026-12-01T12:00:00.000001Z"), at(1, whole), at(2, "2026-11-30T23:59:59.999999Z")]).fact("Results lines") == "3, as of 2026-11-30T23:59:59.999999Z to 2026-12-01T12:00:00.000001Z"
    assert db.page([at(0, whole)]).fact("Results lines") == f"1, as of {whole} to {whole}"


def test_c8_145_no_header_row_adds_the_repaired_landings_of_two_families() -> None:
    made = db.rich(0)
    values = {"labeled": 1009, "revert": 2003, "confirmed": 4001}
    for name, value in values.items():
        made[name]["repaired"] = value
        made[name]["repairing"] = value + 10000
        made[name]["repaired_in_window"] = value + 20000
    made["landings"] |= {"all": 90001, "matured": 80809}
    made["any_repair"] = {"known": 30011}
    page = db.page([made])
    assert len(page.facts()) == 10
    header = page.header.text
    for a in values:
        for b in values:
            if a < b:
                for add in (0, 10000, 20000):
                    total = str(values[a] + values[b] + 2 * add)
                    assert total not in page.raw, (a, b, total)
        for add in (0, 10000, 20000):
            assert str(values[a] + add) not in header, "the header holds no family's count"
    assert str(sum(values.values())) not in page.raw


@pytest.mark.parametrize("case", sorted(PRIVATE))
def test_c8_145_the_title_of_a_written_page_holds_nothing_of_the_files_it_came_from(tmp_path: Path, case: str) -> None:
    folder = tmp_path / "QXTITLEFOLDER"
    folder.mkdir()
    source = folder / "QXTITLEFILE.jsonl"
    source.write_bytes(db.text([db.rich(0), db.rich(1)]))
    paths: dict[str, Path | None] = {"by_model": None, "cost": None}
    for key, document in PRIVATE[case].items():
        paths[key] = folder / f"QXTITLE{key.upper()}.json"
        paths[key].write_bytes(db.blob(document))  # type: ignore[union-attr]
    out = folder / "QXTITLEOUT.html"
    db.dash().write(source, out=out, **paths, repo=None, branch=None)
    page = db.Page(out.read_bytes().decode("ascii"))
    assert page.title == ("" if case == "public" else "Private: ") + "Repairs dashboard, acme/shop, main"
    assert "QXTITLE" not in page.raw
