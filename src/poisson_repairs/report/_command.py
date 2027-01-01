"""`poisson-repairs report`, `candidates` and `confirm`: run the call, print, give the exit code."""

from __future__ import annotations

import sys
from collections.abc import Mapping

from poisson_repairs._saved import say_done
from poisson_repairs.collect import CollectError, GitHubAccess
from poisson_repairs.collect._command import DEFAULT_API_URL

from ._candidates import candidates, options, to_line, to_text
from ._gather import confirm, read, titles
from ._records import RESULTS_UNREADABLE, ReportError
from ._render import render, render_titled
from ._report import report

RECORDED = (
    "Recorded. It is counted once .poisson/repairs/confirmed.jsonl is committed on the "
    "measured branch."
)
ALREADY = "Already recorded."


def _access(*, offline: bool, token_env: str, environ: Mapping[str, str]) -> GitHubAccess | None:
    """Reads two environment variables: `GITHUB_API_URL` and the one `token_env` names."""
    if offline:
        return None
    token = environ.get(token_env) or None
    return GitHubAccess(api_url=environ.get("GITHUB_API_URL", DEFAULT_API_URL), token=token)


def _refused(error: Exception) -> int:
    sys.stderr.write(f"poisson-repairs: {error}\n")
    sys.stderr.flush()
    return 1


def _for_terminal(text: str) -> str:
    """The text with `?` for each character the terminal's encoding does not have."""
    encoding = sys.stdout.encoding
    return text.encode(encoding, "replace").decode(encoding)


def for_output(text: str) -> str:
    """The text with `?` for each character the output's encoding does not have. An output that
    takes them all, or that says itself what it writes for the others, is given the text as it
    is."""
    encoding = getattr(sys.stdout, "encoding", None)
    if encoding is None:
        return text
    try:
        text.encode(encoding, sys.stdout.errors or "strict")
    except UnicodeEncodeError:
        return _for_terminal(text)
    return text


def _print(text: str) -> int:
    sys.stdout.write(text)
    sys.stdout.flush()
    return 0


def run_report(
    *,
    checkout: str,
    repo: str | None,
    branch: str | None,
    offline: bool,
    token_env: str,
    results: str | None,
    inferred: bool,
    as_json: bool,
    environ: Mapping[str, str],
) -> int:
    """Prints the plain report, or with `as_json` the result document and one newline. When
    standard output is a terminal, the plain report has both titles of each repair. The results
    file is only read. Returns the exit code: 0 done, 1 refused."""
    try:
        inputs = read(
            checkout,
            repo=repo,
            branch=branch,
            github=_access(offline=offline, token_env=token_env, environ=environ),
            suggestions=not as_json,
        )
        earlier: bytes | None = None
        if results is not None:
            try:
                with open(results, "rb") as file:
                    earlier = file.read()
            except OSError:
                raise ReportError(RESULTS_UNREADABLE, reason="results") from None
        made = report(inputs, inferred=inferred, earlier=earlier)
        if as_json:
            text = made.line + "\n"
        elif sys.stdout.isatty():
            shown = [link for link in made.linked.links if link.basis != "inferred"]
            named = titles(checkout, [i for one in shown for i in (one.repairing, one.repaired)])
            text = _for_terminal(render_titled(made, named))
        else:
            text = for_output(render(made))
    except (CollectError, ReportError) as error:
        return _refused(error)
    return _print(text)


def run_candidates(
    *,
    checkout: str | None,
    repo: str | None,
    branch: str | None,
    offline: bool,
    token_env: str,
    environ: Mapping[str, str],
) -> int:
    """Prints one `poisson-repairs.candidate/1` line per pair, or nothing when there is none. When
    standard output is a terminal it prints each pair for a person instead, with both titles and
    the command that records it: the same branch and checkout, when they were given. Without a
    checkout the current folder is read."""
    folder = "." if checkout is None else checkout
    try:
        inputs = read(
            folder,
            repo=repo,
            branch=branch,
            github=_access(offline=offline, token_env=token_env, environ=environ),
            suggestions=False,
        )
        found = candidates(inputs)
        if sys.stdout.isatty():
            named = titles(folder, [i for one in found for i in (one.repairing, one.repaired)])
            ending = options(branch=branch, checkout=checkout)
            text = _for_terminal(to_text(found, named, ending=ending))
        else:
            text = "".join(to_line(candidate) + "\n" for candidate in found)
    except (CollectError, ReportError) as error:
        return _refused(error)
    return _print(text)


def run_confirm(*, checkout: str, branch: str | None, repairing: str, repaired: str) -> int:
    """Records the pair in the working tree and prints one line."""
    try:
        written = confirm(checkout, branch=branch, repairing=repairing, repaired=repaired)
    except (CollectError, ReportError) as error:
        return _refused(error)
    say_done((RECORDED if written else ALREADY) + "\n")
    return 0
