"""Reading one repo's pull requests from GitHub's API, with GET only.

This module is imported only when GitHub is read: it is the one place a network module is
loaded. Every address is built here from the configured base; none is taken from an answer.
Nothing is retried, no redirect is followed, each request waits at most 30 seconds and each
answer may be at most 64 MiB. Of each pull request only its number, whether and as what commit
it was merged, its title and its body are kept, in memory; of an issue, only whether it is a
pull request.
"""

from __future__ import annotations

import http.client
import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from .. import __version__
from ._records import (
    GITHUB_NO_ANSWER,
    GITHUB_SHAPE,
    GITHUB_TOO_LARGE,
    CollectError,
    GitHubAccess,
    NotShown,
    github_rate_limit,
    github_status,
    is_id,
)

PAGE = 100
TIMEOUT = 30
LIMIT = 64 * 1024 * 1024

#: An issue lookup answered with one of these leaves the number unknown.
ABSENT = (301, 404, 410)


@dataclass(frozen=True)
class Pull:
    number: int
    merged: bool
    merge_commit: str | None
    title: str | None
    body: str | None


class _Gone(Exception):
    """An issue lookup answered 301, 404 or 410."""


class Reader:
    """GitHub's API for one repo."""

    def __init__(self, access: GitHubAccess, *, slug: str) -> None:
        split = urlsplit(access.api_url)
        self._secure = split.scheme == "https"
        self._host = split.hostname or ""
        self._port = split.port
        self._root = split.path.rstrip("/") + f"/repos/{slug}"
        self._headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": f"poisson-repairs/{__version__}",
        }
        self._token = access.token is not None
        if access.token is not None:
            self._headers["Authorization"] = f"Bearer {access.token}"

    # --- the requests ----------------------------------------------------------------------------

    def pulls(self) -> dict[int, Pull]:
        """Every pull request of the repo, by number; a number seen twice is taken once."""
        found: dict[int, Pull] = {}
        page = 1
        while True:
            items = self._get(
                f"/pulls?state=all&sort=created&direction=asc&per_page={PAGE}&page={page}",
                first=page == 1,
            )
            if not isinstance(items, list):
                raise _shape()
            for item in items:
                pull = _pull(item)
                found.setdefault(pull.number, pull)
            if len(items) < PAGE:
                return found
            page += 1

    def look_up(self, number: int) -> Pull | bool | None:
        """What a number the list did not hold is: a pull request, True for an issue, or None
        when GitHub answers that it is moved, missing or gone."""
        try:
            answer = self._get(f"/issues/{number}", lookup=True)
        except _Gone:
            return None
        if not isinstance(answer, dict):
            raise _shape()
        if "pull_request" not in answer:
            return True
        pull = _pull(self._get(f"/pulls/{number}"))
        if pull.number != number:
            raise _shape()
        return pull

    # --- one request -----------------------------------------------------------------------------

    def _get(self, tail: str, *, first: bool = False, lookup: bool = False) -> Any:
        status, headers, body = self._fetch(self._root + tail)
        if status == 429 or (
            status == 403
            and (headers.get("x-ratelimit-remaining") == "0" or "retry-after" in headers)
        ):
            sentence = github_rate_limit(status, token=self._token)
            raise CollectError(sentence, reason="github_rate_limit")
        if first and status in (401, 403, 404):
            raise NotShown(status, token=self._token)
        if lookup and status in ABSENT:
            raise _Gone
        if status != 200:
            raise CollectError(github_status(status), reason="github_failed")
        try:
            return json.loads(body.decode("utf-8"))
        except (ValueError, RecursionError):
            raise _shape() from None

    def _fetch(self, target: str) -> tuple[int, dict[str, str], bytes]:
        kind = http.client.HTTPSConnection if self._secure else http.client.HTTPConnection
        connection = kind(self._host, self._port, timeout=TIMEOUT)
        try:
            connection.request("GET", target, headers=self._headers)
            response = connection.getresponse()
            headers = {key.lower(): value for key, value in response.getheaders()}
            body = response.read(LIMIT + 1)
        except (OSError, http.client.HTTPException, ValueError):
            raise CollectError(GITHUB_NO_ANSWER, reason="github_failed") from None
        finally:
            connection.close()
        if len(body) > LIMIT:
            raise CollectError(GITHUB_TOO_LARGE, reason="github_failed")
        return response.status, headers, body


def _shape() -> CollectError:
    return CollectError(GITHUB_SHAPE, reason="github_failed")


_FIELDS = ("number", "merged_at", "merge_commit_sha", "title", "body")


def _pull(item: object) -> Pull:
    """The five fields kept of a pull request, each checked; nothing else of it is read."""
    if not isinstance(item, dict) or any(key not in item for key in _FIELDS):
        raise _shape()
    number = item["number"]
    if type(number) is not int or number <= 0:
        raise _shape()
    sha = item["merge_commit_sha"]
    if sha is not None and not is_id(sha):
        raise _shape()
    for key in ("merged_at", "title", "body"):
        if item[key] is not None and not isinstance(item[key], str):
            raise _shape()
    return Pull(
        number=number,
        merged=item["merged_at"] is not None,
        merge_commit=sha,
        title=item["title"],
        body=item["body"],
    )
