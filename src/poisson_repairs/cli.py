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


REPORT_DESCRIPTION = (
    "Read a branch as collect does and print its repairs report: the defect rate of each kind "
    "of repair evidence with its interval, escapes, the share repaired by day, and each declared "
    "process change against the period before it. With --json, print the result document "
    "(poisson-repairs.result/1) on one line in place of the report. The window and the declared "
    "changes are read from .poisson/repairs.toml as committed at the branch's head."
)

CANDIDATES_DESCRIPTION = (
    "Print pairs worth a look, one poisson-repairs.candidate/1 line each: a landing with no "
    "repair link that rewrote lines of an earlier landing. Nothing printed here is counted."
)

CONFIRM_DESCRIPTION = (
    "Record that the landing <from> repaired the earlier landing <to>, by appending one line to "
    ".poisson/repairs/confirmed.jsonl in the working tree. Reads git only and commits nothing: "
    "the pair is counted once the file is committed on the measured branch."
)

APPEND_DESCRIPTION = (
    "Compute the result document (poisson-repairs.result/1) for the head of the measured branch, "
    "with GitHub read, and add it as one line to a results file, unless the file already holds "
    "a line for this head. --to branch:<name> (the default, branch:poisson-repairs) keeps the "
    "file on a branch of origin that holds that one file; --to file:<path> writes a file on "
    "disk. A line is never changed or removed. Prints the plain report, then one line."
)

INIT_DESCRIPTION = (
    "Write the workflow that runs the Repairs Action on every push to the measured branch "
    "(.github/workflows/poisson-repairs.yml) and a settings template in which every line is a "
    "comment (.poisson/repairs.toml), at the top of the working tree. Commits nothing; an "
    "existing settings file is never changed."
)


def _checkout(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--checkout",
        default=".",
        metavar="<dir>",
        help="a folder inside the repository (default: the current folder)",
    )


def _measured(command: argparse.ArgumentParser) -> None:
    """The options that say which repo and branch are measured and whether GitHub is read."""
    command.add_argument(
        "--repo",
        default=None,
        metavar="<owner/name>",
        help="the measured repo (default: taken from the origin remote's address)",
    )
    command.add_argument(
        "--branch",
        default=None,
        metavar="<name>",
        help="the branch measured (default: the branch checked out)",
    )
    command.add_argument("--offline", action="store_true", help="read git only, not GitHub")
    command.add_argument(
        "--token-env",
        default="GITHUB_TOKEN",
        metavar="<NAME>",
        help="the environment variable that holds the GitHub token (default: GITHUB_TOKEN)",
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
    _checkout(collect)
    _measured(collect)

    report = commands.add_parser(
        "report", help="print a branch's repairs report", description=REPORT_DESCRIPTION
    )
    _checkout(report)
    _measured(report)
    report.add_argument(
        "--results",
        default=None,
        metavar="<file>",
        help="a results file to read earlier lines from; it is only read",
    )
    report.add_argument(
        "--inferred",
        action="store_true",
        help="also link a fix to the earlier landing whose lines it rewrote",
    )
    report.add_argument(
        "--json",
        action="store_true",
        help="print the result document (poisson-repairs.result/1) in place of the report",
    )

    candidates = commands.add_parser(
        "candidates", help="print pairs worth a look", description=CANDIDATES_DESCRIPTION
    )
    _checkout(candidates)
    _measured(candidates)

    confirm = commands.add_parser(
        "confirm", help="record that one landing repaired another", description=CONFIRM_DESCRIPTION
    )
    confirm.add_argument("repairing", metavar="<from>", help="the repairing landing's full id")
    confirm.add_argument("repaired", metavar="<to>", help="the repaired landing's full id")
    _checkout(confirm)
    confirm.add_argument(
        "--branch",
        default=None,
        metavar="<name>",
        help="the branch measured (default: the branch checked out)",
    )

    append = commands.add_parser(
        "append", help="add this head's line to a results file", description=APPEND_DESCRIPTION
    )
    append.add_argument(
        "--to",
        default="branch:poisson-repairs",
        metavar="<where>",
        help="branch:<name> or file:<path> (default: branch:poisson-repairs)",
    )
    _checkout(append)
    append.add_argument(
        "--repo",
        default=None,
        metavar="<owner/name>",
        help="the measured repo (default: taken from the origin remote's address)",
    )
    append.add_argument(
        "--branch",
        default=None,
        metavar="<name>",
        help="the branch measured (default: the branch checked out)",
    )
    append.add_argument(
        "--token-env",
        default="GITHUB_TOKEN",
        metavar="<NAME>",
        help="the environment variable that holds the GitHub token (default: GITHUB_TOKEN)",
    )

    init = commands.add_parser(
        "init", help="write the workflow and the settings template", description=INIT_DESCRIPTION
    )
    _checkout(init)
    init.add_argument(
        "--branch",
        default=None,
        metavar="<name>",
        help="the branch to measure (default: the branch checked out)",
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
        if args.command == "collect":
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
        if args.command in ("append", "init"):
            from poisson_repairs.action import _command as action

            if args.command == "append":
                return action.run_append(
                    to=args.to,
                    checkout=args.checkout,
                    repo=args.repo,
                    branch=args.branch,
                    token_env=args.token_env,
                    environ=os.environ,
                )
            return action.run_init(checkout=args.checkout, branch=args.branch)
        from poisson_repairs.report import _command as commands

        if args.command == "report":
            return commands.run_report(
                checkout=args.checkout,
                repo=args.repo,
                branch=args.branch,
                offline=args.offline,
                token_env=args.token_env,
                results=args.results,
                inferred=args.inferred,
                as_json=args.json,
                environ=os.environ,
            )
        if args.command == "candidates":
            return commands.run_candidates(
                checkout=args.checkout,
                repo=args.repo,
                branch=args.branch,
                offline=args.offline,
                token_env=args.token_env,
                environ=os.environ,
            )
        return commands.run_confirm(
            checkout=args.checkout,
            branch=args.branch,
            repairing=args.repairing,
            repaired=args.repaired,
        )
    except KeyboardInterrupt:
        _say("interrupted.")
        return 130
    except Exception as error:  # noqa: BLE001 - the type is told, never the text
        _say(f"the run stopped on an unexpected {type(error).__name__}.")
        return 1
