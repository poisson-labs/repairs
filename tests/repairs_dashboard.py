"""Results lines, by-model documents and cost documents written by hand for the dashboard's
tests, the ways a test calls the dashboard, and a reader of the page it writes.

Every document here is made by the test, key by key, in the shapes the commands are documented
to write. No real results file, log or session record is opened. A rate's bounds are Wilson's
formula written out below, so no test of the page needs Poisson Prove: the page only prints the
numbers a line holds.

The page is read with the standard library's `html.parser`, which reports every tag and
attribute name in lower case.
"""

from __future__ import annotations

import copy
import datetime as dt
import html.parser
import json
import math
import os
import re
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

import repairs_local as lv
import repairs_report as r
import repairs_world as w

# --- what the dashboard is documented to hold -----------------------------------------------------

RESULT = "poisson-repairs.result/1"
BY_MODEL = "poisson-repairs.by-model/1"
COST = "poisson-repairs.cost/1"

NAMES = ("DASHBOARD_REASONS", "PRIVATE_LINE", "DashboardError", "Results", "Written", "load_results", "load_private", "render", "write")
REASONS = (
    "missing", "unreadable", "results", "newer_results", "empty", "several", "series", "kind", "private", "newer_private",
    "mismatch", "checkout", "out",
)
PRIVATE_LINE = "Private: holds model data"

MISSING = "The file given to {option} was not found."
UNREADABLE = "The file given to {option} could not be opened."
BAD_LINE = "The results file cannot be read at line {n}."
NO_NEWLINE = "The results file does not end in a newline, so its last line is not whole."
NEWER_LINE = "Line {n} of the results file was written by a newer poisson-repairs; upgrade to read it."
EMPTY = "The results file has no line for this repo and branch."
NO_DAY = "No change has gone a whole day without a repair yet, so there is no share."
EMPTY_FILE = "The results file is empty: fetch the results branch and write the file from it again."
SEVERAL = "The results file holds more than one repo or branch; pass --repo and --branch. It holds: {pairs}."
BRANCHES = "The results file holds more than one branch; pass --branch. It holds: {pairs}."
SERIES = "--repo must be owner/name and --branch a branch name."
KIND = {
    "--from": "The file given to --from is not a results file.",
    "--private": "The file given to --private is not a by-model document.",
    "--cost": "The file given to --cost is not a cost document.",
}
PRIVATE = "The file given to {option} cannot be read."
NEWER_PRIVATE = "The file given to {option} was written by a newer poisson-repairs; upgrade to read it."
MISMATCH = "The file given to {option} is for another repo or branch."
CHECKOUT = "A private dashboard is not written inside a git checkout; pass --out a path outside it."
OUT = "The dashboard could not be written; the folder given to --out must exist and be writable."
OUT_IS_INPUT = "--out names a file that is also an input."

#: The option each kind of private document is given to.
OPTION = {"by-model": "--private", "cost": "--cost"}

WROTE = "Wrote the dashboard from {n} results lines.\n"
WROTE_PRIVATE = "Wrote the private dashboard from {n} results lines. It holds model data: keep it out of any repo.\n"

#: The dashboard's own sentences.
D = {
    1: "Labeled, revert, confirmed and inferred repairs are counted apart; no number on this page adds two of them. The first section counts a change once, whether a Repairs line, a revert or a confirmed pair shows its repair.",
    2: "Each point is one results line, counted as of its own head. A line for a head that a rewritten history dropped stays in the file and on the charts.",
    3: "The window changed where marked; rates on either side are not comparable.",
    4: "Under a subscription this is what the tokens would have cost at list prices, not what was paid.",
    5: "The range runs from the low rate's interval to the high rate's. It is not a bound on the true rate: the same-lines rule misses repairs it cannot see.",
    6: "The latest results line was computed with inference off.",
}
sentence = r.sentence

FIRST = lv.FIRST
SECOND = lv.SECOND

UNRESOLVED = ("self", "issue", "not_merged", "not_on_branch", "later", "unknown", "other_repo")
CLASSES = ("product", "tests_ci", "docs")
BASES = ("labeled", "revert", "inferred", "confirmed")
RESULT_WORDS = ("too small to tell", "lower", "higher", "no significant change")
MODEL_WORDS = ("lower", "higher", "too small to tell", "no significant difference")
UNATTRIBUTED = ("no_pull_request", "no_session", "several_build_of", "several_sessions", "no_model")
KINDS = ("spec", "tests", "build", "release", "fix", "review", "docs", "run", "unknown")

