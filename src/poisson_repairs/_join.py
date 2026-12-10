"""The join of a branch's landings with the sessions that worked on them.

A session is a log's line of the sessions file, a line of the records file, or both: a record
and a log are one session when the record's `claude_session` is the log's `session`. A record
with no readable `claude_session` is a session of its own, and is never guessed to be a log.

A ref names a landing when its number is the landing's pull request and its repo is the
document's: the same slug without regard to case, or a bare name equal to the slug's name part.
A record's `merged` commit is never used to join.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from ._local import MODEL_ID, SESSION_ID

#: A value the records reader could not read in its field's form.
UNREADABLE = "unreadable"
KINDS = ("spec", "tests", "build", "release", "fix", "review", "docs", "run")
#: The task type of a landing whose build session has no record, or a record with no kind.
UNKNOWN = "unknown"

#: Why a landing has no model, in the order they are tried: the first that fits is given.
REASONS = ("no_pull_request", "no_session", "several_build_of", "several_sessions", "no_model")


@dataclass(eq=False)
class Session:
    """One session: its log's line, its records' lines, or both."""

    log: Mapping[str, Any] | None = None
    records: list[Mapping[str, Any]] = field(default_factory=list)
    #: The landings its records or its log name, by id, in the order they were first named.
    landings: dict[str, None] = field(default_factory=dict)
    #: The landings a record of it names in `build_of`, each with that record.
    built: dict[str, Mapping[str, Any]] = field(default_factory=dict)


@dataclass(frozen=True)
class Attributed:
    """A landing's task type and model, and whether a session record or a log alone gave them."""

    kind: str
    model: str
    basis: str  # "by_record" or "by_log"


def _model(value: Any) -> str | None:
    if isinstance(value, str) and value != UNREADABLE and MODEL_ID.fullmatch(value):
        return value
    return None


def _refs(value: Any) -> list[tuple[str, int]]:
    """The refs of a `pr`, `build_of` or `pulls` value; anything else in it is passed over."""
    found = []
    for ref in value if isinstance(value, list) else ():
        if isinstance(ref, Mapping):
            repo, number = ref.get("repo"), ref.get("number")
            if isinstance(repo, str) and type(number) is int:
                found.append((repo, number))
    return found


class Join:
    """The sessions of a landings document's landings."""

    def __init__(
        self, document: Any, logs: list[dict[str, Any]], records: list[dict[str, Any]]
    ) -> None:
        self.document = document
        slug = document.repo
        self._slug, self._name = slug.lower(), slug.rpartition("/")[2]
        self._by_pull: dict[int, list[str]] = {}
        for landing in document.landings:
            if landing.pr is not None:
                self._by_pull.setdefault(landing.pr, []).append(landing.id)

        self.sessions: list[Session] = []
        by_id: dict[str, Session] = {}
        for log in logs:
            ident = log.get("session")
            if isinstance(ident, str) and ident not in by_id:
                by_id[ident] = self._new(log=log)
        for record in records:
            ident = record.get("claude_session")
            if isinstance(ident, str) and SESSION_ID.fullmatch(ident):
                session = by_id.get(ident)
                if session is None:
                    session = by_id[ident] = self._new()
            else:
                session = self._new()
            session.records.append(record)

        self.of_landing: dict[str, list[Session]] = {}
        for session in self.sessions:
            for held in session.records:
                for landing in self._named(held.get("build_of")):
                    session.built.setdefault(landing, held)
                    session.landings[landing] = None
                for landing in self._named(held.get("pr")):
                    session.landings[landing] = None
            if session.log is not None:
                for landing in self._named(session.log.get("pulls")):
                    session.landings[landing] = None
            for landing in session.landings:
                self.of_landing.setdefault(landing, []).append(session)

    def _new(self, log: Mapping[str, Any] | None = None) -> Session:
        session = Session(log=log)
        self.sessions.append(session)
        return session

    def _named(self, value: Any) -> list[str]:
        """The ids of the landings these refs name."""
        found: list[str] = []
        for repo, number in _refs(value):
            if repo.lower() == self._slug or repo == self._name:
                found += self._by_pull.get(number, [])
        return found

    def attribute(self, landing: Any) -> Attributed | str:
        """The landing's task type and model, or the reason it has none.

        The build session is the one session whose record names the landing in `build_of`;
        with no such record, the landing's one session when exactly one joins. The model is the
        build session's main model from its log, else its record's. The task type is its
        record's `kind`."""
        if landing.pr is None:
            return "no_pull_request"
        joined = self.of_landing.get(landing.id, [])
        if not joined:
            return "no_session"
        builders = [session for session in joined if landing.id in session.built]
        if len(builders) > 1:
            return "several_build_of"
        if not builders and len(joined) > 1:
            return "several_sessions"
        build = builders[0] if builders else joined[0]
        record = build.built.get(landing.id) or (build.records[0] if build.records else None)
        model = _model(build.log.get("main_model")) if build.log is not None else None
        if model is None and record is not None:
            model = _model(record.get("model"))
        if model is None:
            return "no_model"
        kind = record.get("kind") if record is not None else None
        return Attributed(
            kind=kind if kind in KINDS else UNKNOWN,
            model=model,
            basis="by_record" if build.records else "by_log",
        )
