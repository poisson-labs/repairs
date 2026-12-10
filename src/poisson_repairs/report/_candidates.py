"""`candidates`: pairs worth a look, for a person or their own tools to confirm or pass over."""

from __future__ import annotations

import json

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