#: Every section, in the page's order: its id and its heading.
SECTIONS = (
    ("any-repair", "Changes that needed a repair"), ("labeled", "Labeled repairs"), ("revert", "Reverts"), ("confirmed", "Confirmed links"),
    ("inferred", "Inferred from code alone"), ("escapes", "Escapes"), ("curve", "Share repaired by day"),
    ("periods", "Periods"), ("by-class", "By class"), ("by-node", "By part of the system"),
    ("by-model", "Rate by model"), ("cost", "Cost per shipped release"), ("lines", "Every results line"),
    ("links", "Links"), ("limits", "Limits"),
)
HEADING = dict(SECTIONS)
ALWAYS = ("any-repair", "labeled", "revert", "confirmed", "escapes", "curve", "by-class", "lines", "links", "limits")
FAMILIES = ("labeled", "revert", "confirmed")

POLICY = "default-src 'none'; style-src 'unsafe-inline'"
ELEMENTS = (
    "html", "head", "meta", "title", "style", "body", "header", "main", "section", "h1", "h2", "h3", "p", "ul", "li", "table",
    "caption", "thead", "tbody", "tr", "th", "td", "code", "details", "summary", "svg", "g", "path", "line", "text",
)
ATTRIBUTES = (
    "lang", "charset", "http-equiv", "content", "name", "id", "class", "scope", "colspan", "role", "aria-labelledby", "viewbox",
    "width", "height", "d", "x", "y", "x1", "y1", "x2", "y2", "text-anchor",
)
ADDRESS_ATTRIBUTES = (
    "src", "srcset", "href", "xlink:href", "poster", "data", "background", "action", "formaction", "ping", "manifest", "cite",
    "longdesc", "usemap",
)
NO_ELEMENTS = (
    "base", "link", "form", "iframe", "frame", "object", "embed", "img", "picture", "source", "video", "audio", "track", "script",
    "noscript", "template", "a",
)
#: No word of the page's own text or markup is one of these, in any case (`top` but as the header's id).
NO_WORDS = ("rank", "score", "grade", "badge", "best", "worst", "winner", "leader", "medal", "top")
#: No class name or id holds one of these (`top` but as the header's id).
NO_NAMES = ("rank", "score", "grade", "badge", "best", "worst", "top", "good", "bad", "pass", "fail")
CHART_START = '<svg class="chart" viewBox="0 0 720 240"'

HEADER_ROWS = (
    "Repo", "Branch", "Head", "As of", "Window", "Changes merged", "Changes at least {W} days old", "Tied to a pull request",
    "Results lines", "Computed with",
)

BASE = dt.datetime(2026, 11, 1, 12, tzinfo=dt.timezone.utc)
DAY = dt.timedelta(days=1)
HOUR = dt.timedelta(hours=1)
MIB = 1024 * 1024

OPUS, SONNET, HAIKU = lv.OPUS, lv.SONNET, lv.HAIKU
ident = r.ident


def dash() -> Any:
    """`poisson_repairs.dashboard`, imported when a test asks for it."""
    import poisson_repairs.dashboard as dashboard

    return dashboard


# --- numbers as the page writes them --------------------------------------------------------------


def share(x: float) -> str:
    return format(100 * x, ".1f") + "%"


def points(x: float) -> str:
    return format(100 * x, ".1f") + " points"


def p_value(p: float) -> str:
    return format(p, ".3g")


def dollars(usd: float) -> str:
    return "$" + format(usd, ",.2f")


def difference(value: Mapping[str, float]) -> str:
    return f"{format(100 * value['lo'], '.1f')} to {format(100 * value['hi'], '.1f')} points, {format(100 * value['level'], 'g')}% interval"


def rate_line(rate: Mapping[str, Any]) -> str:
    """A rate line, from the numbers the rate itself holds."""
    return f"{share(rate['share'])} ({rate['k']} of {rate['n']}), {format(100 * rate['level'], 'g')}% interval {share(rate['lo'])} to {share(rate['hi'])}"


def stamp(at: dt.datetime) -> str:
    """A time as a line writes it: whole seconds, with six digits of fraction only when the
    microsecond is not zero."""
    at = at.astimezone(dt.timezone.utc)
    return at.strftime("%Y-%m-%dT%H:%M:%S") + (f".{at.microsecond:06d}" if at.microsecond else "") + "Z"


