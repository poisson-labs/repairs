"""What `cost` prints and writes: every figure "at list prices", "no session joined" and "no
release tag found" in their cases, no token count, model or session id, and a document with
exactly the stated keys (C8.74)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import repairs_local as lv
import repairs_report as r

S = [lv.sid(n) for n in range(30)]
FIGURE = re.compile(r"\$\s?[\d,]*\d(?:\.\d+)?")
#: Token counts no session count, cent or tag of these fixtures can be mistaken for.
TOKENS = (1_234_567, 7_654_321, 2_468_013, 9_753_124)
MODEL = "qxmodel-9-9"


def shipped(tmp_path: Path) -> lv.Case:
    """Five releases: fully priced; with a partial cost record; with an unpriced session; with
    no session; and a second tag on the fourth's landing. Then seven landings in no release."""
    made = lv.Case(tmp_path, repo=f"{lv.MARKS['owner']}/shop")
    prs = [made.land(lv.BASE + n * lv.HOUR)["pr"] for n in range(15)]
    made.tag("v0.1.0", 1)
    made.tag("v0.2.0", 3)
    made.tag("v0.3.0", 5)
    made.tag("v0.4.0", 7)
    made.tag("v0.4.1", 7, after=lv.HOUR)
    models = {MODEL: lv.tokens(11, *TOKENS)}
    made.log(S[1], models=models, pulls=[lv.ref(made.repo, prs[0])], cost_usd=12.3, cost_covers="all")
    made.log(S[2], models=models, pulls=[lv.ref(made.repo, prs[1])], cost_usd=30.04, cost_covers="all")
    made.log(S[3], models=models, pulls=[lv.ref(made.repo, prs[1]), lv.ref(made.repo, prs[2])], cost_usd=5.5, cost_covers="part")
    made.log(S[4], models=models, pulls=[lv.ref(made.repo, prs[3])], cost_usd=0.25, cost_covers="all")
    made.log(S[5], models=models, pulls=[lv.ref(made.repo, prs[4])])  # no cost record, no price table
    made.record(kind="build", model=MODEL, build_of=[lv.ref("shop", prs[5])], claude_session=S[6], session="2026-12-10 QXSESSIONTITLE", prompt="QXPROMPTTEXT.md", spec="QXSPECTEXT.md")
    return made


def lines_of(text: str) -> list[str]:
    return [line for line in text.split("\n") if line.strip()]


def line_for(text: str, tag: str) -> str:
    found = [line for line in lines_of(text) if re.search(rf"(?<![\w.]){re.escape(tag)}(?![\w.])", line)]
    assert len(found) == 1, (tag, found)
    return found[0]


# --- the printed lines -------------------------------------------------------------------------------------------------


def test_c8_74_one_line_per_release_with_one_dollar_figure_to_the_cent(tmp_path: Path) -> None:
    text = shipped(tmp_path).cost_lines()
    assert "$42.34 at list prices" in line_for(text, "v0.1.0")
    assert "at least $5.75 at list prices" in line_for(text, "v0.2.0")
    assert "at least $0.00 at list prices" in line_for(text, "v0.3.0")
    for tag in ("v0.1.0", "v0.2.0", "v0.3.0"):
        assert line_for(text, tag).count("$") == 1, "one dollar figure on a release's line"
    assert "at least" not in line_for(text, "v0.1.0")


def test_c8_74_every_figure_is_followed_by_at_list_prices(tmp_path: Path) -> None:
    text = shipped(tmp_path).cost_lines()
    figures = list(FIGURE.finditer(text))
    assert len(figures) == 3 == text.count("$")
    for figure in figures:
        assert re.fullmatch(r"\$\d+\.\d{2}", figure.group(0)), figure.group(0)
        assert text[figure.end():].startswith(" at list prices"), text[figure.start():figure.end() + 30]
    assert text.count("at list prices") == 3


def test_c8_74_a_release_with_no_session_prints_no_session_joined_and_never_a_zero_figure(tmp_path: Path) -> None:
    text = shipped(tmp_path).cost_lines()
    for tag in ("v0.4.0", "v0.4.1"):
        line = line_for(text, tag)
        assert "no session joined" in line
        assert "$" not in line and "0.00" not in line and "at list prices" not in line
    assert text.count("no session joined") == 2


