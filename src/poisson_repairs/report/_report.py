"""`report`: the result document of one head, from the engine's counts and Prove's numbers.

Every interval, p-value and detection limit here is `poisson_prove.stats`'s own answer for the
counts: `wilson` at `WILSON_LEVEL` for a rate, `fisher_test` for two periods, `holm` at
`DEFAULT_Q` over the comparisons read together, `interval_rd` for the change, and
`mde_two_proportion` at `POWER` for the smallest fall a comparison could have caught, and
`kaplan_meier` for the share repaired by each day. Nothing is computed here.
"""

from __future__ import annotations

import datetime as dt
import functools
import json
import re
import sys
from typing import Any

from poisson_graph import defects as d

from poisson_repairs import __version__
from poisson_repairs.collect._records import is_id, is_name, near_miss_pulls

from ._files import once
from ._records import (
    BASELINE,
    EMPTY,
    HIGHER,
    LOWER,
    NEWER_RESULTS,
    NO_CHANGE,
    RESULT_FORMAT,
    RESULTS_FILE,
    TOO_SMALL,
    Inputs,
    Report,
    ReportError,
    results_line,
    time_text,
)

#: The basis of each family that has a block of its own, in the order they are written.
OWN_FAMILIES = ("labeled", "revert", "confirmed")

_SCHEMA = re.compile(r"poisson-repairs\.result/([1-9][0-9]*)")
_LINK_KEYS = {"from", "to", "from_pr", "to_pr", "basis", "class", "days", "escape"}
_TIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?Z")

Document = dict[str, Any]
Rate = dict[str, Any] | None


def report(inputs: Inputs, *, inferred: bool, earlier: str | bytes | None) -> Report:
    """The report of these inputs. `inferred` turns the same-lines rule on. `earlier` is the
    whole text of a results file, or None when none was read: it says which links an earlier
    line already listed and when each process change was first seen.

    Runs no program, opens no file or connection and reads no clock: `as_of` is the latest
    landing time. A branch with no commit is refused (`empty`)."""
    if not isinstance(inputs, Inputs):
        raise TypeError("inputs is not an Inputs")
    if not isinstance(inferred, bool):
        raise TypeError("inferred is not a bool")
    if earlier is not None and not isinstance(earlier, (str, bytes)):
        raise TypeError("earlier is not a text, bytes or None")
    document = inputs.collected.document
    if document.head is None or not document.landings:
        raise ReportError(EMPTY, reason="empty")
    before = _earlier_lines(earlier, repo=document.repo, branch=document.branch, head=document.head)

    settings = inputs.settings
    linked = d.link(
        document.landings,
        known=dict(document.known),
        confirmed=inputs.confirmed,
        inferred=inferred,
        window_days=settings.window_days,
        min_lines=settings.min_lines,
    )
    value = _Build(inputs, linked, inferred=inferred, before=before).document()
    confirmed = set(inputs.confirmed)
    suggested = tuple(dict.fromkeys(p for p in inputs.suggestions if p not in confirmed))
    return Report(
        inputs=inputs,
        linked=linked,
        suggested=suggested,
        line=json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False),
    )


@functools.cache
def _versions() -> dict[str, str]:
    """The three installed versions. Read once: the installed metadata is a file."""
    from importlib.metadata import version

    return {
        "poisson-repairs": __version__,
        "poisson-graph": version("poisson-graph"),
        "poisson-prove": version("poisson-prove"),
    }