def instant(text: str) -> dt.datetime:
    return dt.datetime.strptime(text, "%Y-%m-%dT%H:%M:%S.%fZ" if "." in text else "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)


# --- a results line, written by hand --------------------------------------------------------------


def rate(k: int, n: int, *, level: float = 0.95) -> dict[str, Any] | None:
    """A rate: null when `n` is 0, else the counts, the share and Wilson's bounds at 95%."""
    if n == 0:
        return None
    z = 1.959963984540054
    p = k / n
    middle = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return {"k": k, "n": n, "share": p, "lo": max(0.0, middle - half), "hi": min(1.0, middle + half), "level": level, "method": "wilson"}


def family(k: int, n: int, *, repairing: int = 6, repaired: int = 7, in_window: int | None = None, unresolved: Mapping[str, int] | None = None, labeled: bool = False, issue_repairs: int = 2, near_misses: int = 1) -> dict[str, Any]:
    made: dict[str, Any] = {
        "repairing": repairing, "repaired": repaired, "repaired_in_window": k if in_window is None else in_window, "rate": rate(k, n),
        "unresolved": {reason: 0 for reason in UNRESOLVED} | dict(unresolved or {}),
    }
    if labeled:
        made |= {"issue_repairs": issue_repairs, "near_misses": near_misses, "near_miss_pulls": []}
    return made


def escapes(links: int = 0, releases: Iterable[tuple[str, int, int]] = ()) -> dict[str, Any]:
    return {"links": links, "releases": [{"tag": tag, "held": held, "shipped": shipped} for tag, held, shipped in releases]}


def curve(shares: Sequence[float]) -> dict[str, Any]:
    return {"family": "labeled", "days": list(range(len(shares))), "repaired_share": list(shares)}


def period(name: str, start: str | None, end: str | None, k: int, n: int) -> dict[str, Any]:
    return {"name": name, "from": start, "to": end, "rate": rate(k, n)}


def comparison(before: str, after: str, at: str, *, word: str = "no significant change", p: float | None = 0.25, p_holm: float | None = 0.5, lo: float | None = -0.125, hi: float = 0.0625, smallest_fall: float | None = 0.075, first_seen: str | None = None, hindsight: bool | None = False) -> dict[str, Any]:
    return {
        "before": before, "after": after, "at": at, "p": p, "p_holm": p_holm,
        "difference": None if lo is None else {"lo": lo, "hi": hi, "level": 0.95}, "smallest_fall": smallest_fall, "word": word,
        "first_seen": at if first_seen is None and hindsight is not None else first_seen, "hindsight": hindsight,
    }


def link(repairing: int, repaired_: int, *, basis: str = "labeled", cls: str = "product", days: float = 3.0, escape: str | None = None, from_pr: int | None = None, to_pr: int | None = None) -> dict[str, Any]:
    return {"from": ident(repairing), "to": ident(repaired_), "from_pr": from_pr, "to_pr": to_pr, "basis": basis, "class": cls, "days": days, "escape": escape}


def inferred_on(low: tuple[int, int] | None = (3, 40), high: tuple[int, int] | None = (9, 40)) -> dict[str, Any]:
    """`inferred` with inference on; with `low` None, a line with no matured landing."""
    if low is None or high is None:
        return {"on": True, "low": None, "high": None, "interval": None}
    a, b = rate(*low), rate(*high)
    assert a is not None and b is not None
    return {"on": True, "low": a, "high": b, "interval": {"lo": a["lo"], "hi": b["hi"], "level": 0.95}}


def line(place: int = 0, **changes: Any) -> dict[str, Any]:
    """One whole results line with GitHub read, inference off, no release, no process change and
    no node. `place` gives it its head and its `as_of` (a day apart); `changes` replace keys."""
    made: dict[str, Any] = {
        "schema": RESULT, "repo": "acme/shop", "branch": "main", "head": ident(place), "as_of": stamp(BASE + place * DAY),
        "window_days": 30, "min_lines": 3,
        "versions": {"poisson-repairs": "0.1.0", "poisson-graph": "0.2.0", "poisson-prove": "0.7.0"},
        "github": "read",
        "landings": {"all": 120, "matured": 40, "with_pr": 90, "oldest": stamp(BASE - 90 * DAY)},
        "labeled": family(5, 40, repairing=11, repaired=9, labeled=True),
        "revert": family(2, 40, repairing=4, repaired=3),
        "confirmed": family(1, 40, repairing=2, repaired=1),
        "inferred": {"on": False},
        "escapes": {"labeled": escapes(), "revert": escapes(), "confirmed": escapes(), "inferred": None},
        "curve": curve([round(0.004 * day, 3) for day in range(31)]),
        "periods": [period("baseline", None, None, 5, 40)],
        "comparisons": [],
        "by_class": {cls: {"labeled": rate(5 - i, 40 - i), "revert": rate(2 - i, 40 - i), "confirmed": rate(1, 40 - i)} for i, cls in enumerate(CLASSES)},
        "by_node": None,
        "new_links": [],
    }
    assert set(changes) <= {*made, "any_repair"}, sorted(set(changes) - set(made))
    made.update(copy.deepcopy(changes))
    made.setdefault("any_repair", {"known": min(made["landings"]["matured"], sum((made[name] or {"repaired_in_window": 0})["repaired_in_window"] for name in FAMILIES))})
    return made


def not_read(made: dict[str, Any]) -> dict[str, Any]:
    """The same line as a run that did not read GitHub writes it: every labeled value null."""
    made = copy.deepcopy(made)
    made["github"] = "not_read"
    made["labeled"] = made["curve"] = made["periods"] = made["comparisons"] = None
    made["landings"]["with_pr"] = None
    made["escapes"]["labeled"] = None
    for group in (made["by_class"], made["by_node"] or {}):
        for pair in group.values():
            pair["labeled"] = None
    made["any_repair"] = {"known": min(made["landings"]["matured"], made["revert"]["repaired_in_window"] + made["confirmed"]["repaired_in_window"])}
    return made


def put(value: Any, path: str, new: Any) -> Any:
    """Set the value at `path` (keys and list places joined by dots) and return the whole."""
    *way, last = [int(part) if part.lstrip("-").isdigit() else part for part in path.split(".")]
    here = value
    for part in way:
        here = here[part]
    here[last] = new
    return value


def drop(value: Any, path: str) -> Any:
    *way, last = [int(part) if part.lstrip("-").isdigit() else part for part in path.split(".")]
    here = value
    for part in way:
        here = here[part]
    del here[last]
    return value


def get(value: Any, path: str) -> Any:
    for part in path.split("."):
        value = value[int(part) if part.lstrip("-").isdigit() else part]
    return value


def changed(made: dict[str, Any], **paths: Any) -> dict[str, Any]:
    """A copy of `made` with each path (dots written as `__`) set."""
    made = copy.deepcopy(made)
    for path, new in paths.items():
        put(made, path.replace("__", "."), new)
    return made


def dumps(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False)


def text(lines: Iterable[Mapping[str, Any] | bytes | str]) -> bytes:
    """A results file: each line as `append` writes one, or the bytes a test gives in its place."""
    out = b""
    for item in lines:
        out += (item if isinstance(item, bytes) else item.encode("utf-8") if isinstance(item, str) else dumps(item).encode("ascii")) + b"\n"
    return out


# --- the two private documents, written by hand ---------------------------------------------------


def row(kind: str, model: str, k: int, n: int, *, landings: int | None = None, by_record: int | None = None, by_log: int = 0) -> dict[str, Any]:
    landings = n + 3 if landings is None else landings
    return {
        "kind": kind, "model": model, "landings": landings, "matured": n, "repaired_in_window": k, "rate": rate(k, n),
        "by_record": landings - by_log if by_record is None else by_record, "by_log": by_log,
    }


def pair(kind: str, a: str, b: str, *, word: str = "no significant difference", p: float = 0.25, p_holm: float = 0.5, lo: float = -0.125, hi: float = 0.0625, smallest: float | None = 0.075) -> dict[str, Any]:
    return {"kind": kind, "a": a, "b": b, "p": p, "p_holm": p_holm, "difference": {"lo": lo, "hi": hi, "level": 0.95}, "smallest_difference": smallest, "word": word}


def by_model(**changes: Any) -> dict[str, Any]:
    made: dict[str, Any] = {
        "schema": BY_MODEL, "repo": "shop", "branch": "main", "head": ident(0), "as_of": stamp(BASE), "window_days": 30,
        "versions": {"poisson-repairs": "0.1.0", "poisson-graph": "0.2.0", "poisson-prove": "0.7.0"},
        "rows": [row("build", OPUS, 4, 30), row("build", SONNET, 2, 25), row("fix", OPUS, 0, 0)],
        "unattributed": {"landings": 13, "matured": 8, "repaired_in_window": 1, "reasons": {"no_pull_request": 0, "no_session": 13, "several_build_of": 0, "several_sessions": 0, "no_model": 0}},
        "comparisons": [pair("build", OPUS, SONNET)],
    }
    assert set(changes) <= set(made), sorted(set(changes) - set(made))
    made.update(copy.deepcopy(changes))
    return made


def empty_by_model(**changes: Any) -> dict[str, Any]:
    """The document of a landings document with no landing."""
    return by_model(**({"head": None, "as_of": None, "rows": [], "comparisons": [], "unattributed": {"landings": 0, "matured": 0, "repaired_in_window": 0, "reasons": {}}} | changes))


def release(tag: str, usd: float | None, *, sessions: int = 2, at_least: bool = False, by_cost_record: int | None = None, by_price_table: int = 0, partly_priced: int = 0, unpriced: int = 0, also_elsewhere: int = 0) -> dict[str, Any]:
    return {
        "tag": tag, "usd": usd, "at_least": at_least, "sessions": sessions,
        "by_cost_record": sessions - by_price_table - unpriced if by_cost_record is None else by_cost_record,
        "by_price_table": by_price_table, "partly_priced": partly_priced, "unpriced": unpriced, "also_elsewhere": also_elsewhere,
    }


def cost(**changes: Any) -> dict[str, Any]:
    made: dict[str, Any] = {"schema": COST, "repo": "shop", "prices": "list", "releases": [release("v0.1.0", 1234.5), release("v0.2.0", 7.25, sessions=3)], "unreleased_landings": 4}
    assert set(changes) <= set(made), sorted(set(changes) - set(made))
    made.update(copy.deepcopy(changes))
    return made


def blob(document: Mapping[str, Any], *, indent: int | None = None, newline: bool = True) -> bytes:
    """A by-model or cost document as its command writes it; or over several lines, or with no
    final newline."""
    return (json.dumps(document, sort_keys=True, ensure_ascii=True, allow_nan=False, indent=indent) + ("\n" if newline else "")).encode("ascii")


# --- calling the dashboard ------------------------------------------------------------------------


def data_of(lines: Any) -> bytes:
    return lines if isinstance(lines, (bytes, str)) else text(lines)


def load(lines: Any, *, repo: str | None = None, branch: str | None = None) -> Any:
    return dash().load_results(data_of(lines), repo=repo, branch=branch)


def private(document: Mapping[str, Any] | bytes | None, kind: str) -> Any:
    if document is None:
        return None
    return dash().load_private(document if isinstance(document, bytes) else blob(document), kind=kind)


def html_of(lines: Any, *, by_model: Any = None, cost: Any = None, repo: str | None = None, branch: str | None = None) -> str:
    """The page for these lines and documents, through the three calls."""
    got = dash().render(load(lines, repo=repo, branch=branch), by_model=private(by_model, "by-model"), cost=private(cost, "cost"))
    assert type(got) is str
    return got


def page(lines: Any, **more: Any) -> Page:
    return Page(html_of(lines, **more))


def refusal(call: Callable[[], Any]) -> tuple[str, str]:
    """Run `call`, which must be refused: the reason and the sentence of its `DashboardError`."""
    m = dash()
    try:
        call()
    except m.DashboardError as error:
        assert error.reason in REASONS
        assert isinstance(error, Exception)
        return error.reason, str(error)
    raise AssertionError("the call was not refused")


def refuses_line(lines: Any, n: int, *, repo: str | None = None, branch: str | None = None) -> None:
    """The file is refused at line `n`, and the sentence holds nothing else."""
    assert refusal(lambda: load(lines, repo=repo, branch=branch)) == ("results", BAD_LINE.format(n=n))


class Files:
    """The dashboard's inputs as files in a folder that is in no checkout, and a place for the page."""

    def __init__(self, root: Path, lines: Any = None, *, by_model: Any = None, cost: Any = None, name: str = "page.html") -> None:
        self.root = root
        self.inputs = root / "in"
        self.inputs.mkdir(parents=True, exist_ok=True)
        (root / "out").mkdir(exist_ok=True)
        self.source = self.inputs / "results.jsonl"
        self.source.write_bytes(text([line(0), line(1)]) if lines is None else lines if isinstance(lines, bytes) else text(lines))
        self.by_model = self.cost = None
        if by_model is not None:
            self.by_model = self.inputs / "by-model.json"
            self.by_model.write_bytes(by_model if isinstance(by_model, bytes) else blob(by_model))
        if cost is not None:
            self.cost = self.inputs / "cost.json"
            self.cost.write_bytes(cost if isinstance(cost, bytes) else blob(cost))
        self.out = root / "out" / name

    def write(self, *, repo: str | None = None, branch: str | None = None, out: Any = None) -> Any:
        """The call."""
        return dash().write(self.source, out=self.out if out is None else out, by_model=self.by_model, cost=self.cost, repo=repo, branch=branch)

    def args(self, *, out: Any = None) -> list[Any]:
        """The command's words."""
        words: list[Any] = ["dashboard", "--from", self.source, "--out", self.out if out is None else out]
        if self.by_model is not None:
            words += ["--private", self.by_model]
        if self.cost is not None:
            words += ["--cost", self.cost]
        return words

    def run(self, *more: Any, out: Any = None, cwd: Any = None, env: Mapping[str, str] | None = None) -> w.Done:
        """The command, in this process."""
        return lv.run(*self.args(out=out), *more, cwd=self.root if cwd is None else cwd, env=env)

    def page(self) -> Page:
        return Page(self.out.read_bytes().decode("ascii"))


def temporary(folder: Path, known: Iterable[str] = ()) -> list[str]:
    """The entries of `folder` that are none of `known`: what a temporary file would be."""
    return sorted(set(os.listdir(folder)) - set(known))


# --- reading the page -----------------------------------------------------------------------------

VOID = ("meta",)


class Node:
    def __init__(self, tag: str, attrs: Sequence[tuple[str, str | None]], parent: Node | None) -> None:
        self.tag = tag
        self.attrs = list(attrs)
        self.parent = parent
        self.children: list[Node | str] = []

    def get(self, name: str) -> str | None:
        found = [value for key, value in self.attrs if key == name]
        return found[0] if found else None

    @property
    def kids(self) -> list[Node]:
        return [child for child in self.children if isinstance(child, Node)]

    @property
    def text(self) -> str:
        """Every character of text inside, in order."""
        return "".join(child if isinstance(child, str) else child.text for child in self.children)

    @property
    def own(self) -> str:
        """The text directly inside, without that of the elements inside."""
        return "".join(child for child in self.children if isinstance(child, str))

    def walk(self) -> list[Node]:
        found = [self]
        for child in self.kids:
            found += child.walk()
        return found

    def all(self, tag: str, cls: str | None = None) -> list[Node]:
        return [node for node in self.walk()[1:] if node.tag == tag and (cls is None or node.get("class") == cls)]

    def one(self, tag: str, cls: str | None = None) -> Node:
        found = self.all(tag, cls)
        assert len(found) == 1, (tag, cls, len(found))
        return found[0]

    def tags(self) -> list[str]:
        return [child.tag for child in self.kids]

    def inside(self, tag: str) -> bool:
        here = self.parent
        while here is not None:
            if here.tag == tag:
                return True
            here = here.parent
        return False

    def __repr__(self) -> str:
        return f"<{self.tag} {self.attrs}>"


class _Reader(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.top = Node("#document", [], None)
        self.here = self.top
        self.declarations: list[str] = []
        self.other: list[str] = []

    def handle_decl(self, decl: str) -> None:
        self.declarations.append(decl)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = Node(tag, attrs, self.here)
        self.here.children.append(node)
        if tag not in VOID:
            self.here = node

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.here.children.append(Node(tag, attrs, self.here))

    def handle_endtag(self, tag: str) -> None:
        assert tag not in VOID, tag
        assert self.here.tag == tag, f"</{tag}> closes <{self.here.tag}>"
        assert self.here.parent is not None
        self.here = self.here.parent

    def handle_data(self, data: str) -> None:
        self.here.children.append(data)

    def handle_comment(self, data: str) -> None:
        self.other.append("comment")

    def handle_pi(self, data: str) -> None:
        self.other.append("processing instruction")

    def unknown_decl(self, data: str) -> None:
        self.other.append("declaration")


class Table:
    def __init__(self, node: Node) -> None:
        self.node = node
        captions = [child for child in node.kids if child.tag == "caption"]
        self.caption = captions[0].text if captions else None
        found = [tr for tr in node.walk() if tr.tag == "tr"]
        for tr in found:
            assert set(tr.tags()) <= {"th", "td"}, tr.tags()
        heads = [tr for tr in found if tr.kids and all(cell.tag == "th" and cell.get("scope") != "row" for cell in tr.kids)]
        self.head = [cell.text for cell in heads[0].kids] if heads else []
        assert len(heads) <= 1, "a table has one row of headings"
        self.cells = [tr.kids for tr in found if tr not in heads]
        self.rows = [[cell.text for cell in cells] for cells in self.cells]

    def column(self, heading: str) -> list[str]:
        place = self.head.index(heading)
        return [cells[place] for cells in self.rows]

    def records(self) -> list[dict[str, str]]:
        for cells in self.rows:
            assert len(cells) == len(self.head), (self.head, cells)
        return [dict(zip(self.head, cells)) for cells in self.rows]


class Page:
    """A page the dashboard wrote, parsed."""

    def __init__(self, raw: str) -> None:
        assert isinstance(raw, str)
        self.raw = raw
        reader = _Reader()
        reader.feed(raw)
        reader.close()
        assert reader.here is reader.top, f"<{reader.here.tag}> is never closed"
        assert reader.other == [], reader.other
        self.declarations = reader.declarations
        self.document = reader.top
        tops = self.document.kids
        assert [node.tag for node in tops] == ["html"], [node.tag for node in tops]
        self.html = tops[0]
        assert self.html.tags() == ["head", "body"], self.html.tags()
        self.head, self.body = self.html.kids
        self.nodes = self.html.walk()

    # the frame
    @property
    def title(self) -> str:
        return [node for node in self.head.kids if node.tag == "title"][0].text

    @property
    def style(self) -> str:
        return "".join(node.text for node in self.nodes if node.tag == "style")

    @property
    def header(self) -> Node:
        return self.body.kids[0]

    @property
    def main(self) -> Node:
        return self.body.kids[1]

    def facts(self) -> list[tuple[str, str]]:
        """The header's table of facts: each row's heading and value."""
        table = self.header.one("table")
        found = []
        for tr in table.all("tr"):
            assert tr.tags() == ["th", "td"], tr.tags()
            th, td = tr.kids
            assert th.attrs == [("scope", "row")], th.attrs
            found.append((th.text, td.text))
        return found

    def fact(self, name: str) -> str:
        return dict(self.facts())[name]

    # the sections
    def sections(self) -> list[tuple[str | None, str]]:
        found = []
        for node in self.main.kids:
            assert node.tag == "section", node.tag
            assert node.kids and node.kids[0].tag == "h2", (node.get("id"), node.tags())
            found.append((node.get("id"), node.kids[0].text))
        return found

    def ids(self) -> list[str | None]:
        return [found for found, _ in self.sections()]

    def has(self, section: str) -> bool:
        return section in self.ids()

    def section(self, section: str) -> Node:
        found = [node for node in self.main.kids if node.get("id") == section]
        assert len(found) == 1, (section, self.ids())
        return found[0]

    def paragraphs(self, section: str) -> list[str]:
        return [node.text for node in self.section(section).all("p")]

    def tables(self, section: str) -> list[Table]:
        return [Table(node) for node in self.section(section).all("table")]

    def table(self, section: str, place: int = 0) -> Table:
        return self.tables(section)[place]

    def charts(self, section: str | None = None) -> list[Node]:
        return [node for node in (self.nodes if section is None else self.section(section).walk()) if node.tag == "svg"]

    def chart(self, section: str) -> Node:
        found = self.charts(section)
        assert len(found) == 1, (section, len(found))
        return found[0]

    # text
    def texts(self) -> list[str]:
        """Every run of text of the page outside `<style>`."""
        found: list[str] = []
        for node in [self.document, *self.nodes]:
            if node.tag != "style":
                found += [child for child in node.children if isinstance(child, str)]
        return found

    def seen(self) -> str:
        """All the text a reader sees: everything outside `<style>`, joined by a line end."""
        return "\n".join(self.texts())

    def words(self) -> list[str]:
        """The page's words: runs of ASCII letters in its text outside `<style>`, and in the
        values of `id` and `class`, in lower case."""
        found = re.findall(r"[A-Za-z]+", self.seen())
        for node in self.nodes:
            for name in ("id", "class"):
                found += re.findall(r"[A-Za-z]+", node.get(name) or "")
        return [word.lower() for word in found]

    def attribute_values(self) -> list[tuple[str, str, str]]:
        return [(node.tag, key, value or "") for node in self.nodes for key, value in node.attrs]


# --- a chart --------------------------------------------------------------------------------------


def fx(value: float) -> str:
    return format(value, ".1f")


def paths(svg: Node) -> list[tuple[str | None, str]]:
    """Each `<path>` of a chart, in order: its class and its `d`."""
    return [(node.get("class"), node.get("d") or "") for node in svg.all("path")]


def path(svg: Node, cls: str) -> str:
    found = [d for name, d in paths(svg) if name == cls]
    assert len(found) == 1, (cls, paths(svg))
    return found[0]


def labels(svg: Node, cls: str) -> list[str]:
    return [node.text for node in svg.all("text", cls)]


def marks(svg: Node, cls: str) -> list[str]:
    """The x of each upright `<line>` of this class, each running from y 20 to y 200."""
    found = []
    for node in svg.all("line", cls):
        assert node.get("x1") == node.get("x2"), node.attrs
        assert sorted((node.get("y1"), node.get("y2")), key=lambda v: float(v or 0)) == ["20.0", "200.0"], node.attrs
        found.append(node.get("x1") or "")
    return found


def well_spaced(d: str) -> bool:
    """A `d` is commands and numbers, each separated by one space, with no comma."""
    return all(re.fullmatch(r"[MLHVh]|-?\d+\.\d|0", part) for part in d.split(" ")) if d else True


def ordered(lines: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """The lines in time order: `as_of` as an instant, then place in the file."""
    return [made for _, made in sorted(enumerate(lines), key=lambda found: (instant(found[1]["as_of"]), found[0]))]


def xs(lines: Sequence[Mapping[str, Any]]) -> list[float]:
    """The x of each line, in time order."""
    times = [instant(made["as_of"]) for made in ordered(lines)]
    first, last = times[0], times[-1]
    return [380.0 if first == last else 60 + 640 * ((at - first) / (last - first)) for at in times]


def x_at(lines: Sequence[Mapping[str, Any]], when: str) -> float:
    times = [instant(made["as_of"]) for made in ordered(lines)]
    first, last = times[0], times[-1]
    return 380.0 if first == last else 60 + 640 * ((instant(when) - first) / (last - first))


def top_of(values: Iterable[float]) -> float:
    highest = max(values)
    return min(scale for scale in (0.25, 0.5, 1.0) if scale >= highest)


def y_at(value: float, top: float) -> float:
    return 200 - 180 * value / top


def joined(points_: Sequence[tuple[float, float] | None]) -> str:
    """A rate path: `L` between consecutive points, a new `M` at the first point after a gap."""
    parts, gap = [], True
    for found in points_:
        if found is None:
            gap = True
            continue
        parts.append(f"{'M' if gap else 'L'} {fx(found[0])} {fx(found[1])}")
        gap = False
    return " ".join(parts)


def family_chart(lines: Sequence[Mapping[str, Any]], name: str) -> dict[str, Any]:
    """What a family's chart holds for these lines, worked from the rule: its three paths and its top."""
    rates = [(made[name] or {}).get("rate") for made in ordered(lines)]
    top = top_of(value for found in rates if found for value in (found["share"], found["lo"], found["hi"]))
    places = list(zip(xs(lines), rates))
    return {
        "top": top,
        "interval": " ".join(f"M {fx(x)} {fx(y_at(found['lo'], top))} V {fx(y_at(found['hi'], top))}" for x, found in places if found),
        "rate": joined([(x, y_at(found["share"], top)) if found else None for x, found in places]),
        "dot": " ".join(f"M {fx(x)} {fx(y_at(found['share'], top))} h 0" for x, found in places if found),
    }


def inferred_chart(lines: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    held = [made["inferred"] if made["inferred"]["on"] and made["inferred"].get("low") is not None else None for made in ordered(lines)]
    top = top_of(value for found in held if found for value in (found["interval"]["lo"], found["interval"]["hi"], found["low"]["share"], found["high"]["share"]))
    places = list(zip(xs(lines), held))
    return {
        "top": top,
        "interval": " ".join(f"M {fx(x)} {fx(y_at(found['interval']['lo'], top))} V {fx(y_at(found['interval']['hi'], top))}" for x, found in places if found),
        "rate low": joined([(x, y_at(found["low"]["share"], top)) if found else None for x, found in places]),
        "rate high": joined([(x, y_at(found["high"]["share"], top)) if found else None for x, found in places]),
        "dot": " ".join(f"M {fx(x)} {fx(y_at(found['low']['share'], top))} h 0 M {fx(x)} {fx(y_at(found['high']['share'], top))} h 0" for x, found in places if found),
    }


def scale_labels(top: float) -> list[str]:
    return [share(0), share(top / 2), share(top)]


def time_axis(lines: Sequence[Mapping[str, Any]], top: float) -> list[str]:
    """The `axis` texts of a chart over time, sorted: the dates, the caption and the scale."""
    first, last = ordered(lines)[0]["as_of"], ordered(lines)[-1]["as_of"]
    dates = [first[:10]] if instant(first) == instant(last) else [first[:10], last[:10]]
    return sorted([*dates, "as_of, UTC", *scale_labels(top)])


def chart_title(section: str, lines: Sequence[Mapping[str, Any]]) -> str:
    return f"{HEADING[section]}, each results line from {ordered(lines)[0]['as_of'][:10]} to {ordered(lines)[-1]['as_of'][:10]}, UTC"


def check_svg(svg: Node, section: str) -> None:
    """The start tag and the title every chart has."""
    assert svg.attrs == [
        ("class", "chart"), ("viewbox", "0 0 720 240"), ("width", "720"), ("height", "240"), ("role", "img"), ("aria-labelledby", f"{section}-chart"),
    ], svg.attrs
    assert svg.kids[0].tag == "title" and svg.kids[0].attrs == [("id", f"{section}-chart")], svg.kids[0]
    for _, d in paths(svg):
        assert well_spaced(d), d


# --- sentinels ------------------------------------------------------------------------------------

#: A host no page may load from; it may appear only as escaped text.
HOST = "sentinel.invalid"


# --- a line that holds everything -----------------------------------------------------------------

CHANGED_AT = stamp(BASE - 10 * DAY)
TAGS = ("v0.1.0", "v0.2.0")


def rich(place: int = 0, **changes: Any) -> dict[str, Any]:
    """A line with inference on, two releases, one declared process change, three parts of the
    system (the `(none)` group among them) and two new links."""
    pairs = {name: {"labeled": rate(1 + i, 12 + i), "revert": rate(i, 12 + i), "confirmed": rate(3, 12 + i)} for i, name in enumerate(("(none)", "billing", "cart"))}
    made = line(
        place,
        inferred=inferred_on(),
        escapes={
            "labeled": escapes(2, [("v0.1.0", 1, 0), ("v0.2.0", 1, 2)]), "revert": escapes(1, [("v0.1.0", 0, 1), ("v0.2.0", 1, 0)]),
            "confirmed": escapes(0, [("v0.1.0", 0, 0), ("v0.2.0", 0, 0)]), "inferred": escapes(3, [("v0.1.0", 2, 1), ("v0.2.0", 1, 1)]),
        },
        periods=[period("baseline", None, CHANGED_AT, 4, 25), period("review at merge", CHANGED_AT, None, 1, 15)],
        comparisons=[comparison("baseline", "review at merge", CHANGED_AT)],
        by_node=pairs,
        new_links=[
            link(1000 + place, 500 + place, from_pr=7, to_pr=3, escape="v0.1.0"),
            link(2000 + place, 600 + place, basis="revert", cls="docs", days=0.5),
        ],
    )
    made.update(copy.deepcopy(changes))
    return made
