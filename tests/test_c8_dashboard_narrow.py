"""In a narrow window a wide table scrolls inside its own section, and the page does not move
(C8.159).

No browser runs here: the test reads the page's own stylesheet and asks, for every table on a page
with every section, which box holds it. The widths themselves were measured in WebKit, Firefox and
Chromium at 390 pixels.
"""

from __future__ import annotations

import re

import repairs_dashboard as db


def rules(style: str) -> list[tuple[list[str], dict[str, str]]]:
    """Each rule outside the colour block: its selectors, and its declarations."""
    plain = re.sub(r"@media[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", style)
    found = []
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", plain):
        pairs = [part.split(":", 1) for part in body.split(";") if part.strip()]
        found.append(([one.strip() for one in selectors.split(",")], {name.strip(): value.strip() for name, value in pairs}))
    return found


def with_value(style: str, name: str, value: str) -> set[str]:
    return {selector for selectors, body in rules(style) if body.get(name) == value for selector in selectors}


def full_page() -> db.Page:
    """Every section: periods, parts of the system, inference, and the two private ones."""
    at = db.stamp(db.BASE + db.DAY)
    periods = [db.period("baseline", None, at, 4, 25), db.period("review at merge", at, None, 1, 15)]
    lines = [db.rich(0), db.rich(1, periods=periods, comparisons=[db.comparison("baseline", "review at merge", at)])]
    return db.page(lines, by_model=db.by_model(), cost=db.cost())


def test_c8_159_every_table_is_in_a_box_that_scrolls_or_has_cells_that_wrap_anywhere() -> None:
    page = full_page()
    assert {"periods", "by-class", "by-node", "by-model", "cost", "lines", "links"} <= set(page.ids())
    scrolls = with_value(page.style, "overflow-x", "auto")
    wraps = with_value(page.style, "overflow-wrap", "anywhere")
    tables = [node for node in page.nodes if node.tag == "table"]
    assert len(tables) > 10
    for table in tables:
        around = []
        node = table.parent
        while node is not None and node.tag not in ("main", "body"):
            around.append(node.tag)
            node = node.parent
        assert scrolls & set(around) or f"{around[-1]} td" in wraps, around


def test_c8_159_the_box_changes_no_space_between_two_sections() -> None:
    # A box that scrolls keeps its last child's margin inside it, where it is added to the next
    # section's own; without this rule the page grows by that much at every width.
    style = full_page().style
    assert "section" in with_value(style, "overflow-x", "auto")
    assert "section:not(:last-child) > :last-child" in with_value(style, "margin-bottom", "0")
