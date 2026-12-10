"""Repairs: which changes to a repository later needed a repair, read from its own history.

`poisson_repairs.collect` reads a branch's landings from git, and from GitHub's API when asked,
and gives the landings document that Poisson Graph's engine reads. `poisson_repairs.report` turns
that into defect rates with Poisson Prove's intervals, the result document and the plain report.
`poisson_repairs.action` keeps the results file and writes the workflow. The local view stays on
the user's machine: `poisson_repairs.sessions` and `poisson_repairs.records` read session logs
and session records, and `poisson_repairs.bymodel` and `poisson_repairs.cost` join them to a
branch's landings. `poisson_repairs.dashboard` draws a results file as one HTML page.
`poisson_repairs.cli` is the `poisson-repairs` command.

Importing this package loads none of its modules, no other package and no network module.
"""

__version__ = "0.1.0"

__all__ = ["__version__"]
