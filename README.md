# Poisson Repairs

Which changes to a repository later needed a repair, read from its own history.

This repository is private and has had no release yet. It holds two parts: the collectors,
which read one branch of a git repository, and its pull requests on GitHub, into a landings
document that Poisson Graph's engine reads; and the report, which turns that document into
defect rates with their intervals.

| command | what it does |
|---|---|
| `collect` | writes a branch's landings document |
| `report` | prints the branch's repairs report, or with `--json` its result document |
| `candidates` | prints pairs of landings worth a look; nothing it prints is counted |
| `confirm` | records that one landing repaired another |

- Python 3.11 to 3.14, and git 2.24 or newer on the path. Tested on macOS and Linux. MIT
  licensed.
- Two dependencies: `poisson-graph` (0.1.2 or newer, below 0.3), whose engine reads the landings
  document, links repairs and counts them; and `poisson-prove` (0.6.0 or newer), which computes
  every interval, p-value and detection limit a report holds. This package computes none of its
  own.
- It reads git read only: it never writes to the repository or its index. The one file it writes
  in a working tree is the one `confirm` is asked to write.
- It opens a connection only to read GitHub's API, with GET only, and only without `--offline`.
  `confirm` never reads GitHub. It calls no model and sends nothing anywhere else.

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

The same for every command:

| code | meaning |
|---|---|
| 0 | done |
| 1 | refused: one line, `poisson-repairs: <sentence>`, on standard error; nothing on standard output and nothing written |
| 2 | the command line is wrong: the usage on standard error |

An interrupt exits 130. A refusal's sentence is fixed text: it names no path, address, branch,
tag, commit, person or token, and of a file's bad line it gives the line's number at most.

## `report`

    poisson-repairs report [--checkout <dir>] [--repo <owner/name>] [--branch <name>]
                           [--offline] [--token-env <NAME>]
                           [--results <file>] [--inferred] [--json]

It reads the branch as `collect` does, with the same five options and the same two environment
variables, and prints the report on standard output. There is no `--out`.

| option | meaning |
|---|---|
| `--json` | print the result document, `poisson-repairs.result/1`, on one line in place of the report |
| `--inferred` | also link a fix to the earlier landing whose lines it rewrote, and print the range from code alone |
| `--results <file>` | a results file of earlier result documents, one per line. It is only read |

### What is counted

A **repair link** is a pair of landings, the later one repairing the earlier one. There are four
kinds of evidence for one, and each is counted on its own:

| kind | the evidence |
|---|---|
| labeled | a `Repairs #N` line in the later landing's pull request |
| revert | git's own `This reverts commit` line |
| confirmed | a pair a person recorded with `confirm` and committed |
| inferred | a landing with a fix word in its title that rewrote lines of the earlier one (`--inferred` only) |

**Labeled, revert, confirmed and inferred numbers are never added together.** Each has its own
block in the report, its own keys in the document and its own count of escapes. A pair linked on
two kinds of evidence is counted in each and summed in neither. The one combined count is the top
of the inferred range, and it is that range's own definition: a landing repaired by a revert or
by an inferred link, counted once.

- The **window** is the days a landing is given to be repaired: 30 unless the settings say
  otherwise. A landing is **matured** once it is that old.
- The **defect rate** is, of the matured landings, the share repaired within the window. A
  landing younger than the window is in no rate.
- The **repair share** is, of all landings, the share that are themselves repairs.
- An **escape** is a repair of a landing that a release had already shipped without it.
- Every count is as of the latest landing on the branch, never the clock: one head gives one
  answer, today or in a year.

### Settings

The window, the fewest rewritten lines the same-lines rule and `candidates` take, and the
process changes to compare across are read from `.poisson/repairs.toml` as committed at the head
of the branch. There is no option and no environment variable for any of them.

```toml
[report]
window_days = 30
min_lines = 1

[[process_change]]
name = "review at merge"
at = 2026-12-10T00:00:00Z
```

| key | default | rule |
|---|---|---|
| `[report] window_days` | 30 | a whole number from 1 to 3650 |
| `[report] min_lines` | 1 | a whole number from 1 to 1,000,000 |
| `[[process_change]] name` | required | 1 to 80 printable characters with no space at either end; not `baseline`; no two changes share one |
| `[[process_change]] at` | required | a date-time with an offset; each later than the one before it in the file |

At most 50 process changes. A key that is not in this table is refused. With changes declared
there is one more **period** than changes: `baseline`, then one named for each change. A landing
belongs to the last period that had started when it landed; a landing repaired by a landing of a
later period still counts in its own.

### The numbers

A rate is printed as `12.5% (5 of 40), 95% interval 5.5% to 26.1%`. All of these are
`poisson_prove.stats`'s answers for the counts:

