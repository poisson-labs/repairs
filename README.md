# Poisson Repairs

Which changes to a repository later needed a repair, read from its own history.

This repository is private and has had no release yet. It holds the first part only: the
collectors, which read one branch of a git repository, and its pull requests on GitHub, into a
landings document that Poisson Graph's engine reads. The statistics and the report come later.

- Python 3.11 to 3.14, and git 2.24 or newer on the path. Tested on macOS and Linux. MIT
  licensed.
- One dependency: `poisson-graph` (0.1.2 or newer, below 0.3), whose engine reads and writes the
  landings document.
- It reads git read only: it never writes to the repository, its working tree or its index, and
  takes nothing from the working tree.
- It opens a connection only to read GitHub's API, with GET only, and only without `--offline`.

## Install

From a clone of this repository:

    python3 -m venv .venv && source .venv/bin/activate
    pip install -e .

## `collect`

    poisson-repairs collect --out <file> [--checkout <dir>] [--repo <owner/name>]
                            [--branch <name>] [--offline] [--token-env <NAME>]

It reads one branch of the repository `--checkout` is in (default: the current folder) and writes
its landings document to `--out`. The document is never printed.

| option | meaning |
|---|---|
| `--out <file>` | required. Where the landings document is written |
| `--checkout <dir>` | a folder inside the repository; default, the current folder |
| `--repo <owner/name>` | the measured repo. Without it, it is taken from the `origin` remote's address (`https://<host>/<owner>/<name>`, `ssh://<user>@<host>/<owner>/<name>` or `<user>@<host>:<owner>/<name>`, with or without `.git`). Any user, password or token in that address is dropped unread |
| `--branch <name>` | the branch measured, as a local branch or else under `origin`. Without it, the branch checked out; a detached head is refused |
| `--offline` | read git only, not GitHub |
| `--token-env <NAME>` | the environment variable that holds a GitHub token; default `GITHUB_TOKEN` |

A **landing** is one entry of the branch's first-parent history, oldest first. For each landing
the document holds its id and time, the commits it brought, the commits its messages say it
reverts, how many files it changed as product, as tests and CI and as docs, how many lines of
earlier landings it rewrote (by `git blame --first-parent`), the parts of the system its files
belong to (from `poisson.toml` at the head, when there is one), and, with GitHub read, the pull
request it was merged as and the issues and pull requests its `Repairs #N` lines name. Release
tags (`v1.2.3` by default) are kept with the landing each one holds.

A path is checked against `ignore`, then `tests_ci`, then `docs`; one that matches none is
product. By default nothing is ignored, `tests_ci` is `tests/**`, `test/**`, `**/test_*.py`,
`**/*_test.py`, `**/*_test.go`, `**/conftest.py` and `.github/**`, and `docs` is `docs/**`,
`**/*.md`, `**/*.rst`, `LICENSE`, `LICENSE.*`, `NOTICE` and `NOTICE.*`. In a pattern `**` is
any number of whole folders, and `*` and `?` match within one part. The lists, and which tags
are releases, can be set in `.poisson/repairs.toml` at the head of the branch; a list given
there takes the place of the default one:

```toml
[paths]
ignore = ["vendor/**"]

[releases]
tag = 'v[0-9]+(\.[0-9]+){1,3}'
```

A file is read only as git has it in a commit. Settings that would change what git reads (a
diff algorithm, the indent heuristic, an attributes file, ignored revisions for blame, rename
detection, grafts and replace refs, an external diff or a text conversion) are set aside, so two
machines give the same document for the same head. Two exceptions: with git 2.40 or newer, the
commit's own `.gitattributes` can mark a file binary; older git has no way to read attributes
from a commit, so it judges a file binary by its bytes alone. And the repository's own
`info/attributes`, in its git dir, is still read, since git has no switch to skip it.

### GitHub

Without `--offline` it reads, with GET only, from `GITHUB_API_URL` (default
`https://api.github.com`): the repo's pull requests, and the issues its `Repairs` lines name
that are not pull requests on the list. The address must be `https://`, or `http://` to
`127.0.0.1`, `::1` or `localhost`. The token, when the variable `--token-env` names is set, is
sent as `Authorization: Bearer <token>` to that address and nowhere else. Without a token a
public repo is still read. A read that is refused, fails, times out or is cut short refuses the
whole run; it never falls back to an offline read.

Of a pull request it keeps the number, whether and as what commit it was merged, its title's fix
word and its body's `Repairs` lines. No title, body, account or other field is written anywhere.

### What it writes and prints

The file at `--out` is one `poisson-graph.landings/1` document and one newline, written whole: a
failed run leaves the earlier file, or none. Poisson Graph's strict reader
(`poisson_graph.defects.from_json`) reads it back. Two runs at one head give the same file, byte
for byte, whatever the working tree, the clock or the current folder (and with GitHub read, while
GitHub's answers are the same).

On standard output it prints one line, a `poisson-repairs.collect/1` object:

    {"branch": "main", "github": "read", "head": "e575...", "landings": 5, "near_misses": 1, "releases": 2, "repo": "acme/shop", "schema": "poisson-repairs.collect/1", "skipped_files": 1, "tags_skipped": 1, "with_pr": 3}

`near_misses` counts lines in the merged pull requests' bodies that look like a `Repairs` line
but are not one (`repairs #3`, `Repairs: #2`). `skipped_files` counts changed files whose lines
were not read because they are binary or over 1 MiB. `tags_skipped` counts tags that look like a
release but hold no landing of the branch.

### Exit codes

| code | meaning |
|---|---|
| 0 | done: the file is written and the line printed |
| 1 | refused: one line, `poisson-repairs: <sentence>`, on standard error; nothing written |
| 2 | the command line is wrong: the usage on standard error |

An interrupt exits 130. A refusal's sentence is fixed text: it names no path, address, branch,
tag, commit, person or token.

## From Python

```python
from poisson_repairs.collect import GitHubAccess, collect, to_line

got = collect(".", repo=None, branch=None, github=None)  # no GitHub read
print(to_line(got))
document = got.document  # a poisson_graph.defects.Document
```

`github=GitHubAccess(api_url="https://api.github.com", token=...)` reads GitHub. A refused run
raises `CollectError`, whose `reason` is one of `COLLECT_REASONS`.

## Development

    python3 -m venv .venv && source .venv/bin/activate
    pip install -e ".[dev]"
    ruff check .
    mypy
    python -m pytest -q

The tests build real git repositories and drive the real `git`; the GitHub tests run against a
stand-in on a loopback port, so no test reaches the network.
