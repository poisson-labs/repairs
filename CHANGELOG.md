# Changelog

All notable changes to Poisson Repairs are written here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[semantic versioning](https://semver.org/).

## Unreleased

## 0.1.4 — 2027-01-01

Tested with: poisson-graph 0.2.7, poisson-prove 0.7.7, Python 3.11–3.14, git 2.24.0, 2.39.5 and
2.56.1. The lowest versions allowed are still 0.1.2 and 0.7.1.

This version holds fixes alone. It has no new command, option or key. The result document is still
`poisson-repairs.result/1`, with the same JSON Schema, and its numbers are those of 0.1.3. 0.1.0 to
0.1.3 read a file that holds lines of 0.1.4, and 0.1.4 a file that holds lines of theirs.

**Two kinds of file that 0.1.3 took are refused now,** with the number of the line at fault:

- a results file in which an entry of `new_links` has a field missing or damaged, `days` or `class`
  for example. 0.1.3 looked at `from`, `to` and `basis` alone, and only for being texts;
- a results file, a confirmed pairs file or a suggested pairs file with a line that gives one key
  twice.

No release of Poisson Repairs writes either, so only a file that another tool or a person wrote or
changed can be refused for one of them. Mend the line that is named, and the file is read again.
`dashboard` also refuses every count too large for the machine's numbers, over about 1.8 × 10^308,
where 0.1.3 still drew the page for some.

**If a script runs these commands:**

- A command that has saved its file exits 0, also when it cannot print what it then says. It exited
  1 before, or 120 when the reader of its pipe had gone.
- `confirm` exits 1 when the pair would take its file over one mebibyte, and `init` when the branch's
  name starts with `poisson-repairs/`. Both exited 0 before.

**If the Action runs in your repository,** it stays on the version it has until its workflow names a
later commit. The README says which line to change, under "`init` and the Action".

### Changed

- The Action installs poisson-repairs 0.1.4, with poisson-graph 0.2.7 and poisson-prove 0.7.7.

### Fixed

- `dashboard` asked for `--repo` and `--branch` when the results file held one repository with more
  than one branch, where `--branch` alone is enough. It now says `The results file holds more than
  one branch; pass --branch.` and lists what the file holds. A file of more than one repository is
  refused in the same words as before.
- `report`, and `append`, which prints the same report, left out the rates by part of the system
  without a word when `poisson.toml` at the measured commit did not load. They now say so under `By
  part of the system`, and name the command that tells what is wrong with the file. The line holds
  nothing of the file, and the results line and the `--json` documents are as they were.
- With a window of one day the report, the page and `by-model`'s table said `1 days`. They now say
  `1 day`.
- `init`, when it could not write its second file, removed each folder it had made with everything
  in it, so a file another program had put there meanwhile was lost. It now removes the files it
  wrote itself, and a folder it made only when the folder is empty.
- Two runs at the same time could lose what one of them wrote: two `append --to file:` runs on one
  results file left one line, and two `confirm` runs in one checkout left one pair. Each run now
  waits for the other and reads the file again before it writes. This holds on macOS and Linux;
  where the system or the file system cannot lock a folder, a run writes as before.
- `append` and `report --results` took an earlier results line whose `new_links` held an entry with
  a field missing or damaged, and could then list a link as new that was not. They now refuse the
  file and name the line, as `dashboard` does. **A file refused now that was taken before:** one
  with such an entry. Every line 0.1.0 to 0.1.3 wrote is read as before.
- `confirm` could take the confirmed pairs file over one mebibyte, the most any command reads, and
  every later `report`, `append` and `confirm` then refused it. It now refuses the pair that would
  not fit and leaves the file as it was.
- A process change was taken for a new one, and could be marked as declared in hindsight, when an
  earlier results line wrote the same time in other digits, such as `.50` for `.5`. Times are now
  compared as times.
- The `confirm` command that `candidates` prints at a terminal left out the `--branch` and the
  `--checkout` that `candidates` was given, so run as printed it was refused or looked at another
  branch. The command now ends in the options that were given, quoted for a shell. With neither
  given it is as it was, and so are the lines printed into a pipe or a file.
- `append` looked up the branch and the repository twice, so a branch checked out while it ran got a
  line in place of the one it had looked for. It now measures the ones it found at its start.
- A line that gives one key twice was read with the last of the two. `report`, `append` and
  `confirm` now refuse it and name the line, as `dashboard` does. **A file refused now that was
  taken before:** a results file, a confirmed pairs file or a suggested pairs file with such a
  line. No release of Poisson Repairs writes one.
- `append`, `confirm`, `init`, `collect`, `dashboard`, `sessions collect` and `records collect`
  exited 1 when they had saved their file and the line they print could not be written, or 120 when
  it went into a pipe whose reader had gone. They now exit 0.
- `report`, and `append` after it had saved its line, stopped with `the run stopped on an unexpected
  UnicodeEncodeError.` when the report held a character the output's encoding does not have. That
  character is now printed as `?`, as at a terminal.
- `append` stopped with `the run stopped on an unexpected UnicodeDecodeError.` when the head already
  had a line and another tool had written it again with letters outside ASCII. It now says that the
  head already has its line.
- `init` wrote a workflow for a branch such as `poisson-repairs/trunk`, which could never push its
  results: git keeps no `poisson-repairs` branch beside it. It now refuses such a branch.
- Ctrl-C while `append`, `confirm`, `collect` or `init` wrote its file left a temporary file behind,
  and `init` left the workflow without the settings file. Each now removes its temporary file, and
  `init` what it had written and made. The exit code is still 130.
- A results line whose format number has more than 4,300 digits stopped `report` and `append` with
  `the run stopped on an unexpected ValueError.` It is now refused as a line of a newer version.
- `dashboard` stopped with `the run stopped on an unexpected OverflowError.` on a whole number too
  large for the machine's numbers. It now refuses the results line by its number, and a by-model or
  cost document, as it does for any other value out of range.

## 0.1.3 — 2026-12-31

Tested with: poisson-graph 0.2.7, poisson-prove 0.7.6, Python 3.11–3.14, git 2.24.0, 2.39.5 and
2.56.1. The lowest versions allowed are still 0.1.2 and 0.7.1.

`report` and `dashboard` now answer "how many changes needed a repair?" with one number: `At least 3
of the 230 changes at least 30 days old needed a repair within 30 days.` A change is counted once,
however many kinds of evidence show its repair.

**If a script reads the output:**

- The result document, which `report --json` prints and `append` writes as a results line, has one
  new key, `any_repair`, which holds one number, `known`. No key is gone or renamed, every other
  number is as it was, and the format is still `poisson-repairs.result/1`. 0.1.0, 0.1.1 and 0.1.2
  read a file that holds lines of 0.1.3, and 0.1.3 a file that holds lines of theirs.
- On a run that read no `Repairs` line, `known` counts reverts and confirmed pairs alone. It is a
  number there too, never null, and a 0 says nothing of `Repairs` lines.
- The JSON Schema in the package requires the key and allows no key it does not list. So it fits
  the lines 0.1.3 writes and not those of 0.1.2, and the schema of 0.1.2 does not fit the lines of
  0.1.3.
- The plain report, which `append` prints too, has a new block of one line, `Changes that needed a
  repair`, between the first block and `Labeled repairs`.
- `dashboard` refuses a line whose `known` cannot go with the counts beside it.

Every other `--json` document, option and exit code is as it was in 0.1.2.

**If the Action runs in your repository,** it stays on the version it has until its workflow names a
later commit. The README says which line to change, under "`init` and the Action".

### Added

- `report` has the block `Changes that needed a repair`: how many of the changes old enough to count
  needed a repair within the window, whether a `Repairs` line, a revert or a confirmed pair shows
  the repair. It says "at least" and gives no percentage, since a repair nobody recorded is not in
  it. When no `Repairs` line could be read, it says so and why.
- `dashboard` has the same sentence as its first section, for the latest results line. When 0.1.2
  or earlier wrote that line, it says that the number is not in it.

### Changed

- The Action installs poisson-repairs 0.1.3, with poisson-graph 0.2.7 and poisson-prove 0.7.6.
- `dashboard` says under `Limits` that the first section counts a change once, beside the sentence
  that the kinds of evidence are counted apart.

## 0.1.2 — 2026-12-30

Tested with: poisson-graph 0.2.6, poisson-prove 0.7.6, Python 3.11–3.14, git 2.24.0, 2.39.5 and
2.56.1. The lowest versions allowed are still 0.1.2 and 0.7.1.

**If a script reads the output:**

- The result document, which `report --json` prints and `append` writes as a results line, has
  three new keys: `landings.oldest`, `labeled.near_miss_pulls`, and `confirmed` in each entry of
  `by_class` and `by_node`. None is gone or renamed, and the format is still
  `poisson-repairs.result/1`. 0.1.1 reads a file that holds lines of 0.1.2, and 0.1.2 a file that
  holds lines of 0.1.1.
- The JSON Schema in the package requires the three keys and allows no key it does not list. So it
  fits the lines 0.1.2 writes and not those of 0.1.1, and the schema of 0.1.1 does not fit the
  lines of 0.1.2.
- The plain report, which `append` prints too, has new lines, each named below.
- The last line `init` prints ends in `--branch <name>`.
- `dashboard --branch` without `--repo` was a usage error, exit 2. It now draws the page, where one
  repo in the file has that branch, and is refused with exit 1 otherwise. `--repo` without
  `--branch` is still exit 2.

Every other `--json` document, option and exit code is as it was in 0.1.1.

**If the Action runs in your repository,** it stays on the version it has until its workflow names a
later commit. The README says which line to change, under "`init` and the Action".

### Added

- `report` and `dashboard` give the confirmed rate by class and by part of the system. For a line
  written by 0.1.1 or earlier the page says `not in this line`.
- `report` says how many pairs in `.poisson/repairs/confirmed.jsonl` are not committed on the
  measured branch yet. A pair counts once it is.
- `report`, at a terminal, prints the titles of the two changes of each repair. Into a pipe or a
  file it prints none, and no document holds one.
- `report` says when `poisson.toml` has parts and none of them is in the measured repo, with the
  name it looked for and the names the file has.
- `dashboard`, while no change is old enough for a rate, says from what day there can be one.
- `dashboard` names the pull requests that hold near misses, as in `Near misses: 2 (#3, #7)`.

### Changed

- The Action installs poisson-repairs 0.1.2, with poisson-graph 0.2.6 and poisson-prove 0.7.6.
- `dashboard`, given a results file of several repos or branches and none picked, lists the ones
  the file holds.
- The README says which Python the install needs before the install lines, and which name a part's
  `repo` in `poisson.toml` has to match.

### Fixed

- The `dashboard` command that `init` prints was refused once two branches were measured, since it
  named neither. It now names the branch.

## 0.1.1 — 2026-12-29

Tested with: poisson-graph 0.2.5, poisson-prove 0.7.5, Python 3.11–3.14, git 2.24.0, 2.39.5 and
2.56.1. The lowest versions allowed are still 0.1.2 and 0.7.1.

**If a script reads the output:** `init` prints a third line, and the plain report has new lines,
each named below. The results file and its schema, every `--json` document, the line `collect`
prints, what `candidates` writes into a pipe or a file, every option and every exit code are as
they were in 0.1.0.

**If the Action runs in your repository,** it stays on 0.1.0 until its workflow names a later
commit. The README says which line to change, under "`init` and the Action".

### Added

- `init` ends with a third line: the commands that fetch the results branch and draw a page of the
  numbers.
- `report` names the pull requests that hold near misses, as in `Near misses: 1 (#3)`, and says
  how to write the line so that it counts.
- `report`, while no landing is old enough for a rate, says from what day there can be one.
- `report` names `candidates` and `confirm` when no link is confirmed.
- `candidates`, at a terminal, prints each pair with both titles and the `confirm` command that
  records it.
- The help ends with a command to start with.

### Changed

- The Action installs poisson-repairs 0.1.1, with poisson-graph 0.2.5 and poisson-prove 0.7.5.
- `poisson-repairs` with no command prints the whole help on standard error, where it printed the
  usage line. It still exits 2.
- `dashboard` shows the table of unresolved lines by reason only when a line is unresolved, and
  `Unresolved lines: 0` otherwise.
- The README's first run is of a small finished project, so it gives a rate, and its opening says
  what a landing is.

### Fixed

- `append`, on a repository GitHub does not show, told you to pass `--offline`, an option it does
  not take. It now says what to do instead.
- No refusal speaks of "this token" when no token was given: `collect`, `report`, `candidates` and
  `append` say that GitHub was read without one, and how to give one.
- `report` and `dashboard` gave `0.0%` as the share repaired by day 0, whatever was repaired that
  day. Until a landing has gone a whole day without a repair they say that there is no share yet.
- `dashboard` says that the results file is empty when it is, and no longer that the file has no
  line for this repo and branch.
- The dashboard's page does not scroll sideways in a narrow window: a wide table scrolls inside
  its own section.
- `dashboard` writes `1 results line`, not `1 results lines`.
- The README's way to the dashboard fetches the results branch first. Without that the file it
  wrote was empty or out of date.

## 0.1.0 — 2026-12-14

The first release.

Tested with: poisson-graph 0.1.2, poisson-prove 0.7.1, Python 3.11–3.14, git 2.24.0, 2.39.5 and
2.56.1.

### Added

- `poisson-repairs collect`: reads one branch of a git checkout, and its pull requests from
  GitHub's API unless `--offline` is given, and writes the branch's landings document
  (`poisson-graph.landings/1`) to `--out`, whole. Prints one `poisson-repairs.collect/1` line.
  Exits 0 when done, 1 when refused, 2 when the command line is wrong.
- `poisson_repairs.collect`: the same as a call, `collect(checkout, *, repo, branch, github)`,
  returning a `Collected` record; `to_line`; the path rules (`PathRules`, `DEFAULT_RULES`,
  `load_rules`, `path_class`); `GitHubAccess`; `CollectError`, `COLLECT_REASONS` and
  `COLLECT_FORMAT`.
- `[paths]` (`ignore`, `tests_ci`, `docs`) and `[releases]` (`tag`) in `.poisson/repairs.toml`,
  read as committed at the head of the branch: which paths are tests and CI, docs or left out,
  and which tags are releases.
- A landing's parts of the system, read from `poisson.toml` at the head when the repository
  has one: the report and the result document then give the rates by part.
- A dependency on `poisson-graph` (0.1.2 or newer, below 0.3): the landings document is its
  format, and its engine links the repairs and counts them.
- `poisson-repairs --version`, and `python -m poisson_repairs`, the same command.
- `poisson-repairs report`: reads a branch as `collect` does and prints its repairs report: the
  defect rate of labeled repairs, of reverts and of confirmed links, each with its Wilson
  interval; escapes per kind of evidence; the share repaired by day; each declared process
  change against the period before it, with one of four words (`lower`, `higher`, `no significant
  change`, `too small to tell`); and the rates by class and by part of the system. `--json`
  prints the result document, `poisson-repairs.result/1`, on one line in its place. `--inferred`
  adds the range from code alone, under a sentence that says what that rule found the one time
  it was compared with labeled repairs. `--results <file>` reads the earlier lines of a results file,
  which say which links are new and when a process change was first declared.
- A `Repairs` line is read from a merged pull request's description alone. With `--offline`, or
  on a branch where no landing is tied to a pull request, no labeled number is given, in the
  report, the result document and the dashboard: never a rate of zero.
- `[report]` (`window_days`, `min_lines`) and `[[process_change]]` (`name`, `at`) in
  `.poisson/repairs.toml`, read as committed at the head of the branch. A key or a table at the
  top level of that file that is none of its four tables is refused.
- `poisson-repairs candidates`: prints pairs worth a look, one `poisson-repairs.candidate/1` line
  each: a landing with no repair link that rewrote lines of an earlier landing.
- `poisson-repairs confirm <from> <to>`: records that one landing repaired another, by appending
  a line to `.poisson/repairs/confirmed.jsonl` in the working tree. It is counted once committed.
- `.poisson/repairs/suggestions.jsonl`: pairs a person or their own tools suggest, read from the
  working tree by the plain report alone and listed under `Suggested, not counted`. They change
  no count and no byte of the result document.
- `poisson_repairs.report`: the same as calls: `gather`, `report`, `render`, `candidates`,
  `confirm`, `load_settings`, `load_pairs`; the records `Inputs`, `Settings`, `ProcessChange`,
  `Report` and `Candidate`; `ReportError` and `REPORT_REASONS`; `RESULT_FORMAT`,
  `CANDIDATE_FORMAT`, `WORDS`, `DEFAULT_WINDOW_DAYS` and `DEFAULT_MIN_LINES`.
- A dependency on `poisson-prove` (0.7.1 or newer): every interval, p-value and detection limit
  in a report is computed by `poisson_prove.stats`.
- `poisson-repairs append`: computes the result document for the head of the measured branch,
  with GitHub read, and adds it as one line to a results file, `results.jsonl`, unless the file
  already holds a line for that head. `--to branch:<name>` (the default,
  `branch:poisson-repairs`) keeps the file on a branch of `origin` that holds that one file;
  `--to file:<path>` writes a file on disk. A line is never changed, reordered or removed. On a
  branch, a push refused because another run got there first is retried once against the file
  as it then is; no push is ever forced, and nothing local moves. The commit names nobody.
- `poisson-repairs init`: writes `.github/workflows/poisson-repairs.yml`, which runs the Action
  on every push to the measured branch, and `.poisson/repairs.toml`, a settings template in
  which every line is a comment. Commits nothing and never changes an existing settings file.
  The results branch is refused as the branch to measure.
- `action.yml`: a composite GitHub Action that sets up Python 3.12, installs the hashed lock
  in `action/requirements.txt` and then `poisson-repairs` at one version, and runs `append`.
  The workflow `init` writes grants `contents: write`, `pull-requests: read` and `issues:
  read`, and names every action by a full commit id. The Action installs `poisson-repairs`
  0.1.0, so the workflow runs from this release on.
- `poisson_repairs.action`: `append`, `init` and `workflow_text` as calls; the records
  `Appended` and `Inited`; `AppendError` and `APPEND_REASONS`; `DEFAULT_TO`, `WORKFLOW_PATH`,
  `CONFIG_PATH` and `ACTION_COMMIT`.
- `poisson_repairs/schemas/result-1.schema.json`: a JSON Schema (draft 2020-12) of the result
  document, `poisson-repairs.result/1`, shipped in the package.
- `poisson-repairs sessions collect`: reads Claude Code's session logs on the machine it runs on
  and writes one `poisson-repairs.sessions/1` line per session: the tokens of each model, the
  session's first and last time, its active time and its waits, its pull request links and its
  cost record. Of a log record it reads only the keys of `poisson_repairs.sessions.READ_KEYS`:
  no prompt, message, tool input or result, title, working folder or git branch.
- `poisson-repairs records collect`: reads the front matter of the session records in a folder
  and writes one `poisson-repairs.records/1` line per record. Each of seventeen fields is its
  value, null, or `unreadable`. Prints counts, never a value.
- `poisson-repairs by-model`: joins a landings document with the sessions file and the records
  file and prints the defect rate of each task type and model with its Wilson interval, and
  each pair of models within one task type with one of four words (`lower`, `higher`, `no
  significant difference`, `too small to tell`). A repair is charged to the session that built
  the repaired landing. `--out` writes the document, `poisson-repairs.by-model/1`.
- `poisson-repairs cost`: prints what each shipped release cost in sessions, at list prices,
  from each session's cost record or the `[prices]` table of a prices file kept outside every
  repository: `~/.poisson/repairs/prices.toml`, or the file `--config` names. Each session is counted once, in one release. `--out`
  writes the document, `poisson-repairs.cost/1`.
- The four local commands refuse an output path inside a git checkout, a linked worktree or a
  bare repository, write each output whole, open no connection and run no program. Their
  messages hold no path, no part of a log line and no value of a record's field.
- `poisson_repairs.sessions`: `READ_KEYS`, `summarize(records, *, session, subagents)` and
  `collect(source)`.
- `poisson_repairs.records`, `poisson_repairs.bymodel` and `poisson_repairs.cost`: the modules
  behind `records collect`, `by-model` and `cost`, and `poisson_repairs.cli`, whose `main` is
  the command. Each is importable by name.
- `poisson-repairs dashboard`: reads a results file and writes one HTML page of it to `--out`:
  each kind of repair evidence with its rate, interval and a chart of every results line,
  escapes, the share repaired by day, declared process changes, the rates by class and by part
  of the system, and every line and link in a table. The page has no script, loads nothing and
  holds no rank, badge or score; no number on it adds two kinds of evidence; the same inputs
  give the same bytes. A results file with a line it cannot read gives no page.
- `dashboard --private <by-model.json>` and `--cost <cost.json>` add the rate by model and the
  cost per shipped release. Such a page says `Private: holds model data` in its first line and
  is refused inside a git checkout.
- `poisson_repairs.dashboard`: `load_results`, `load_private`, `render` and `write` as calls;
  the records `Results` and `Written`; `DashboardError` and `DASHBOARD_REASONS`; `PRIVATE_LINE`.
- `NOTICE`: the licence of each dependency, of each package the GitHub Action installs from its
  lock file, and of each tool that builds, checks and tests the package, with the address of
  its licence file. It ships in the wheel and the sdist.
- The README gives a first run on a repository's own history with `--offline`, which needs no
  token and no connection.
- The sdist holds `action.yml`, `action/`, `NOTICE` and `.github/workflows/ci.yml`, so the
  suite runs from an unpacked sdist, except the one test that reads the repository's git
  history.
- `.github/workflows/release.yml`: a signed tag publishes to TestPyPI, and the same files go to
  PyPI when the workflow is started by hand on the tag, both by trusted publishing. The files
  are held to TestPyPI's, byte for byte, before the upload.
