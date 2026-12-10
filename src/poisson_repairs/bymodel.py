"""`poisson-repairs by-model`: the defect rate of each task type and model, on this machine.

Reads a landings document, the sessions file and the records file, joins each landing to the
session that built it, and gives one row per task type and model: its landings, those old
enough to count, those repaired within the window, and the rate with its interval. Two models
are compared only within one task type.

Every count is the `labeled` tally of Poisson Graph's engine for the grouping the join gives.
Every interval, p-value and detection limit is `poisson_prove.stats`'s own answer for the
counts: `wilson` at `WILSON_LEVEL` for a rate, `fisher_test` for two models, `holm` at
`DEFAULT_Q` over every pair read together, `interval_rd` for the difference, and
`mde_two_proportion` at `POWER` for the smallest difference a pair could have caught. Nothing is
computed here.

The outputs name models, task types and the repo without its owner. They hold no session id,
no title and no path, and nothing here names a person.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from ._join import REASONS, Attributed, Join
from ._local import (
    check_out,
    default_path,
    dumps,
    guarded,
    read_landings,
    read_records,
    read_sessions,
    repo_name,
    say,
    write_whole,
)

SCHEMA = "poisson-repairs.by-model/1"
DEFAULT_WINDOW_DAYS = 30
#: The same-lines rule is off here, so the least number of lines it would ask for is unused.
_MIN_LINES = 1

OBSERVATIONAL = (
    "Observational. Sessions were not assigned to models at random, so a difference between "
    "models may come from the work each was given."
)
BY_LOG = (
    "Where no session record names the build session, the one session whose log links the pull "
    "request is taken as its author; a session that only looked at it would be counted the same "
    "way."
)
NO_MATURED = "no matured landing"

LOWER = "lower"
HIGHER = "higher"
TOO_SMALL = "too small to tell"
NO_DIFFERENCE = "no significant difference"

Document = dict[str, Any]


def _stamp(at: dt.datetime) -> str:
    return at.astimezone(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _versions() -> dict[str, str]:
    from importlib.metadata import version

    from poisson_repairs import __version__

    return {
        "poisson-repairs": __version__,
        "poisson-graph": version("poisson-graph"),
        "poisson-prove": version("poisson-prove"),
    }


def _rate(stats: Any, k: int, n: int) -> Document | None:
    """A defect rate: of the matured landings, the share repaired within the window, with its
    Wilson interval. None when no landing has matured."""
    if n == 0:
        return None
    got = stats.wilson(k, n, level=stats.WILSON_LEVEL)
    return {
        "k": k,
        "n": n,
        "share": k / n,
        "lo": float(got.lo),
        "hi": float(got.hi),
        "level": float(got.level),
        "method": got.method,
    }


def _comparisons(stats: Any, rows: list[Document]) -> list[Document]:
    """Every pair of models within one task type that each have a matured landing, `a` the
    model first in text order. `rows` are sorted by task type, then model."""
    q = stats.DEFAULT_Q
    pairs: list[Document] = []
    facts: list[tuple[int, bool]] = []
    able = [row for row in rows if row["matured"] > 0]
    for place, a in enumerate(able):
        for b in able[place + 1 :]:
            if b["kind"] != a["kind"]:
                break
            k_a, n_a, k_b, n_b = (
                a["repaired_in_window"],
                a["matured"],
                b["repaired_in_window"],
                b["matured"],
            )
            p = float(stats.fisher_test(k_a, n_a, k_b, n_b)[1])
            lo, hi = stats.interval_rd(k_a, n_a, k_b, n_b, alpha=q)
            # The limit is asked of the share not repaired: a rise in it is a fall in the rate.
            # A side with no repair has nothing to fall from, and is left out.
            p_a, p_b = 1 - k_a / n_a, 1 - k_b / n_b
            falls = []
            if k_a > 0:
                falls.append(
                    float(stats.mde_two_proportion(p_a, n_a, n_b, alpha=q, power=stats.POWER))
                )
            if k_b > 0:
                falls.append(
                    float(stats.mde_two_proportion(p_b, n_b, n_a, alpha=q, power=stats.POWER))
                )
            smallest = max(falls) if falls else None
            # Even the higher rate falling to zero would not have been caught. Compared with the
            # floats given to Prove, never with k / n, which can differ in the last digit.
            cannot = smallest is None or smallest >= max(1.0 - p_a, 1.0 - p_b)
            facts.append((k_b * n_a - k_a * n_b, cannot))
            pairs.append(
                {
                    "kind": a["kind"],
                    "a": a["model"],
                    "b": b["model"],
                    "p": p,
                    "difference": {"lo": float(lo), "hi": float(hi), "level": 1 - q},
                    "smallest_difference": smallest,
                }
            )
    if not pairs:
        return pairs
    adjusted = stats.holm(tuple(pair["p"] for pair in pairs), q)
    for pair, value, (sign, cannot) in zip(pairs, adjusted, facts, strict=True):
        pair["p_holm"] = float(value)
        if pair["p_holm"] < q and sign < 0:
            pair["word"] = LOWER
        elif pair["p_holm"] < q and sign > 0:
            pair["word"] = HIGHER
        elif cannot:
            pair["word"] = TOO_SMALL
        else:
            pair["word"] = NO_DIFFERENCE
    return pairs


def by_model(
    document: Any, logs: list[dict[str, Any]], records: list[dict[str, Any]], *, window_days: int
) -> Document:
    """The by-model document of one landings document, as a dict.

    Opens no file and no connection and reads no clock: `as_of` is the latest landing time."""
    from poisson_graph import defects

    value: Document = {
        "schema": SCHEMA,
        "repo": repo_name(document.repo),
        "branch": document.branch,
        "head": document.head,
        "as_of": None,
        "window_days": window_days,
        "versions": _versions(),
        "rows": [],
        "unattributed": {
            "landings": 0,
            "matured": 0,
            "repaired_in_window": 0,
            "reasons": dict.fromkeys(REASONS, 0),
        },
        "comparisons": [],
    }
    landings = document.landings
    if not landings:
        return value

    join = Join(document, logs, records)
    by: dict[str, tuple[str, ...]] = {}
    basis: dict[str, dict[str, int]] = {}
    named: dict[str, tuple[str, str]] = {}
    for landing in landings:
        found = join.attribute(landing)
        if isinstance(found, Attributed):
            group = f"{found.kind}/{found.model}"
            by[landing.id] = (group,)
            named[group] = (found.kind, found.model)
            held = basis.setdefault(group, {"by_record": 0, "by_log": 0})
            held[found.basis] += 1
        else:
            value["unattributed"]["reasons"][found] += 1

    as_of = max(landing.at for landing in landings)
    linked = defects.link(
        landings,
        known=dict(document.known),
        confirmed=(),
        inferred=False,
        window_days=window_days,
        min_lines=_MIN_LINES,
    )
    tallies = {
        one.group: one
        for one in defects.tally(
            landings, linked=linked, as_of=as_of, window_days=window_days, by=by
        )
        if one.family == "labeled"
    }
    value["as_of"] = _stamp(as_of)

    # Imported here: Prove loads numpy and scipy, which a run with no landing does not need.
    import poisson_prove.stats as stats

    for group in sorted(named, key=lambda group: named[group]):
        kind, model = named[group]
        tally = tallies[group]
        value["rows"].append(
            {
                "kind": kind,
                "model": model,
                "landings": tally.landings,
                "matured": tally.matured,
                "repaired_in_window": tally.repaired_in_window,
                "rate": _rate(stats, tally.repaired_in_window, tally.matured),
                **basis[group],
            }
        )
    none = next((one for group, one in tallies.items() if group not in named), None)
    if none is not None:
        value["unattributed"].update(
            landings=none.landings, matured=none.matured, repaired_in_window=none.repaired_in_window
        )
    value["comparisons"] = _comparisons(stats, value["rows"])
    return value


# --- the table ------------------------------------------------------------------------------------


def _share(x: float) -> str:
    return format(100 * x, ".1f") + "%"


def _points(x: float) -> str:
    return format(100 * x, ".1f")


def _p(x: float) -> str:
    return format(x, ".3g")


def _count(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def render(value: Document) -> str:
    """The table of a by-model document, as one text ending in a newline."""
    window = value["window_days"]
    lines = [OBSERVATIONAL]
    if any(row["by_log"] for row in value["rows"]):
        lines.append(BY_LOG)
    lines += [
        "",
        f"{value['repo']}: defect rate by task type and model, "
        f"labeled repairs within {window} days",
    ]
    if value["as_of"] is not None:
        lines.append(f"Counted to {value['as_of']}.")
    lines.append("")
    kinds = max((len(row["kind"]) for row in value["rows"]), default=0)
    models = max((len(row["model"]) for row in value["rows"]), default=0)
    for row in value["rows"]:
        rate = row["rate"]
        if rate is None:
            told = NO_MATURED
        else:
            told = (
                f"{_share(rate['share'])} ({rate['k']} of {rate['n']} repaired), "
                f"{format(100 * rate['level'], 'g')}% interval "
                f"{_share(rate['lo'])} to {_share(rate['hi'])}"
            )
        lines.append(
            f"{row['kind']:<{kinds}}  {row['model']:<{models}}  "
            f"{_count(row['landings'], 'landing')}, "
            f"{row['matured']} matured: {told}; "
            f"{row['by_record']} by record, {row['by_log']} by log"
        )
    if not value["rows"]:
        lines.append("No landing could be tied to a task type and a model.")
    none = value["unattributed"]
    reasons = ", ".join(f"{reason} {count}" for reason, count in none["reasons"].items() if count)
    lines += [
        "",
        f"unattributed  {_count(none['landings'], 'landing')}, {none['matured']} matured, "
        f"{none['repaired_in_window']} repaired within {window} days"
        + (f" ({reasons})" if reasons else ""),
    ]
    if value["comparisons"]:
        lines += ["", "Two models within one task type, the second against the first:"]
    for pair in value["comparisons"]:
        gap = pair["difference"]
        told = (
            f"{pair['kind']}  {pair['b']} against {pair['a']}: {pair['word']} "
            f"(p {_p(pair['p'])}, {_p(pair['p_holm'])} after Holm's correction; difference "
            f"{_points(gap['lo'])} to {_points(gap['hi'])} points, "
            f"{format(100 * gap['level'], 'g')}% interval"
        )
        if pair["word"] == NO_DIFFERENCE:
            told += (
                f"; the smallest difference it could have caught is "
                f"{_points(pair['smallest_difference'])} points"
            )
        lines.append(told + ")")
    return "\n".join(lines) + "\n"


# --- the command ----------------------------------------------------------------------------------


def run(
    *, landings: str, sessions: str | None, records: str | None, window_days: int, out: str | None
) -> int:
    """The command: prints the table, or with `out` writes the document and prints nothing.
    Returns the exit code: 0 done, 1 refused."""
    return guarded(lambda: _run(landings, sessions, records, window_days, out))


def _run(
    landings: str, sessions: str | None, records: str | None, window_days: int, out: str | None
) -> int:
    target = check_out(out) if out is not None else None
    document = read_landings(landings)
    logs = read_sessions(sessions if sessions is not None else default_path("sessions.jsonl"))
    lines = read_records(records if records is not None else default_path("records.jsonl"))
    value = by_model(document, logs, lines, window_days=window_days)
    if target is None:
        say(render(value))
    else:
        write_whole(target, (dumps(value) + "\n").encode("ascii"))
    return 0
