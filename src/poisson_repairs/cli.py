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

#: The last line of the help, and of what the command prints when no command is given.
START = "Start inside a git checkout with: poisson-repairs report --offline"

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
    "Print pairs worth a look: a landing with no repair link that rewrote lines of an earlier "
    "landing. At a terminal each pair has both titles and the confirm command that records it; "
    "into a pipe or a file it is one poisson-repairs.candidate/1 line. Nothing printed here is "
    "counted, and a fix that only adds lines is never listed."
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

SESSIONS_DESCRIPTION = (
    "Read Claude Code's session logs on this machine and write one line per session "
    "(poisson-repairs.sessions/1): the tokens of each model, when the session ran, how long it "
    "was active and how long it waited, its pull request links and its cost record. No prompt, "
    "message, tool input or result, title, working folder or git branch is read. The file is "
    "never written inside a git checkout."
)

RECORDS_DESCRIPTION = (
    "Read the front matter of the session records (.md files) in a folder and its subfolders "
    "and write one line per record (poisson-repairs.records/1). Each field is its value, null "
    "when absent or blank, or unreadable when it is not in its form. Prints counts, never a "
    "value. The file is never written inside a git checkout."
)

BY_MODEL_DESCRIPTION = (
    "Join a landings document with the sessions file and the records file and print the defect "
    "rate of each task type and model, with its interval, and each pair of models within one "
    "task type with one of four words (lower, higher, no significant difference, too small to "
    "tell). Observational. With --out, write the document (poisson-repairs.by-model/1) in "
    "place of the table; it is never written inside a git checkout."
)

COST_DESCRIPTION = (
    "Join a landings document with the sessions file and the records file and print what each "
    "shipped release cost in sessions, at list prices: a session's cost record where its log "
    "has one, else its tokens priced by the [prices] table of the prices file. With --out, "
    "write the document (poisson-repairs.cost/1) in place of the lines; it is never written "
    "inside a git checkout."
)

DASHBOARD_DESCRIPTION = (
    "Read a results file and write one HTML page of it to --out: each kind of repair evidence "
    "with its rate and interval, a chart of every results line, escapes, the share repaired by "
    "day, declared process changes, and every line and link in a table. The page has no script "
    "and loads nothing. With --private or --cost it also holds the rate by model or the cost "
    "per release, says so in its first line, and is never written inside a git checkout."
)


def _window(text: str) -> int:
    try:
        days = int(text)
    except ValueError:
        days = 0
    if days < 1:
        raise argparse.ArgumentTypeError("not a whole number of days of 1 or more")
    return days


def _local(command: argparse.ArgumentParser) -> None:
    """The three files the two local reports read."""
    command.add_argument(
        "--landings",
        required=True,
        metavar="<file>",
        help="a landings document, as `collect` writes one",
    )
    command.add_argument(
        "--sessions",
        default=None,
        metavar="<file>",
        help="the sessions file (default: ~/.poisson/repairs/sessions.jsonl)",
    )
    command.add_argument(
        "--records",
        default=None,
        metavar="<file>",
        help="the records file (default: ~/.poisson/repairs/records.jsonl)",
    )


