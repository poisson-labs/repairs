"""`poisson-repairs collect`: run `collect`, write the landings document whole, print the line."""

from __future__ import annotations

import os
import sys
import tempfile
from collections.abc import Mapping

from poisson_graph.defects import to_json

from poisson_repairs._saved import say_done

from ._collect import collect, to_line
from ._records import OUT, CollectError, GitHubAccess

DEFAULT_API_URL = "https://api.github.com"


def run(
    *,
    out: str,
    checkout: str,
    repo: str | None,
    branch: str | None,
    offline: bool,
    token_env: str,
    environ: Mapping[str, str],
) -> int:
    """The command. Reads two environment variables: `GITHUB_API_URL` and the one `token_env`
    names. Returns the exit code: 0 done, 1 refused."""
    github = None
    if not offline:
        token = environ.get(token_env) or None
        github = GitHubAccess(api_url=environ.get("GITHUB_API_URL", DEFAULT_API_URL), token=token)
    try:
        collected = collect(checkout, repo=repo, branch=branch, github=github)
        write(out, (to_json(collected.document) + "\n").encode("ascii"))
    except CollectError as error:
        sys.stderr.write(f"poisson-repairs: {error}\n")
        sys.stderr.flush()
        return 1
    say_done(to_line(collected) + "\n")
    return 0


def write(out: str, data: bytes) -> None:
    """Write `data` to `out` whole: to a temporary file in the same folder, renamed over the
    target. A failure leaves the earlier file, or none, and no temporary file."""
    target = os.path.abspath(out)
    folder = os.path.dirname(target)
    try:
        handle, temporary = tempfile.mkstemp(prefix=".poisson-repairs-", suffix=".tmp", dir=folder)
    except OSError:
        raise CollectError(OUT, reason="out") from None
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        os.chmod(temporary, 0o666 & ~_umask())
        os.replace(temporary, target)
    except BaseException as error:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        if isinstance(error, OSError):
            raise CollectError(OUT, reason="out") from None
        raise


def _umask() -> int:
    mask = os.umask(0o022)
    os.umask(mask)
    return mask
