"""The README says of the count what the program prints, in the places a reader looks: the first run,
what is counted, the report's blocks and sentences, the document's keys and the page."""

from __future__ import annotations

import re
from pathlib import Path

import repairs_counted as counted

README = Path(__file__).resolve().parent.parent / "README.md"


def part(heading: str) -> str:
    """The text under a heading, up to the next one of its level or above."""
    text = README.read_text(encoding="utf-8")
    level = len(heading) - len(heading.lstrip("#"))
    assert text.count(f"\n{heading}\n") == 1, heading
    return re.split(rf"\n#{{1,{level}}} ", text.split(f"\n{heading}\n", 1)[1], maxsplit=1)[0]


def flat(text: str) -> str:
    """The words with each run of spaces and line ends as one space: where a line wraps is free."""
    return " ".join(text.split())


def table(text: str) -> list[list[str]]:
    """The rows of the part's one table, its heading row first."""
    rows = [[cell.strip() for cell in re.split(r"(?<!\\)\|", line)[1:-1]] for line in text.splitlines() if line.startswith("|")]
    return [row for row in rows if not all(set(cell) <= set("-:") for cell in row)]


def items(text: str) -> list[str]:
    """The part's list items, each on one line."""
    return [flat(found) for found in re.findall(r"^- (.+(?:\n  .+)*)", text, flags=re.M)]


def test_the_first_runs_report_has_the_block_after_the_counts_of_landings() -> None:
    lines = part("## A first run").split("\n")
    at = lines.index("    Matured landings: 90")
    assert lines[at + 1:at + 6] == [
        "",
        "    Changes that needed a repair",
        "    At least 2 of the 90 changes at least 30 days old needed a repair within 30 days. Each is counted once, whether a revert or a confirmed pair shows it, "
        "and the count is only as complete as the team's records. Repairs lines were not read: this run did not read GitHub.",
        "",
        "    Labeled repairs",
    ]


def test_what_is_counted_names_the_two_counts_that_take_in_more_than_one_kind() -> None:
    text = flat(part("### What is counted"))
    assert (
        "A pair linked on two kinds of evidence is counted in each and summed in neither. Two counts take in more than one kind, and each counts a landing once: the "
        "count under `Changes that needed a repair`, of landings repaired by a `Repairs` line, a revert or a confirmed pair; and the top of the inferred range, of "
        "landings repaired by a revert or by an inferred link."
    ) in text
    assert "The one combined count" not in flat(README.read_text(encoding="utf-8"))


def test_the_table_of_the_reports_blocks_has_it_second() -> None:
    rows = table(part("### What the report says"))
    assert [row[0] for row in rows[:4]] == ["heading", "`Repairs report`", "`Changes that needed a repair`", "`Labeled repairs`"]
    assert rows[2][1] == "how many matured landings were repaired within the window by a `Repairs` line, a revert or a confirmed pair, each counted once"


def test_the_fixed_sentences_start_with_it() -> None:
    assert items(part("### What the report says"))[0] == (
        "`At least 3 of the 230 changes at least 30 days old needed a repair within 30 days. Each is counted once, whether a Repairs line, a revert or a confirmed "
        "pair shows it, and the count is only as complete as the team's records.` It says \"at least\" and gives no percentage, since a repair nobody recorded is not "
        "in it. With none recorded: `No repair within 30 days is on record for the 230 changes at least 30 days old. That is only as complete as the team's records.` "
        "Where no `Repairs` line could be read, the sentence names reverts and confirmed pairs alone and ends `Repairs lines were not read:` with the reason. With no "
        "matured landing: `No change is 30 days old yet, so there is no count.`"
    )
    # The first of them is a sentence the program prints: the tests of the report hold it to one.
    assert f"`{counted.STATES[0].text}`" in items(part("### What the report says"))[0]


def test_the_table_of_the_documents_keys_has_it_before_the_new_links() -> None:
    rows = table(part("### The result document"))
    names = [row[0] for row in rows]
    assert names[-2:] == ["`any_repair`", "`new_links`"]
    assert rows[-2][1] == "`known`, the matured landings repaired within the window by a `Repairs` line, a revert or a confirmed pair, each counted once"


def test_it_says_which_versions_lines_have_no_count_and_that_each_reads_the_other() -> None:
    assert (
        "A line written by 0.1.1 or earlier has no `oldest`, no `near_miss_pulls` and no `confirmed` rate in `by_class` and `by_node`, and one written by 0.1.2 or "
        "earlier has no `any_repair`. Every command here still reads both, and 0.1.1 and 0.1.2 read a line that has them all."
    ) in flat(part("### The result document"))


def test_what_the_page_shows_starts_with_it() -> None:
    rows = table(part("### What the page shows"))
    assert rows[1] == ["Changes that needed a repair", "the latest line's count, in the report's own words"]
    assert rows[2][0] == "Labeled repairs, Reverts, Confirmed links"


def test_what_the_page_never_shows_names_the_one_exception_and_the_missing_number() -> None:
    never = items(part("### What the page never shows"))
    adds = [text for text in never if text.startswith("No number that adds two kinds of evidence.")]
    assert len(adds) == 1 and adds[0].endswith(
        "and no row totals them. The first section counts a change once, whether a `Repairs` line, a revert or a confirmed pair shows its repair."
    )
    zero = [text for text in never if text.startswith("No zero in place of a number that is not there.")]
    assert len(zero) == 1 and zero[0].endswith(
        "is written `not in this line`. For a line of 0.1.2 or earlier the first section says that its number is not in the line."
    )
