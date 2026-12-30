"""Records built by hand for the report's tests, and what Prove itself says of the same counts.

A test of the report gives `report(inputs, ...)` an `Inputs` made here from landings it writes
out, so every count is known before the report is asked. Nothing here computes an interval, a
p-value or a limit: each expected number is Prove's own answer for the counts.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import re
from typing import Any, Iterable, Sequence

from poisson_graph import defects as d

DAY = dt.timedelta(days=1)
HOUR = dt.timedelta(hours=1)

#: The first instant of every history built here. Nothing depends on the clock.
BASE = dt.datetime(2024, 3, 1, tzinfo=dt.timezone.utc)

HEADINGS = (
    "Repairs report",
    "Changes that needed a repair",
    "Labeled repairs",
    "Reverts",
    "Confirmed links",
    "Inferred from code alone",
    "Escapes",
    "Share repaired by day",
    "Periods",
    "By class",
    "By part of the system",
    "Suggested, not counted",
    "Limits",
)

#: The headings every report has; the other four are there only when their block is.
ALWAYS = ("Repairs report", "Changes that needed a repair", "Labeled repairs", "Reverts", "Confirmed links", "Escapes", "Share repaired by day", "By class", "Limits")

S = {
    1: "No change is {W} days old yet, so there is no rate.",
    2: "Labeled repairs were not read: this run did not read GitHub.",
    3: "No labeled number is given. A rate of zero would be wrong: with no pull request read, no Repairs line was seen.",
    4: "Compared once with labeled repairs (Poisson Labs' own repos, 2026-12-11): it found 4 of 31.",
    5: "The same-lines rule cannot see a repair that only adds lines, a repair in a file its target did not touch, or a repair whose title has no fix word.",
    6: "Too small to tell: one of the two periods has no change {W} days old yet.",
    7: "Too small to tell: with these counts even a fall to zero would not have been caught.",
    8: "No interval is given for this curve.",
    9: "No results file was read, so this report cannot say when the change was first declared.",
    10: "This change was declared after it took effect.",
    11: "Changes are not independent trials (one session can produce several), so each interval is the binomial's and may be too narrow.",
    12: "A change younger than {W} days is not in any rate.",
    13: "A labeled rate depends on people writing the Repairs line.",
}

RESULT_KEYS = (
    "any_repair", "as_of", "branch", "by_class", "by_node", "comparisons", "confirmed", "curve", "escapes", "github", "head",
    "inferred", "labeled", "landings", "min_lines", "new_links", "periods", "repo", "revert", "schema", "versions",
    "window_days",
)
RATE_KEYS = ("hi", "k", "level", "lo", "method", "n", "share")
COMPARISON_KEYS = ("after", "at", "before", "difference", "first_seen", "hindsight", "p", "p_holm", "smallest_fall", "word")
LINK_KEYS = ("basis", "class", "days", "escape", "from", "from_pr", "to", "to_pr")


def rp() -> Any:
    """`poisson_repairs.report`, imported when a test asks for it."""
    import poisson_repairs.report as report

    return report


def stats() -> Any:
    import poisson_prove.stats as found

    return found


def sentence(number: int, window: int = 30) -> str:
    return S[number].replace("{W}", str(window))


# --- records ----------------------------------------------------------------------------------------


def ident(n: int) -> str:
    """An id: 40 lower-case hex characters, different for every `n`."""
    return f"{n + 1:08x}" + "ab" * 16


def stamp(at: dt.datetime) -> str:
    return at.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def landing(
    n: int, at: dt.datetime, *, pr: int | None = None, repairs: Iterable[Any] = (), reverts: Iterable[int] = (),
    rewrites: Iterable[tuple[int, str, int]] = (), fix: bool = False, paths: tuple[int, int, int] = (1, 0, 0),
    nodes: Iterable[str] = (),
) -> Any:
    """Landing number `n`. `repairs` holds pull request numbers of this repo, or (slug, number)
    pairs; `reverts` and the targets of `rewrites` are landing numbers."""
    refs = tuple(
        d.RepairRef(repo=None, number=ref) if isinstance(ref, int) else d.RepairRef(repo=ref[0], number=ref[1]) for ref in repairs
    )
    return d.Landing(
        id=ident(n), at=at, pr=pr, commits=(ident(n),), fix_signal=fix, repairs=refs,
        reverts=tuple(ident(r) for r in reverts), paths=d.Paths(product=paths[0], tests_ci=paths[1], docs=paths[2]),
        rewrites=tuple(d.Rewrite(target=ident(t), cls=cls, lines=count) for t, cls, count in rewrites), nodes=tuple(nodes),
    )


def release(tag: str, landings: Sequence[Any], place: int, *, after: dt.timedelta = dt.timedelta(0)) -> Any:
    return d.Release(tag=tag, at=landings[place].at + after, landing=landings[place].id)


def change(name: str, at: dt.datetime) -> Any:
    return rp().ProcessChange(name=name, at=at)


def settings(*, window: int = 30, min_lines: int = 1, changes: Iterable[Any] = ()) -> Any:
    return rp().Settings(window_days=window, min_lines=min_lines, process_changes=tuple(changes))


def inputs(
    landings: Sequence[Any], *, github: str = "read", near_misses: int = 0, releases: Iterable[Any] = (),
    known: Iterable[tuple[int, str]] = (), window: int = 30, min_lines: int = 1, changes: Iterable[Any] = (),
    confirmed: Iterable[tuple[int, int]] = (), suggestions: Iterable[tuple[int, int]] = (), repo: str = "acme/shop",
    branch: str = "main",
) -> Any:
    """An `Inputs` over these landings. Confirmed and suggested pairs are landing numbers,
    repairing first."""
    import poisson_repairs.collect as c

    document = d.Document(
        repo=repo, branch=branch, head=landings[-1].id if landings else None, known=tuple(sorted(known)), skipped_files=0,
        releases=tuple(releases), landings=tuple(landings),
    )
    collected = c.Collected(document=document, github=github, near_misses=near_misses, tags_skipped=0)
    return rp().Inputs(
        collected=collected, settings=settings(window=window, min_lines=min_lines, changes=changes),
        confirmed=tuple((ident(a), ident(b)) for a, b in confirmed), suggestions=tuple((ident(a), ident(b)) for a, b in suggestions),
    )


def offline(given: Any) -> Any:
    """The same branch as a run with `--offline` reads it: no pull request, no Repairs line, no
    near miss, and nothing known of any number."""
    import poisson_repairs.collect as c

    document = given.collected.document
    bare = tuple(
        d.Landing(
            id=one.id, at=one.at, pr=None, commits=one.commits, fix_signal=one.fix_signal, repairs=(), reverts=one.reverts,
            paths=one.paths, rewrites=one.rewrites, nodes=one.nodes,
        )
        for one in document.landings
    )
    read = d.Document(
        repo=document.repo, branch=document.branch, head=document.head, known=(), skipped_files=document.skipped_files,
        releases=document.releases, landings=bare,
    )
    collected = c.Collected(document=read, github="not_read", near_misses=0, tags_skipped=given.collected.tags_skipped)
    return rp().Inputs(collected=collected, settings=given.settings, confirmed=given.confirmed, suggestions=given.suggestions)


def run(given: Any, *, inferred: bool = False, earlier: Any = None) -> Any:
    return rp().report(given, inferred=inferred, earlier=earlier)


def document(made: Any) -> dict[str, Any]:
    """The result document of a `Report`, read strictly: a NaN or an infinity fails here."""

    def refuse(token: str) -> Any:
        raise AssertionError(f"the document holds {token}")

    assert isinstance(made.line, str) and "\n" not in made.line
    got = json.loads(made.line, parse_constant=refuse)
    assert isinstance(got, dict)
    return got


def result(given: Any, *, inferred: bool = False, earlier: Any = None) -> dict[str, Any]:
    return document(run(given, inferred=inferred, earlier=earlier))


def plain(given: Any, *, inferred: bool = False, earlier: Any = None) -> str:
    text = rp().render(run(given, inferred=inferred, earlier=earlier))
    assert isinstance(text, str) and text.endswith("\n")
    return text


# --- periods with counts chosen by the test ---------------------------------------------------------


def period_names(count: int) -> list[str]:
    """`baseline`, then names a person might give: one has spaces inside."""
    return ["baseline", "review at merge", "pairing", "smaller changes"][:count]


def periods_case(counts: Sequence[tuple[int, int]], *, window: int = 30, github: str = "read") -> Any:
    """A branch whose periods have exactly these (repaired within the window, matured) counts
    for labeled repairs, in order: `baseline` first, then one period per process change.

    Period i starts at `BASE + i days` and all its matured landings land one hour later. In a
    period with `k < n` its last landing repairs the first `k`. With `k == n` the next landing on
    the branch repairs all of them, so a repair from a later period counts where the repaired
    landing is. One more landing closes the branch, `window` days after the last matured one: it
    is in the last period, is the run's `as_of`, and is itself too young to count."""
    assert window >= 5 and 2 <= len(counts) <= 4
    assert all(0 <= k <= n for k, n in counts)
    landings: list[dict[str, Any]] = []
    owed: list[int] = []
    last = BASE + HOUR
    for index, (k, n) in enumerate(counts):
        at = BASE + index * DAY + HOUR
        first = len(landings)
        for _ in range(n):
            landings.append({"at": at, "repairs": []})
        if n:
            last = at
            landings[first]["repairs"] += owed
            owed = []
            if k == n:
                owed = [number + 1 for number in range(first, first + n)]
            else:
                landings[first + n - 1]["repairs"] += [number + 1 for number in range(first, first + k)]
    landings.append({"at": last + window * DAY, "repairs": owed})
    built = [landing(number, one["at"], pr=number + 1, repairs=one["repairs"]) for number, one in enumerate(landings)]
    names = period_names(len(counts))
    changes = [change(name, BASE + index * DAY) for index, name in enumerate(names[1:], start=1)]
    return inputs(built, window=window, changes=changes, github=github)


