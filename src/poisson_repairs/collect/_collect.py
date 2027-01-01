"""`collect`: one branch of one checkout, read into a landings document; and the collect line."""

from __future__ import annotations

import datetime as dt
import json
import os
from typing import Any
from urllib.parse import urlsplit

from poisson_graph import defects as d

from ._git import Git
from ._history import (
    Entry,
    branch_from_head,
    check_repository,
    read_blob,
    read_changes,
    read_landings,
    read_releases,
    resolve_branch,
    slug_from_origin,
)
from ._nodes import SETUP_FILE, node_reader
from ._paths import check_tables, load_settings
from ._records import (
    API_URL,
    BRANCH_NOT_NAME,
    COLLECT_FORMAT,
    NOT_A_CHECKOUT,
    REPO_NOT_SLUG,
    Collected,
    CollectError,
    GitHubAccess,
    is_name,
    is_slug,
    keep_near_miss_pulls,
    keep_other_repos,
    keep_setup_not_loaded,
)

SETTINGS_FILE = ".poisson/repairs.toml"

#: The hosts `http://` may name.
LOOPBACK = ("127.0.0.1", "::1", "localhost")


def api_url_is_valid(url: str) -> bool:
    """`https://<host>`, or `http://` to a loopback host, with an optional port and path and no
    user, password, query or fragment."""
    if not url.isascii() or not url.isprintable() or " " in url:
        return False
    if "?" in url or "#" in url:
        return False
    try:
        split = urlsplit(url)
        split.port  # noqa: B018  (a port that is not a number raises here)
    except ValueError:
        return False
    if "@" in split.netloc or not split.hostname:
        return False
    if split.scheme == "https":
        return True
    return split.scheme == "http" and split.hostname.lower() in LOOPBACK


def collect(
    checkout: str | os.PathLike[str],
    *,
    repo: str | None,
    branch: str | None,
    github: GitHubAccess | None,
) -> Collected:
    """Read one branch of the repository `checkout` is in: its landings, the files and the
    earlier lines each changed, its reverts and release tags, the nodes its paths belong to, and,
    when `github` is given, the pull request each landing was merged as. Writes no file and prints
    nothing. A run that cannot be read whole is refused with a `CollectError`."""
    if not isinstance(checkout, (str, os.PathLike)):
        raise TypeError("checkout is not a text or a path")
    folder = os.fspath(checkout)
    if not isinstance(folder, str):
        raise TypeError("checkout is not a text path")
    if repo is not None and not isinstance(repo, str):
        raise TypeError("repo is not a text or None")
    if branch is not None and not isinstance(branch, str):
        raise TypeError("branch is not a text or None")
    if github is not None and not isinstance(github, GitHubAccess):
        raise TypeError("github is not a GitHubAccess or None")
    if repo is not None and not is_slug(repo):
        raise CollectError(REPO_NOT_SLUG, reason="repo")
    if branch is not None and not is_name(branch):
        raise CollectError(BRANCH_NOT_NAME, reason="branch")
    if github is not None and not api_url_is_valid(github.api_url):
        raise CollectError(API_URL, reason="api_url")

    if not os.path.isdir(folder):
        raise CollectError(NOT_A_CHECKOUT, reason="not_a_checkout")
    with Git(folder, environ=os.environ) as git:
        git.open()
        check_repository(git)
        slug = repo if repo is not None else slug_from_origin(git)
        name = branch if branch is not None else branch_from_head(git)
        tip = resolve_branch(git, name)
        if tip is None:
            document = d.Document(
                repo=slug,
                branch=name,
                head=None,
                known=(),
                skipped_files=0,
                releases=(),
                landings=(),
            )
            # GitHub is still read, so that a run without --offline reads it or is refused.
            if github is not None:
                _Joined.read(github, slug, [])
            return Collected(
                document=document,
                github="not_read" if github is None else "read",
                near_misses=0,
                tags_skipped=0,
            )
        settings = read_blob(git, tip, SETTINGS_FILE)
        check_tables(settings)
        rules, pattern = load_settings(settings)
        entries = read_landings(git, tip)
        skipped = read_changes(git, entries, rules)
        tagged, tags_skipped = read_releases(git, entries, pattern)
        setup = read_blob(git, tip, SETUP_FILE)

    short = slug.split("/", 1)[1].lower()
    nodes = node_reader(setup, repo=short)
    joined = _Joined.offline(entries) if github is None else _Joined.read(github, slug, entries)
    landings = tuple(
        d.Landing(
            id=entry.id,
            at=_utc(entry.at),
            pr=joined.pr.get(entry.id),
            commits=entry.commits,
            fix_signal=joined.fix.get(entry.id, d.fix_signal(entry.subject)),
            repairs=joined.repairs.get(entry.id, ()),
            reverts=entry.reverts,
            paths=d.Paths(**entry.paths),
            rewrites=_rewrites(entry, entries),
            nodes=nodes.names(entry.node_paths) if nodes is not None else (),
        )
        for entry in entries
    )
    releases = tuple(d.Release(tag=t.tag, at=_utc(t.at), landing=t.landing) for t in tagged)
    document = d.Document(
        repo=slug,
        branch=name,
        head=tip,
        known=joined.known,
        skipped_files=skipped,
        releases=releases,
        landings=landings,
    )
    collected = Collected(
        document=document,
        github="not_read" if github is None else "read",
        near_misses=joined.near_misses,
        tags_skipped=tags_skipped,
    )
    keep_near_miss_pulls(collected, joined.near_miss_pulls)
    elsewhere = nodes.elsewhere() if nodes is not None else None
    if elsewhere is not None:
        keep_other_repos(collected, short, elsewhere)
    if setup is not None and nodes is None:
        keep_setup_not_loaded(collected)
    return collected