def test_c8_74_each_release_s_line_gives_its_counts_of_sessions(tmp_path: Path) -> None:
    made = lv.Case(tmp_path)
    prs = [made.land(lv.BASE + n * lv.HOUR)["pr"] for n in range(4)]
    made.tag("v0.1.0", 1)
    made.tag("v0.2.0", 3)
    for n in range(1, 18):  # 17 sessions in the second release, 13 of them also with a landing in the first
        made.log(S[n], pulls=[lv.ref("acme/shop", prs[2]), *([lv.ref("acme/shop", prs[0])] if n <= 13 else [])], cost_usd=1.0, cost_covers="all" if n <= 11 else "part")
    for _ in range(5):
        made.record(kind="docs", model=lv.OPUS, pr=[lv.ref("shop", prs[3])])
    doc = made.cost()
    row = doc["releases"][1]
    assert (row["sessions"], row["by_cost_record"], row["by_price_table"], row["partly_priced"], row["unpriced"], row["also_elsewhere"]) == (22, 17, 0, 6, 5, 13)
    line = line_for(made.cost_lines(), "v0.2.0")
    numbers = r.whole_numbers(line.replace("$17.00", ""))
    for count in (22, 17, 6, 5, 13):
        assert count in numbers, (count, line)
    assert "at least $17.00 at list prices" in line


def test_c8_74_the_output_says_how_many_landings_are_after_the_last_release(tmp_path: Path) -> None:
    made = shipped(tmp_path)
    assert made.cost()["unreleased_landings"] == 7
    text = made.cost_lines()
    rest = [line for line in lines_of(text) if not re.search(r"v0\.\d\.\d", line)]
    assert any(7 in r.whole_numbers(line) for line in rest), rest


def test_c8_74_a_document_with_no_release_prints_no_release_tag_found(tmp_path: Path) -> None:
    made = lv.Case(tmp_path)
    number = made.land()["pr"]
    made.log(S[1], pulls=[lv.ref("acme/shop", number)], cost_usd=3.0, cost_covers="all")
    text = made.cost_lines()
    assert "no release tag found" in text
    assert "$" not in text and "at list prices" not in text and "no session joined" not in text
    doc = made.cost()
    assert doc["releases"] == [] and doc["unreleased_landings"] == 1


def test_c8_74_no_release_prints_no_release_tag_found(tmp_path: Path) -> None:
    text = shipped(tmp_path).cost_lines()
    assert "no release tag found" not in text
    one = lv.Case(tmp_path)
    one.land()
    one.tag("v0.1.0", 0)  # a release, with no session
    text = one.cost_lines()
    assert "no release tag found" not in text and "no session joined" in text


def test_c8_74_a_landings_document_with_no_landing_has_no_release(tmp_path: Path) -> None:
    made = lv.Case(tmp_path)
    assert "no release tag found" in made.cost_lines()
    doc = made.cost()
    assert tuple(sorted(doc)) == lv.COST_KEYS
    assert doc["releases"] == [] and doc["unreleased_landings"] == 0


# --- nothing of the sessions -------------------------------------------------------------------------------------------


def test_c8_74_neither_the_lines_nor_the_document_hold_a_token_count_a_model_or_a_session_id(tmp_path: Path) -> None:
    made = shipped(tmp_path)
    config = made.folder / "repairs.toml"
    config.write_text(f'[prices."{MODEL}"]\ninput = 1.0\noutput = 2.0\ncache_read = 3.0\ncache_write = 4.0\n', encoding="utf-8")
    doc = made.cost("--config", config)
    assert doc["releases"][2]["by_price_table"] == 1, "the price table was used"
    for text in (made.cost_lines("--config", config), json.dumps(doc), made.cost_lines(), json.dumps(made.cost())):
        lowered = text.lower()
        assert MODEL not in lowered and "model" not in lowered and "token" not in lowered
        for count in TOKENS:
            assert str(count) not in text.replace(",", "").replace("_", "")
        for session in S:
            assert session not in text
        for word in ("qxsessiontitle", "qxprompttext", "qxspectext", lv.MARKS["owner"]):
            assert word not in lowered, word


def test_c8_74_the_lines_name_the_repo_without_its_owner_if_at_all(tmp_path: Path) -> None:
    made = shipped(tmp_path)
    assert lv.MARKS["owner"] not in made.cost_lines().lower()
    assert made.cost()["repo"] == "shop"