# --- what Prove says ----------------------------------------------------------------------------------


def rate(k: int, n: int) -> dict[str, Any] | None:
    """A rate as the document writes it, from Prove's `wilson` on the same counts."""
    if n == 0:
        return None
    s = stats()
    got = s.wilson(k, n, level=s.WILSON_LEVEL)
    return {"k": k, "n": n, "share": k / n, "lo": got.lo, "hi": got.hi, "level": got.level, "method": got.method}


def tally_rate(tally: Any) -> dict[str, Any] | None:
    return rate(tally.repaired_in_window, tally.matured)


def share(x: float) -> str:
    return format(100 * x, ".1f") + "%"


def points(x: float) -> str:
    return format(100 * x, ".1f")


def rate_line(k: int, n: int) -> str:
    got = rate(k, n)
    assert got is not None
    return f"{share(got['share'])} ({k} of {n}), {format(100 * got['level'], 'g')}% interval {share(got['lo'])} to {share(got['hi'])}"


def expected_comparisons(counts: Sequence[tuple[int, int]]) -> list[dict[str, Any]]:
    """`p`, `p_holm`, `difference`, `smallest_fall` and the word of each comparison of these
    periods, worked out here from Prove's own functions and the table of words."""
    s = stats()
    q = s.DEFAULT_Q
    rows: list[dict[str, Any]] = []
    for (k_a, n_a), (k_b, n_b) in zip(counts, counts[1:]):
        row: dict[str, Any] = {"p": None, "p_holm": None, "difference": None, "smallest_fall": None, "counts": (k_a, n_a, k_b, n_b)}
        if n_a > 0 and n_b > 0:
            row["p"] = float(s.fisher_test(k_a, n_a, k_b, n_b)[1])
            lo, hi = s.interval_rd(k_a, n_a, k_b, n_b, alpha=q)
            row["difference"] = {"lo": float(lo), "hi": float(hi), "level": 1 - q}
            if k_a > 0:
                row["smallest_fall"] = float(s.mde_two_proportion(1 - k_a / n_a, n_a, n_b, alpha=q, power=s.POWER))
        rows.append(row)
    with_p = [row for row in rows if row["p"] is not None]
    if with_p:
        for row, value in zip(with_p, s.holm(tuple(row["p"] for row in with_p), q)):
            row["p_holm"] = float(value)
    for row in rows:
        k_a, n_a, k_b, n_b = row["counts"]
        sign = k_b * n_a - k_a * n_b
        if n_a == 0 or n_b == 0:
            row["word"] = "too small to tell"
        elif row["p_holm"] < q and sign < 0:
            row["word"] = "lower"
        elif row["p_holm"] < q and sign > 0:
            row["word"] = "higher"
        elif k_a == 0 or row["smallest_fall"] >= 1.0 - (1 - k_a / n_a):
            row["word"] = "too small to tell"
        else:
            row["word"] = "no significant change"
    return rows


