"""`poisson-repairs cost`: what each shipped release cost in sessions, at list prices.

A release has the landings after the release before it, up to and including its own. Its
sessions are every session of those landings and every session whose record names its tag. Each
session is counted once, in one release: the one its record names, else the latest release
among those its landings are in. The logs cannot split a session's tokens between pull
requests, so a session is never divided.

A session's cost is its cost record's total when its log has one, else its tokens priced by the
`[prices]` table of the prices file, which is kept outside every repository: a model's id is a
key of it. Always at list prices: under a subscription the
figure is what the tokens would have cost, not what was paid.

The outputs hold no token count, no model and no session id.
"""

from __future__ import annotations

import math
import tomllib
from collections.abc import Mapping
from typing import Any

from ._join import UNREADABLE, Join, Session
from ._local import (
    Refused,
    check_out,
    default_path,
    dumps,
    guarded,
    read_landings,
    read_records,
    read_sessions,
    repo_name,
    say,
    whole,
    write_whole,
)

SCHEMA = "poisson-repairs.cost/1"
#: The prices file read when `--config` names none, beside the sessions and records files.
DEFAULT_CONFIG_NAME = "prices.toml"
#: The keys of one model's price table, in dollars per million tokens, and no other.
PRICE_KEYS = ("input", "output", "cache_read", "cache_write")

AT_LIST_PRICES = "at list prices"
NO_SESSION = "no session joined"
NO_RELEASE = "no release tag found"
BAD_CONFIG = "the prices file could not be read as TOML."
BAD_PRICES = "the prices file's prices is not a table of one table per model."
BAD_PRICE_KEYS = (
    "the prices file holds a model's table that does not have exactly the four prices: input, "
    "output, cache_read and cache_write."
)
BAD_PRICE = "the prices file holds a price that is not a finite number of 0 or more."
BAD_RELEASES = (
    "the landings document holds a release whose landing it does not hold, or two releases "
    "with one tag."
)

Document = dict[str, Any]
Prices = dict[str, dict[str, float]]


def load_prices(path: str) -> Prices:
    """The price table of a prices file: dollars per million tokens, by model. A file that
    is not there, or holds no `[prices]` table, gives none; any other table is passed over.

    Each model's table has exactly the four keys of `PRICE_KEYS`, each a finite number of 0
    or more; anything else is refused. A refusal is fixed text: a model's id is private, and a
    key of the file may hold anything, so neither is ever printed."""
    try:
        with open(path, "rb") as file:
            settings = tomllib.load(file)
    except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
        return {}
    except (tomllib.TOMLDecodeError, UnicodeDecodeError):
        raise Refused(BAD_CONFIG) from None
    held = settings.get("prices", {})
    if not isinstance(held, dict):
        raise Refused(BAD_PRICES)
    prices: Prices = {}
    for model, table in held.items():
        if not isinstance(table, dict):
            raise Refused(BAD_PRICES)
        if sorted(table) != sorted(PRICE_KEYS):
            raise Refused(BAD_PRICE_KEYS)
        for price in table.values():
            if type(price) not in (int, float) or not 0 <= price < math.inf:
                raise Refused(BAD_PRICE)
        prices[model] = {key: float(table[key]) for key in PRICE_KEYS}
    return prices


def _priced(session: Session, prices: Prices) -> tuple[float, str, bool]:
    """A session's cost in dollars, its basis (`by_cost_record`, `by_price_table` or
    `unpriced`) and whether the figure is a floor."""
    log = session.log
    if log is None:
        return 0.0, "unpriced", False
    usd: Any = log.get("cost_usd")
    if type(usd) in (int, float) and 0 <= usd < math.inf:
        return float(usd), "by_cost_record", log.get("cost_covers") != "all"
    models = log.get("models")
    models = models if isinstance(models, Mapping) else {}
    listed = [model for model in models if model in prices and isinstance(models[model], Mapping)]
    if not listed:
        return 0.0, "unpriced", False
    total = math.fsum(
        whole(models[model].get(key)) * prices[model][key] / 1_000_000
        for model in listed
        for key in PRICE_KEYS
    )
    return total, "by_price_table", len(listed) < len(models)


def _release_of(session: Session, tags: dict[str, int]) -> int | None:
    """The place of the release a session's record names, with or without a leading `v`."""
    for record in session.records:
        release = record.get("release")
        if isinstance(release, str) and release != UNREADABLE:
            place = tags.get(release.removeprefix("v"))
            if place is not None:
                return place
    return None


