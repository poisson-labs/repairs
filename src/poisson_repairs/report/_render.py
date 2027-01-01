"""`render`: the plain report, from a `Report`'s own document and links."""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Mapping
from typing import Any

from poisson_graph.defects import CLASSES

from poisson_repairs.collect._records import near_miss_pulls, other_repos, setup_not_loaded

from ._candidates import shown
from ._records import TOO_SMALL, Report, waiting

# --- the fixed sentences ------------------------------------------------------------------------
#
# `{days}` is the window with its noun: `1 day`, `30 days`.

NO_RATE = "No change is {days} old yet, so there is no rate."
_NO_GITHUB = "this run did not read GitHub"
_NO_PULL_REQUEST = "no change on this branch is tied to a pull request"
NOT_READ = f"Labeled repairs were not read: {_NO_GITHUB}."
NO_LABELED_NUMBER = (
    "No labeled number is given. A rate of zero would be wrong: with no pull request read, no "
    "Repairs line was seen."
)
NO_PULL_REQUEST = f"Labeled repairs were not read: {_NO_PULL_REQUEST}."
NOT_COMPARED = (
    "Compared once with labeled repairs (Poisson Labs' own repos, 2026-12-11): it found 4 of 31."
)
RULE_LIMITS = (
    "The same-lines rule cannot see a repair that only adds lines, a repair in a file its "
    "target did not touch, or a repair whose title has no fix word."
)
NO_MATURED_SIDE = "Too small to tell: one of the two periods has no change {days} old yet."
NOT_CATCHABLE = (
    "Too small to tell: with these counts even a fall to zero would not have been caught."
)
NO_DAY = "No change has gone a whole day without a repair yet, so there is no share."
NO_CURVE_INTERVAL = "No interval is given for this curve."
NO_RESULTS_FILE = (
    "No results file was read, so this report cannot say when the change was first declared."
)
HINDSIGHT = "This change was declared after it took effect."
NOT_INDEPENDENT = (
    "Changes are not independent trials (one session can produce several), so each interval "
    "is the binomial's and may be too narrow."
)
TOO_YOUNG = "A change younger than {days} is not in any rate."
NEEDS_THE_LINE = "A labeled rate depends on people writing the Repairs line."

FIRST_RATE = (
    "First rate: {day} at the earliest, with a change merged once the oldest is {days} old."
)
WRITE_THE_LINE = (
    "A near miss is not counted. In the pull request's description, write the line as "
    '"Repairs #N", with a capital R and nothing else on it.'
)

RECORD_ONE = (
    "poisson-repairs candidates lists pairs worth a look; poisson-repairs confirm <from> <to> "
    "records a repair this report did not find."
)

WAITING = (
    "Waiting: {pairs} in .poisson/repairs/confirmed.jsonl {are} not committed on the measured "
    "branch yet. A pair counts once it is."
)

NO_PART_HERE = "poisson.toml has no part in a repo named {repo}. "
OTHER_REPOS = "The repos its parts name: {named}."
NO_REPO_NAMED = "None of its parts names a repo."
# It holds nothing of the file: an Action prints the report into a public log.
SETUP_NOT_LOADED = (
    "poisson.toml at the measured commit does not load, so there are no rates by part. To see "
    "what is wrong with it, run poisson-graph downstream --working-tree in its folder."
)

# The one count over Repairs lines, reverts and confirmed pairs. `{changes}` is the matured landings
# with their noun: `1 change`, `230 changes`.

ANY_REPAIR = "Changes that needed a repair"
NOT_IN_THE_LINE = (
    "This number is not in the latest results line: an earlier poisson-repairs wrote it."
)
NO_COUNT = "No change is {days} old yet, so there is no count."
SOME_REPAIRED = (
    "At least {known} of the {changes} at least {days} old needed a repair within {days}. Each "
    "is counted once, whether {evidence} shows it, and the count is only as complete as the "
    "team's records."
)
NONE_REPAIRED = (
    "No {repair} within {days} is on record for the {changes} at least {days} old. That is only "
    "as complete as the team's records."
)
LINES_NOT_READ = "Repairs lines were not read: {why}."

#: The days the curve is printed at, with the window.
CURVE_DAYS = (7, 14)

