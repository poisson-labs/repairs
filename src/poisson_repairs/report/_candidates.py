"""`candidates`: pairs worth a look, for a person or their own tools to confirm or pass over."""

from __future__ import annotations

import json
import shlex
import unicodedata
from collections.abc import Mapping, Sequence

from poisson_graph import defects as d

from ._records import CANDIDATE_FORMAT, EMPTY, Candidate, Inputs, ReportError

#: The classes whose rewritten lines count, as the same-lines rule has them: not `docs`.
_CLASSES = ("product", "tests_ci")


def candidates(inputs: Inputs) -> tuple[Candidate, ...]:
    """Each landing that is the repairing side of no link, with each earlier landing it rewrote
    at least `min_lines` product or test lines of, no more than the window apart. Links are made
    with the same-lines rule off. In (later landing's place, earlier landing's place) order."""
    if not isinstance(inputs, Inputs):
        raise TypeError("inputs is not an Inputs")
    document, settings = inputs.collected.document, inputs.settings
    if document.head is None or not document.landings:
        raise ReportError(EMPTY, reason="empty")
    landings = document.landings
    linked = d.link(
        landings,
        known=dict(document.known),
        confirmed=inputs.confirmed,
        inferred=False,
        window_days=settings.window_days,
        min_lines=settings.min_lines,
    )
    repairing = {link.repairing for link in linked.links}
    place = {landing.id: n for n, landing in enumerate(landings)}

    found: list[Candidate] = []
    for here, landing in enumerate(landings):
        if landing.id in repairing:
            continue
        lines: dict[int, int] = {}
        for rewrite in landing.rewrites:
            there = place.get(rewrite.target)
            if rewrite.cls in _CLASSES and there is not None and there < here:
                lines[there] = lines.get(there, 0) + rewrite.lines
        for there in sorted(lines):
            target = landings[there]
            # A landing whose clock is behind its target's is at day 0, as a link's days are.
            days = max(0.0, (landing.at - target.at).total_seconds() / 86400)
            if lines[there] >= settings.min_lines and days <= settings.window_days:
                found.append(
                    Candidate(
                        repairing=landing.id,
                        repairing_pr=landing.pr,
                        repaired=target.id,
                        repaired_pr=target.pr,
                        days=days,
                        lines=lines[there],
                    )
                )
    return tuple(found)


def to_line(candidate: Candidate) -> str:
    """One candidate as a line of `poisson-repairs.candidate/1`, without its newline. It holds
    ids, pull request numbers and counts: no title, body, path or code."""
    value = {
        "schema": CANDIDATE_FORMAT,
        "from": candidate.repairing,
        "from_pr": candidate.repairing_pr,
        "to": candidate.repaired,
        "to_pr": candidate.repaired_pr,
        "days": candidate.days,
        "lines": candidate.lines,
    }
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False)


# --- at a terminal ------------------------------------------------------------------------------

NO_PAIR = "No pair to look at."
NEVER_LISTED = (
    "A fix that only adds lines is never listed: record one with poisson-repairs confirm "
    "<from> <to>."
)

#: What a title may not give a terminal: control characters, the characters that turn text round
#: or join it unseen, halves of a pair, and line and paragraph separators.
_NOT_TEXT = frozenset({"Cc", "Cf", "Cs", "Zl", "Zp"})
_TITLE_MAX = 100


def shown(title: str) -> str:
    """A title as a terminal is given it: a space for a tab, `?` for each character that is not
    text, and at most 100 characters."""
    text = "".join(
        "?" if unicodedata.category(one) in _NOT_TEXT else one for one in title.replace("\t", " ")
    )
    return text if len(text) <= _TITLE_MAX else text[: _TITLE_MAX - 3] + "..."


def options(*, branch: str | None, checkout: str | None) -> str:
    """The branch and the checkout that were given, each as given, as the end of a command line:
    quoted for a shell, and joined to its option when it would be read as an option itself."""
    return "".join(
        f" {name}{'=' if value.startswith('-') else ' '}{shlex.quote(value)}"
        for name, value in (("--branch", branch), ("--checkout", checkout))
        if value is not None
    )


def to_text(found: Sequence[Candidate], titles: Mapping[str, str], *, ending: str) -> str:
    """The pairs as a person reads them: the title of each side, and the command that records the
    pair, which closes with `ending`. A title is text from the repository and goes through
    `shown`."""

    def side(ident: str, pull: int | None) -> str:
        number = "" if pull is None else f" (#{pull})"
        return f"{ident[:12]}{number} {shown(titles[ident])}"

    parts = [
        f"Later:   {side(one.repairing, one.repairing_pr)}\n"
        f"Earlier: {side(one.repaired, one.repaired_pr)}\n"
        f"{one.lines} {'line' if one.lines == 1 else 'lines'} rewritten, "
        f"{format(one.days, '.1f')} days apart. If the later one repaired the earlier:\n"
        f"poisson-repairs confirm {one.repairing} {one.repaired}{ending}\n"
        for one in found
    ]
    return "\n".join([*(parts or [NO_PAIR + "\n"]), NEVER_LISTED + "\n"])
