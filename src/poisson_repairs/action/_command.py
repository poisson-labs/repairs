"""`poisson-repairs append` and `init`: run the call, print, give the exit code."""

from __future__ import annotations

import sys
from collections.abc import Mapping

from poisson_repairs.collect import CollectError
from poisson_repairs.report import ReportError, render
from poisson_repairs.report._command import _access

from ._append import run
from ._init import write_both
from ._records import (
    ALREADY,
    APPENDED,
    CONFIG_LEFT,
    CONFIG_WRITTEN,
    SEE_THE_NUMBERS,
    WORKFLOW_LEFT,
    WORKFLOW_WRITTEN,
    AppendError,
)


def _refused(error: Exception) -> int:
    sys.stderr.write(f"poisson-repairs: {error}\n")
    sys.stderr.flush()
    return 1


def _print(text: str) -> int:
    sys.stdout.write(text)
    sys.stdout.flush()
    return 0


def run_append(
    *,
    to: str,
    checkout: str,
    repo: str | None,
    branch: str | None,
    token_env: str,
    environ: Mapping[str, str],
) -> int:
    """Prints the plain report and then one line when a line was appended, or one line when the
    head already has one. Reads two environment variables: `GITHUB_API_URL` and the one
    `token_env` names. Returns the exit code: 0 done, 1 refused."""
    try:
        done, made = run(
            checkout,
            repo=repo,
            branch=branch,
            github=_access(offline=False, token_env=token_env, environ=environ),
            to=to,
        )
    except (AppendError, CollectError, ReportError) as error:
        return _refused(error)
    if made is None:
        return _print(ALREADY + "\n")
    return _print(render(made) + APPENDED + "\n")


def run_init(*, checkout: str, branch: str | None) -> int:
    """Prints one line for each of the two files, then how to see the numbers of the branch."""
    try:
        done, name = write_both(checkout, branch=branch)
    except (AppendError, CollectError) as error:
        return _refused(error)
    lines = (
        WORKFLOW_WRITTEN if done.workflow_written else WORKFLOW_LEFT,
        CONFIG_WRITTEN if done.config_written else CONFIG_LEFT,
        # The name needs no quoting: `init` takes letters, digits, `.`, `_`, `-` and `/`.
        SEE_THE_NUMBERS.format(branch=name),
    )
    return _print("".join(line + "\n" for line in lines))
