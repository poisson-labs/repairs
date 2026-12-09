"""What importing the package loads, its version, and the command with no work to do (C8.26).

Every probe runs in a fresh interpreter started with `-I`, so no environment variable and no
current folder changes what is found.
"""

from __future__ import annotations

import functools
from typing import Any

import repairs_world as w

IMPORT_PROBE = """
import json, sys
before = set(sys.modules)
import NAME
after = set(sys.modules)
import poisson_repairs
from importlib.metadata import version
print(json.dumps({
    "new": sorted(after - before),
    "declared": getattr(poisson_repairs, "__all__", None),
    "version": getattr(poisson_repairs, "__version__", None),
    "installed": version("poisson-repairs"),
}))
"""


@functools.cache
def fresh(name: str) -> dict[str, Any]:
    return w.probe(IMPORT_PROBE.replace("NAME", name))


def under(loaded: list[str], top: str) -> list[str]:
    return [name for name in loaded if name == top or name.startswith(top + ".")]


def test_c8_26_import_loads_none_of_its_own_modules() -> None:
    new = fresh("poisson_repairs")["new"]
    assert "poisson_repairs" in new
    assert [name for name in new if name.startswith("poisson_repairs.")] == []


def test_c8_26_import_loads_neither_graph_nor_prove() -> None:
    new = fresh("poisson_repairs")["new"]
    assert under(new, "poisson_graph") == []
    assert under(new, "poisson_prove") == []


def test_c8_26_import_loads_no_network_module() -> None:
    new = fresh("poisson_repairs")["new"]
    assert [name for name in new if name in w.NETWORK_MODULES] == []


def test_c8_26_import_does_not_read_the_installed_metadata() -> None:
    # The version is a literal: reading it from the metadata at import loads `email`, which
    # loads `socket` on Python 3.11 and 3.12.
    new = fresh("poisson_repairs")["new"]
    assert under(new, "importlib.metadata") == []
    assert under(new, "email") == []


def test_c8_26_the_public_names_are_the_version_alone() -> None:
    seen = fresh("poisson_repairs")
    assert seen["declared"] == ["__version__"]


def test_c8_26_the_version_is_the_installed_one() -> None:
    seen = fresh("poisson_repairs")
    assert isinstance(seen["version"], str) and seen["version"] != ""
    assert seen["version"] == seen["installed"]


def test_c8_26_the_command_module_loads_no_command_until_one_runs() -> None:
    new = fresh("poisson_repairs.cli")["new"]
    assert under(new, "poisson_repairs.collect") == []
    assert under(new, "poisson_graph") == []
    assert under(new, "poisson_prove") == []
    assert [name for name in new if name in w.NETWORK_MODULES] == []


def test_c8_26_the_collectors_load_the_engine_and_no_network_module() -> None:
    new = fresh("poisson_repairs.collect")["new"]
    assert "poisson_graph.defects" in new
    assert under(new, "poisson_prove") == []
    assert [name for name in new if name in w.NETWORK_MODULES] == []


def test_c8_26_version_prints_the_distribution_and_the_version(tmp_path: Any) -> None:
    done = w.command("--version", cwd=tmp_path)
    assert done.code == 0, done.err
    assert done.out == f"poisson-repairs {fresh('poisson_repairs')['version']}\n"


def test_c8_26_version_loads_no_collector_and_no_network_module(tmp_path: Any) -> None:
    done, seen = w.fresh_command("--version", cwd=tmp_path, report=tmp_path / "report.json")
    assert done.code == 0, done.err
    assert under(seen["new"], "poisson_repairs.collect") == []
    assert under(seen["new"], "poisson_graph") == []
    assert [name for name in seen["new"] if name in w.NETWORK_MODULES] == []


def test_c8_26_no_command_prints_the_usage_and_exits_2(tmp_path: Any) -> None:
    done = w.command(cwd=tmp_path)
    assert done.code == 2
    assert "usage" in (done.out + done.err).lower()
    assert w.names(tmp_path) == []


def test_c8_26_a_made_up_command_is_refused_with_the_usage_and_exit_2(tmp_path: Any) -> None:
    done = w.command("frobnicate", cwd=tmp_path)
    assert done.code == 2
    assert done.out == ""
    assert "usage" in done.err.lower()
    assert w.names(tmp_path) == []