class _Build:
    """One document being put together."""

    def __init__(
        self, inputs: Inputs, linked: d.Linked, *, inferred: bool, before: list[Document] | None
    ) -> None:
        # Imported here: Prove loads numpy and scipy, which importing this package must not.
        import poisson_prove.stats as stats

        # Held untyped: Prove's hints name arrays where it also takes the engine's tuples.
        self.stats: Any = stats
        self.inputs = inputs
        self.linked = linked
        self.inferred = inferred
        self.before = before
        self.source = inputs.collected.document
        self.landings = self.source.landings
        self.window = inputs.settings.window_days
        self.read = inputs.collected.github == "read"
        # A Repairs line is read from a pull request's description alone. With GitHub read and
        # no landing tied to a pull request, none could have been seen: every labeled value is
        # withheld, as it is when GitHub was not read, and never written as a zero.
        self.labeled = self.read and any(landing.pr is not None for landing in self.landings)
        self.as_of = max(landing.at for landing in self.landings)

    # --- the engine's counts ---------------------------------------------------------------------

    def tallies(
        self, by: None | str | dict[str, tuple[str, ...]]
    ) -> dict[tuple[str, str], d.Tally]:
        found = d.tally(
            self.landings, linked=self.linked, as_of=self.as_of, window_days=self.window, by=by
        )
        return {(one.family, one.group): one for one in found}

    # --- Prove's numbers -------------------------------------------------------------------------

    def rate(self, tally: d.Tally | None) -> Rate:
        """A defect rate: of the matured landings, the share repaired within the window, with
        its Wilson interval. None when no landing has matured."""
        if tally is None or tally.matured == 0:
            return None
        k, n = tally.repaired_in_window, tally.matured
        got = self.stats.wilson(k, n, level=self.stats.WILSON_LEVEL)
        return {
            "k": k,
            "n": n,
            "share": k / n,
            "lo": float(got.lo),
            "hi": float(got.hi),
            "level": float(got.level),
            "method": got.method,
        }

    def curve(self, tally: d.Tally | None) -> Document:
        """The share repaired by each whole day, over the days a landing has lived and no
        further than the window."""
        days = tally.days if tally is not None else ()
        observed = tally.observed if tally is not None else ()
        last = min(self.window, int(max(days, default=0.0)))
        found = self.stats.kaplan_meier(days, observed)
        return {
            "family": "labeled",
            "days": list(range(last + 1)),
            "repaired_share": [float(1 - found.at(day)) for day in range(last + 1)],
        }

    def comparisons(self, counts: list[tuple[int, int]], names: list[str]) -> list[Document]:
        """One comparison per process change: the period before it against the one it opens."""
        stats = self.stats
        q = stats.DEFAULT_Q
        changes = self.inputs.settings.process_changes
        rows: list[Document] = []
        for index, change in enumerate(changes):
            (k_a, n_a), (k_b, n_b) = counts[index], counts[index + 1]
            row: Document = {
                "before": names[index],
                "after": names[index + 1],
                "at": time_text(change.at),
                "p": None,
                "p_holm": None,
                "difference": None,
                "smallest_fall": None,
            }
            if n_a > 0 and n_b > 0:
                row["p"] = float(stats.fisher_test(k_a, n_a, k_b, n_b)[1])
                lo, hi = stats.interval_rd(k_a, n_a, k_b, n_b, alpha=q)
                row["difference"] = {"lo": float(lo), "hi": float(hi), "level": 1 - q}
                if k_a > 0:
                    # Asked of the share not repaired: a rise there is a fall in repairs.
                    p_a = 1 - k_a / n_a
                    fall = float(
                        stats.mde_two_proportion(p_a, n_a, n_b, alpha=q, power=stats.POWER)
                    )
                    row["smallest_fall"] = fall if fall == fall else None
            rows.append(row)

        with_p = [row for row in rows if row["p"] is not None]
        if with_p:
            adjusted = stats.holm(tuple(row["p"] for row in with_p), q)
            for row, item in zip(with_p, adjusted, strict=True):
                row["p_holm"] = float(item)

        for index, row in enumerate(rows):
            (k_a, n_a), (k_b, n_b) = counts[index], counts[index + 1]
            row["word"] = _word(row, k_a, n_a, k_b, n_b, q=q)
            row["first_seen"], row["hindsight"] = self.first_seen(row, changes[index].at)
        return rows

    def first_seen(self, row: Document, at: dt.datetime) -> tuple[str | None, bool | None]:
        """The `as_of` of the first earlier line that holds this change, by its name and its
        time together, or this run's own; and whether that is after the change took effect."""
        if self.before is None:
            return None, None
        for line in self.before:
            for held in line["comparisons"] or ():
                if held["after"] == row["after"] and _time(held["at"]) == at:
                    return line["as_of"], _time(line["as_of"]) > at
        return time_text(self.as_of), self.as_of > at

    # --- the document ----------------------------------------------------------------------------

    def document(self) -> Document:
        source, settings = self.source, self.inputs.settings
        overall = self.tallies(None)
        whole = overall.get(("labeled", "all"))

        families: dict[str, Document | None] = {}
        for name in OWN_FAMILIES:
            families[name] = self.family(name, overall.get((name, "all")))
        if not self.labeled:
            families["labeled"] = None

        escapes: dict[str, Document | None] = {}
        held_by: dict[tuple[str, str, str], str] = {}
        for basis in (*OWN_FAMILIES, "inferred"):
            escapes[basis] = self.escapes(basis, held_by)
        if not self.labeled:
            escapes["labeled"] = None
        if not self.inferred:
            escapes["inferred"] = None

        periods: list[Document] | None = None
        comparisons: list[Document] | None = None
        if self.labeled:
            periods, comparisons = self.periods()

        return {
            "schema": RESULT_FORMAT,
            "repo": source.repo,
            "branch": source.branch,
            "head": source.head,
            "as_of": time_text(self.as_of),
            "window_days": settings.window_days,
            "min_lines": settings.min_lines,
            "versions": dict(_versions()),
            "github": self.inputs.collected.github,
            "landings": {
                "all": whole.landings if whole is not None else len(self.landings),
                "matured": whole.matured if whole is not None else 0,
                "with_pr": (
                    sum(1 for landing in self.landings if landing.pr is not None)
                    if self.read
                    else None
                ),
                "oldest": time_text(min(landing.at for landing in self.landings)),
            },
            "labeled": families["labeled"],
            "revert": families["revert"],
            "confirmed": families["confirmed"],
            "inferred": self.inferred_range(overall),
            "escapes": escapes,
            "curve": self.curve(whole) if self.labeled else None,
            "periods": periods,
            "comparisons": comparisons,
            "by_class": self.by_group(self.tallies("class"), list(d.CLASSES)),
            "by_node": self.by_node(),
            "new_links": self.new_links(held_by),
            "any_repair": {"known": self.any_repair()},
        }

    def any_repair(self) -> int:
        """How many matured landings were repaired within the window by a Repairs line, a revert
        or a confirmed pair, each landing once. The engine is given every landing as a group of
        its own, so it says of each one and each kind of evidence whether it counts. A labeled
        repair counts only on a run whose labeled values are given."""
        alone = self.tallies({landing.id: (landing.id,) for landing in self.landings})
        kinds = [name for name in OWN_FAMILIES if name != "labeled" or self.labeled]
        return sum(
            any(alone[(kind, landing.id)].repaired_in_window for kind in kinds)
            for landing in self.landings
        )

    def family(self, name: str, tally: d.Tally | None) -> Document:
        unresolved = {reason: 0 for reason in d.UNRESOLVED_REASONS}
        for line in self.linked.unresolved:
            if line.basis == name and line.reason in unresolved:
                unresolved[line.reason] += 1
        value: Document = {
            "repairing": tally.repairing if tally is not None else 0,
            "repaired": tally.repaired if tally is not None else 0,
            "repaired_in_window": tally.repaired_in_window if tally is not None else 0,
            "rate": self.rate(tally),
            "unresolved": unresolved,
        }
        if name == "labeled":
            value["issue_repairs"] = tally.issue_repairs if tally is not None else 0
            value["near_misses"] = self.inputs.collected.near_misses
            value["near_miss_pulls"] = list(near_miss_pulls(self.inputs.collected))
        return value

    def inferred_range(self, overall: dict[tuple[str, str], d.Tally]) -> Document:
        """Two rates and the range between them: reverts alone, a strict rule, and a revert or
        a same-lines repair, a loose one, each with its own interval's outer bound."""
        if not self.inferred:
            return {"on": False}
        low = self.rate(overall.get(("revert", "all")))
        high = self.rate(overall.get(("code", "all")))
        interval = None
        if low is not None and high is not None:
            interval = {"lo": low["lo"], "hi": high["hi"], "level": low["level"]}
        return {"on": True, "low": low, "high": high, "interval": interval}

    def escapes(self, basis: str, held_by: dict[tuple[str, str, str], str]) -> Document:
        """One family's escapes, from that family's links and no other."""
        links = [link for link in self.linked.links if link.basis == basis]
        found = d.escapes(links, landings=self.landings, releases=self.source.releases)
        held: dict[str, int] = {}
        for escape in found.escapes:
            held[escape.release] = held.get(escape.release, 0) + 1
            held_by[(escape.link.repairing, escape.link.repaired, basis)] = escape.release
        return {
            "links": len(found.escapes),
            "releases": [
                {"tag": tag, "held": held.get(tag, 0), "shipped": count}
                for tag, count in found.shipped
            ],
        }

    def periods(self) -> tuple[list[Document], list[Document]]:
        changes = self.inputs.settings.process_changes
        names = [BASELINE, *(change.name for change in changes)]
        # The engine is given `p0`, `p1` and so on: a change's own name may hold a space.
        groups: dict[str, tuple[str, ...]] = {}
        for landing in self.landings:
            # The last period whose start is at or before the landing's time.
            opened = [n + 1 for n, change in enumerate(changes) if change.at <= landing.at]
            index = max(opened, default=0)
            groups[landing.id] = (f"p{index}",)
        found = self.tallies(groups)
        tallies = [found.get(("labeled", f"p{index}")) for index in range(len(names))]
        starts = [None, *(time_text(change.at) for change in changes)]
        periods = [
            {
                "name": name,
                "from": starts[index],
                "to": starts[index + 1] if index + 1 < len(starts) else None,
                "rate": self.rate(tallies[index]),
            }
            for index, name in enumerate(names)
        ]
        counts = [
            (tally.repaired_in_window, tally.matured) if tally is not None else (0, 0)
            for tally in tallies
        ]
        return periods, self.comparisons(counts, names)

    def by_group(self, found: dict[tuple[str, str], d.Tally], groups: list[str]) -> Document:
        return {
            group: {
                "labeled": self.rate(found.get(("labeled", group))) if self.labeled else None,
                "revert": self.rate(found.get(("revert", group))),
                "confirmed": self.rate(found.get(("confirmed", group))),
            }
            for group in groups
        }

    def by_node(self) -> Document | None:
        if not any(landing.nodes for landing in self.landings):
            return None
        found = self.tallies("node")
        return self.by_group(found, list(dict.fromkeys(group for _, group in found)))

    def new_links(self, held_by: dict[tuple[str, str, str], str]) -> list[Document]:
        """Every link no earlier line listed, in the engine's order."""
        listed = {
            (link["from"], link["to"], link["basis"])
            for line in self.before or ()
            for link in line["new_links"]
        }
        pulls = {landing.id: landing.pr for landing in self.landings}
        return [
            {
                "from": link.repairing,
                "to": link.repaired,
                "from_pr": pulls.get(link.repairing),
                "to_pr": pulls.get(link.repaired),
                "basis": link.basis,
                "class": link.cls,
                "days": float(link.days),
                "escape": held_by.get((link.repairing, link.repaired, link.basis)),
            }
            for link in self.linked.links
            if (link.repairing, link.repaired, link.basis) not in listed
        ]


