"""The `poisson-repairs` command.

Exit codes, for every command: 0 done, 1 refused (one line on standard error), 2 the command line
itself is wrong (argparse's usage). An interrupt exits 130.

A command's module is imported only when that command runs, so `--version` and the usage load
nothing but this module and the standard library.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence

from poisson_repairs import __version__

PROG = "poisson-repairs"

DESCRIPTION = "Which changes to a repository later needed a repair, read from its own history."

COLLECT_DESCRIPTION = (
    "Read a branch's landings from git, and its pull requests from GitHub's API unless --offline "
    "is given, and write the landings document (poisson-graph.landings/1) to --out. Prints one "
    "line, poisson-repairs.collect/1, on standard output."
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=PROG, description=DESCRIPTION)
    parser.add_argument("--version", action="version", version=f"{PROG} {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="<command>")

    collect = commands.add_parser(
        "collect", help="write a branch's landings document", description=COLLECT_DESCRIPTION
    )
    collect.add_argument(
        "--out", required=True, metavar="<file>", help="where the landings document is written"
    )
    collect.add_argument(
        "--checkout",
        default=".",
        metavar="<dir>",
        help="a folder inside the repository (default: the current folder)",
    )
    collect.add_argument(
        "--repo",
        default=None,
        metavar="<owner/name>",
        help="the measured repo (default: taken from the origin remote's address)",
    )
    collect.add_argument(
        "--branch",
        default=None,
        metavar="<name>",
        help="the branch measured (default: the branch checked out)",
    )
    collect.add_argument("--offline", action="store_true", help="read git only, not GitHub")
    collect.add_argument(
        "--token-env",
        default="GITHUB_TOKEN",
        metavar="<NAME>",
        help="the environment variable that holds the GitHub token (default: GITHUB_TOKEN)",
    )
    return parser


def _say(sentence: str) -> None:
    sys.stderr.write(f"{PROG}: {sentence}\n")
    sys.stderr.flush()


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line `argv` (default: the process's own) and return its exit code."""
    parser = _parser()
    try:
        try:
            args = parser.parse_args(argv)
        except SystemExit as stop:
            return stop.code if isinstance(stop.code, int) else 2
        if args.command is None:
            parser.print_usage(sys.stderr)
            return 2
        from poisson_repairs.collect._command import run

        return run(
            out=args.out,
            checkout=args.checkout,
            repo=args.repo,
            branch=args.branch,
            offline=args.offline,
            token_env=args.token_env,
            environ=os.environ,
        )
    except KeyboardInterrupt:
        _say("interrupted.")
        return 130
    except Exception as error:  # noqa: BLE001 - the type is told, never the text
        _say(f"the run stopped on an unexpected {type(error).__name__}.")
        return 1
