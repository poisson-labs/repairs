"""A branch's landings as git gives them: ids, times, the commits each brought, reverts, the
files each changed per class, the lines of earlier landings each rewrote, and release tags.

Everything is read as bytes. Ids, numbers and status letters are ASCII; paths come from `-z`
output and are decoded as UTF-8 with `surrogateescape`; a commit message is decoded as UTF-8
with replacement and only its subject, its revert lines and, for a title, the paragraph after
GitHub's own merge line are read. No message, path or line of code is kept.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from poisson_graph.defects import CLASSES

from ._git import Git
from ._paths import PathRules, path_class
from ._records import (
    BRANCH_DETACHED,
    BRANCH_NOT_FOUND,
    COMMIT_TIMES,
    GIT_FAILED,
    OBJECT_FORMAT,
    REPO_NO_ORIGIN,
    SHALLOW,
    CollectError,
    is_id,
    is_name,
    is_slug,
)

#: A file over this many bytes, on either side, is not read line by line.
BOUND = 1_048_576

#: A landing dated more than this many seconds before an earlier one is refused.
DAY = 86_400

_REVERT = re.compile(rb"This reverts commit ([0-9a-f]{40})\.")
_REVERT_MERGE = re.compile(rb"This reverts commit ([0-9a-f]{40}), reversing")
#: The subject of the message GitHub writes on a merge; the pull request's title comes after it.
_GITHUB_MERGE = re.compile(r"Merge pull request #\d+ from \S+")
_HUNK = re.compile(rb"@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@")
_BLAME = re.compile(rb"([0-9a-f]{40}) (\d+) (\d+) (\d+)")
_REGULAR = (b"100644", b"100755")
_EMPTY_MODE = b"000000"

#: The forms of the origin remote's address a slug is taken from. A user, password or token in
#: the address is matched and dropped.
_ORIGIN_FORMS = (
    re.compile(r"https://(?:[^/@]*@)?[^/@]+/([^/]+/[^/]+)"),
    re.compile(r"ssh://(?:[^/@]*@)?[^/@]+/([^/]+/[^/]+)"),
    re.compile(r"(?:[^/@:]+@)?[^/@:]+:([^/]+/[^/]+)"),
)

#: Characters and runs that no branch name holds, which would otherwise make git read the name
#: as something else (a reflog entry, a parent, a path).
_NOT_IN_REFS = re.compile(r"[~^:?*\[\\]|@\{|\.\.")


def _failed() -> CollectError:
    return CollectError(GIT_FAILED, reason="git")


# --- the repository -----------------------------------------------------------------------------


def check_repository(git: Git) -> None:
    """Refuse a repository whose ids are not SHA-1 and a shallow clone."""
    code, out = git.run("config", "--get", "extensions.objectformat", ok=(0, 1))
    if code == 0 and out.strip().lower() not in (b"", b"sha1"):
        raise CollectError(OBJECT_FORMAT, reason="object_format")
    _, out = git.run("rev-parse", "--is-shallow-repository")
    if out.strip() == b"true":
        raise CollectError(SHALLOW, reason="shallow")


def slug_from_origin(git: Git) -> str:
    """`owner/name` from the origin remote's address. Nothing of the address is kept."""
    code, out = git.run("config", "--get", "remote.origin.url", ok=(0, 1))
    if code != 0:
        raise CollectError(REPO_NO_ORIGIN, reason="repo")
    address = out.decode("utf-8", "replace").strip()
    for form in _ORIGIN_FORMS:
        found = form.fullmatch(address)
        if found is None:
            continue
        slug = found.group(1)
        if slug.endswith(".git"):
            slug = slug[: -len(".git")]
        if is_slug(slug):
            return slug
    raise CollectError(REPO_NO_ORIGIN, reason="repo")


def current_branch(git: Git) -> str | None:
    """The branch HEAD names, or None for a detached head."""
    code, out = git.run("symbolic-ref", "-q", "HEAD", ok=(0, 1))
    ref = out.strip().decode("utf-8", "surrogateescape")
    if code != 0 or not ref.startswith("refs/heads/"):
        return None
    return ref[len("refs/heads/") :]


def branch_from_head(git: Git) -> str:
    name = current_branch(git)
    if name is None:
        raise CollectError(BRANCH_DETACHED, reason="branch")
    return name


