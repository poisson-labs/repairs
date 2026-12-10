"""A stand-in for the GitHub API on a loopback port, started and stopped by the test.

It serves the three addresses the collector may ask for, for one repo: the list of pull
requests in pages, one issue, one pull request. It answers as GitHub does (a page is 30 unless
`per_page` says otherwise; every object carries the fields GitHub sends, most of which the
collector must not keep) and it records every request it receives, whatever the method or path.
"""

from __future__ import annotations

import dataclasses
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable
from urllib.parse import parse_qs, urlsplit

#: Returned by a rule to close the connection with no answer at all.
CLOSE = object()

Answer = Any  # (status, headers, body) or CLOSE


@dataclasses.dataclass(frozen=True)
class Seen:
    """One request the stand-in received."""

    method: str
    target: str
    headers: dict[str, str]

    @property
    def path(self) -> str:
        return urlsplit(self.target).path

    @property
    def query(self) -> dict[str, list[str]]:
        return parse_qs(urlsplit(self.target).query, keep_blank_values=True)


def answer(status: int, value: Any = None, *, headers: dict[str, str] | None = None, body: bytes | None = None) -> Answer:
    data = body if body is not None else json.dumps(value).encode("utf-8")
    return status, {"Content-Type": "application/json; charset=utf-8", **(headers or {})}, data


def pull(number: int, *, merged: str | None = None, sha: str | None = None, title: str | None = "A change", body: str | None = "", state: str | None = None, extra: dict[str, Any] | None = None, elsewhere: str = "https://api.github.invalid") -> dict[str, Any]:
    """A pull request as the list serves it. `merged` is the id of the commit it was merged as
    (it then has a `merged_at`); `sha` sets `merge_commit_sha` on one that is not merged."""
    base = f"{elsewhere}/repos/acme/shop"
    item = {
        "url": f"{base}/pulls/{number}",
        "id": 9_000_000 + number,
        "node_id": f"PR_{number}",
        "html_url": f"{elsewhere}/acme/shop/pull/{number}",
        "issue_url": f"{base}/issues/{number}",
        "commits_url": f"{base}/pulls/{number}/commits",
        "number": number,
        "state": state or ("closed" if merged else "open"),
        "locked": False,
        "title": title,
        "user": {"login": "someone", "id": 1, "type": "User"},
        "body": body,
        "created_at": "2023-11-01T00:00:00Z",
        "updated_at": "2023-11-02T00:00:00Z",
        "closed_at": "2023-11-02T00:00:00Z" if merged else None,
        "merged_at": "2023-11-02T00:00:00Z" if merged else None,
        "merge_commit_sha": merged or sha,
        "assignees": [],
        "requested_reviewers": [{"login": "a-reviewer", "id": 2}],
        "labels": [{"name": "kind/change"}],
        "draft": False,
        "head": {"label": "acme:topic", "ref": "topic", "sha": "1" * 40, "repo": None},
        "base": {"label": "acme:main", "ref": "main", "sha": "2" * 40},
        "_links": {"self": {"href": f"{base}/pulls/{number}"}, "issue": {"href": f"{base}/issues/{number}"}},
        "merged_by": {"login": "a-merger", "id": 3} if merged else None,
    }
    item.update(extra or {})
    return item


def issue(number: int, *, is_pull: bool = False, title: str = "A report", body: str = "", elsewhere: str = "https://api.github.invalid") -> dict[str, Any]:
    item: dict[str, Any] = {
        "url": f"{elsewhere}/repos/acme/shop/issues/{number}",
        "number": number,
        "title": title,
        "body": body,
        "state": "open",
        "user": {"login": "someone", "id": 1},
        "labels": [],
    }
    if is_pull:
        item["pull_request"] = {"url": f"{elsewhere}/repos/acme/shop/pulls/{number}", "merged_at": None}
    return item


class Hub:
    """The stand-in. Use it as a context manager; `url` is its address."""

    def __init__(self, *, slug: str = "acme/shop", prefix: str = "") -> None:
        self.slug = slug
        self.prefix = prefix
        #: The list, in the order created. A number may be given twice, to sit on two pages.
        self.pulls: list[dict[str, Any]] = []
        #: What `/issues/N` answers: an object, or a status (301, 404, 410, ...).
        self.issues: dict[int, Any] = {}
        #: What `/pulls/N` answers for a number the list does not hold.
        self.late_pulls: dict[int, dict[str, Any]] = {}
        #: Headers added to every answer.
        self.headers: dict[str, str] = {}
        #: Called with each request before anything else; an answer it returns is sent as is.
        self.rule: Callable[[Seen], Answer | None] | None = None
        self.requests: list[Seen] = []
        self._lock = threading.Lock()
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    # --- life ----------------------------------------------------------------------------------

    def __enter__(self) -> "Hub":
        hub = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: Any) -> None:
                pass

            def _any(self) -> None:
                seen = Seen(self.command, self.path, {k.lower(): v for k, v in self.headers.items()})
                with hub._lock:
                    hub.requests.append(seen)
                reply = hub.reply(seen)
                if reply is CLOSE:
                    self.close_connection = True
                    try:
                        self.connection.shutdown(2)
                    except OSError:
                        pass
                    return
                status, headers, body = reply
                self.send_response(status)
                for key, value in {**hub.headers, **headers}.items():
                    self.send_header(key, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)

            do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = _any

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        assert self._server is not None and self._thread is not None
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=10)

    @property
    def port(self) -> int:
        assert self._server is not None
        return self._server.server_address[1]

    @property
    def host(self) -> str:
        return f"127.0.0.1:{self.port}"

    @property
    def url(self) -> str:
        return f"http://{self.host}{self.prefix}"

    # --- answers -------------------------------------------------------------------------------

    def reply(self, seen: Seen) -> Answer:
        if self.rule is not None:
            ruled = self.rule(seen)
            if ruled is not None:
                return ruled
        root = f"{self.prefix}/repos/{self.slug}"
        path = seen.path
        if seen.method != "GET":
            return answer(405, {"message": "Method Not Allowed"})
        if path == f"{root}/pulls":
            query = seen.query
            size = int(query.get("per_page", ["30"])[0])
            page = int(query.get("page", ["1"])[0])
            return answer(200, self.pulls[(page - 1) * size:page * size])
        if path.startswith(f"{root}/pulls/"):
            number = path[len(f"{root}/pulls/"):]
            for item in [*self.pulls, *self.late_pulls.values()]:
                if str(item.get("number")) == number:
                    return answer(200, item)
            return answer(404, {"message": "Not Found"})
        if path.startswith(f"{root}/issues/"):
            number = path[len(f"{root}/issues/"):]
            found = self.issues.get(int(number)) if number.isdigit() else None
            if isinstance(found, int):
                return answer(found, {"message": "No"})
            if found is not None:
                return answer(200, found)
            return answer(404, {"message": "Not Found"})
        return answer(404, {"message": "Not Found"})

    # --- reading what was asked ------------------------------------------------------------------

    def targets(self) -> list[str]:
        with self._lock:
            return [seen.target for seen in self.requests]

    def pages(self) -> list[Seen]:
        """The list requests, in the order received."""
        with self._lock:
            return [seen for seen in self.requests if seen.path == f"{self.prefix}/repos/{self.slug}/pulls"]


def on_page(page: int, reply: Answer) -> Callable[[Seen], Answer | None]:
    """A rule that answers the list request for `page` with `reply` and leaves the rest alone."""

    def rule(seen: Seen) -> Answer | None:
        if seen.path.endswith("/pulls") and seen.query.get("page", ["1"])[0] == str(page):
            return reply
        return None

    return rule