# --- the document ----------------------------------------------------------------------------------------------------------


def test_c8_74_the_document_has_exactly_the_stated_keys(tmp_path: Path) -> None:
    doc = shipped(tmp_path).cost()
    assert tuple(sorted(doc)) == lv.COST_KEYS
    assert (doc["schema"], doc["repo"], doc["prices"]) == (lv.COST_SCHEMA, "shop", "list")
    assert type(doc["unreleased_landings"]) is int and doc["unreleased_landings"] == 7
    assert [row["tag"] for row in doc["releases"]] == ["v0.1.0", "v0.2.0", "v0.3.0", "v0.4.0", "v0.4.1"]
    for row in doc["releases"]:
        assert tuple(sorted(row)) == lv.RELEASE_KEYS
        assert type(row["at_least"]) is bool
        for key in ("sessions", "by_cost_record", "by_price_table", "partly_priced", "unpriced", "also_elsewhere"):
            assert type(row[key]) is int and row[key] >= 0
        assert (row["usd"] is None) == (row["sessions"] == 0)
        assert row["usd"] is None or (type(row["usd"]) in (int, float) and row["usd"] >= 0)


def test_c8_74_each_release_of_the_document(tmp_path: Path) -> None:
    rows: list[dict[str, Any]] = shipped(tmp_path).cost()["releases"]
    want = [
        ("v0.1.0", 42.34, False, 2, 2, 0, 0, 0, 0),
        ("v0.2.0", 5.75, True, 2, 2, 0, 1, 0, 1),
        ("v0.3.0", 0.0, True, 2, 0, 0, 0, 2, 0),
    ]
    got = [tuple(row[key] for key in ("tag", "usd", "at_least", "sessions", "by_cost_record", "by_price_table", "partly_priced", "unpriced", "also_elsewhere")) for row in rows[:3]]
    assert got == want
    for row in rows[3:]:
        assert (row["usd"], row["sessions"], row["by_cost_record"], row["by_price_table"], row["partly_priced"], row["unpriced"], row["also_elsewhere"]) == (None, 0, 0, 0, 0, 0, 0)


def test_c8_74_usd_is_a_number_whenever_a_session_is_counted_and_zero_when_none_is_priced(tmp_path: Path) -> None:
    made = lv.Case(tmp_path)
    prs = [made.land(lv.BASE + n * lv.HOUR)["pr"] for n in range(3)]
    made.tag("v0.1.0", 0)
    made.tag("v0.2.0", 1)
    made.tag("v0.3.0", 2)
    made.record(kind="build", model=lv.OPUS, build_of=[lv.ref("shop", prs[0])])  # a record with no log
    made.log(S[1], models={lv.OPUS: (5, 5, 5, 5)}, pulls=[lv.ref("acme/shop", prs[0])])  # no cost record, no price table
    made.log(S[2], pulls=[lv.ref("acme/shop", prs[1])], cost_usd=0, cost_covers="all")  # a cost record of nothing
    rows = made.cost()["releases"]
    assert (rows[0]["usd"], rows[0]["sessions"], rows[0]["unpriced"], rows[0]["at_least"]) == (0.0, 2, 2, True)
    assert type(rows[0]["usd"]) in (int, float) and rows[0]["usd"] is not None
    assert (rows[1]["usd"], rows[1]["sessions"], rows[1]["by_cost_record"], rows[1]["at_least"]) == (0.0, 1, 1, False)
    assert (rows[2]["usd"], rows[2]["sessions"]) == (None, 0)
    text = made.cost_lines()
    assert "at least $0.00 at list prices" in line_for(text, "v0.1.0")
    assert "$0.00 at list prices" in line_for(text, "v0.2.0") and "at least" not in line_for(text, "v0.2.0")
    assert "no session joined" in line_for(text, "v0.3.0")


def test_c8_74_with_out_the_document_is_written_and_nothing_is_printed(tmp_path: Path) -> None:
    made = shipped(tmp_path)
    out = made.folder / "cost.json"
    done = lv.done_ok(lv.run("cost", *made.args(), "--out", out, cwd=made.folder))
    assert done.raw_out == b"" and lv.document(out)["schema"] == lv.COST_SCHEMA
    before = lv.names_of(made.folder)
    lv.done_ok(lv.run("cost", *made.args(), cwd=made.folder))
    assert lv.names_of(made.folder) == before, "without --out no file is written"