def resolve_branch(git: Git, branch: str) -> str | None:
    """The commit the branch's tip is, from `refs/heads/<name>` or else
    `refs/remotes/origin/<name>`; None when the branch is the current one and has no commit."""
    if _NOT_IN_REFS.search(branch) is None:
        for ref in (f"refs/heads/{branch}", f"refs/remotes/origin/{branch}"):
            code, out = git.run(
                "rev-parse",
                "-q",
                "--verify",
                f"{ref}^{{commit}}".encode("utf-8", "surrogateescape"),
                ok=(0, 1),
            )
            tip = out.strip().decode("ascii", "replace")
            if code == 0:
                if not is_id(tip):
                    raise CollectError(OBJECT_FORMAT, reason="object_format")
                return tip
        if current_branch(git) == branch:
            return None
    raise CollectError(BRANCH_NOT_FOUND, reason="branch")


def read_blob(git: Git, tip: str, path: str) -> bytes | None:
    """The bytes of the file at `path` in the tree of `tip`, or None when there is no such
    file (or it is not a file)."""
    found = cat_file(git, [f"{tip}:{path}".encode()])
    kind, data = found[0]
    return data if kind == "blob" else None


# --- reading many objects at once ---------------------------------------------------------------


def cat_file(git: Git, names: list[bytes]) -> list[tuple[str | None, bytes]]:
    """Each named object's type and bytes, in order; (None, b"") for one that is missing."""
    if not names:
        return []
    _, out = git.run("cat-file", "--batch", feed=b"".join(name + b"\n" for name in names))
    found: list[tuple[str | None, bytes]] = []
    at = 0
    for _ in names:
        end = out.find(b"\n", at)
        if end < 0:
            raise _failed()
        header = out[at:end].split(b" ")
        at = end + 1
        if header[-1] == b"missing" or header[-1] == b"ambiguous":
            found.append((None, b""))
            continue
        if len(header) != 3 or not header[2].isdigit():
            raise _failed()
        size = int(header[2])
        found.append((header[1].decode("ascii", "replace"), out[at : at + size]))
        at += size + 1
    return found


def batch_check(git: Git, names: list[bytes]) -> list[tuple[str, str, int] | None]:
    """Each named object's id, type and size, in order; None for one that is missing."""
    if not names:
        return []
    _, out = git.run("cat-file", "--batch-check", feed=b"".join(name + b"\n" for name in names))
    rows = out.split(b"\n")
    found: list[tuple[str, str, int] | None] = []
    for row in rows[: len(names)]:
        parts = row.split(b" ")
        if len(parts) == 3 and parts[2].isdigit() and is_id(parts[0].decode("ascii", "replace")):
            found.append((parts[0].decode("ascii"), parts[1].decode("ascii"), int(parts[2])))
        else:
            found.append(None)
    if len(found) != len(names):
        raise _failed()
    return found


# --- commits ------------------------------------------------------------------------------------


@dataclass
class Commit:
    parents: tuple[str, ...]
    message: bytes


def read_commits(git: Git, ids: Iterable[str]) -> dict[str, Commit]:
    wanted = list(dict.fromkeys(ids))
    commits: dict[str, Commit] = {}
    for ident, (kind, data) in zip(
        wanted, cat_file(git, [i.encode() for i in wanted]), strict=True
    ):
        if kind != "commit":
            raise _failed()
        head, _, message = data.partition(b"\n\n")
        parents = []
        for line in head.split(b"\n"):
            if line.startswith(b"parent "):
                parent = line[len(b"parent ") :].decode("ascii", "replace")
                if not is_id(parent):
                    raise CollectError(OBJECT_FORMAT, reason="object_format")
                parents.append(parent)
        commits[ident] = Commit(parents=tuple(parents), message=message)
    return commits


def subject(message: bytes) -> str:
    """The message's first paragraph, its lines joined by a space, as git's `%s` gives it."""
    lines = message.decode("utf-8", "replace").split("\n")
    while lines and lines[0].strip() == "":
        lines.pop(0)
    first: list[str] = []
    for line in lines:
        if line.strip() == "":
            break
        first.append(line.strip())
    return " ".join(first)


def title(message: bytes) -> str:
    """The message's subject, or for the one GitHub writes on a merge the pull request's title:
    the paragraph after the subject, when there is one."""
    first = subject(message)
    if _GITHUB_MERGE.fullmatch(first):
        rest = message.replace(b"\r\n", b"\n").lstrip(b"\n").partition(b"\n\n")[2]
        return subject(rest) or first
    return first