def _word(row: Document, k_a: int, n_a: int, k_b: int, n_b: int, *, q: float) -> str:
    """The word for a comparison. The rows are tried in this order and the first that fits
    wins, so a rise or a fall that holds after Holm's correction is never `too small to tell`."""
    if n_a == 0 or n_b == 0:
        return TOO_SMALL
    sign = k_b * n_a - k_a * n_b
    if row["p_holm"] < q and sign < 0:
        return LOWER
    if row["p_holm"] < q and sign > 0:
        return HIGHER
    # No fall can be caught when there is no repair to fall from, or when Prove answers the
    # largest rise the share not repaired could make: one minus the very share it was given.
    fall = row["smallest_fall"]
    if k_a == 0 or fall is None or fall >= 1.0 - (1 - k_a / n_a):
        return TOO_SMALL
    return NO_CHANGE


# --- the earlier lines of a results file --------------------------------------------------------


def _time(text: str) -> dt.datetime:
    return dt.datetime.fromisoformat(text[:-1]).replace(tzinfo=dt.UTC)


def _is_time(value: object) -> bool:
    if not isinstance(value, str) or _TIME.fullmatch(value) is None:
        return False
    try:
        _time(value)
    except ValueError:
        return False
    return True


def _is_result(value: object) -> bool:
    """A line of this schema whose keys read here are of the document's types. A key this
    version does not know is passed over."""
    if not isinstance(value, dict) or value.get("schema") != RESULT_FORMAT:
        return False
    if not isinstance(value.get("repo"), str) or not isinstance(value.get("branch"), str):
        return False
    if not is_id(value.get("head")) or not _is_time(value.get("as_of")):
        return False
    links = value.get("new_links")
    if not isinstance(links, list):
        return False
    if not all(_is_link(link) for link in links):
        return False
    if "comparisons" not in value:
        return False
    comparisons = value["comparisons"]
    if comparisons is None:
        return True
    if not isinstance(comparisons, list):
        return False
    for held in comparisons:
        if not isinstance(held, dict) or not isinstance(held.get("after"), str):
            return False
        if not _is_time(held.get("at")):
            return False
    return True