| number | from |
|---|---|
| a rate's interval | `wilson`, at Prove's `WILSON_LEVEL` |
| whether two periods differ (`p`) | `fisher_test`, Fisher's exact test |
| `p` once several comparisons are read together | `holm`, at Prove's `DEFAULT_Q` |
| the interval on the change, after minus before | `interval_rd` |
| the smallest fall the comparison could have caught | `mde_two_proportion`, at Prove's `POWER` |
| the share repaired by each day | `kaplan_meier`, which counts a young landing for the days it has |

The smallest fall is a normal approximation for two shares, while `p` is from Fisher's exact
test. It says how large a fall the comparison was sized to catch; it is not a bound computed from
the test that ran. The curve has no interval.

The inferred range is two rates and the span between them: the low end is the revert rate, the
high end the rate of landings repaired by a revert or an inferred link, and the range runs from
the low rate's lower bound to the high rate's upper bound. It is the range between a strict rule
and a loose one, each with its sampling interval. It is not a bound on the true rate: the
same-lines rule misses repairs it cannot see.

### The word for a process change

Each declared change is compared with the period before it, on matured landings only, and gets
one word. The rows are tried in order:

| word | when |
|---|---|
| `too small to tell` | either period has no matured landing |
| `lower` | the adjusted `p` is below Prove's `DEFAULT_Q` and the rate fell |
| `higher` | the adjusted `p` is below it and the rate rose |
| `too small to tell` | no fall could have been caught: the period before has no repair, or even a fall to zero is below what the comparison could catch |
| `no significant change` | otherwise |

So a rise or a fall that holds after the correction is always `higher` or `lower`. `no
significant change` is always printed with the smallest fall the comparison could have caught,
and `too small to tell` with its reason. No output says that a process change worked, failed or
should be kept.

Given `--results`, the report also says when each change was first seen: a change that first
appears in a line computed after the change took effect was declared in hindsight.

### What the report says

The blocks, in order. One marked "when" is left out otherwise.

| heading | holds |
|---|---|
| `Repairs report` | the repo, the branch, the head, the time counted to, the window, and the counts of landings |
| `Labeled repairs` | the defect rate, the repair share, the links, the `Repairs` lines that link to nothing and why, the near misses |
| `Reverts` | the same for reverts |
| `Confirmed links` | the same for confirmed pairs |
| `Inferred from code alone` | when `--inferred` is given: the low and high rates and the range |
| `Escapes` | one line per kind of evidence, with the releases that held an unrepaired landing or shipped its repair |
| `Share repaired by day` | the labeled curve at days 7 and 14 and at the window |
| `Periods` | when a process change is declared: each period's rate, and each comparison |
| `By class` | the labeled and revert rates of product, tests and CI, and docs |
| `By part of the system` | when a landing belongs to a part named in `poisson.toml`: the same per part |
| `Suggested, not counted` | when the working tree has suggested pairs that are not confirmed |
| `Limits` | three sentences, every time |

These sentences are fixed text, with the window's own number:

- `No change is 30 days old yet, so there is no rate.` in place of a rate with no matured
  landing. A rate of 0 of 0 is never printed.
- `Labeled repairs were not read: this run did not read GitHub.` and `No labeled number is given.
  A rate of zero would be wrong: with no pull request read, no Repairs line was seen.`
- `Not yet compared with labeled repairs.` and `The same-lines rule cannot see a repair that only
  adds lines, a repair in a file its target did not touch, or a repair whose title has no fix
  word.` under the inferred heading.
- `Too small to tell: one of the two periods has no change 30 days old yet.` and `Too small to
  tell: with these counts even a fall to zero would not have been caught.`
- `No interval is given for this curve.`
- `No results file was read, so this report cannot say when the change was first declared.` and
  `This change was declared after it took effect.`
- Under `Limits`: that changes are not independent trials, so each interval is the binomial's
  and may be too narrow; `A change younger than 30 days is not in any rate.`; and `A labeled rate
  depends on people writing the Repairs line.`

A `Repairs` line that names another repo is printed as `another repo, #N`: the other repo's name
is kept in the landings document only.

### Offline

With `--offline`, GitHub is not read, so no pull request and no `Repairs` line was seen. The
report then gives **no labeled number at all**, not a zero: no labeled rate, share, count, link,
curve, period or comparison, and in the document `labeled`, `landings.with_pr`,
`escapes.labeled`, `curve`, `periods` and `comparisons` are null. Reverts, confirmed links and
their escapes are complete, since they come from git alone.

`report --offline`, `candidates --offline` and `confirm` open no connection.

### The result document

`report --json` prints one `poisson-repairs.result/1` object on one line, keys sorted, ASCII, and
one newline. Every key is always there; a value that does not apply is null.

