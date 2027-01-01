# Poisson Repairs

[![PyPI version](https://img.shields.io/pypi/v/poisson-repairs?style=flat-square&color=3B5BDB)](https://pypi.org/project/poisson-repairs/) [![Python versions](https://img.shields.io/pypi/pyversions/poisson-repairs?style=flat-square&color=3B5BDB)](https://pypi.org/project/poisson-repairs/) [![Licence: MIT](https://img.shields.io/pypi/l/poisson-repairs?style=flat-square&color=3B5BDB)](https://github.com/poisson-labs/repairs/blob/main/LICENSE)

Which changes to a repository later needed a repair, read from its own history.

A **landing** is one change as a branch took it: a merged pull request, or a commit pushed
straight to the branch. It has **matured** once it is 30 days old, or as old as the window you
set, counted to the branch's newest landing and not to today. Every rate here is a share of the
matured landings.

Poisson Repairs holds five parts: the collectors, which read one branch of a git repository, and
its pull requests on GitHub, into a landings document that Poisson Graph's engine reads; the
report, which turns that document into defect
rates with their intervals; the results file with its GitHub Action, which keep one line of
those numbers for every head of the branch, in the repository itself; the local view, which
ties landings to the coding sessions that wrote them and never leaves the machine it runs on;
and the dashboard, one HTML page drawn from the results file.

| command | what it does |
|---|---|
| `collect` | writes a branch's landings document |
| `report` | prints the branch's repairs report, or with `--json` its result document |
| `candidates` | prints pairs of landings worth a look; nothing it prints is counted |
| `confirm` | records that one landing repaired another |
| `append` | adds this head's line to the results file |
| `init` | writes the workflow that runs the Action, and a settings template |
| `sessions collect` | writes one line per Claude Code session on this machine, outside any repository |
| `records collect` | writes one line per session record in a folder, outside any repository |
| `by-model` | prints the defect rate by task type and model |
| `cost` | prints what each shipped release cost in sessions, at list prices |
| `dashboard` | writes one HTML page of a results file, with no script and nothing loaded |

`python -m poisson_repairs` is the same command as `poisson-repairs`.

- Python 3.11 or newer, tested on 3.11 to 3.14, and git 2.24 or newer on the path. Tested on
  macOS and Linux. MIT licensed.
- Two dependencies: `poisson-graph` (0.1.2 or newer, below 0.3), whose engine reads the landings
  document, links repairs and counts them; and `poisson-prove` (0.7.1 or newer), which computes
  every interval, p-value and detection limit a report holds. This package computes none of its
  own.
- It never writes to the repository's index or its local branches, and it commits nothing. In
  a working tree it writes only the files it is asked to: `confirm` appends to
  `.poisson/repairs/confirmed.jsonl`, which is a tracked file once you have committed it; `init`
  writes its two files; and `collect --out`, `append --to file:` and `dashboard --out` write the
  path you name, inside a checkout or not. `append --to branch:` writes only to a branch of
  `origin`, through `git push`.
- It opens a connection only to read GitHub's API, with GET only, and only without `--offline`.
  `append --to branch:` also runs `git ls-remote`, `git fetch` and `git push` against the
  repository's own `origin`. `confirm` and `init` never read GitHub. The four local commands
  and `dashboard` open no connection and run no program. It calls no model and sends nothing
  anywhere else.

## Install

Repairs needs Python 3.11 or later, and the one that macOS ships is older: its pip answers
"from versions: none" and does not say why.

    python3 -m venv .venv && source .venv/bin/activate
    pip install poisson-repairs

## A first run

This reads the history of a git checkout, with git alone, and prints its report. It needs the
install above and nothing else: no token and no connection once there is a clone. Here is one of
a small project whose history is finished, so your numbers will be the ones below:

    git clone https://github.com/sstephenson/bats.git && cd bats
    poisson-repairs report --offline

Into a pipe or a file it prints this, in full. At a terminal each repair is also followed by the
titles of its two changes:

    Repairs report
    Repo: sstephenson/bats
    Branch: master
    Head: 03608115df2071fff4eaaff1605768c275e5f81f
    As of: 2016-02-19T18:28:02Z
    Window: 30 days
    Landings: 91
    Matured landings: 90

    Changes that needed a repair
    At least 2 of the 90 changes at least 30 days old needed a repair within 30 days. Each is counted once, whether a revert or a confirmed pair shows it, and the count is only as complete as the team's records. Repairs lines were not read: this run did not read GitHub.

    Labeled repairs
    Labeled repairs were not read: this run did not read GitHub.
    No labeled number is given. A rate of zero would be wrong: with no pull request read, no Repairs line was seen.

    Reverts
    Defect rate: 2.2% (2 of 90), 95% interval 0.6% to 7.7%
    Repair share: 2.2% (2 of 91)
    Links: 2
    Unresolved lines: 0
    cb658ba91ff53378bac2bfa0405f0026965c3d19 repaired 07bdee33a11fe790e7fcd78f1034ce086a603509 after 0.2 days
    417acfff6600d4f26f40cf077e8e8c8086dbeb77 repaired cb658ba91ff53378bac2bfa0405f0026965c3d19 after 0.0 days

    Confirmed links
    Defect rate: 0.0% (0 of 90), 95% interval 0.0% to 4.1%
    Repair share: 0.0% (0 of 91)
    Links: 0
    Unresolved lines: 0
    poisson-repairs candidates lists pairs worth a look; poisson-repairs confirm <from> <to> records a repair this report did not find.

    Escapes
    Revert escapes: 0
    Confirmed escapes: 0

    Share repaired by day
    Labeled repairs were not read: this run did not read GitHub.

    By class
    product, reverts: 3.2% (2 of 63), 95% interval 0.9% to 10.9%
    product, confirmed: 0.0% (0 of 63), 95% interval 0.0% to 5.7%
    tests_ci, reverts: 0.0% (0 of 11), 95% interval 0.0% to 25.9%
    tests_ci, confirmed: 0.0% (0 of 11), 95% interval 0.0% to 25.9%
    docs, reverts: 0.0% (0 of 16), 95% interval 0.0% to 19.4%
    docs, confirmed: 0.0% (0 of 16), 95% interval 0.0% to 19.4%

    Limits
    Changes are not independent trials (one session can produce several), so each interval is the binomial's and may be too narrow.
    A change younger than 30 days is not in any rate.
    A labeled rate depends on people writing the Repairs line.

Two of the 90 matured landings were taken back: a merge was reverted about five hours later, and
that revert was itself reverted three minutes after. That is a rate of 2.2%, counted from reverts
alone, and with 90 landings the true rate may be anywhere from 0.6% to 7.7%. What every line means
is under "`report`" below.

Labeled repairs are the ones people write down, as a `Repairs #N` line in a pull request. This run
did not read GitHub, so it says that none was looked for, rather than counting zero.

Then run it in a checkout of your own. A branch younger than 30 days has no rate yet, and the
report says from what day it can have one. Without `--offline` the report also reads the branch's
pull requests from GitHub's API (see "GitHub" under `collect`).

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

`poisson.toml` is Poisson Graph's setup file. A part's `repo` there has to be what follows the
slash of `owner/name`, in lower case. When the file has parts and none of them is in the measured
repo, `report` says which name it looked for and which names the file has. When the file at the
measured commit does not load, `report` says that too, and names the command that tells what is
wrong with it.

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

`with_pr` counts the landings tied to a merged pull request. `near_misses` counts lines in the
merged pull requests' bodies that look like a `Repairs` line but are not one (`repairs #3`,
`Repairs: #2`). `skipped_files` counts changed files whose lines were not read because they are
binary or over 1 MiB. `tags_skipped` counts tags that look like a release but hold no landing of
the branch.

### Histories it refuses, and one it reads in part

Three histories are refused, each with its own sentence, by every command that reads the branch:

- **A shallow clone.** Part of the history gives wrong rewrites. Fetch the whole history; with
  `actions/checkout`, set `fetch-depth: 0`.
- **A SHA-256 repository.** This version reads repositories whose ids are 40 hex characters
  (SHA-1) only.
- **Commit times that run backwards.** A landing dated more than one day before an earlier
  landing of the branch, or whose time cannot be read: every count is as of the latest landing,
  so such a branch cannot be measured.

**A repository with more than one root** is read, along the first-parent line alone. Branches
that share no history with the measured branch (a results branch, a pages branch) are not
read, and a release tag on one is counted in `tags_skipped`. When a second root was merged into
the measured branch (`git merge --allow-unrelated-histories`), all of the history it brought is
one landing, the merge: none of its earlier commits is a landing, a pull request merged there
before the merge is tied to no landing (a later `Repairs #N` that names it is unresolved,
`not_on_branch`), a release tag on it is counted in `tags_skipped`, and lines it brought are
the merge's lines when a later landing rewrites them.

### Exit codes

The same for every command:

| code | meaning |
|---|---|
| 0 | done |
| 1 | refused: one line, `poisson-repairs: <sentence>`, on standard error; nothing on standard output and nothing written |
| 2 | the command line is wrong: the usage on standard error, or with no command at all the whole help |

An interrupt exits 130. A refusal's sentence is fixed text: it names no path, address, branch,
tag, commit, person or token, and of a file's bad line it gives the line's number at most. One
sentence of `dashboard` is the exception: when a results file holds several repos or branches, it
lists them, so that one can be picked.

Once a command has saved its file it exits 0, even when what it then prints cannot be written,
because the reader of a pipe has gone or a disk is full. In the plain report, and in what `append`
prints, a character the output's encoding does not have is printed as `?`.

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
| labeled | a `Repairs #N` line in the description of the later landing's pull request on GitHub; a commit message is never read for one |
| revert | git's own `This reverts commit` line |
| confirmed | a pair a person recorded with `confirm` and committed |
| inferred | a landing with a fix word in its title that rewrote lines of the earlier one (`--inferred` only) |

**Labeled, revert, confirmed and inferred numbers are never added together.** Each has its own
block in the report, its own keys in the document and its own count of escapes. A pair linked on
two kinds of evidence is counted in each and summed in neither. Two counts take in more than one
kind, and each counts a landing once: the count under `Changes that needed a repair`, of landings
repaired by a `Repairs` line, a revert or a confirmed pair; and the top of the inferred range, of
landings repaired by a revert or by an inferred link.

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

At most 50 process changes. A key that is not in this table is refused. So is anything at the
top level of the file that is not one of its four tables, `[paths]`, `[releases]`, `[report]`
and `[[process_change]]`: a misspelled table (`[reports]`), or `window_days` written above
`[report]`, is refused by every command that reads the branch, never passed over with the
default left in force. `[prices]` is refused there too: the price table is not kept in this
file (see `cost`). With changes declared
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
| `Repairs report` | the repo, the branch, the head, the time counted to, the window, and the counts of landings; while none has matured, the day the first rate can come |
| `Changes that needed a repair` | how many matured landings were repaired within the window by a `Repairs` line, a revert or a confirmed pair, each counted once |
| `Labeled repairs` | the defect rate, the repair share, the links, the `Repairs` lines that link to nothing and why, the near misses and the pull requests that hold them |
| `Reverts` | the same for reverts |
| `Confirmed links` | the same for confirmed pairs, and how many pairs wait for their commit |
| `Inferred from code alone` | when `--inferred` is given: the low and high rates and the range |
| `Escapes` | one line per kind of evidence, with the releases that held an unrepaired landing or shipped its repair |
| `Share repaired by day` | the labeled curve at days 7 and 14 and at the window, each only once a landing has been on the branch that long; on a branch younger than 7 days, the one day the curve reaches; a sentence in its place until a landing has gone a whole day without a repair |
| `Periods` | when a process change is declared: each period's rate, and each comparison |
| `By class` | the labeled, revert and confirmed rates of product, tests and CI, and docs |
| `By part of the system` | when a landing belongs to a part named in `poisson.toml`: the same per part. When the file has parts and none is in this repo, or the file does not load: one line that says so |
| `Suggested, not counted` | when the working tree has suggested pairs that are not confirmed |
| `Limits` | three sentences, every time |

At a terminal each repair is followed by two more lines, `Later:` and `Earlier:`, with the title of
each change, cleaned as `candidates` cleans them. Into a pipe or a file the report holds no title.

These sentences are fixed text, with the window's own number, `1 day` for a window of one:

- `At least 3 of the 230 changes at least 30 days old needed a repair within 30 days. Each is
  counted once, whether a Repairs line, a revert or a confirmed pair shows it, and the count is
  only as complete as the team's records.` It says "at least" and gives no percentage, since a
  repair nobody recorded is not in it. With none recorded: `No repair within 30 days is on record
  for the 230 changes at least 30 days old. That is only as complete as the team's records.` Where
  no `Repairs` line could be read, the sentence names reverts and confirmed pairs alone and ends
  `Repairs lines were not read:` with the reason. With no matured landing: `No change is 30 days
  old yet, so there is no count.`
- `No change is 30 days old yet, so there is no rate.` in place of a rate with no matured
  landing. A rate of 0 of 0 is never printed. The first block then says `First rate: <day> at the
  earliest, with a change merged once the oldest is 30 days old.`: ages are counted to the
  newest landing, so a rate needs a change merged on that day or later, not only the wait.
- `Labeled repairs were not read: this run did not read GitHub.`, or with GitHub read `Labeled
  repairs were not read: no change on this branch is tied to a pull request.`, and after either
  `No labeled number is given. A rate of zero would be wrong: with no pull request read, no
  Repairs line was seen.`
- `Compared once with labeled repairs (Poisson Labs' own repos, 2026-12-11): it found 4 of 31.`
  and `The same-lines rule cannot see a repair that only adds lines, a repair in a file its
  target did not touch, or a repair whose title has no fix word.` under the inferred heading. The first is
  the one check the rule has had: on Poisson Labs' own repositories it found 4 of the 31 repairs
  that a Repairs line names. It says nothing about your repository.
- `Too small to tell: one of the two periods has no change 30 days old yet.` and `Too small to
  tell: with these counts even a fall to zero would not have been caught.`
- `A near miss is not counted. In the pull request's description, write the line as "Repairs #N",
  with a capital R and nothing else on it.` after a count of near misses that is not zero. The
  numbers in brackets beside the count are the pull requests to open.
- `poisson-repairs candidates lists pairs worth a look; poisson-repairs confirm <from> <to>
  records a repair this report did not find.` under `Confirmed links`, when there are none.
- `Waiting: 2 pairs in .poisson/repairs/confirmed.jsonl are not committed on the measured branch
  yet. A pair counts once it is.` under `Confirmed links`, when the working tree's file holds pairs
  that the head's does not.
- `poisson.toml has no part in a repo named shop. The repos its parts name: harbor, prices.` under
  `By part of the system`, or `None of its parts names a repo.` as its second half.
- `poisson.toml at the measured commit does not load, so there are no rates by part. To see what is
  wrong with it, run poisson-graph downstream --working-tree in its folder.` under the same
  heading. That command reads the working tree and `report` reads the commit, so a file that is
  mended and not committed still gives this line.
- `No interval is given for this curve.`, or in place of the curve, `No change has gone
  a whole day without a repair yet, so there is no share.`, while every landing is less than a day
  old or was repaired within its first day.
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
their escapes are complete, since they come from git alone. `any_repair` then counts reverts and
confirmed pairs alone: a 0 there says nothing of `Repairs` lines.

`report --offline`, `candidates --offline` and `confirm` open no connection.

### A repository with no pull requests

A `Repairs #N` line is read from the description of a merged pull request on GitHub and from
nowhere else: one written in a commit message is not read. So on a branch where no landing is
tied to a merged pull request (every change was pushed or merged straight to the branch),
GitHub is read and still no `Repairs` line could have been seen. The report then withholds the
labeled numbers exactly as it does offline, with its own first sentence, `Labeled repairs were
not read: no change on this branch is tied to a pull request.`: no labeled rate, share, count,
link, curve, period or comparison is printed, and in the document `labeled`, `escapes.labeled`,
`curve`, `periods`, `comparisons` and every labeled rate of `by_class` and `by_node` are null,
while `github` is `"read"` and `landings.with_pr` is `0`. `append` writes that line, and the
dashboard draws it the same way. Reverts, confirmed links and their escapes are complete, and
`any_repair` counts reverts and confirmed pairs alone. From the first landing that is tied to a
pull request on, the labeled numbers are given.

### Squash and rebase histories

A landing is one first-parent commit of the branch, and a pull request is tied to the landing
whose id is the commit GitHub records it was merged as. So:

- **Merge commits.** Each pull request is one landing, and the commits it brought belong to it.
- **Squash merges.** Each pull request is one landing, the squash commit. Its title's fix word,
  its `Repairs` lines, its rewritten lines and a later `git revert` of it are read as for a merge.
- **Rebase merges.** Each commit of the pull request becomes a landing of its own. GitHub
  records the last of them as the pull request's merge, so only that landing is tied to the
  pull request and carries its `Repairs` lines; the others are landings with no pull request.

Two cases are read wrong on a squash history in this version:

- **A revert inside a squashed pull request.** When a pull request's branch holds a commit and
  a later commit that reverts it, and the squash commit's message keeps git's `This reverts
  commit <id>.` line (GitHub's default squash message lists the branch's commit messages), the
  reverted commit is not on the measured branch. The landing is then counted under `Reverts` as
  one unresolved line, reason `unknown`, although it reverted nothing that landed, and with
  `--inferred` the same-lines rule passes that landing over.
- **GitHub's Revert button with a title-only squash message.** The pull request that button
  opens holds git's revert line in its commit, and `Reverts <owner>/<name>#N` in its
  description. Squashed under a setting that writes the pull request's title, or its title and
  description, as the commit message, git's line is dropped and the description's line is not
  one this tool reads: the revert is not linked. Adding `Repairs #N` to that pull request's
  description links it as a labeled repair.

### The result document

`report --json` prints one `poisson-repairs.result/1` object on one line, keys sorted, ASCII, and
one newline. Every key is always there; a value that does not apply is null.

| key | value |
|---|---|
| `schema`, `repo`, `branch`, `head`, `as_of` | what was measured, and the time counted to |
| `window_days`, `min_lines` | the settings it was computed under |
| `versions` | the installed `poisson-repairs`, `poisson-graph` and `poisson-prove` |
| `github` | `"read"` or `"not_read"` |
| `landings` | `all`, `matured`, `with_pr`, and `oldest`, the time of the oldest landing |
| `labeled`, `revert`, `confirmed` | each `repairing`, `repaired`, `repaired_in_window`, `rate` and `unresolved` by reason; `labeled` also has `issue_repairs`, `near_misses` and `near_miss_pulls`, the numbers of the pull requests that hold a near miss, each once, lowest first |
| `inferred` | `{"on": false}`, or `on`, `low`, `high` and `interval` |
| `escapes` | per kind of evidence: `links`, and `tag`, `held` and `shipped` for every release |
| `curve` | `family`, `days` and `repaired_share` |
| `periods` | `name`, `from`, `to` and `rate` for each period |
| `comparisons` | `before`, `after`, `at`, `p`, `p_holm`, `difference`, `smallest_fall`, `word`, `first_seen` and `hindsight` for each process change |
| `by_class`, `by_node` | the `labeled`, `revert` and `confirmed` rates of each class and each part |
| `any_repair` | `known`, the matured landings repaired within the window by a `Repairs` line, a revert or a confirmed pair, each counted once |
| `new_links` | each link no earlier line of `--results` listed: `from`, `to`, `from_pr`, `to_pr`, `basis`, `class`, `days` and `escape` |

A rate is `k`, `n`, `share`, `lo`, `hi`, `level` and `method`, or null when `n` is 0. The
document holds no title, body, path or name of a person.

A line written by 0.1.1 or earlier has no `oldest`, no `near_miss_pulls` and no `confirmed` rate in
`by_class` and `by_node`, and one written by 0.1.2 or earlier has no `any_repair`. Every command
here still reads both, and 0.1.1 and 0.1.2 read a line that has them all.

**One head, one document.** Everything that can change the document is read as committed at the
head: the settings, `poisson.toml` and the confirmed pairs. An edit in the working tree changes
nothing until it is committed on the measured branch. Three things outside the head can still
change it: what GitHub answers (a pull request's description edited after the merge), the three
installed versions, and the options `--offline` and `--inferred`. Given a results file that
already holds this head's line, `report --results` reads only the lines before it and computes
the document again, so it gives that line again while those three are what they were. `append`
never computes a head twice: the stored line stays.

## `candidates` and `confirm`

The tool calls no model. A person, or their own tools, can still point at repairs the rules
missed, and nothing is counted until a person confirms it.

    poisson-repairs candidates [--checkout <dir>] [--repo <owner/name>] [--branch <name>]
                               [--offline] [--token-env <NAME>]

prints pairs worth a look: for each landing that is the repairing side of no link, each earlier
landing it rewrote at least `min_lines` product or test lines of, no more than the window apart.
**A fix that only adds lines is never
listed:** it rewrites nothing, so nothing in the history ties it to the change it mends. Record
such a fix by hand, with `confirm`.

At a terminal each pair is printed for a person, with the title of each side:

    Later:   3f0c5b7e21aa (#12) Correct the till's total
    Earlier: 9a41d0c2be88 (#9) Add the till
    5 lines rewritten, 1.0 days apart. If the later one repaired the earlier:
    poisson-repairs confirm 3f0c... 9a41...

with both ids in full in the last line, which is the command to run. When `candidates` was given
`--branch` or `--checkout`, that line ends in the same options, quoted for a shell, so that it
records the pair where it was found: run it from the same folder. A title is the first line of
the landing's commit message, or the pull request's title when that message is the one GitHub
writes on a merge. It is text from the repository: a control character in it, or one that turns
text round, is printed as `?`, and a title is cut at 100 characters.

Into a pipe or a file, each pair is one line and holds no title:

    {"days": 1.0, "from": "3f0c...", "from_pr": 12, "lines": 5, "schema": "poisson-repairs.candidate/1", "to": "9a41...", "to_pr": 9}

That is one `poisson-repairs.candidate/1` object per line: ids, pull request numbers and counts,
and no title, body, path or code. With no pair nothing is printed, and at a terminal
`No pair to look at.`; the exit code is 0 either way.

    poisson-repairs confirm <from> <to> [--checkout <dir>] [--branch <name>]

records that the landing `<from>` repaired the earlier landing `<to>`, each given as a full
commit id. It appends `{"from": "<from>", "to": "<to>"}` to `.poisson/repairs/confirmed.jsonl` in
the working tree, written whole, and prints `Recorded. It is counted once
.poisson/repairs/confirmed.jsonl is committed on the measured branch.`, or `Already recorded.`
Until then the plain report counts it under `Waiting`.
It reads git only and commits nothing. A pair is refused when either is not a full id, when they
are the same, when either is not a landing of the branch, when `<to>` is not the earlier one, or
when the file would be larger than one mebibyte with it, which is the most any command reads.

A second file, `.poisson/repairs/suggestions.jsonl`, takes lines of the same form from a person
or their own tools. It is read from the working tree by the plain report alone, which lists each
suggested pair that is not confirmed under `Suggested, not counted`. It changes no count and no
byte of the result document. Both files hold ids only: a line with any other key, or with one of
the two given twice, is refused.

## `append` and the results file

    poisson-repairs append [--to <where>] [--checkout <dir>] [--repo <owner/name>]
                           [--branch <name>] [--token-env <NAME>]

It computes the result document for the head of the branch, as `report --json` would with
GitHub read, and adds it as one line to the results file, `results.jsonl`. The four options
after `--to` are `collect`'s. There is no `--offline`, no `--inferred` and no option for the
window: a line is always computed with GitHub read, the same-lines rule off and the settings
committed at the head.

| `--to` | where the file is |
|---|---|
| `branch:<name>` | the default, `branch:poisson-repairs`: a branch of `origin` that holds `results.jsonl` and nothing else |
| `file:<path>` | a file on disk, written whole. Nothing is committed; a later step of the caller's commits it |

The default is a branch because a protected default branch refuses a push. Runs at the same time
are safe on macOS and Linux: two `append --to file:` runs on one file wait for each other, as two
`confirm` runs in one checkout do, and no line is lost.

**One line per head, for good.** A head gets at most one line. When the file already holds a
line for this repo, branch and head, `append` writes nothing, reads nothing of GitHub, prints
`This head already has a line. Nothing was appended.` and exits 0. Otherwise it prints the plain
report, then `Appended one line for this head.`. A line is never changed, reordered or removed,
and the file is never sorted, so it is in the order the lines were appended. That is not always
time order: a rewritten history can put an earlier `as_of` after a later one. Lines for heads
that are no longer on the branch stay where they are. A head no run finished for has no line,
and nothing is lost by that: every line holds the full counts as of its own head.

Each line's `new_links` lists the links no earlier line listed, and each comparison's
`first_seen` is the `as_of` of the first line that declared that process change. So `report
--results results.jsonl` can say which changes were declared in hindsight.

**Why no offline line.** A line written without GitHub would hold no labeled number, and since
a head gets one line, it would stop any later run from recording that head's real ones. A run
without GitHub is read with `report --offline`. A repo that is not on GitHub keeps no results
file in this version.

**A results branch.**

- Its name is 1 to 200 ASCII letters, digits, `.`, `_`, `-` and `/`, starts with a letter or a
  digit, has no `..` or `//`, does not end in `/`, `.` or `.lock`, and is not the measured
  branch. Anything else is refused before git runs.
- It is read from `origin` alone, with `git ls-remote` and `git fetch`. A local branch of that
  name is never read or used.
- A branch that holds anything but the one file `results.jsonl` is refused and left as it was,
  so pointing `append` at a code branch cannot wipe it.
- The new commit's tree is that one file, and its parent is the tip that was read, or none on
  first use. It is pushed with `git push origin <commit>:refs/heads/<name>`, never forced.
- When the push is refused, `append` reads the branch's tip again. If it did not move, the push
  was refused for another reason (a branch rule, no write access, the network) and the run
  stops. If it moved, another run got there first: the file is read and checked again and the
  line computed again against it, without reading GitHub again, and pushed once more. If the
  other run wrote this head, nothing is appended. A second refusal stops the run.
- Nothing local moves: the checked-out branch, `HEAD`, the index, the working tree and every
  local branch are as they were. git itself records a successful push in
  `refs/remotes/origin/<name>` when the clone tracks origin's branches. The fetch moves no ref;
  what is left behind is objects and `FETCH_HEAD`.
- The commit names nobody: author and committer are `poisson-repairs
  <poisson-repairs@noreply.invalid>`, both dated the line's `as_of`, and the message is
  `poisson-repairs: results for <head>`. `user.name` and `user.email` are never read, so a
  runner with neither set works. The commit is not signed; a branch rule that requires signed
  commits refuses the push.
- The token is never put in a git command or an address. git pushes with the credentials the
  checkout already has.

**A results file that cannot be read is never written to.** A file that is not UTF-8, does not
end in a newline, or holds a line that is not a result document of this version is refused and
left byte for byte as it was. So is one with a line that gives a key twice, or that lists a link
with a field missing or damaged. A line of a newer schema is refused with its own sentence. An
empty file, or none, is a file with no line.

**Refusals** follow the other commands: one sentence on standard error, exit 1, nothing written.
No sentence holds a remote's address, a credential, a branch or tag name, a commit id or a path
given, and nothing git printed is passed on.

| reason | when |
|---|---|
| `to` | `--to` is not `branch:<name>` or `file:<path>`, the name breaks the rule above, or it is the measured branch |
| `remote` | a branch target and no `origin` remote, or the branch could not be read from it |
| `target` | the branch holds anything but the one file |
| `not_read` | the call was given no GitHub access |
| `push` | the push was refused and the tip had not moved |
| `moved` | the second push was refused too |
| `out` | the file's folder does not exist, or the file could not be written |

A refusal of `collect` or of the report (`empty`, `config`, `confirmed`, `results`,
`newer_results`, `git`, and the GitHub reasons) passes through with its own sentence.

### What a line holds

One `poisson-repairs.result/1` document, the one `report --json` prints, described above. It
holds counts, rates, landing ids, pull request numbers, release tags, the names of the parts
of the system and of declared process changes, the measured branch and the repo's
`owner/name`, and no title, body, path, author, model, token count or cost. When the owner is a
person's account, or the measured branch is named after a person, that name is in the file.

The package ships the document's JSON Schema (draft 2020-12),
`poisson_repairs/schemas/result-1.schema.json`:

```python
from importlib import resources

text = resources.files("poisson_repairs").joinpath("schemas/result-1.schema.json").read_text()
```

Every object in it lists its properties, requires all of them and allows no other, so the
schema of one release fits the lines that release writes. There are two exceptions: `by_node`,
whose keys are the names of the system's parts, and `inferred`, which is `{"on": false}` or its
four keys. For `inferred` the schema lists the four keys and requires only `on`; that `low`,
`high` and `interval` come together, and only with `"on": true`, is checked by the dashboard
when it reads a line, not by the schema. The schema holds `window_days` to 1 to 3650,
`min_lines` to 1 to 1,000,000 and `landings.all` to 1 or more, as the dashboard does. A time is
RFC 3339 in UTC with `Z`, with no fraction or one of 1 to 6 digits; this version writes none.
Until a `/2` exists the document only gains keys: a reader of `/1` passes over a key it does
not know and refuses a line whose schema number is above 1.

## `init` and the Action

    poisson-repairs init [--checkout <dir>] [--branch <name>]

writes two files at the top of the working tree and commits nothing:

| file | what | when it is already there |
|---|---|---|
| `.github/workflows/poisson-repairs.yml` | the workflow below, for the branch | the same bytes: left. Other bytes: refused, and neither file is written |
| `.poisson/repairs.toml` | a settings template in which every line is a comment, so every default holds | left exactly as it is |

`--branch` is the branch to measure; without it, the branch checked out (a detached head is
refused). Its name must be 1 to 200 ASCII letters, digits, `.`, `_`, `-` and `/`, so it is
written into the workflow in single quotes with nothing to escape. The results branch,
`poisson-repairs`, is refused as the branch to measure: `append` never measures the branch it
writes to, so that workflow would fail on every push. So is a branch whose name starts with
`poisson-repairs/`: git keeps no two such branches in one repository. `init` reads nothing of
GitHub and runs no git command but `rev-parse` and `symbolic-ref`. It prints one line per file,
and then the commands that draw a page of the branch's numbers once the Action has run.
Commit both files on the measured branch to start the Action.

**The workflow** runs on `push` to the measured branch only, so on every merge, and on no other
event: not on a pull request, not on a push to any other branch, the results branch included.
A pull request from a fork never runs it. Its one job:

- grants `contents: write` (to push the results branch), `pull-requests: read` and
  `issues: read` (to read the `Repairs` lines and ask whether a number they name is an issue),
  and nothing else;
- checks out with `fetch-depth: 0`, since the landings are the whole first-parent history;
- runs `poisson-labs/repairs` at one commit, with the branch;
- is in one `concurrency` group, `poisson-repairs`, that never cancels a run that has started,
  so two merges do not append at once. GitHub may still drop a run that is waiting when a newer
  one arrives; that head then has no line.

Every `uses:` in the workflow and in `action.yml` names a full commit id, never a tag or a
branch.

**The Action**, `action.yml` at the top of this repository, is a composite action with three
inputs: `branch` (required: the measured branch), `to` (default `branch:poisson-repairs`) and
`token` (default the workflow's own token). It sets up Python 3.12; installs every dependency
from `action/requirements.txt`, each pinned to one version with its hashes, with
`--require-hashes`; then installs `poisson-repairs` at one version with `--no-deps`; and runs
`poisson-repairs append`. So a rerun on another day installs the same files and a line's
`versions` does not drift. Every input reaches the command through the step's environment and a
quoted shell variable; no command holds an expression an input could be read in. When `append`
refuses, the job fails and nothing was written.

The workflow runs on `ubuntu-latest`. The Action's steps are written for a Linux runner and do
not run on a Windows one.

**A private repository.** The Action runs there as it does on a public one: this repository is
public, and the workflow's own token, with the three permissions above, reads the private
repository's pull requests and issues and pushes its results branch. An organisation that
limits which actions may run has to allow `actions/checkout`, `actions/setup-python` and
`poisson-labs/repairs`. A local run is different: without a token GitHub does not show a
private repository, and `report`, `collect` and `append` are refused with a sentence that says
so. Set `GITHUB_TOKEN` (or the variable `--token-env` names) to a token that can read the
repository's pull requests and issues. Without one, `report` and `collect` still read the
history with `--offline`; `append` takes no `--offline`, and writes no line that GitHub was not
read for.

**The version it installs.** The Action installs `poisson-repairs==0.1.4` from PyPI. The workflow
names the Action by one commit, and that commit names the version of `poisson-repairs` and of
everything installed with it. So a repository stays on the version it started with until its
workflow names a later commit.

**Moving up from 0.1.3, 0.1.2, 0.1.1 or 0.1.0.** A workflow that an earlier `init` wrote runs that
version until you change one line of it. In `.github/workflows/poisson-repairs.yml`, on the measured
branch, replace

    uses: poisson-labs/repairs@ddcc99530f476b62a9276a9bf594a53754f0672a

with

    uses: poisson-labs/repairs@f4a0e1fd6d8f29e10357a032b1d970e91d9f5a14

and commit it. That is the line 0.1.3 wrote; the one 0.1.2 wrote names
`b921c7ee49a21f65976360dbcbefb8cca75d3844`, the one 0.1.1 wrote
`2a610a3b036948aee23b0542dab26ef986f7a8be` and the one 0.1.0 wrote
`e20dde79a41ebde8b86fac13186c1b2b447758fb`, and each is replaced the same way. Nothing else in the
file changes, and the settings file stays as it is. The push that brings the change to the measured
branch already runs 0.1.4. The lines in the results file stay as they were written, and one file
may hold lines of all five versions: each version reads them. `init` from 0.1.4 writes this same
workflow, but never over a file with other bytes: to have it write the file again, delete the old
one first.

**What it never does.** It sends nothing to Poisson Labs and has no setting that would: no
telemetry, no version check. It contacts PyPI to install, GitHub's API for the repository it
runs in (GET only), and that repository's own `origin`, with `git fetch` and `git push`, for
the results branch. It never pushes to the measured branch, never forces a push, never opens a
pull request, an issue or a comment, and never writes a file outside the results branch.

Without Actions, the same runs locally:
`poisson-repairs append --to file:<path>` with a token in `GITHUB_TOKEN`, or `report`.

## The local view: `sessions collect`, `records collect`, `by-model` and `cost`

Four commands tie a branch's landings to the coding sessions that wrote them: which model, how
many tokens, how long. Everything they read and write stays on the machine they run on. Each
writes one file, named by `--out`, and refuses to write it inside a git checkout. None of them
opens a connection or runs a program, `git` included.

| command | reads | writes |
|---|---|---|
| `sessions collect [--from <folder>] [--out <file>]` | Claude Code's session logs under `--from` (default `~/.claude/projects/`) | one `poisson-repairs.sessions/1` line per session (default `~/.poisson/repairs/sessions.jsonl`) |
| `records collect --from <folder> [--out <file>]` | the front matter of the `.md` files in `--from` and its subfolders | one `poisson-repairs.records/1` line per session record (default `~/.poisson/repairs/records.jsonl`) |
| `by-model --landings <file> [--sessions <file>] [--records <file>] [--window-days <n>] [--out <file>]` | a landings document, the sessions file and the records file | prints a table; with `--out`, writes a `poisson-repairs.by-model/1` document and prints nothing |
| `cost --landings <file> [--sessions <file>] [--records <file>] [--config <file>] [--out <file>]` | the same three files, and the price table of `--config` (default `~/.poisson/repairs/prices.toml`), a file kept outside every repository | prints one line per release; with `--out`, writes a `poisson-repairs.cost/1` document and prints nothing |

A typical run, with the outputs outside every repository:

    poisson-repairs collect --out ../landings.json
    poisson-repairs sessions collect
    poisson-repairs records collect --from <folder of session records>
    poisson-repairs by-model --landings ../landings.json
    poisson-repairs cost --landings ../landings.json

### What stays out of repositories

The sessions file, the records file, the by-model document and the cost document hold models,
token counts and session times. Before anything is created, the output path is resolved (its
nearest existing folder through `os.path.realpath`, so a symlink is followed) and refused when
that folder or any folder above it is a checkout, a linked worktree or a bare repository, or
when any part of the path is named `.git`. A refusal is one sentence, exit code 1, and leaves no
file and no new folder. A home folder that is itself a checkout refuses the default paths: pass
`--out` a path outside it.

A table printed to the terminal is not a file. Redirecting it into a checkout is your own act.

Each output is written to a temporary file in the same folder and renamed over the target, so
a failed run leaves the earlier file. The files are readable by their owner only. No JSON these
commands write holds a `NaN` or an infinity.

No message of these commands holds a path under the logs folder, a project folder's name, any
part of a log line or the value of a record's field. A bad log line is counted, not shown. A
failure nobody planned for prints the exception's type and nothing of its text.

The model never appears in a commit, a pull request, the results file or anything the Action
writes. `report` and `append` never read the sessions file or the records file.

### `sessions collect`

A session file is `<folder>/<project folder>/<session id>.jsonl`, where the session id is a
UUID in lower case. A subagent file is `<folder>/<project folder>/<session id>/subagents/<any
name>.jsonl` and belongs to the session its folder names. No other file is opened. A project
folder's name holds a working folder; it is never written or printed.

Of every log record the collector reads `type`, and then only the keys listed for that type,
each asked for by name:

| type | keys read |
|---|---|
| `user` | `timestamp`, `uuid`, `isMeta`, and the `type` of each content block |
| `assistant` | `timestamp`, `uuid`, `effort`, the message's `id`, `model` and four token counts, and the `type` of each content block |
| `pr-link` | `prRepository`, `prNumber` |
| `cost-state` | `totalCostUSD`, `hasUnknownModelCost`, and each model's `outputTokens` |

A record of any other type adds one to `skipped_records` and nothing else of it is read. So the
collector reads no prompt, message, thinking text, tool input, tool result, title, attachment,
file snapshot, working folder, git branch, account id or pull request address. The mapping is
`poisson_repairs.sessions.READ_KEYS`.

One line per session, sorted by `session`:

| key | value |
|---|---|
| `schema` | `"poisson-repairs.sessions/1"` |
| `session` | the session id |
| `first`, `last` | the earliest and latest time among the session file's `user` and `assistant` records, in UTC with milliseconds; null with none |
| `active_s` | whole seconds: the sum of the gaps of at most 300 seconds between those records, taken in order of time |
| `waits` | `{"count", "total_s"}` over longer gaps that end in a person's own message |
| `other_gaps` | `{"count", "total_s"}` over longer gaps that end in anything else (a long tool run, a model's reply) |
| `models` | `{model: {"messages", "input", "output", "cache_read", "cache_write"}}`, the session file and its subagent files together |
| `subagent_models` | the same, the subagent files' part alone |
| `main_model` | the model with the most output tokens in the session file; null with no counted message |
| `effort` | the distinct effort levels of the session file's `assistant` records, sorted |
| `tool_calls` | content blocks of type `tool_use` on counted `assistant` records |
| `subagents` | the number of subagent files |
| `cost_usd`, `cost_covers` | the total of the session file's last cost record, and `"all"` or `"part"`; both null without one |
| `pulls` | `[{"repo", "number"}]`, each pull request link once |
| `skipped_records`, `bad_lines` | records passed over, and lines that are not one JSON object |

- A message is written as several records, one per content block. It is counted once, by its
  id, with the largest of each token count among them. A count that is not a whole number of 0
  or more is 0.
- An `assistant` record whose model is not a model id (`[a-z0-9][a-z0-9._-]*`) is passed over
  and counted in `skipped_records`.
- A session resumed into a new file carries copies of the older file's records. Session files
  are taken in order of their earliest time, then session id, and a record whose `uuid` an
  earlier file held is passed over, so one record is counted in one session.
- `cost_covers` is `"part"` when the cost record says a model's cost is unknown, or does not
  list a model the log counted, or lists fewer output tokens for one than the log counted.
- The logs hold a pull request link whether the session opened the pull request or only looked
  at it. Nothing read here can tell the two apart, so `pulls` lists both.
- A folder that does not exist: one sentence, exit code 1, no file. A folder with no session
  file: an empty file and "0 sessions".

### `records collect`

A session record is a `.md` file that opens with front matter: the lines between a first line
`---` and the next line `---`, each `key: value`. Nothing below the front matter is read, and
a `.md` file without one is passed over and counted. Seventeen fields are read. Each has one of
three results: its value in the form below, null when it is absent or blank, or the text
`"unreadable"` when it is there and not in its form. A line's `unreadable` lists its unreadable
fields.

| field | form | written as |
|---|---|---|
| `session` | any text | the text |
| `kind` | `spec`, `tests`, `build`, `release`, `fix`, `review`, `docs` or `run` | the word |
| `repo` | `name` or `owner/name`; `none` and `vault only` both mean the work wrote no repository, and are null | the text |
| `model` | a model id, alone | the id |
| `effort` | one word of lower-case letters | the word |
| `claude_session` | text that holds exactly one session id | the id alone; anything after it is dropped |
| `started`, `ended` | `YYYY-MM-DD HH:MM` | that text, with no zone added |
| `wait_minutes` | a whole number, alone | the number |
| `pr`, `repairs` | `none`, or refs separated by commas | a list of `{"repo", "number"}`; `none` is `[]` |
| `build_of` | refs separated by commas | a list of `{"repo", "number"}` |
| `merged` | 7 to 40 hex characters | lower case |
| `caught` | starts with a whole number | the number |
| `release` | a version, with or without a leading `v` | without the `v` |
| `prompt`, `spec` | any text; `none` is null | the text; an absolute path is cut to its last part |

A ref is `#N` (the record's own `repo`), `name#N`, `owner/name#N` or a pull request's GitHub
address. No other field is read, and `account` and `branch`, which can name a person, never
are. No file a `prompt` or `spec` value names is opened.

`session`, `prompt` and `spec` are your own words. They are kept in the records file only, so
that a pull request ties to its session, its prompt and its spec on your machine. No command
prints them and no other file holds them. The command prints the number of records and, per
field, how many are unreadable; never a value and never a file's name.

### `by-model`

The join gives each landing a task type and a model:

- A ref names a landing when its number is the landing's pull request and its repo is the
  landings document's: the same `owner/name` without regard to case, or a bare name equal to
  its name part.
- The sessions of a landing are the records whose `pr` or `build_of` names it and the log
  sessions whose `pulls` name it. A record and a log are one session when the record's
  `claude_session` is the log's `session`. A record with no readable `claude_session` is a
  session of its own.
- The build session is the one session whose record names the landing in `build_of`. Without
  such a record, it is the landing's one session when exactly one joins.
- The model is the build session's `main_model` from its log, else its record's `model`. The
  task type is its record's `kind`, or `unknown` without a record or a readable `kind`.
- A landing with no build session or no model is unattributed, with the first reason that
  fits: `no_pull_request`, `no_session`, `several_build_of`, `several_sessions`, `no_model`.
- A repair is charged to the repaired landing's build session, never to the session that made
  the repair.

The counts are those of Poisson Graph's engine: labeled repairs only, within `--window-days`
(default 30), counted to the latest landing time. The table has one row per task type and
model: its landings, those old enough to count, those repaired within the window, the rate with
its Wilson interval, and how many of its landings were tied by a session record (`by_record`)
or by a log alone (`by_log`). A row whose landings are all younger than the window prints "no
matured landing". The unattributed landings have one row of their own, with the count per
reason and no rate.

Every table opens with: "Observational. Sessions were not assigned to models at random, so a
difference between models may come from the work each was given." When a row has a `by_log`
landing a second sentence follows: a session that only looked at a pull request would be
counted as its author.

**Two models** are compared only within one task type, and only when each has a landing old
enough to count. `a` is the model first in text order, `b` the other:

| number | from `poisson_prove.stats` |
|---|---|
| `p` | `fisher_test` on the two rows' counts |
| `p_holm` | `holm` at `DEFAULT_Q`, once over every pair of every task type |
| `difference` | `interval_rd`: the interval on the rate of `b` minus the rate of `a` |
| `smallest_difference` | the larger of the two models' `mde_two_proportion` limits, leaving out a model with no repair; null when neither has one |

| word | when |
|---|---|
| `lower` | `p_holm` is below `DEFAULT_Q` and `b`'s rate is below `a`'s |
| `higher` | `p_holm` is below `DEFAULT_Q` and `b`'s rate is above `a`'s |
| `too small to tell` | not significant, and even the higher rate falling to zero would not have been caught |
| `no significant difference` | otherwise, printed with the smallest difference the pair could have caught |

The first row that fits wins, so a difference that holds after Holm's correction is always
`lower` or `higher`. `fisher_test` can differ in its last digits when the two models are given
the other way round; each way round follows its own number.

The table and the document name models, task types and the repo without its owner. They hold no
session id, no title and no path, and no column for a person. The document holds `schema`,
`repo`, `branch`, `head`, `as_of`, `window_days`, `versions`, `rows`, `unattributed` and
`comparisons`, each always written; `head` and `as_of` are null when the landings document has
no landing.

### `cost`

A release has the landings after the release before it, up to and including its own. Releases
are taken in the order of their landings, then their times, then their tags; a second tag on
one landing has no landing of its own. Landings after the last release are in no release, and
the output says how many.

A release's sessions are every session of its landings, as `by-model` joins them, and every
session whose record's `release` names its tag, with or without a leading `v`. Each session is
counted once, in one release: the one its record names, else the latest among those its
landings are in. A session is never divided between releases; each line says how many of its
sessions also had a landing in another release.

| the session | its cost | counted as |
|---|---|---|
| a cost record that covers every token counted | the record's total | `by_cost_record` |
| a cost record that covers part | the record's total, a floor | `by_cost_record` and `partly_priced` |
| no cost record, every model in the price table | tokens times price, summed | `by_price_table` |
| no cost record, some models in the table | the sum over those models, a floor | `by_price_table` and `partly_priced` |
| no cost record and no model in the table, or a record with no log | nothing | `unpriced` |

The price table is a TOML file of your own, in dollars per million tokens:
`~/.poisson/repairs/prices.toml`, beside the sessions file, or the file `--config` names. Keep
it outside every repository. Each of its tables is named by a model's id, so it is never read
from `.poisson/repairs.toml`, which is a file you commit: `[prices]` there is refused by the
commands that read that file.

```toml
[prices."<model id>"]
input = 15.0
output = 75.0
cache_read = 1.5
cache_write = 18.75
```

Each model's table has exactly these four keys, each a finite number of 0 or more. Any other
table is refused with a fixed sentence that names neither the model nor the key. A file that
is not there, or holds no `[prices]`, means no price table.

Each release prints one figure, to the cent, followed by "at list prices", then its counts of
sessions. With a partly priced or an unpriced session the figure reads "at least $x at list
prices". A release with no session prints "no session joined", and a document with no release
"no release tag found". No token count, model or session id is printed or written.

Under a subscription the figure is what the tokens would have cost at list prices, not what was
paid. A session that only looked at a pull request is counted with it.

## `dashboard`

    poisson-repairs dashboard --from <results.jsonl> --out <file.html>
                              [--private <by-model.json>] [--cost <cost.json>]
                              [--repo <owner/name>] [--branch <name>]

Reads a results file and writes one HTML page of it. The page computes nothing new: every rate,
bound and p-value on it is a number a results line already holds, written the way `report`
writes it.

| option | meaning |
|---|---|
| `--from <file>` | required. A results file: the `results.jsonl` of the results branch, fetched by you, or an `append --to file:` target. It is only read |
| `--out <file>` | required. Where the page is written. Its folder must exist |
| `--private <file>` | a by-model document, as `by-model --out` writes one |
| `--cost <file>` | a cost document, as `cost --out` writes one |
| `--branch <name>` | which branch the page is for, when the file holds more than one |
| `--repo <owner/name>` | which repo, when two in the file have that branch. Given only with `--branch` |

No path has a default: the command reads the files it is given and nothing else. It reads no
environment variable, runs no program, `git` included, and opens no connection. On success it
prints one line, `Wrote the dashboard from <n> results lines.` (`1 results line` for one), and never a path.

After the Action's first run, in the checkout:

    git fetch origin poisson-repairs
    git show FETCH_HEAD:results.jsonl > ../results.jsonl
    poisson-repairs dashboard --from ../results.jsonl --out ../repairs.html

When two branches are measured, add `--branch <name>` to the last line, as the line `init` prints
has it. The first line is needed each time there are new numbers: a clone holds the results branch only
as it was when last fetched, and a clone of a single branch does not hold it at all.

For a repository GitHub does not show to you, or one that is not on GitHub, a page can be drawn
from git alone. Its one line has no labeled repairs, and the page says so:

    poisson-repairs report --offline --json > ../offline.jsonl
    poisson-repairs dashboard --from ../offline.jsonl --out ../repairs.html

### What the page shows

The header gives the repo, the branch, and the latest line's head, time, window, counts of
changes and versions, and, while no change is as old as the window, the day the first rate can
come. Then, each under its own heading:

| section | holds |
|---|---|
| Changes that needed a repair | the latest line's count, in the report's own words |
| Labeled repairs, Reverts, Confirmed links | for each kind of evidence on its own: the latest line's defect rate with its interval, its repair share, a chart of the rate on every results line, and its unresolved lines by reason, or the count alone when there are none. Labeled repairs also has the near misses and the pull requests that hold them |
| Inferred from code alone | when any line was computed with `--inferred`: the low and high rates, the range, and their chart |
| Escapes | per kind of evidence, the count and each release's two counts |
| Share repaired by day | the labeled curve at days 7, 14 and the window, each only once a landing has been on the branch that long (on a younger branch, the one day the curve reaches), and its step chart; until a landing has gone a whole day without a repair, one sentence in their place |
| Periods | when a process change is declared: each period's rate, and each change against the period before it with its word, p-values, interval and the smallest fall it could have caught |
| By class, By part of the system | the labeled, revert and confirmed rates of each class and each part |
| Every results line, Links | every line's numbers and every link, each in a table that stays closed until opened |
| Limits | what the numbers cannot say |

The latest line is the file's last line for that repo and branch. Each chart has one point per
results line, placed by the line's `as_of` in UTC, with the interval as a bar through the point.
A declared process change and a change of window are each marked with an upright line. No line
is thinned, sampled or left out, and the page grows by a fixed amount per line: a file of
5,000 lines makes a page of a few MiB.

### What the page never shows

- No rank, badge or score. No table is ordered by a rate, a count or a cost, and no colour or
  mark says a number is good or bad: `lower` and `higher` are written the same way.
- No number that adds two kinds of evidence. Labeled repairs, reverts, confirmed links and
  inferred links are counted apart, each in its own section, column or row, and no row totals
  them. The first section counts a change once, whether a `Repairs` line, a revert or a confirmed
  pair shows its repair.
- No zero in place of a number that is not there. A rate with no matured change is written as a
  sentence; a labeled number of a line that did not read GitHub is written `not read`; and a
  confirmed rate that a line of 0.1.1 or earlier does not have is written `not in this line`. For a
  line of 0.1.2 or earlier the first section says that its number is not in the line.
- No time but those the results file holds: the page does not say when it was written, so the
  same inputs give the same bytes on any machine.
- No path, user name or host name.

### No script, nothing loaded

The page is one file of HTML, ASCII only, with inline SVG charts drawn when it is written. It
has no script, no link, no image, no font and no form, and its content security policy
(`default-src 'none'; style-src 'unsafe-inline'`) forbids every load. It opens from disk with no
server. In a narrow window a wide table scrolls inside its own section, and the page itself does
not move sideways. Every name taken from the results file (a branch, a tag, a part of the system, a process
change's name) is escaped as text and is never written into an attribute.

### What it refuses

A refusal is one sentence on standard error and exit code 1, and writes no file. The sentence
names an option or a line number, never a path and nothing of what a file holds, but for the repos
and branches to pick from.

| refusal | when |
|---|---|
| a file was not found, or could not be opened | `--from`, `--private` or `--cost` |
| the results file cannot be read at line n | a line that is not UTF-8, not one JSON object, holds a key twice or a `NaN`, misses a key of the result document, or holds a value outside its type, range or form. The first such line decides, and no page is written from the others |
| the results file does not end in a newline | its last line is not whole |
| a line was written by a newer `poisson-repairs` | its schema number is above 1 |
| the file is not a results file | a landings document, a by-model or cost document, or a line of another command given to `--from` |
| the results file is empty | a file of no bytes, as `git show` leaves when the results branch was not fetched |
| no line for this repo and branch | a `--branch`, or a `--repo` and `--branch`, the file does not hold |
| more than one repo or branch | the file holds more than one repo and none was picked, or two of its repos have the `--branch` given. The sentence lists every repo and branch the file holds |
| more than one branch | the file holds one repo with more than one branch and no `--branch` was given, which is the one option needed. The sentence lists the same |
| a private document cannot be read, is of another kind, is newer, or is for another repo or branch | `--private` and `--cost`, each at most 16 MiB. A by-model document must name the same repo and branch; a cost document, which holds no branch, the same repo. Both name the repo without its owner, so two repos of one name under two owners are not told apart |
| a private page inside a git checkout | below |
| the page could not be written | the folder of `--out` is missing or not writable, or `--out` is a folder; and `--out` naming one of the inputs |

The dashboard is stricter than `append`, which reads seven keys of each earlier line: it checks
every key it draws. A key it does not know is passed over, so a later release may add one. It
never changes the results file. The page is written to a temporary file beside `--out` and
renamed over it, so a failed run leaves the earlier page, or none.

A command line that is itself wrong (no `--from` or `--out`, `--repo` without `--branch`) is
usage and exit code 2.

### The private options

`--private` adds the section "Rate by model" from a by-model document, and `--cost` the section
"Cost per shipped release" from a cost document. With either one the page holds model data: a
cost is a model's tokens priced. Such a page

- starts with the line `Private: holds model data`, and its title with `Private: `;
- is refused inside a git checkout, by the same check as the local view's files and before any
  file is opened: pass `--out` a path outside every repository;
- is readable by its owner only;
- prints `Wrote the private dashboard from <n> results lines. It holds model data: keep it out
  of any repo.`

Rate by model is observational, and the page says so first: sessions were not assigned to models
at random. Its rows are in the document's order, task type then model, never by rate. Cost is
at list prices; a release with no session reads "no session joined" and one whose sessions are
all unpriced "no session priced", never `$0.00`.

Without either option the page holds only what the results file holds: no model, token count,
cost or session. Like the results file, it may be written anywhere, a checkout included. When
the repo's owner is a person's account, or the measured branch is named after a person, that
name is in the results file and so on the page.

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
print(made.line)  # the result document
print(render(made))  # the plain report
```

`gather` and `confirm` are the report's two functions that run git or open a file; `report` and
`render` run no program, open no file or connection and read no clock (`report` reads the three
installed versions, once). `candidates(inputs)` and
`confirm(checkout, branch=..., repairing=..., repaired=...)` are the two commands as calls. A
refused run raises `ReportError`, whose `reason` is one of `REPORT_REASONS`, or the collector's
`CollectError` unchanged.

```python
from poisson_repairs.action import DEFAULT_TO, append, init, workflow_text

done = append(".", repo=None, branch=None, github=GitHubAccess(...), to=DEFAULT_TO)
print(done.head, done.written, done.line)  # the head's line as it is in the file
init(".", branch="main")  # Inited(workflow_written=..., config_written=...)
```

`append` refuses with `AppendError`, whose `reason` is one of `APPEND_REASONS`; a refusal of
`collect` or of the report passes through unchanged. With `github=None` it is refused
(`not_read`).

```python
from poisson_repairs.sessions import READ_KEYS, summarize

line = summarize(records, session="<session id>", subagents=[])  # one sessions/1 line, a dict
```

`summarize` takes the parsed records of one session file, in file order, and one such iterable
per subagent file. It asks each record only for the keys of `READ_KEYS`.

```python
from poisson_repairs.dashboard import load_private, load_results, render, write

results = load_results(text, repo=None, branch=None)  # a results file's text, str or bytes
page = render(results, by_model=None, cost=None)  # the page, a str
by_model = load_private(document_text, kind="by-model")  # or kind="cost"
write("results.jsonl", out="repairs.html", by_model=None, cost=None, repo=None, branch=None)
```

`load_results`, `load_private` and `render` open no file and read no clock; `write` is the
command as a call and returns `Written(lines=..., private=...)`. A refused run raises
`DashboardError`, whose `reason` is one of `DASHBOARD_REASONS`.

## Development

    git clone https://github.com/poisson-labs/repairs.git && cd repairs
    python3 -m venv .venv && source .venv/bin/activate
    pip install -e ".[dev]"
    ruff check .
    mypy
    python -m pytest -q

The tests build real git repositories and drive the real `git`; the GitHub tests run against a
stand-in on a loopback port, so no test reaches the network.

The suite runs from a clone of this repository with its whole history. One test reads that
history: it checks that the commit the workflow from `init` pins the Action to is an earlier
commit of the branch, with the same `action.yml` and lock file. In an unpacked sdist, which has
no history, or in a shallow clone, that one test fails and every other test runs: the sdist
holds the tests, the Action's files and the one workflow file a test reads.
