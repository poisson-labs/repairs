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