def reverts_in(message: bytes) -> set[str]:
    """The ids of git's revert lines in a message: a line that is exactly `This reverts commit
    <id>.`, or starts `This reverts commit <id>, reversing`, at the first column, once trailing
    whitespace and a carriage return are dropped."""
    found: set[str] = set()
    for line in message.split(b"\n"):
        line = line.rstrip()
        whole = _REVERT.fullmatch(line) or _REVERT_MERGE.match(line)
        if whole is not None:
            found.add(whole.group(1).decode("ascii"))
    return found


# --- the branch ---------------------------------------------------------------------------------


@dataclass
class Entry:
    """One landing as read from git."""

    id: str
    at: int
    parent: str | None
    subject: str = ""
    commits: tuple[str, ...] = ()
    reverts: tuple[str, ...] = ()
    paths: dict[str, int] = field(default_factory=lambda: dict.fromkeys(CLASSES, 0))
    rewrites: dict[tuple[str, str], int] = field(default_factory=dict)
    node_paths: list[str] = field(default_factory=list)


def read_landings(git: Git, tip: str) -> list[Entry]:
    """The branch's first-parent entries, oldest first, with their committer times."""
    _, out = git.run(
        "rev-list", "--first-parent", "--reverse", "--timestamp", "--end-of-options", tip
    )
    entries: list[Entry] = []
    latest: int | None = None
    for row in out.split(b"\n"):
        if not row:
            continue
        parts = row.split(b" ")
        if len(parts) != 2:
            raise _failed()
        ident = parts[1].decode("ascii", "replace")
        if not is_id(ident):
            raise CollectError(OBJECT_FORMAT, reason="object_format")
        try:
            at = int(parts[0])
        except ValueError:
            raise CollectError(COMMIT_TIMES, reason="commit_times") from None
        if at < 0 or (latest is not None and latest - at > DAY):
            raise CollectError(COMMIT_TIMES, reason="commit_times")
        latest = at if latest is None else max(latest, at)
        entries.append(Entry(id=ident, at=at, parent=None))
    commits = read_commits(git, (entry.id for entry in entries))
    for entry in entries:
        parents = commits[entry.id].parents
        entry.parent = parents[0] if parents else None
    _read_brought(git, entries, commits)
    return entries


def _read_brought(git: Git, entries: list[Entry], commits: dict[str, Commit]) -> None:
    """Each landing's commits (its own id, then the others it brought in text order), its
    subject, and the reverts named in any of its commits' messages."""
    brought: dict[str, list[str]] = {}
    for entry in entries:
        parents = commits[entry.id].parents
        if len(parents) > 1:
            _, out = git.run("rev-list", "--end-of-options", entry.id, f"^{parents[0]}")
            others = [i for i in out.decode("ascii", "replace").split() if i != entry.id]
            for other in others:
                if not is_id(other):
                    raise CollectError(OBJECT_FORMAT, reason="object_format")
            brought[entry.id] = sorted(set(others))
    inner = read_commits(git, (i for ids in brought.values() for i in ids if i not in commits))
    for entry in entries:
        own = commits[entry.id]
        entry.subject = subject(own.message)
        others = brought.get(entry.id, [])
        entry.commits = (entry.id, *others)
        named = reverts_in(own.message)
        for other in others:
            named |= reverts_in((commits.get(other) or inner[other]).message)
        entry.reverts = tuple(sorted(named))


# --- what each landing changed ------------------------------------------------------------------


@dataclass
class Change:
    """One entry of a landing's diff against its first parent."""

    status: str
    old_mode: bytes
    new_mode: bytes
    old_blob: str
    new_blob: str
    old_path: bytes
    new_path: bytes
    binary: bool = False