| key | value |
|---|---|
| `schema`, `repo`, `branch`, `head`, `as_of` | what was measured, and the time counted to |
| `window_days`, `min_lines` | the settings it was computed under |
| `versions` | the installed `poisson-repairs`, `poisson-graph` and `poisson-prove` |
| `github` | `"read"` or `"not_read"` |
| `landings` | `all`, `matured`, `with_pr` |
| `labeled`, `revert`, `confirmed` | each `repairing`, `repaired`, `repaired_in_window`, `rate` and `unresolved` by reason; `labeled` also has `issue_repairs` and `near_misses` |
| `inferred` | `{"on": false}`, or `on`, `low`, `high` and `interval` |
| `escapes` | per kind of evidence: `links`, and `tag`, `held` and `shipped` for every release |
| `curve` | `family`, `days` and `repaired_share` |
| `periods` | `name`, `from`, `to` and `rate` for each period |
| `comparisons` | `before`, `after`, `at`, `p`, `p_holm`, `difference`, `smallest_fall`, `word`, `first_seen` and `hindsight` for each process change |
| `by_class`, `by_node` | the labeled and revert rates of each class and each part |
| `new_links` | each link no earlier line of `--results` listed: `from`, `to`, `from_pr`, `to_pr`, `basis`, `class`, `days` and `escape` |

A rate is `k`, `n`, `share`, `lo`, `hi`, `level` and `method`, or null when `n` is 0. The
document holds no title, body, path or name of a person.

**One head, one document.** Everything that can change the document is read as committed at the
head: the settings, `poisson.toml` and the confirmed pairs. An edit in the working tree changes
nothing until it is committed on the measured branch. Given a results file that already holds
this head's line, the run gives that line again.

## `candidates` and `confirm`

The tool calls no model. A person, or their own tools, can still point at repairs the rules
missed, and nothing is counted until a person confirms it.

    poisson-repairs candidates [--checkout <dir>] [--repo <owner/name>] [--branch <name>]
                               [--offline] [--token-env <NAME>]

prints pairs worth a look, one `poisson-repairs.candidate/1` object per line: for each landing
that is the repairing side of no link, each earlier landing it rewrote at least `min_lines`
product or test lines of, no more than the window apart.

    {"days": 1.0, "from": "3f0c...", "from_pr": 12, "lines": 5, "schema": "poisson-repairs.candidate/1", "to": "9a41...", "to_pr": 9}

It prints ids, pull request numbers and counts, and no title, body, path or code. With no pair it
prints nothing and exits 0.

    poisson-repairs confirm <from> <to> [--checkout <dir>] [--branch <name>]

records that the landing `<from>` repaired the earlier landing `<to>`, each given as a full
commit id. It appends `{"from": "<from>", "to": "<to>"}` to `.poisson/repairs/confirmed.jsonl` in
the working tree, written whole, and prints `Recorded. It is counted once
.poisson/repairs/confirmed.jsonl is committed on the measured branch.`, or `Already recorded.`
It reads git only and commits nothing. A pair is refused when either is not a full id, when they
are the same, when either is not a landing of the branch, or when `<to>` is not the earlier one.

A second file, `.poisson/repairs/suggestions.jsonl`, takes lines of the same form from a person
or their own tools. It is read from the working tree by the plain report alone, which lists each
suggested pair that is not confirmed under `Suggested, not counted`. It changes no count and no
byte of the result document. Both files hold ids only: a line with any other key is refused.

## From Python

```python
from poisson_repairs.collect import GitHubAccess, collect, to_line

got = collect(".", repo=None, branch=None, github=None)  # no GitHub read
print(to_line(got))
document = got.document  # a poisson_graph.defects.Document
```

`github=GitHubAccess(api_url="https://api.github.com", token=...)` reads GitHub. A refused run
raises `CollectError`, whose `reason` is one of `COLLECT_REASONS`.

```python
from poisson_repairs.report import gather, render, report

inputs = gather(".", repo=None, branch=None, github=None)
made = report(inputs, inferred=False, earlier=None)  # earlier: a results file's text, or None
print(made.line)     # the result document
print(render(made))  # the plain report
```

`gather` is the one function of the report that runs git or opens a file; `report` and `render`
run no program, open no file or connection and read no clock. `candidates(inputs)` and
`confirm(checkout, branch=..., repairing=..., repaired=...)` are the two commands as calls. A
refused run raises `ReportError`, whose `reason` is one of `REPORT_REASONS`, or the collector's
`CollectError` unchanged.

## Development

    python3 -m venv .venv && source .venv/bin/activate
    pip install -e ".[dev]"
    ruff check .
    mypy
    python -m pytest -q

The tests build real git repositories and drive the real `git`; the GitHub tests run against a
stand-in on a loopback port, so no test reaches the network.
