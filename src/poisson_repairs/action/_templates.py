"""The workflow `init` writes, and the settings template beside it.

Every `uses:` names a full commit id. `ACTION_COMMIT` is a commit of this repository whose
`action.yml` installs this package's own version: the Action's files are committed first and
this constant is set in a later commit, so no commit has to hold its own id.
"""

from __future__ import annotations

from ._records import BRANCH_RULE, AppendError, is_branch_name

#: The commit of `poisson-labs/repairs` the workflow names.
ACTION_COMMIT = "e20dde79a41ebde8b86fac13186c1b2b447758fb"

#: `actions/checkout`, v7.0.1.
CHECKOUT_COMMIT = "3d3c42e5aac5ba805825da76410c181273ba90b1"

_WORKFLOW = """\
# Appends one line to this repository's repairs results on every push to the measured branch:
# the counts as of that head, computed by poisson-repairs from git and from GitHub's API.
# The line goes to the branch poisson-repairs on origin, which holds that one file. Nothing is
# sent anywhere else. https://github.com/poisson-labs/repairs
name: Repairs results

on:
  push:
    branches: ['{branch}']

jobs:
  append:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    # contents: write to push the results branch; pull-requests and issues: read for the
    # Repairs lines and the numbers they name. Nothing else.
    permissions:
      contents: write
      pull-requests: read
      issues: read
    # One run at a time, and a run that has started is never cancelled.
    concurrency:
      group: poisson-repairs
      cancel-in-progress: false
    steps:
      - uses: actions/checkout@{checkout}  # v7.0.1
        with:
          fetch-depth: 0
      - uses: poisson-labs/repairs@{action}
        with:
          branch: '{branch}'
"""

#: The settings template: every line is a comment, so the defaults hold.
CONFIG_TEXT = """\
# Settings for poisson-repairs, read as committed at the head of the measured branch.
# Every line is a comment, so every default holds. Remove the "# " of a line to set it.

# [report]
# window_days = 30  # the days a landing is given to be repaired, 1 to 3650
# min_lines = 1     # the fewest rewritten lines the same-lines rule and candidates take

# A process change to compare the rate across: one table each, later than the one before.
# [[process_change]]
# name = "review at merge"
# at = 2027-01-04T00:00:00Z

# Which paths are tests and CI, docs, or left out; any other path is product. A list given
# here takes the place of the default one.
# [paths]
# ignore = []
# tests_ci = ["tests/**", "test/**", "**/test_*.py", "**/*_test.py", "**/*_test.go",
#             "**/conftest.py", ".github/**"]
# docs = ["docs/**", "**/*.md", "**/*.rst", "LICENSE", "LICENSE.*", "NOTICE", "NOTICE.*"]

# Which tags are releases.
# [releases]
# tag = 'v[0-9]+(\\.[0-9]+){1,3}'
"""


def workflow_text(branch: str) -> str:
    """The workflow that runs the Action on every push to `branch`, and on no other event. The
    name is written in single quotes, so it must be 1 to 200 ASCII letters, digits, `.`, `_`,
    `-` and `/` (`branch` otherwise)."""
    if not isinstance(branch, str):
        raise TypeError("branch is not a text")
    if not is_branch_name(branch):
        raise AppendError(BRANCH_RULE, reason="branch")
    return _WORKFLOW.format(branch=branch, checkout=CHECKOUT_COMMIT, action=ACTION_COMMIT)