def _diff_entries(git: Git, entry: Entry) -> list[Change]:
    base: list[str | bytes] = ["-r", "-z", "--raw", "--numstat", "--no-abbrev", "--no-commit-id"]
    base += ["-M100%"]
    base += ["--no-ext-diff", "--no-textconv", "--ignore-submodules=none"]
    if entry.parent is None:
        args = [*base, "--root", "--end-of-options", entry.id]
    else:
        args = [*base, "--end-of-options", entry.parent, entry.id]
    _, out = git.run("diff-tree", *args, attr_source=entry.id)
    fields = out.split(b"\0")
    if fields and fields[-1] == b"":
        fields.pop()
    changes: list[Change] = []
    i = 0
    while i < len(fields) and fields[i].startswith(b":"):
        head = fields[i][1:].split(b" ")
        if len(head) != 5:
            raise _failed()
        status = head[4][:1].decode("ascii", "replace")
        old_path = fields[i + 1]
        if status in ("R", "C"):
            new_path = fields[i + 2]
            i += 3
        else:
            new_path = old_path
            i += 2
        changes.append(
            Change(
                status=status,
                old_mode=head[0],
                new_mode=head[1],
                old_blob=head[2].decode("ascii", "replace"),
                new_blob=head[3].decode("ascii", "replace"),
                old_path=old_path,
                new_path=new_path,
            )
        )
    # The numstat rows follow: "added<TAB>deleted<TAB>path", or for a rename
    # "added<TAB>deleted<TAB>" and then the old and the new path. "-" for a count is git's own
    # verdict that a side is binary. Rows are matched to entries by their path.
    binary: set[bytes] = set()
    while i < len(fields):
        counts = fields[i].split(b"\t", 2)
        if len(counts) != 3:
            raise _failed()
        if counts[2] == b"":
            if i + 2 >= len(fields):
                raise _failed()
            path = fields[i + 2]
            i += 3
        else:
            path = counts[2]
            i += 1
        if counts[0] == b"-" or counts[1] == b"-":
            binary.add(path)
    for change in changes:
        change.binary = change.new_path in binary
    return changes


def _decode(path: bytes) -> str:
    return path.decode("utf-8", "surrogateescape")


def read_changes(git: Git, entries: list[Entry], rules: PathRules) -> int:
    """Fill each landing's paths, rewrites and the paths its nodes are read from. Returns the
    number of (landing, path) pairs skipped as binary or too large."""
    landing_place = {entry.id: place for place, entry in enumerate(entries)}
    reads: list[tuple[Entry, Change, str]] = []
    for entry in entries:
        for change in _diff_entries(git, entry):
            # An exact rename's old path belongs to the landing's nodes too, when it is not
            # ignored; the file is counted once, under its new path's class.
            if change.old_path != change.new_path:
                old = _decode(change.old_path)
                if path_class(old, rules=rules) is not None:
                    entry.node_paths.append(old)
            cls = path_class(_decode(change.new_path), rules=rules)
            if cls is None:
                continue
            entry.paths[cls] += 1
            entry.node_paths.append(_decode(change.new_path))
            if entry.parent is None or change.old_mode not in _REGULAR:
                continue
            if change.status == "M" and change.new_mode in _REGULAR:
                reads.append((entry, change, cls))
            elif change.status == "D" and change.new_mode == _EMPTY_MODE:
                reads.append((entry, change, cls))

    blobs = sorted({b for _, c, _ in reads for b in (c.old_blob, c.new_blob) if b != "0" * 40})
    sizes = {
        name: (row[2] if row is not None else BOUND + 1)
        for name, row in zip(blobs, batch_check(git, [b.encode() for b in blobs]), strict=True)
    }
    skipped = 0
    for entry, change, cls in reads:
        sides = [change.old_blob] + ([change.new_blob] if change.status == "M" else [])
        if change.binary or any(sizes[side] > BOUND for side in sides):
            skipped += 1
            continue
        for target, lines in _blamed(git, entry, change).items():
            if target in landing_place and target != entry.id:
                key = (target, cls)
                entry.rewrites[key] = entry.rewrites.get(key, 0) + lines
    return skipped


def _old_ranges(git: Git, change: Change) -> list[tuple[int, int]] | None:
    """The old side's line ranges (start, count) of a modified file's `-U0` diff; None for a
    deleted file, whose every line is old."""
    if change.status == "D":
        return None
    _, out = git.run(
        "diff",
        "-U0",
        "--no-color",
        "--no-ext-diff",
        "--no-textconv",
        "--inter-hunk-context=0",
        "--end-of-options",
        change.old_blob,
        change.new_blob,
        ok=(0, 1),
    )
    ranges: list[tuple[int, int]] = []
    for line in out.split(b"\n"):
        found = _HUNK.match(line)
        if found is None:
            continue
        start = int(found.group(1))
        count = 1 if found.group(2) is None else int(found.group(2))
        if count > 0:
            ranges.append((start, count))
    return ranges


