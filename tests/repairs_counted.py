"""Every state the count of changes that needed a repair can be in, for the report's tests and the
page's: the sentence a reader sees, written out in full, with a branch and a results line in that
state.

No sentence here is put together by a function, of the package or of the tests: each is typed out as a
person would read it, `1 change` and `1 day` included.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import repairs_dashboard as db
import repairs_report as r

HEADING = "Changes that needed a repair"
SECTION = "any-repair"
ABSENT = "This number is not in the latest results line: an earlier poisson-repairs wrote it."

#: What a run could read: GitHub, with a change tied to a pull request; nothing, being offline; or
#: GitHub, with no change tied to one.
READ, OFFLINE, NO_PULL = "read", "offline", "no pull request"


@dataclasses.dataclass(frozen=True)
class State:
    source: str
    known: int
    matured: int
    window: int
    text: str

    def __str__(self) -> str:
        return f"{self.source}, {self.known} of {self.matured}, {self.window} days"


STATES = (
    # Repairs lines were read, and a repair is known.
    State(READ, 3, 230, 30, "At least 3 of the 230 changes at least 30 days old needed a repair within 30 days. Each is counted once, whether a Repairs line, a revert or a confirmed pair shows it, and the count is only as complete as the team's records."),
    State(READ, 1, 8, 30, "At least 1 of the 8 changes at least 30 days old needed a repair within 30 days. Each is counted once, whether a Repairs line, a revert or a confirmed pair shows it, and the count is only as complete as the team's records."),
    State(READ, 8, 8, 30, "At least 8 of the 8 changes at least 30 days old needed a repair within 30 days. Each is counted once, whether a Repairs line, a revert or a confirmed pair shows it, and the count is only as complete as the team's records."),
    State(READ, 1, 1, 30, "At least 1 of the 1 change at least 30 days old needed a repair within 30 days. Each is counted once, whether a Repairs line, a revert or a confirmed pair shows it, and the count is only as complete as the team's records."),
    State(READ, 2, 9, 45, "At least 2 of the 9 changes at least 45 days old needed a repair within 45 days. Each is counted once, whether a Repairs line, a revert or a confirmed pair shows it, and the count is only as complete as the team's records."),
    State(READ, 2, 9, 1, "At least 2 of the 9 changes at least 1 day old needed a repair within 1 day. Each is counted once, whether a Repairs line, a revert or a confirmed pair shows it, and the count is only as complete as the team's records."),
    State(READ, 1, 1, 1, "At least 1 of the 1 change at least 1 day old needed a repair within 1 day. Each is counted once, whether a Repairs line, a revert or a confirmed pair shows it, and the count is only as complete as the team's records."),
    # Repairs lines were read, and none is known.
    State(READ, 0, 118, 30, "No repair within 30 days is on record for the 118 changes at least 30 days old. That is only as complete as the team's records."),
    State(READ, 0, 1, 30, "No repair within 30 days is on record for the 1 change at least 30 days old. That is only as complete as the team's records."),
    State(READ, 0, 9, 45, "No repair within 45 days is on record for the 9 changes at least 45 days old. That is only as complete as the team's records."),
    State(READ, 0, 9, 1, "No repair within 1 day is on record for the 9 changes at least 1 day old. That is only as complete as the team's records."),
    State(READ, 0, 1, 1, "No repair within 1 day is on record for the 1 change at least 1 day old. That is only as complete as the team's records."),
    # The run did not read GitHub, and a revert or a confirmed pair is known.
    State(OFFLINE, 2, 90, 30, "At least 2 of the 90 changes at least 30 days old needed a repair within 30 days. Each is counted once, whether a revert or a confirmed pair shows it, and the count is only as complete as the team's records. Repairs lines were not read: this run did not read GitHub."),
    State(OFFLINE, 1, 1, 30, "At least 1 of the 1 change at least 30 days old needed a repair within 30 days. Each is counted once, whether a revert or a confirmed pair shows it, and the count is only as complete as the team's records. Repairs lines were not read: this run did not read GitHub."),
    State(OFFLINE, 3, 9, 45, "At least 3 of the 9 changes at least 45 days old needed a repair within 45 days. Each is counted once, whether a revert or a confirmed pair shows it, and the count is only as complete as the team's records. Repairs lines were not read: this run did not read GitHub."),
    State(OFFLINE, 2, 9, 1, "At least 2 of the 9 changes at least 1 day old needed a repair within 1 day. Each is counted once, whether a revert or a confirmed pair shows it, and the count is only as complete as the team's records. Repairs lines were not read: this run did not read GitHub."),
    State(OFFLINE, 1, 1, 1, "At least 1 of the 1 change at least 1 day old needed a repair within 1 day. Each is counted once, whether a revert or a confirmed pair shows it, and the count is only as complete as the team's records. Repairs lines were not read: this run did not read GitHub."),
    # The run did not read GitHub, and neither is known.
    State(OFFLINE, 0, 90, 30, "No revert or confirmed pair within 30 days is on record for the 90 changes at least 30 days old. That is only as complete as the team's records. Repairs lines were not read: this run did not read GitHub."),
    State(OFFLINE, 0, 1, 30, "No revert or confirmed pair within 30 days is on record for the 1 change at least 30 days old. That is only as complete as the team's records. Repairs lines were not read: this run did not read GitHub."),
    State(OFFLINE, 0, 9, 45, "No revert or confirmed pair within 45 days is on record for the 9 changes at least 45 days old. That is only as complete as the team's records. Repairs lines were not read: this run did not read GitHub."),
    State(OFFLINE, 0, 1, 1, "No revert or confirmed pair within 1 day is on record for the 1 change at least 1 day old. That is only as complete as the team's records. Repairs lines were not read: this run did not read GitHub."),
    # GitHub was read, no change is tied to a pull request, and a revert or a confirmed pair is known.
    State(NO_PULL, 2, 90, 30, "At least 2 of the 90 changes at least 30 days old needed a repair within 30 days. Each is counted once, whether a revert or a confirmed pair shows it, and the count is only as complete as the team's records. Repairs lines were not read: no change on this branch is tied to a pull request."),
    State(NO_PULL, 1, 1, 30, "At least 1 of the 1 change at least 30 days old needed a repair within 30 days. Each is counted once, whether a revert or a confirmed pair shows it, and the count is only as complete as the team's records. Repairs lines were not read: no change on this branch is tied to a pull request."),
    State(NO_PULL, 3, 9, 45, "At least 3 of the 9 changes at least 45 days old needed a repair within 45 days. Each is counted once, whether a revert or a confirmed pair shows it, and the count is only as complete as the team's records. Repairs lines were not read: no change on this branch is tied to a pull request."),
    State(NO_PULL, 2, 9, 1, "At least 2 of the 9 changes at least 1 day old needed a repair within 1 day. Each is counted once, whether a revert or a confirmed pair shows it, and the count is only as complete as the team's records. Repairs lines were not read: no change on this branch is tied to a pull request."),
    State(NO_PULL, 1, 1, 1, "At least 1 of the 1 change at least 1 day old needed a repair within 1 day. Each is counted once, whether a revert or a confirmed pair shows it, and the count is only as complete as the team's records. Repairs lines were not read: no change on this branch is tied to a pull request."),
    # GitHub was read, no change is tied to a pull request, and neither is known.
    State(NO_PULL, 0, 90, 30, "No revert or confirmed pair within 30 days is on record for the 90 changes at least 30 days old. That is only as complete as the team's records. Repairs lines were not read: no change on this branch is tied to a pull request."),
    State(NO_PULL, 0, 1, 30, "No revert or confirmed pair within 30 days is on record for the 1 change at least 30 days old. That is only as complete as the team's records. Repairs lines were not read: no change on this branch is tied to a pull request."),
    State(NO_PULL, 0, 9, 45, "No revert or confirmed pair within 45 days is on record for the 9 changes at least 45 days old. That is only as complete as the team's records. Repairs lines were not read: no change on this branch is tied to a pull request."),
    State(NO_PULL, 0, 1, 1, "No revert or confirmed pair within 1 day is on record for the 1 change at least 1 day old. That is only as complete as the team's records. Repairs lines were not read: no change on this branch is tied to a pull request."),
    # No change is old enough, whatever was read.
    State(READ, 0, 0, 30, "No change is 30 days old yet, so there is no count."),
    State(READ, 0, 0, 45, "No change is 45 days old yet, so there is no count."),
    State(READ, 0, 0, 1, "No change is 1 day old yet, so there is no count."),
    State(OFFLINE, 0, 0, 30, "No change is 30 days old yet, so there is no count."),
    State(OFFLINE, 0, 0, 1, "No change is 1 day old yet, so there is no count."),
    State(NO_PULL, 0, 0, 30, "No change is 30 days old yet, so there is no count."),
    State(NO_PULL, 0, 0, 45, "No change is 45 days old yet, so there is no count."),
)


def branch(state: State) -> Any:
    """The inputs of a run in this state.

    The landings old enough come a minute apart. One landing, half a window later, repairs the
    first `known` of them: the first on every kind of evidence the run reads, and the others on one
    each. The last landing is over a window after them all, and takes back the next one, too late to
    count. So the count is neither the sum of the kinds nor the changes ever repaired, and the two
    landings at the end are too young to count. With nothing old enough, one young landing of three
    is repaired."""
    span, minute = state.window * r.DAY, r.DAY / 1440
    first = max(state.matured, 1)
    fixer, last = first, first + 1
    pulls = state.source == READ
    if state.matured:
        repaired = range(state.known)
        late = [state.known] if state.known < state.matured else []
        end = r.BASE + span + first * minute
    else:
        repaired, late, end = range(1), [], r.BASE + span - r.DAY / 86400
    labeled = [n for n in repaired if n == 0 or n % 3 == 2] if pulls else []
    reverted = [n for n in repaired if n == 0 or n % 3 == 1]
    confirmed = [n for n in repaired if n == 0 or n not in labeled + reverted]
    assert sorted({*labeled, *reverted, *confirmed}) == list(repaired)

    def pull(n: int) -> int | None:
        return n + 1 if pulls else None

    built = [r.landing(n, r.BASE + n * minute, pr=pull(n)) for n in range(first)]
    built.append(r.landing(fixer, r.BASE + span / 2, pr=pull(fixer), repairs=[n + 1 for n in labeled], reverts=reverted))
    built.append(r.landing(last, end, pr=pull(last), reverts=late))
    given = r.inputs(built, window=state.window, confirmed=[(fixer, n) for n in confirmed])
    return r.offline(given) if state.source == OFFLINE else given


def line(state: State, place: int = 0, **changes: Any) -> dict[str, Any]:
    """A results line in this state, written by hand, so a test of the page rests on no run."""
    n, known = state.matured, state.known
    # One change is shown by two kinds, so the kinds add up to one more than the count.
    if state.source == READ:
        counts = {"labeled": known // 2, "revert": known - known // 2, "confirmed": min(known, 1)}
    else:
        counts = {"labeled": 0, "revert": known - known // 2, "confirmed": min(known, known // 2 + 1)}
    made = db.line(place, window_days=state.window, any_repair={"known": known}, landings={"all": n + 2, "matured": n, "with_pr": n + 1, "oldest": db.stamp(db.BASE - 90 * db.DAY)})
    for name, count in counts.items():
        made[name] |= {"repairing": 1, "repaired": count, "repaired_in_window": count, "rate": db.rate(count, n)}
    if state.source != READ:
        made = db.not_read(made)
        made["any_repair"] = {"known": known}
    if state.source == NO_PULL:
        made["github"] = "read"
        made["landings"]["with_pr"] = 0
    made.update(changes)
    return made


def older(made: dict[str, Any]) -> dict[str, Any]:
    """The same line as 0.1.2 wrote it: without the count."""
    assert "any_repair" in made, "the line holds the count"
    return {key: value for key, value in made.items() if key != "any_repair"}


def said(text: str) -> list[str]:
    """What a plain report says under the heading, line by line."""
    return r.blocks(text)[HEADING]


def shown(page: db.Page) -> str:
    """What the page says in its section, which holds its heading and one bare paragraph."""
    section = page.section(SECTION)
    assert section.tags() == ["h2", "p"] and section.kids[0].text == HEADING, section.tags()
    assert section.own.strip() == "" and section.attrs == [("id", SECTION)]
    paragraph = section.kids[1]
    assert paragraph.attrs == [] and paragraph.kids == []
    return paragraph.text
