# Changelog

All notable changes to Poisson Repairs are written here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[semantic versioning](https://semver.org/).

## Unreleased

### Added

- `poisson-repairs collect`: reads one branch of a git checkout, and its pull requests from
  GitHub's API unless `--offline` is given, and writes the branch's landings document
  (`poisson-graph.landings/1`) to `--out`, whole. Prints one `poisson-repairs.collect/1` line.
  Exits 0 when done, 1 when refused, 2 when the command line is wrong.
- `poisson_repairs.collect`: the same as a call, `collect(checkout, *, repo, branch, github)`,
  returning a `Collected` record; `to_line`; the path rules (`PathRules`, `DEFAULT_RULES`,
  `load_rules`, `path_class`); `GitHubAccess`; `CollectError` and `COLLECT_REASONS`.
- `poisson-repairs --version`.
- `poisson-repairs report`: reads a branch as `collect` does and prints its repairs report: the
  defect rate of labeled repairs, of reverts and of confirmed links, each with its Wilson
  interval; escapes per kind of evidence; the share repaired by day; each declared process
  change against the period before it, with one of four words (`lower`, `higher`, `no significant
  change`, `too small to tell`); and the rates by class and by part of the system. `--json`
  prints the result document, `poisson-repairs.result/1`, on one line in its place. `--inferred`
  adds the range from code alone. `--results <file>` reads the earlier lines of a results file,
  which say which links are new and when a process change was first declared.
- `[report]` (`window_days`, `min_lines`) and `[[process_change]]` (`name`, `at`) in
  `.poisson/repairs.toml`, read as committed at the head of the branch.
- `poisson-repairs candidates`: prints pairs worth a look, one `poisson-repairs.candidate/1` line
  each: a landing with no repair link that rewrote lines of an earlier landing.
- `poisson-repairs confirm <from> <to>`: records that one landing repaired another, by appending
  a line to `.poisson/repairs/confirmed.jsonl` in the working tree. It is counted once committed.
- `poisson_repairs.report`: the same as calls: `gather`, `report`, `render`, `candidates`,
  `confirm`, `load_settings`, `load_pairs`; the records `Inputs`, `Settings`, `ProcessChange`,
  `Report` and `Candidate`; `ReportError` and `REPORT_REASONS`.
- A dependency on `poisson-prove` (0.6.0 or newer): every interval, p-value and detection limit
  in a report is computed by `poisson_prove.stats`.