def _checkout(command: argparse.ArgumentParser, *, default: str | None = ".") -> None:
    command.add_argument(
        "--checkout",
        default=default,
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
    parser = argparse.ArgumentParser(prog=PROG, description=DESCRIPTION, epilog=START)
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
    # None tells a folder that was given from the default: a given one is in the command printed.
    _checkout(candidates, default=None)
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

    sessions = commands.add_parser(
        "sessions", help="read this machine's session logs", description=SESSIONS_DESCRIPTION
    )
    sessions_collect = sessions.add_subparsers(
        dest="action", metavar="collect", required=True
    ).add_parser("collect", help="write one line per session", description=SESSIONS_DESCRIPTION)
    sessions_collect.add_argument(
        "--from",
        dest="source",
        default=None,
        metavar="<folder>",
        help="the logs folder (default: ~/.claude/projects)",
    )
    sessions_collect.add_argument(
        "--out",
        default=None,
        metavar="<file>",
        help="where the lines are written, outside any git checkout "
        "(default: ~/.poisson/repairs/sessions.jsonl)",
    )

    records = commands.add_parser(
        "records", help="read a folder of session records", description=RECORDS_DESCRIPTION
    )
    records_collect = records.add_subparsers(
        dest="action", metavar="collect", required=True
    ).add_parser("collect", help="write one line per record", description=RECORDS_DESCRIPTION)
    records_collect.add_argument(
        "--from",
        dest="source",
        required=True,
        metavar="<folder>",
        help="the folder that holds the session records",
    )
    records_collect.add_argument(
        "--out",
        default=None,
        metavar="<file>",
        help="where the lines are written, outside any git checkout "
        "(default: ~/.poisson/repairs/records.jsonl)",
    )

    by_model = commands.add_parser(
        "by-model",
        help="print the defect rate by task type and model",
        description=BY_MODEL_DESCRIPTION,
    )
    _local(by_model)
    by_model.add_argument(
        "--window-days",
        type=_window,
        default=30,
        metavar="<n>",
        help="the days a landing is given to be repaired (default: 30)",
    )
    by_model.add_argument(
        "--out",
        default=None,
        metavar="<file>",
        help="write the document here, outside any git checkout, and print nothing",
    )

    cost = commands.add_parser(
        "cost", help="print the cost of each shipped release", description=COST_DESCRIPTION
    )
    _local(cost)
    cost.add_argument(
        "--config",
        default=None,
        metavar="<file>",
        help="the file that holds the price table, kept outside every repository "
        "(default: ~/.poisson/repairs/prices.toml)",
    )
    cost.add_argument(
        "--out",
        default=None,
        metavar="<file>",
        help="write the document here, outside any git checkout, and print nothing",
    )

    dashboard = commands.add_parser(
        "dashboard", help="write a page of a results file", description=DASHBOARD_DESCRIPTION
    )
    dashboard.add_argument(
        "--from",
        dest="source",
        required=True,
        metavar="<results.jsonl>",
        help="a results file, as `append` keeps one; it is only read",
    )
    dashboard.add_argument(
        "--out", required=True, metavar="<file.html>", help="where the page is written"
    )
    dashboard.add_argument(
        "--private",
        default=None,
        metavar="<by-model.json>",
        help="a by-model document, as `by-model --out` writes one; the page becomes private",
    )
    dashboard.add_argument(
        "--cost",
        default=None,
        metavar="<cost.json>",
        help="a cost document, as `cost --out` writes one; the page becomes private",
    )
    dashboard.add_argument(
        "--repo",
        default=None,
        metavar="<owner/name>",
        help="the repo the page is for, when two in the file have the branch; with --branch",
    )
    dashboard.add_argument(
        "--branch",
        default=None,
        metavar="<name>",
        help="the branch the page is for, when the file holds more than one",
    )
    dashboard.set_defaults(usage=dashboard)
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
            parser.print_help(sys.stderr)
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
        if args.command == "sessions":
            from poisson_repairs import sessions

            return sessions.run(source=args.source, out=args.out)
        if args.command == "records":
            from poisson_repairs import records

            return records.run(source=args.source, out=args.out)
        if args.command == "by-model":
            from poisson_repairs import bymodel

            return bymodel.run(
                landings=args.landings,
                sessions=args.sessions,
                records=args.records,
                window_days=args.window_days,
                out=args.out,
            )
        if args.command == "cost":
            from poisson_repairs import cost

            return cost.run(
                landings=args.landings,
                sessions=args.sessions,
                records=args.records,
                config=args.config,
                out=args.out,
            )
        if args.command == "dashboard":
            if args.repo is not None and args.branch is None:
                try:
                    args.usage.error("--repo is given only with --branch")
                except SystemExit:
                    return 2
            from poisson_repairs import dashboard

            return dashboard.run(
                source=args.source,
                out=args.out,
                private=args.private,
                cost=args.cost,
                repo=args.repo,
                branch=args.branch,
            )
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
