"""The README's start: it says what a landing is before it uses the word, and its first run gives a rate, and prints a
report worded, line for line and in order, as the program words one now (C8.161)."""

from __future__ import annotations

import re
from pathlib import Path

import repairs_world as w

README = Path(__file__).resolve().parent.parent / "README.md"


def section() -> str:
    text = README.read_text(encoding="utf-8")
    return text.split("\n## A first run\n", 1)[1].split("\n## ", 1)[0]


def printed() -> list[str]:
    """The report the README prints, without its indent."""
    blocks = re.findall(r"^    Repairs report\n(?:(?:    .*)?\n)+", section(), flags=re.M)
    assert len(blocks) == 1
    return [line[4:] for line in blocks[0].rstrip("\n").split("\n")]


def shape(line: str) -> str:
    """The line's own words: ids, dates, names and numbers taken out."""
    line = re.sub(r"^(Repo|Branch|Head|As of): \S+$", r"\1: X", line)
    line = re.sub(r"\b[0-9a-f]{40}\b", "ID", line)
    return re.sub(r"\d+(?:\.\d+)?", "N", line)


def test_c8_161_the_report_on_the_page_is_worded_as_the_program_words_one_now(tmp_path: Path) -> None:
    # Old enough for a rate in each class, one change taken back, and none confirmed.
    repo = w.Repo(tmp_path / "shop")
    till = w.lines("till", 6)
    repo.commit("Add the till", {"src/till.py": till}, at=w.T0)
    first = repo.commit("Total the till", {"src/till.py": till.replace("till 2\n", "total 2\n")}, at=w.T0 + w.DAY)
    repo.commit('Revert "Total the till"', {"src/till.py": till}, body=f"This reverts commit {first}.", at=w.T0 + 2 * w.DAY)
    repo.commit("Test the till", {"tests/test_till.py": w.lines("check", 3)}, at=w.T0 + 3 * w.DAY)
    repo.commit("Describe the till", {"docs/till.md": w.lines("word", 3)}, at=w.T0 + 4 * w.DAY)
    repo.commit("Add the shelf", {"src/shelf.py": w.lines("shelf", 3)}, at=w.T0 + 60 * w.DAY)
    done = w.command("report", "--offline", "--repo", "acme/shop", cwd=repo.root)
    assert done.code == 0

    def shapes(lines: list[str]) -> list[str]:
        # A report has a line for each link; the page's has two and this one's has one.
        found = [shape(line) for line in lines]
        return [line for n, line in enumerate(found) if n == 0 or line != found[n - 1]]

    assert shapes(printed()) == shapes(done.out.rstrip("\n").split("\n"))


def test_c8_161_the_first_run_gives_a_rate_and_its_numbers_agree() -> None:
    lines = printed()
    value = {name: text for name, _, text in (line.partition(": ") for line in lines[:lines.index("")])}
    assert 0 < int(value["Matured landings"]) < int(value["Landings"])
    reverts = lines[lines.index("Reverts") + 1:lines.index("Confirmed links") - 1]
    rate = re.fullmatch(r"Defect rate: (\d+\.\d)% \((\d+) of (\d+)\), 95% interval (\d+\.\d)% to (\d+\.\d)%", reverts[0])
    assert rate is not None, reverts
    share, repaired, matured, low, high = rate.groups()
    assert int(repaired) > 0 and matured == value["Matured landings"]
    assert float(share) == round(100 * int(repaired) / int(matured), 1) and float(low) < float(share) < float(high)
    assert reverts[2] == f"Links: {len([line for line in reverts if ' repaired ' in line])}"
    # The clone the page asks for is the repository the report is of.
    clone = re.findall(r"^    git clone (\S+)", section(), flags=re.M)
    assert clone == [f"https://github.com/{value['Repo']}.git"]


def test_c8_161_the_page_says_what_a_landing_is_before_it_uses_the_word() -> None:
    text = README.read_text(encoding="utf-8")
    first = re.search(r"landing|matured", text, flags=re.I)
    assert first is not None and text[first.start() - 4:].startswith("A **landing** is "), text[first.start() - 60:first.start() + 60]
    # The other word the report leans on is said in the same paragraph.
    paragraph = text[first.start():].partition("\n\n")[0]
    assert "**matured**" in paragraph and "30 days old" in paragraph