def _utc(seconds: int) -> dt.datetime:
    return dt.datetime.fromtimestamp(seconds, dt.UTC)


def _rewrites(entry: Entry, entries: list[Entry]) -> tuple[d.Rewrite, ...]:
    """Sorted by the target's place on the branch, then by class."""
    place = {e.id: n for n, e in enumerate(entries)}
    order = {cls: n for n, cls in enumerate(d.CLASSES)}
    keys = sorted(entry.rewrites, key=lambda key: (place[key[0]], order[key[1]]))
    return tuple(
        d.Rewrite(target=target, cls=cls, lines=entry.rewrites[(target, cls)])
        for target, cls in keys
        if entry.rewrites[(target, cls)] > 0
    )


class _Joined:
    """What GitHub adds to the landings: each one's pull request, its title's fix signal and its
    body's Repairs refs; what is known of the other numbers named; and the near misses."""

    def __init__(self) -> None:
        self.pr: dict[str, int] = {}
        self.fix: dict[str, bool] = {}
        self.repairs: dict[str, tuple[d.RepairRef, ...]] = {}
        self.known: tuple[tuple[int, str], ...] = ()
        self.near_misses = 0
        self.near_miss_pulls: list[int] = []

    @classmethod
    def offline(cls, entries: list[Entry]) -> _Joined:
        return cls()

    @classmethod
    def read(cls, access: GitHubAccess, slug: str, entries: list[Entry]) -> _Joined:
        from ._github import Reader

        reader = Reader(access, slug=slug)
        pulls = reader.pulls()
        landing_ids = {entry.id for entry in entries}
        winner: dict[str, int] = {}
        for number, pull in pulls.items():
            if pull.merged and pull.merge_commit in landing_ids:
                held = winner.get(pull.merge_commit)
                if held is None or number < held:
                    winner[pull.merge_commit] = number

        joined = cls()
        named: set[int] = set()
        for landing, number in winner.items():
            pull = pulls[number]
            parsed = d.parse_repairs(pull.body, repo=slug)
            joined.pr[landing] = number
            joined.fix[landing] = d.fix_signal(pull.title)
            joined.repairs[landing] = parsed.refs
            joined.near_misses += parsed.near_misses
            if parsed.near_misses:
                joined.near_miss_pulls.append(number)
            named |= {ref.number for ref in parsed.refs if ref.repo is None}

        carried = set(winner.values())
        known: list[tuple[int, str]] = []
        for number in sorted(named - carried):
            found: Any = pulls.get(number)
            if found is None:
                found = reader.look_up(number)
            if found is None:
                continue
            if found is True:
                known.append((number, "issue"))
            else:
                known.append((number, "pull_merged" if found.merged else "pull_unmerged"))
        joined.known = tuple(known)
        return joined


def to_line(collected: Collected) -> str:
    """The collect line, `poisson-repairs.collect/1`, without its newline."""
    if not isinstance(collected, Collected):
        raise TypeError("collected is not a Collected")
    document = collected.document
    line = {
        "schema": COLLECT_FORMAT,
        "repo": document.repo,
        "branch": document.branch,
        "head": document.head,
        "github": collected.github,
        "landings": len(document.landings),
        "with_pr": sum(1 for landing in document.landings if landing.pr is not None),
        "releases": len(document.releases),
        "skipped_files": document.skipped_files,
        "near_misses": collected.near_misses,
        "tags_skipped": collected.tags_skipped,
    }
    return json.dumps(line, sort_keys=True, ensure_ascii=True)