_FAMILY_NAMES = {
    "labeled": "Labeled",
    "revert": "Revert",
    "confirmed": "Confirmed",
    "inferred": "Inferred",
}

Document = dict[str, Any]


def share(x: float) -> str:
    """A share as a percentage with one decimal place."""
    return format(100 * x, ".1f") + "%"


def points(x: float) -> str:
    """A difference of two shares in points, one decimal place."""
    return format(100 * x, ".1f")


def rate_line(rate: Document) -> str:
    return (
        f"{share(rate['share'])} ({rate['k']} of {rate['n']}), "
        f"{format(100 * rate['level'], 'g')}% interval {share(rate['lo'])} to {share(rate['hi'])}"
    )


def first_day(oldest: dt.datetime, window: int) -> str | None:
    """The day, in UTC, on which a landing of this time is as old as the window; None when it is
    past the last year there is."""
    try:
        return (oldest + dt.timedelta(days=window)).astimezone(dt.UTC).date().isoformat()
    except OverflowError:
        return None


def _counted(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def days_of(window: int) -> str:
    """The window as every sentence writes it: `1 day`, `30 days`."""
    return _counted(window, "day")


def any_repair_line(line: Document) -> str:
    """What one results line says of the changes that needed a repair, each counted once. The
    report asks of its own document and the page of its latest line, so both say the same.

    It says `at least` and gives no share: a repair nobody recorded is not in the count. A line
    without labeled values counts reverts and confirmed pairs alone, and says why."""
    if "any_repair" not in line:  # a line of 0.1.2 or earlier
        return NOT_IN_THE_LINE
    known, matured = line["any_repair"]["known"], line["landings"]["matured"]
    days = days_of(line["window_days"])
    if matured == 0:
        return NO_COUNT.format(days=days)
    if line["labeled"] is not None:
        repair, evidence, unread = "repair", "a Repairs line, a revert or a confirmed pair", ""
    else:
        repair, evidence = "revert or confirmed pair", "a revert or a confirmed pair"
        # With GitHub read, labeled values are withheld for one reason alone.
        why = _NO_PULL_REQUEST if line["github"] == "read" else _NO_GITHUB
        unread = " " + LINES_NOT_READ.format(why=why)
    sentence = SOME_REPAIRED if known else NONE_REPAIRED
    told = sentence.format(
        known=known,
        changes=_counted(matured, "change"),
        days=days,
        repair=repair,
        evidence=evidence,
    )
    return told + unread


def render(report: Report) -> str:
    """The plain report as one text ending in a newline."""
    if not isinstance(report, Report):
        raise TypeError("report is not a Report")
    return _Page(report).text()


def render_titled(report: Report, titles: Mapping[str, str]) -> str:
    """The plain report for a terminal: each repair is followed by the titles of its two changes.
    `titles` has one for each landing a printed link names. A title is text from the repository
    and goes through `shown`."""
    return _Page(report, titles).text()


class _Page:
    def __init__(self, report: Report, titles: Mapping[str, str] | None = None) -> None:
        self.report = report
        self.titles = titles
        self.doc: Document = json.loads(report.line)
        self.window: int = self.doc["window_days"]
        self.read: bool = self.doc["github"] == "read"
        # With no labeled block there is no labeled value anywhere in the document.
        self.labeled: bool = self.doc["labeled"] is not None
        self.withheld = NOT_READ if not self.read else NO_PULL_REQUEST
        landings = report.inputs.collected.document.landings
        self.pulls = {landing.id: landing.pr for landing in landings}

    # --- small parts -----------------------------------------------------------------------------

    def say(self, sentence: str) -> str:
        return sentence.replace("{days}", days_of(self.window))

    def rate(self, rate: Document | None) -> str:
        return rate_line(rate) if rate is not None else self.say(NO_RATE)

    def landing(self, ident: str) -> str:
        pull = self.pulls.get(ident)
        return ident if pull is None else f"{ident} (#{pull})"

    # --- the blocks ------------------------------------------------------------------------------

    def text(self) -> str:
        blocks = [
            self.first(),
            [ANY_REPAIR, any_repair_line(self.doc)],
            self.family("Labeled repairs", "labeled"),
            self.family("Reverts", "revert"),
            self.family("Confirmed links", "confirmed"),
            self.inferred(),
            self.escapes(),
            self.curve(),
            self.periods(),
            self.groups("By class", {cls: self.doc["by_class"][cls] for cls in CLASSES}),
            self.by_node(),
            self.suggested(),
            self.limits(),
        ]
        return "\n\n".join("\n".join(block) for block in blocks if block) + "\n"

    def first(self) -> list[str]:
        doc = self.doc
        lines = [
            "Repairs report",
            f"Repo: {doc['repo']}",
            f"Branch: {doc['branch']}",
            f"Head: {doc['head']}",
            f"As of: {doc['as_of']}",
            f"Window: {days_of(self.window)}",
            f"Landings: {doc['landings']['all']}",
            f"Matured landings: {doc['landings']['matured']}",
        ]
        day = self.first_day()
        if day is not None:
            lines.append(self.say(FIRST_RATE).replace("{day}", day))
        if doc["landings"]["with_pr"] is not None:
            lines.append(f"Landings tied to a pull request: {doc['landings']['with_pr']}")
        return lines

    def first_day(self) -> str | None:
        """The day the oldest landing is as old as the window, while no landing has matured. No
        rate can come before a landing dated then: ages are counted to the newest landing."""
        if self.doc["landings"]["matured"]:
            return None
        landings = self.report.inputs.collected.document.landings
        return first_day(min(landing.at for landing in landings), self.window)

    def family(self, heading: str, name: str) -> list[str]:
        value = self.doc[name]
        if value is None:
            return [heading, self.withheld, NO_LABELED_NUMBER]
        rate = value["rate"]
        lines = [heading]
        lines.append("Defect rate: " + rate_line(rate) if rate is not None else self.say(NO_RATE))
        landings = self.doc["landings"]["all"]
        repair_share = (
            f"Repair share: {share(value['repairing'] / landings)} "
            f"({value['repairing']} of {landings})"
        )
        if name == "labeled":
            repair_share += f"; naming an issue: {value['issue_repairs']}"
        lines.append(repair_share)

        links = [link for link in self.report.linked.links if link.basis == name]
        unresolved = [line for line in self.report.linked.unresolved if line.basis == name]
        lines.append(f"Links: {len(links)}")
        reasons = ", ".join(
            f"{reason} {count}" for reason, count in value["unresolved"].items() if count
        )
        lines.append(f"Unresolved lines: {len(unresolved)}" + (f" ({reasons})" if reasons else ""))
        if name == "labeled":
            pulls = ", ".join(f"#{n}" for n in near_miss_pulls(self.report.inputs.collected))
            lines.append(f"Near misses: {value['near_misses']}" + (f" ({pulls})" if pulls else ""))
            if value["near_misses"]:
                lines.append(WRITE_THE_LINE)
        if name == "confirmed":
            count = waiting(self.report.inputs)
            if count:
                pairs, are = ("1 pair", "is") if count == 1 else (f"{count} pairs", "are")
                lines.append(WAITING.format(pairs=pairs, are=are))
            if not links:
                lines.append(RECORD_ONE)
        for link in links:
            lines.append(
                f"{self.landing(link.repairing)} repaired {self.landing(link.repaired)} "
                f"after {format(link.days, '.1f')} days"
            )
            if self.titles is not None:
                lines.append(f"  Later:   {shown(self.titles[link.repairing])}")
                lines.append(f"  Earlier: {shown(self.titles[link.repaired])}")
        for line in unresolved:
            target = line.target
            if line.reason == "other_repo":
                # Another repo's owner and name stay in the landings document.
                target = "another repo, #" + target.rpartition("#")[2]
            lines.append(f"{self.landing(line.repairing)} names {target}: {line.reason}")
        return lines

    def inferred(self) -> list[str]:
        value = self.doc["inferred"]
        if not value["on"]:
            return []
        lines = ["Inferred from code alone", NOT_COMPARED, RULE_LIMITS]
        if value["interval"] is None:
            lines.append(self.say(NO_RATE))
            return lines
        interval = value["interval"]
        lines.append("Low, reverts alone: " + rate_line(value["low"]))
        lines.append("High, reverts or same-lines repairs: " + rate_line(value["high"]))
        lines.append(
            f"Range: {share(interval['lo'])} to {share(interval['hi'])}, the range between a "
            "strict rule and a loose one, each with its sampling interval"
        )
        return lines

    def escapes(self) -> list[str]:
        lines = ["Escapes"]
        for name, label in _FAMILY_NAMES.items():
            value = self.doc["escapes"][name]
            if value is None:
                continue
            line = f"{label} escapes: {value['links']}"
            for release in value["releases"]:
                if release["held"] or release["shipped"]:
                    line += (
                        f"; {release['tag']} held {release['held']}, shipped {release['shipped']}"
                    )
            lines.append(line)
        return lines

    def curve(self) -> list[str]:
        lines = ["Share repaired by day"]
        curve = self.doc["curve"]
        if curve is None:
            return [*lines, self.withheld]
        last = curve["days"][-1]
        if last == 0:
            # The share within zero days is 0.0% whatever was repaired on the day.
            return [*lines, NO_DAY]
        days = [day for day in dict.fromkeys((*CURVE_DAYS, self.window)) if day <= last]
        for day in days or [last]:
            lines.append(f"By day {day}: {share(curve['repaired_share'][day])}")
        return [*lines, NO_CURVE_INTERVAL]

    def periods(self) -> list[str]:
        if not self.report.inputs.settings.process_changes:
            return []
        lines = ["Periods"]
        if not self.labeled:
            return [*lines, self.withheld]
        for period in self.doc["periods"]:
            if period["from"] is None:
                bounds = f"before {period['to']}"
            elif period["to"] is None:
                bounds = f"from {period['from']}"
            else:
                bounds = f"from {period['from']} to {period['to']}"
            lines.append(f"{period['name']}, {bounds}: {self.rate(period['rate'])}")
        unknown = False
        for item in self.doc["comparisons"]:
            lines.append(f"{item['before']} against {item['after']}: {item['word']}")
            if item["p"] is not None:
                lines.append(
                    f"p {format(item['p'], '.3g')}; after Holm's correction "
                    f"{format(item['p_holm'], '.3g')}"
                )
                difference = item["difference"]
                lines.append(
                    f"Change in the rate: {points(difference['lo'])} to "
                    f"{points(difference['hi'])} points "
                    f"({format(100 * difference['level'], 'g')}% interval)"
                )
            if item["smallest_fall"] is not None:
                lines.append(
                    "Smallest fall this comparison could have caught: "
                    f"{points(item['smallest_fall'])} points"
                )
            if item["word"] == TOO_SMALL:
                lines.append(self.say(NO_MATURED_SIDE) if item["p"] is None else NOT_CATCHABLE)
            if item["hindsight"] is True:
                lines.append(HINDSIGHT)
            unknown = unknown or item["hindsight"] is None
        if unknown:
            lines.append(NO_RESULTS_FILE)
        return lines

    def groups(self, heading: str, groups: Document) -> list[str]:
        lines = [heading]
        for group, rates in groups.items():
            if self.labeled:
                lines.append(f"{group}, labeled: {self.rate(rates['labeled'])}")
            lines.append(f"{group}, reverts: {self.rate(rates['revert'])}")
            lines.append(f"{group}, confirmed: {self.rate(rates['confirmed'])}")
        return lines

    def by_node(self) -> list[str]:
        heading = "By part of the system"
        groups = self.doc["by_node"]
        if groups is None:
            if setup_not_loaded(self.report.inputs.collected):
                return [heading, SETUP_NOT_LOADED]
            elsewhere = other_repos(self.report.inputs.collected)
            if elsewhere is None:
                return []
            repo, named = elsewhere
            rest = OTHER_REPOS.format(named=", ".join(named)) if named else NO_REPO_NAMED
            return [heading, NO_PART_HERE.format(repo=repo) + rest]
        ordered = {name: rates for name, rates in groups.items() if name != "(none)"}
        if "(none)" in groups:
            ordered["(none)"] = groups["(none)"]
        return self.groups(heading, ordered)

    def suggested(self) -> list[str]:
        if not self.report.suggested:
            return []
        return [
            "Suggested, not counted",
            *(
                f"{self.landing(repairing)} may repair {self.landing(repaired)}"
                for repairing, repaired in self.report.suggested
            ),
        ]

    def limits(self) -> list[str]:
        return ["Limits", NOT_INDEPENDENT, self.say(TOO_YOUNG), NEEDS_THE_LINE]