def _blamed(git: Git, entry: Entry, change: Change) -> dict[str, int]:
    """For the old lines a landing changed or deleted in one file: the landing that wrote each,
    by `git blame --first-parent` at the first parent, summed per landing."""
    ranges = _old_ranges(git, change)
    if ranges is not None and not ranges:
        return {}
    assert entry.parent is not None
    args: list[str | bytes] = [
        "--incremental",
        "--first-parent",
        "--no-textconv",
        "--no-ignore-revs-file",
    ]
    for start, count in ranges or []:
        args += ["-L", f"{start},+{count}"]
    # No `--end-of-options` here: blame takes the word after it as a revision and then reads
    # the path as a second one. The revision is a full id, which no option can be.
    args += [entry.parent, "--", change.old_path]
    _, out = git.run("blame", *args)
    counted: dict[str, int] = {}
    for line in out.split(b"\n"):
        found = _BLAME.fullmatch(line)
        if found is not None:
            target = found.group(1).decode("ascii")
            counted[target] = counted.get(target, 0) + int(found.group(4))
    return counted


# --- release tags -------------------------------------------------------------------------------


@dataclass
class Tagged:
    tag: str
    at: int
    landing: str


def read_releases(
    git: Git, entries: list[Entry], pattern: re.Pattern[str]
) -> tuple[list[Tagged], int]:
    """The release tags of the branch, each with the newest landing it holds and its time, and
    the number of matching tags left out."""
    _, out = git.run(
        "for-each-ref", "--format=%(refname)%00%(objectname)%00%(taggerdate:raw)", "refs/tags/"
    )
    candidates: list[tuple[str, str, int | None]] = []
    skipped = 0
    for row in out.split(b"\n"):
        if not row:
            continue
        parts = row.split(b"\0")
        if len(parts) != 3 or not parts[0].startswith(b"refs/tags/"):
            raise _failed()
        name = parts[0][len(b"refs/tags/") :].decode("utf-8", "surrogateescape")
        if pattern.fullmatch(name) is None:
            continue
        if not is_name(name):
            skipped += 1
            continue
        tagger = parts[2].split(b" ")[0]
        candidates.append(
            (name, parts[1].decode("ascii", "replace"), int(tagger) if tagger.isdigit() else None)
        )

    peeled = batch_check(git, [f"{obj}^{{commit}}".encode() for _, obj, _ in candidates])
    place = {entry.id: n for n, entry in enumerate(entries)}
    times = {entry.id: entry.at for entry in entries}
    held: list[tuple[str, str, int | None]] = []
    for (name, _, when), peel in zip(candidates, peeled, strict=True):
        if peel is None or peel[1] != "commit":
            skipped += 1
            continue
        held.append((name, peel[0], when))

    loose = sorted({commit for _, commit, when in held if when is None and commit not in times})
    if loose:
        _, out = git.run(
            "rev-list", "--no-walk=unsorted", "--timestamp", "--end-of-options", *loose
        )
        for line in out.split(b"\n"):
            parts = line.split(b" ")
            if len(parts) == 2 and parts[0].isdigit():
                times[parts[1].decode("ascii", "replace")] = int(parts[0])

    found: list[Tagged] = []
    for name, commit, when in held:
        landing = _newest_landing(git, entries, place, commit)
        if landing is None:
            skipped += 1
            continue
        at = when if when is not None else times.get(commit)
        if at is None:
            raise _failed()
        found.append(Tagged(tag=name, at=at, landing=landing))
    found.sort(key=lambda t: (place[t.landing], t.at, t.tag))
    return found, skipped


def _is_ancestor(git: Git, older: str, newer: str) -> bool:
    code, _ = git.run("merge-base", "--is-ancestor", "--end-of-options", older, newer, ok=(0, 1))
    return code == 0


def _newest_landing(
    git: Git, entries: list[Entry], place: dict[str, int], commit: str
) -> str | None:
    """The newest landing that is `commit` or an ancestor of it. The landings a commit holds are
    always the oldest ones up to some landing, so the answer is found by halving."""
    if commit in place:
        return commit
    if not entries or not _is_ancestor(git, entries[0].id, commit):
        return None
    low, high = 0, len(entries) - 1
    while low < high:
        middle = (low + high + 1) // 2
        if _is_ancestor(git, entries[middle].id, commit):
            low = middle
        else:
            high = middle - 1
    return entries[low].id