def numbers(value: Any) -> list[float]:
    """Every number anywhere in a document, bools left out."""
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return []
    if isinstance(value, (int, float)):
        return [value]
    if isinstance(value, dict):
        return [n for item in value.values() for n in numbers(item)]
    return [n for item in value for n in numbers(item)]


def finite(value: Any) -> bool:
    return all(math.isfinite(n) for n in numbers(value))


# --- reading the plain report -------------------------------------------------------------------------


def blocks(text: str) -> dict[str, list[str]]:
    """The plain report cut at its headings: each heading's lines, blank ones left out. A
    heading is a line that is exactly one of the twelve; none may come twice."""
    assert text.endswith("\n")
    found: dict[str, list[str]] = {}
    here: list[str] | None = None
    for line in text.split("\n"):
        if line in HEADINGS:
            assert line not in found, f"the heading {line!r} is printed twice"
            here = found[line] = []
        elif line.strip():
            assert here is not None, "the report does not start with its first heading"
            here.append(line)
    return found


def block(text: str, heading: str) -> str:
    return "\n".join(blocks(text)[heading])


#: A whole number standing on its own: not part of an id, a time, a share, a count of days or a
#: pull request's `#N`.
WHOLE = re.compile(r"(?<![\w.#:-])\d+(?![\w.%-])")