def _is_link(value: object) -> bool:
    """An entry of `new_links` with every field there and in the form the document gives it, as
    the dashboard holds it. A field that is not would make a link look new, or not new, wrongly."""
    if not isinstance(value, dict) or not _LINK_KEYS <= value.keys():
        return False
    pulls = (value["from_pr"], value["to_pr"])
    days, escape = value["days"], value["escape"]
    return (
        is_id(value["from"])
        and is_id(value["to"])
        and all(
            pull is None or (type(pull) is int and 1 <= pull <= sys.float_info.max)
            for pull in pulls
        )
        and value["basis"] in d.BASES
        and value["class"] in d.CLASSES
        and type(days) in (int, float)
        and 0 <= days <= sys.float_info.max
        and (escape is None or is_name(escape))
    )


def _earlier_lines(
    earlier: str | bytes | None, *, repo: str, branch: str, head: str
) -> list[Document] | None:
    """The lines of a results file that came before this head's, for this repo and branch; None
    when no file was read. A line of a later schema refuses the file before anything else."""
    if earlier is None:
        return None
    if isinstance(earlier, bytes):
        try:
            earlier = earlier.decode("utf-8")
        except UnicodeDecodeError:
            raise ReportError(RESULTS_FILE, reason="results") from None
    if earlier == "":
        return []
    rows = earlier.split("\n")
    ended = rows[-1] == ""
    if ended:
        rows.pop()

    values: list[Any] = []
    for row in rows:
        try:
            value = json.loads(row, object_pairs_hook=once)
        except (ValueError, RecursionError):
            value = None
        if isinstance(value, dict) and isinstance(value.get("schema"), str):
            found = _SCHEMA.fullmatch(value["schema"])
            if found is not None and found.group(1) != "1":
                raise ReportError(NEWER_RESULTS, reason="newer_results")
        values.append(value)
    if not ended:
        raise ReportError(RESULTS_FILE, reason="results")
    for number, value in enumerate(values, start=1):
        if not _is_result(value):
            raise ReportError(results_line(number), reason="results")

    lines: list[Document] = []
    for value in values:
        if value["repo"].lower() != repo.lower() or value["branch"] != branch:
            continue
        if value["head"] == head:
            break
        lines.append(value)
    return lines