def cost(
    document: Any, logs: list[dict[str, Any]], records: list[dict[str, Any]], *, prices: Prices
) -> Document:
    """The cost document of one landings document, as a dict. Opens no file."""
    places = {landing.id: place for place, landing in enumerate(document.landings)}
    if any(release.landing not in places for release in document.releases) or len(
        {release.tag for release in document.releases}
    ) != len(document.releases):
        raise Refused(BAD_RELEASES)
    ordered = sorted(document.releases, key=lambda r: (places[r.landing], r.at, r.tag))
    ends = [places[release.landing] for release in ordered]

    # The release each landing is in: the first, in that order, whose own landing is at or
    # after it. A second tag on one landing has no landing of its own.
    release_of: dict[str, int] = {}
    start = 0
    for index, end in enumerate(ends):
        for landing in document.landings[start : end + 1]:
            release_of[landing.id] = index
        start = max(start, end + 1)

    rows: list[Document] = [
        {
            "tag": release.tag,
            "usd": None,
            "at_least": False,
            "sessions": 0,
            "by_cost_record": 0,
            "by_price_table": 0,
            "partly_priced": 0,
            "unpriced": 0,
            "also_elsewhere": 0,
        }
        for release in ordered
    ]
    sums: list[list[float]] = [[] for _ in ordered]
    tags: dict[str, int] = {}
    for index, release in enumerate(ordered):
        tags.setdefault(release.tag.removeprefix("v"), index)

    join = Join(document, logs, records)
    for session in join.sessions:
        shipped = {release_of[landing] for landing in session.landings if landing in release_of}
        named = _release_of(session, tags)
        if named is None and not shipped:
            continue
        # With no release named, the latest of its landings' releases is charged: the session
        # was not finished until its last pull request shipped.
        index = named if named is not None else max(shipped)
        usd, basis, floor = _priced(session, prices)
        row = rows[index]
        row["sessions"] += 1
        row[basis] += 1
        row["partly_priced"] += floor
        row["also_elsewhere"] += bool(shipped - {index})
        sums[index].append(usd)

    for row, parts in zip(rows, sums, strict=True):
        if row["sessions"]:
            row["usd"] = round(math.fsum(parts), 2)
            row["at_least"] = bool(row["partly_priced"] or row["unpriced"])
    return {
        "schema": SCHEMA,
        "repo": repo_name(document.repo),
        "prices": "list",
        "releases": rows,
        "unreleased_landings": len(document.landings) - len(release_of),
    }


def _count(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def render(value: Document) -> str:
    """One line per release, as one text ending in a newline."""
    lines = [f"{value['repo']}: cost per shipped release"]
    for row in value["releases"]:
        if row["sessions"] == 0:
            lines.append(f"{row['tag']}: {NO_SESSION}")
            continue
        figure = f"${row['usd']:.2f} {AT_LIST_PRICES}"
        lines.append(
            f"{row['tag']}: {'at least ' if row['at_least'] else ''}{figure} "
            f"({_count(row['sessions'], 'session')}: {row['by_cost_record']} by cost record, "
            f"{row['by_price_table']} by price table, {row['partly_priced']} partly priced, "
            f"{row['unpriced']} unpriced; {row['also_elsewhere']} also had a landing in "
            "another release)"
        )
    after = value["unreleased_landings"]
    if not value["releases"]:
        lines.append(f"{NO_RELEASE}; {_count(after, 'landing')} in no release.")
    else:
        lines.append(f"{_count(after, 'landing')} after the last release, in no release.")
    return "\n".join(lines) + "\n"


def run(
    *,
    landings: str,
    sessions: str | None,
    records: str | None,
    config: str | None,
    out: str | None,
) -> int:
    """The command: prints one line per release, or with `out` writes the document and prints
    nothing. Returns the exit code: 0 done, 1 refused."""
    return guarded(lambda: _run(landings, sessions, records, config, out))


def _run(
    landings: str, sessions: str | None, records: str | None, config: str | None, out: str | None
) -> int:
    target = check_out(out) if out is not None else None
    document = read_landings(landings)
    logs = read_sessions(sessions if sessions is not None else default_path("sessions.jsonl"))
    lines = read_records(records if records is not None else default_path("records.jsonl"))
    prices = load_prices(config if config is not None else default_path(DEFAULT_CONFIG_NAME))
    value = cost(document, logs, lines, prices=prices)
    if target is None:
        say(render(value))
    else:
        write_whole(target, (dumps(value) + "\n").encode("ascii"))
    return 0