def whole_numbers(text: str) -> list[int]:
    return [int(found) for found in WHOLE.findall(text)]


# --- two branches used by several files ---------------------------------------------------------------

#: What the mixed branch below holds, written out so a test can say what it expects. The counts
#: are chosen so that no sum across two families equals any family's own count.
MIXED = {
    "landings": 26, "matured": 25, "with_pr": 24, "near_misses": 21,
    # landings repaired within the window, per family; `code` is revert or inferred, counted once
    "labeled": 10, "revert": 3, "confirmed": 1, "inferred": 5, "code": 7,
}


def mixed_case(*, window: int = 30, github: str = "read") -> Any:
    """A branch on which the four kinds of evidence all differ, for a run with inference on.

    Seventeen landings in the first hours (numbers 0 to 16, pull requests #1 to #16 and one
    landing with none), a release
    `v1.0.0` on the last of them, eight landings a day later, a release `v1.1.0` on the last of
    those, and one young landing forty days on, with no pull request. Every link is an escape of `v1.0.0`, and `v1.1.0`
    shipped every repair.

    - labeled: number 17 repairs #1 to #10 (ten), names an issue (#99) and another repo; number
      24 names the issue alone;
    - revert: number 18 reverts 10, 11 and 12 (three);
    - inferred: 19 to 23 have a fix word and rewrite lines of 12 to 16 (five); number 12 is also
      reverted, so `code` is seven;
    - confirmed: the pair (17, 0), which is also a labeled link (one).

    A process change twenty hours in puts numbers 0 to 16 in `baseline` and the rest after it."""
    old = [BASE + n * HOUR for n in range(17)]
    late = [BASE + DAY + n * HOUR for n in range(8)]
    kinds = {8: (0, 1, 0), 11: (0, 0, 1)}
    nodes = {**{n: ("pricing",) for n in range(6)}, **{n: ("agent", "pricing") for n in range(6, 9)}}
    built = [landing(n, old[n], pr=n + 1 if n < 16 else None, paths=kinds.get(n, (1, 0, 0)), nodes=nodes.get(n, ())) for n in range(17)]
    built += [
        landing(17, late[0], pr=18, repairs=[*range(1, 11), 99, ("alice/secret-archive", 1)]),
        landing(18, late[1], pr=19, reverts=[10, 11, 12]),
        landing(19, late[2], pr=20, fix=True, rewrites=[(12, "tests_ci", 2)]),
        landing(20, late[3], pr=21, fix=True, rewrites=[(13, "product", 5)]),
        landing(21, late[4], pr=22, fix=True, rewrites=[(14, "product", 3)]),
        landing(22, late[5], pr=23, fix=True, rewrites=[(15, "product", 1)]),
        landing(23, late[6], pr=24, fix=True, rewrites=[(16, "product", 2)]),
        landing(24, late[7], pr=25, repairs=[99]),
        landing(25, BASE + 41 * DAY),
    ]
    releases = [release("v1.0.0", built, 16), release("v1.1.0", built, 24)]
    return inputs(
        built, releases=releases, known=[(99, "issue")], near_misses=MIXED["near_misses"], window=window, github=github,
        changes=[change("review at merge", BASE + 20 * HOUR)], confirmed=[(17, 0)],
    )


def young_case(*, window: int = 30, github: str = "read", changes: Iterable[Any] = ()) -> Any:
    """Four landings over three days: none has had the window yet. The third repairs the first
    (labeled) and reverts the second."""
    built = [
        landing(0, BASE, pr=1),
        landing(1, BASE + DAY, pr=2),
        landing(2, BASE + 2 * DAY, pr=3, repairs=[1], reverts=[1]),
        landing(3, BASE + 3 * DAY, pr=4),
    ]
    return inputs(built, window=window, github=github, changes=changes)


def engine(given: Any, *, inferred: bool) -> tuple[Any, dict[tuple[str, str], Any], Any]:
    """What Graph's engine gives for these inputs: the links, the tallies with `by=None` keyed
    by (family, group), and the latest landing time."""
    doc, chosen = given.collected.document, given.settings
    linked = d.link(
        doc.landings, known=dict(doc.known), confirmed=given.confirmed, inferred=inferred, window_days=chosen.window_days,
        min_lines=chosen.min_lines,
    )
    as_of = max(one.at for one in doc.landings)
    return linked, tallies(given, linked, None), as_of


def tallies(given: Any, linked: Any, by: Any) -> dict[tuple[str, str], Any]:
    doc = given.collected.document
    as_of = max(one.at for one in doc.landings)
    got = d.tally(doc.landings, linked=linked, as_of=as_of, window_days=given.settings.window_days, by=by)
    return {(one.family, one.group): one for one in got}


# --- a real repository for the tests that run the command --------------------------------------------

PROCESS = '[[process_change]]\nname = "review at merge"\nat = 2023-11-17T00:00:00Z\n'


def street(root: Any, *, files: dict[str, Any] | None = None) -> Any:
    """Six landings on `main`, built with the real git. Days are counted from the first.

    0. day 0: the shop starts (product, docs and test files; `files` adds more, such as settings);
    1. day 1: the till is added;
    2. day 2: three of the till's lines are rewritten, under a title with a fix word;
    3. day 3: two of the first landing's cart lines are changed;
    4. day 4: that change is reverted, with git's own line;
    5. day 50: a receipt is added. It is the run's `as_of`, and the only landing not yet 30 days old.
    """
    import repairs_world as w

    repo = w.Repo(root)
    cart, till = w.lines("cart", 6), w.lines("till", 6)
    repo.commit("Start the shop", {
        "src/app.py": w.lines("app", 8), "src/cart.py": cart, "docs/guide.md": w.lines("guide", 4), "tests/test_app.py": w.lines("check", 3),
        **(files or {}),
    }, at=w.T0)
    repo.commit("Add the till", {"src/till.py": till}, at=w.T0 + w.DAY)
    fixed = till.replace("till 2\n", "total 2\n").replace("till 3\n", "total 3\n").replace("till 4\n", "total 4\n")
    repo.commit("Fix the till total", {"src/till.py": fixed}, at=w.T0 + 2 * w.DAY)
    changed = repo.commit("Change the cart", {"src/cart.py": cart.replace("cart 2\n", "basket 2\n").replace("cart 3\n", "basket 3\n")}, at=w.T0 + 3 * w.DAY)
    repo.commit('Revert "Change the cart"', {"src/cart.py": cart}, body=f"This reverts commit {changed}.", at=w.T0 + 4 * w.DAY)
    repo.commit("Add the receipt", {"src/receipt.py": w.lines("receipt", 3)}, at=w.T0 + 50 * w.DAY)
    return repo


def serve_street(hub: Any, repo: Any) -> None:
    """GitHub's side of the street: five merged pull requests. #2 repairs #1; #5 names an issue
    and another repo, and has one near miss."""
    import repairs_hub as hubs

    ids = repo.first_parent()
    hub.pulls = [
        hubs.pull(1, merged=ids[1], title="Add the till"),
        hubs.pull(2, merged=ids[2], title="Fix the till total", body="Repairs #1\n"),
        hubs.pull(3, merged=ids[3], title="Change the cart"),
        hubs.pull(4, merged=ids[4], title='Revert "Change the cart"'),
        hubs.pull(5, merged=ids[5], title="Add the receipt", body="Repairs #40\nRepairs alice/secret-archive#1\nrepairs #1\n"),
    ]
    hub.issues = {40: hubs.issue(40)}


def cli(*args: Any, cwd: Any, env: dict[str, str] | None = None) -> Any:
    import repairs_world as w

    return w.command(*args, cwd=cwd, env=env)


def json_line(done: Any) -> dict[str, Any]:
    """What `report --json` printed: one line, the document."""
    assert done.code == 0, done.err
    assert done.raw_err == b""
    assert done.out.endswith("\n") and done.out.count("\n") == 1
    got = json.loads(done.out)
    assert isinstance(got, dict)
    return got
